import { Link } from 'react-router-dom'
import {
  Users, BookOpen, CreditCard, AlertCircle, ChevronRight,
  Plus, UserPlus, Calendar,
} from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { Spinner } from '../../components/ui/Spinner'
import { useSessions } from '../../hooks/useTrainer'
import { useCreditRequests } from '../../hooks/useCredits'
import { useAssignments } from '../../hooks/useTrainer'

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

  return (
    <>
      <style>{`
        @keyframes td-float-a {
          0%, 100% { transform: translateY(0px); }
          50%       { transform: translateY(-6px); }
        }
        @keyframes td-float-b {
          0%, 100% { transform: translateY(-3px); }
          50%       { transform: translateY(4px); }
        }
        .td-chip-a { animation: td-float-a 3.8s ease-in-out infinite; }
        .td-chip-b { animation: td-float-b 4.2s ease-in-out infinite; animation-delay: 1.3s; }
      `}</style>

      <PageContainer className="bg-gradient-to-br from-slate-50 via-blue-50 to-indigo-50 min-h-screen">
        {/* ══ Hero with extra floating chips ══ */}
        <div className="pr-panel relative overflow-hidden rounded-2xl px-8 py-10 mb-8 shadow-xl">
          {/* Dot pattern */}
          <svg aria-hidden="true" className="pointer-events-none absolute inset-0 w-full h-full opacity-[0.07]">
            <defs>
              <pattern id="td-dots" x="0" y="0" width="22" height="22" patternUnits="userSpaceOnUse">
                <circle cx="2" cy="2" r="1.5" fill="white" />
              </pattern>
            </defs>
            <rect width="100%" height="100%" fill="url(#td-dots)" />
          </svg>
          <div className="pr-pulse-ring pointer-events-none absolute -top-16 -right-16 w-72 h-72 rounded-full border border-white/10" aria-hidden="true" />
          <div className="pr-pulse-ring pointer-events-none absolute -bottom-24 -left-24 w-80 h-80 rounded-full border border-blue-300/10" aria-hidden="true" style={{ animationDelay: '1s' }} />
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
                Manage sessions, monitor students, and handle credit requests.
              </p>

              <div className="pr-fade-in-up flex flex-wrap gap-3 mb-5" style={{ animationDelay: '0.26s' }}>
                <div className="td-chip-a bg-white/15 backdrop-blur-sm border border-white/20 rounded-xl px-3 py-2 flex items-center gap-2">
                  <span className="text-base select-none">📚</span>
                  <span className="text-white text-xs font-semibold">{activeSessions.length} sessions running</span>
                </div>
                <div className="td-chip-b bg-white/15 backdrop-blur-sm border border-white/20 rounded-xl px-3 py-2 flex items-center gap-2">
                  <span className="text-base select-none">👥</span>
                  <span className="text-white text-xs font-semibold">{totalStudents} students enrolled</span>
                </div>
              </div>

              {/* Quick actions */}
              <div className="pr-fade-in-up flex flex-wrap gap-3" style={{ animationDelay: '0.34s' }}>
                <Link to="/trainer/sessions">
                  <button type="button" className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-4 py-2 rounded-full shadow-sm hover:bg-blue-50 hover:scale-105 transition-all duration-200">
                    <Plus className="w-3.5 h-3.5" />
                    Create Session
                  </button>
                </Link>
                <Link to="/trainer/students">
                  <button type="button" className="inline-flex items-center gap-2 bg-white/15 backdrop-blur-sm border border-white/25 text-white font-semibold text-sm px-4 py-2 rounded-full hover:bg-white/25 transition-all duration-200">
                    <UserPlus className="w-3.5 h-3.5" />
                    Invite Student
                  </button>
                </Link>
              </div>
            </div>

            {/* Right decoration */}
            <div className="hidden md:flex flex-shrink-0 flex-col items-center">
              <div className="relative w-32 h-32">
                <div className="pr-pulse-ring absolute inset-0 rounded-full border-2 border-white/10" />
                <div className="pr-pulse-ring absolute inset-3 rounded-full border-2 border-white/15" style={{ animationDelay: '0.6s' }} />
                <div className="absolute inset-6 rounded-full bg-blue-600/30 border-2 border-white/20 flex items-center justify-center">
                  <Calendar className="w-8 h-8 text-white/90" />
                </div>
              </div>
              <p className="text-blue-200/70 text-xs font-semibold mt-2 tracking-widest uppercase">Sessions</p>
            </div>
          </div>
        </div>

        {/* ══ Stat cards ══ */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
          <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-slate-100 p-5 hover:-translate-y-1 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.1s' }}>
            <div className="flex items-center gap-3 mb-3">
              <span className="p-2 bg-blue-50 rounded-xl"><BookOpen className="w-4 h-4 text-blue-600" /></span>
              <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">Active sessions</p>
            </div>
            {sessionsLoading ? <Spinner size="sm" /> : (
              <p className="text-3xl font-bold text-slate-900">{activeSessions.length}</p>
            )}
          </div>

          <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-slate-100 p-5 hover:-translate-y-1 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.18s' }}>
            <div className="flex items-center gap-3 mb-3">
              <span className="p-2 bg-purple-50 rounded-xl"><Users className="w-4 h-4 text-purple-600" /></span>
              <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">Total students</p>
            </div>
            {sessionsLoading ? <Spinner size="sm" /> : (
              <p className="text-3xl font-bold text-slate-900">{totalStudents}</p>
            )}
            <Link to="/trainer/students" className="text-xs text-blue-600 hover:underline mt-2 block">View students →</Link>
          </div>

          <div className="pr-fade-in-up pr-panel rounded-2xl shadow-sm p-5 text-white hover:-translate-y-1 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.26s' }}>
            <div className="flex items-center gap-3 mb-3">
              <span className="p-2 bg-blue-700/50 rounded-xl"><CreditCard className="w-4 h-4 text-blue-200" /></span>
              <p className="text-xs font-semibold tracking-widest uppercase text-blue-200">Pending requests</p>
            </div>
            <p className="text-3xl font-bold">{pendingRequests.length}</p>
            <Link to="/trainer/credits" className="text-sm text-blue-200 hover:text-white underline mt-2 block">
              Review →
            </Link>
          </div>

          <div className={`pr-fade-in-up rounded-2xl shadow-sm p-5 hover:-translate-y-1 hover:shadow-md transition-all duration-200 ${failedAssignments.length > 0 ? 'bg-red-50 border border-red-100' : 'bg-white border border-slate-100'}`} style={{ animationDelay: '0.34s' }}>
            <div className="flex items-center gap-3 mb-3">
              <span className="p-2 bg-red-100 rounded-xl"><AlertCircle className="w-4 h-4 text-red-500" /></span>
              <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">Needs attention</p>
            </div>
            <p className="text-3xl font-bold text-slate-900">{failedAssignments.length}</p>
            <p className="text-xs text-slate-400 mt-1">failed / expired interviews</p>
          </div>
        </div>

        {/* ══ Sessions list (cards) ══ */}
        <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-slate-100 p-6" style={{ animationDelay: '0.42s' }}>
          <div className="flex items-center justify-between mb-5">
            <h2 className="text-base font-semibold text-slate-900">Sessions</h2>
            <Link to="/trainer/sessions" className="text-sm text-blue-600 hover:underline font-medium">
              View all →
            </Link>
          </div>
          {sessionsLoading ? (
            <div className="flex justify-center py-6"><Spinner /></div>
          ) : (sessions?.length ?? 0) === 0 ? (
            <div className="flex flex-col items-center py-10 gap-3">
              <div className="w-12 h-12 rounded-2xl bg-blue-50 flex items-center justify-center">
                <BookOpen className="w-5 h-5 text-blue-400" />
              </div>
              <p className="text-gray-400 text-sm">No sessions yet.</p>
              <Link to="/trainer/sessions">
                <button type="button" className="text-sm bg-blue-600 text-white px-4 py-2 rounded-xl hover:bg-blue-700 transition-colors font-medium">
                  Create your first session →
                </button>
              </Link>
            </div>
          ) : (
            <div className="space-y-3">
              {(sessions ?? []).slice(0, 5).map((s) => (
                <div
                  key={s.id}
                  className={`flex items-center justify-between p-4 rounded-xl border border-slate-100 border-l-4 ${statusBorderLeft(s.status)} hover:bg-slate-50 hover:-translate-y-0.5 hover:shadow-sm transition-all duration-200`}
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <div className={`flex-shrink-0 w-2 h-2 rounded-full ${statusDot(s.status)}`} />
                    <div className="min-w-0">
                      <p className="font-semibold text-slate-900 text-sm truncate">{s.name}</p>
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
          )}
        </div>
      </PageContainer>
    </>
  )
}
