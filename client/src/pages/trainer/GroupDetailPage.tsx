import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { Key, Trash2, Users, Pencil } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Skeleton, SkeletonHero, SkeletonTable } from '../../components/ui/Skeleton'

function GroupDetailSkeleton() {
  return (
    <PageContainer>
      <SkeletonHero />
      <div className="animate-pulse flex gap-2 mb-6">
        {[1, 2].map((i) => <Skeleton key={i} className="h-9 w-24 rounded-lg" />)}
      </div>
      <SkeletonTable rows={4} cols={4} />
    </PageContainer>
  )
}
import { Button } from '../../components/ui/Button'
import { Modal } from '../../components/ui/Modal'
import { Input } from '../../components/ui/Input'
import { EmptyState } from '../../components/ui/EmptyState'
import { CustomSelect } from '../../components/ui/CustomSelect'
import {
  useGroup,
  useGroupMembers,
  useRemoveMember,
  useGroupKeys,
  useGenerateKey,
  useUpdateGroup,
} from '../../hooks/useTrainer'

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
  })
}

type Tab = 'members' | 'keys'

export default function GroupDetailPage() {
  const { id } = useParams<{ id: string }>()
  const groupId = id ?? ''

  const { data: group } = useGroup(groupId)
  const { data: members, isLoading: membersLoading } = useGroupMembers(groupId)
  const { data: keys, isLoading: keysLoading } = useGroupKeys(groupId)

  const removeMember = useRemoveMember(groupId)
  const generateKey = useGenerateKey(groupId)
  const updateGroup = useUpdateGroup(groupId)

  const [tab, setTab] = useState<Tab>('members')
  const [removeTarget, setRemoveTarget] = useState<{ id: string; name: string } | null>(null)
  const [keyModalOpen, setKeyModalOpen] = useState(false)
  const [validityDays, setValidityDays] = useState('30')
  const [redemptionLimit, setRedemptionLimit] = useState('50')
  const [keyError, setKeyError] = useState('')
  const [editOpen, setEditOpen] = useState(false)
  const [editForm, setEditForm] = useState({ name: '', description: '', group_status: '', access_starts_at: '', access_ends_at: '' })
  const [editError, setEditError] = useState('')

  function openEdit() {
    setEditForm({
      name: group?.name ?? '',
      description: (group as { description?: string })?.description ?? '',
      group_status: (group as { group_status?: string })?.group_status ?? '',
      access_starts_at: group?.access_starts_at ? group.access_starts_at.slice(0, 16) : '',
      access_ends_at: group?.access_ends_at ? group.access_ends_at.slice(0, 16) : '',
    })
    setEditError('')
    setEditOpen(true)
  }

  async function handleEditGroup(e: React.FormEvent) {
    e.preventDefault()
    setEditError('')
    if (!editForm.name.trim()) { setEditError('Name is required'); return }
    try {
      await updateGroup.mutateAsync({
        name: editForm.name.trim(),
        description: editForm.description.trim() || undefined,
        group_status: editForm.group_status || undefined,
        access_starts_at: editForm.access_starts_at ? new Date(editForm.access_starts_at).toISOString() : undefined,
        access_ends_at: editForm.access_ends_at ? new Date(editForm.access_ends_at).toISOString() : undefined,
      })
      setEditOpen(false)
    } catch (err) {
      setEditError(err instanceof Error ? err.message : 'Failed to update group')
    }
  }

  async function handleRemove() {
    if (!removeTarget) return
    await removeMember.mutateAsync(removeTarget.id)
    setRemoveTarget(null)
  }

  async function handleGenerateKey() {
    setKeyError('')
    const v = parseInt(validityDays)
    const r = parseInt(redemptionLimit)
    if (isNaN(v) || v < 1) { setKeyError('Enter a valid number of days'); return }
    if (isNaN(r) || r < 1) { setKeyError('Enter a valid redemption limit'); return }
    try {
      await generateKey.mutateAsync({ valid_hours: v * 24, redemption_limit: r })
      setKeyModalOpen(false)
      setValidityDays('30')
      setRedemptionLimit('50')
    } catch (e) {
      setKeyError(e instanceof Error ? e.message : 'Failed to generate key')
    }
  }

  const keyStatusColor: Record<string, string> = {
    ACTIVE: 'bg-green-100 text-green-700',
    EXPIRED: 'bg-gray-100 text-gray-700',
    EXHAUSTED: 'bg-red-100 text-red-700',
    REVOKED: 'bg-orange-100 text-orange-700',
  }

  if (membersLoading || keysLoading) return <GroupDetailSkeleton />
  if (!group) return <PageContainer><p className="text-red-600">Group not found.</p></PageContainer>

  return (
    <PageContainer>
      <PageHero
        badge="Trainer Portal"
        title={group.name}
        subtitle={`${group.member_count ?? 0} members${group.access_starts_at ? ` · Access: ${formatDate(group.access_starts_at)}${group.access_ends_at ? ` → ${formatDate(group.access_ends_at)}` : ''}` : ''}`}
      >
        <button
          type="button"
          className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-5 py-2 rounded-full shadow-sm hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors"
          onClick={openEdit}
        >
          <Pencil className="w-4 h-4" />
          Edit Group
        </button>
      </PageHero>

      {/* Tabs */}
      <div className="flex gap-1 mb-6 border-b border-slate-200">
        {(['members', 'keys'] as Tab[]).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-5 py-2 text-sm font-medium transition-colors border-b-2 -mb-px capitalize ${
              tab === t ? 'border-blue-600 text-blue-600' : 'border-transparent text-slate-500 hover:text-slate-700 dark:text-gray-200'
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {/* Members */}
      {tab === 'members' && (
        <div>
          {!membersLoading && (!members?.length ? (
            <EmptyState
              icon={Users}
              title="No members"
              description="Students who redeem a key for this group will appear here."
            />
          ) : (
            <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 dark:border-gray-700 overflow-hidden">
              <table className="min-w-full text-sm">
                <thead className="bg-slate-50 dark:bg-gray-700/50 border-b border-slate-100 dark:border-gray-700">
                  <tr>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Student</th>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Email</th>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Joined</th>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Status</th>
                    <th className="px-5 py-3" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-50">
                  {members.map((m) => (
                    <tr key={m.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                      <td className="px-5 py-4 font-medium text-slate-900 dark:text-gray-100">{m.display_name ?? '—'}</td>
                      <td className="px-5 py-4 text-slate-600">{m.email ?? '—'}</td>
                      <td className="px-5 py-4 text-slate-500">{m.joined_at ? formatDate(m.joined_at) : '—'}</td>
                      <td className="px-5 py-4">
                        <span className={`text-xs font-semibold px-3 py-1 rounded-full ${m.membership_status === 'ACTIVE' ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-700'}`}>
                          {m.membership_status}
                        </span>
                      </td>
                      <td className="px-5 py-4">
                        <button
                          onClick={() => setRemoveTarget({ id: m.id, name: m.display_name ?? m.email ?? 'this student' })}
                          className="text-red-500 hover:text-red-700 transition-colors"
                          aria-label={`Remove ${m.display_name ?? m.email}`}
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      )}

      {/* Keys */}
      {tab === 'keys' && (
        <div>
          <div className="flex justify-end mb-4">
            <Button onClick={() => setKeyModalOpen(true)} size="sm">
              <Key className="w-4 h-4" />
              Generate key
            </Button>
          </div>
          {!keysLoading && (!keys?.length ? (
            <EmptyState
              icon={Key}
              title="No keys"
              description="Generate a key for students to join this group."
              action={{ label: 'Generate key', onClick: () => setKeyModalOpen(true) }}
            />
          ) : (
            <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 dark:border-gray-700 overflow-hidden">
              <table className="min-w-full text-sm">
                <thead className="bg-slate-50 dark:bg-gray-700/50 border-b border-slate-100 dark:border-gray-700">
                  <tr>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Key</th>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Valid until</th>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Used / Limit</th>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-50">
                  {keys.map((k) => (
                    <tr key={k.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                      <td className="px-5 py-4">
                        <code className="bg-slate-100 px-2 py-1 rounded text-xs font-mono">{k.key_value}</code>
                      </td>
                      <td className="px-5 py-4 text-slate-600">{formatDate(k.expires_at)}</td>
                      <td className="px-5 py-4 text-slate-600">{k.redemption_count} / {k.redemption_limit ?? '∞'}</td>
                      <td className="px-5 py-4">
                        <span className={`text-xs font-semibold px-3 py-1 rounded-full ${keyStatusColor[k.key_status] ?? 'bg-gray-100 text-gray-700'}`}>
                          {k.key_status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      )}

      {/* Remove member confirm */}
      <Modal
        isOpen={!!removeTarget}
        onClose={() => setRemoveTarget(null)}
        title="Remove student"
        size="sm"
      >
        <div className="space-y-4">
          <p className="text-sm text-slate-600">
            Remove <span className="font-semibold">{removeTarget?.name}</span> from this group?
            This will end their group membership. Historical data is preserved.
          </p>
          <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded px-3 py-2">
            Note: students with an active interview cannot be removed.
          </p>
          {removeMember.isError && (
            <p className="text-sm text-red-600">{String(removeMember.error)}</p>
          )}
          <div className="flex justify-end gap-3 pt-2">
            <Button variant="secondary" onClick={() => setRemoveTarget(null)}>Cancel</Button>
            <Button variant="danger" loading={removeMember.isPending} onClick={handleRemove}>Remove</Button>
          </div>
        </div>
      </Modal>

      {/* Generate key modal */}
      <Modal isOpen={keyModalOpen} onClose={() => { setKeyModalOpen(false); setKeyError('') }} title="Generate group key">
        <div className="space-y-4">
          <Input
            label="Validity (days)"
            type="number"
            value={validityDays}
            onChange={(e) => setValidityDays(e.target.value)}
            min="1"
          />
          <Input
            label="Redemption limit"
            type="number"
            value={redemptionLimit}
            onChange={(e) => setRedemptionLimit(e.target.value)}
            min="1"
          />
          {keyError && <p className="text-sm text-red-600">{keyError}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button variant="secondary" onClick={() => setKeyModalOpen(false)}>Cancel</Button>
            <Button loading={generateKey.isPending} onClick={handleGenerateKey}>Generate</Button>
          </div>
        </div>
      </Modal>

      {/* Edit group modal */}
      <Modal isOpen={editOpen} onClose={() => setEditOpen(false)} title="Edit Group">
        <form onSubmit={handleEditGroup} className="space-y-4">
          <Input label="Name" value={editForm.name} onChange={(e) => setEditForm(f => ({ ...f, name: e.target.value }))} required />
          <Input label="Description" value={editForm.description} onChange={(e) => setEditForm(f => ({ ...f, description: e.target.value }))} />
          <CustomSelect
            label="Status"
            value={editForm.group_status}
            onChange={(val) => setEditForm(f => ({ ...f, group_status: val }))}
            options={[
              { value: 'ACTIVE', label: 'ACTIVE' },
              { value: 'UPCOMING', label: 'UPCOMING' },
              { value: 'ENDED', label: 'ENDED' },
              { value: 'ARCHIVED', label: 'ARCHIVED' },
            ]}
          />
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Access start</label>
              <input type="datetime-local" value={editForm.access_starts_at} onChange={(e) => setEditForm(f => ({ ...f, access_starts_at: e.target.value }))}
                className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-900 bg-white focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500" />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Access end</label>
              <input type="datetime-local" value={editForm.access_ends_at} onChange={(e) => setEditForm(f => ({ ...f, access_ends_at: e.target.value }))}
                className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-900 bg-white focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500" />
            </div>
          </div>
          {editError && <p className="text-sm text-red-600">{editError}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="ghost" onClick={() => setEditOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={updateGroup.isPending}>
              {updateGroup.isPending ? 'Saving…' : 'Save'}
            </Button>
          </div>
        </form>
      </Modal>
    </PageContainer>
  )
}
