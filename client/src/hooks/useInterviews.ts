import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
import { toast } from 'sonner'
import api from '../lib/api'

export interface InterviewAttempt {
  id: string
  status: 'CREATED' | 'READY' | 'IN_PROGRESS' | 'COMPLETED' | 'PAUSED' | 'FAILED' | 'EXPIRED' | 'CANCELLED'
  job_role_id?: string
  job_role_name?: string
  created_at: string
  completed_at?: string
  overall_score?: number
  report_id?: string
  scheduled_at?: string
  funding_source?: 'SELF_SERVICE' | 'INSTITUTION'
}

export interface StartInterviewPayload {
  job_role_id: string
  config_id?: string
}

// ---------------------------------------------------------------------------
// Types matching the actual backend API (server/app/schemas/interviews.py)
// ---------------------------------------------------------------------------

export type AttemptStatus =
  | 'CREATED'
  | 'READY'
  | 'IN_PROGRESS'
  | 'COMPLETED'
  | 'PAUSED'
  | 'FAILED'
  | 'EXPIRED'
  | 'CANCELLED'

export type ReportStatus = 'PENDING' | 'GENERATING' | 'READY' | 'FAILED'

/** Matches server AttemptResponse (Phase 7). */
export interface AttemptDetail {
  id: string
  student_profile_id: string
  interview_assignment_id: string | null
  student_job_target_id: string | null
  interview_configuration_id: string
  funding_source: string
  attempt_number: number
  attempt_status: AttemptStatus
  started_at: string | null
  first_question_delivered_at: string | null
  completed_at: string | null
  failure_category: string | null
  plan_generated_at: string | null
  created_at: string
  report_status: ReportStatus | null
}

/** Matches server InterviewStartResponse (Phase 7). */
export interface CreateAttemptResponse {
  attempt_id: string
  attempt_status: AttemptStatus
  current_section: string
  current_sequence: number
  plan_sections: string[]
  created_at: string
}

/** Matches server InterviewStartRequest (Phase 7). */
export interface CreateAttemptPayload {
  interview_assignment_id?: string
  student_job_target_id?: string
  configuration_scope?: string
  training_session_id?: string
}

export interface InterviewEvent {
  id: string
  type: string
  created_at: string
}

export interface Checkpoint {
  id: string
  section_index: number
}

export function useAttempts(): UseQueryResult<InterviewAttempt[], Error> {
  return useQuery({
    queryKey: ['attempts'],
    queryFn: () => api.get<InterviewAttempt[]>('/interviews/').then((r) => r.data),
  })
}

export function useAttempt(id: string): UseQueryResult<InterviewAttempt, Error> {
  return useQuery({
    queryKey: ['attempts', id],
    queryFn: () => api.get<InterviewAttempt>(`/interviews/${id}`).then((r) => r.data),
    enabled: !!id,
  })
}

export function useStartInterview(): UseMutationResult<InterviewAttempt, Error, StartInterviewPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: StartInterviewPayload) =>
      api.post<InterviewAttempt>('/interviews/start', data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['attempts'] })
      qc.invalidateQueries({ queryKey: ['wallet'] })
      toast.success('Interview started')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not start interview'),
  })
}

export function useInterviews(): UseQueryResult<InterviewAttempt[], Error> {
  return useQuery({
    queryKey: ['interviews'],
    queryFn: () => api.get<InterviewAttempt[]>('/interviews').then((r) => r.data),
  })
}

export function useInterview(id: string): UseQueryResult<InterviewAttempt, Error> {
  return useQuery({
    queryKey: ['interviews', id],
    queryFn: () => api.get<InterviewAttempt>(`/interviews/${id}`).then((r) => r.data),
    enabled: !!id,
  })
}

export function useInterviewEvents(attemptId: string): UseQueryResult<InterviewEvent[], Error> {
  return useQuery({
    queryKey: ['interviews', attemptId, 'events'],
    queryFn: () =>
      api.get<InterviewEvent[]>(`/interviews/${attemptId}/events`).then((r) => r.data),
    enabled: !!attemptId,
  })
}

export function useCheckpoint(): UseMutationResult<Checkpoint, Error, { attemptId: string; sectionIndex: number }> {
  return useMutation({
    mutationFn: ({ attemptId, sectionIndex }: { attemptId: string; sectionIndex: number }) =>
      api
        .post<Checkpoint>(`/interviews/${attemptId}/checkpoint`, { sectionIndex })
        .then((r) => r.data),
  })
}

// ---------------------------------------------------------------------------
// Hooks using the correct API types (server/app/schemas/interviews.py)
// ---------------------------------------------------------------------------

/** List all interview attempts for the current student. GET /interviews/ */
export function useInterviewList(): UseQueryResult<AttemptDetail[], Error> {
  return useQuery({
    queryKey: ['interview-list'],
    queryFn: () => api.get<AttemptDetail[]>('/interviews/').then((r) => r.data),
  })
}

/** Fetch a single interview attempt. GET /interviews/{id} */
export function useAttemptDetail(id: string): UseQueryResult<AttemptDetail, Error> {
  return useQuery({
    queryKey: ['interview-list', id],
    queryFn: () => api.get<AttemptDetail>(`/interviews/${id}`).then((r) => r.data),
    enabled: !!id,
  })
}

/** Create a new interview attempt. POST /interviews/start */
export function useCreateInterview(): UseMutationResult<
  CreateAttemptResponse,
  Error,
  CreateAttemptPayload
> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: CreateAttemptPayload) =>
      api
        .post<CreateAttemptResponse>('/interviews/start', data)
        .then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['interview-list'] })
      qc.invalidateQueries({ queryKey: ['wallet'] })
      toast.success('Interview created')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not create interview'),
  })
}
