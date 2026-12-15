import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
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
    // TODO: wire to real API once GET /interviews/attempts is implemented
    queryFn: () => api.get<InterviewAttempt[]>('/interviews/attempts').then((r) => r.data),
  })
}

export function useAttempt(id: string): UseQueryResult<InterviewAttempt, Error> {
  return useQuery({
    queryKey: ['attempts', id],
    queryFn: () => api.get<InterviewAttempt>(`/interviews/attempts/${id}`).then((r) => r.data),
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
    },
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
