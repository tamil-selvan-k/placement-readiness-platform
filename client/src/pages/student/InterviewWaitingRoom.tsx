import { useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { Clock, ArrowRight, Layers, AlertTriangle } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Button } from '../../components/ui/Button'
import { ErrorState } from '../../components/ui/ErrorState'
import { useAttemptDetail } from '../../hooks/useInterviews'
import { Skeleton, SkeletonHero, SkeletonText } from '../../components/ui/Skeleton'

function WaitingRoomSkeleton() {
  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <SkeletonHero />
      <div className="max-w-2xl mx-auto space-y-6">
        <div className="animate-pulse bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 p-6">
          <Skeleton className="h-5 w-36 mb-4" />
          <div className="space-y-3">
            {[1, 2, 3].map((i) => (
              <div key={i} className="flex items-center gap-3">
                <Skeleton className="w-8 h-8 rounded-full flex-shrink-0" />
                <Skeleton className="h-4 flex-1" />
              </div>
            ))}
          </div>
        </div>
        <div className="animate-pulse bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 p-6">
          <Skeleton className="h-5 w-28 mb-4" />
          <SkeletonText lines={3} />
        </div>
        <Skeleton className="h-10 w-36 rounded-lg" />
      </div>
    </PageContainer>
  )
}

function formatDate(iso: string): string {
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(iso))
}

/** Tips shown in the waiting room before the interview starts. */
const PREPARATION_TIPS = [
  'Find a quiet place with a stable internet connection.',
  'Have a glass of water nearby.',
  'Read each question carefully before answering.',
  'Speak clearly and at a measured pace.',
  'It is okay to take a few seconds to think before answering.',
]

export default function InterviewWaitingRoom() {
  const { id = '' } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { data: attempt, isLoading, isError, refetch } = useAttemptDetail(id)

  const attempt_status = attempt?.attempt_status

  // All hooks must be called unconditionally before any early return (Rules of Hooks).
  // Redirect in an effect so navigation never happens during render.
  useEffect(() => {
    if (!attempt_status) return
    if (attempt_status === 'IN_PROGRESS' || attempt_status === 'PAUSED') {
      navigate(`/student/interviews/${id}`, { replace: true })
    } else if (attempt_status === 'COMPLETED') {
      navigate(`/student/reports/${id}`, { replace: true })
    }
  }, [attempt_status, id, navigate])


  if (isLoading) return <WaitingRoomSkeleton />

  if (isError || !attempt) {
    return (
      <PageContainer className="bg-blue-50 min-h-screen">
        <ErrorState
          title="Interview not found"
          description="We could not load this interview attempt. It may have expired or you may not have permission to access it."
          onRetry={() => void refetch()}
        />
      </PageContainer>
    )
  }

  // While a redirect is pending, render nothing to avoid a flash
  if (attempt_status === 'IN_PROGRESS' || attempt_status === 'PAUSED' || attempt_status === 'COMPLETED') {
    return null
  }

  const isExpiredOrCancelled =
    attempt_status === 'EXPIRED' ||
    attempt_status === 'CANCELLED' ||
    attempt_status === 'FAILED'

  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <PageHero
        badge="Interview Preparation"
        title="Ready to begin?"
        subtitle="Review the details below, then start your AI-powered interview"
      />

      {isExpiredOrCancelled && (
        <div
          role="alert"
          className="mb-6 flex items-start gap-3 p-4 bg-red-50 border border-red-200 rounded-2xl"
        >
          <AlertTriangle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" aria-hidden="true" />
          <div>
            <p className="text-sm font-semibold text-red-800">
              This interview is no longer available
            </p>
            <p className="text-sm text-red-700">
              Status: <span className="font-medium">{attempt_status}</span>. Please start a new
              interview.
            </p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Main details card */}
        <div className="lg:col-span-2 space-y-6">
          {/* Attempt meta */}
          <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6">
            <h2 className="text-base font-semibold text-blue-900 dark:text-blue-200 mb-4">Interview details</h2>
            <dl className="space-y-3">
              <div className="flex items-center justify-between">
                <dt className="text-sm text-gray-500">Attempt number</dt>
                <dd className="text-sm font-medium text-blue-900 dark:text-blue-200">#{attempt.attempt_number}</dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-sm text-gray-500">Status</dt>
                <dd className="text-sm font-medium text-blue-900 dark:text-blue-200 capitalize">
                  {attempt.attempt_status.replace(/_/g, ' ').toLowerCase()}
                </dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-sm text-gray-500">Type</dt>
                <dd className="text-sm font-medium text-blue-900 dark:text-blue-200 capitalize">
                  {attempt.funding_source.replace(/_/g, ' ').toLowerCase()}
                </dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-sm text-gray-500">Created</dt>
                <dd className="text-sm font-medium text-blue-900 dark:text-blue-200">{formatDate(attempt.created_at)}</dd>
              </div>
            </dl>
          </div>

          {/* Preparation tips */}
          <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6">
            <h2 className="text-base font-semibold text-blue-900 dark:text-blue-200 mb-4">Before you start</h2>
            <ul className="space-y-3">
              {PREPARATION_TIPS.map((tip, i) => (
                <li key={i} className="flex items-start gap-3 text-sm text-gray-700">
                  <span className="flex-shrink-0 w-5 h-5 rounded-full bg-blue-100 text-blue-600 text-xs font-bold flex items-center justify-center mt-0.5">
                    {i + 1}
                  </span>
                  {tip}
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* Sidebar */}
        <div className="space-y-6">
          {/* What to expect */}
          <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6">
            <h2 className="text-base font-semibold text-blue-900 dark:text-blue-200 mb-4">What to expect</h2>
            <div className="space-y-3">
              <div className="flex items-start gap-3">
                <Clock className="w-4 h-4 text-blue-500 mt-0.5 flex-shrink-0" aria-hidden="true" />
                <p className="text-sm text-gray-600">
                  The interview runs for a set time. The exact duration depends on your
                  configuration.
                </p>
              </div>
              <div className="flex items-start gap-3">
                <Layers className="w-4 h-4 text-blue-500 mt-0.5 flex-shrink-0" aria-hidden="true" />
                <p className="text-sm text-gray-600">
                  Questions are organised into sections. The AI may ask follow-up questions based on
                  your answers.
                </p>
              </div>
            </div>
          </div>

          {/* Important notes */}
          <div className="bg-blue-800 rounded-2xl p-6 text-white">
            <h2 className="text-sm font-semibold tracking-widest uppercase text-blue-200 mb-3">
              Important
            </h2>
            <ul className="space-y-2 text-sm text-blue-100">
              <li>Once started, the timer cannot be paused.</li>
              <li>If you lose connection, you have 30 seconds to reconnect before the session expires.</li>
              <li>Your responses are submitted as you answer each question.</li>
            </ul>
          </div>

          {/* CTA */}
          {!isExpiredOrCancelled && (
            <Button
              size="lg"
              className="w-full rounded-full"
              onClick={() => navigate(`/student/interviews/${id}`)}
              disabled={attempt_status !== 'READY'}
            >
              Start Interview
              <ArrowRight className="w-4 h-4" aria-hidden="true" />
            </Button>
          )}

          {isExpiredOrCancelled && (
            <Button
              size="lg"
              variant="secondary"
              className="w-full rounded-full"
              onClick={() => navigate('/student/interviews/new')}
            >
              Start a new interview
            </Button>
          )}

          <Button
            size="md"
            variant="ghost"
            className="w-full"
            onClick={() => navigate('/student/interviews')}
          >
            Back to my interviews
          </Button>
        </div>
      </div>
    </PageContainer>
  )
}
