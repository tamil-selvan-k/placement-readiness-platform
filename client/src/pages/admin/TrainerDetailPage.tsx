import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, Shield, UserCog } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Modal } from '../../components/ui/Modal'
import { Input } from '../../components/ui/Input'
import { Button } from '../../components/ui/Button'
import { EmptyState } from '../../components/ui/EmptyState'
import { CustomSelect } from '../../components/ui/CustomSelect'
import {
  useAdminUser,
  useTrainerScopes,
  useGrantScope,
  useRevokeScope,
  useUpdateUserStatus,
} from '../../hooks/useAdmin'
import { Skeleton, SkeletonHero, SkeletonTable } from '../../components/ui/Skeleton'

function TrainerDetailSkeleton() {
  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <div className="animate-pulse flex items-center gap-1 text-sm mb-4">
        <Skeleton className="h-4 w-32" />
      </div>
      <SkeletonHero />
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 overflow-hidden mt-6">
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
    default:
      return 'bg-gray-100 text-gray-700'
  }
}

function scopeChip(type: string): string {
  switch (type) {
    case 'INSTITUTION':
      return 'bg-blue-100 text-blue-700'
    case 'SESSION':
      return 'bg-purple-100 text-purple-700'
    case 'GROUP':
      return 'bg-teal-100 text-teal-700'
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

export default function TrainerDetailPage() {
  const { id = '' } = useParams<{ id: string }>()
  const { data: user, isLoading: userLoading } = useAdminUser(id)
  const { data: scopes } = useTrainerScopes(id)
  const grantScope = useGrantScope(id)
  const revokeScope = useRevokeScope(id)
  const updateStatus = useUpdateUserStatus(id)

  const [statusOpen, setStatusOpen] = useState(false)
  const [newStatus, setNewStatus] = useState('')
  const [statusError, setStatusError] = useState('')
  const [grantOpen, setGrantOpen] = useState(false)
  const [form, setForm] = useState({
    scope_type: 'INSTITUTION',
    scope_role: '',
    institution_id: '',
    training_session_id: '',
    student_group_id: '',
  })
  const [grantError, setGrantError] = useState('')

  function handleStatusUpdate(e: React.FormEvent) {
    e.preventDefault()
    setStatusError('')
    if (!newStatus) { setStatusError('Please select a status.'); return }
    updateStatus.mutate(
      { account_status: newStatus },
      {
        onSuccess: () => { setStatusOpen(false); setNewStatus('') },
        onError: () => setStatusError('Failed to update status.'),
      }
    )
  }

  function handleGrantSubmit(e: React.FormEvent) {
    e.preventDefault()
    setGrantError('')
    if (!form.scope_role.trim()) {
      setGrantError('Scope role is required.')
      return
    }
    grantScope.mutate(
      {
        scope_type: form.scope_type,
        scope_role: form.scope_role.trim(),
        institution_id: form.institution_id.trim() || undefined,
        training_session_id: form.training_session_id.trim() || undefined,
        student_group_id: form.student_group_id.trim() || undefined,
      },
      {
        onSuccess: () => {
          setGrantOpen(false)
          setForm({
            scope_type: 'INSTITUTION',
            scope_role: '',
            institution_id: '',
            training_session_id: '',
            student_group_id: '',
          })
        },
        onError: () => setGrantError('Failed to grant scope.'),
      }
    )
  }


  if (userLoading) return <TrainerDetailSkeleton />

  if (!user) {
    return (
      <PageContainer>
        <p className="text-slate-500">Trainer not found.</p>
      </PageContainer>
    )
  }

  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <Link
        to="/admin/trainers"
        className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-700 dark:text-gray-200 mb-4"
      >
        <ArrowLeft className="w-4 h-4" />
        Back to Trainers
      </Link>
      <PageHero badge="Trainer" title={user.display_name ?? user.email} subtitle={user.email}>
        <div className="flex items-center gap-3">
          <span className={`text-xs font-semibold px-3 py-1 rounded-full ${user.account_status === 'ACTIVE' ? 'bg-green-400/30 text-green-100' : 'bg-white/20 text-white/80'}`}>
            {user.account_status}
          </span>
          <button
            type="button"
            className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-5 py-2 rounded-full shadow-sm hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors"
            onClick={() => { setNewStatus(user.account_status); setStatusOpen(true) }}
          >
            <UserCog size={14} />
            Change Status
          </button>
        </div>
      </PageHero>

      {/* Trainer info */}
      <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6 mb-6">
        <dl className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div>
            <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">ID</dt>
            <dd className="text-sm font-mono text-slate-700 dark:text-gray-200 break-all">{user.id}</dd>
          </div>
          <div>
            <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Display Name</dt>
            <dd className="text-sm text-slate-700 dark:text-gray-200">{user.display_name}</dd>
          </div>
          <div>
            <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Email</dt>
            <dd className="text-sm text-slate-700 dark:text-gray-200">{user.email}</dd>
          </div>
          <div>
            <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Joined</dt>
            <dd className="text-sm text-slate-700 dark:text-gray-200">{formatDate(user.created_at)}</dd>
          </div>
        </dl>
      </div>

      {/* Scope grants */}
      <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-semibold text-slate-900 dark:text-gray-100">Scope Grants</h2>
          <Button size="sm" onClick={() => setGrantOpen(true)}>
            <Shield className="w-4 h-4 mr-1" />
            Grant Scope
          </Button>
        </div>
        {!scopes?.length ? (
          <EmptyState
            icon={Shield}
            title="No scope grants"
            description="This trainer has no active scope grants."
            action={{ label: 'Grant Scope', onClick: () => setGrantOpen(true) }}
          />
        ) : (
          <div className="space-y-3">
            {scopes.map((scope) => (
              <div
                key={scope.id}
                className="flex items-center justify-between py-3 px-4 border border-slate-100 rounded-xl"
              >
                <div className="flex items-center gap-3">
                  <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${scopeChip(scope.scope_type)}`}>
                    {scope.scope_type}
                  </span>
                  <div>
                    <p className="text-sm font-medium text-slate-900 dark:text-gray-100">{scope.scope_role}</p>
                    <p className="text-xs text-slate-500">
                      {scope.institution_id ? `Institution: ${scope.institution_id.slice(0, 8)}…` : ''}
                      {scope.training_session_id ? `Session: ${scope.training_session_id.slice(0, 8)}…` : ''}
                      {scope.student_group_id ? `Group: ${scope.student_group_id.slice(0, 8)}…` : ''}
                      {!scope.institution_id && !scope.training_session_id && !scope.student_group_id ? 'Global' : ''}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${statusChip(scope.grant_status)}`}>
                    {scope.grant_status}
                  </span>
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={() => revokeScope.mutate(scope.id)}
                    disabled={revokeScope.isPending}
                  >
                    Revoke
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Grant scope modal */}
      <Modal
        isOpen={grantOpen}
        onClose={() => {
          setGrantOpen(false)
          setGrantError('')
          setForm({ scope_type: 'INSTITUTION', scope_role: '', institution_id: '', training_session_id: '', student_group_id: '' })
        }}
        title="Grant Scope"
      >
        <form onSubmit={handleGrantSubmit} className="space-y-4">
          <CustomSelect
            label="Scope Type"
            value={form.scope_type}
            onChange={(val) => setForm((f) => ({ ...f, scope_type: val }))}
            options={[
              { value: 'INSTITUTION', label: 'INSTITUTION' },
              { value: 'SESSION', label: 'SESSION' },
              { value: 'GROUP', label: 'GROUP' },
            ]}
          />
          <Input
            label="Scope Role"
            value={form.scope_role}
            onChange={(e) => setForm((f) => ({ ...f, scope_role: e.target.value }))}
            placeholder="TRAINER"
            required
          />
          {form.scope_type === 'INSTITUTION' && (
            <Input
              label="Institution ID (optional)"
              value={form.institution_id}
              onChange={(e) => setForm((f) => ({ ...f, institution_id: e.target.value }))}
              placeholder="UUID"
            />
          )}
          {form.scope_type === 'SESSION' && (
            <Input
              label="Session ID (optional)"
              value={form.training_session_id}
              onChange={(e) => setForm((f) => ({ ...f, training_session_id: e.target.value }))}
              placeholder="UUID"
            />
          )}
          {form.scope_type === 'GROUP' && (
            <Input
              label="Group ID (optional)"
              value={form.student_group_id}
              onChange={(e) => setForm((f) => ({ ...f, student_group_id: e.target.value }))}
              placeholder="UUID"
            />
          )}
          {grantError && <p className="text-sm text-red-600">{grantError}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setGrantOpen(false)
                setGrantError('')
                setForm({ scope_type: 'INSTITUTION', scope_role: '', institution_id: '', training_session_id: '', student_group_id: '' })
              }}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={grantScope.isPending}>
              {grantScope.isPending ? 'Granting…' : 'Grant'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Change status modal */}
      <Modal
        isOpen={statusOpen}
        onClose={() => { setStatusOpen(false); setStatusError('') }}
        title="Change Account Status"
        size="sm"
      >
        <form onSubmit={handleStatusUpdate} className="space-y-4">
          <CustomSelect
            label="Status"
            value={newStatus}
            onChange={(val) => setNewStatus(val)}
            options={[
              { value: 'ACTIVE', label: 'ACTIVE' },
              { value: 'SUSPENDED', label: 'SUSPENDED' },
            ]}
          />
          {statusError && <p className="text-sm text-red-600">{statusError}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="ghost" onClick={() => { setStatusOpen(false); setStatusError('') }}>
              Cancel
            </Button>
            <Button type="submit" disabled={updateStatus.isPending}>
              {updateStatus.isPending ? 'Saving…' : 'Save'}
            </Button>
          </div>
        </form>
      </Modal>
    </PageContainer>
  )
}
