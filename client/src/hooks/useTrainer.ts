import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
import { toast } from 'sonner'
import api from '../lib/api'

// ─── Sessions ───────────────────────────────────────────────────────────────

export interface Session {
  id: string
  name: string
  description?: string
  institution_id: string
  institution_name?: string
  status: 'ACTIVE' | 'INACTIVE' | 'ARCHIVED'
  starts_at?: string
  ends_at?: string
  group_count?: number
  enrollment_count?: number
  created_at: string
}

export interface CreateSessionPayload {
  name: string
  institution_id: string
  starts_at?: string
  ends_at?: string
}

export function useSessions(): UseQueryResult<Session[], Error> {
  return useQuery({
    queryKey: ['sessions'],
    queryFn: () => api.get<Session[]>('/sessions').then((r) => r.data),
  })
}

export function useSession(id: string): UseQueryResult<Session, Error> {
  return useQuery({
    queryKey: ['sessions', id],
    queryFn: () => api.get<Session>(`/sessions/${id}`).then((r) => r.data),
    enabled: !!id,
  })
}

export function useCreateSession(): UseMutationResult<Session, Error, CreateSessionPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) => api.post<Session>('/sessions', data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['sessions'] })
      toast.success('Session created')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not create session'),
  })
}

export interface UpdateSessionPayload {
  name?: string
  description?: string
  session_status?: string
  starts_at?: string | null
  ends_at?: string | null
}

export function useUpdateSession(
  sessionId: string
): UseMutationResult<Session, Error, UpdateSessionPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) =>
      api.patch<Session>(`/sessions/${sessionId}`, data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['sessions', sessionId] })
      qc.invalidateQueries({ queryKey: ['sessions'] })
      toast.success('Session updated')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not update session'),
  })
}

// ─── Groups ──────────────────────────────────────────────────────────────────

export interface Group {
  id: string
  name: string
  training_session_id: string
  access_starts_at?: string
  access_ends_at?: string
  member_count?: number
  created_at: string
}

export interface CreateGroupPayload {
  name: string
}

export function useGroups(sessionId: string): UseQueryResult<Group[], Error> {
  return useQuery({
    queryKey: ['sessions', sessionId, 'groups'],
    queryFn: () => api.get<Group[]>(`/sessions/${sessionId}/groups`).then((r) => r.data),
    enabled: !!sessionId,
  })
}

export function useGroup(groupId: string): UseQueryResult<Group, Error> {
  return useQuery({
    queryKey: ['groups', groupId],
    queryFn: () => api.get<Group>(`/groups/${groupId}`).then((r) => r.data),
    enabled: !!groupId,
    retry: false, // no GET /groups/{id} endpoint yet
  })
}

export function useCreateGroup(
  sessionId: string
): UseMutationResult<Group, Error, CreateGroupPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) =>
      api.post<Group>(`/sessions/${sessionId}/groups`, data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['sessions', sessionId, 'groups'] })
      qc.invalidateQueries({ queryKey: ['sessions', sessionId] })
      toast.success('Group created')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not create group'),
  })
}

export interface UpdateGroupPayload {
  name?: string
  description?: string
  group_status?: string
  access_starts_at?: string | null
  access_ends_at?: string | null
}

export function useUpdateGroup(
  groupId: string
): UseMutationResult<Group, Error, UpdateGroupPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) =>
      api.patch<Group>(`/groups/${groupId}`, data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['groups', groupId] })
      toast.success('Group updated')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not update group'),
  })
}

// ─── Group keys ───────────────────────────────────────────────────────────────

export interface GroupKey {
  id: string
  student_group_id: string
  key_value: string
  key_label: string | null
  valid_from: string
  expires_at: string
  redemption_limit: number | null
  redemption_count: number
  key_status: 'ACTIVE' | 'REVOKED' | 'EXPIRED' | 'EXHAUSTED'
  created_at: string
}

export interface GenerateKeyPayload {
  valid_hours: number
  redemption_limit?: number
  key_label?: string
}

export function useGroupKeys(groupId: string): UseQueryResult<GroupKey[], Error> {
  return useQuery({
    queryKey: ['groups', groupId, 'keys'],
    queryFn: () => api.get<GroupKey[]>(`/groups/${groupId}/keys`).then((r) => r.data),
    enabled: !!groupId,
    retry: false, // no GET /groups/{id}/keys endpoint yet; keys are returned on creation only
  })
}

export function useGenerateKey(
  groupId: string
): UseMutationResult<GroupKey, Error, GenerateKeyPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) =>
      api.post<GroupKey>(`/groups/${groupId}/keys`, data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['groups', groupId, 'keys'] })
      toast.success('Key generated')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not generate key'),
  })
}

// ─── Members ─────────────────────────────────────────────────────────────────

export interface Member {
  id: string
  student_profile_id: string
  display_name?: string
  email?: string
  joined_at?: string
  membership_status: 'ACTIVE' | 'ENDED' | 'SUSPENDED'
}

export function useGroupMembers(groupId: string): UseQueryResult<Member[], Error> {
  return useQuery({
    queryKey: ['groups', groupId, 'members'],
    queryFn: () => api.get<Member[]>(`/groups/${groupId}/members`).then((r) => r.data),
    enabled: !!groupId,
    retry: false, // no GET /groups/{id}/members endpoint yet
  })
}

export function useRemoveMember(
  groupId: string
): UseMutationResult<void, Error, string> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (memberId) =>
      api.delete(`/groups/${groupId}/members/${memberId}`).then(() => undefined),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['groups', groupId, 'members'] })
      toast.success('Member removed')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not remove member'),
  })
}

// ─── Enrollments ─────────────────────────────────────────────────────────────

export interface Enrollment {
  id: string
  student_profile_id: string
  display_name?: string
  email?: string
  enrolled_at: string
  enrollment_status: string
}

export function useEnrollments(sessionId: string): UseQueryResult<Enrollment[], Error> {
  return useQuery({
    queryKey: ['sessions', sessionId, 'enrollments'],
    queryFn: () =>
      api.get<Enrollment[]>(`/sessions/${sessionId}/enrollments`).then((r) => r.data),
    enabled: !!sessionId,
  })
}

// ─── Schedules ────────────────────────────────────────────────────────────────

export interface Schedule {
  id: string
  title: string
  start_time: string
  end_time: string
  created_at: string
}

export interface CreateSchedulePayload {
  title: string
  start_time: string
  end_time: string
}

export function useSchedules(sessionId: string): UseQueryResult<Schedule[], Error> {
  return useQuery({
    queryKey: ['sessions', sessionId, 'schedules'],
    queryFn: () =>
      api.get<Schedule[]>(`/sessions/${sessionId}/schedules`).then((r) => r.data),
    enabled: !!sessionId,
    retry: false, // no GET /sessions/{id}/schedules endpoint yet
  })
}

export function useCreateSchedule(
  sessionId: string
): UseMutationResult<Schedule, Error, CreateSchedulePayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) =>
      api.post<Schedule>(`/sessions/${sessionId}/schedules`, data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['sessions', sessionId, 'schedules'] })
      toast.success('Schedule created')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not create schedule'),
  })
}

// ─── Assignments ─────────────────────────────────────────────────────────────

export interface Assignment {
  id: string
  student_profile_id?: string
  student_name?: string
  student_email?: string
  group_id?: string
  group_name?: string
  job_role_id?: string
  job_role_name?: string
  difficulty?: string
  assignment_status: 'PENDING' | 'ACTIVE' | 'COMPLETED' | 'CANCELLED'
  attempt_status?: string
  overall_score?: number
  assigned_at: string
  created_at: string
}

export interface CreateAssignmentPayload {
  student_profile_ids?: string[]
  group_id?: string
  job_role_id: string
  difficulty?: string
  interview_configuration_id?: string
  idempotency_key?: string
}

export function useAssignments(): UseQueryResult<Assignment[], Error> {
  return useQuery({
    queryKey: ['assignments'],
    queryFn: () => api.get<Assignment[]>('/interviews/assignments').then((r) => r.data),
  })
}

export function useCreateAssignment(): UseMutationResult<
  Assignment[],
  Error,
  CreateAssignmentPayload
> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) =>
      api.post<Assignment[]>('/interviews/assign', data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['assignments'] })
      toast.success('Assignment created')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not create assignment'),
  })
}

// ─── Trainer credit management ────────────────────────────────────────────────

export interface CreditRequestReviewPayload {
  action: 'APPROVED' | 'REJECTED'
  decision_note?: string
}

export interface AllocateCreditsPayload {
  student_profile_id?: string
  group_id?: string
  amount: number
  note?: string
  idempotency_key?: string
}

export function useReviewCreditRequest(
  requestId: string
): UseMutationResult<void, Error, CreditRequestReviewPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) =>
      api.patch(`/credits/requests/${requestId}`, data).then(() => undefined),
    onSuccess: (_, variables) => {
      qc.invalidateQueries({ queryKey: ['credit-requests'] })
      toast.success(variables.action === 'APPROVED' ? 'Request approved' : 'Request rejected')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not review request'),
  })
}

export function useAllocateCredits(): UseMutationResult<void, Error, AllocateCreditsPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) => api.post('/credits/allocate', data).then(() => undefined),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['credit-requests'] })
      qc.invalidateQueries({ queryKey: ['trainer-students'] })
      toast.success('Credits allocated')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not allocate credits'),
  })
}

// ─── Students in scope ────────────────────────────────────────────────────────

export interface TrainerStudent {
  id: string
  display_name?: string
  email: string
  group_name?: string
  credit_balance?: number
  interview_count?: number
  last_interview_at?: string
}

export function useStudentsInScope(): UseQueryResult<TrainerStudent[], Error> {
  // TODO: replace with a trainer-scoped endpoint once available.
  // GET /users requires SUPER_ADMIN; trainers receive 403.
  // For now, return empty list gracefully so credit/assign modals degrade safely.
  return useQuery({
    queryKey: ['trainer-students'],
    queryFn: () =>
      api
        .get<TrainerStudent[]>('/users?role=STUDENT')
        .then((r) => r.data)
        .catch(() => [] as TrainerStudent[]),
    retry: false,
  })
}

// ─── CSV import ───────────────────────────────────────────────────────────────

export interface ImportPreview {
  job_id: string
  total_rows: number
  valid_rows: number
  invalid_rows: number
  rows: Array<{
    row_number: number
    email: string
    display_name?: string
    status: 'VALID' | 'INVALID'
    error?: string
  }>
}

export interface ImportResult {
  imported: number
  failed: number
  errors: string[]
}

export function useImportPreview(
  sessionId: string
): UseMutationResult<ImportPreview, Error, File> {
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData()
      form.append('file', file)
      return api
        .post<ImportPreview>(`/sessions/${sessionId}/import`, form, {
          headers: { 'Content-Type': 'multipart/form-data' },
        })
        .then((r) => r.data)
    },
  })
}

export function useExecuteImport(
  sessionId: string
): UseMutationResult<ImportResult, Error, string> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (jobId: string) =>
      api
        .post<ImportResult>(`/sessions/${sessionId}/import/${jobId}/execute`)
        .then((r) => r.data),
    onSuccess: (data) => {
      qc.invalidateQueries({ queryKey: ['sessions', sessionId, 'enrollments'] })
      toast.success(`Imported ${data.imported} student${data.imported !== 1 ? 's' : ''}`)
    },
    onError: (error: Error) => toast.error(error.message ?? 'Import failed'),
  })
}
