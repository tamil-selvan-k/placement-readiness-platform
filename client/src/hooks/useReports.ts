import { useMutation, useQuery } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
import api from '../lib/api'

interface Report {
  id: string
  status: string
}

interface Evaluation {
  id: string
  type: string
  score: number
}

interface Recommendation {
  id: string
  title: string
  url: string
}

export function useReport(id: string): UseQueryResult<Report, Error> {
  return useQuery({
    queryKey: ['reports', id],
    queryFn: () => api.get<Report>(`/reports/${id}`).then((r) => r.data),
    enabled: !!id,
  })
}

export function useEvaluations(reportId: string): UseQueryResult<Evaluation[], Error> {
  return useQuery({
    queryKey: ['reports', reportId, 'evaluations'],
    queryFn: () =>
      api.get<Evaluation[]>(`/reports/${reportId}/evaluations`).then((r) => r.data),
    enabled: !!reportId,
  })
}

export function useRecommendations(reportId: string): UseQueryResult<Recommendation[], Error> {
  return useQuery({
    queryKey: ['reports', reportId, 'recommendations'],
    queryFn: () =>
      api.get<Recommendation[]>(`/reports/${reportId}/recommendations`).then((r) => r.data),
    enabled: !!reportId,
  })
}

export function useConsentReport(): UseMutationResult<void, Error, { reportId: string }> {
  return useMutation({
    mutationFn: ({ reportId }: { reportId: string }) =>
      api.post(`/reports/${reportId}/consent`).then(() => undefined),
  })
}

export function useRevokeConsent(): UseMutationResult<void, Error, { reportId: string }> {
  return useMutation({
    mutationFn: ({ reportId }: { reportId: string }) =>
      api.delete(`/reports/${reportId}/consent`).then(() => undefined),
  })
}
