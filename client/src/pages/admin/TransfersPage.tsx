import { useState } from 'react'
import { ArrowRightLeft } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { Spinner } from '../../components/ui/Spinner'
import { EmptyState } from '../../components/ui/EmptyState'
import { Modal } from '../../components/ui/Modal'
import { Button } from '../../components/ui/Button'
import { useTransfers, useReviewTransfer } from '../../hooks/useAdmin'
import type { Transfer } from '../../hooks/useAdmin'

type FilterStatus = 'ALL' | 'PENDING' | 'APPROVED' | 'REJECTED'

function statusChip(status: string): string {
  switch (status) {
    case 'PENDING':
      return 'bg-amber-100 text-amber-700'
    case 'APPROVED':
      return 'bg-green-100 text-green-700'
    case 'REJECTED':
      return 'bg-red-100 text-red-700'
    default:
      return 'bg-gray-100 text-gray-700'
  }
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

function TransferRow({ transfer }: { transfer: Transfer }) {
  const review = useReviewTransfer(transfer.id)
  const [decisionOpen, setDecisionOpen] = useState(false)
  const [action, setAction] = useState<'APPROVED' | 'REJECTED' | null>(null)
  const [decisionNote, setDecisionNote] = useState('')
  const [reviewError, setReviewError] = useState('')

  function openDecision(a: 'APPROVED' | 'REJECTED') {
    setAction(a)
    setDecisionOpen(true)
  }

  function handleDecision(e: React.FormEvent) {
    e.preventDefault()
    if (!action) return
    setReviewError('')
    review.mutate(
      { transfer_status: action, decision_note: decisionNote.trim() || undefined },
      {
        onSuccess: () => {
          setDecisionOpen(false)
          setDecisionNote('')
        },
        onError: () => setReviewError('Failed to review transfer.'),
      }
    )
  }

  return (
    <>
      <tr className="hover:bg-slate-50 transition-colors">
        <td className="px-6 py-4 text-xs font-mono text-slate-500 max-w-xs truncate">
          {transfer.from_membership_id.slice(0, 12)}…
        </td>
        <td className="px-6 py-4 text-xs font-mono text-slate-500 max-w-xs truncate">
          {transfer.target_institution_id.slice(0, 12)}…
        </td>
        <td className="px-6 py-4 text-sm text-slate-700 max-w-xs truncate">{transfer.reason}</td>
        <td className="px-6 py-4">
          <span className={`text-xs font-semibold px-3 py-1 rounded-full ${statusChip(transfer.transfer_status)}`}>
            {transfer.transfer_status}
          </span>
        </td>
        <td className="px-6 py-4 text-slate-500 text-sm">{formatDate(transfer.created_at)}</td>
        <td className="px-6 py-4 text-right">
          {transfer.transfer_status === 'PENDING' && (
            <div className="flex items-center justify-end gap-2">
              <Button size="sm" onClick={() => openDecision('APPROVED')} disabled={review.isPending}>
                Approve
              </Button>
              <Button
                size="sm"
                variant="danger"
                onClick={() => openDecision('REJECTED')}
                disabled={review.isPending}
              >
                Reject
              </Button>
            </div>
          )}
          {transfer.transfer_status !== 'PENDING' && transfer.decision_note && (
            <p className="text-xs text-slate-400 max-w-xs truncate">{transfer.decision_note}</p>
          )}
        </td>
      </tr>

      <Modal
        isOpen={decisionOpen}
        onClose={() => {
          setDecisionOpen(false)
          setReviewError('')
          setDecisionNote('')
        }}
        title={action === 'APPROVED' ? 'Approve Transfer' : 'Reject Transfer'}
        size="sm"
      >
        <form onSubmit={handleDecision} className="space-y-4">
          <p className="text-sm text-slate-600">
            {action === 'APPROVED'
              ? 'Approve this student transfer request?'
              : 'Reject this student transfer request?'}
          </p>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Decision Note (optional)
            </label>
            <textarea
              value={decisionNote}
              onChange={(e) => setDecisionNote(e.target.value)}
              placeholder="Add a note for the student…"
              className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-900 bg-white focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none"
              rows={3}
            />
          </div>
          {reviewError && <p className="text-sm text-red-600">{reviewError}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setDecisionOpen(false)
                setReviewError('')
                setDecisionNote('')
              }}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              variant={action === 'APPROVED' ? 'primary' : 'danger'}
              disabled={review.isPending}
            >
              {review.isPending
                ? 'Saving…'
                : action === 'APPROVED'
                ? 'Approve'
                : 'Reject'}
            </Button>
          </div>
        </form>
      </Modal>
    </>
  )
}

export default function TransfersPage() {
  const { data: transfers, isLoading } = useTransfers()
  const [filter, setFilter] = useState<FilterStatus>('ALL')

  const filters: FilterStatus[] = ['ALL', 'PENDING', 'APPROVED', 'REJECTED']

  const filtered = transfers?.filter(
    (t) => filter === 'ALL' || t.transfer_status === filter
  ) ?? []

  const pendingCount = transfers?.filter((t) => t.transfer_status === 'PENDING').length ?? 0

  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <div className="mb-6">
        <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-1">
          Super Admin
        </p>
        <div className="flex items-center justify-between">
          <h1 className="text-3xl font-bold text-slate-900">Transfer Requests</h1>
          {pendingCount > 0 && (
            <span className="bg-amber-100 text-amber-700 text-xs font-semibold px-3 py-1.5 rounded-full">
              {pendingCount} pending
            </span>
          )}
        </div>
      </div>

      {/* Filter chips */}
      <div className="flex gap-2 mb-4">
        {filters.map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`px-4 py-1.5 rounded-full text-xs font-semibold transition-colors ${
              filter === f
                ? 'bg-blue-600 text-white'
                : 'bg-white border border-slate-200 text-slate-600 hover:border-blue-300'
            }`}
          >
            {f}
          </button>
        ))}
      </div>

      <div className="bg-white rounded-2xl shadow-sm border border-slate-100">
        {isLoading ? (
          <div className="flex justify-center py-16">
            <Spinner />
          </div>
        ) : !filtered.length ? (
          <EmptyState
            icon={ArrowRightLeft}
            title="No transfers"
            description={
              filter === 'ALL'
                ? 'No transfer requests have been submitted yet.'
                : `No ${filter.toLowerCase()} transfers found.`
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-100">
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    From Membership
                  </th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Target Institution
                  </th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Reason
                  </th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Status
                  </th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Date
                  </th>
                  <th className="px-6 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {filtered.map((transfer) => (
                  <TransferRow key={transfer.id} transfer={transfer} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </PageContainer>
  )
}
