import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Building2,
  Users,
  UserCheck,
  ArrowRightLeft,
  CreditCard,
  ChevronRight,
  TrendingUp,
  Activity,
  Globe,
  ShieldCheck,
} from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { Spinner } from '../../components/ui/Spinner'
import { useInstitutions, useAllUsers, useTransfers, useCreditUsage } from '../../hooks/useAdmin'

function statusChip(status: string): string {
  switch (status) {
    case 'ACTIVE':
      return 'bg-green-100 text-green-700'
    case 'SUSPENDED':
      return 'bg-orange-100 text-orange-700'
    case 'ARCHIVED':
      return 'bg-gray-100 text-gray-700'
    default:
      return 'bg-gray-100 text-gray-700'
  }
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

const SPARKLINE_DATA = [12, 18, 15, 25, 22, 30, 28]
const SPARKLINE_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

function UsageSparkline() {
  const W = 500
  const H = 120
  const pad = 20
  const max = Math.max(...SPARKLINE_DATA)
  const min = 0
  const range = max - min || 1
  const pts = SPARKLINE_DATA.map((v, i) => {
    const x = pad + (i / (SPARKLINE_DATA.length - 1)) * (W - 2 * pad)
    const y = pad + (1 - (v - min) / range) * (H - 2 * pad)
    return `${x},${y}`
  })
  const polylineStr = pts.join(' ')
  const firstPt = pts[0]
  const lastPt = pts[pts.length - 1]
  const firstX = firstPt.split(',')[0]
  const lastX = lastPt.split(',')[0]
  const polyFill = `${polylineStr} ${lastX},${H} ${firstX},${H}`

  return (
    <div className="overflow-x-auto">
      <svg viewBox={`0 0 ${W} ${H + 24}`} className="w-full h-40" aria-hidden="true">
        <defs>
          <linearGradient id="spark-grad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#2563EB" stopOpacity="0.18" />
            <stop offset="100%" stopColor="#2563EB" stopOpacity="0.01" />
          </linearGradient>
        </defs>
        {/* Gradient fill area */}
        <polygon points={polyFill} fill="url(#spark-grad)" />
        {/* Grid lines */}
        {[0.25, 0.5, 0.75].map((frac) => (
          <line
            key={frac}
            x1={pad} y1={pad + frac * (H - 2 * pad)}
            x2={W - pad} y2={pad + frac * (H - 2 * pad)}
            stroke="#e2e8f0" strokeWidth="1" strokeDasharray="4 4"
          />
        ))}
        {/* Line */}
        <polyline
          points={polylineStr}
          fill="none"
          stroke="#2563EB"
          strokeWidth="2.5"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {/* Dots + labels */}
        {SPARKLINE_DATA.map((v, i) => {
          const x = pad + (i / (SPARKLINE_DATA.length - 1)) * (W - 2 * pad)
          const y = pad + (1 - (v - min) / range) * (H - 2 * pad)
          return (
            <g key={i}>
              <circle cx={x} cy={y} r={5} fill="white" stroke="#2563EB" strokeWidth="2" />
              <text x={x} y={H + 18} textAnchor="middle" fontSize="10" fill="#94a3b8">
                {SPARKLINE_LABELS[i]}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

export default function AdminDashboard() {
  const [selectedInstitutionId, setSelectedInstitutionId] = useState<string>('')
  const { data: institutions, isLoading: instLoading } = useInstitutions()
  const { data: trainers, isLoading: trainersLoading } = useAllUsers('TRAINER')
  const { data: students, isLoading: studentsLoading } = useAllUsers('STUDENT')
  const { data: transfers, isLoading: transfersLoading } = useTransfers()
  const { data: usage, isLoading: usageLoading } = useCreditUsage(selectedInstitutionId || undefined)

  const pendingTransfers = transfers?.filter((t) => t.transfer_status === 'PENDING') ?? []

  return (
    <>
      <style>{`
        @keyframes ad-float-a {
          0%, 100% { transform: translateY(0px); }
          50%       { transform: translateY(-6px); }
        }
        @keyframes ad-float-b {
          0%, 100% { transform: translateY(-3px); }
          50%       { transform: translateY(5px); }
        }
        .ad-chip-a { animation: ad-float-a 3.9s ease-in-out infinite; }
        .ad-chip-b { animation: ad-float-b 4.3s ease-in-out infinite; animation-delay: 1.4s; }
      `}</style>

      <PageContainer className="bg-gradient-to-br from-slate-50 via-blue-50/40 to-indigo-50 min-h-screen">
        {/* ══ Custom hero ══ */}
        <div className="pr-panel relative overflow-hidden rounded-2xl px-8 py-10 mb-6 shadow-xl">
          <svg aria-hidden="true" className="pointer-events-none absolute inset-0 w-full h-full opacity-[0.07]">
            <defs>
              <pattern id="ad-dots" x="0" y="0" width="22" height="22" patternUnits="userSpaceOnUse">
                <circle cx="2" cy="2" r="1.5" fill="white" />
              </pattern>
            </defs>
            <rect width="100%" height="100%" fill="url(#ad-dots)" />
          </svg>
          <div className="pr-pulse-ring pointer-events-none absolute -top-16 -right-16 w-72 h-72 rounded-full border border-white/10" aria-hidden="true" />
          <div className="pr-pulse-ring pointer-events-none absolute -bottom-24 -left-24 w-80 h-80 rounded-full border border-blue-300/10" aria-hidden="true" style={{ animationDelay: '1s' }} />
          <div className="pr-shimmer pointer-events-none absolute inset-0 rounded-2xl" aria-hidden="true" />

          <div className="relative z-10 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
            <div className="flex-1">
              <div className="pr-fade-in-up inline-flex items-center gap-2 bg-white/15 backdrop-blur-sm border border-white/20 rounded-full px-3 py-1 mb-4" style={{ animationDelay: '0.05s' }}>
                <span className="w-1.5 h-1.5 rounded-full bg-blue-300" />
                <span className="text-xs font-semibold tracking-widest uppercase text-white/90">Super Admin</span>
              </div>
              <h1 className="pr-fade-in-up text-3xl font-bold text-white mb-1" style={{ animationDelay: '0.1s' }}>
                Dashboard
              </h1>
              <p className="pr-fade-in-up text-sm text-blue-200/80 mt-1 mb-5" style={{ animationDelay: '0.18s' }}>
                Platform-wide overview and institution analytics
              </p>

              <div className="pr-fade-in-up flex flex-wrap gap-3 mb-5" style={{ animationDelay: '0.26s' }}>
                <div className="ad-chip-a bg-white/15 backdrop-blur-sm border border-white/20 rounded-xl px-3 py-2 flex items-center gap-2">
                  <span className="text-base select-none">🏛️</span>
                  <span className="text-white text-xs font-semibold">{institutions?.length ?? 0} institutions</span>
                </div>
                <div className="ad-chip-b bg-white/15 backdrop-blur-sm border border-white/20 rounded-xl px-3 py-2 flex items-center gap-2">
                  <span className="text-base select-none">🎓</span>
                  <span className="text-white text-xs font-semibold">{students?.length ?? 0} students</span>
                </div>
              </div>

              <div className="pr-fade-in-up flex flex-wrap gap-3" style={{ animationDelay: '0.34s' }}>
                <Link to="/admin/institutions">
                  <button type="button" className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-4 py-2 rounded-full shadow-sm hover:bg-blue-50 hover:scale-105 transition-all duration-200">
                    + Add Institution
                  </button>
                </Link>
                <Link to="/admin/analytics">
                  <button type="button" className="inline-flex items-center gap-2 bg-white/15 backdrop-blur-sm border border-white/25 text-white font-semibold text-sm px-4 py-2 rounded-full hover:bg-white/25 transition-all duration-200">
                    <TrendingUp className="w-3.5 h-3.5" />
                    View Analytics
                  </button>
                </Link>
              </div>
            </div>

            <div className="hidden md:flex flex-shrink-0 flex-col items-center">
              <div className="relative w-32 h-32">
                <div className="pr-pulse-ring absolute inset-0 rounded-full border-2 border-white/10" />
                <div className="pr-pulse-ring absolute inset-3 rounded-full border-2 border-white/15" style={{ animationDelay: '0.6s' }} />
                <div className="absolute inset-6 rounded-full bg-blue-600/30 border-2 border-white/20 flex items-center justify-center">
                  <Globe className="w-8 h-8 text-white/90" />
                </div>
              </div>
              <p className="text-blue-200/70 text-xs font-semibold mt-2 tracking-widest uppercase">Platform</p>
            </div>
          </div>
        </div>

        {/* ══ Institution selector ══ */}
        <div className="flex items-center gap-3 mb-4">
          <label htmlFor="admin-inst-select" className="text-sm font-medium text-slate-600 shrink-0">
            Institution
          </label>
          <select
            id="admin-inst-select"
            value={selectedInstitutionId}
            onChange={(e) => setSelectedInstitutionId(e.target.value)}
            className="text-sm border border-slate-200 rounded-lg px-3 py-1.5 bg-white text-slate-700 focus:outline-none focus:ring-2 focus:ring-blue-500 cursor-pointer"
          >
            <option value="">— select institution —</option>
            {institutions?.map((inst) => (
              <option key={inst.id} value={inst.id}>{inst.name}</option>
            ))}
          </select>
          {instLoading && <Spinner size="sm" />}
        </div>

        {/* ══ Stats row ══ */}
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4 mb-6">
          <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-slate-100 p-5 hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.1s' }}>
            <div className="flex items-center gap-3 mb-2">
              <span className="p-2 bg-blue-50 rounded-xl">
                <Building2 className="w-4 h-4 text-blue-600" />
              </span>
              <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">
                Institutions
              </p>
            </div>
            {instLoading ? (
              <Spinner size="sm" />
            ) : (
              <p className="text-3xl font-bold text-slate-900">{institutions?.length ?? 0}</p>
            )}
          </div>

          <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-slate-100 p-5 hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.18s' }}>
            <div className="flex items-center gap-3 mb-2">
              <span className="p-2 bg-blue-50 rounded-xl">
                <UserCheck className="w-4 h-4 text-blue-600" />
              </span>
              <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">
                Trainers
              </p>
            </div>
            {trainersLoading ? (
              <Spinner size="sm" />
            ) : (
              <p className="text-3xl font-bold text-slate-900">{trainers?.length ?? 0}</p>
            )}
          </div>

          <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-slate-100 p-5 hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.26s' }}>
            <div className="flex items-center gap-3 mb-2">
              <span className="p-2 bg-blue-50 rounded-xl">
                <Users className="w-4 h-4 text-blue-600" />
              </span>
              <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">
                Students
              </p>
            </div>
            {studentsLoading ? (
              <Spinner size="sm" />
            ) : (
              <p className="text-3xl font-bold text-slate-900">{students?.length ?? 0}</p>
            )}
          </div>

          <div
            className={`pr-fade-in-up rounded-2xl shadow-sm p-5 hover:-translate-y-0.5 hover:shadow-md transition-all duration-200 ${
              pendingTransfers.length > 0
                ? 'bg-amber-50 border border-amber-100'
                : 'bg-white border border-slate-100'
            }`}
            style={{ animationDelay: '0.34s' }}
          >
            <div className="flex items-center gap-3 mb-2">
              <span className="p-2 bg-amber-100 rounded-xl">
                <ArrowRightLeft className="w-4 h-4 text-amber-600" />
              </span>
              <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">
                Pending Transfers
              </p>
            </div>
            {transfersLoading ? (
              <Spinner size="sm" />
            ) : (
              <p className="text-3xl font-bold text-slate-900">{pendingTransfers.length}</p>
            )}
            {pendingTransfers.length > 0 && (
              <Link
                to="/admin/transfers"
                className="text-sm text-amber-600 hover:text-amber-800 underline mt-2 block"
              >
                Review →
              </Link>
            )}
          </div>

          <div className="pr-fade-in-up pr-panel rounded-2xl shadow-sm p-5 text-white hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.42s' }}>
            <div className="flex items-center gap-3 mb-2">
              <span className="p-2 bg-blue-700 rounded-xl">
                <CreditCard className="w-4 h-4 text-blue-200" />
              </span>
              <p className="text-xs font-semibold tracking-widest uppercase text-blue-200">
                Credits Debited
              </p>
            </div>
            {usageLoading ? (
              <Spinner size="sm" />
            ) : (
              <p className="text-3xl font-bold">
                {selectedInstitutionId ? (usage?.total_credits_debited ?? 0) : '—'}
              </p>
            )}
            <Link
              to="/admin/analytics"
              className="text-sm text-blue-200 hover:text-white underline mt-2 block"
            >
              Analytics →
            </Link>
          </div>
        </div>

        {/* ══ Platform Health strip ══ */}
        <div className="pr-fade-in-up grid grid-cols-2 sm:grid-cols-4 gap-4 mb-6" style={{ animationDelay: '0.5s' }}>
          {[
            { label: 'Platform Uptime', value: '99.9%', icon: Activity, color: 'text-green-600', bg: 'bg-green-50', border: 'border-green-100' },
            { label: 'Avg Score', value: '78', icon: TrendingUp, color: 'text-blue-600', bg: 'bg-blue-50', border: 'border-blue-100' },
            { label: 'Active Regions', value: '12', icon: Globe, color: 'text-purple-600', bg: 'bg-purple-50', border: 'border-purple-100' },
            { label: 'Security Score', value: 'A+', icon: ShieldCheck, color: 'text-emerald-600', bg: 'bg-emerald-50', border: 'border-emerald-100' },
          ].map(({ label, value, icon: Icon, color, bg, border }) => (
            <div key={label} className={`${bg} border ${border} rounded-2xl p-4 flex items-center gap-3 hover:-translate-y-0.5 transition-transform duration-200`}>
              <span className={`p-2 bg-white rounded-xl shadow-sm`}>
                <Icon className={`w-4 h-4 ${color}`} />
              </span>
              <div>
                <p className="text-xs font-semibold text-slate-500 uppercase tracking-wide">{label}</p>
                <p className={`text-xl font-bold ${color}`}>{value}</p>
              </div>
            </div>
          ))}
        </div>

        {/* ══ Platform usage chart ══ */}
        <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-slate-100 p-6 mb-6" style={{ animationDelay: '0.56s' }}>
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <TrendingUp className="w-4 h-4 text-blue-600" />
              <h2 className="text-base font-semibold text-slate-900">Platform usage — interviews / week</h2>
            </div>
            <span className="text-xs text-slate-400 bg-slate-50 border border-slate-100 rounded-full px-3 py-1">Last 7 days</span>
          </div>
          <UsageSparkline />
        </div>

        {/* ══ Quick links ══ */}
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3 mb-6">
          {[
            { label: 'Institutions', to: '/admin/institutions', icon: Building2 },
            { label: 'Trainers', to: '/admin/trainers', icon: UserCheck },
            { label: 'Transfers', to: '/admin/transfers', icon: ArrowRightLeft },
            { label: 'Question Banks', to: '/admin/questions', icon: CreditCard },
            { label: 'Rubrics', to: '/admin/rubrics', icon: ShieldCheck },
            { label: 'Configurations', to: '/admin/configurations', icon: Activity },
            { label: 'Analytics', to: '/admin/analytics', icon: TrendingUp },
          ].map(({ label, to, icon: Icon }) => (
            <Link
              key={to}
              to={to}
              className="bg-white rounded-xl border border-slate-100 px-4 py-3 text-sm font-medium text-slate-700 hover:bg-blue-50 hover:border-blue-200 hover:text-blue-700 hover:-translate-y-0.5 hover:shadow-sm flex items-center justify-between transition-all duration-200"
            >
              <div className="flex items-center gap-2">
                <Icon className="w-3.5 h-3.5 text-slate-400" />
                {label}
              </div>
              <ChevronRight className="w-4 h-4 text-slate-400" />
            </Link>
          ))}
        </div>

        {/* ══ Recent institutions ══ */}
        <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-slate-900">Recent Institutions</h2>
            <Link to="/admin/institutions" className="text-sm text-blue-600 hover:underline font-medium">
              View all →
            </Link>
          </div>
          {instLoading ? (
            <div className="flex justify-center py-4"><Spinner /></div>
          ) : !institutions?.length ? (
            <p className="text-gray-400 text-sm">No institutions yet.</p>
          ) : (
            <ul className="divide-y divide-slate-50">
              {institutions.slice(0, 5).map((inst) => (
                <li key={inst.id} className="py-3 flex items-center justify-between hover:bg-slate-50 -mx-2 px-2 rounded-lg transition-colors">
                  <div>
                    <p className="font-medium text-slate-900">{inst.name}</p>
                    <p className="text-xs text-slate-400">
                      {inst.slug} · {inst.institution_type ?? 'No type'} · {formatDate(inst.created_at)}
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className={`text-xs font-semibold px-3 py-1 rounded-full ${statusChip(inst.institution_status)}`}>
                      {inst.institution_status}
                    </span>
                    <Link to={`/admin/institutions/${inst.id}`}>
                      <ChevronRight className="w-4 h-4 text-slate-400" />
                    </Link>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </PageContainer>
    </>
  )
}
