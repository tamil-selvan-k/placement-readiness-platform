import { useState } from 'react'
import { ExternalLink, CheckCircle, XCircle, ThumbsUp } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Button } from '../../components/ui/Button'
import { useRecommendations, useUpdateRecommendation } from '../../hooks/useReports'
import type { ReportRecommendation } from '../../hooks/useReports'
import { useAttempts } from '../../hooks/useInterviews'
import { useReport } from '../../hooks/useReports'
import { Skeleton, SkeletonHero, SkeletonBadge } from '../../components/ui/Skeleton'

function RecommendationsSkeleton() {
  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <SkeletonHero />
      <div className="space-y-4">
        {[1, 2, 3].map((i) => (
          <div key={i} className="animate-pulse bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 p-6">
            <div className="flex items-start justify-between mb-3">
              <div className="flex gap-2">
                <SkeletonBadge />
                <SkeletonBadge />
              </div>
              <SkeletonBadge />
            </div>
            <Skeleton className="h-5 w-3/4 mb-2" />
            <Skeleton className="h-4 w-full mb-1" />
            <Skeleton className="h-4 w-5/6 mb-4" />
            <div className="flex gap-2">
              <Skeleton className="h-8 w-24 rounded-lg" />
              <Skeleton className="h-8 w-24 rounded-lg" />
            </div>
          </div>
        ))}
      </div>
    </PageContainer>
  )
}

function priorityChip(priority: string): string {
  switch (priority) {
    case 'HIGH': return 'bg-red-100 text-red-700'
    case 'MEDIUM': return 'bg-yellow-100 text-yellow-700'
    default: return 'bg-blue-100 text-blue-700'
  }
}

function statusChip(status: string): string {
  switch (status) {
    case 'ACCEPTED': return 'bg-blue-100 text-blue-700'
    case 'COMPLETED': return 'bg-green-100 text-green-700'
    case 'DISMISSED': return 'bg-gray-100 text-gray-500'
    default: return 'bg-gray-50 text-gray-600'
  }
}

function RecommendationCard({
  rec,
  reportId,
}: {
  rec: ReportRecommendation
  reportId: string
}) {
  const { mutate: update, isPending } = useUpdateRecommendation()
  const [localStatus, setLocalStatus] = useState(rec.status)

  const handleAction = (status: ReportRecommendation['status']) => {
    setLocalStatus(status)
    update(
      { reportId, recommendationId: rec.id, status },
      {
        onError: () => setLocalStatus(rec.status),
      }
    )
  }

  return (
    <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6">
      <div className="flex items-start justify-between mb-3">
        <div className="flex items-center gap-2 flex-wrap">
          <span className={`text-xs font-semibold px-3 py-1 rounded-full ${priorityChip(rec.priority)}`}>
            {rec.priority}
          </span>
          <span className="bg-blue-100 text-blue-700 text-xs font-semibold px-3 py-1 rounded-full">
            {rec.skill_area}
          </span>
        </div>
        <span className={`text-xs font-semibold px-3 py-1 rounded-full ${statusChip(localStatus)}`}>
          {localStatus}
        </span>
      </div>

      <p className="text-sm text-blue-900 dark:text-blue-200 font-medium mb-4">{rec.recommendation_text}</p>

      {rec.resources.length > 0 && (
        <div className="mb-4">
          <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-2">
            Learning resources
          </p>
          <ul className="space-y-1.5">
            {rec.resources.map((res) => (
              <li key={res.id}>
                <a
                  href={res.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-sm text-blue-600 hover:underline"
                >
                  <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
                  {res.title}
                  {res.resource_type && (
                    <span className="text-xs text-gray-400">({res.resource_type})</span>
                  )}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}

      {localStatus === 'PENDING' && (
        <div className="flex gap-2 pt-3 border-t border-blue-50">
          <Button
            size="sm"
            className="rounded-full"
            onClick={() => handleAction('ACCEPTED')}
            loading={isPending}
          >
            <ThumbsUp className="w-3.5 h-3.5" aria-hidden="true" />
            Accept
          </Button>
          <Button
            size="sm"
            variant="secondary"
            className="rounded-full"
            onClick={() => handleAction('DISMISSED')}
            loading={isPending}
          >
            <XCircle className="w-3.5 h-3.5" aria-hidden="true" />
            Dismiss
          </Button>
        </div>
      )}

      {localStatus === 'ACCEPTED' && (
        <div className="flex gap-2 pt-3 border-t border-blue-50">
          <Button
            size="sm"
            className="rounded-full bg-green-600 hover:bg-green-700"
            onClick={() => handleAction('COMPLETED')}
            loading={isPending}
          >
            <CheckCircle className="w-3.5 h-3.5" aria-hidden="true" />
            Mark complete
          </Button>
          <Button
            size="sm"
            variant="secondary"
            className="rounded-full"
            onClick={() => handleAction('DISMISSED')}
            loading={isPending}
          >
            <XCircle className="w-3.5 h-3.5" aria-hidden="true" />
            Dismiss
          </Button>
        </div>
      )}
    </div>
  )
}

export default function RecommendationsPage() {
  const { data: attempts } = useAttempts()
  const latestWithReport = attempts?.find((a) => a.status === 'COMPLETED' && a.report_id)
  const { data: report } = useReport(latestWithReport?.report_id ?? '')
  const { data: recommendations = [], isLoading } = useRecommendations(report?.id ?? '')

  const sorted = [...recommendations].sort((a, b) => {
    const order = { HIGH: 0, MEDIUM: 1, LOW: 2 }
    return (order[a.priority] ?? 2) - (order[b.priority] ?? 2)
  })

  if (isLoading) return <RecommendationsSkeleton />

  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <PageHero
        badge="Student Portal"
        title="Recommendations"
        subtitle="Personalised improvement plan based on your latest interview"
      />

      {!isLoading && (sorted.length === 0 ? (
        <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-12 text-center">
          <p className="text-gray-400">
            No recommendations yet. Complete an interview to get personalised feedback.
          </p>
        </div>
      ) : (
        <div className="space-y-5">
          {sorted.map((rec) => (
            <RecommendationCard key={rec.id} rec={rec} reportId={report?.id ?? ''} />
          ))}
        </div>
      ))}
    </PageContainer>
  )
}
