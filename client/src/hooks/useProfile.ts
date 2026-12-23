import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
import { toast } from 'sonner'
import api from '../lib/api'

export interface ExperienceItem {
  title: string
  company: string
  duration: string
  description: string
}

export interface ResumeData {
  skills: string[]
  projects: string[]
  technologies: string[]
  experience: ExperienceItem[]
}

export interface UserProfile {
  id: string
  email: string
  display_name: string
  role: string
  account_status?: string
  institution_id?: string
  phone_number?: string
  created_at?: string
  resume_file_id?: string
  resume_extraction_status?: 'PENDING' | 'EXTRACTING' | 'EXTRACTED' | 'FAILED'
  resume_data?: ResumeData
}

export interface UpdateProfileData {
  display_name?: string
  phone_number?: string | null
}

export function useProfile(): UseQueryResult<UserProfile, Error> {
  return useQuery({
    queryKey: ['profile'],
    queryFn: () => api.get<UserProfile>('/users/me').then((r) => r.data),
  })
}

export interface StudentProfile {
  id: string
  user_id: string
  phone_number?: string | null
  profile_status: string
  resume_file_asset_id?: string | null
  resume_extraction_status?: string | null
  created_at: string
  updated_at: string
}

export function useStudentProfile(): UseQueryResult<StudentProfile, Error> {
  return useQuery({
    queryKey: ['student-profile'],
    queryFn: () =>
      api.get<StudentProfile>('/users/me/student-profile').then((r) => r.data),
  })
}

export function useUpdateProfile(): UseMutationResult<UserProfile, Error, UpdateProfileData> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: UpdateProfileData) =>
      api.patch<UserProfile>('/users/me', data).then((r) => r.data),
    onSuccess: (data) => {
      qc.setQueryData(['profile'], data)
      qc.invalidateQueries({ queryKey: ['profile'] })
      toast.success('Profile updated')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Update failed'),
  })
}

export function useUploadResume(): UseMutationResult<{ file_id: string; extraction_status: string }, Error, File> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData()
      form.append('file', file)
      return api
        .post<{ file_id: string; extraction_status: string }>('/files/upload', form, {
          headers: { 'Content-Type': 'multipart/form-data' },
        })
        .then((r) => r.data)
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['profile'] })
      toast.success('Resume uploaded')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Upload failed'),
  })
}
