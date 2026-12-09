import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ChevronDown, Copy, ExternalLink, Eye, Heart, MessageCircle, Music2, RefreshCw, Share2, Wand2, Zap } from 'lucide-react'
import { fmt } from '../api'
import { Button, Card, CopyButton, HashtagPills, PlatformTag, cx } from './ui'

function velocityTone(v) {
  if (v >= 20) return 'from-emerald-400 to-teal-300 text-zinc-950'
  if (v >= 5) return 'from-indigo-400 to-violet-400 text-zinc-950'
  return 'from-zinc-600 to-zinc-500 text-white'
}

function AuditSection({ label, children }) {
  return (
    <div>
      <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-emerald-400/80">{label}</p>
      <div className="text-sm leading-relaxed text-zinc-300">{children}</div>
    </div>
  )
}

export default function BenchmarkCard({ bm, onReaudit, reauditing }) {
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()
  const audit = bm.audit_json

  return (
    <Card className="flex flex-col overflow-hidden">
      <div className="relative aspect-[4/5] bg-zinc-900">
        {bm.cover_url ? (
          <img src={bm.cover_url} alt="" loading="lazy" referrerPolicy="no-referrer" className="size-full object-cover" />
        ) : (
          <div className="grid size-full place-items-center text-zinc-600">No preview</div>
        )}
        <div className="absolute inset-x-0 top-0 flex items-start justify-between p-3">
          <PlatformTag platform={bm.platform} />
          <span
            className={cx('flex items-center gap-1 rounded-full bg-gradient-to-r px-2.5 py-1 text-xs font-bold shadow-lg', velocityTone(bm.engagement_velocity))}
            title="Engagement velocity: views relative to follower base, boosted by share/save rate"
          >
            <Zap className="size-3.5" fill="currentColor" />
            {bm.engagement_velocity.toFixed(1)}x
          </span>
        </div>
        <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-zinc-950 via-zinc-950/70 to-transparent p-3 pt-10">
          <div className="flex gap-3 text-xs text-zinc-200">
            <span className="flex items-center gap-1"><Eye className="size-3.5" />{fmt(bm.views)}</span>
            <span className="flex items-center gap-1"><Heart className="size-3.5" />{fmt(bm.likes)}</span>
            <span className="flex items-center gap-1"><MessageCircle className="size-3.5" />{fmt(bm.comments)}</span>
            <span className="flex items-center gap-1"><Share2 className="size-3.5" />{fmt(bm.shares)}</span>
          </div>
        </div>
      </div>

      <div className="flex flex-1 flex-col gap-3 p-4">
        {bm.audio_title && (
          <div className="flex items-center gap-2 rounded-lg bg-indigo-500/10 px-2.5 py-1.5 text-xs text-indigo-200 ring-1 ring-indigo-500/20">
            <Music2 className="size-3.5 shrink-0" />
            <span className="truncate">{bm.audio_title}</span>
          </div>
        )}
        <p className="line-clamp-2 text-sm text-zinc-400">{bm.caption || 'No caption'}</p>
        <p className="text-xs text-zinc-500">
          #{bm.niche_tag} · {fmt(bm.creator_followers)} followers
        </p>

        {audit ? (
          <button
            onClick={() => setOpen((o) => !o)}
            className="flex items-center justify-between rounded-lg bg-zinc-800/60 px-3 py-2 text-sm font-medium text-zinc-200 hover:bg-zinc-800"
          >
            <span className="flex items-center gap-2"><Wand2 className="size-4 text-emerald-400" />AI Audit Breakdown</span>
            <ChevronDown className={cx('size-4 transition', open && 'rotate-180')} />
          </button>
        ) : (
          <Button icon={RefreshCw} loading={reauditing} onClick={() => onReaudit(bm.id)} className="w-full">
            Run AI audit
          </Button>
        )}

        {open && audit && (
          <div className="space-y-4 rounded-xl border border-zinc-800 bg-zinc-950/60 p-3">
            <AuditSection label="Visual hook (0–3s)">{audit.visual_hook}</AuditSection>
            <AuditSection label="Wording formula">
              <div className="flex items-start justify-between gap-2">
                <span className="font-mono text-[13px] text-zinc-200">{audit.wording_formula}</span>
                <CopyButton text={audit.wording_formula} />
              </div>
            </AuditSection>
            <AuditSection label="Hashtag mix">
              <HashtagPills tags={audit.hashtag_mix || []} />
            </AuditSection>
            <AuditSection label="Audio pattern">{audit.audio_pattern}</AuditSection>
            {audit.replication_steps?.length > 0 && (
              <AuditSection label="Replication steps">
                <ol className="list-decimal space-y-1 pl-4">
                  {audit.replication_steps.map((s, i) => <li key={i}>{s}</li>)}
                </ol>
              </AuditSection>
            )}
            <div className="flex items-center justify-between">
              <span className="text-[11px] text-zinc-600">source: {audit.source}</span>
              <button onClick={() => onReaudit(bm.id)} className="flex items-center gap-1 text-xs text-zinc-500 hover:text-zinc-300">
                <RefreshCw className={cx('size-3', reauditing && 'animate-spin')} /> Re-audit
              </button>
            </div>
          </div>
        )}

        <div className="mt-auto flex gap-2 pt-1">
          <Button variant="primary" icon={Copy} className="flex-1" onClick={() => navigate(`/studio?benchmark=${bm.id}`)}>
            Clone Formula
          </Button>
          <a href={bm.source_url} target="_blank" rel="noreferrer" title="Open original">
            <Button icon={ExternalLink} />
          </a>
        </div>
      </div>
    </Card>
  )
}
