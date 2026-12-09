import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  BarChart3, CalendarDays, ChevronLeft, ChevronRight, ExternalLink, Inbox, List, Loader2, Music2, Send, Trash2,
} from 'lucide-react'
import { api, fmt, parseDate, toLocalInput } from '../api'
import PageHeader from '../components/PageHeader'
import { Button, Card, Empty, ErrorBanner, MediaThumb, PlatformTag, Segmented, StatusPill, cx } from '../components/ui'

const FILTERS = ['all', 'draft', 'scheduled', 'published', 'failed']

function firstMedia(item) {
  const m = item.media_urls || {}
  return (m.instagram || m.tiktok || [])[0]
}

function QueueRow({ item, onChange, onError }) {
  const [busy, setBusy] = useState('')
  const [schedule, setSchedule] = useState(toLocalInput(item.scheduled_at))
  const [stats, setStats] = useState(null)
  const ids = item.platform_post_ids || {}
  const wantsTikTok = item.platform !== 'instagram'
  const wantsIG = item.platform !== 'tiktok'

  async function run(key, fn) {
    setBusy(key)
    try {
      const res = await fn()
      if (res && res.id === item.id) onChange(res)
    } catch (e) {
      onError(e.message)
    } finally {
      setBusy('')
    }
  }

  return (
    <Card className="flex flex-col gap-4 p-4 md:flex-row">
      <MediaThumb url={firstMedia(item)} className="h-40 w-full shrink-0 rounded-lg md:h-36 md:w-24" />
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <p className="mr-1 font-medium">{item.title}</p>
          <StatusPill status={item.status} />
          <PlatformTag platform={item.platform} />
          <span className="text-xs capitalize text-zinc-500">{item.post_type}</span>
          {ids.tiktok && <span className="rounded-md bg-zinc-800 px-2 py-0.5 text-[11px] text-zinc-300">In TikTok inbox</span>}
          {ids.instagram && <span className="rounded-md bg-fuchsia-500/10 px-2 py-0.5 text-[11px] text-fuchsia-300">Live on IG</span>}
        </div>
        <p className="line-clamp-2 text-sm text-zinc-400">{item.caption}</p>
        {item.recommended_song && (
          <p className="flex items-center gap-1.5 text-xs text-indigo-300"><Music2 className="size-3.5" />{item.recommended_song}</p>
        )}
        {item.last_error && <p className="whitespace-pre-wrap rounded-md bg-rose-500/10 px-2 py-1 text-xs text-rose-300">{item.last_error}</p>}
        {stats && (
          <p className="text-xs text-zinc-400">
            IG stats: {fmt(stats.views)} views · {fmt(stats.likes)} likes · {fmt(stats.comments)} comments · {fmt(stats.shares)} shares
          </p>
        )}
        <div className="flex flex-wrap items-center gap-2 pt-1">
          <input
            type="datetime-local"
            value={schedule}
            onChange={(e) => setSchedule(e.target.value)}
            className="rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs focus:outline-none"
          />
          <Button
            className="px-2.5 py-1.5 text-xs"
            loading={busy === 'schedule'}
            disabled={!schedule}
            onClick={() => run('schedule', () => api.patchQueue(item.id, { scheduled_at: new Date(schedule).toISOString(), status: 'scheduled' }))}
          >
            {item.status === 'scheduled' ? 'Reschedule' : 'Schedule'}
          </Button>
          {item.status === 'scheduled' && (
            <Button className="px-2.5 py-1.5 text-xs" loading={busy === 'unschedule'} onClick={() => run('unschedule', () => api.patchQueue(item.id, { status: 'draft' }))}>
              Unschedule
            </Button>
          )}
          {item.status === 'failed' && (
            <Button className="px-2.5 py-1.5 text-xs" loading={busy === 'reset'} onClick={() => run('reset', () => api.patchQueue(item.id, { status: 'draft' }))}>
              Reset to draft
            </Button>
          )}
        </div>
      </div>
      <div className="flex shrink-0 flex-row flex-wrap gap-2 md:w-52 md:flex-col">
        {wantsTikTok && (
          <Button icon={Inbox} loading={busy === 'tiktok'} onClick={() => run('tiktok', () => api.publish(item.id, 'tiktok'))}>
            Push to TikTok Drafts
          </Button>
        )}
        {wantsIG && (
          <Button variant="indigo" icon={Send} loading={busy === 'instagram'} onClick={() => run('instagram', () => api.publish(item.id, 'instagram'))}>
            Publish to Instagram
          </Button>
        )}
        {ids.instagram && (
          <Button
            icon={BarChart3}
            loading={busy === 'stats'}
            onClick={() => run('stats', async () => setStats(await api.syncAnalytics(item.id)))}
          >
            Sync stats
          </Button>
        )}
        <div className="flex gap-2">
          {item.published_url && (
            <a href={item.published_url} target="_blank" rel="noreferrer" className="flex-1">
              <Button icon={ExternalLink} className="w-full">View</Button>
            </a>
          )}
          <Button
            variant="danger"
            icon={Trash2}
            loading={busy === 'delete'}
            onClick={() => confirm('Delete this post from the queue?') && run('delete', async () => { await api.deleteQueue(item.id); onChange(null, item.id) })}
          />
        </div>
      </div>
    </Card>
  )
}

function CalendarView({ items }) {
  const [cursor, setCursor] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1) })
  const days = useMemo(() => {
    const start = new Date(cursor)
    start.setDate(1 - start.getDay())
    return Array.from({ length: 42 }, (_, i) => new Date(start.getFullYear(), start.getMonth(), start.getDate() + i))
  }, [cursor])
  const byDay = useMemo(() => {
    const map = {}
    for (const it of items) {
      const d = parseDate(it.scheduled_at || it.created_at)
      const key = d.toDateString()
      ;(map[key] ||= []).push({ ...it, _d: d })
    }
    return map
  }, [items])
  const today = new Date().toDateString()
  const dot = { draft: 'bg-zinc-500', scheduled: 'bg-indigo-400', published: 'bg-emerald-400', failed: 'bg-rose-400' }

  return (
    <Card className="p-4">
      <div className="mb-4 flex items-center justify-between">
        <p className="font-medium">{cursor.toLocaleString(undefined, { month: 'long', year: 'numeric' })}</p>
        <div className="flex gap-1">
          <Button icon={ChevronLeft} onClick={() => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() - 1, 1))} />
          <Button onClick={() => { const d = new Date(); setCursor(new Date(d.getFullYear(), d.getMonth(), 1)) }}>Today</Button>
          <Button icon={ChevronRight} onClick={() => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() + 1, 1))} />
        </div>
      </div>
      <div className="grid grid-cols-7 gap-px overflow-hidden rounded-xl bg-zinc-800 text-xs">
        {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map((d) => (
          <div key={d} className="bg-zinc-900 px-2 py-1.5 font-medium text-zinc-500">{d}</div>
        ))}
        {days.map((d) => {
          const list = byDay[d.toDateString()] || []
          return (
            <div key={d.toISOString()} className={cx('min-h-24 bg-zinc-950 p-1.5', d.getMonth() !== cursor.getMonth() && 'opacity-40')}>
              <p className={cx('mb-1 grid size-6 place-items-center rounded-full', d.toDateString() === today ? 'bg-emerald-500 font-bold text-zinc-950' : 'text-zinc-400')}>
                {d.getDate()}
              </p>
              <div className="space-y-1">
                {list.slice(0, 3).map((it) => (
                  <div key={it.id} className="flex items-center gap-1 truncate rounded bg-zinc-900 px-1.5 py-0.5" title={it.title}>
                    <span className={cx('size-1.5 shrink-0 rounded-full', dot[it.status])} />
                    <span className="truncate text-zinc-300">
                      {it.scheduled_at && it._d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })} {it.title}
                    </span>
                  </div>
                ))}
                {list.length > 3 && <p className="px-1 text-zinc-500">+{list.length - 3} more</p>}
              </div>
            </div>
          )
        })}
      </div>
      <p className="mt-3 text-xs text-zinc-500">Drafts appear on the day they were created; scheduled posts at their publish time.</p>
    </Card>
  )
}

export default function Queue({ authStatus }) {
  const [items, setItems] = useState([])
  const [filter, setFilter] = useState('all')
  const [view, setView] = useState('list')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [params, setParams] = useSearchParams()
  const tiktokParam = params.get('tiktok')

  const load = useCallback(async () => {
    try {
      setItems(await api.queue())
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const filtered = filter === 'all' ? items : items.filter((i) => i.status === filter)
  const counts = useMemo(() => Object.fromEntries(FILTERS.map((f) => [f, f === 'all' ? items.length : items.filter((i) => i.status === f).length])), [items])

  function onChange(updated, removedId) {
    if (removedId) setItems((l) => l.filter((i) => i.id !== removedId))
    else setItems((l) => l.map((i) => (i.id === updated.id ? updated : i)))
  }

  const tiktok = authStatus?.tiktok

  return (
    <div>
      <PageHeader title="Content Calendar & Queue" subtitle="Review, schedule and ship your posts.">
        <Segmented
          value={view}
          onChange={setView}
          options={[
            { value: 'list', label: <span className="flex items-center gap-1.5"><List className="size-4" />List</span> },
            { value: 'calendar', label: <span className="flex items-center gap-1.5"><CalendarDays className="size-4" />Calendar</span> },
          ]}
        />
      </PageHeader>

      {tiktokParam && (
        <div className={cx('mb-4 flex items-center justify-between rounded-xl px-4 py-3 text-sm', tiktokParam === 'connected' ? 'bg-emerald-500/10 text-emerald-200' : 'bg-rose-500/10 text-rose-200')}>
          {tiktokParam === 'connected' ? 'TikTok account connected.' : 'TikTok connection failed. Check client key, secret and redirect URI.'}
          <button onClick={() => setParams({})}>✕</button>
        </div>
      )}

      {tiktok && tiktok.configured && !tiktok.connected && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-zinc-800 bg-zinc-900/60 px-4 py-3 text-sm">
          <span className="text-zinc-300">Connect your TikTok account to push videos straight to your TikTok drafts.</span>
          <a href={api.tiktokLoginUrl}><Button variant="primary">Connect TikTok</Button></a>
        </div>
      )}

      <div className="mb-5 flex flex-wrap gap-2">
        {FILTERS.map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={cx(
              'rounded-full px-3 py-1 text-sm capitalize ring-1 transition',
              filter === f ? 'bg-zinc-100 text-zinc-900 ring-zinc-100' : 'text-zinc-400 ring-zinc-800 hover:text-zinc-200',
            )}
          >
            {f} <span className="ml-1 opacity-60">{counts[f]}</span>
          </button>
        ))}
      </div>

      <div className="mb-4"><ErrorBanner error={error} onClose={() => setError('')} /></div>

      {loading ? (
        <div className="grid place-items-center py-24 text-zinc-500"><Loader2 className="size-6 animate-spin" /></div>
      ) : view === 'calendar' ? (
        <CalendarView items={filtered} />
      ) : filtered.length === 0 ? (
        <Empty icon={Inbox} title={filter === 'all' ? 'Queue is empty' : `No ${filter} posts`}>
          Generate a post in the AI Content Studio and it will land here as a draft.
        </Empty>
      ) : (
        <div className="space-y-3">
          {filtered.map((item) => (
            <QueueRow key={item.id} item={item} onChange={onChange} onError={setError} />
          ))}
        </div>
      )}
    </div>
  )
}
