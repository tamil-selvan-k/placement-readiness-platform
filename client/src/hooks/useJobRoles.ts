import { useQuery } from '@tanstack/react-query'
import type { UseQueryResult } from '@tanstack/react-query'
import api from '../lib/api'

export interface JobRole {
  id: string
  name: string
  display_name?: string
  description?: string
  seniority_level?: string
  is_active?: boolean
}

export function useJobRoles(): UseQueryResult<JobRole[], Error> {
  return useQuery({
    queryKey: ['job-roles'],
    queryFn: () =>
      api.get<(JobRole & { display_name: string })[]>('/job-roles').then((r) =>
        r.data.map((role) => ({ ...role, name: role.display_name ?? role.name }))
      ),
  })
}
