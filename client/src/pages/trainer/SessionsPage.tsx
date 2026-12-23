import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, ChevronRight, BookOpen } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Button } from '../../components/ui/Button'
import { Modal } from '../../components/ui/Modal'
import { Input } from '../../components/ui/Input'
import { EmptyState } from '../../components/ui/EmptyState'
import { useSessions, useCreateSession } from '../../hooks/useTrainer'
import { Skeleton, SkeletonHero, SkeletonBadge } from '../../components/ui/Skeleton'

function SessionsSkeleton() {
  return (
    <PageContainer>
      <SkeletonHero />
      <div className="space-y-3">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="animate-pulse flex items-center gap-4 bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 p-5">
            <Skeleton className="w-10 h-10 rounded-xl flex-shrink-0" />
            <div className="flex-1">
              <Skeleton className="h-4 w-48 mb-2" />
              <Skeleton className="h-3 w-32" />
            </div>
            <SkeletonBadge />
            <Skeleton className="w-5 h-5 rounded" />
          </div>
        ))}
      </div>
    </PageContainer>
  )
}

const statusColors: Record<string, string> = {
  ACTIVE: 'bg-green-100 text-green-700',
  INACTIVE: 'bg-gray-100 text-gray-700',
  ARCHIVED: 'bg-yellow-100 text-yellow-700',
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
  })
}

export default function SessionsPage() {
  const { data: sessions, isLoading } = useSessions()
  const createSession = useCreateSession()

  const [modalOpen, setModalOpen] = useState(false)
  const [name, setName] = useState('')
  const [institutionId, setInstitutionId] = useState('')
  const [startsAt, setStartsAt] = useState('')
  const [endsAt, setEndsAt] = useState('')
  const [filterStatus, setFilterStatus] = useState<string>('ALL')
  const [error, setError] = useState('')

  const filtered = (sessions ?? []).filter(
    (s) => filterStatus === 'ALL' || s.status === filterStatus
  )

  if (isLoading) return <SessionsSkeleton />

  async function handleCreate() {
    setError('')
    if (!name.trim()) { setError('Name is required'); return }
    try {
      await createSession.mutateAsync({
        name: name.trim(),
        institution_id: institutionId.trim() || 'default',
        starts_at: startsAt || undefined,
        ends_at: endsAt || undefined,
      })
      setModalOpen(false)
      setName('')
      setInstitutionId('')
      setStartsAt('')
      setEndsAt('')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to create session')
    }
  }

  return (
    <PageContainer>
      <PageHero badge="Trainer Portal" title="Sessions" subtitle="Manage your training sessions and groups">
        <button
          type="button"
          className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-5 py-2.5 rounded-full shadow-sm hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors"
          onClick={() => setModalOpen(true)}
        >
          <Plus className="w-4 h-4" />
          New session
        </button>
      </PageHero>

      {/* Filter */}
      <div className="flex gap-2 mb-5">
        {['ALL', 'ACTIVE', 'INACTIVE', 'ARCHIVED'].map((s) => (
          <button
            key={s}
            onClick={() => setFilterStatus(s)}
            className={`px-3 py-1 rounded-full text-xs font-semibold transition-colors ${
              filterStatus === s
                ? 'bg-blue-600 text-white'
                : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50 dark:hover:bg-gray-700/40'
            }`}
          >
            {s}
          </button>
        ))}
      </div>

      {!isLoading && (filtered.length === 0 ? (
        <EmptyState
          icon={BookOpen}
          title="No sessions"
          description="Create your first training session to get started."
          action={{ label: 'New session', onClick: () => setModalOpen(true) }}
        />
      ) : (
        <div className="bg-white rounded-2xl shadow-sm border border-slate-100 overflow-x-auto">
          <table className="min-w-[600px] w-full text-sm">
            <thead className="bg-slate-50 dark:bg-gray-700/50 border-b border-slate-100 dark:border-gray-700">
              <tr>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Name</th>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Groups</th>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Students</th>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Starts</th>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Status</th>
                <th className="px-5 py-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {filtered.map((s) => (
                <tr key={s.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40 transition-colors">
                  <td className="px-5 py-4 font-medium text-slate-900 dark:text-gray-100">{s.name}</td>
                  <td className="px-5 py-4 text-slate-600">{s.group_count ?? 0}</td>
                  <td className="px-5 py-4 text-slate-600">{s.enrollment_count ?? 0}</td>
                  <td className="px-5 py-4 text-slate-500">
                    {s.starts_at ? formatDate(s.starts_at) : '—'}
                  </td>
                  <td className="px-5 py-4">
                    <span className={`text-xs font-semibold px-3 py-1 rounded-full ${statusColors[s.status] ?? 'bg-gray-100 text-gray-700'}`}>
                      {s.status}
                    </span>
                  </td>
                  <td className="px-5 py-4">
                    <Link to={`/trainer/sessions/${s.id}`} className="text-blue-600 hover:underline font-medium flex items-center gap-1">
                      View <ChevronRight className="w-3 h-3" />
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}

      <Modal isOpen={modalOpen} onClose={() => setModalOpen(false)} title="New session">
        <div className="space-y-4">
          <Input
            label="Session name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Batch 2026 — Software Engineering"
          />
          <Input
            label="Institution ID (optional)"
            value={institutionId}
            onChange={(e) => setInstitutionId(e.target.value)}
            placeholder="Leave blank to use your default institution"
          />
          <Input
            label="Start date (optional)"
            type="date"
            value={startsAt}
            onChange={(e) => setStartsAt(e.target.value)}
          />
          <Input
            label="End date (optional)"
            type="date"
            value={endsAt}
            onChange={(e) => setEndsAt(e.target.value)}
          />
          {error && <p className="text-sm text-red-600">{error}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button variant="secondary" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button loading={createSession.isPending} onClick={handleCreate}>Create</Button>
          </div>
        </div>
      </Modal>
    </PageContainer>
  )
}
