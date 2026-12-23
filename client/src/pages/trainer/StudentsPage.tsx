import { useState } from 'react'
import { Search, Users } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Input } from '../../components/ui/Input'
import { EmptyState } from '../../components/ui/EmptyState'
import { Modal } from '../../components/ui/Modal'
import { useStudentsInScope } from '../../hooks/useTrainer'
import { Skeleton, SkeletonHero, SkeletonAvatar } from '../../components/ui/Skeleton'

function StudentsPageSkeleton() {
  return (
    <PageContainer>
      <SkeletonHero />
      <Skeleton className="h-10 w-72 rounded-lg mb-5" />
      <div className="animate-pulse bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 overflow-hidden">
        {[1, 2, 3, 4, 5].map((i) => (
          <div key={i} className="flex items-center gap-4 px-5 py-4 border-b border-blue-50 dark:border-gray-700 last:border-0">
            <SkeletonAvatar size="sm" />
            <div className="flex-1">
              <Skeleton className="h-4 w-40 mb-1" />
              <Skeleton className="h-3 w-56" />
            </div>
            <Skeleton className="h-6 w-16 rounded-full" />
          </div>
        ))}
      </div>
    </PageContainer>
  )
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
  })
}

export default function StudentsPage() {
  const { data: students, isLoading } = useStudentsInScope()

  const [search, setSearch] = useState('')
  const [selectedId, setSelectedId] = useState<string | null>(null)

  const filtered = (students ?? []).filter((s) => {
    const q = search.toLowerCase()
    return (
      s.email.toLowerCase().includes(q) ||
      (s.display_name ?? '').toLowerCase().includes(q)
    )
  })

  const selectedStudent = students?.find((s) => s.id === selectedId)

  if (isLoading) return <StudentsPageSkeleton />

  return (
    <PageContainer>
      <PageHero badge="Trainer Portal" title="Students" subtitle="All students across your active sessions" />

      <div className="mb-5 max-w-sm">
        <Input
          placeholder="Search by name or email…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          leftIcon={<Search className="w-4 h-4" />}
        />
      </div>

      {!isLoading && (filtered.length === 0 ? (
        <EmptyState
          icon={Users}
          title="No students"
          description={search ? 'No students match your search.' : 'Students in your sessions will appear here.'}
        />
      ) : (
        <div className="bg-white rounded-2xl shadow-sm border border-slate-100 overflow-x-auto">
          <table className="min-w-[600px] w-full text-sm">
            <thead className="bg-slate-50 border-b border-slate-100">
              <tr>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Student</th>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Email</th>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Group</th>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Credits</th>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Interviews</th>
                <th className="px-5 py-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {filtered.map((s) => (
                <tr key={s.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                  <td className="px-5 py-4 font-medium text-slate-900 dark:text-gray-100">{s.display_name ?? '—'}</td>
                  <td className="px-5 py-4 text-slate-600">{s.email}</td>
                  <td className="px-5 py-4 text-slate-500">{s.group_name ?? '—'}</td>
                  <td className="px-5 py-4 text-slate-600">{s.credit_balance ?? '—'}</td>
                  <td className="px-5 py-4 text-slate-600">{s.interview_count ?? 0}</td>
                  <td className="px-5 py-4">
                    <button
                      onClick={() => setSelectedId(s.id)}
                      className="text-blue-600 hover:underline font-medium text-xs"
                    >
                      View details
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}

      <Modal
        isOpen={!!selectedId}
        onClose={() => setSelectedId(null)}
        title={selectedStudent?.display_name ?? selectedStudent?.email ?? 'Student'}
        size="lg"
      >
        {selectedStudent && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 text-sm">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-0.5">Email</p>
                <p className="text-slate-900 dark:text-gray-100">{selectedStudent.email}</p>
              </div>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-0.5">Credits</p>
                <p className="text-slate-900 dark:text-gray-100">{selectedStudent.credit_balance ?? '—'}</p>
              </div>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-0.5">Group</p>
                <p className="text-slate-900 dark:text-gray-100">{selectedStudent.group_name ?? '—'}</p>
              </div>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-0.5">Interviews</p>
                <p className="text-slate-900 dark:text-gray-100">{selectedStudent.interview_count ?? 0}</p>
              </div>
              {selectedStudent.last_interview_at && (
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-0.5">Last interview</p>
                  <p className="text-slate-900 dark:text-gray-100">{formatDate(selectedStudent.last_interview_at)}</p>
                </div>
              )}
            </div>

          </div>
        )}
      </Modal>
    </PageContainer>
  )
}
