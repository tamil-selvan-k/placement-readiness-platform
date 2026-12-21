import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CustomSelect } from '../../components/ui/CustomSelect'
import {
  CreditCard,
  ChevronRight,
  TrendingUp,
  Globe,
} from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { useInstitutions, useAllUsers, useTransfers, useCreditUsage } from '../../hooks/useAdmin'
import { Skeleton, SkeletonText } from '../../components/ui/Skeleton'

function AdminDashboardSkeleton() {
  return (
    <PageContainer className="bg-gradient-to-br from-slate-50 via-blue-50/40 to-indigo-50 min-h-screen">
      {/* Hero */}
      <div className="animate-pulse rounded-2xl bg-blue-600/20 dark:bg-blue-900/30 px-8 py-10 mb-8">
        <Skeleton className="h-9 w-56 mb-2 bg-white/30 dark:bg-white/10" />
        <Skeleton className="h-4 w-72 bg-white/20 dark:bg-white/10" />
      </div>
      {/* Stat cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="animate-pulse rounded-2xl bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 p-5">
            <Skeleton className="h-3 w-20 mb-3" />
            <Skeleton className="h-8 w-12 mb-1" />
            <Skeleton className="h-3 w-28" />
          </div>
        ))}
      </div>
      {/* Two column */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {[1, 2].map((i) => (
          <div key={i} className="animate-pulse bg-white dark:bg-gray-800 rounded-2xl border border-gray-100 dark:border-gray-700 p-6">
            <Skeleton className="h-5 w-32 mb-4" />
            <div className="space-y-3">
              {[1, 2, 3].map((j) => (
                <div key={j} className="flex gap-3 items-center">
                  <Skeleton className="w-9 h-9 rounded-lg flex-shrink-0" />
                  <SkeletonText lines={2} className="flex-1" />
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </PageContainer>
  )
}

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

function UsageSparkline() {
  return (
    <div className="flex items-center justify-center h-40 rounded-xl border border-dashed border-slate-200 dark:border-gray-700">
      <p className="text-sm text-slate-400 dark:text-gray-500">Weekly interview activity — analytics endpoint coming soon</p>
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

  if (instLoading || trainersLoading || studentsLoading) return <AdminDashboardSkeleton />

  return (
    <>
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
                Institutions, trainers, students.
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
                <Link to="/admin/institutions" className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-4 py-2 rounded-full shadow-sm hover:bg-blue-50 dark:hover:bg-blue-900/30 hover:scale-105 transition-all duration-200">
                  + Add Institution
                </Link>
                <Link to="/admin/analytics" className="inline-flex items-center gap-2 bg-white/15 backdrop-blur-sm border border-white/25 text-white font-semibold text-sm px-4 py-2 rounded-full hover:bg-white/25 transition-all duration-200">
                  <TrendingUp className="w-3.5 h-3.5" />
                  View Analytics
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
          <span className="text-sm font-medium text-slate-600 dark:text-slate-200 shrink-0">Institution</span>
          <CustomSelect
            value={selectedInstitutionId}
            onChange={setSelectedInstitutionId}
            placeholder="— select institution —"
            className="min-w-[220px]"
            options={[
              ...(institutions?.map((inst) => ({ value: inst.id, label: inst.name })) ?? []),
            ]}
          />
        </div>

        {/* ══ Stats row ══ */}
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4 mb-6">
          <div className="pr-fade-in-up bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 dark:border-gray-700 p-5 hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.1s' }}>
            <p className="text-xs font-semibold tracking-widest uppercase text-slate-400 mb-3">Institutions</p>
            {!instLoading && (
              <p className="text-3xl font-bold text-slate-900 dark:text-white">{institutions?.length ?? 0}</p>
            )}
          </div>

          <div className="pr-fade-in-up bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 dark:border-gray-700 p-5 hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.18s' }}>
            <p className="text-xs font-semibold tracking-widest uppercase text-slate-400 mb-3">Trainers</p>
            {!trainersLoading && (
              <p className="text-3xl font-bold text-slate-900 dark:text-white">{trainers?.length ?? 0}</p>
            )}
          </div>

          <div className="pr-fade-in-up bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 dark:border-gray-700 p-5 hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.26s' }}>
            <p className="text-xs font-semibold tracking-widest uppercase text-slate-400 mb-3">Students</p>
            {!studentsLoading && (
              <p className="text-3xl font-bold text-slate-900 dark:text-white">{students?.length ?? 0}</p>
            )}
          </div>

          <div
            className={`pr-fade-in-up rounded-2xl shadow-sm p-5 hover:-translate-y-0.5 hover:shadow-md transition-all duration-200 ${
              pendingTransfers.length > 0
                ? 'bg-amber-50 dark:bg-amber-950 border border-amber-100 dark:border-amber-800'
                : 'bg-white dark:bg-gray-800 border border-slate-100 dark:border-gray-700'
            }`}
            style={{ animationDelay: '0.34s' }}
          >
            <p className="text-xs font-semibold tracking-widest uppercase text-slate-400 mb-3">Pending Transfers</p>
            {!transfersLoading && (
              <p className="text-3xl font-bold text-slate-900 dark:text-white">{pendingTransfers.length}</p>
            )}
            {pendingTransfers.length > 0 && (
              <Link
                to="/admin/transfers"
                className="text-sm text-amber-600 mt-2 block"
              >
                Review →
              </Link>
            )}
          </div>

          <div className="pr-fade-in-up bg-blue-600 rounded-2xl shadow-sm p-5 text-white hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.42s' }}>
            <div className="flex items-center justify-between mb-1">
              <p className="text-xs font-semibold tracking-widest uppercase text-blue-200">
                Credits Debited
              </p>
              <CreditCard className="w-4 h-4 text-blue-200" />
            </div>
            {!usageLoading && (
              <p className="text-4xl font-bold mt-2" data-testid="credits-debited">
                {selectedInstitutionId ? (usage?.total_credits_debited ?? 0) : '—'}
              </p>
            )}
            <Link
              to="/admin/analytics"
              className="text-sm text-blue-200 mt-3 block"
            >
              Analytics →
            </Link>
          </div>
        </div>

        {/* ══ Platform usage chart ══ */}
        <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-slate-100 p-6 mb-6" style={{ animationDelay: '0.56s' }}>
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <TrendingUp className="w-4 h-4 text-blue-600" />
              <h2 className="text-base font-semibold text-slate-900 dark:text-gray-100">Platform usage — interviews / week</h2>
            </div>
            <span className="text-xs text-slate-400 bg-slate-50 border border-slate-100 rounded-full px-3 py-1">Last 7 days</span>
          </div>
          <UsageSparkline />
        </div>

        {/* ══ Quick links ══ */}
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3 mb-6">
          {[
            { label: 'Institutions', to: '/admin/institutions' },
            { label: 'Trainers', to: '/admin/trainers' },
            { label: 'Transfers', to: '/admin/transfers' },
            { label: 'Question Banks', to: '/admin/questions' },
            { label: 'Rubrics', to: '/admin/rubrics' },
            { label: 'Configurations', to: '/admin/configurations' },
            { label: 'Analytics', to: '/admin/analytics' },
          ].map(({ label, to }) => (
            <Link
              key={to}
              to={to}
              className="bg-white dark:bg-gray-800 rounded-xl border border-slate-100 dark:border-gray-700 px-4 py-3 text-sm font-medium text-slate-700 dark:text-gray-300 hover:bg-blue-50 dark:hover:bg-blue-950 hover:border-blue-200 hover:text-blue-700 hover:-translate-y-0.5 hover:shadow-sm flex items-center justify-between transition-all duration-200"
            >
              {label}
              <ChevronRight className="w-4 h-4 text-slate-300 dark:text-gray-500" />
            </Link>
          ))}
        </div>

        {/* ══ Recent institutions ══ */}
        <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-slate-900 dark:text-gray-100">Recent Institutions</h2>
            <Link to="/admin/institutions" className="text-sm text-blue-600 hover:underline font-medium">
              View all →
            </Link>
          </div>
          {!instLoading && (
            !institutions?.length ? (
              <p className="text-gray-400 text-sm">No institutions yet.</p>
            ) : (
              <ul className="divide-y divide-slate-100 dark:divide-gray-700">
                {institutions.slice(0, 5).map((inst) => (
                  <li key={inst.id} className="py-3 flex items-center justify-between hover:bg-gray-100 dark:hover:bg-gray-700/50 -mx-2 px-2 rounded-lg transition-colors">
                    <div>
                      <p className="font-medium text-slate-900 dark:text-gray-100">{inst.name}</p>
                      <p className="text-xs text-slate-400 dark:text-gray-400">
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
            )
          )}
        </div>
      </PageContainer>
    </>
  )
}
