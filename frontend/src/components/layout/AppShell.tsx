import { useQuery } from '@tanstack/react-query'
import {
  BarChart3, Clock3, FolderOpen, LayoutDashboard, Plus,
  SearchCheck, Sparkles,
  FlaskConical,
} from 'lucide-react'
import { NavLink, Outlet } from 'react-router-dom'
import { api } from '../../api/client'

const navigation = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/create', label: 'Create', icon: Plus },
  { to: '/media', label: 'Media Library', icon: FolderOpen },
  { to: '/history', label: 'History', icon: Clock3 },
  { to: '/evaluation', label: 'Evaluation', icon: FlaskConical },
]

interface HealthData {
  status: string
  service: string
  version: string
  mock_mode?: boolean
  overall_provider_status?: 'mock_mode' | 'live_ready' | 'partially_configured' | 'missing_credentials'
  provider_statuses?: Record<string, string>
  providers?: Record<string, string>
  has_credentials?: Record<string, boolean>
}

export default function AppShell() {
  const health = useQuery({
    queryKey: ['health'],
    queryFn: async () => {
      try {
        const { data } = await api.get<{ success: boolean; data: HealthData }>('/health')
        return data.data || null
      } catch {
        return null
      }
    },
  })

  const isHealthy = Boolean(health.data?.status === 'healthy')
  const providerStatus = health.data?.overall_provider_status || (health.data?.mock_mode ? 'mock_mode' : 'missing_credentials')

  return (
    <div className="min-h-screen bg-canvas">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 border-r border-slate-200 bg-white md:flex md:flex-col">
        <div className="flex h-16 items-center gap-2 border-b border-slate-100 px-6">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand text-white">
            <Sparkles size={18} />
          </div>
          <div>
            <div className="font-semibold text-slate-900">Caption Studio</div>
            <div className="text-xs text-slate-500">Evidence workspace</div>
          </div>
        </div>
        <nav className="flex-1 space-y-1 p-3">
          {navigation.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium ${
                  isActive ? 'bg-blue-50 text-brand' : 'text-slate-600 hover:bg-slate-50'
                }`
              }
            >
              <Icon size={18} />
              {label}
            </NavLink>
          ))}
          <div className="px-3 pt-4 text-xs font-semibold uppercase tracking-wide text-slate-400">
            Workflow
          </div>
          <div className="flex items-center gap-3 px-3 py-2 text-sm text-slate-500">
            <SearchCheck size={18} />
            Evidence review
          </div>
          <div className="flex items-center gap-3 px-3 py-2 text-sm text-slate-500">
            <BarChart3 size={18} />
            Caption studio
          </div>
        </nav>
      </aside>

      <div className="md:pl-60">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-slate-200 bg-white/95 px-4 backdrop-blur md:px-8">
          <div className="md:hidden font-semibold">Caption Studio</div>
          <div className="hidden text-sm text-slate-500 md:block">Creative workspace</div>
          <div className="flex items-center gap-3 text-sm">
            {isHealthy && providerStatus === 'mock_mode' && (
              <span className="inline-flex items-center rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-800">
                MOCK / SIMULATED MODE
              </span>
            )}
            {isHealthy && providerStatus === 'live_ready' && (
              <span className="inline-flex items-center rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-800">
                LIVE PROVIDERS READY
              </span>
            )}
            {isHealthy && providerStatus === 'partially_configured' && (
              <span className="inline-flex items-center rounded-md border border-blue-200 bg-blue-50 px-2 py-0.5 text-xs font-semibold text-blue-800">
                PARTIAL PROVIDER CONFIG
              </span>
            )}
            {isHealthy && providerStatus === 'missing_credentials' && (
              <span className="inline-flex items-center rounded-md border border-rose-200 bg-rose-50 px-2 py-0.5 text-xs font-semibold text-rose-800">
                PROVIDER NOT CONFIGURED
              </span>
            )}
            <div className="flex items-center gap-2">
              <span className={`h-2 w-2 rounded-full ${isHealthy ? 'bg-emerald-500' : health.isError ? 'bg-red-500' : 'bg-amber-400'}`} />
              {health.isLoading ? 'Checking backend' : isHealthy ? 'Backend connected' : 'Backend unavailable'}
            </div>
          </div>
        </header>
        <main className="mx-auto max-w-[1440px] p-4 md:p-8">
          <Outlet />
        </main>
      </div>

      <nav className="fixed bottom-0 left-0 right-0 z-30 grid grid-cols-5 border-t border-slate-200 bg-white px-2 py-2 md:hidden">
        {navigation.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            className={({ isActive }) =>
              `flex flex-col items-center gap-1 rounded-lg py-1 text-xs ${isActive ? 'text-brand' : 'text-slate-500'}`
            }
          >
            <Icon size={18} />
            {label.split(' ')[0]}
          </NavLink>
        ))}
      </nav>
    </div>
  )
}
