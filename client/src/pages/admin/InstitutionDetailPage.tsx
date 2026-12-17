import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, Building2 } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { Spinner } from '../../components/ui/Spinner'
import { Modal } from '../../components/ui/Modal'
import { Button } from '../../components/ui/Button'
import { EmptyState } from '../../components/ui/EmptyState'
import {
  useInstitution,
  useUpdateInstitution,
  useAllUsers,
  useTransfers,
} from '../../hooks/useAdmin'

type Tab = 'info' | 'trainers' | 'transfers'

function statusChip(status: string): string {
  switch (status) {
    case 'ACTIVE':
      return 'bg-green-100 text-green-700'
    case 'SUSPENDED':
      return 'bg-orange-100 text-orange-700'
    case 'ARCHIVED':
      return 'bg-gray-100 text-gray-700'
    default:
      return 'bg-gray-100 text-gray-700'
  }
}

function transferStatusChip(status: string): string {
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

export default function InstitutionDetailPage() {
  const { id = '' } = useParams<{ id: string }>()
  const { data: institution, isLoading } = useInstitution(id)
  const updateInstitution = useUpdateInstitution(id)
  const { data: trainers } = useAllUsers('TRAINER')
  const { data: transfers } = useTransfers()

  const [activeTab, setActiveTab] = useState<Tab>('info')
  const [statusOpen, setStatusOpen] = useState(false)
  const [newStatus, setNewStatus] = useState('')
  const [statusError, setStatusError] = useState('')

  const institutionTransfers = transfers?.filter(
    (t) => t.target_institution_id === id
  ) ?? []

  function handleStatusUpdate(e: React.FormEvent) {
    e.preventDefault()
    setStatusError('')
    if (!newStatus) {
      setStatusError('Please select a status.')
      return
    }
    updateInstitution.mutate(
      { institution_status: newStatus },
      {
        onSuccess: () => {
          setStatusOpen(false)
          setNewStatus('')
        },
        onError: () => setStatusError('Failed to update status.'),
      }
    )
  }

  if (isLoading) {
    return (
      <PageContainer>
        <div className="flex justify-center py-16">
          <Spinner />
        </div>
      </PageContainer>
    )
  }

  if (!institution) {
    return (
      <PageContainer>
        <p className="text-slate-500">Institution not found.</p>
      </PageContainer>
    )
  }

  const tabs: { key: Tab; label: string }[] = [
    { key: 'info', label: 'Info' },
    { key: 'trainers', label: 'Trainers' },
    { key: 'transfers', label: `Transfers (${institutionTransfers.length})` },
  ]

  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <div className="mb-6">
        <Link
          to="/admin/institutions"
          className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-700 mb-4"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to Institutions
        </Link>
        <div className="flex items-start justify-between">
          <div>
            <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-1">
              Institution
            </p>
            <h1 className="text-3xl font-bold text-slate-900">{institution.name}</h1>
            <p className="text-slate-500 mt-1 font-mono text-sm">{institution.slug}</p>
          </div>
          <div className="flex items-center gap-3">
            <span
              className={`text-xs font-semibold px-3 py-1.5 rounded-full ${statusChip(institution.institution_status)}`}
            >
              {institution.institution_status}
            </span>
            <Button size="sm" variant="secondary" onClick={() => setStatusOpen(true)}>
              Update Status
            </Button>
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 mb-6 border-b border-slate-200">
        {tabs.map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key)}
            className={`px-4 py-2 text-sm font-medium rounded-t-md transition-colors ${
              activeTab === tab.key
                ? 'text-blue-600 border-b-2 border-blue-600 bg-white'
                : 'text-slate-500 hover:text-slate-700'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Info tab */}
      {activeTab === 'info' && (
        <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6">
          <dl className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">ID</dt>
              <dd className="text-sm font-mono text-slate-700 break-all">{institution.id}</dd>
            </div>
            <div>
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Name</dt>
              <dd className="text-sm text-slate-700">{institution.name}</dd>
            </div>
            <div>
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Slug</dt>
              <dd className="text-sm font-mono text-slate-700">{institution.slug}</dd>
            </div>
            <div>
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Type</dt>
              <dd className="text-sm text-slate-700">{institution.institution_type ?? '—'}</dd>
            </div>
            <div>
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Status</dt>
              <dd>
                <span className={`text-xs font-semibold px-3 py-1 rounded-full ${statusChip(institution.institution_status)}`}>
                  {institution.institution_status}
                </span>
              </dd>
            </div>
            <div>
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Created</dt>
              <dd className="text-sm text-slate-700">{formatDate(institution.created_at)}</dd>
            </div>
          </dl>
        </div>
      )}

      {/* Trainers tab */}
      {activeTab === 'trainers' && (
        <div className="bg-white rounded-2xl shadow-sm border border-slate-100">
          {!trainers?.length ? (
            <EmptyState
              icon={Building2}
              title="No trainers found"
              description="There are no trainer accounts on the platform yet."
            />
          ) : (
            <div className="overflow-x-auto">
              <p className="px-6 pt-4 text-xs text-slate-400">
                Showing all platform trainers — institution-scoped filtering requires scope grant data.
              </p>
              <table className="w-full text-sm mt-2">
                <thead>
                  <tr className="border-b border-slate-100">
                    <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      Name
                    </th>
                    <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      Email
                    </th>
                    <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      Status
                    </th>
                    <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      Created
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-50">
                  {trainers.map((trainer) => (
                    <tr key={trainer.id} className="hover:bg-slate-50">
                      <td className="px-6 py-3 font-medium text-slate-900">
                        <Link to={`/admin/trainers/${trainer.id}`} className="hover:underline text-blue-600">
                          {trainer.display_name}
                        </Link>
                      </td>
                      <td className="px-6 py-3 text-slate-600">{trainer.email}</td>
                      <td className="px-6 py-3">
                        <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${statusChip(trainer.account_status)}`}>
                          {trainer.account_status}
                        </span>
                      </td>
                      <td className="px-6 py-3 text-slate-500">{formatDate(trainer.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Transfers tab */}
      {activeTab === 'transfers' && (
        <div className="bg-white rounded-2xl shadow-sm border border-slate-100">
          {!institutionTransfers.length ? (
            <EmptyState
              icon={Building2}
              title="No transfers"
              description="No transfers have targeted this institution."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-100">
                    <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      Reason
                    </th>
                    <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      Status
                    </th>
                    <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      Decision Note
                    </th>
                    <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      Date
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-50">
                  {institutionTransfers.map((t) => (
                    <tr key={t.id} className="hover:bg-slate-50">
                      <td className="px-6 py-3 text-slate-700 max-w-xs truncate">{t.reason}</td>
                      <td className="px-6 py-3">
                        <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${transferStatusChip(t.transfer_status)}`}>
                          {t.transfer_status}
                        </span>
                      </td>
                      <td className="px-6 py-3 text-slate-500">{t.decision_note ?? '—'}</td>
                      <td className="px-6 py-3 text-slate-500">{formatDate(t.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Update status modal */}
      <Modal
        isOpen={statusOpen}
        onClose={() => {
          setStatusOpen(false)
          setStatusError('')
        }}
        title="Update Institution Status"
        size="sm"
      >
        <form onSubmit={handleStatusUpdate} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Status</label>
            <select
              value={newStatus}
              onChange={(e) => setNewStatus(e.target.value)}
              className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-900 bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option style={{ color: "#111827", backgroundColor: "#ffffff" }} value="">Select status…</option>
              <option style={{ color: "#111827", backgroundColor: "#ffffff" }} value="ACTIVE">ACTIVE</option>
              <option style={{ color: "#111827", backgroundColor: "#ffffff" }} value="SUSPENDED">SUSPENDED</option>
              <option style={{ color: "#111827", backgroundColor: "#ffffff" }} value="ARCHIVED">ARCHIVED</option>
            </select>
          </div>
          {statusError && <p className="text-sm text-red-600">{statusError}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setStatusOpen(false)
                setStatusError('')
              }}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={updateInstitution.isPending}>
              {updateInstitution.isPending ? 'Saving…' : 'Save'}
            </Button>
          </div>
        </form>
      </Modal>
    </PageContainer>
  )
}
