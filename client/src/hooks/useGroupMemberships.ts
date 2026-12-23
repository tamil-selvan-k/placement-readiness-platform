import axios from 'axios'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
import { toast } from 'sonner'
import api from '../lib/api'

export interface GroupMembership {
  id: string
  group_name: string
  session_name: string
  institution_name: string
  access_starts_at: string | null
  access_ends_at: string | null
  status: 'PENDING' | 'ACTIVE' | 'ENDED' | 'REVOKED'
}

export interface KeyRedeemResponse {
  group_membership_id: string
  session_enrollment_id: string
  student_group_id: string
  training_session_id: string
  is_new_user: boolean
}

export function useGroupMemberships(): UseQueryResult<GroupMembership[], Error> {
  return useQuery({
    queryKey: ['group-memberships'],
    queryFn: () => api.get<GroupMembership[]>('/groups/me').then((r) => r.data),
  })
}

export function useRedeemGroupKey(): UseMutationResult<KeyRedeemResponse, Error, { key: string; idempotency_key?: string }> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: { key: string; idempotency_key?: string }) =>
      api
        .post<KeyRedeemResponse>('/keys/redeem', {
          key_value: data.key,
          idempotency_key: data.idempotency_key,
        })
        .then((r) => r.data)
        .catch((err: unknown) => {
          // Surface the server's error detail string instead of the generic
          // axios "Request failed with status code NNN" message.
          if (axios.isAxiosError(err)) {
            const detail = (err.response?.data as { detail?: string } | undefined)?.detail
            if (detail) throw new Error(detail)
          }
          throw err
        }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['group-memberships'] })
      toast.success('Group joined')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not join group'),
  })
}
