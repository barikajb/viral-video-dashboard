import { useEffect, useState } from 'react'
import { Navigate, NavLink, Route, Routes } from 'react-router-dom'
import { CalendarDays, Radar as RadarIcon, Sparkles, Activity } from 'lucide-react'
import Radar from './pages/Radar'
import Studio from './pages/Studio'
import Queue from './pages/Queue'
import { api, API_BASE } from './api'
import { cx } from './components/ui'

const NAV = [
  { to: '/radar', label: 'Algorithm Radar', icon: RadarIcon },
  { to: '/studio', label: 'AI Content Studio', icon: Sparkles },
  { to: '/queue', label: 'Calendar & Queue', icon: CalendarDays },
]

function StatusDots({ status }) {
  if (!status) return null
  const rows = [
    ['Apify', status.apify],
    ['Gemini', status.gemini],
    ['Groq', status.groq],
    ['Instagram', status.instagram?.configured],
    ['TikTok', status.tiktok?.connected],
    ['Public media', status.public_media],
  ]
  return (
    <div className="space-y-1.5">
      {rows.map(([k, ok]) => (
        <div key={k} className="flex items-center justify-between text-xs">
          <span className="text-zinc-500">{k}</span>
          <span className={cx('size-2 rounded-full', ok ? 'bg-emerald-400' : 'bg-zinc-700')} />
        </div>
      ))}
    </div>
  )
}

export default function App() {
  const [status, setStatus] = useState(null)
  const [offline, setOffline] = useState(false)

  useEffect(() => {
    api.authStatus().then(setStatus).catch(() => setOffline(true))
  }, [])

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-zinc-800/80 bg-zinc-950 px-4 py-6 md:flex">
        <div className="mb-8 flex items-center gap-2.5 px-2">
          <div className="grid size-8 place-items-center rounded-lg bg-gradient-to-br from-emerald-400 to-indigo-500">
            <Activity className="size-4 text-zinc-950" strokeWidth={3} />
          </div>
          <div>
            <p className="text-sm font-semibold leading-none">Social Intel</p>
            <p className="mt-1 text-[11px] text-zinc-500">Viral audit & publishing</p>
          </div>
        </div>
        <nav className="space-y-1">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cx(
                  'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition',
                  isActive ? 'bg-zinc-800/80 text-white' : 'text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200',
                )
              }
            >
              <Icon className="size-4" />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto rounded-xl border border-zinc-800 bg-zinc-900/50 p-3">
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">Integrations</p>
          {offline ? <p className="text-xs text-rose-300">API offline: {API_BASE}</p> : <StatusDots status={status} />}
        </div>
      </aside>

      <div className="min-w-0 flex-1">
        <nav className="flex gap-1 overflow-x-auto border-b border-zinc-800 px-4 py-2 md:hidden">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cx('flex shrink-0 items-center gap-2 rounded-lg px-3 py-1.5 text-sm', isActive ? 'bg-zinc-800 text-white' : 'text-zinc-400')
              }
            >
              <Icon className="size-4" />
              {label}
            </NavLink>
          ))}
        </nav>
        <main className="mx-auto max-w-7xl px-4 py-8 md:px-8">
          <Routes>
            <Route path="/" element={<Navigate to="/radar" replace />} />
            <Route path="/radar" element={<Radar />} />
            <Route path="/studio" element={<Studio />} />
            <Route path="/queue" element={<Queue authStatus={status} />} />
            <Route path="*" element={<Navigate to="/radar" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  )
}
