# Social Intel: Viral Audit & Publishing Dashboard

This dashboard covers TikTok and Instagram:

- **Algorithm Radar** finds outlier posts in a niche and has AI reverse-engineer them.
- **AI Content Studio** turns raw job-site footage into a post that clones that formula.
- **Calendar & Queue** schedules posts, publishes to Instagram, and pushes to your TikTok drafts.

| Layer | Stack | Hosting (free tier) |
|---|---|---|
| Frontend | React 19 + Vite + Tailwind CSS v4 | Cloudflare Pages |
| Backend | FastAPI + async SQLAlchemy (Python 3.14 in Docker; 3.13+ works locally) | Render (Docker) |
| Database | PostgreSQL (SQLite fallback for local dev) | Render Postgres |
| Discovery | Apify (`clockworks/tiktok-scraper`, `apify/instagram-hashtag-scraper`), Playwright fallback stub | Apify free $5/mo |
| AI | Gemini `gemini-2.5-flash` (vision audit), Groq `llama-3.3-70b-versatile` (copy) + Whisper (transcripts) | free tiers |
| Media | FFmpeg, Pillow, Edge-TTS, yt-dlp | — |

```
social-intel-dashboard/
├── backend/
│   ├── main.py              FastAPI app, CORS, /media static, scheduler startup
│   ├── config.py            env settings
│   ├── models.py            social_accounts, viral_benchmarks, content_queue, post_analytics
│   ├── routers/             radar, studio, queue, auth (TikTok OAuth)
│   └── services/
│       ├── discovery.py     fetch_viral_niche + engagement velocity scoring
│       ├── auditor.py       audit_viral_post → ViralBlueprint (Gemini)
│       ├── generator.py     generate_content_from_blueprint → 9:16 MP4 / carousel
│       ├── publisher.py     publish_to_instagram, push_to_tiktok_inbox, analytics sync
│       ├── media_tools.py   FFmpeg + Pillow helpers
│       ├── storage.py       local /media or Cloudflare R2
│       ├── ai.py            Gemini / Groq wrappers with fallback + retries
│       └── jobs.py          background scan jobs + scheduled-post loop
├── frontend/                React dashboard (/radar, /studio, /queue)
└── render.yaml              Render blueprint (API + Postgres)
```

---

## 1. Install FFmpeg on Windows

Pick one of these:

```powershell
winget install --id Gyan.FFmpeg -e        # recommended
# or
choco install ffmpeg                       # Chocolatey
# or
scoop install ffmpeg                       # Scoop
```

Close and reopen PowerShell, then check that it's installed:

```powershell
ffmpeg -version
ffprobe -version
```

For a manual install, download a "release full" build from https://www.gyan.dev/ffmpeg/builds/, unzip it to `C:\ffmpeg`, and add `C:\ffmpeg\bin` to your user `PATH`.

## 2. Run the backend locally

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium     # only needed if you build out the Playwright fallback
Copy-Item .env.example .env               # then fill in your keys
uvicorn main:app --reload
```

- API: http://localhost:8000
- Interactive docs: http://localhost:8000/docs

Without a `DATABASE_URL`, the backend uses a local SQLite file (`dev.db`), so you don't need Postgres for local dev. Tables are created on startup.

> If `Activate.ps1` is blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

## 3. Run the frontend locally

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local         # VITE_API_URL=http://localhost:8000
npm run dev
```

Open http://localhost:5173.

---

## Environment variables

Every variable is documented in [`backend/.env.example`](backend/.env.example). The main ones:

| Variable | Needed for |
|---|---|
| `DATABASE_URL` | Postgres in production (`postgres://…` is auto-converted to asyncpg) |
| `MEDIA_DIR` | Where uploads and renders are written; served at `/media` |
| `PUBLIC_BASE_URL` | Public URL of the API. **Instagram fetches media from here.** |
| `APIFY_API_TOKEN` | Radar scans |
| `GEMINI_API_KEY` | Viral audits (vision). Also a fallback for copywriting. |
| `GROQ_API_KEY` | Captions and hooks, Whisper transcripts. Also a fallback for audits (text only). |
| `INSTAGRAM_ACCESS_TOKEN`, `INSTAGRAM_ACCOUNT_ID` | Publishing to Instagram, analytics sync |
| `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `TIKTOK_REDIRECT_URI` | TikTok OAuth + inbox uploads |
| `R2_*` | Optional: store renders in Cloudflare R2 instead of Render's ephemeral disk |

## How it works

**Engagement velocity** (in `discovery.py`):

```
reach_ratio      = views / max(creator_followers, 1)      # how far past its own audience it went
share_save_ratio = (shares + saves) / max(likes, 1)        # "send to a friend" signal
velocity         = reach_ratio × (1 + share_save_ratio)
```

When the scraper doesn't return a follower count (Instagram's hashtag scraper usually doesn't), `reach_ratio` falls back to views relative to the batch median. The top `SCAN_KEEP_TOP` posts are saved, and the top `SCAN_AUDIT_TOP` are audited automatically.

**Audit** (in `auditor.py`):

1. Downloads the post: the direct video URL from the scraper first, then `yt-dlp`, then the cover image only.
2. Pulls 6 keyframes from 0–3 s plus sparse frames from the rest of the video.
3. Extracts the audio and transcribes it with Groq Whisper. Without a Groq key, Gemini listens to the audio directly.
4. Sends everything to Gemini, which returns a `ViralBlueprint` with `visual_hook`, `wording_formula`, `hashtag_mix`, `audio_pattern` and `replication_steps`.

**Generate** (in `generator.py`):

- Groq writes 3 hooks, 3 captions, hashtags, a recommended song with its BPM, a voiceover script and slide texts.
- **Video:** each clip holds for 4 beats and each photo for 2 beats (photos get a slow zoom). Footage loops to at least 7 s, or to the voiceover length. The output is 1080×1920 at 30 fps, with hook #1 burned in for the first 3.5 s and an optional Edge-TTS voiceover.
- **Carousel:** Pillow renders 1080×1350 slides for Instagram and 1080×1920 for TikTok, with the hook on slide 1 and short captions on the rest.

**Publish** (in `publisher.py`):

- **Instagram:** `POST /{ig-user-id}/media` (`REELS`, or `CAROUSEL` with children), polls `status_code` until it's `FINISHED`, then calls `POST /{ig-user-id}/media_publish` and saves the permalink.
- **TikTok:** `POST /v2/post/publish/inbox/video/init/` with chunked `FILE_UPLOAD`, which puts the video in the creator's TikTok inbox. You then open TikTok, attach the trending sound and post it with whatever visibility you choose. Photo carousels use `/v2/post/publish/content/init/` with `post_mode=MEDIA_UPLOAD`.
- **Scheduled posts:** a background loop checks every 60 s and publishes posts whose `scheduled_at` has passed.

## API

| Method | Path | |
|---|---|---|
| POST | `/api/radar/scan` | `{niche_tag, platform}` → `202` + `job_id`. Runs discovery, then auto-audits the top outliers. |
| GET | `/api/radar/scan/{job_id}` | Poll scan progress |
| GET | `/api/radar/benchmarks` | Sorted by `engagement_velocity`. Filters: `platform`, `niche`, `audited_only` |
| POST | `/api/radar/benchmarks/{id}/audit` | Re-run the audit |
| POST | `/api/studio/generate` | multipart: `files[]`, `post_type`, `platform`, `topic_notes`, `benchmark_id?`, `voiceover?` |
| GET | `/api/queue` | All `content_queue` items (`?status=`) |
| PATCH | `/api/queue/{id}` | Edit `caption`, `hashtags`, `title`, `scheduled_at`, `status` |
| POST | `/api/queue/{id}/publish` | `{target: "instagram" \| "tiktok" \| "auto"}` |
| POST | `/api/queue/{id}/sync-analytics` | Pull IG likes, comments, views and shares into `post_analytics` |
| GET | `/api/auth/tiktok/login` | Start TikTok OAuth |
| GET | `/api/auth/status` | Which integrations are configured |

---

## Deploy

### Backend on Render

1. Push the repo to GitHub.
2. In Render, choose **New → Blueprint** and point it at the repo. `render.yaml` creates the Docker web service and a free Postgres database.
3. Fill in the `sync: false` env vars:
   - `PUBLIC_BASE_URL=https://<service>.onrender.com`
   - `FRONTEND_URL=https://<project>.pages.dev`
   - `TIKTOK_REDIRECT_URI=https://<service>.onrender.com/api/auth/tiktok/callback`
   - your API keys

The Dockerfile uses `python:3.14-slim` and installs FFmpeg, the DejaVu fonts (for text overlays) and Playwright Chromium.

### Frontend on Cloudflare Pages

```powershell
cd frontend
npm run build
npx wrangler pages deploy dist --project-name social-intel
```

You can also connect the repo in the Pages dashboard:

- root directory: `frontend`
- build command: `npm run build`
- output directory: `dist`
- env var: `VITE_API_URL=https://<service>.onrender.com`

`public/_redirects` handles SPA routing.

## Platform caveats (read before going live)

- **Render's free disk is ephemeral.** Rendered media in `MEDIA_DIR` is wiped on every deploy or restart. Either configure `R2_*` (Cloudflare R2 free tier: 10 GB, no egress fees) or publish soon after generating.
- **Render's free instances sleep** after 15 minutes idle, and the scheduler doesn't run while the instance is asleep. Keep it awake with a free uptime pinger hitting `/api/health`, or use a paid instance.
- **Instagram:** requires a Business or Creator account linked to a Meta app with `instagram_content_publish`. Media URLs must be public. Running locally, use a tunnel (`cloudflared tunnel --url http://localhost:8000`) and set `PUBLIC_BASE_URL` to it. Carousels allow 2–10 JPEGs. The API is limited to 50 posts per 24 h.
- **TikTok:** your app needs Login Kit + Content Posting API with the `video.upload` scope, and the redirect URI must match exactly. Until the app passes TikTok's review, only the developer and up to 5 test users can authorize it. Photo posts use `PULL_FROM_URL`, so the media domain must be verified in the TikTok developer portal. Inbox uploads aren't affected by the `SELF_ONLY` restriction on unaudited Direct Post apps, because you publish from the app yourself.
- **Scraping:** Apify actors are third-party scrapers. Respect TikTok's and Instagram's terms and use the data for research only. The Playwright fallback is deliberately a stub; see the docstring in `discovery.py`.
- **HEIC photos** from iPhones work when FFmpeg can decode them. For carousels, export as JPEG, or `pip install pillow-heif` and register it.
