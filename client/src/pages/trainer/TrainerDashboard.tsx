import { Link } from 'react-router-dom'
import {
  BookOpen, CreditCard, ChevronRight,
  Plus, UserPlus, Calendar,
} from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { useSessions } from '../../hooks/useTrainer'
import { useCreditRequests } from '../../hooks/useCredits'
import { useAssignments } from '../../hooks/useTrainer'
import { Skeleton, SkeletonText } from '../../components/ui/Skeleton'

function TrainerDashboardSkeleton() {
  return (
    <PageContainer className="bg-gradient-to-br from-slate-50 via-blue-50 to-indigo-50 min-h-screen">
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
                <div key={j} className="flex items-center gap-3">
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
    case 'ACTIVE': return 'bg-green-100 text-green-700'
    case 'INACTIVE': return 'bg-gray-100 text-gray-700'
    case 'ARCHIVED': return 'bg-yellow-100 text-yellow-700'
    default: return 'bg-gray-100 text-gray-700'
  }
}

function statusDot(status: string): string {
  switch (status) {
    case 'ACTIVE': return 'bg-green-500'
    case 'INACTIVE': return 'bg-gray-400'
    case 'ARCHIVED': return 'bg-yellow-500'
    default: return 'bg-gray-400'
  }
}

function statusBorderLeft(status: string): string {
  switch (status) {
    case 'ACTIVE': return 'border-l-green-500'
    case 'INACTIVE': return 'border-l-gray-300'
    case 'ARCHIVED': return 'border-l-yellow-400'
    default: return 'border-l-blue-300'
  }
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
  })
}

export default function TrainerDashboard() {
  const { data: sessions, isLoading: sessionsLoading } = useSessions()
  const { data: creditRequests } = useCreditRequests()
  const { data: assignments } = useAssignments()

  const activeSessions = sessions?.filter((s) => s.status === 'ACTIVE') ?? []
  const pendingRequests = creditRequests?.filter((r) => r.status === 'PENDING') ?? []
  const failedAssignments = assignments?.filter(
    (a) => a.attempt_status === 'FAILED' || a.attempt_status === 'EXPIRED'
  ) ?? []
  const totalStudents = sessions?.reduce((sum, s) => sum + (s.enrollment_count ?? 0), 0) ?? 0

  if (sessionsLoading) return <TrainerDashboardSkeleton />

  return (
    <PageContainer className="bg-gradient-to-br from-slate-50 via-blue-50 to-indigo-50 min-h-screen">
        {/* ══ Hero ══ */}
        <div className="pr-panel relative overflow-hidden rounded-2xl px-8 py-10 mb-8 shadow-xl">
          <div className="pr-shimmer pointer-events-none absolute inset-0 rounded-2xl" aria-hidden="true" />

          <div className="relative z-10 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
            <div className="flex-1">
              <div className="pr-fade-in-up inline-flex items-center gap-2 bg-white/15 backdrop-blur-sm border border-white/20 rounded-full px-3 py-1 mb-4" style={{ animationDelay: '0.05s' }}>
                <span className="w-1.5 h-1.5 rounded-full bg-green-300" />
                <span className="text-xs font-semibold tracking-widest uppercase text-white/90">Trainer Portal</span>
              </div>
              <h1 className="pr-fade-in-up text-3xl font-bold text-white mb-1" style={{ animationDelay: '0.1s' }}>
                Dashboard
              </h1>
              <p className="pr-fade-in-up text-sm text-blue-200/80 mt-1 mb-5" style={{ animationDelay: '0.18s' }}>
                Sessions, students, and credits.
              </p>

              <div className="pr-fade-in-up flex flex-wrap gap-3 mb-5" style={{ animationDelay: '0.26s' }}>
                <div className="bg-white/15 backdrop-blur-sm border border-white/20 rounded-xl px-3 py-2 flex items-center gap-2">
                  <BookOpen className="w-3.5 h-3.5 text-blue-200" />
                  <span className="text-white text-xs font-semibold">{activeSessions.length} sessions running</span>
                </div>
                <div className="bg-white/15 backdrop-blur-sm border border-white/20 rounded-xl px-3 py-2 flex items-center gap-2">
                  <UserPlus className="w-3.5 h-3.5 text-blue-200" />
                  <span className="text-white text-xs font-semibold">{totalStudents} students enrolled</span>
                </div>
              </div>

              <div className="pr-fade-in-up flex flex-wrap gap-3" style={{ animationDelay: '0.34s' }}>
                <Link to="/trainer/sessions" className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-4 py-2 rounded-full shadow-sm hover:bg-blue-50 hover:scale-105 transition-all duration-200">
                  <Plus className="w-3.5 h-3.5" />
                  Create Session
                </Link>
                <Link to="/trainer/students" className="inline-flex items-center gap-2 bg-white/15 backdrop-blur-sm border border-white/25 text-white font-semibold text-sm px-4 py-2 rounded-full hover:bg-white/25 transition-all duration-200">
                  <UserPlus className="w-3.5 h-3.5" />
                  Invite Student
                </Link>
              </div>
            </div>

            <div className="hidden md:flex flex-shrink-0 flex-col items-center gap-2">
              <div className="w-16 h-16 rounded-2xl bg-white/15 border border-white/20 flex items-center justify-center">
                <Calendar className="w-8 h-8 text-white/90" />
              </div>
              <p className="text-blue-200/70 text-xs font-semibold tracking-widest uppercase">Sessions</p>
            </div>
          </div>
        </div>

        {/* ══ Stat cards ══ */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
          <div className="pr-fade-in-up bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 dark:border-gray-700 p-5 hover:-translate-y-1 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.1s' }}>
            <p className="text-xs font-semibold tracking-widest uppercase text-slate-400 mb-3">Active sessions</p>
            {!sessionsLoading && (
              <p className="text-3xl font-bold text-slate-900 dark:text-white">{activeSessions.length}</p>
            )}
          </div>

          <div className="pr-fade-in-up bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 dark:border-gray-700 p-5 hover:-translate-y-1 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.18s' }}>
            <p className="text-xs font-semibold tracking-widest uppercase text-slate-400 mb-3">Total students</p>
            {!sessionsLoading && (
              <p className="text-3xl font-bold text-slate-900 dark:text-white">{totalStudents}</p>
            )}
            <Link to="/trainer/students" className="text-xs text-blue-600 mt-2 block">View students →</Link>
          </div>

          <div className="pr-fade-in-up bg-blue-600 rounded-2xl shadow-sm p-5 text-white hover:-translate-y-1 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.26s' }}>
            <div className="flex items-center justify-between mb-1">
              <p className="text-xs font-semibold tracking-widest uppercase text-blue-200">Pending requests</p>
              <CreditCard className="w-4 h-4 text-blue-200" />
            </div>
            <p className="text-4xl font-bold mt-2">{pendingRequests.length}</p>
            <Link to="/trainer/credits" className="text-sm text-blue-200 mt-3 block">
              Review →
            </Link>
          </div>

          <div className={`pr-fade-in-up rounded-2xl shadow-sm p-5 hover:-translate-y-1 hover:shadow-md transition-all duration-200 ${failedAssignments.length > 0 ? 'bg-red-50 dark:bg-red-950 border border-red-100 dark:border-red-800' : 'bg-white dark:bg-gray-800 border border-slate-100 dark:border-gray-700'}`} style={{ animationDelay: '0.34s' }}>
            <p className="text-xs font-semibold tracking-widest uppercase text-slate-400 mb-3">Needs attention</p>
            <p className="text-3xl font-bold text-slate-900 dark:text-white">{failedAssignments.length}</p>
            <p className="text-xs text-slate-400 mt-1">failed / expired</p>
          </div>
        </div>

        {/* ══ Sessions list (cards) ══ */}
        <div className="pr-fade-in-up bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 dark:border-gray-700 p-6" style={{ animationDelay: '0.42s' }}>
          <div className="flex items-center justify-between mb-5">
            <h2 className="text-base font-semibold text-slate-900 dark:text-gray-100">Sessions</h2>
            <Link to="/trainer/sessions" className="text-sm text-blue-600 hover:underline font-medium">
              View all →
            </Link>
          </div>
          {!sessionsLoading && ((sessions?.length ?? 0) === 0 ? (
            <div className="flex flex-col items-center py-10 gap-3">
              <div className="w-12 h-12 rounded-2xl bg-blue-50 dark:bg-blue-900/30 flex items-center justify-center">
                <BookOpen className="w-5 h-5 text-blue-400" />
              </div>
              <p className="text-gray-400 text-sm">No sessions yet.</p>
              <Link to="/trainer/sessions" className="text-sm bg-blue-600 text-white px-4 py-2 rounded-xl hover:bg-blue-700 transition-colors font-medium">
                Create your first session →
              </Link>
            </div>
          ) : (
            <div className="space-y-3">
              {(sessions ?? []).slice(0, 5).map((s) => (
                <div
                  key={s.id}
                  className={`flex items-center justify-between p-4 rounded-xl border border-slate-100 dark:border-gray-700 border-l-4 ${statusBorderLeft(s.status)} hover:bg-gray-50 dark:hover:bg-gray-700/50 hover:-translate-y-0.5 hover:shadow-sm transition-all duration-200`}
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <div className={`flex-shrink-0 w-2 h-2 rounded-full ${statusDot(s.status)}`} />
                    <div className="min-w-0">
                      <p className="font-semibold text-slate-900 dark:text-gray-100 text-sm truncate">{s.name}</p>
                      <p className="text-xs text-slate-400 mt-0.5">
                        {s.group_count ?? 0} groups · {s.enrollment_count ?? 0} students
                        {s.starts_at && ` · ${formatDate(s.starts_at)}`}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3 flex-shrink-0">
                    <span className={`text-xs font-semibold px-2.5 py-1 rounded-full ${statusChip(s.status)}`}>
                      {s.status}
                    </span>
                    <Link to={`/trainer/sessions/${s.id}`}>
                      <ChevronRight className="w-4 h-4 text-slate-400 hover:text-blue-600 transition-colors" />
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          ))}
        </div>
      </PageContainer>
  )
}
