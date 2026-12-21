import { useState } from 'react'
import { CheckCircle, XCircle, Plus, CreditCard } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { SkeletonHero, SkeletonTable } from '../../components/ui/Skeleton'

function TrainerCreditsSkeleton() {
  return (
    <PageContainer>
      <SkeletonHero />
      <SkeletonTable rows={5} cols={5} />
    </PageContainer>
  )
}
import { Button } from '../../components/ui/Button'
import { Modal } from '../../components/ui/Modal'
import { Input } from '../../components/ui/Input'
import { Select } from '../../components/ui/Select'
import { EmptyState } from '../../components/ui/EmptyState'
import { useCreditRequests } from '../../hooks/useCredits'
import {
  useReviewCreditRequest,
  useAllocateCredits,
  useStudentsInScope,
  useGroups,
  useSessions,
} from '../../hooks/useTrainer'

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
  })
}

export default function TrainerCreditsPage() {
  const { data: requests, isLoading } = useCreditRequests()
  const { data: students } = useStudentsInScope()
  const { data: sessions } = useSessions()
  const allocate = useAllocateCredits()

  const [allocateModal, setAllocateModal] = useState(false)
  const [allocateTargetType, setAllocateTargetType] = useState<'student' | 'group'>('student')
  const [allocateStudentId, setAllocateStudentId] = useState('')
  const [allocateSessionId, setAllocateSessionId] = useState('')
  const [allocateGroupId, setAllocateGroupId] = useState('')
  const [allocateAmount, setAllocateAmount] = useState('5')
  const [allocateNote, setAllocateNote] = useState('')
  const [allocateError, setAllocateError] = useState('')

  const { data: groups } = useGroups(allocateSessionId)

  const pending = (requests ?? []).filter((r) => r.status === 'PENDING')
  const reviewed = (requests ?? []).filter((r) => r.status !== 'PENDING')

  async function handleAllocate() {
    setAllocateError('')
    const amount = parseInt(allocateAmount)
    if (isNaN(amount) || amount < 1) { setAllocateError('Enter a valid amount'); return }
    if (allocateTargetType === 'student' && !allocateStudentId) { setAllocateError('Select a student'); return }
    if (allocateTargetType === 'group' && !allocateGroupId) { setAllocateError('Select a group'); return }
    try {
      await allocate.mutateAsync({
        student_profile_id: allocateTargetType === 'student' ? allocateStudentId : undefined,
        group_id: allocateTargetType === 'group' ? allocateGroupId : undefined,
        amount,
        note: allocateNote.trim() || undefined,
        idempotency_key: `alloc-${Date.now()}`,
      })
      setAllocateModal(false)
      setAllocateStudentId('')
      setAllocateGroupId('')
      setAllocateAmount('5')
      setAllocateNote('')
    } catch (e) {
      setAllocateError(e instanceof Error ? e.message : 'Failed to allocate credits')
    }
  }

  if (isLoading) return <TrainerCreditsSkeleton />

  return (
    <PageContainer>
      <PageHero badge="Trainer Portal" title="Credit Management" subtitle="Review student credit requests and allocate credits">
        <button
          type="button"
          className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-5 py-2.5 rounded-full shadow-sm hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors"
          onClick={() => setAllocateModal(true)}
        >
          <Plus className="w-4 h-4" />
          Allocate credits
        </button>
      </PageHero>

      {/* Stats */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
        <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1">Pending requests</p>
          <p className="text-3xl font-bold text-slate-900 dark:text-gray-100">{pending.length}</p>
        </div>
        <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1">Approved this month</p>
          <p className="text-3xl font-bold text-slate-900 dark:text-gray-100">
            {reviewed.filter((r) => {
              const d = new Date(r.reviewed_at ?? r.created_at)
              const now = new Date()
              return r.status === 'APPROVED' && d.getMonth() === now.getMonth() && d.getFullYear() === now.getFullYear()
            }).length}
          </p>
        </div>
        <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1">Total requests</p>
          <p className="text-3xl font-bold text-slate-900 dark:text-gray-100">{(requests ?? []).length}</p>
        </div>
      </div>

      {/* Pending requests */}
      <div className="mb-6">
        <h2 className="text-base font-semibold text-slate-900 dark:text-gray-100 mb-3">Pending requests</h2>
        {!isLoading && (pending.length === 0 ? (
          <EmptyState icon={CreditCard} title="No pending requests" description="All caught up — no credit requests to review." />
        ) : (
          <div className="space-y-3">
            {pending.map((req) => (
              <RequestRow key={req.id} req={req} />
            ))}
          </div>
        ))}
      </div>

      {/* Reviewed */}
      {reviewed.length > 0 && (
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-gray-100 mb-3">Recent decisions</h2>
          <div className="bg-white rounded-2xl shadow-sm border border-slate-100 overflow-hidden">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-50 border-b border-slate-100">
                <tr>
                  <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Student</th>
                  <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Amount</th>
                  <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Reason</th>
                  <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Date</th>
                  <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Decision</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {reviewed.slice(0, 10).map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                    <td className="px-5 py-4 font-medium text-slate-900 dark:text-gray-100 font-mono text-xs">{r.id.slice(0, 8)}</td>
                    <td className="px-5 py-4 text-slate-600">{r.amount}</td>
                    <td className="px-5 py-4 text-slate-500 max-w-xs truncate">{r.reason}</td>
                    <td className="px-5 py-4 text-slate-500">{formatDate(r.reviewed_at ?? r.created_at)}</td>
                    <td className="px-5 py-4">
                      <span className={`text-xs font-semibold px-3 py-1 rounded-full ${r.status === 'APPROVED' ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}>
                        {r.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Allocate modal */}
      <Modal
        isOpen={allocateModal}
        onClose={() => {
          setAllocateModal(false)
          setAllocateStudentId('')
          setAllocateGroupId('')
          setAllocateSessionId('')
          setAllocateAmount('5')
          setAllocateNote('')
          setAllocateError('')
        }}
        title="Allocate credits"
      >
        <div className="space-y-4">
          <div className="flex gap-3">
            {(['student', 'group'] as const).map((t) => (
              <button
                key={t}
                onClick={() => setAllocateTargetType(t)}
                className={`flex-1 py-2 rounded-xl border-2 text-sm font-semibold transition-colors capitalize ${allocateTargetType === t ? 'border-blue-600 bg-blue-50 text-blue-700' : 'border-slate-200 text-slate-600'}`}
              >
                {t}
              </button>
            ))}
          </div>
          {allocateTargetType === 'student' && (
            <Select
              label="Student"
              value={allocateStudentId}
              onChange={(value) => setAllocateStudentId(value)}
              options={[
                { value: '', label: 'Select a student…' },
                ...(students ?? []).map((s) => ({
                  value: s.id,
                  label: s.display_name ? `${s.display_name} (${s.email})` : s.email,
                })),
              ]}
            />
          )}
          {allocateTargetType === 'group' && (
            <>
              <Select
                label="Session"
                value={allocateSessionId}
                onChange={(value) => { setAllocateSessionId(value); setAllocateGroupId('') }}
                options={[
                  { value: '', label: 'Select a session…' },
                  ...(sessions ?? []).map((s) => ({ value: s.id, label: s.name })),
                ]}
              />
              {allocateSessionId && (
                <Select
                  label="Group"
                  value={allocateGroupId}
                  onChange={(value) => setAllocateGroupId(value)}
                  options={[
                    { value: '', label: 'Select a group…' },
                    ...(groups ?? []).map((g) => ({ value: g.id, label: g.name })),
                  ]}
                />
              )}
            </>
          )}
          <Input
            label="Amount"
            type="number"
            value={allocateAmount}
            onChange={(e) => setAllocateAmount(e.target.value)}
            min="1"
          />
          <Input
            label="Note (optional)"
            value={allocateNote}
            onChange={(e) => setAllocateNote(e.target.value)}
            placeholder="e.g. Batch allocation for new semester"
          />
          {allocateError && <p className="text-sm text-red-600">{allocateError}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button variant="secondary" onClick={() => setAllocateModal(false)}>Cancel</Button>
            <Button loading={allocate.isPending} onClick={handleAllocate}>Allocate</Button>
          </div>
        </div>
      </Modal>
    </PageContainer>
  )
}

// ─── Inline request row with approve/reject ───────────────────────────────────

function RequestRow({ req }: { req: { id: string; amount: number; reason: string; created_at: string; status: string } }) {
  const review = useReviewCreditRequest(req.id)
  const [note, setNote] = useState('')
  const [expanded, setExpanded] = useState(false)

  async function handleDecision(action: 'APPROVED' | 'REJECTED') {
    await review.mutateAsync({ action, decision_note: note.trim() || undefined })
  }

  return (
    <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="font-medium text-slate-900 dark:text-gray-100 text-sm">{req.reason}</p>
          <p className="text-xs text-slate-500 mt-0.5">
            {req.amount} credits · {new Date(req.created_at).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}
          </p>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button
            onClick={() => setExpanded(!expanded)}
            className="text-xs text-slate-400 hover:text-slate-600 underline"
          >
            {expanded ? 'hide note' : 'add note'}
          </button>
          <Button
            size="sm"
            variant="secondary"
            loading={review.isPending}
            onClick={() => handleDecision('REJECTED')}
            className="text-red-600 border-red-200 hover:bg-red-50"
          >
            <XCircle className="w-3.5 h-3.5" />
            Reject
          </Button>
          <Button
            size="sm"
            loading={review.isPending}
            onClick={() => handleDecision('APPROVED')}
          >
            <CheckCircle className="w-3.5 h-3.5" />
            Approve
          </Button>
        </div>
      </div>
      {expanded && (
        <div className="mt-3">
          <Input
            placeholder="Decision note (optional)…"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </div>
      )}
      {review.isError && (
        <p className="text-xs text-red-600 mt-2">{String(review.error)}</p>
      )}
    </div>
  )
}
