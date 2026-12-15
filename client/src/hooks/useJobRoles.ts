import { useQuery } from '@tanstack/react-query'
import type { UseQueryResult } from '@tanstack/react-query'
import api from '../lib/api'

export interface JobRole {
  id: string
  name: string
  description?: string
}

export function useJobRoles(): UseQueryResult<JobRole[], Error> {
  return useQuery({
    queryKey: ['job-roles'],
    queryFn: () => api.get<JobRole[]>('/job-roles').then((r) => r.data),
  })
}
