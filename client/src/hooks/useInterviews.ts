import { useMutation, useQuery } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
import api from '../lib/api'

interface Interview {
  id: string
  status: string
  createdAt: string
}

interface InterviewEvent {
  id: string
  type: string
  createdAt: string
}

interface Checkpoint {
  id: string
  sectionIndex: number
}

export function useInterviews(): UseQueryResult<Interview[], Error> {
  return useQuery({
    queryKey: ['interviews'],
    queryFn: () => api.get<Interview[]>('/interviews').then((r) => r.data),
  })
}

export function useInterview(id: string): UseQueryResult<Interview, Error> {
  return useQuery({
    queryKey: ['interviews', id],
    queryFn: () => api.get<Interview>(`/interviews/${id}`).then((r) => r.data),
    enabled: !!id,
  })
}

export function useStartInterview(): UseMutationResult<Interview, Error, { configId: string }> {
  return useMutation({
    mutationFn: (data: { configId: string }) =>
      api.post<Interview>('/interviews', data).then((r) => r.data),
  })
}

export function useNextQuestion(): UseMutationResult<unknown, Error, { attemptId: string }> {
  return useMutation({
    mutationFn: ({ attemptId }: { attemptId: string }) =>
      api.post(`/interviews/${attemptId}/next`).then((r) => r.data),
  })
}

export function useRespondToQuestion(): UseMutationResult<unknown, Error, { attemptId: string; response: string }> {
  return useMutation({
    mutationFn: ({ attemptId, response }: { attemptId: string; response: string }) =>
      api.post(`/interviews/${attemptId}/respond`, { response }).then((r) => r.data),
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
      api.post<Checkpoint>(`/interviews/${attemptId}/checkpoint`, { sectionIndex }).then((r) => r.data),
  })
}
