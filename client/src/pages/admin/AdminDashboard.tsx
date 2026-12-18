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
} from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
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
  }).join(' ')

  return (
    <div className="overflow-x-auto">
      <svg viewBox={`0 0 ${W} ${H + 24}`} className="w-full h-40" aria-hidden="true">
        <polyline
          points={pts}
          fill="none"
          stroke="#2563EB"
          strokeWidth="2.5"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {SPARKLINE_DATA.map((v, i) => {
          const x = pad + (i / (SPARKLINE_DATA.length - 1)) * (W - 2 * pad)
          const y = pad + (1 - (v - min) / range) * (H - 2 * pad)
          return (
            <g key={i}>
              <circle cx={x} cy={y} r={4} fill="#2563EB" />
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
    <PageContainer className="bg-slate-50 min-h-screen">
      <PageHero badge="Super Admin" title="Dashboard" subtitle="Platform-wide overview and institution analytics" />

      {/* Institution selector for credit usage */}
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

      {/* Stats row */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4 mb-8">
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

      {/* Platform Overview Chart */}
      <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6 mb-8">
        <div className="flex items-center gap-2 mb-4">
          <TrendingUp className="w-4 h-4 text-blue-600" />
          <h2 className="text-base font-semibold text-slate-900">Platform usage (interviews / week)</h2>
        </div>
        <UsageSparkline />
      </div>

      {/* Quick links */}
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3 mb-8">
        {[
          { label: 'Institutions', to: '/admin/institutions' },
          { label: 'Trainers', to: '/admin/trainers' },
          { label: 'Transfers', to: '/admin/transfers' },
          { label: 'Question Banks', to: '/admin/questions' },
          { label: 'Rubrics', to: '/admin/rubrics' },
          { label: 'Configurations', to: '/admin/configurations' },
          { label: 'Analytics', to: '/admin/analytics' },
        ].map((link) => (
          <Link
            key={link.to}
            to={link.to}
            className="bg-white rounded-xl border border-slate-100 px-4 py-3 text-sm font-medium text-slate-700 hover:bg-slate-50 hover:border-blue-200 flex items-center justify-between"
          >
            {link.label}
            <ChevronRight className="w-4 h-4 text-slate-400" />
          </Link>
        ))}
      </div>

      {/* Quick Actions */}
      <div className="flex flex-wrap gap-3 mb-8">
        <Link
          to="/admin/institutions"
          className="px-5 py-2.5 bg-blue-600 text-white text-sm font-medium rounded-xl hover:bg-blue-700"
        >
          + Add Institution
        </Link>
        <Link
          to="/admin/trainers"
          className="px-5 py-2.5 border border-slate-200 text-slate-700 text-sm font-medium rounded-xl hover:bg-slate-50 hover:border-blue-300"
        >
          + Add Trainer
        </Link>
        <Link
          to="/admin/transfers"
          className="px-5 py-2.5 border border-slate-200 text-slate-700 text-sm font-medium rounded-xl hover:bg-slate-50 hover:border-blue-300"
        >
          Transfers
        </Link>
        <Link
          to="/admin/analytics"
          className="px-5 py-2.5 border border-slate-200 text-slate-700 text-sm font-medium rounded-xl hover:bg-slate-50 hover:border-blue-300"
        >
          Analytics
        </Link>
      </div>

      {/* Recent institutions */}
      <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-semibold text-slate-900">Recent Institutions</h2>
          <Link
            to="/admin/institutions"
            className="text-sm text-blue-600 hover:underline font-medium"
          >
            View all →
          </Link>
        </div>
        {instLoading ? (
          <div className="flex justify-center py-4">
            <Spinner />
          </div>
        ) : !institutions?.length ? (
          <p className="text-gray-400 text-sm">No institutions yet.</p>
        ) : (
          <ul className="divide-y divide-slate-50">
            {institutions.slice(0, 5).map((inst) => (
              <li key={inst.id} className="py-3 flex items-center justify-between">
                <div>
                  <p className="font-medium text-slate-900">{inst.name}</p>
                  <p className="text-xs text-slate-500">
                    {inst.slug} · {inst.institution_type ?? 'No type'} · {formatDate(inst.created_at)}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <span
                    className={`text-xs font-semibold px-3 py-1 rounded-full ${statusChip(inst.institution_status)}`}
                  >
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
  )
}
