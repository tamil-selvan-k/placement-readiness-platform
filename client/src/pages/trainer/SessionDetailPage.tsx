import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { Plus, Upload, ChevronRight, Users, Calendar, Pencil } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Skeleton, SkeletonHero, SkeletonTable } from '../../components/ui/Skeleton'

function SessionDetailSkeleton() {
  return (
    <PageContainer>
      <SkeletonHero />
      {/* Tab bar */}
      <div className="animate-pulse flex gap-2 mb-6">
        {[1, 2, 3].map((i) => <Skeleton key={i} className="h-9 w-28 rounded-lg" />)}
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
  useSession,
  useGroups,
  useCreateGroup,
  useUpdateSession,
  useEnrollments,
  useSchedules,
  useCreateSchedule,
  useImportPreview,
  useExecuteImport,
} from '../../hooks/useTrainer'

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
  })
}

function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
    hour: '2-digit', minute: '2-digit',
  })
}

type Tab = 'groups' | 'enrollments' | 'schedules'

export default function SessionDetailPage() {
  const { id } = useParams<{ id: string }>()
  const sessionId = id ?? ''

  const { data: session } = useSession(sessionId)
  const { data: groups, isLoading: groupsLoading } = useGroups(sessionId)
  const { data: enrollments, isLoading: enrollmentsLoading } = useEnrollments(sessionId)
  const { data: schedules, isLoading: schedulesLoading } = useSchedules(sessionId)

  const createGroup = useCreateGroup(sessionId)
  const updateSession = useUpdateSession(sessionId)
  const createSchedule = useCreateSchedule(sessionId)
  const importPreview = useImportPreview(sessionId)
  const executeImport = useExecuteImport(sessionId)

  const [tab, setTab] = useState<Tab>('groups')

  // Edit session modal
  const [editSessionOpen, setEditSessionOpen] = useState(false)
  const [editForm, setEditForm] = useState({ name: '', description: '', session_status: '', starts_at: '', ends_at: '' })
  const [editError, setEditError] = useState('')

  function openEditSession() {
    setEditForm({
      name: session?.name ?? '',
      description: session?.description ?? '',
      session_status: session?.status ?? '',
      starts_at: session?.starts_at ? session.starts_at.slice(0, 16) : '',
      ends_at: session?.ends_at ? session.ends_at.slice(0, 16) : '',
    })
    setEditError('')
    setEditSessionOpen(true)
  }

  async function handleEditSession(e: React.FormEvent) {
    e.preventDefault()
    setEditError('')
    if (!editForm.name.trim()) { setEditError('Name is required'); return }
    try {
      await updateSession.mutateAsync({
        name: editForm.name.trim(),
        description: editForm.description.trim() || undefined,
        session_status: editForm.session_status || undefined,
        starts_at: editForm.starts_at ? new Date(editForm.starts_at).toISOString() : undefined,
        ends_at: editForm.ends_at ? new Date(editForm.ends_at).toISOString() : undefined,
      })
      setEditSessionOpen(false)
    } catch (err) {
      setEditError(err instanceof Error ? err.message : 'Failed to update session')
    }
  }

  // Create group modal
  const [groupModalOpen, setGroupModalOpen] = useState(false)
  const [groupName, setGroupName] = useState('')
  const [groupError, setGroupError] = useState('')

  // Create schedule modal
  const [scheduleModalOpen, setScheduleModalOpen] = useState(false)
  const [scheduleTitle, setScheduleTitle] = useState('')
  const [scheduleStart, setScheduleStart] = useState('')
  const [scheduleEnd, setScheduleEnd] = useState('')
  const [scheduleError, setScheduleError] = useState('')

  // CSV import modal
  const [importStep, setImportStep] = useState<1 | 2 | 3>(1)
  const [importModalOpen, setImportModalOpen] = useState(false)
  const [importFile, setImportFile] = useState<File | null>(null)

  async function handleCreateGroup() {
    setGroupError('')
    if (!groupName.trim()) { setGroupError('Name is required'); return }
    try {
      await createGroup.mutateAsync({ name: groupName.trim() })
      setGroupModalOpen(false)
      setGroupName('')
    } catch (e) {
      setGroupError(e instanceof Error ? e.message : 'Failed to create group')
    }
  }

  async function handleCreateSchedule() {
    setScheduleError('')
    if (!scheduleTitle.trim()) { setScheduleError('Title is required'); return }
    if (!scheduleStart || !scheduleEnd) { setScheduleError('Start and end time are required'); return }
    try {
      await createSchedule.mutateAsync({
        title: scheduleTitle.trim(),
        start_time: scheduleStart,
        end_time: scheduleEnd,
      })
      setScheduleModalOpen(false)
      setScheduleTitle('')
      setScheduleStart('')
      setScheduleEnd('')
    } catch (e) {
      setScheduleError(e instanceof Error ? e.message : 'Failed to create schedule')
    }
  }

  async function handleImportPreview() {
    if (!importFile) return
    await importPreview.mutateAsync(importFile)
    setImportStep(2)
  }

  async function handleImportExecute() {
    if (!importPreview.data?.job_id) return
    try {
      await executeImport.mutateAsync(importPreview.data.job_id)
      setImportStep(3)
    } catch {
      // error shown via executeImport.isError at step 2
    }
  }

  if (groupsLoading || enrollmentsLoading || schedulesLoading) return <SessionDetailSkeleton />
  if (!session) return <PageContainer><p className="text-red-600">Session not found.</p></PageContainer>

  const tabs: { key: Tab; label: string }[] = [
    { key: 'groups', label: 'Groups' },
    { key: 'enrollments', label: 'Enrollments' },
    { key: 'schedules', label: 'Schedules' },
  ]

  return (
    <PageContainer>
      <PageHero badge="Trainer Portal" title={session.name} subtitle={session.starts_at ? `${formatDate(session.starts_at)}${session.ends_at ? ` → ${formatDate(session.ends_at)}` : ''}` : 'Session details'}>
        <div className="flex items-center gap-3">
          <span className={`text-xs font-semibold px-3 py-1 rounded-full ${session.status === 'ACTIVE' ? 'bg-green-400/30 text-green-100' : 'bg-white/20 text-white/80'}`}>
            {session.status}
          </span>
          <button
            type="button"
            className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-5 py-2 rounded-full shadow-sm hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors"
            onClick={openEditSession}
          >
            <Pencil className="w-4 h-4" />
            Edit
          </button>
          <button
            type="button"
            className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-5 py-2 rounded-full shadow-sm hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors"
            onClick={() => { setImportStep(1); setImportFile(null); importPreview.reset(); executeImport.reset(); setImportModalOpen(true) }}
          >
            <Upload className="w-4 h-4" />
            Import students
          </button>
        </div>
      </PageHero>

      {/* Tabs */}
      <div className="flex gap-1 mb-6 border-b border-slate-200">
        {tabs.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-5 py-2 text-sm font-medium transition-colors border-b-2 -mb-px ${
              tab === t.key
                ? 'border-blue-600 text-blue-600'
                : 'border-transparent text-slate-500 hover:text-slate-700 dark:text-gray-200'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Groups tab */}
      {tab === 'groups' && (
        <div>
          <div className="flex justify-end mb-4">
            <Button onClick={() => setGroupModalOpen(true)} size="sm">
              <Plus className="w-4 h-4" />
              New group
            </Button>
          </div>
          {!groupsLoading && (!groups?.length ? (
            <EmptyState
              icon={Users}
              title="No groups"
              description="Create a group and generate a key for students to join."
              action={{ label: 'New group', onClick: () => setGroupModalOpen(true) }}
            />
          ) : (
            <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 dark:border-gray-700 overflow-hidden">
              <table className="min-w-full text-sm">
                <thead className="bg-slate-50 dark:bg-gray-700/50 border-b border-slate-100 dark:border-gray-700">
                  <tr>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Name</th>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Members</th>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Access period</th>
                    <th className="px-5 py-3" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-50">
                  {groups.map((g) => (
                    <tr key={g.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                      <td className="px-5 py-4 font-medium text-slate-900 dark:text-gray-100">{g.name}</td>
                      <td className="px-5 py-4 text-slate-600">{g.member_count ?? 0}</td>
                      <td className="px-5 py-4 text-slate-500 text-xs">
                        {g.access_starts_at
                          ? `${formatDate(g.access_starts_at)} → ${g.access_ends_at ? formatDate(g.access_ends_at) : 'ongoing'}`
                          : '—'}
                      </td>
                      <td className="px-5 py-4">
                        <Link to={`/trainer/groups/${g.id}`} className="text-blue-600 hover:underline font-medium flex items-center gap-1">
                          Manage <ChevronRight className="w-3 h-3" />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      )}

      {/* Enrollments tab */}
      {tab === 'enrollments' && (
        <div>
          {!enrollmentsLoading && (!enrollments?.length ? (
            <EmptyState icon={Users} title="No enrollments" description="Students who join a group in this session will appear here." />
          ) : (
            <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 dark:border-gray-700 overflow-hidden">
              <table className="min-w-full text-sm">
                <thead className="bg-slate-50 dark:bg-gray-700/50 border-b border-slate-100 dark:border-gray-700">
                  <tr>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Student</th>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Email</th>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Enrolled</th>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-50">
                  {enrollments.map((e) => (
                    <tr key={e.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                      <td className="px-5 py-4 font-medium text-slate-900 dark:text-gray-100">{e.display_name ?? '—'}</td>
                      <td className="px-5 py-4 text-slate-600">{e.email ?? '—'}</td>
                      <td className="px-5 py-4 text-slate-500">{formatDate(e.enrolled_at)}</td>
                      <td className="px-5 py-4">
                        <span className={`text-xs font-semibold px-3 py-1 rounded-full ${e.enrollment_status === 'ACTIVE' ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-700'}`}>
                          {e.enrollment_status}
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

      {/* Schedules tab */}
      {tab === 'schedules' && (
        <div>
          <div className="flex justify-end mb-4">
            <Button onClick={() => setScheduleModalOpen(true)} size="sm">
              <Plus className="w-4 h-4" />
              New schedule
            </Button>
          </div>
          {!schedulesLoading && (!schedules?.length ? (
            <EmptyState
              icon={Calendar}
              title="No schedules"
              description="Add class schedules to track attendance."
              action={{ label: 'New schedule', onClick: () => setScheduleModalOpen(true) }}
            />
          ) : (
            <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-slate-100 dark:border-gray-700 overflow-hidden">
              <table className="min-w-full text-sm">
                <thead className="bg-slate-50 dark:bg-gray-700/50 border-b border-slate-100 dark:border-gray-700">
                  <tr>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Title</th>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Start</th>
                    <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">End</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-50">
                  {schedules.map((s) => (
                    <tr key={s.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                      <td className="px-5 py-4 font-medium text-slate-900 dark:text-gray-100">{s.title}</td>
                      <td className="px-5 py-4 text-slate-600">{formatDateTime(s.start_time)}</td>
                      <td className="px-5 py-4 text-slate-600">{formatDateTime(s.end_time)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      )}

      {/* Create group modal */}
      <Modal isOpen={groupModalOpen} onClose={() => setGroupModalOpen(false)} title="Create group">
        <div className="space-y-4">
          <Input
            label="Group name"
            value={groupName}
            onChange={(e) => setGroupName(e.target.value)}
            placeholder="e.g. Section A"
          />
          {groupError && <p className="text-sm text-red-600">{groupError}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button variant="secondary" onClick={() => setGroupModalOpen(false)}>Cancel</Button>
            <Button loading={createGroup.isPending} onClick={handleCreateGroup}>Create</Button>
          </div>
        </div>
      </Modal>

      {/* Create schedule modal */}
      <Modal isOpen={scheduleModalOpen} onClose={() => setScheduleModalOpen(false)} title="New schedule">
        <div className="space-y-4">
          <Input
            label="Title"
            value={scheduleTitle}
            onChange={(e) => setScheduleTitle(e.target.value)}
            placeholder="e.g. Week 1 — Introduction"
          />
          <Input
            label="Start time"
            type="datetime-local"
            value={scheduleStart}
            onChange={(e) => setScheduleStart(e.target.value)}
          />
          <Input
            label="End time"
            type="datetime-local"
            value={scheduleEnd}
            onChange={(e) => setScheduleEnd(e.target.value)}
          />
          {scheduleError && <p className="text-sm text-red-600">{scheduleError}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button variant="secondary" onClick={() => setScheduleModalOpen(false)}>Cancel</Button>
            <Button loading={createSchedule.isPending} onClick={handleCreateSchedule}>Create</Button>
          </div>
        </div>
      </Modal>

      {/* CSV import modal */}
      <Modal
        isOpen={importModalOpen}
        onClose={() => setImportModalOpen(false)}
        title="Import students"
        size="lg"
      >
        {/* Step 1: file picker */}
        {importStep === 1 && (
          <div className="space-y-4">
            <p className="text-sm text-slate-600">
              Upload a CSV with columns: <code className="bg-slate-100 px-1 rounded">email</code>,{' '}
              <code className="bg-slate-100 px-1 rounded">display_name</code> (optional)
            </p>
            <input
              type="file"
              accept=".csv"
              onChange={(e) => setImportFile(e.target.files?.[0] ?? null)}
              className="block w-full text-sm text-slate-600 file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-medium file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100"
            />
            {importPreview.isError && (
              <p className="text-sm text-red-600">{String(importPreview.error)}</p>
            )}
            <div className="flex justify-end gap-3 pt-2">
              <Button variant="secondary" onClick={() => setImportModalOpen(false)}>Cancel</Button>
              <Button
                loading={importPreview.isPending}
                disabled={!importFile}
                onClick={handleImportPreview}
              >
                Preview
              </Button>
            </div>
          </div>
        )}

        {/* Step 2: preview */}
        {importStep === 2 && importPreview.data && (
          <div className="space-y-4">
            <div className="flex gap-4 text-sm">
              <span className="text-green-700 font-semibold">✓ {importPreview.data.valid_rows} valid</span>
              {importPreview.data.invalid_rows > 0 && (
                <span className="text-red-600 font-semibold">✗ {importPreview.data.invalid_rows} invalid</span>
              )}
            </div>
            <div className="max-h-64 overflow-y-auto border border-slate-200 rounded-lg">
              <table className="min-w-full text-xs">
                <thead className="bg-slate-50 dark:bg-gray-700/50 sticky top-0">
                  <tr>
                    <th className="px-3 py-2 text-left text-slate-500">Row</th>
                    <th className="px-3 py-2 text-left text-slate-500">Email</th>
                    <th className="px-3 py-2 text-left text-slate-500">Name</th>
                    <th className="px-3 py-2 text-left text-slate-500">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {importPreview.data.rows.map((row) => (
                    <tr key={row.row_number}>
                      <td className="px-3 py-2 text-slate-500">{row.row_number}</td>
                      <td className="px-3 py-2">{row.email}</td>
                      <td className="px-3 py-2">{row.display_name ?? '—'}</td>
                      <td className="px-3 py-2">
                        {row.status === 'VALID' ? (
                          <span className="text-green-600 font-semibold">✓</span>
                        ) : (
                          <span className="text-red-600" title={row.error}>✗ {row.error}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {executeImport.isError && (
              <p className="text-sm text-red-600">{String(executeImport.error)}</p>
            )}
            <div className="flex justify-end gap-3 pt-2">
              <Button variant="secondary" onClick={() => setImportStep(1)}>Back</Button>
              <Button
                loading={executeImport.isPending}
                disabled={importPreview.data.valid_rows === 0}
                onClick={handleImportExecute}
              >
                Import {importPreview.data.valid_rows} students
              </Button>
            </div>
          </div>
        )}

        {/* Step 3: results */}
        {importStep === 3 && executeImport.data && (
          <div className="space-y-4 text-center py-4">
            <p className="text-2xl font-bold text-green-700">✓ Import complete</p>
            <p className="text-slate-600">
              <span className="font-semibold">{executeImport.data.imported}</span> students imported
              {executeImport.data.failed > 0 && (
                <>, <span className="text-red-600 font-semibold">{executeImport.data.failed}</span> failed</>
              )}
            </p>
            <Button onClick={() => setImportModalOpen(false)}>Done</Button>
          </div>
        )}
      </Modal>

      {/* Edit session modal */}
      <Modal isOpen={editSessionOpen} onClose={() => setEditSessionOpen(false)} title="Edit Session">
        <form onSubmit={handleEditSession} className="space-y-4">
          <Input label="Name" value={editForm.name} onChange={(e) => setEditForm(f => ({ ...f, name: e.target.value }))} required />
          <Input label="Description" value={editForm.description} onChange={(e) => setEditForm(f => ({ ...f, description: e.target.value }))} />
          <CustomSelect
            label="Status"
            value={editForm.session_status}
            onChange={(val) => setEditForm(f => ({ ...f, session_status: val }))}
            options={[
              { value: 'ACTIVE', label: 'ACTIVE' },
              { value: 'UPCOMING', label: 'UPCOMING' },
              { value: 'COMPLETED', label: 'COMPLETED' },
              { value: 'ARCHIVED', label: 'ARCHIVED' },
            ]}
          />
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Start date</label>
              <input type="datetime-local" value={editForm.starts_at} onChange={(e) => setEditForm(f => ({ ...f, starts_at: e.target.value }))}
                className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-900 bg-white focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500" />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">End date</label>
              <input type="datetime-local" value={editForm.ends_at} onChange={(e) => setEditForm(f => ({ ...f, ends_at: e.target.value }))}
                className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-900 bg-white focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500" />
            </div>
          </div>
          {editError && <p className="text-sm text-red-600">{editError}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="ghost" onClick={() => setEditSessionOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={updateSession.isPending}>
              {updateSession.isPending ? 'Saving…' : 'Save'}
            </Button>
          </div>
        </form>
      </Modal>
    </PageContainer>
  )
}
