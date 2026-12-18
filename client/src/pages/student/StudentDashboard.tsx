import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import {
  FileText, Award, Clock, ChevronRight,
  Play, Upload, BarChart2, Lightbulb, Trophy, Zap,
} from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { Spinner } from '../../components/ui/Spinner'
import { useProfile } from '../../hooks/useProfile'
import { useWallet } from '../../hooks/useCredits'
import { useAttempts } from '../../hooks/useInterviews'
import { useReport } from '../../hooks/useReports'
import { useJobTarget } from '../../hooks/useJobTarget'

/* ── Profile completion score ── */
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
    year: 'numeric', month: 'short', day: 'numeric',
  })
}

function daysUntil(iso: string): number {
  return Math.ceil((new Date(iso).getTime() - Date.now()) / 86400000)
}

function statusChip(status: string): string {
  switch (status) {
    case 'COMPLETED': return 'bg-green-100 text-green-700'
    case 'IN_PROGRESS': return 'bg-blue-100 text-blue-700'
    case 'FAILED': case 'EXPIRED': case 'CANCELLED': return 'bg-red-100 text-red-700'
    default: return 'bg-gray-100 text-gray-700'
  }
}

function statusBorder(status: string): string {
  switch (status) {
    case 'IN_PROGRESS': return 'border-blue-500'
    case 'COMPLETED': return 'border-green-500'
    case 'FAILED': case 'EXPIRED': return 'border-red-400'
    default: return 'border-blue-300'
  }
}

function scoreChip(score: number): string {
  if (score >= 70) return 'bg-green-100 text-green-700'
  if (score >= 50) return 'bg-yellow-100 text-yellow-700'
  return 'bg-red-100 text-red-700'
}

function readinessLabel(completedCount: number): string {
  if (completedCount >= 10) return 'Advanced'
  if (completedCount >= 3) return 'Intermediate'
  return 'Beginner'
}

/* ── Animated circular progress ring ── */
function CircleProgress({
  pct, size = 100, stroke = 8,
  color = '#2563eb', trackColor = 'rgba(37,99,235,0.12)',
}: {
  pct: number; size?: number; stroke?: number; color?: string; trackColor?: string
}) {
  const [mounted, setMounted] = useState(false)
  useEffect(() => {
    const t = setTimeout(() => setMounted(true), 80)
    return () => clearTimeout(t)
  }, [])
  const r = (size - stroke) / 2
  const circ = 2 * Math.PI * r
  const dash = (pct / 100) * circ
  return (
    <svg width={size} height={size} style={{ transform: 'rotate(-90deg)' }} aria-hidden="true">
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={trackColor} strokeWidth={stroke} />
      <circle
        cx={size / 2} cy={size / 2} r={r} fill="none"
        stroke={color} strokeWidth={stroke}
        strokeDasharray={circ}
        strokeDashoffset={mounted ? circ - dash : circ}
        strokeLinecap="round"
        style={{ transition: 'stroke-dashoffset 1.3s cubic-bezier(0.4,0,0.2,1)' }}
      />
    </svg>
  )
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
  const creditsBalance = wallet?.balance ?? 0
  const level = readinessLabel(historyInterviews.length)

  return (
    <>
      <style>{`
        @keyframes sd-float-a {
          0%, 100% { transform: translateY(0px) rotate(-1deg); }
          50%       { transform: translateY(-7px) rotate(1deg); }
        }
        @keyframes sd-float-b {
          0%, 100% { transform: translateY(-3px) rotate(0.5deg); }
          50%       { transform: translateY(5px) rotate(-0.5deg); }
        }
        @keyframes sd-score-bar {
          from { width: 0%; }
        }
        .sd-chip-a { animation: sd-float-a 3.6s ease-in-out infinite; }
        .sd-chip-b { animation: sd-float-b 4.1s ease-in-out infinite; animation-delay: 1.1s; }
        .sd-score-bar { animation: sd-score-bar 1.2s cubic-bezier(0.4,0,0.2,1) forwards; }
      `}</style>

      <PageContainer className="bg-gradient-to-br from-blue-50 via-slate-50 to-indigo-50 min-h-screen">

        {/* ══ Custom Hero ══ */}
        <div className="pr-panel relative overflow-hidden rounded-2xl px-8 py-10 mb-8 shadow-xl" style={{ minHeight: '260px' }}>
          {/* Dot pattern */}
          <svg aria-hidden="true" className="pointer-events-none absolute inset-0 w-full h-full opacity-[0.07]">
            <defs>
              <pattern id="sd-dots" x="0" y="0" width="22" height="22" patternUnits="userSpaceOnUse">
                <circle cx="2" cy="2" r="1.5" fill="white" />
              </pattern>
            </defs>
            <rect width="100%" height="100%" fill="url(#sd-dots)" />
          </svg>

          {/* Concentric rings */}
          <div className="pr-pulse-ring pointer-events-none absolute -top-16 -right-16 w-72 h-72 rounded-full border border-white/10" aria-hidden="true" />
          <div className="pr-pulse-ring pointer-events-none absolute -bottom-24 -left-24 w-80 h-80 rounded-full border border-blue-300/10" aria-hidden="true" style={{ animationDelay: '1.2s' }} />

          {/* Shimmer */}
          <div className="pr-shimmer pointer-events-none absolute inset-0 rounded-2xl" aria-hidden="true" />

          <div className="relative z-10 flex flex-col md:flex-row items-start md:items-center justify-between gap-8">
            {/* Left content */}
            <div className="flex-1">
              {/* Badge */}
              <div className="pr-fade-in-up inline-flex items-center gap-2 bg-white/15 backdrop-blur-sm border border-white/20 rounded-full px-3 py-1 mb-4" style={{ animationDelay: '0.05s' }}>
                <span className="w-1.5 h-1.5 rounded-full bg-blue-300" />
                <span className="text-xs font-semibold tracking-widest uppercase text-white/90">Student Portal</span>
              </div>

              <h1 className="pr-fade-in-up text-3xl font-bold text-white mb-1" style={{ animationDelay: '0.1s' }}>
                {profile?.display_name ? `Welcome back, ${profile.display_name}` : 'Dashboard'}
              </h1>
              <p className="pr-fade-in-up text-sm text-blue-200/80 mt-1 mb-6" style={{ animationDelay: '0.18s' }}>
                Track your readiness, practice interviews, and get placed.
              </p>

              {/* Floating info chips */}
              <div className="pr-fade-in-up flex flex-wrap gap-3 mb-6" style={{ animationDelay: '0.26s' }}>
                <div className="sd-chip-a bg-white/15 backdrop-blur-sm border border-white/20 rounded-xl px-3 py-2 flex items-center gap-2">
                  <span className="text-base select-none">🎯</span>
                  <span className="text-white text-xs font-semibold">{historyInterviews.length} interviews done</span>
                </div>
                <div className="sd-chip-b bg-white/15 backdrop-blur-sm border border-white/20 rounded-xl px-3 py-2 flex items-center gap-2">
                  <span className="text-base select-none">💎</span>
                  <span className="text-white text-xs font-semibold">{creditsBalance} credits</span>
                </div>
              </div>

              {/* CTA */}
              <div className="pr-fade-in-up" style={{ animationDelay: '0.34s' }}>
                <Link to="/student/interviews/new">
                  <button
                    type="button"
                    className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-5 py-2.5 rounded-full shadow-sm hover:bg-blue-50 hover:scale-105 transition-all duration-200 focus:outline-none focus:ring-2 focus:ring-white/50"
                  >
                    <Play className="w-3.5 h-3.5" />
                    Start Self-Service Interview
                  </button>
                </Link>
              </div>
            </div>

            {/* Right: Readiness ring */}
            <div className="pr-fade-in-up hidden md:flex flex-shrink-0 flex-col items-center gap-3" style={{ animationDelay: '0.4s' }}>
              <div className="relative">
                {/* Outer pulse rings */}
                <div className="pr-pulse-ring absolute -inset-4 rounded-full border border-white/10" />
                <div className="pr-pulse-ring absolute -inset-2 rounded-full border border-white/15" style={{ animationDelay: '0.8s' }} />
                {/* Ring */}
                <CircleProgress
                  pct={pct}
                  size={150}
                  stroke={12}
                  color="rgba(255,255,255,0.9)"
                  trackColor="rgba(255,255,255,0.12)"
                />
                {/* Center label */}
                <div className="absolute inset-0 flex flex-col items-center justify-center">
                  <span className="text-3xl font-bold text-white leading-none">{pct}</span>
                  <span className="text-blue-200 text-sm font-bold">/100</span>
                </div>
              </div>
              <div className="text-center">
                <p className="text-xs font-semibold tracking-widest uppercase text-blue-200">Profile Score</p>
              </div>
            </div>
          </div>
        </div>

        {/* ══ Stat cards ══ */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-5 mb-6">
          {/* Profile completion */}
          <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-blue-100 p-6 hover:-translate-y-1 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.1s' }}>
            <p className="text-xs font-semibold tracking-widest uppercase text-blue-500 mb-4">Profile completion</p>
            {profileLoading ? (
              <Spinner size="sm" />
            ) : (
              <div className="flex items-center gap-4">
                <div className="relative flex-shrink-0">
                  <CircleProgress pct={pct} size={80} stroke={7} color="#2563eb" trackColor="rgba(37,99,235,0.1)" />
                  <div className="absolute inset-0 flex items-center justify-center">
                    <span className="text-sm font-bold text-blue-700">{pct}%</span>
                  </div>
                </div>
                <div className="min-w-0">
                  {profile?.resume_extraction_status && (
                    <span className={`inline-flex items-center text-xs font-semibold px-2.5 py-1 rounded-full ${extractionChip[profile.resume_extraction_status] ?? 'bg-gray-100 text-gray-700'}`}>
                      Resume: {profile.resume_extraction_status}
                    </span>
                  )}
                  <p className="text-xs text-gray-400 mt-1.5">
                    {pct < 100 ? 'Complete your profile to improve matches' : 'Profile complete!'}
                  </p>
                </div>
              </div>
            )}
          </div>

          {/* Credits */}
          <div className="pr-fade-in-up pr-panel rounded-2xl shadow-sm p-6 text-white hover:-translate-y-1 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.18s' }}>
            <div className="flex items-center justify-between mb-3">
              <p className="text-xs font-semibold tracking-widest uppercase text-blue-200">Credits</p>
              <div className="p-2 bg-blue-700/50 rounded-xl">
                <Zap className="w-4 h-4 text-blue-200" />
              </div>
            </div>
            {walletLoading ? (
              <Spinner size="sm" color="text-white" />
            ) : (
              <div className="flex items-end gap-2">
                <span className="text-4xl font-bold" data-testid="credits-balance">
                  {creditsBalance}
                </span>
                <span className="text-blue-200 mb-0.5 text-sm">credits</span>
              </div>
            )}
            <Link to="/student/credits" className="text-sm text-blue-200 hover:text-white underline mt-3 block">
              View history →
            </Link>
          </div>

          {/* Job target */}
          <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-blue-100 p-6 hover:-translate-y-1 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.26s' }}>
            <div className="flex items-center justify-between mb-3">
              <p className="text-xs font-semibold tracking-widest uppercase text-blue-500">Job target</p>
              <div className="p-2 bg-amber-50 rounded-xl">
                <Trophy className="w-4 h-4 text-amber-500" />
              </div>
            </div>
            {jobTarget ? (
              <>
                <p className="text-xl font-bold text-blue-900 mb-1">{jobTarget.job_role_name}</p>
                <span className={`inline-flex items-center text-xs font-semibold px-2.5 py-1 rounded-full ${
                  level === 'Advanced' ? 'bg-green-100 text-green-700' :
                  level === 'Intermediate' ? 'bg-blue-100 text-blue-700' :
                  'bg-gray-100 text-gray-700'
                }`}>
                  {level}
                </span>
              </>
            ) : (
              <p className="text-gray-400 text-sm mb-1">Not set yet</p>
            )}
            <Link to="/student/profile" className="text-sm text-blue-600 hover:underline mt-2 block">
              {jobTarget ? 'Change target →' : 'Set target →'}
            </Link>
          </div>
        </div>

        {/* ══ Quick actions strip ══ */}
        <div className="pr-fade-in-up grid grid-cols-2 sm:grid-cols-4 gap-3 mb-8" style={{ animationDelay: '0.32s' }}>
          {[
            { label: 'Start Interview', icon: Play, to: '/student/interviews/new', bg: 'bg-blue-600 hover:bg-blue-700', text: 'text-white', ring: '' },
            { label: 'Upload Resume', icon: Upload, to: '/student/profile', bg: 'bg-purple-50 hover:bg-purple-100', text: 'text-purple-700', ring: 'border border-purple-200' },
            { label: 'View Reports', icon: BarChart2, to: '/student/interviews', bg: 'bg-green-50 hover:bg-green-100', text: 'text-green-700', ring: 'border border-green-200' },
            { label: 'Recommendations', icon: Lightbulb, to: '/student/recommendations', bg: 'bg-orange-50 hover:bg-orange-100', text: 'text-orange-700', ring: 'border border-orange-200' },
          ].map(({ label, icon: Icon, to, bg, text, ring }) => (
            <Link
              key={to}
              to={to}
              className={`flex items-center justify-center gap-2 ${bg} ${text} ${ring} rounded-xl px-4 py-3 text-sm font-semibold hover:scale-[1.02] transition-all duration-200 shadow-sm`}
            >
              <Icon className="w-4 h-4" />
              {label}
            </Link>
          ))}
        </div>

        {/* ══ Upcoming interviews (cards) ══ */}
        <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-blue-100 p-6 mb-6" style={{ animationDelay: '0.38s' }}>
          <h2 className="text-base font-semibold text-blue-900 flex items-center gap-2 mb-4">
            <span className="p-1.5 bg-blue-50 rounded-full">
              <Clock className="w-4 h-4 text-blue-600" />
            </span>
            Upcoming interviews
          </h2>
          {attemptsLoading ? (
            <div className="flex justify-center py-4"><Spinner /></div>
          ) : upcomingInterviews.length === 0 ? (
            <div className="flex flex-col items-center py-10 gap-4">
              <div className="w-14 h-14 rounded-2xl bg-blue-50 flex items-center justify-center">
                <Clock className="w-6 h-6 text-blue-400" />
              </div>
              <div className="text-center">
                <p className="font-semibold text-blue-900 text-sm">No upcoming interviews</p>
                <p className="text-gray-400 text-xs mt-1">Start a self-service interview to practice</p>
              </div>
              <Link to="/student/interviews/new">
                <button type="button" className="text-sm bg-blue-600 text-white px-4 py-2 rounded-xl hover:bg-blue-700 transition-colors font-medium">
                  Schedule one now →
                </button>
              </Link>
            </div>
          ) : (
            <div className="space-y-3">
              {upcomingInterviews.map((a) => (
                <div key={a.id} className={`flex items-center justify-between p-4 rounded-xl border-l-4 ${statusBorder(a.status)} bg-blue-50/50 hover:bg-blue-50 transition-colors`}>
                  <div>
                    <p className="font-semibold text-blue-900">{a.job_role_name ?? 'Interview'}</p>
                    {a.scheduled_at && (
                      <p className="text-xs text-gray-500 mt-0.5">
                        {formatDate(a.scheduled_at)}
                        {daysUntil(a.scheduled_at) >= 0 && (
                          <span className="ml-2 text-blue-600 font-semibold">
                            (in {daysUntil(a.scheduled_at)}d)
                          </span>
                        )}
                      </p>
                    )}
                  </div>
                  <div className="flex items-center gap-3">
                    <span className={`text-xs font-semibold px-3 py-1 rounded-full ${statusChip(a.status)}`}>
                      {a.status}
                    </span>
                    <Link to={`/student/interviews/${a.id}`}>
                      <ChevronRight className="w-4 h-4 text-blue-400" />
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* ══ Interview history ══ */}
        <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-blue-100 p-6 mb-6" style={{ animationDelay: '0.44s' }}>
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
                    <tr key={a.id} className="hover:bg-blue-50 transition-colors group">
                      <td className="py-3 pr-4 text-gray-500 text-xs">{formatDate(a.created_at)}</td>
                      <td className="py-3 pr-4 font-medium text-blue-900">{a.job_role_name ?? '—'}</td>
                      <td className="py-3 pr-4">
                        <span className={`text-xs font-semibold px-2.5 py-1 rounded-full ${statusChip(a.status)}`}>
                          {a.status}
                        </span>
                      </td>
                      <td className="py-3 pr-4">
                        {a.overall_score != null ? (
                          <div className="flex items-center gap-2">
                            <span className={`text-xs font-bold px-2.5 py-1 rounded-full ${scoreChip(a.overall_score)}`}>
                              {a.overall_score}/100
                            </span>
                            <div className="hidden sm:block w-16 h-1.5 bg-gray-100 rounded-full overflow-hidden">
                              <div
                                className={`h-full rounded-full sd-score-bar ${a.overall_score >= 70 ? 'bg-green-500' : a.overall_score >= 50 ? 'bg-yellow-500' : 'bg-red-400'}`}
                                style={{ width: `${a.overall_score}%` }}
                              />
                            </div>
                          </div>
                        ) : (
                          <span className="text-gray-400">—</span>
                        )}
                      </td>
                      <td className="py-3">
                        {a.report_id && (
                          <Link to={`/student/reports/${a.report_id}`} className="text-blue-600 hover:underline font-medium text-xs whitespace-nowrap">
                            View report →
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

        {/* ══ Latest report preview ══ */}
        {latestReport && (
          <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-blue-100 p-6" style={{ animationDelay: '0.5s' }}>
            <h2 className="text-base font-semibold text-blue-900 flex items-center gap-2 mb-5">
              <span className="p-1.5 bg-blue-50 rounded-full">
                <Award className="w-4 h-4 text-blue-600" />
              </span>
              Latest report snapshot
            </h2>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
              {/* Score ring + overall */}
              <div className="flex items-center gap-5">
                <div className="relative flex-shrink-0">
                  <CircleProgress
                    pct={latestReport.overall_score ?? 0}
                    size={90}
                    stroke={8}
                    color="#2563eb"
                    trackColor="rgba(37,99,235,0.1)"
                  />
                  <div className="absolute inset-0 flex flex-col items-center justify-center">
                    <span className="text-xl font-bold text-blue-700 leading-none">{latestReport.overall_score ?? '—'}</span>
                    <span className="text-blue-400 text-[9px] font-semibold uppercase">/100</span>
                  </div>
                </div>
                <div>
                  <p className="text-xs font-semibold tracking-widest uppercase text-blue-500 mb-2">Score dimensions</p>
                  {[
                    { label: 'Technical', pct: latestReport.technical_score ?? 0, color: 'bg-blue-500' },
                    { label: 'Communication', pct: latestReport.communication_score ?? 0, color: 'bg-purple-500' },
                    { label: 'Behavioral', pct: latestReport.behavioural_score ?? 0, color: 'bg-green-500' },
                  ].map(({ label, pct: score, color }) => (
                    <div key={label} className="mb-1.5">
                      <div className="flex justify-between text-xs mb-0.5">
                        <span className="text-gray-500">{label}</span>
                        <span className="font-semibold text-gray-700">{score ?? '—'}</span>
                      </div>
                      <div className="h-1.5 bg-gray-100 rounded-full overflow-hidden w-32">
                        <div
                          className={`h-full rounded-full sd-score-bar ${color}`}
                          style={{ width: `${score ?? 0}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Strengths + gaps */}
              <div className="space-y-3">
                {latestReport.strengths && latestReport.strengths.length > 0 && (
                  <div>
                    <p className="text-xs font-semibold tracking-widest uppercase text-green-600 mb-2">Top strengths</p>
                    <div className="flex flex-wrap gap-1.5">
                      {latestReport.strengths.slice(0, 3).map((s) => (
                        <span key={s} className="bg-green-50 text-green-700 border border-green-200 text-xs font-semibold px-2.5 py-1 rounded-full">{s}</span>
                      ))}
                    </div>
                  </div>
                )}
                {latestReport.knowledge_gaps && latestReport.knowledge_gaps.length > 0 && (
                  <div>
                    <p className="text-xs font-semibold tracking-widest uppercase text-orange-500 mb-2">Knowledge gaps</p>
                    <div className="flex flex-wrap gap-1.5">
                      {latestReport.knowledge_gaps.slice(0, 3).map((g) => (
                        <span key={g} className="bg-orange-50 text-orange-700 border border-orange-200 text-xs font-semibold px-2.5 py-1 rounded-full">{g}</span>
                      ))}
                    </div>
                  </div>
                )}
                <Link to={`/student/reports/${latestReport.id}`} className="text-sm text-blue-600 hover:underline font-medium mt-1 block">
                  View full report →
                </Link>
              </div>
            </div>
          </div>
        )}
      </PageContainer>
    </>
  )
}
