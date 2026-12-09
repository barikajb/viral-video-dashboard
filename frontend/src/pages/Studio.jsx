import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { CalendarClock, Film, ImagePlus, Images, Loader2, Music2, Save, Sparkles, Upload, X, Zap } from 'lucide-react'
import { api, toLocalInput } from '../api'
import PageHeader from '../components/PageHeader'
import { Button, Card, CopyButton, Empty, ErrorBanner, HashtagPills, Segmented, cx } from '../components/ui'

const STAGES = ['Uploading media…', 'Writing hooks & captions…', 'Rendering with FFmpeg…', 'Almost there…']

function FilePreview({ file, onRemove }) {
  const [url, setUrl] = useState('')
  useEffect(() => {
    const u = URL.createObjectURL(file)
    setUrl(u)
    return () => URL.revokeObjectURL(u)
  }, [file])
  if (!url) return <div className="aspect-square rounded-lg bg-zinc-800" />
  const isVideo = file.type.startsWith('video')
  return (
    <div className="group relative aspect-square overflow-hidden rounded-lg bg-zinc-800">
      {isVideo ? <video src={url} muted className="size-full object-cover" /> : <img src={url} alt="" className="size-full object-cover" />}
      {isVideo && <Film className="absolute bottom-1.5 left-1.5 size-4 text-white drop-shadow" />}
      <button
        onClick={onRemove}
        className="absolute right-1 top-1 rounded-full bg-zinc-950/80 p-1 opacity-0 transition group-hover:opacity-100"
      >
        <X className="size-3" />
      </button>
    </div>
  )
}

function Preview({ item }) {
  const keys = Object.keys(item.media_urls || {})
  const [tab, setTab] = useState(keys[0])
  const urls = item.media_urls?.[tab] || []
  if (!urls.length) return null
  return (
    <div>
      {item.post_type === 'carousel' && keys.length > 1 && (
        <div className="mb-3">
          <Segmented
            value={tab}
            onChange={setTab}
            options={keys.map((k) => ({ value: k, label: k === 'instagram' ? 'Instagram 4:5' : 'TikTok 9:16' }))}
          />
        </div>
      )}
      {item.post_type === 'video' ? (
        <video src={urls[0]} controls playsInline className="mx-auto aspect-[9/16] max-h-[560px] rounded-xl bg-black" />
      ) : (
        <div className="flex snap-x snap-mandatory gap-3 overflow-x-auto pb-2">
          {urls.map((u) => (
            <img
              key={u}
              src={u}
              alt=""
              className={cx('h-[440px] snap-center rounded-xl object-cover', tab === 'instagram' ? 'aspect-[4/5]' : 'aspect-[9/16]')}
            />
          ))}
        </div>
      )}
    </div>
  )
}

export default function Studio() {
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const benchmarkId = params.get('benchmark')

  const [benchmark, setBenchmark] = useState(null)
  const [files, setFiles] = useState([])
  const [postType, setPostType] = useState('video')
  const [platform, setPlatform] = useState('both')
  const [notes, setNotes] = useState('')
  const [voiceover, setVoiceover] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [stage, setStage] = useState(0)
  const [error, setError] = useState('')
  const [dragOver, setDragOver] = useState(false)

  const [item, setItem] = useState(null)
  const [caption, setCaption] = useState('')
  const [hashtags, setHashtags] = useState([])
  const [title, setTitle] = useState('')
  const [scheduleAt, setScheduleAt] = useState('')
  const [saving, setSaving] = useState('')

  useEffect(() => {
    if (!benchmarkId) return setBenchmark(null)
    api.benchmark(benchmarkId).then(setBenchmark).catch((e) => setError(e.message))
  }, [benchmarkId])

  useEffect(() => {
    if (!generating) return
    setStage(0)
    const t = setInterval(() => setStage((s) => Math.min(s + 1, STAGES.length - 1)), 6000)
    return () => clearInterval(t)
  }, [generating])

  function addFiles(list) {
    const ok = [...list].filter((f) => f.type.startsWith('image') || f.type.startsWith('video') || /\.(heic|heif)$/i.test(f.name))
    setFiles((prev) => [...prev, ...ok].slice(0, 20))
  }

  async function generate() {
    if (!files.length) return setError('Upload at least one photo or clip first.')
    setError('')
    setGenerating(true)
    const form = new FormData()
    files.forEach((f) => form.append('files', f))
    form.append('post_type', postType)
    form.append('platform', platform)
    form.append('topic_notes', notes)
    form.append('voiceover', voiceover)
    if (benchmarkId) form.append('benchmark_id', benchmarkId)
    try {
      const res = await api.generate(form)
      setItem(res)
      setCaption(res.caption || '')
      setHashtags(res.hashtags || [])
      setTitle(res.title || '')
      setScheduleAt('')
    } catch (e) {
      setError(e.message)
    } finally {
      setGenerating(false)
    }
  }

  async function save(schedule) {
    if (!item) return
    if (schedule && !scheduleAt) return setError('Pick a date & time to schedule.')
    setSaving(schedule ? 'schedule' : 'save')
    try {
      const body = { title, caption, hashtags }
      if (schedule) Object.assign(body, { scheduled_at: new Date(scheduleAt).toISOString(), status: 'scheduled' })
      await api.patchQueue(item.id, body)
      navigate('/queue')
    } catch (e) {
      setError(e.message)
    } finally {
      setSaving('')
    }
  }

  const v = item?.variations || {}

  return (
    <div>
      <PageHeader title="AI Content Studio" subtitle="Turn raw job-site footage into a post built on a proven viral formula." />

      {benchmark && (
        <div className="mb-6 flex items-center gap-4 rounded-2xl border border-emerald-500/20 bg-emerald-500/5 p-3">
          {benchmark.cover_url && <img src={benchmark.cover_url} alt="" className="size-14 rounded-lg object-cover" />}
          <div className="min-w-0 flex-1">
            <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-emerald-400">
              <Zap className="size-3.5" fill="currentColor" /> Cloning formula · {benchmark.engagement_velocity.toFixed(1)}x velocity
            </p>
            <p className="mt-0.5 truncate text-sm text-zinc-300">
              {benchmark.audit_json?.wording_formula || benchmark.caption || benchmark.source_url}
            </p>
          </div>
          <button onClick={() => setParams({})} className="rounded-lg p-2 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200" title="Remove blueprint">
            <X className="size-4" />
          </button>
        </div>
      )}

      <div className="mb-6"><ErrorBanner error={error} onClose={() => setError('')} /></div>

      <div className="grid gap-6 lg:grid-cols-[400px_1fr]">
        {/* ---------------- left: inputs */}
        <Card className="h-fit space-y-5 p-5">
          <label
            onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => { e.preventDefault(); setDragOver(false); addFiles(e.dataTransfer.files) }}
            className={cx(
              'flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-8 text-center transition',
              dragOver ? 'border-emerald-400 bg-emerald-500/5' : 'border-zinc-700 hover:border-zinc-500',
            )}
          >
            <Upload className="mb-2 size-6 text-zinc-500" />
            <span className="text-sm font-medium">Drop job-site photos & clips</span>
            <span className="mt-1 text-xs text-zinc-500">JPG, PNG, HEIC, MP4, MOV · up to 20 files</span>
            <input type="file" multiple accept="image/*,video/*,.heic,.heif" className="hidden" onChange={(e) => { addFiles(e.target.files); e.target.value = '' }} />
          </label>

          {files.length > 0 && (
            <div className="grid grid-cols-4 gap-2">
              {files.map((f, i) => (
                <FilePreview key={`${f.name}-${i}`} file={f} onRemove={() => setFiles((l) => l.filter((_, j) => j !== i))} />
              ))}
            </div>
          )}

          <div className="space-y-2">
            <p className="text-xs font-medium text-zinc-400">Format</p>
            <Segmented
              value={postType}
              onChange={setPostType}
              options={[{ value: 'video', label: 'Video (9:16)' }, { value: 'carousel', label: 'Carousel' }]}
            />
          </div>
          <div className="space-y-2">
            <p className="text-xs font-medium text-zinc-400">Platform</p>
            <Segmented
              value={platform}
              onChange={setPlatform}
              options={[{ value: 'both', label: 'Both' }, { value: 'tiktok', label: 'TikTok' }, { value: 'instagram', label: 'Instagram' }]}
            />
          </div>
          <div className="space-y-2">
            <p className="text-xs font-medium text-zinc-400">Context notes</p>
            <textarea
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              rows={4}
              placeholder="e.g. Warm-white permanent LED install on a 2-story colonial in Tampa, 3 hours, homeowner surprised her kids…"
              className="w-full resize-none rounded-lg border border-zinc-800 bg-zinc-950 p-3 text-sm placeholder:text-zinc-600 focus:border-emerald-500/50 focus:outline-none"
            />
          </div>
          {postType === 'video' && (
            <label className="flex items-center gap-2 text-sm text-zinc-300">
              <input type="checkbox" checked={voiceover} onChange={(e) => setVoiceover(e.target.checked)} className="accent-emerald-500" />
              Add AI voiceover (Edge-TTS)
            </label>
          )}
          <Button variant="primary" icon={Sparkles} loading={generating} onClick={generate} className="w-full py-2.5">
            {generating ? STAGES[stage] : 'Generate Post'}
          </Button>
        </Card>

        {/* ---------------- right: output */}
        <div className="min-w-0">
          {generating ? (
            <Card className="grid min-h-[480px] place-items-center">
              <div className="text-center">
                <Loader2 className="mx-auto mb-3 size-8 animate-spin text-emerald-400" />
                <p className="text-sm text-zinc-300">{STAGES[stage]}</p>
                <p className="mt-1 text-xs text-zinc-500">Video renders can take a minute or two.</p>
              </div>
            </Card>
          ) : !item ? (
            <Empty icon={postType === 'video' ? Film : Images} title="Your post will appear here">
              Upload footage, pick a format and hit <b>Generate Post</b>. Use <b>Clone Formula</b> on the Radar to build on a viral benchmark.
            </Empty>
          ) : (
            <div className="grid gap-6 xl:grid-cols-[minmax(0,320px)_1fr]">
              <Card className="p-4">
                <Preview key={item.id} item={item} />
              </Card>

              <div className="space-y-5">
                <Card className="flex items-start gap-3 border-indigo-500/30 bg-gradient-to-br from-indigo-500/15 to-emerald-500/5 p-4">
                  <div className="grid size-10 shrink-0 place-items-center rounded-full bg-indigo-500/20 ring-1 ring-indigo-400/40">
                    <Music2 className="size-5 text-indigo-300" />
                  </div>
                  <div className="min-w-0">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-indigo-300">Recommended trending audio</p>
                    <p className="mt-0.5 font-medium text-white">{item.recommended_song}</p>
                    {v.audio_reason && <p className="mt-1 text-xs text-zinc-400">{v.audio_reason}</p>}
                    <p className="mt-1 text-[11px] text-zinc-500">Cuts timed to {v.bpm || 120} BPM · add the sound in-app after pushing to TikTok drafts</p>
                  </div>
                </Card>

                <Card className="space-y-3 p-4">
                  <div className="flex items-center justify-between">
                    <p className="text-sm font-medium">Hook variations</p>
                    <span className="text-[11px] text-zinc-500">#1 is burned into the render</span>
                  </div>
                  {(v.hooks || []).map((h, i) => (
                    <div key={i} className={cx('flex items-center justify-between gap-3 rounded-lg px-3 py-2 text-sm', i === 0 ? 'bg-emerald-500/10 ring-1 ring-emerald-500/30' : 'bg-zinc-800/50')}>
                      <span className="font-medium">{h}</span>
                      <CopyButton text={h} />
                    </div>
                  ))}
                </Card>

                <Card className="space-y-3 p-4">
                  <p className="text-sm font-medium">Caption</p>
                  <div className="flex flex-wrap gap-2">
                    {(v.captions || []).map((c, i) => (
                      <button
                        key={i}
                        onClick={() => setCaption(c)}
                        className={cx('rounded-md px-2.5 py-1 text-xs ring-1', caption === c ? 'bg-emerald-500/15 text-emerald-200 ring-emerald-500/40' : 'text-zinc-400 ring-zinc-700 hover:text-zinc-200')}
                      >
                        Variation {i + 1}
                      </button>
                    ))}
                  </div>
                  <textarea
                    value={caption}
                    onChange={(e) => setCaption(e.target.value)}
                    rows={6}
                    className="w-full resize-y rounded-lg border border-zinc-800 bg-zinc-950 p-3 text-sm focus:border-emerald-500/50 focus:outline-none"
                  />
                  <div className="flex justify-end">
                    <CopyButton text={`${caption}\n\n${hashtags.join(' ')}`} label="Copy caption + hashtags" />
                  </div>
                </Card>

                <Card className="space-y-3 p-4">
                  <div className="flex items-center justify-between">
                    <p className="text-sm font-medium">Hashtags <span className="text-zinc-500">({hashtags.length})</span></p>
                    <CopyButton text={hashtags.join(' ')} label="Copy all" />
                  </div>
                  <HashtagPills tags={hashtags} />
                  <input
                    placeholder="Add hashtag and press Enter"
                    onKeyDown={(e) => {
                      if (e.key !== 'Enter') return
                      const t = e.currentTarget.value.trim().replace(/^#?/, '#')
                      if (t.length > 1 && !hashtags.includes(t)) setHashtags([...hashtags, t])
                      e.currentTarget.value = ''
                    }}
                    className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm placeholder:text-zinc-600 focus:outline-none"
                  />
                  {hashtags.length > 0 && (
                    <button onClick={() => setHashtags(hashtags.slice(0, -1))} className="text-xs text-zinc-500 hover:text-zinc-300">
                      Remove last
                    </button>
                  )}
                </Card>

                <Card className="space-y-3 p-4">
                  <input
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="Internal title"
                    className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm focus:outline-none"
                  />
                  <div className="flex flex-wrap items-center gap-2">
                    <Button variant="primary" icon={Save} loading={saving === 'save'} onClick={() => save(false)}>
                      Save to Queue
                    </Button>
                    <input
                      type="datetime-local"
                      value={scheduleAt}
                      min={toLocalInput(new Date().toISOString())}
                      onChange={(e) => setScheduleAt(e.target.value)}
                      className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm focus:outline-none"
                    />
                    <Button variant="indigo" icon={CalendarClock} loading={saving === 'schedule'} onClick={() => save(true)}>
                      Schedule
                    </Button>
                  </div>
                </Card>
              </div>
            </div>
          )}
        </div>
      </div>
      <p className="mt-6 flex items-center gap-1.5 text-xs text-zinc-600">
        <ImagePlus className="size-3.5" /> Photos get a slow Ken Burns zoom; clips are trimmed to the beat grid.
      </p>
    </div>
  )
}
