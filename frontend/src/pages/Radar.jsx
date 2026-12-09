import { useCallback, useEffect, useRef, useState } from 'react'
import { Loader2, Radar as RadarIcon, Search } from 'lucide-react'
import { api } from '../api'
import BenchmarkCard from '../components/BenchmarkCard'
import PageHeader from '../components/PageHeader'
import { Button, Empty, ErrorBanner, Segmented } from '../components/ui'

const PLATFORMS = [
  { value: 'tiktok', label: 'TikTok' },
  { value: 'instagram', label: 'Instagram' },
  { value: 'both', label: 'Both' },
]
const SUGGESTIONS = ['#christmaslights', '#holidaylighting', '#permanentlighting', '#roofing', '#landscaping']

export default function Radar() {
  const [tag, setTag] = useState('')
  const [platform, setPlatform] = useState('tiktok')
  const [job, setJob] = useState(null)
  const [benchmarks, setBenchmarks] = useState([])
  const [filterNiche, setFilterNiche] = useState('')
  const [auditedOnly, setAuditedOnly] = useState(false)
  const [loading, setLoading] = useState(true)
  const [reauditing, setReauditing] = useState(null)
  const [error, setError] = useState('')
  const pollRef = useRef(null)

  const load = useCallback(async () => {
    try {
      setBenchmarks(await api.benchmarks({ platform, niche: filterNiche, audited_only: auditedOnly || undefined }))
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [platform, filterNiche, auditedOnly])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => () => clearInterval(pollRef.current), [])

  async function scan(e) {
    e?.preventDefault()
    if (!tag.trim()) return
    setError('')
    try {
      const j = await api.scan(tag.trim(), platform)
      setJob(j)
      setFilterNiche(tag.trim().replace(/^#/, '').toLowerCase())
      clearInterval(pollRef.current)
      pollRef.current = setInterval(async () => {
        try {
          const s = await api.scanStatus(j.job_id)
          setJob(s)
          if (s.benchmark_ids.length) load()
          if (s.status === 'done' || s.status === 'error') {
            clearInterval(pollRef.current)
            if (s.status === 'error') setError(s.message)
            load()
          }
        } catch (err) {
          clearInterval(pollRef.current)
          setError(err.message)
        }
      }, 3000)
    } catch (err) {
      setError(err.message)
    }
  }

  async function reaudit(id) {
    setReauditing(id)
    try {
      const updated = await api.reaudit(id)
      setBenchmarks((list) => list.map((b) => (b.id === id ? updated : b)))
    } catch (e) {
      setError(e.message)
    } finally {
      setReauditing(null)
    }
  }

  const scanning = job && (job.status === 'queued' || job.status === 'running')

  return (
    <div>
      <PageHeader title="Algorithm Radar" subtitle="Find outlier posts in your niche and reverse-engineer why they went viral." />

      <form onSubmit={scan} className="mb-4 flex flex-col gap-3 rounded-2xl border border-zinc-800 bg-zinc-900/60 p-4 lg:flex-row lg:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-zinc-500" />
          <input
            value={tag}
            onChange={(e) => setTag(e.target.value)}
            placeholder="#christmaslights, #holidaylighting…"
            className="w-full rounded-lg border border-zinc-800 bg-zinc-950 py-2.5 pl-9 pr-3 text-sm placeholder:text-zinc-600 focus:border-emerald-500/50 focus:outline-none"
          />
        </div>
        <Segmented value={platform} onChange={setPlatform} options={PLATFORMS} />
        <Button type="submit" variant="primary" icon={RadarIcon} loading={scanning} disabled={!tag.trim()}>
          {scanning ? 'Scanning…' : 'Scan Algorithm'}
        </Button>
      </form>

      <div className="mb-6 flex flex-wrap items-center gap-2 text-xs">
        {SUGGESTIONS.map((s) => (
          <button key={s} onClick={() => setTag(s)} className="rounded-full bg-zinc-900 px-2.5 py-1 text-zinc-400 ring-1 ring-zinc-800 hover:text-zinc-200">
            {s}
          </button>
        ))}
        <span className="mx-2 h-4 w-px bg-zinc-800" />
        {filterNiche && (
          <button onClick={() => setFilterNiche('')} className="rounded-full bg-emerald-500/10 px-2.5 py-1 text-emerald-300 ring-1 ring-emerald-500/30">
            #{filterNiche} ✕
          </button>
        )}
        <label className="flex items-center gap-1.5 text-zinc-400">
          <input type="checkbox" checked={auditedOnly} onChange={(e) => setAuditedOnly(e.target.checked)} className="accent-emerald-500" />
          Audited only
        </label>
      </div>

      {job && (
        <div className="mb-6 flex items-center gap-3 rounded-xl border border-indigo-500/20 bg-indigo-500/5 px-4 py-3 text-sm text-indigo-200">
          {scanning && <Loader2 className="size-4 animate-spin" />}
          <span>{job.message || job.status}</span>
          <span className="ml-auto text-xs text-indigo-300/60">
            {job.benchmark_ids.length} found · {job.audited_ids.length} audited
          </span>
        </div>
      )}

      <div className="mb-6">
        <ErrorBanner error={error} onClose={() => setError('')} />
      </div>

      {loading ? (
        <div className="grid place-items-center py-24 text-zinc-500"><Loader2 className="size-6 animate-spin" /></div>
      ) : benchmarks.length === 0 ? (
        <Empty icon={RadarIcon} title="No viral benchmarks yet">
          Enter a niche hashtag and hit <b>Scan Algorithm</b>. The radar scrapes recent posts, ranks them by engagement velocity, and AI-audits the top outliers.
        </Empty>
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {benchmarks.map((bm) => (
            <BenchmarkCard key={bm.id} bm={bm} onReaudit={reaudit} reauditing={reauditing === bm.id} />
          ))}
        </div>
      )}
    </div>
  )
}
