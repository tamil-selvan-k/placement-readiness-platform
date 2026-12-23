import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
import axios from 'axios'
import { toast } from 'sonner'
import api from '../lib/api'

export interface JobTarget {
  id: string
  job_role_id: string
  job_role_name: string
  jd_file_id?: string
  created_at: string
}

export interface CreateJobTargetPayload {
  job_role_id: string
  jd_file_id?: string
}

export function useJobTarget(): UseQueryResult<JobTarget | null, Error> {
  return useQuery({
    queryKey: ['job-target'],
    queryFn: async () => {
      try {
        const r = await api.get<JobTarget>('/job-targets/me')
        return r.data
      } catch (e) {
        if (axios.isAxiosError(e) && e.response?.status === 404) return null
        throw e
      }
    },
  })
}

export function useCreateJobTarget(): UseMutationResult<JobTarget, Error, CreateJobTargetPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: CreateJobTargetPayload) =>
      api.post<JobTarget>('/job-targets', data).then((r) => r.data),
    onSuccess: (data) => {
      qc.setQueryData(['job-target'], data)
      toast.success('Job target set')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not set job target'),
  })
}

export function useUploadJobDescription(): UseMutationResult<{ file_id: string }, Error, File> {
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData()
      form.append('file', file)
      return api
        .post<{ file_id: string }>('/files/upload', form, {
          headers: { 'Content-Type': 'multipart/form-data' },
        })
        .then((r) => r.data)
    },
    onSuccess: () => toast.success('JD uploaded'),
    onError: (error: Error) => toast.error(error.message ?? 'Upload failed'),
  })
}
