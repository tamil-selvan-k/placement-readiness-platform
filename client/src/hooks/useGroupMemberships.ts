import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
import api from '../lib/api'

export interface GroupMembership {
  id: string
  group_name: string
  session_name: string
  institution_name: string
  access_starts_at: string
  access_ends_at: string
  status: 'ACTIVE' | 'INACTIVE' | 'EXPIRED'
}

export function useGroupMemberships(): UseQueryResult<GroupMembership[], Error> {
  return useQuery({
    queryKey: ['group-memberships'],
    // TODO: wire to real API once GET /users/me/memberships is implemented
    queryFn: () => api.get<GroupMembership[]>('/users/me/memberships').then((r) => r.data),
  })
}

export function useRedeemGroupKey(): UseMutationResult<GroupMembership, Error, { key: string; idempotency_key?: string }> {
  const qc = useQueryClient()
  return useMutation({
    // TODO: wire to real API once POST /group-keys/redeem is implemented
    mutationFn: (data: { key: string; idempotency_key?: string }) =>
      api.post<GroupMembership>('/group-keys/redeem', data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['group-memberships'] })
    },
  })
}
