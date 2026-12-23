import { useState, useEffect } from 'react'
import { useParams } from 'react-router-dom'
import { CheckCircle, ChevronDown, ChevronUp } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Spinner } from '../../components/ui/Spinner'
import {
  useReport,
  useEvaluations,
  useRecommendations,
  useGrantConsent,
  useRevokeConsent,
} from '../../hooks/useReports'
import { Skeleton, SkeletonHero } from '../../components/ui/Skeleton'

function ReportPageSkeleton() {
  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <SkeletonHero />
      {/* Score gauge + overall */}
      <div className="animate-pulse bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 p-8 mb-6 flex flex-col items-center gap-4">
        <Skeleton className="w-36 h-36 rounded-full" />
        <Skeleton className="h-5 w-32" />
        <Skeleton className="h-3 w-48" />
      </div>
      {/* Score bars */}
      <div className="animate-pulse bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 p-6 mb-6 space-y-4">
        <Skeleton className="h-5 w-32 mb-2" />
        {[1, 2, 3].map((i) => (
          <div key={i}>
            <div className="flex justify-between mb-1">
              <Skeleton className="h-4 w-28" />
              <Skeleton className="h-4 w-12" />
            </div>
            <Skeleton className="h-2.5 w-full rounded-full" />
          </div>
        ))}
      </div>
      {/* Dimension accordions */}
      <div className="space-y-3">
        {[1, 2, 3].map((i) => (
          <div key={i} className="animate-pulse bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 p-5">
            <div className="flex items-center justify-between">
              <Skeleton className="h-5 w-40" />
              <Skeleton className="h-5 w-12" />
            </div>
          </div>
        ))}
      </div>
    </PageContainer>
  )
}

function ScoreBar({ label, score, max = 100 }: { label: string; score?: number; max?: number }) {
  const pct = score != null ? Math.round((score / max) * 100) : 0
  return (
    <div>
      <div className="flex justify-between mb-1">
        <span className="text-sm font-medium text-blue-900 dark:text-blue-200">{label}</span>
        <span className="text-sm font-semibold text-blue-700">
          {score != null ? `${score}/${max}` : '—'}
        </span>
      </div>
      <div className="w-full bg-blue-100 rounded-full h-2.5">
        <div
          className="bg-blue-600 h-2.5 rounded-full transition-all"
          style={{ width: `${pct}%` }}
          role="progressbar"
          aria-valuenow={pct}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label={`${label}: ${pct}%`}
        />
      </div>
    </div>
  )
}

function CircleGauge({ score }: { score?: number }) {
  const val = score ?? 0
  const r = 54
  const circumference = 2 * Math.PI * r
  const dash = circumference * (val / 100)

  return (
    <div className="relative inline-flex items-center justify-center">
      <svg width="140" height="140" viewBox="0 0 140 140" aria-hidden="true">
        <circle cx="70" cy="70" r={r} fill="none" stroke="#DBEAFE" strokeWidth="12" />
        <circle
          cx="70"
          cy="70"
          r={r}
          fill="none"
          stroke="#2563EB"
          strokeWidth="12"
          strokeDasharray={`${dash} ${circumference}`}
          strokeLinecap="round"
          transform="rotate(-90 70 70)"
        />
      </svg>
      <div className="absolute text-center">
        <p className="text-3xl font-bold text-blue-900 dark:text-blue-200" data-testid="overall-score">
          {score ?? '—'}
        </p>
        <p className="text-xs text-blue-500 font-semibold">/ 100</p>
      </div>
    </div>
  )
}

export default function ReportPage() {
  const { id = '' } = useParams<{ id: string }>()
  const { data: report, isLoading: reportLoading } = useReport(id)
  const { data: evaluations = [], isLoading: evalLoading } = useEvaluations(id)
  const { data: recommendations = [] } = useRecommendations(id)
  const { mutate: grantConsent, isPending: granting } = useGrantConsent()
  const { mutate: revokeConsent, isPending: revoking } = useRevokeConsent()

  const [openDimension, setOpenDimension] = useState<string | null>(null)
  const [consentEnabled, setConsentEnabled] = useState(false)

  const hasConsent = report?.consent_list && report.consent_list.length > 0
  const firstConsent = report?.consent_list?.[0]

  const handleConsentToggle = () => {
    if (consentEnabled && firstConsent) {
      revokeConsent(
        { reportId: id, consentId: firstConsent.id },
        { onSuccess: () => setConsentEnabled(false) }
      )
    } else {
      grantConsent(
        { reportId: id },
        { onSuccess: () => setConsentEnabled(true) }
      )
    }
  }

  // Sync local consent state with server data once it loads
  useEffect(() => {
    if (hasConsent) setConsentEnabled(true)
  }, [hasConsent])


  if (reportLoading || evalLoading) return <ReportPageSkeleton />

  if (!report) {
    return (
      <PageContainer className="bg-blue-50 min-h-screen">
        <PageHero
          badge="Interview Report"
          title="Preparing Your Report"
          subtitle="Your interview is being evaluated. This takes about a minute."
        />
        <div className="flex flex-col items-center gap-4 py-16">
          <Spinner />
          <p className="text-sm text-blue-600 font-medium">Report is being prepared, please wait…</p>
          <p className="text-xs text-gray-400">This page will update automatically.</p>
        </div>
      </PageContainer>
    )
  }

  if (report.status === 'PENDING' || report.status === 'GENERATING') {
    return (
      <PageContainer className="bg-blue-50 min-h-screen">
        <PageHero
          badge="Interview Report"
          title="Generating Your Report"
          subtitle="Our AI is analysing your interview performance. This takes about a minute."
        />
        <div className="flex flex-col items-center gap-4 py-16">
          <Spinner />
          <p className="text-sm text-blue-600 font-medium">Report is being generated, please wait…</p>
          <p className="text-xs text-gray-400">This page will update automatically.</p>
        </div>
      </PageContainer>
    )
  }

  if (report.status === 'FAILED') {
    return (
      <PageContainer className="bg-blue-50 min-h-screen">
        <PageHero badge="Interview Report" title="Report Generation Failed" subtitle="" />
        <div className="flex flex-col items-center gap-4 py-16">
          <p className="text-red-600 font-medium">We were unable to generate your report at this time.</p>
          <p className="text-sm text-gray-500">Please contact support or try completing another interview.</p>
        </div>
      </PageContainer>
    )
  }

  const knowledgeGaps = [
    ...(report.knowledge_gaps ?? []),
    ...recommendations.flatMap((r) => (r.priority === 'HIGH' ? [r.skill_area] : [])),
  ].filter((v, i, arr) => arr.indexOf(v) === i)

  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <PageHero
        badge="Interview Report"
        title="Your Results"
        subtitle="Detailed performance breakdown and actionable feedback"
      />

      {/* Overall score + scores */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
        <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-blue-100 p-8 flex flex-col items-center hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.1s' }}>
          <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-4">
            Overall readiness score
          </p>
          <CircleGauge score={report.overall_score} />
          <p
            className={`mt-3 text-xs font-semibold px-3 py-1 rounded-full ${
              report.status === 'READY' ? 'bg-green-100 text-green-700' : 'bg-yellow-100 text-yellow-700'
            }`}
          >
            {report.status}
          </p>
        </div>

        <div className="pr-fade-in-up bg-white rounded-2xl shadow-sm border border-blue-100 p-8 space-y-5 hover:-translate-y-0.5 hover:shadow-md transition-all duration-200" style={{ animationDelay: '0.18s' }}>
          <p className="text-xs font-semibold tracking-widest uppercase text-blue-600">
            Score breakdown
          </p>
          <ScoreBar label="Technical" score={report.technical_score} />
          <ScoreBar label="Communication" score={report.communication_score} />
          {report.behavioural_score != null && (
            <ScoreBar label="Behavioural" score={report.behavioural_score} />
          )}
        </div>
      </div>

      {/* Dimension accordion */}
      {!evalLoading && evaluations.length > 0 && (
        <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6 mb-6">
          <h2 className="text-base font-semibold text-blue-900 dark:text-blue-200 mb-4">Evaluation dimensions</h2>
          <div className="divide-y divide-blue-50">
            {evaluations.map((dim) => (
              <div key={dim.id}>
                <button
                  type="button"
                  className="w-full py-3 flex items-center justify-between text-left hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors px-1 rounded-lg"
                  aria-expanded={openDimension === dim.id}
                  onClick={() =>
                    setOpenDimension((prev) => (prev === dim.id ? null : dim.id))
                  }
                >
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 bg-blue-100 rounded-xl flex items-center justify-center">
                      <span className="text-sm font-bold text-blue-700">
                        {dim.score}
                      </span>
                    </div>
                    <div>
                      <p className="font-medium text-blue-900 dark:text-blue-200 text-sm">{dim.name}</p>
                      <p className="text-xs text-gray-400">
                        Weight: {(dim.weight * 100).toFixed(0)}% · {dim.score}/{dim.max_score}
                      </p>
                    </div>
                  </div>
                  {openDimension === dim.id ? (
                    <ChevronUp className="w-4 h-4 text-blue-400" aria-hidden="true" />
                  ) : (
                    <ChevronDown className="w-4 h-4 text-blue-400" aria-hidden="true" />
                  )}
                </button>
                {openDimension === dim.id && (
                  <div className="pb-4 px-1">
                    {dim.rationale && (
                      <p className="text-sm text-gray-700 mb-3">{dim.rationale}</p>
                    )}
                    {dim.evidence && dim.evidence.length > 0 && (
                      <div className="space-y-2">
                        <p className="text-xs font-semibold text-blue-600 uppercase tracking-wide">
                          Evidence
                        </p>
                        {dim.evidence.map((ev, i) => (
                          <p
                            key={i}
                            className="text-sm text-gray-600 pl-3 border-l-2 border-blue-200"
                          >
                            {ev}
                          </p>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Strengths & improvements */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
        {report.strengths && report.strengths.length > 0 && (
          <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6">
            <h2 className="text-base font-semibold text-blue-900 dark:text-blue-200 mb-3">Strengths</h2>
            <ul className="space-y-2">
              {report.strengths.map((s, i) => (
                <li key={i} className="flex items-start gap-2 text-sm text-gray-700">
                  <CheckCircle className="w-4 h-4 text-green-500 flex-shrink-0 mt-0.5" aria-hidden="true" />
                  {s}
                </li>
              ))}
            </ul>
          </div>
        )}

        {report.areas_for_improvement && report.areas_for_improvement.length > 0 && (
          <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6">
            <h2 className="text-base font-semibold text-blue-900 dark:text-blue-200 mb-3">Areas for improvement</h2>
            <ul className="space-y-2">
              {report.areas_for_improvement.map((a, i) => (
                <li key={i} className="flex items-start gap-2 text-sm text-gray-700">
                  <span className="w-4 h-4 text-orange-400 flex-shrink-0 mt-0.5 text-xs">▲</span>
                  {a}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* Knowledge gaps */}
      {knowledgeGaps.length > 0 && (
        <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6 mb-6">
          <h2 className="text-base font-semibold text-blue-900 dark:text-blue-200 mb-3">Knowledge gaps</h2>
          <div className="flex flex-wrap gap-2">
            {knowledgeGaps.map((gap) => (
              <span
                key={gap}
                className="bg-orange-100 text-orange-700 text-xs font-semibold px-3 py-1 rounded-full"
              >
                {gap}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Coding section */}
      {report.coding_result && (
        <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6 mb-6">
          <h2 className="text-base font-semibold text-blue-900 dark:text-blue-200 mb-3">Coding performance</h2>
          <div className="space-y-3">
            <p className="font-medium text-blue-900 dark:text-blue-200">{report.coding_result.problem_title}</p>
            <div className="flex items-center gap-4">
              <span
                className={`text-xs font-semibold px-3 py-1 rounded-full ${
                  report.coding_result.submission_status === 'ACCEPTED'
                    ? 'bg-green-100 text-green-700'
                    : 'bg-red-100 text-red-700'
                }`}
              >
                {report.coding_result.submission_status}
              </span>
              <span className="text-sm text-gray-600">
                Test cases: {report.coding_result.test_cases_passed}/
                {report.coding_result.test_cases_total}
              </span>
            </div>
            <div className="w-full bg-blue-100 rounded-full h-2">
              <div
                className="bg-blue-600 h-2 rounded-full"
                style={{
                  width: `${
                    report.coding_result.test_cases_total > 0
                      ? (report.coding_result.test_cases_passed /
                          report.coding_result.test_cases_total) *
                        100
                      : 0
                  }%`,
                }}
              />
            </div>
          </div>
        </div>
      )}

      {/* Speech metrics */}
      {report.speech_metrics && (
        <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6 mb-6">
          <h2 className="text-base font-semibold text-blue-900 dark:text-blue-200 mb-4">Speech analysis</h2>
          <div className="grid grid-cols-3 gap-4 mb-4">
            {report.speech_metrics.wpm != null && (
              <div className="bg-blue-50 rounded-xl p-4 text-center">
                <p className="text-2xl font-bold text-blue-700">{report.speech_metrics.wpm}</p>
                <p className="text-xs text-gray-500 mt-1">WPM</p>
              </div>
            )}
            {report.speech_metrics.filler_word_count != null && (
              <div className="bg-blue-50 rounded-xl p-4 text-center">
                <p className="text-2xl font-bold text-blue-700">
                  {report.speech_metrics.filler_word_count}
                </p>
                <p className="text-xs text-gray-500 mt-1">Filler words</p>
              </div>
            )}
            {report.speech_metrics.clarity_score != null && (
              <div className="bg-blue-50 rounded-xl p-4 text-center">
                <p className="text-2xl font-bold text-blue-700">
                  {report.speech_metrics.clarity_score}
                </p>
                <p className="text-xs text-gray-500 mt-1">Clarity</p>
              </div>
            )}
          </div>
          {report.speech_metrics.feedback_text && (
            <p className="text-sm text-gray-700">{report.speech_metrics.feedback_text}</p>
          )}
        </div>
      )}

      {/* Consent toggle */}
      <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6">
        <h2 className="text-base font-semibold text-blue-900 dark:text-blue-200 mb-2">Share with trainer</h2>
        <p className="text-sm text-gray-500 mb-4">
          Allow your trainer to view this report for coaching and feedback.
        </p>
        <label className="flex items-center gap-3 cursor-pointer select-none">
          <div className="relative">
            <input
              type="checkbox"
              className="sr-only"
              checked={consentEnabled}
              onChange={handleConsentToggle}
              disabled={granting || revoking}
              aria-label="Share report with trainer"
            />
            <div
              className={`w-11 h-6 rounded-full transition-colors ${
                consentEnabled ? 'bg-blue-600' : 'bg-gray-200'
              }`}
            />
            <div
              className={`absolute top-0.5 left-0.5 w-5 h-5 bg-white rounded-full shadow transition-transform ${
                consentEnabled ? 'translate-x-5' : 'translate-x-0'
              }`}
            />
          </div>
          <span className="text-sm font-medium text-blue-900 dark:text-blue-200">
            {consentEnabled ? 'Sharing with trainer' : 'Not shared'}
          </span>
          {(granting || revoking) && <Spinner size="sm" />}
        </label>
      </div>
    </PageContainer>
  )
}
