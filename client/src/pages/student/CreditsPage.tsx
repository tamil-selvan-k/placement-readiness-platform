import { useRef, useState } from 'react'
import { CreditCard, ArrowUpCircle, ArrowDownCircle, RefreshCw } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { Button } from '../../components/ui/Button'
import { Input } from '../../components/ui/Input'
import { TextArea } from '../../components/ui/TextArea'
import { Spinner } from '../../components/ui/Spinner'
import {
  useWallet,
  useTransactions,
  useCreditRequests,
  useRequestCredits,
} from '../../hooks/useCredits'

function txIcon(type: string) {
  if (type === 'DEBIT')
    return <ArrowDownCircle className="w-4 h-4 text-red-500" aria-hidden="true" />
  if (type === 'GRANT' || type === 'REQUEST_APPROVED' || type === 'REFUND')
    return <ArrowUpCircle className="w-4 h-4 text-green-500" aria-hidden="true" />
  return <RefreshCw className="w-4 h-4 text-blue-400" aria-hidden="true" />
}

function txAmountClass(amount: number): string {
  return amount >= 0 ? 'text-green-700 font-semibold' : 'text-red-700 font-semibold'
}

function requestStatusChip(status: string): string {
  switch (status) {
    case 'APPROVED': return 'bg-green-100 text-green-700'
    case 'REJECTED': return 'bg-red-100 text-red-700'
    default: return 'bg-yellow-100 text-yellow-700'
  }
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

const PAGE_SIZE = 20

export default function CreditsPage() {
  const [page, setPage] = useState(1)
  const [amount, setAmount] = useState('')
  const [reason, setReason] = useState('')
  const [submitted, setSubmitted] = useState(false)
  // Idempotency key: generated once when the form is first ready, reused on
  // every retry of the same intent, and reset only after confirmed success.
  const idempotencyKeyRef = useRef<string>(crypto.randomUUID())

  const { data: wallet, isLoading: walletLoading } = useWallet()
  const { data: txPage, isLoading: txLoading } = useTransactions(page, PAGE_SIZE)
  const { data: requests = [], isLoading: requestsLoading } = useCreditRequests()
  const { mutate: requestCredits, isPending: submitting, error: submitError } = useRequestCredits()

  const handleRequest = (e: React.FormEvent) => {
    e.preventDefault()
    const n = parseInt(amount, 10)
    if (!n || n <= 0 || !reason.trim()) return
    requestCredits(
      { amount: n, reason: reason.trim(), idempotency_key: idempotencyKeyRef.current },
      {
        onSuccess: () => {
          setAmount('')
          setReason('')
          setSubmitted(true)
          // Generate a fresh key so the next distinct request gets its own UUID.
          idempotencyKeyRef.current = crypto.randomUUID()
          setTimeout(() => setSubmitted(false), 3000)
        },
      }
    )
  }

  const totalPages = txPage ? Math.ceil(txPage.total / PAGE_SIZE) : 1

  return (
    <PageContainer className="bg-blue-50 min-h-screen">
      <div className="mb-8">
        <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-1">
          Student portal
        </p>
        <h1 className="text-3xl font-bold text-blue-900">Credits</h1>
      </div>

      {/* Balance */}
      <div className="bg-blue-800 rounded-2xl shadow-sm p-8 mb-6 flex items-center gap-6">
        <div className="p-4 bg-blue-700 rounded-2xl">
          <CreditCard className="w-8 h-8 text-white" aria-hidden="true" />
        </div>
        <div>
          <p className="text-xs font-semibold tracking-widest uppercase text-blue-200 mb-1">
            Available balance
          </p>
          {walletLoading ? (
            <Spinner size="lg" color="text-white" />
          ) : (
            <div className="flex items-end gap-2">
              <span className="text-5xl font-bold text-white" data-testid="credits-balance">
                {wallet?.balance ?? 0}
              </span>
              <span className="text-blue-200 text-lg mb-1">credits</span>
            </div>
          )}
        </div>
      </div>

      {/* Transaction history */}
      <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6 mb-6">
        <h2 className="text-base font-semibold text-blue-900 mb-4">Transaction history</h2>
        {txLoading ? (
          <div className="flex justify-center py-6">
            <Spinner />
          </div>
        ) : !txPage || txPage.items.length === 0 ? (
          <p className="text-sm text-gray-400">No transactions yet.</p>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead>
                  <tr className="text-left border-b border-blue-50">
                    <th className="pb-2 pr-4 text-xs font-semibold uppercase tracking-wide text-blue-600">
                      Date
                    </th>
                    <th className="pb-2 pr-4 text-xs font-semibold uppercase tracking-wide text-blue-600">
                      Type
                    </th>
                    <th className="pb-2 pr-4 text-xs font-semibold uppercase tracking-wide text-blue-600">
                      Amount
                    </th>
                    <th className="pb-2 text-xs font-semibold uppercase tracking-wide text-blue-600">
                      Description
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-blue-50">
                  {txPage.items.map((tx) => (
                    <tr key={tx.id} className="hover:bg-blue-50 transition-colors">
                      <td className="py-3 pr-4 text-gray-600">{formatDate(tx.created_at)}</td>
                      <td className="py-3 pr-4">
                        <div className="flex items-center gap-2">
                          {txIcon(tx.type)}
                          <span className="text-blue-900 font-medium">{tx.type}</span>
                        </div>
                      </td>
                      <td className={`py-3 pr-4 ${txAmountClass(tx.amount)}`}>
                        {tx.amount >= 0 ? `+${tx.amount}` : tx.amount}
                      </td>
                      <td className="py-3 text-gray-600">{tx.description}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {totalPages > 1 && (
              <div className="flex items-center justify-between mt-4 pt-3 border-t border-blue-50">
                <Button
                  variant="secondary"
                  size="sm"
                  className="rounded-full"
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                >
                  Previous
                </Button>
                <span className="text-sm text-gray-500">
                  Page {page} of {totalPages}
                </span>
                <Button
                  variant="secondary"
                  size="sm"
                  className="rounded-full"
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  disabled={page === totalPages}
                >
                  Next
                </Button>
              </div>
            )}
          </>
        )}
      </div>

      {/* Request credits */}
      <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6 mb-6">
        <h2 className="text-base font-semibold text-blue-900 mb-4">Request additional credits</h2>
        <form onSubmit={handleRequest} className="space-y-4 max-w-md">
          <Input
            label="Amount"
            type="number"
            min="1"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            required
          />
          <TextArea
            label="Reason"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            rows={3}
            required
          />
          {submitError instanceof Error && (
            <p className="text-sm text-red-600" role="alert">
              {submitError.message}
            </p>
          )}
          {submitted && (
            <p className="text-sm text-green-600 font-medium">
              Request submitted successfully!
            </p>
          )}
          <Button
            type="submit"
            loading={submitting}
            size="md"
            className="rounded-full"
            disabled={!amount || !reason.trim()}
          >
            Submit request
          </Button>
        </form>
      </div>

      {/* Requests list */}
      <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-6">
        <h2 className="text-base font-semibold text-blue-900 mb-4">My credit requests</h2>
        {requestsLoading ? (
          <div className="flex justify-center py-4">
            <Spinner />
          </div>
        ) : requests.length === 0 ? (
          <p className="text-sm text-gray-400">No credit requests yet.</p>
        ) : (
          <ul className="divide-y divide-blue-50">
            {requests.map((req) => (
              <li key={req.id} className="py-3">
                <div className="flex items-start justify-between">
                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      <span className="font-semibold text-blue-900">+{req.amount} credits</span>
                      <span
                        className={`text-xs font-semibold px-3 py-0.5 rounded-full ${requestStatusChip(req.status)}`}
                      >
                        {req.status}
                      </span>
                    </div>
                    <p className="text-sm text-gray-600">{req.reason}</p>
                    {req.review_note && (
                      <p className="text-xs text-gray-400 mt-1">Note: {req.review_note}</p>
                    )}
                  </div>
                  <p className="text-xs text-gray-400">{formatDate(req.created_at)}</p>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </PageContainer>
  )
}
