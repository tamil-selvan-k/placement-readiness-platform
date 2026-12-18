import { Link } from 'react-router-dom'
import { Users, BookOpen, CreditCard, AlertCircle, ChevronRight } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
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
    <PageContainer className="bg-slate-50 min-h-screen">
      <PageHero badge="Trainer Portal" title="Dashboard" subtitle="Manage sessions, students, and credit requests" />

      {/* Stats row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-slate-100 p-5 hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.1s' }}>
          <div className="flex items-center gap-3 mb-2">
            <span className="p-2 bg-blue-50 rounded-xl"><BookOpen className="w-4 h-4 text-blue-600" /></span>
            <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">Active sessions</p>
          </div>
          {sessionsLoading ? <Spinner size="sm" /> : (
            <p className="text-3xl font-bold text-slate-900">{activeSessions.length}</p>
          )}
        </div>

        <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-slate-100 p-5 hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.18s' }}>
          <div className="flex items-center gap-3 mb-2">
            <span className="p-2 bg-blue-50 rounded-xl"><Users className="w-4 h-4 text-blue-600" /></span>
            <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">Total students</p>
          </div>
          {sessionsLoading ? <Spinner size="sm" /> : (
            <p className="text-3xl font-bold text-slate-900">{totalStudents}</p>
          )}
        </div>

        <div className="pr-fade-in-up pr-panel rounded-2xl shadow-sm p-5 text-white hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.26s' }}>
          <div className="flex items-center gap-3 mb-2">
            <span className="p-2 bg-blue-700 rounded-xl"><CreditCard className="w-4 h-4 text-blue-200" /></span>
            <p className="text-xs font-semibold tracking-widest uppercase text-blue-200">Pending requests</p>
          </div>
          <p className="text-3xl font-bold">{pendingRequests.length}</p>
          <Link
            to="/trainer/credits"
            className="text-sm text-blue-200 hover:text-white underline mt-2 block"
          >
            Review →
          </Link>
        </div>

        <div
          className={`pr-fade-in-up rounded-2xl shadow-sm p-5 hover:-translate-y-0.5 hover:shadow-md transition-all duration-200 ${failedAssignments.length > 0 ? 'bg-red-50 border border-red-100' : 'bg-white border border-slate-100'}`}
          style={{ animationDelay: '0.34s' }}
        >
          <div className="flex items-center gap-3 mb-2">
            <span className="p-2 bg-red-100 rounded-xl"><AlertCircle className="w-4 h-4 text-red-600" /></span>
            <p className="text-xs font-semibold tracking-widest uppercase text-slate-500">Needs attention</p>
          </div>
          <p className="text-3xl font-bold text-slate-900">{failedAssignments.length}</p>
          <p className="text-xs text-slate-500 mt-1">failed / expired interviews</p>
        </div>
      </div>

      {/* Sessions list */}
      <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-slate-100 p-6" style={{ animationDelay: '0.42s' }}>
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-semibold text-slate-900">Sessions</h2>
          <Link
            to="/trainer/sessions"
            className="text-sm text-blue-600 hover:underline font-medium"
          >
            View all →
          </Link>
        </div>
        {sessionsLoading ? (
          <div className="flex justify-center py-4"><Spinner /></div>
        ) : sessions?.length === 0 ? (
          <p className="text-gray-400 text-sm">No sessions yet.</p>
        ) : (
          <ul className="divide-y divide-slate-50">
            {(sessions ?? []).slice(0, 5).map((s) => (
              <li key={s.id} className="py-3 flex items-center justify-between">
                <div>
                  <p className="font-medium text-slate-900">{s.name}</p>
                  <p className="text-xs text-slate-500">
                    {s.group_count ?? 0} groups · {s.enrollment_count ?? 0} students
                    {s.starts_at && ` · ${formatDate(s.starts_at)}`}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <span className={`text-xs font-semibold px-3 py-1 rounded-full ${statusChip(s.status)}`}>
                    {s.status}
                  </span>
                  <Link to={`/trainer/sessions/${s.id}`}>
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
