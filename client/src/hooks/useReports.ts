import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
import api from '../lib/api'

export interface EvaluationDimension {
  id: string
  name: string
  dimension_code: string
  score: number
  max_score: number
  weight: number
  rationale?: string
  evidence?: string[]
}

export interface LearningResource {
  id: string
  title: string
  url: string
  resource_type?: string
}

export interface ReportRecommendation {
  id: string
  skill_area: string
  recommendation_text: string
  priority: 'HIGH' | 'MEDIUM' | 'LOW'
  status: 'PENDING' | 'ACCEPTED' | 'DISMISSED' | 'COMPLETED'
  resources: LearningResource[]
}

export interface CodingResult {
  problem_title: string
  submission_status: string
  test_cases_passed: number
  test_cases_total: number
}

export interface SpeechMetrics {
  wpm?: number
  filler_word_count?: number
  clarity_score?: number
  feedback_text?: string
}

export interface ReportConsent {
  id: string
  granted_to_trainer_id: string
  granted_at: string
}

export interface Report {
  id: string
  attempt_id: string
  status: 'PENDING' | 'IN_PROGRESS' | 'READY' | 'FAILED' | 'GENERATING'
  overall_score?: number
  technical_score?: number
  communication_score?: number
  behavioural_score?: number
  strengths?: string[]
  areas_for_improvement?: string[]
  knowledge_gaps?: string[]
  coding_result?: CodingResult
  speech_metrics?: SpeechMetrics
  consent_list?: ReportConsent[]
  created_at: string
}

// Raw shape returned by the server
interface RawReportResponse {
  id: string
  interview_attempt_id: string
  report_status: string
  report_payload?: {
    executive_summary?: string
    strengths?: string[]
    areas_for_improvement?: string[]
    knowledge_gaps?: string[]
    speech_feedback_summary?: string
    overall_weighted_score?: number
  } | null
  created_at: string
}

function transformReport(raw: RawReportResponse): Report {
  const payload = raw.report_payload ?? {}
  return {
    id: raw.id,
    attempt_id: raw.interview_attempt_id,
    status: raw.report_status as Report['status'],
    overall_score: payload.overall_weighted_score,
    strengths: payload.strengths,
    areas_for_improvement: payload.areas_for_improvement,
    knowledge_gaps: payload.knowledge_gaps,
    created_at: raw.created_at,
  }
}

export function useReport(id: string): UseQueryResult<Report, Error> {
  return useQuery({
    queryKey: ['reports', id],
    queryFn: () =>
      api.get<RawReportResponse>(`/reports/${id}`).then((r) => transformReport(r.data)),
    enabled: !!id,
    // Keep showing the previous data while re-fetching so the UI only updates
    // when the status actually changes (PENDING → READY), not on every poll tick.
    placeholderData: keepPreviousData,
    // Poll every 5 s while the report is still being generated.
    refetchInterval: (query) => {
      const status = query.state.data?.status
      return status === 'GENERATING' || status === 'PENDING' ? 5000 : false
    },
  })
}

export function useEvaluations(reportId: string): UseQueryResult<EvaluationDimension[], Error> {
  return useQuery({
    queryKey: ['reports', reportId, 'evaluations'],
    queryFn: () =>
      api.get<EvaluationDimension[]>(`/reports/${reportId}/evaluations`).then((r) => r.data),
    enabled: !!reportId,
  })
}

export function useRecommendations(reportId: string): UseQueryResult<ReportRecommendation[], Error> {
  return useQuery({
    queryKey: ['reports', reportId, 'recommendations'],
    queryFn: () =>
      api
        .get<ReportRecommendation[]>(`/reports/${reportId}/recommendations`)
        .then((r) => r.data),
    enabled: !!reportId,
  })
}

export function useGrantConsent(): UseMutationResult<ReportConsent, Error, { reportId: string }> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ reportId }: { reportId: string }) =>
      api.post<ReportConsent>(`/reports/${reportId}/consent`).then((r) => r.data),
    onSuccess: (_data, { reportId }) => {
      qc.invalidateQueries({ queryKey: ['reports', reportId] })
    },
  })
}

export function useRevokeConsent(): UseMutationResult<void, Error, { reportId: string; consentId: string }> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ reportId, consentId }: { reportId: string; consentId: string }) =>
      api.delete(`/reports/${reportId}/consent/${consentId}`).then(() => undefined),
    onSuccess: (_data, { reportId }) => {
      qc.invalidateQueries({ queryKey: ['reports', reportId] })
    },
  })
}

export function useUpdateRecommendation(): UseMutationResult<
  ReportRecommendation,
  Error,
  { reportId: string; recommendationId: string; status: ReportRecommendation['status'] }
> {
  const qc = useQueryClient()
  return useMutation({
    // TODO: wire to real API once PATCH /reports/:id/recommendations/:rid is implemented
    mutationFn: ({ reportId, recommendationId, status }) =>
      api
        .patch<ReportRecommendation>(
          `/reports/${reportId}/recommendations/${recommendationId}`,
          { status }
        )
        .then((r) => r.data),
    onSuccess: (_data, { reportId }) => {
      qc.invalidateQueries({ queryKey: ['reports', reportId, 'recommendations'] })
    },
  })
}
