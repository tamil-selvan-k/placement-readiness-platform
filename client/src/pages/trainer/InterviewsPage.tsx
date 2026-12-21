import { useState } from 'react'
import { Plus, FileText } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { Button } from '../../components/ui/Button'
import { Modal } from '../../components/ui/Modal'
import { Select } from '../../components/ui/Select'
import { EmptyState } from '../../components/ui/EmptyState'
import { useAssignments, useCreateAssignment, useStudentsInScope, useGroups, useSessions } from '../../hooks/useTrainer'
import { useJobRoles } from '../../hooks/useJobRoles'
import { SkeletonHero, SkeletonTable } from '../../components/ui/Skeleton'

function InterviewsPageSkeleton() {
  return (
    <PageContainer>
      <SkeletonHero />
      <SkeletonTable rows={5} cols={5} />
    </PageContainer>
  )
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
  })
}

const statusColors: Record<string, string> = {
  PENDING: 'bg-yellow-100 text-yellow-700',
  ACTIVE: 'bg-blue-100 text-blue-700',
  COMPLETED: 'bg-green-100 text-green-700',
  CANCELLED: 'bg-gray-100 text-gray-700',
}

type AssignStep = 1 | 2 | 3

export default function InterviewsPage() {
  const { data: assignments, isLoading } = useAssignments()
  const { data: students } = useStudentsInScope()
  const { data: sessions } = useSessions()
  const { data: jobRoles } = useJobRoles()
  const createAssignment = useCreateAssignment()

  const [modalOpen, setModalOpen] = useState(false)
  const [step, setStep] = useState<AssignStep>(1)
  const [targetType, setTargetType] = useState<'student' | 'group'>('student')
  const [selectedStudentId, setSelectedStudentId] = useState('')
  const [selectedSessionId, setSelectedSessionId] = useState('')
  const [selectedGroupId, setSelectedGroupId] = useState('')
  const [selectedJobRoleId, setSelectedJobRoleId] = useState('')
  const [difficulty, setDifficulty] = useState('MEDIUM')
  const [assignError, setAssignError] = useState('')
  const [filterStatus, setFilterStatus] = useState('ALL')

  const { data: groups } = useGroups(selectedSessionId)

  const filtered = (assignments ?? []).filter(
    (a) => filterStatus === 'ALL' || a.assignment_status === filterStatus
  )

  function resetModal() {
    setStep(1)
    setTargetType('student')
    setSelectedStudentId('')
    setSelectedSessionId('')
    setSelectedGroupId('')
    setSelectedJobRoleId('')
    setDifficulty('MEDIUM')
    setAssignError('')
  }

  async function handleAssign() {
    setAssignError('')
    if (!selectedJobRoleId) { setAssignError('Select a job role'); return }
    if (targetType === 'student' && !selectedStudentId) { setAssignError('Select a student'); return }
    if (targetType === 'group' && !selectedGroupId) { setAssignError('Select a group'); return }
    try {
      await createAssignment.mutateAsync({
        student_profile_ids: targetType === 'student' ? [selectedStudentId] : undefined,
        group_id: targetType === 'group' ? selectedGroupId : undefined,
        job_role_id: selectedJobRoleId,
        difficulty,
        idempotency_key: `assign-${Date.now()}`,
      })
      setModalOpen(false)
      resetModal()
    } catch (e) {
      setAssignError(e instanceof Error ? e.message : 'Failed to create assignment')
    }
  }

  if (isLoading) return <InterviewsPageSkeleton />

  return (
    <PageContainer>
      <PageHero badge="Trainer Portal" title="Interview Assignments" subtitle="Assign and track student interviews">
        <button
          type="button"
          className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-5 py-2.5 rounded-full shadow-sm hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors"
          onClick={() => { resetModal(); setModalOpen(true) }}
        >
          <Plus className="w-4 h-4" />
          Assign interview
        </button>
      </PageHero>

      {/* Filters */}
      <div className="flex gap-2 mb-5">
        {['ALL', 'PENDING', 'ACTIVE', 'COMPLETED', 'CANCELLED'].map((s) => (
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
          icon={FileText}
          title="No assignments"
          description="Assign interviews to students or groups."
          action={{ label: 'Assign interview', onClick: () => { resetModal(); setModalOpen(true) } }}
        />
      ) : (
        <div className="bg-white rounded-2xl shadow-sm border border-slate-100 overflow-x-auto">
          <table className="min-w-[600px] w-full text-sm">
            <thead className="bg-slate-50 dark:bg-gray-700/50 border-b border-slate-100 dark:border-gray-700">
              <tr>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Student</th>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Job role</th>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Assigned</th>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Status</th>
                <th className="px-5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">Score</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {filtered.map((a) => (
                <tr key={a.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40">
                  <td className="px-5 py-4 font-medium text-slate-900 dark:text-gray-100">
                    {a.student_name ?? a.group_name ?? '—'}
                  </td>
                  <td className="px-5 py-4 text-slate-600">{a.job_role_name ?? '—'}</td>
                  <td className="px-5 py-4 text-slate-500">{formatDate(a.assigned_at ?? a.created_at)}</td>
                  <td className="px-5 py-4">
                    <span className={`text-xs font-semibold px-3 py-1 rounded-full ${statusColors[a.assignment_status] ?? 'bg-gray-100 text-gray-700'}`}>
                      {a.assignment_status}
                    </span>
                    {a.attempt_status && a.attempt_status !== a.assignment_status && (
                      <span className="ml-2 text-xs text-slate-500">({a.attempt_status})</span>
                    )}
                  </td>
                  <td className="px-5 py-4 text-slate-700 dark:text-gray-200">
                    {a.overall_score != null ? `${a.overall_score}/100` : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}

      {/* Assign modal */}
      <Modal isOpen={modalOpen} onClose={() => { setModalOpen(false); resetModal() }} title="Assign interview" size="lg">
        {/* Step 1: select target */}
        {step === 1 && (
          <div className="space-y-4">
            <p className="text-sm font-semibold text-slate-700 dark:text-gray-200">Step 1 — Select target</p>
            <div className="flex gap-3">
              <button
                onClick={() => setTargetType('student')}
                className={`flex-1 py-3 rounded-xl border-2 text-sm font-semibold transition-colors ${targetType === 'student' ? 'border-blue-600 bg-blue-50 text-blue-700' : 'border-slate-200 text-slate-600'}`}
              >
                Individual student
              </button>
              <button
                onClick={() => setTargetType('group')}
                className={`flex-1 py-3 rounded-xl border-2 text-sm font-semibold transition-colors ${targetType === 'group' ? 'border-blue-600 bg-blue-50 text-blue-700' : 'border-slate-200 text-slate-600'}`}
              >
                Group
              </button>
            </div>

            {targetType === 'student' && (
              <Select
                label="Student"
                value={selectedStudentId}
                onChange={(value) => setSelectedStudentId(value)}
                options={[
                  { value: '', label: 'Select a student…' },
                  ...(students ?? []).map((s) => ({
                    value: s.id,
                    label: s.display_name ? `${s.display_name} (${s.email})` : s.email,
                  })),
                ]}
              />
            )}

            {targetType === 'group' && (
              <>
                <Select
                  label="Session"
                  value={selectedSessionId}
                  onChange={(value) => { setSelectedSessionId(value); setSelectedGroupId('') }}
                  options={[
                    { value: '', label: 'Select a session…' },
                    ...(sessions ?? []).map((s) => ({ value: s.id, label: s.name })),
                  ]}
                />
                {selectedSessionId && (
                  <Select
                    label="Group"
                    value={selectedGroupId}
                    onChange={(value) => setSelectedGroupId(value)}
                    options={[
                      { value: '', label: 'Select a group…' },
                      ...(groups ?? []).map((g) => ({ value: g.id, label: g.name })),
                    ]}
                  />
                )}
              </>
            )}

            <div className="flex justify-end pt-2">
              <Button
                disabled={targetType === 'student' ? !selectedStudentId : !selectedGroupId}
                onClick={() => setStep(2)}
              >
                Next
              </Button>
            </div>
          </div>
        )}

        {/* Step 2: configuration */}
        {step === 2 && (
          <div className="space-y-4">
            <p className="text-sm font-semibold text-slate-700 dark:text-gray-200">Step 2 — Interview configuration</p>
            <Select
              label="Job role"
              value={selectedJobRoleId}
              onChange={(value) => setSelectedJobRoleId(value)}
              options={[
                { value: '', label: 'Select a job role…' },
                ...(jobRoles ?? []).map((r) => ({ value: r.id, label: r.name })),
              ]}
            />
            <Select
              label="Difficulty"
              value={difficulty}
              onChange={(value) => setDifficulty(value)}
              options={[
                { value: 'EASY', label: 'Easy' },
                { value: 'MEDIUM', label: 'Medium' },
                { value: 'HARD', label: 'Hard' },
              ]}
            />
            <div className="flex justify-between pt-2">
              <Button variant="secondary" onClick={() => setStep(1)}>Back</Button>
              <Button disabled={!selectedJobRoleId} onClick={() => setStep(3)}>Review</Button>
            </div>
          </div>
        )}

        {/* Step 3: confirm */}
        {step === 3 && (
          <div className="space-y-4">
            <p className="text-sm font-semibold text-slate-700 dark:text-gray-200">Step 3 — Confirm assignment</p>
            <div className="bg-slate-50 dark:bg-gray-700/50 rounded-xl p-4 text-sm space-y-2">
              <div className="flex justify-between">
                <span className="text-slate-500">Target</span>
                <span className="font-medium text-slate-900 dark:text-gray-100">
                  {targetType === 'student'
                    ? students?.find((s) => s.id === selectedStudentId)?.display_name ?? '—'
                    : groups?.find((g) => g.id === selectedGroupId)?.name ?? '—'}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Job role</span>
                <span className="font-medium text-slate-900 dark:text-gray-100">
                  {jobRoles?.find((r) => r.id === selectedJobRoleId)?.name ?? '—'}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Difficulty</span>
                <span className="font-medium text-slate-900 dark:text-gray-100">{difficulty}</span>
              </div>
            </div>
            {assignError && <p className="text-sm text-red-600">{assignError}</p>}
            <div className="flex justify-between pt-2">
              <Button variant="secondary" onClick={() => setStep(2)}>Back</Button>
              <Button loading={createAssignment.isPending} onClick={handleAssign}>Assign</Button>
            </div>
          </div>
        )}
      </Modal>
    </PageContainer>
  )
}
