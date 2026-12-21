import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, Building2, Pencil, Check, X } from 'lucide-react'
import { Input } from '../../components/ui/Input'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Modal } from '../../components/ui/Modal'
import { Button } from '../../components/ui/Button'
import { EmptyState } from '../../components/ui/EmptyState'
import { CustomSelect } from '../../components/ui/CustomSelect'
import {
  useInstitution,
  useUpdateInstitution,
  useAllUsers,
  useTransfers,
} from '../../hooks/useAdmin'
import { Skeleton, SkeletonHero, SkeletonTable } from '../../components/ui/Skeleton'

type Tab = 'info' | 'trainers' | 'transfers'

function InstitutionDetailSkeleton() {
  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <div className="animate-pulse flex items-center gap-1 text-sm mb-4">
        <Skeleton className="h-4 w-32" />
      </div>
      <SkeletonHero />
      <div className="animate-pulse flex gap-1 mb-6 border-b border-slate-200">
        <Skeleton className="h-9 w-16 rounded-t-md" />
        <Skeleton className="h-9 w-24 rounded-t-md" />
        <Skeleton className="h-9 w-24 rounded-t-md" />
      </div>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 overflow-hidden">
        <SkeletonTable rows={4} cols={3} />
      </div>
    </PageContainer>
  )
}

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
  const { data: institution, isLoading: institutionLoading } = useInstitution(id)
  const updateInstitution = useUpdateInstitution(id)
  const { data: trainers } = useAllUsers('TRAINER')
  const { data: transfers } = useTransfers()

  const [activeTab, setActiveTab] = useState<Tab>('info')
  const [statusOpen, setStatusOpen] = useState(false)
  const [newStatus, setNewStatus] = useState('')
  const [statusError, setStatusError] = useState('')
  const [editingName, setEditingName] = useState(false)
  const [nameValue, setNameValue] = useState('')
  const [nameError, setNameError] = useState('')
  const [editingType, setEditingType] = useState(false)
  const [typeValue, setTypeValue] = useState('')
  const [typeError, setTypeError] = useState('')

  const institutionTransfers = transfers?.filter(
    (t) => t.target_institution_id === id
  ) ?? []

  function handleNameEdit() {
    setNameValue(institution?.name ?? '')
    setNameError('')
    setEditingName(true)
  }

  function handleNameSave() {
    setNameError('')
    if (!nameValue.trim()) { setNameError('Name is required'); return }
    updateInstitution.mutate(
      { name: nameValue.trim() },
      {
        onSuccess: () => setEditingName(false),
        onError: () => setNameError('Failed to update name.'),
      }
    )
  }

  function handleTypeEdit() {
    setTypeValue(institution?.institution_type ?? '')
    setTypeError('')
    setEditingType(true)
  }

  function handleTypeSave() {
    setTypeError('')
    updateInstitution.mutate(
      { institution_type: typeValue.trim() || null },
      {
        onSuccess: () => setEditingType(false),
        onError: () => setTypeError('Failed to update type.'),
      }
    )
  }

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


  if (institutionLoading) return <InstitutionDetailSkeleton />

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
      <Link
        to="/admin/institutions"
        className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-700 dark:text-gray-200 mb-4"
      >
        <ArrowLeft className="w-4 h-4" />
        Back to Institutions
      </Link>
      <PageHero badge="Institution" title={institution.name} subtitle={institution.slug}>
        <div className="flex items-center gap-3">
          <span className={`text-xs font-semibold px-3 py-1 rounded-full ${institution.institution_status === 'ACTIVE' ? 'bg-green-400/30 text-green-100' : 'bg-white/20 text-white/80'}`}>
            {institution.institution_status}
          </span>
          <button
            type="button"
            className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-5 py-2 rounded-full shadow-sm hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors"
            onClick={() => setStatusOpen(true)}
          >
            Update Status
          </button>
        </div>
      </PageHero>

      {/* Tabs */}
      <div
        role="tablist"
        aria-label="Institution details"
        className="flex gap-1 mb-6 border-b border-slate-200"
      >
        {tabs.map((tab) => (
          <button
            key={tab.key}
            role="tab"
            id={`tab-${tab.key}`}
            aria-selected={activeTab === tab.key}
            aria-controls={`panel-${tab.key}`}
            tabIndex={activeTab === tab.key ? 0 : -1}
            onClick={() => setActiveTab(tab.key)}
            onKeyDown={(e) => {
              const idx = tabs.findIndex((t) => t.key === activeTab)
              if (e.key === 'ArrowRight') setActiveTab(tabs[(idx + 1) % tabs.length].key)
              else if (e.key === 'ArrowLeft') setActiveTab(tabs[(idx - 1 + tabs.length) % tabs.length].key)
            }}
            className={`px-4 py-2 text-sm font-medium rounded-t-md transition-colors outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
              activeTab === tab.key
                ? 'text-blue-600 border-b-2 border-blue-600 bg-white'
                : 'text-slate-500 hover:text-slate-700 dark:text-gray-200'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Info tab */}
      {activeTab === 'info' && (
        <div
          role="tabpanel"
          id="panel-info"
          aria-labelledby="tab-info"
          className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6"
        >
          <dl className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">ID</dt>
              <dd className="text-sm font-mono text-slate-700 dark:text-gray-200 break-all">{institution.id}</dd>
            </div>
            <div>
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Name</dt>
              <dd className="text-sm text-slate-700 dark:text-gray-200">
                {editingName ? (
                  <div className="flex items-center gap-2 mt-1">
                    <Input
                      value={nameValue}
                      onChange={(e) => setNameValue(e.target.value)}
                      className="py-1 text-sm"
                      error={nameError}
                      autoFocus
                    />
                    <button
                      type="button"
                      onClick={handleNameSave}
                      disabled={updateInstitution.isPending}
                      className="text-green-600 hover:text-green-800 disabled:opacity-50"
                      aria-label="Save name"
                    >
                      <Check size={16} />
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditingName(false)}
                      className="text-gray-400 hover:text-gray-600"
                      aria-label="Cancel"
                    >
                      <X size={16} />
                    </button>
                  </div>
                ) : (
                  <span className="inline-flex items-center gap-2">
                    {institution.name}
                    <button
                      type="button"
                      onClick={handleNameEdit}
                      className="text-slate-400 hover:text-blue-600 transition-colors"
                      aria-label="Edit name"
                    >
                      <Pencil size={13} />
                    </button>
                  </span>
                )}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Slug</dt>
              <dd className="text-sm font-mono text-slate-700 dark:text-gray-200">{institution.slug}</dd>
            </div>
            <div>
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Type</dt>
              <dd className="text-sm text-slate-700 dark:text-gray-200">
                {editingType ? (
                  <div className="flex items-center gap-2 mt-1">
                    <Input
                      value={typeValue}
                      onChange={(e) => setTypeValue(e.target.value)}
                      placeholder="e.g. UNIVERSITY"
                      className="py-1 text-sm"
                      error={typeError}
                      autoFocus
                    />
                    <button type="button" onClick={handleTypeSave} disabled={updateInstitution.isPending}
                      className="text-green-600 hover:text-green-800 disabled:opacity-50" aria-label="Save type">
                      <Check size={16} />
                    </button>
                    <button type="button" onClick={() => setEditingType(false)}
                      className="text-gray-400 hover:text-gray-600" aria-label="Cancel">
                      <X size={16} />
                    </button>
                  </div>
                ) : (
                  <span className="inline-flex items-center gap-2">
                    {institution.institution_type ?? '—'}
                    <button type="button" onClick={handleTypeEdit}
                      className="text-slate-400 hover:text-blue-600 transition-colors" aria-label="Edit type">
                      <Pencil size={13} />
                    </button>
                  </span>
                )}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Status</dt>
              <dd className="flex items-center gap-2">
                <span className={`text-xs font-semibold px-3 py-1 rounded-full ${statusChip(institution.institution_status)}`}>
                  {institution.institution_status}
                </span>
                <button type="button" onClick={() => setStatusOpen(true)}
                  className="text-slate-400 hover:text-blue-600 transition-colors" aria-label="Edit status">
                  <Pencil size={13} />
                </button>
              </dd>
            </div>
            <div>
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Created</dt>
              <dd className="text-sm text-slate-700 dark:text-gray-200">{formatDate(institution.created_at)}</dd>
            </div>
          </dl>
        </div>
      )}

      {/* Trainers tab */}
      {activeTab === 'trainers' && (
        <div role="tabpanel" id="panel-trainers" aria-labelledby="tab-trainers" className="bg-white rounded-2xl shadow-sm border border-slate-100">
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
                    <tr key={trainer.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                      <td className="px-6 py-3 font-medium text-slate-900 dark:text-gray-100">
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
        <div role="tabpanel" id="panel-transfers" aria-labelledby="tab-transfers" className="bg-white rounded-2xl shadow-sm border border-slate-100">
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
                    <tr key={t.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                      <td className="px-6 py-3 text-slate-700 dark:text-gray-200 max-w-xs truncate">{t.reason}</td>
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
          <CustomSelect
            label="Status"
            value={newStatus}
            onChange={(val) => setNewStatus(val)}
            placeholder="Select status…"
            options={[
              { value: 'ACTIVE', label: 'ACTIVE' },
              { value: 'SUSPENDED', label: 'SUSPENDED' },
              { value: 'ARCHIVED', label: 'ARCHIVED' },
            ]}
          />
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
