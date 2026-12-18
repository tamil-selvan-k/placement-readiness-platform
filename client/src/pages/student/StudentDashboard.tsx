import { Link } from 'react-router-dom'
import { Plus, FileText, Award, Clock, ChevronRight } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Spinner } from '../../components/ui/Spinner'
import { useProfile } from '../../hooks/useProfile'
import { useWallet } from '../../hooks/useCredits'
import { useAttempts } from '../../hooks/useInterviews'
import { useReport } from '../../hooks/useReports'
import { useJobTarget } from '../../hooks/useJobTarget'

function profileCompletion(
  profile: { display_name?: string; resume_file_id?: string } | undefined,
  jobTarget: { job_role_id?: string } | null | undefined
): number {
  if (!profile) return 0
  let score = 0
  if (profile.display_name) score++
  if (profile.resume_file_id) score++
  if (jobTarget?.job_role_id) score++
  return Math.round((score / 3) * 100)
}

const extractionChip: Record<string, string> = {
  PENDING: 'bg-gray-100 text-gray-700',
  EXTRACTING: 'bg-blue-100 text-blue-700',
  EXTRACTED: 'bg-green-100 text-green-700',
  FAILED: 'bg-red-100 text-red-700',
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

function statusChip(status: string): string {
  switch (status) {
    case 'COMPLETED': return 'bg-green-100 text-green-700'
    case 'IN_PROGRESS': return 'bg-blue-100 text-blue-700'
    case 'FAILED': case 'EXPIRED': case 'CANCELLED': return 'bg-red-100 text-red-700'
    default: return 'bg-gray-100 text-gray-700'
  }
}

export default function StudentDashboard() {
  const { data: profile, isLoading: profileLoading } = useProfile()
  const { data: wallet, isLoading: walletLoading } = useWallet()
  const { data: attempts, isLoading: attemptsLoading } = useAttempts()
  const { data: jobTarget } = useJobTarget()

  const latestCompletedAttempt = attempts?.find((a) => a.status === 'COMPLETED' && a.report_id)
  const { data: latestReport } = useReport(latestCompletedAttempt?.report_id ?? '')

  const upcomingInterviews = attempts?.filter(
    (a) => a.status === 'READY' || a.status === 'CREATED'
  ) ?? []

  const historyInterviews = attempts?.filter((a) =>
    ['COMPLETED', 'FAILED', 'EXPIRED', 'CANCELLED'].includes(a.status)
  ) ?? []

  const pct = profileCompletion(profile, jobTarget)

  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <PageHero
        badge="Student Portal"
        title="Dashboard"
        subtitle={profile?.display_name ? `Welcome back, ${profile.display_name}` : 'Welcome back'}
      >
        <Link to="/student/interviews/new">
          <button
            type="button"
            className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-5 py-2.5 rounded-full shadow-sm hover:bg-blue-50 transition-colors"
          >
            <Plus className="w-4 h-4" />
            Start Self-Service Interview
          </button>
        </Link>
      </PageHero>

      {/* Stats row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-5 mb-8">
        {/* Profile completion */}
        <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-blue-100 p-6 hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.1s' }}>
          <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-3">
            Profile completion
          </p>
          {profileLoading ? (
            <Spinner size="sm" />
          ) : (
            <>
              <div className="flex items-end gap-2 mb-2">
                <span className="text-4xl font-bold text-blue-900">{pct}%</span>
              </div>
              <div
                className="w-full bg-blue-100 rounded-full h-2"
                role="progressbar"
                aria-valuenow={pct}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label="Profile completion"
              >
                <div
                  className="bg-blue-600 h-2 rounded-full transition-all"
                  style={{ width: `${pct}%` }}
                />
              </div>
              {profile?.resume_extraction_status && (
                <span
                  className={`mt-3 inline-flex items-center text-xs font-semibold px-3 py-1 rounded-full ${extractionChip[profile.resume_extraction_status] ?? 'bg-gray-100 text-gray-700'}`}
                >
                  Resume: {profile.resume_extraction_status}
                </span>
              )}
            </>
          )}
        </div>

        {/* Credits */}
        <div className="pr-fade-in-up pr-panel rounded-2xl shadow-sm p-6 text-white hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.18s' }}>
          <p className="text-xs font-semibold tracking-widest uppercase text-blue-200 mb-3">
            Credits
          </p>
          {walletLoading ? (
            <Spinner size="sm" color="text-white" />
          ) : (
            <div className="flex items-end gap-2">
              <span
                className="text-4xl font-bold"
                data-testid="credits-balance"
              >
                {wallet?.balance ?? 0}
              </span>
              <span className="text-blue-200 mb-0.5">credits</span>
            </div>
          )}
          <Link
            to="/student/credits"
            className="text-sm text-blue-200 hover:text-white underline mt-3 block"
          >
            View history →
          </Link>
        </div>

        {/* Job target */}
        <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-blue-100 p-6 hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.26s' }}>
          <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-3">
            Job target
          </p>
          {jobTarget ? (
            <p className="text-xl font-bold text-blue-900">{jobTarget.job_role_name}</p>
          ) : (
            <p className="text-gray-400 text-sm">Not set</p>
          )}
          <Link
            to="/student/profile"
            className="text-sm text-blue-600 hover:underline mt-3 block"
          >
            {jobTarget ? 'Change target →' : 'Set target →'}
          </Link>
        </div>
      </div>

      {/* Upcoming assigned interviews */}
      <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-blue-100 p-6 mb-6" style={{ animationDelay: '0.34s' }}>
        <h2 className="text-base font-semibold text-blue-900 flex items-center gap-2 mb-4">
          <span className="p-1.5 bg-blue-50 rounded-full">
            <Clock className="w-4 h-4 text-blue-600" />
          </span>
          Upcoming interviews
        </h2>
        {attemptsLoading ? (
          <div className="flex justify-center py-4"><Spinner /></div>
        ) : upcomingInterviews.length === 0 ? (
          <p className="text-gray-400 text-sm">No upcoming interviews.</p>
        ) : (
          <ul className="divide-y divide-blue-50">
            {upcomingInterviews.map((a) => (
              <li key={a.id} className="py-3 flex items-center justify-between">
                <div>
                  <p className="font-medium text-blue-900">{a.job_role_name ?? 'Interview'}</p>
                  {a.scheduled_at && (
                    <p className="text-sm text-gray-500">{formatDate(a.scheduled_at)}</p>
                  )}
                </div>
                <div className="flex items-center gap-3">
                  <span
                    className={`text-xs font-semibold px-3 py-1 rounded-full ${statusChip(a.status)}`}
                  >
                    {a.status}
                  </span>
                  <Link to={`/student/interviews/${a.id}`}>
                    <ChevronRight className="w-4 h-4 text-blue-400" />
                  </Link>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Interview history */}
      <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-blue-100 p-6 mb-6" style={{ animationDelay: '0.42s' }}>
        <h2 className="text-base font-semibold text-blue-900 flex items-center gap-2 mb-4">
          <span className="p-1.5 bg-blue-50 rounded-full">
            <FileText className="w-4 h-4 text-blue-600" />
          </span>
          Interview history
        </h2>
        {attemptsLoading ? (
          <div className="flex justify-center py-4"><Spinner /></div>
        ) : historyInterviews.length === 0 ? (
          <p className="text-gray-400 text-sm">No completed interviews yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead>
                <tr className="text-left text-blue-600 border-b border-blue-50">
                  <th className="pb-2 pr-4 font-semibold text-xs uppercase tracking-wide">Date</th>
                  <th className="pb-2 pr-4 font-semibold text-xs uppercase tracking-wide">Role</th>
                  <th className="pb-2 pr-4 font-semibold text-xs uppercase tracking-wide">Status</th>
                  <th className="pb-2 pr-4 font-semibold text-xs uppercase tracking-wide">Score</th>
                  <th className="pb-2 font-semibold text-xs uppercase tracking-wide" />
                </tr>
              </thead>
              <tbody className="divide-y divide-blue-50">
                {historyInterviews.map((a) => (
                  <tr key={a.id} className="hover:bg-blue-50 transition-colors">
                    <td className="py-3 pr-4 text-gray-600">{formatDate(a.created_at)}</td>
                    <td className="py-3 pr-4 font-medium text-blue-900">{a.job_role_name ?? '—'}</td>
                    <td className="py-3 pr-4">
                      <span className={`text-xs font-semibold px-3 py-1 rounded-full ${statusChip(a.status)}`}>
                        {a.status}
                      </span>
                    </td>
                    <td className="py-3 pr-4 text-gray-700">
                      {a.overall_score != null ? `${a.overall_score}/100` : '—'}
                    </td>
                    <td className="py-3">
                      {a.report_id && (
                        <Link
                          to={`/student/reports/${a.report_id}`}
                          className="text-blue-600 hover:underline font-medium"
                        >
                          View report
                        </Link>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Latest report summary */}
      {latestReport && (
        <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6">
          <h2 className="text-base font-semibold text-blue-900 flex items-center gap-2 mb-4">
            <span className="p-1.5 bg-blue-50 rounded-full">
              <Award className="w-4 h-4 text-blue-600" />
            </span>
            Latest report summary
          </h2>
          <div className="flex flex-col sm:flex-row gap-6">
            <div className="text-center bg-blue-50 rounded-2xl px-8 py-4">
              <p className="text-5xl font-bold text-blue-700">{latestReport.overall_score ?? '—'}</p>
              <p className="text-xs font-semibold tracking-widest uppercase text-blue-500 mt-1">
                Overall score
              </p>
            </div>
            <div className="flex-1 space-y-3">
              {latestReport.strengths && latestReport.strengths.length > 0 && (
                <div>
                  <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-1">
                    Top strength
                  </p>
                  <p className="text-sm text-blue-900">{latestReport.strengths[0]}</p>
                </div>
              )}
              {latestReport.areas_for_improvement && latestReport.areas_for_improvement.length > 0 && (
                <div>
                  <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-1">
                    Top gap
                  </p>
                  <p className="text-sm text-blue-900">{latestReport.areas_for_improvement[0]}</p>
                </div>
              )}
            </div>
          </div>
          {latestReport.knowledge_gaps && latestReport.knowledge_gaps.length > 0 && (
            <div className="mt-4">
              <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-2">
                Knowledge gaps
              </p>
              <div className="flex flex-wrap gap-2">
                {latestReport.knowledge_gaps.map((gap) => (
                  <span
                    key={gap}
                    className="bg-blue-100 text-blue-700 text-xs font-semibold px-3 py-1 rounded-full"
                  >
                    {gap}
                  </span>
                ))}
              </div>
            </div>
          )}
          <div className="mt-4">
            <Link
              to={`/student/reports/${latestReport.id}`}
              className="text-sm text-blue-600 hover:underline font-medium"
            >
              View full report →
            </Link>
          </div>
        </div>
      )}
    </PageContainer>
  )
}
