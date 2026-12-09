import { useState } from 'react'
import { Check, Copy, Loader2 } from 'lucide-react'
import { copyText } from '../api'

const cx = (...c) => c.filter(Boolean).join(' ')
export { cx }

const variants = {
  primary: 'bg-emerald-500 text-zinc-950 hover:bg-emerald-400 disabled:bg-emerald-500/40',
  indigo: 'bg-indigo-500 text-white hover:bg-indigo-400 disabled:bg-indigo-500/40',
  ghost: 'bg-zinc-900 text-zinc-200 ring-1 ring-zinc-800 hover:bg-zinc-800 disabled:opacity-50',
  danger: 'bg-transparent text-rose-400 ring-1 ring-rose-500/30 hover:bg-rose-500/10 disabled:opacity-50',
}

export function Button({ variant = 'ghost', loading, icon: Icon, className, children, ...props }) {
  return (
    <button
      className={cx(
        'inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition',
        'disabled:cursor-not-allowed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400/60',
        variants[variant],
        className,
      )}
      disabled={loading || props.disabled}
      {...props}
    >
      {loading ? <Loader2 className="size-4 animate-spin" /> : Icon ? <Icon className="size-4" /> : null}
      {children}
    </button>
  )
}

export function Card({ className, children }) {
  return <div className={cx('rounded-2xl border border-zinc-800/80 bg-zinc-900/60', className)}>{children}</div>
}

export function Segmented({ value, onChange, options }) {
  return (
    <div className="inline-flex rounded-lg bg-zinc-900 p-1 ring-1 ring-zinc-800">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          onClick={() => onChange(o.value)}
          className={cx(
            'rounded-md px-3 py-1.5 text-sm font-medium transition',
            value === o.value ? 'bg-zinc-700 text-white shadow' : 'text-zinc-400 hover:text-zinc-200',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function PlatformTag({ platform }) {
  const map = {
    tiktok: 'bg-zinc-800 text-zinc-100 ring-zinc-700',
    instagram: 'bg-fuchsia-500/10 text-fuchsia-300 ring-fuchsia-500/30',
    both: 'bg-indigo-500/10 text-indigo-300 ring-indigo-500/30',
  }
  const label = { tiktok: 'TikTok', instagram: 'Instagram', both: 'TikTok + IG' }[platform] || platform
  return <span className={cx('rounded-md px-2 py-0.5 text-[11px] font-semibold ring-1', map[platform])}>{label}</span>
}

const statusStyles = {
  draft: 'bg-zinc-800 text-zinc-300 ring-zinc-700',
  scheduled: 'bg-indigo-500/15 text-indigo-300 ring-indigo-500/30',
  published: 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/30',
  failed: 'bg-rose-500/15 text-rose-300 ring-rose-500/30',
}

export function StatusPill({ status }) {
  return <span className={cx('rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ring-1', statusStyles[status])}>{status}</span>
}

export function CopyButton({ text, label, className }) {
  const [done, setDone] = useState(false)
  return (
    <button
      type="button"
      onClick={() => {
        copyText(text)
        setDone(true)
        setTimeout(() => setDone(false), 1200)
      }}
      className={cx('inline-flex items-center gap-1 text-xs text-zinc-400 hover:text-emerald-300', className)}
      title="Copy"
    >
      {done ? <Check className="size-3.5 text-emerald-400" /> : <Copy className="size-3.5" />}
      {label}
    </button>
  )
}

export function HashtagPills({ tags = [] }) {
  const [copied, setCopied] = useState(null)
  return (
    <div className="flex flex-wrap gap-1.5">
      {tags.map((t) => (
        <button
          key={t}
          type="button"
          onClick={() => {
            copyText(t)
            setCopied(t)
            setTimeout(() => setCopied(null), 900)
          }}
          className={cx(
            'rounded-full px-2.5 py-1 text-xs ring-1 transition',
            copied === t
              ? 'bg-emerald-500/20 text-emerald-200 ring-emerald-500/40'
              : 'bg-zinc-800/80 text-zinc-300 ring-zinc-700 hover:ring-emerald-500/40',
          )}
        >
          {copied === t ? 'Copied' : t}
        </button>
      ))}
    </div>
  )
}

export function ErrorBanner({ error, onClose }) {
  if (!error) return null
  return (
    <div className="flex items-start justify-between gap-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
      <span className="whitespace-pre-wrap">{error}</span>
      {onClose && (
        <button onClick={onClose} className="text-rose-300 hover:text-white">
          ✕
        </button>
      )}
    </div>
  )
}

export function Empty({ icon: Icon, title, children }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-zinc-800 px-6 py-16 text-center">
      {Icon && <Icon className="mb-3 size-8 text-zinc-600" />}
      <p className="font-medium text-zinc-300">{title}</p>
      <div className="mt-1 max-w-md text-sm text-zinc-500">{children}</div>
    </div>
  )
}

export function MediaThumb({ url, className }) {
  if (!url) return <div className={cx('bg-zinc-800', className)} />
  return /\.(mp4|mov|webm|m4v)(\?|$)/i.test(url) ? (
    <video src={`${url}#t=0.5`} muted playsInline preload="metadata" className={cx('object-cover', className)} />
  ) : (
    <img src={url} alt="" loading="lazy" className={cx('object-cover', className)} />
  )
}
