import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, Shield } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { Spinner } from '../../components/ui/Spinner'
import { Modal } from '../../components/ui/Modal'
import { Input } from '../../components/ui/Input'
import { Button } from '../../components/ui/Button'
import { EmptyState } from '../../components/ui/EmptyState'
import {
  useAdminUser,
  useTrainerScopes,
  useGrantScope,
  useRevokeScope,
} from '../../hooks/useAdmin'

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
  const { data: user, isLoading } = useAdminUser(id)
  const { data: scopes } = useTrainerScopes(id)
  const grantScope = useGrantScope(id)
  const revokeScope = useRevokeScope(id)

  const [grantOpen, setGrantOpen] = useState(false)
  const [form, setForm] = useState({
    scope_type: 'INSTITUTION',
    scope_role: '',
    institution_id: '',
    training_session_id: '',
    student_group_id: '',
  })
  const [grantError, setGrantError] = useState('')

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

  if (isLoading) {
    return (
      <PageContainer>
        <div className="flex justify-center py-16">
          <Spinner />
        </div>
      </PageContainer>
    )
  }

  if (!user) {
    return (
      <PageContainer>
        <p className="text-slate-500">Trainer not found.</p>
      </PageContainer>
    )
  }

  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <div className="mb-6">
        <Link
          to="/admin/trainers"
          className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-700 mb-4"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to Trainers
        </Link>
        <div className="flex items-start justify-between">
          <div>
            <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-1">
              Trainer
            </p>
            <h1 className="text-3xl font-bold text-slate-900">{user.display_name}</h1>
            <p className="text-slate-500 mt-1 text-sm">{user.email}</p>
          </div>
          <span
            className={`text-xs font-semibold px-3 py-1.5 rounded-full ${statusChip(user.account_status)}`}
          >
            {user.account_status}
          </span>
        </div>
      </div>

      {/* Trainer info */}
      <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6 mb-6">
        <dl className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div>
            <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">ID</dt>
            <dd className="text-sm font-mono text-slate-700 break-all">{user.id}</dd>
          </div>
          <div>
            <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Display Name</dt>
            <dd className="text-sm text-slate-700">{user.display_name}</dd>
          </div>
          <div>
            <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Email</dt>
            <dd className="text-sm text-slate-700">{user.email}</dd>
          </div>
          <div>
            <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Joined</dt>
            <dd className="text-sm text-slate-700">{formatDate(user.created_at)}</dd>
          </div>
        </dl>
      </div>

      {/* Scope grants */}
      <div className="bg-white rounded-2xl shadow-sm border border-slate-100 p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-semibold text-slate-900">Scope Grants</h2>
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
                    <p className="text-sm font-medium text-slate-900">{scope.scope_role}</p>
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
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Scope Type</label>
            <select
              value={form.scope_type}
              onChange={(e) => setForm((f) => ({ ...f, scope_type: e.target.value }))}
              className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-900 bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option style={{ color: "#111827", backgroundColor: "#ffffff" }} value="INSTITUTION">INSTITUTION</option>
              <option style={{ color: "#111827", backgroundColor: "#ffffff" }} value="SESSION">SESSION</option>
              <option style={{ color: "#111827", backgroundColor: "#ffffff" }} value="GROUP">GROUP</option>
            </select>
          </div>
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
    </PageContainer>
  )
}
