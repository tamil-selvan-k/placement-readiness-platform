import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
import { toast } from 'sonner'
import api from '../lib/api'

// ─── Institutions ─────────────────────────────────────────────────────────────

export interface Institution {
  id: string
  name: string
  slug: string
  institution_type: string | null
  institution_status: string
  created_at: string
}

export interface CreateInstitutionPayload {
  name: string
  slug: string
  institution_type?: string
}

export interface UpdateInstitutionPayload {
  name?: string
  institution_status?: string
  institution_type?: string | null
}

export function useInstitutions(): UseQueryResult<Institution[], Error> {
  return useQuery({
    queryKey: ['institutions'],
    queryFn: () => api.get<Institution[]>('/institutions').then((r) => r.data),
  })
}

export function useInstitution(id: string): UseQueryResult<Institution, Error> {
  return useQuery({
    queryKey: ['institutions', id],
    queryFn: () => api.get<Institution>(`/institutions/${id}`).then((r) => r.data),
    enabled: !!id,
  })
}

export function useCreateInstitution(): UseMutationResult<
  Institution,
  Error,
  CreateInstitutionPayload
> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) => api.post<Institution>('/institutions', data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['institutions'] })
      toast.success('Institution created')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not create institution'),
  })
}

export function useUpdateInstitution(
  id: string
): UseMutationResult<Institution, Error, UpdateInstitutionPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) =>
      api.patch<Institution>(`/institutions/${id}`, data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['institutions'] })
      qc.invalidateQueries({ queryKey: ['institutions', id] })
      toast.success('Institution updated')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not update institution'),
  })
}

// ─── Users / Trainers ─────────────────────────────────────────────────────────

export interface AdminUser {
  id: string
  email: string
  display_name: string
  account_status: string
  roles: string[]
  created_at: string
}

export interface UpdateUserStatusPayload {
  account_status: string
}

export function useAllUsers(role?: string): UseQueryResult<AdminUser[], Error> {
  return useQuery({
    queryKey: ['admin-users', role ?? 'all'],
    // Server GET /users has no role filter param — filter client-side
    queryFn: () =>
      api.get<AdminUser[]>('/users').then((r) =>
        role ? r.data.filter((u) => (u.roles ?? []).includes(role)) : r.data
      ),
  })
}

export function useAdminUser(id: string): UseQueryResult<AdminUser, Error> {
  return useQuery({
    queryKey: ['admin-users', 'detail', id],
    queryFn: () => api.get<AdminUser>(`/users/${id}`).then((r) => r.data),
    enabled: !!id,
  })
}

export function useUpdateUserStatus(
  id: string
): UseMutationResult<AdminUser, Error, UpdateUserStatusPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) =>
      api.patch<AdminUser>(`/users/${id}/status`, data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['admin-users'] })
      qc.invalidateQueries({ queryKey: ['admin-users', 'detail', id] })
      toast.success('User status updated')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not update user'),
  })
}

// ─── Transfers ────────────────────────────────────────────────────────────────

export interface Transfer {
  id: string
  from_membership_id: string
  target_institution_id: string
  reason: string
  transfer_status: string
  created_at: string
  decision_note: string | null
  resulting_membership_id: string | null
}

export interface ReviewTransferPayload {
  transfer_status: 'APPROVED' | 'REJECTED'
  decision_note?: string
}

export function useTransfers(): UseQueryResult<Transfer[], Error> {
  return useQuery({
    queryKey: ['transfers'],
    queryFn: () => api.get<Transfer[]>('/transfers').then((r) => r.data),
  })
}

export function useReviewTransfer(
  id: string
): UseMutationResult<Transfer, Error, ReviewTransferPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) =>
      api.patch<Transfer>(`/transfers/${id}`, data).then((r) => r.data),
    onSuccess: (_, variables) => {
      qc.invalidateQueries({ queryKey: ['transfers'] })
      toast.success(variables.transfer_status === 'APPROVED' ? 'Transfer approved' : 'Transfer rejected')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not review transfer'),
  })
}

// ─── Trainer scope grants ─────────────────────────────────────────────────────

export interface ScopeGrant {
  id: string
  trainer_profile_id: string
  scope_type: string
  institution_id: string | null
  training_session_id: string | null
  student_group_id: string | null
  scope_role: string
  grant_status: string
  created_at: string
}

export interface CreateScopeGrantPayload {
  scope_type: string
  institution_id?: string
  training_session_id?: string
  student_group_id?: string
  scope_role: string
  staff_number?: string
}

export function useTrainerScopes(userId: string): UseQueryResult<ScopeGrant[], Error> {
  return useQuery({
    queryKey: ['trainers', userId, 'scopes'],
    queryFn: () =>
      api.get<ScopeGrant[]>(`/trainers/${userId}/scopes`).then((r) => r.data),
    enabled: !!userId,
  })
}

export function useGrantScope(
  userId: string
): UseMutationResult<ScopeGrant, Error, CreateScopeGrantPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) =>
      api.post<ScopeGrant>(`/trainers/${userId}/scopes`, data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['trainers', userId, 'scopes'] })
      toast.success('Scope granted')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not grant scope'),
  })
}

export function useRevokeScope(userId: string): UseMutationResult<void, Error, string> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (scopeId) =>
      api.delete(`/trainers/${userId}/scopes/${scopeId}`).then(() => undefined),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['trainers', userId, 'scopes'] })
      toast.success('Scope revoked')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not revoke scope'),
  })
}

// ─── Interview configurations ─────────────────────────────────────────────────

export interface InterviewConfig {
  id: string
  name: string
  scope_type: string
  institution_id: string | null
  training_session_id: string | null
  configuration_status: string
  revision_number: number
  default_duration_minutes: number
  difficulty_level: string
  technical_enabled: boolean
  communication_enabled: boolean
  coding_enabled: boolean
  system_design_enabled: boolean
  behavioural_enabled: boolean
  core_concepts_enabled: boolean
  created_at: string
}

export interface ResolvedConfig {
  effective_scope: string
  configuration_id: string
  name: string
  default_duration_minutes: number
  difficulty_level: string
  technical_enabled: boolean
  communication_enabled: boolean
  coding_enabled: boolean
  system_design_enabled: boolean
  behavioural_enabled: boolean
  core_concepts_enabled: boolean
  max_followups_per_question: number
  max_followups_per_section: number
  technical_weight: number
  communication_weight: number
  behavioural_in_overall: boolean
  scoring_formula_version: string
}

export interface CreateInterviewConfigPayload {
  name: string
  scope_type: string
  institution_id?: string
  training_session_id?: string
  default_duration_minutes?: number
  difficulty_level?: string
  technical_enabled?: boolean
  communication_enabled?: boolean
  coding_enabled?: boolean
  system_design_enabled?: boolean
  behavioural_enabled?: boolean
  core_concepts_enabled?: boolean
  max_followups_per_question?: number
  max_followups_per_section?: number
}

export function useResolvedConfig(
  scopeType: string,
  institutionId?: string
): UseQueryResult<ResolvedConfig, Error> {
  return useQuery({
    queryKey: ['interview-configurations', 'resolve', scopeType, institutionId],
    queryFn: () =>
      api
        .get<ResolvedConfig>('/interview-configurations/resolve', {
          params: { scope_type: scopeType, institution_id: institutionId },
        })
        .then((r) => r.data),
  })
}

export function useCreateInterviewConfig(): UseMutationResult<
  InterviewConfig,
  Error,
  CreateInterviewConfigPayload
> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) =>
      api.post<InterviewConfig>('/interview-configurations', data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['interview-configurations'] })
      toast.success('Config created')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not create config'),
  })
}

// ─── Question banks ───────────────────────────────────────────────────────────

export interface QuestionBank {
  id: string
  name: string
  description: string | null
  job_role_id: string | null
  scope_type: string
  institution_id: string | null
  bank_status: string
  bank_key: string
  version_number: number
  created_at: string
  updated_at: string
  published_at: string | null
}

export interface CreateQuestionBankPayload {
  name: string
  description?: string
  scope_type?: string
  institution_id?: string
}

export function useQuestionBanks(): UseQueryResult<QuestionBank[], Error> {
  return useQuery({
    queryKey: ['question-banks'],
    queryFn: () => api.get<QuestionBank[]>('/question-banks').then((r) => r.data),
  })
}

export function useQuestionBank(id: string): UseQueryResult<QuestionBank, Error> {
  return useQuery({
    queryKey: ['question-banks', id],
    queryFn: () => api.get<QuestionBank>(`/question-banks/${id}`).then((r) => r.data),
    enabled: !!id,
  })
}

export function useCreateQuestionBank(): UseMutationResult<
  QuestionBank,
  Error,
  CreateQuestionBankPayload
> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) =>
      api.post<QuestionBank>('/question-banks', data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['question-banks'] })
      toast.success('Question bank created')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not create question bank'),
  })
}

export function usePublishQuestionBank(): UseMutationResult<QuestionBank, Error, string> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id) =>
      api.patch<QuestionBank>(`/question-banks/${id}/publish`).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['question-banks'] })
      toast.success('Question bank published')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not publish question bank'),
  })
}

export function useArchiveQuestionBank(): UseMutationResult<QuestionBank, Error, string> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id) =>
      api.patch<QuestionBank>(`/question-banks/${id}/archive`).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['question-banks'] })
      toast.success('Question bank archived')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not archive question bank'),
  })
}

// ─── Questions ────────────────────────────────────────────────────────────────

export interface Question {
  id: string
  question_key: string
  question_status: string
  version_number: number
  question_type: string
  question_text: string
  difficulty_level: string
  created_at: string
}

export interface CreateQuestionPayload {
  question_key: string
  question_type: string
  question_text: string
  difficulty_level: string
}

export function useQuestions(): UseQueryResult<Question[], Error> {
  return useQuery({
    queryKey: ['questions'],
    queryFn: () => api.get<Question[]>('/questions').then((r) => r.data),
  })
}

export function useCreateQuestion(): UseMutationResult<
  Question,
  Error,
  CreateQuestionPayload
> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) => api.post<Question>('/questions', data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['questions'] })
      toast.success('Question created')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not create question'),
  })
}

// ─── Evaluation rubrics ───────────────────────────────────────────────────────

export interface RubricDimensionInput {
  dimension_code: string
  name: string
  max_score: number
  weight: number
  evaluation_criteria: string
}

export interface Rubric {
  id: string
  name: string
  job_role_id: string | null
  institution_id: string | null
  rubric_status: string
  revision_number: number
  evaluation_logic_version: string
  dimensions: RubricDimensionInput[]
  created_at: string
  published_at: string | null
}

export interface CreateRubricPayload {
  name: string
  job_role_id?: string
  institution_id?: string
  dimensions: RubricDimensionInput[]
}

export function useRubrics(): UseQueryResult<Rubric[], Error> {
  return useQuery({
    queryKey: ['rubrics'],
    queryFn: () => api.get<Rubric[]>('/rubrics').then((r) => r.data),
  })
}

export function useRubric(id: string): UseQueryResult<Rubric, Error> {
  return useQuery({
    queryKey: ['rubrics', id],
    queryFn: () => api.get<Rubric>(`/rubrics/${id}`).then((r) => r.data),
    enabled: !!id,
  })
}

export function useCreateRubric(): UseMutationResult<Rubric, Error, CreateRubricPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) => api.post<Rubric>('/rubrics', data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['rubrics'] })
      toast.success('Rubric created')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not create rubric'),
  })
}

export function usePublishRubric(): UseMutationResult<Rubric, Error, string> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id) => api.patch<Rubric>(`/rubrics/${id}/publish`).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['rubrics'] })
      toast.success('Rubric published')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not publish rubric'),
  })
}

export function useArchiveRubric(): UseMutationResult<Rubric, Error, string> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id) => api.patch<Rubric>(`/rubrics/${id}/archive`).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['rubrics'] })
      toast.success('Rubric archived')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not archive rubric'),
  })
}

// ─── Credit policy ────────────────────────────────────────────────────────────

export interface CreditPolicy {
  id: string
  version_number: number
  initial_self_service_credits: number
  created_at: string
  created_by_user_id: string
  change_reason: string | null
}

export interface CreateCreditPolicyPayload {
  initial_self_service_credits: number
  change_reason?: string
}

export function useCreditPolicy(): UseQueryResult<CreditPolicy, Error> {
  return useQuery({
    queryKey: ['credit-policy'],
    queryFn: () => api.get<CreditPolicy>('/credits/policy').then((r) => r.data),
    retry: false,
  })
}

export function useCreateCreditPolicy(): UseMutationResult<
  CreditPolicy,
  Error,
  CreateCreditPolicyPayload
> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data) =>
      api.post<CreditPolicy>('/credits/policy', data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['credit-policy'] })
      toast.success('Credit policy saved')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not save credit policy'),
  })
}

// ─── Credit usage stats ───────────────────────────────────────────────────────

export interface UsageStats {
  total_credits_granted: number
  total_credits_debited: number
  total_credits_refunded: number
  active_wallets: number
}

export function useCreditUsage(institutionId?: string): UseQueryResult<UsageStats, Error> {
  return useQuery({
    queryKey: ['credit-usage', institutionId],
    queryFn: () =>
      api
        .get<UsageStats>('/credits/usage', { params: { institution_id: institutionId } })
        .then((r) => r.data),
    enabled: !!institutionId,
  })
}
