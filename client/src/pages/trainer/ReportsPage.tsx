import { useState } from 'react'
import { Link } from 'react-router-dom'
import { FileText } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Select } from '../../components/ui/Select'
import { EmptyState } from '../../components/ui/EmptyState'
import { useAssignments, useSessions, useGroups } from '../../hooks/useTrainer'
import { Skeleton, SkeletonHero, SkeletonTable } from '../../components/ui/Skeleton'

function ReportsPageSkeleton() {
  return (
    <PageContainer>
      <SkeletonHero />
      <div className="animate-pulse flex gap-4 mb-6">
        <Skeleton className="h-10 w-48 rounded-lg" />
        <Skeleton className="h-10 w-48 rounded-lg" />
      </div>
      <SkeletonTable rows={5} cols={5} />
    </PageContainer>
  )
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
  })
}

function scoreBar(score: number | undefined): React.ReactNode {
  if (score == null) return <span className="text-slate-400">—</span>
  const pct = Math.min(100, Math.max(0, score))
  const color = pct >= 70 ? 'bg-green-500' : pct >= 50 ? 'bg-yellow-400' : 'bg-red-400'
  return (
    <div className="flex items-center gap-2">
      <div className="w-20 bg-slate-100 rounded-full h-2">
        <div className={`${color} h-2 rounded-full`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-sm font-semibold text-slate-700 dark:text-gray-200">{score}</span>
    </div>
  )
}

export default function ReportsPage() {
  const { data: assignments, isLoading } = useAssignments()
  const { data: sessions } = useSessions()
  const [filterSessionId, setFilterSessionId] = useState('')
  const [filterGroupId, setFilterGroupId] = useState('')
  const { data: groups } = useGroups(filterSessionId)

  const completed = (assignments ?? []).filter(
    (a) => a.attempt_status === 'COMPLETED' && a.overall_score != null
  )

  const sessionGroupIds = new Set((groups ?? []).map((g) => g.id))
  const filtered = completed.filter((a) => {
    if (filterSessionId && !sessionGroupIds.has(a.group_id ?? '')) return false
    if (filterGroupId && a.group_id !== filterGroupId) return false
    return true
  })

  // Group-level analytics
  type GroupStats = { name: string; count: number; totalScore: number; completed: number }
  const groupStats = filtered.reduce<Record<string, GroupStats>>((acc, a) => {
    const key = a.group_name ?? a.student_name ?? 'Unknown'
    if (!acc[key]) acc[key] = { name: key, count: 0, totalScore: 0, completed: 0 }
    acc[key].count++
    acc[key].totalScore += a.overall_score ?? 0
    acc[key].completed++
    return acc
  }, {})

  if (isLoading) return <ReportsPageSkeleton />

  return (
    <PageContainer>
      <PageHero badge="Trainer Portal" title="Reports" subtitle="Student interview performance" />

      {/* Filters */}
      <div className="flex gap-4 mb-6 flex-wrap">
        <div className="w-56">
          <Select
            label="Session"
            value={filterSessionId}
            onChange={(value) => { setFilterSessionId(value); setFilterGroupId('') }}
            options={[
              { value: '', label: 'All sessions' },
              ...(sessions ?? []).map((s) => ({ value: s.id, label: s.name })),
            ]}
          />
        </div>
        {filterSessionId && (
          <div className="w-56">
            <Select
              label="Group"
              value={filterGroupId}
              onChange={(value) => setFilterGroupId(value)}
              options={[
                { value: '', label: 'All groups' },
                ...(groups ?? []).map((g) => ({ value: g.id, label: g.name })),
              ]}
            />
          </div>
        )}
      </div>

      {/* Group analytics */}
      {Object.keys(groupStats).length > 0 && (
        <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6 mb-6">
          <h2 className="text-base font-semibold text-slate-900 dark:text-gray-100 mb-4">Group analytics</h2>
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead>
                <tr className="text-left border-b border-slate-100">
                  <th className="pb-2 pr-4 text-xs font-semibold uppercase tracking-wide text-slate-500">Group / Student</th>
                  <th className="pb-2 pr-4 text-xs font-semibold uppercase tracking-wide text-slate-500">Completed</th>
                  <th className="pb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Avg score</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {Object.values(groupStats).map((gs) => {
                  const avg = gs.count > 0 ? Math.round(gs.totalScore / gs.count) : undefined
                  return (
                    <tr key={gs.name}>
                      <td className="py-3 pr-4 font-medium text-slate-900 dark:text-gray-100">{gs.name}</td>
                      <td className="py-3 pr-4 text-slate-600">{gs.completed}</td>
                      <td className="py-3">{scoreBar(avg)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Individual reports */}
      <div>
        <h2 className="text-base font-semibold text-slate-900 dark:text-gray-100 mb-4">Individual reports</h2>
        {!isLoading && (filtered.length === 0 ? (
          <EmptyState
            icon={FileText}
            title="No reports"
            description="Reports will appear here when students complete interviews."
          />
        ) : (
          <div className="bg-white rounded-2xl shadow-sm border border-slate-100 overflow-hidden">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-50 border-b border-slate-100">
                <tr>
                  <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Student</th>
                  <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Job role</th>
                  <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Date</th>
                  <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Score</th>
                  <th className="px-5 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {filtered.map((a) => (
                  <tr key={a.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                    <td className="px-5 py-4 font-medium text-slate-900 dark:text-gray-100">{a.student_name ?? '—'}</td>
                    <td className="px-5 py-4 text-slate-600">{a.job_role_name ?? '—'}</td>
                    <td className="px-5 py-4 text-slate-500">{formatDate(a.assigned_at ?? a.created_at)}</td>
                    <td className="px-5 py-4">{scoreBar(a.overall_score)}</td>
                    <td className="px-5 py-4">
                      {a.id && (
                        <Link
                          to={`/trainer/reports/${a.id}`}
                          className="text-blue-600 hover:underline font-medium text-xs"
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
        ))}
      </div>
    </PageContainer>
  )
}
