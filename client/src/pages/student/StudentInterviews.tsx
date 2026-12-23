import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FileText, Plus } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Button } from '../../components/ui/Button'
import { Badge } from '../../components/ui/Badge'
import { EmptyState } from '../../components/ui/EmptyState'
import { ErrorState } from '../../components/ui/ErrorState'
import { useInterviewList, type AttemptDetail, type AttemptStatus, type ReportStatus } from '../../hooks/useInterviews'
import { Skeleton, SkeletonHero, SkeletonBadge } from '../../components/ui/Skeleton'

function StudentInterviewsSkeleton() {
  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <SkeletonHero />
      <div className="animate-pulse bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 overflow-hidden">
        <div className="flex gap-4 px-5 py-3 bg-blue-50/50 dark:bg-gray-700/60 border-b border-blue-100 dark:border-gray-700">
          {['w-32', 'w-24', 'w-28', 'w-20', 'w-16'].map((w, i) => (
            <Skeleton key={i} className={`h-3 ${w}`} />
          ))}
        </div>
        {[1, 2, 3, 4, 5].map((i) => (
          <div key={i} className="flex items-center gap-4 px-5 py-4 border-b border-blue-50 dark:border-gray-700 last:border-0">
            <Skeleton className="h-4 w-40 flex-shrink-0" />
            <SkeletonBadge />
            <Skeleton className="h-4 w-28" />
            <Skeleton className="h-4 w-20" />
            <Skeleton className="h-7 w-16 rounded-lg" />
          </div>
        ))}
      </div>
    </PageContainer>
  )
}

const STATUS_LABELS: Record<AttemptStatus, string> = {
  CREATED: 'Created',
  READY: 'Ready',
  IN_PROGRESS: 'In Progress',
  COMPLETED: 'Completed',
  PAUSED: 'Paused',
  FAILED: 'Failed',
  EXPIRED: 'Expired',
  CANCELLED: 'Cancelled',
}

type BadgeVariant = 'default' | 'success' | 'warning' | 'error' | 'info'

function statusBadgeVariant(status: AttemptStatus): BadgeVariant {
  switch (status) {
    case 'COMPLETED':
      return 'success'
    case 'IN_PROGRESS':
      return 'info'
    case 'PAUSED':
      return 'warning'
    case 'FAILED':
    case 'EXPIRED':
    case 'CANCELLED':
      return 'error'
    default:
      return 'default'
  }
}

function formatDate(iso: string): string {
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(iso))
}

const ALL_STATUSES: AttemptStatus[] = [
  'CREATED',
  'READY',
  'IN_PROGRESS',
  'COMPLETED',
  'PAUSED',
  'FAILED',
  'EXPIRED',
  'CANCELLED',
]

function reportIsReady(reportStatus: ReportStatus | null): boolean {
  return reportStatus === 'READY'
}

function reportIsGenerating(reportStatus: ReportStatus | null): boolean {
  return reportStatus === 'PENDING' || reportStatus === 'GENERATING'
}

function AttemptRow({ attempt }: { attempt: AttemptDetail }) {
  const navigate = useNavigate()

  const handleClick = () => {
    const status = attempt.attempt_status
    if (status === 'IN_PROGRESS' || status === 'PAUSED') {
      navigate(`/student/interviews/${attempt.id}`)
    } else if (status === 'READY') {
      navigate(`/student/interviews/${attempt.id}/waiting`)
    } else if (status === 'COMPLETED') {
      navigate(`/student/reports/${attempt.id}`)
    }
  }

  const isCompletedAndGenerating =
    attempt.attempt_status === 'COMPLETED' && reportIsGenerating(attempt.report_status)
  const isClickable =
    ['READY', 'IN_PROGRESS', 'PAUSED', 'COMPLETED'].includes(attempt.attempt_status) &&
    !isCompletedAndGenerating

  return (
    <tr
      className={`border-b border-blue-50 last:border-0 transition-colors ${isClickable ? 'hover:bg-blue-50 dark:hover:bg-blue-900/30 cursor-pointer' : ''}`}
      onClick={isClickable ? handleClick : undefined}
      tabIndex={isClickable ? 0 : undefined}
      role={isClickable ? 'button' : undefined}
      onKeyDown={
        isClickable
          ? (e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                handleClick()
              }
            }
          : undefined
      }
      aria-label={isClickable ? `Open attempt ${attempt.attempt_number}` : undefined}
    >
      <td className="py-4 px-5">
        <span className="text-sm font-medium text-blue-900 dark:text-blue-200">#{attempt.attempt_number}</span>
      </td>
      <td className="py-4 px-5">
        <Badge variant={statusBadgeVariant(attempt.attempt_status)}>
          {STATUS_LABELS[attempt.attempt_status]}
        </Badge>
      </td>
      <td className="py-4 px-5">
        <span className="text-sm text-gray-600 capitalize">
          {attempt.funding_source.replace('_', ' ').toLowerCase()}
        </span>
      </td>
      <td className="py-4 px-5">
        <span className="text-sm text-gray-500">{formatDate(attempt.created_at)}</span>
      </td>
      <td className="py-4 px-5">
        <span className="text-sm text-gray-500">
          {attempt.completed_at ? formatDate(attempt.completed_at) : '—'}
        </span>
      </td>
      <td className="py-4 px-5 text-right">
        {attempt.attempt_status === 'COMPLETED' && reportIsReady(attempt.report_status) && (
          <Button
            size="sm"
            variant="ghost"
            className="text-blue-600"
            onClick={(e) => {
              e.stopPropagation()
              navigate(`/student/reports/${attempt.id}`)
            }}
          >
            View report
          </Button>
        )}
        {attempt.attempt_status === 'COMPLETED' && reportIsGenerating(attempt.report_status) && (
          <div className="relative group inline-flex justify-end">
            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-blue-50 text-blue-600 border border-blue-200 cursor-default select-none">
              EVALUATING
            </span>
            <span className="absolute bottom-full right-0 mb-1.5 px-3 py-1.5 rounded-lg bg-white text-gray-800 text-xs font-medium whitespace-nowrap shadow-lg border border-gray-200 opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-10">
              Your report will be ready shortly
            </span>
          </div>
        )}
        {(attempt.attempt_status === 'IN_PROGRESS' || attempt.attempt_status === 'PAUSED') && (
          <Button
            size="sm"
            variant="ghost"
            className="text-blue-600"
            onClick={(e) => {
              e.stopPropagation()
              navigate(`/student/interviews/${attempt.id}`)
            }}
          >
            Resume
          </Button>
        )}
        {attempt.attempt_status === 'READY' && (
          <Button
            size="sm"
            variant="ghost"
            className="text-blue-600"
            onClick={(e) => {
              e.stopPropagation()
              navigate(`/student/interviews/${attempt.id}/waiting`)
            }}
          >
            Start
          </Button>
        )}
      </td>
    </tr>
  )
}

export default function StudentInterviews() {
  const navigate = useNavigate()
  const { data: attempts, isLoading, isError, refetch } = useInterviewList()
  const [filterStatus, setFilterStatus] = useState<AttemptStatus | 'ALL'>('ALL')

  const filtered =
    filterStatus === 'ALL'
      ? (attempts ?? [])
      : (attempts ?? []).filter((a) => a.attempt_status === filterStatus)

  if (isLoading) return <StudentInterviewsSkeleton />

  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <PageHero
        badge="Student Portal"
        title="My Interviews"
        subtitle="Your history and upcoming sessions"
      >
        <button
          type="button"
          className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-5 py-2.5 rounded-full shadow-sm hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors"
          onClick={() => navigate('/student/interviews/new')}
        >
          <Plus className="w-4 h-4" aria-hidden="true" />
          Start New Interview
        </button>
      </PageHero>

      {/* Filter bar */}
      {!isLoading && !isError && (attempts?.length ?? 0) > 0 && (
        <div className="mb-6 flex flex-wrap gap-2" role="group" aria-label="Filter by status">
          <button
            type="button"
            onClick={() => setFilterStatus('ALL')}
            className={`px-4 py-1.5 rounded-full text-xs font-semibold transition-colors ${
              filterStatus === 'ALL'
                ? 'bg-blue-600 text-white'
                : 'bg-white text-blue-700 border border-blue-200 hover:bg-blue-50 dark:hover:bg-blue-900/30'
            }`}
            aria-pressed={filterStatus === 'ALL'}
          >
            All ({attempts?.length ?? 0})
          </button>
          {ALL_STATUSES.filter((s) => (attempts ?? []).some((a) => a.attempt_status === s)).map(
            (s) => {
              const count = (attempts ?? []).filter((a) => a.attempt_status === s).length
              return (
                <button
                  key={s}
                  type="button"
                  onClick={() => setFilterStatus(s)}
                  className={`px-4 py-1.5 rounded-full text-xs font-semibold transition-colors ${
                    filterStatus === s
                      ? 'bg-blue-600 text-white'
                      : 'bg-white text-blue-700 border border-blue-200 hover:bg-blue-50 dark:hover:bg-blue-900/30'
                  }`}
                  aria-pressed={filterStatus === s}
                >
                  {STATUS_LABELS[s]} ({count})
                </button>
              )
            },
          )}
        </div>
      )}

      {/* Error */}
      {isError && (
        <ErrorState
          title="Could not load interviews"
          description="There was a problem fetching your interview history. Please try again."
          onRetry={() => void refetch()}
        />
      )}

      {/* Empty state */}
      {!isLoading && !isError && (attempts?.length ?? 0) === 0 && (
        <EmptyState
          icon={FileText}
          title="No interviews yet"
          description="Start your first AI-powered interview to begin your placement readiness journey."
          action={{ label: 'Start your first interview', onClick: () => navigate('/student/interviews/new') }}
        />
      )}

      {/* Table */}
      {!isLoading && !isError && (attempts?.length ?? 0) > 0 && (
        <div className="pr-fade-in-up bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-blue-100 dark:border-gray-700 overflow-hidden" style={{ animationDelay: '0.1s' }}>
          {filtered.length === 0 ? (
            <div className="py-12 text-center">
              <p className="text-sm text-gray-500">
                No interviews match the selected filter.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left">
                <thead>
                  <tr className="border-b border-blue-100 dark:border-gray-700 bg-blue-50 dark:bg-gray-700/50">
                    <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500">
                      #
                    </th>
                    <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500">
                      Status
                    </th>
                    <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500">
                      Type
                    </th>
                    <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500">
                      Started
                    </th>
                    <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500">
                      Completed
                    </th>
                    <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500 text-right">
                      Action
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((attempt) => (
                    <AttemptRow key={attempt.id} attempt={attempt} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </PageContainer>
  )
}
