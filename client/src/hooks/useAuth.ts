import { useEffect } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
import { toast } from 'sonner'
import api from '../lib/api'
import { mapRole } from '../lib/mapRole'
import type { User } from '../stores/authStore'
import { useAuthStore } from '../stores/authStore'

interface UserMeResponse {
  id: string
  email: string
  display_name: string
  account_status: string
  roles: string[]
  institution_id?: string
}

function mapUser(r: UserMeResponse): User {
  return { id: r.id, email: r.email, role: mapRole(r.roles), displayName: r.display_name, institutionId: r.institution_id }
}

interface LoginPayload {
  email: string
  password: string
}

interface RegisterPayload {
  email: string
  password: string
  displayName: string
  groupKey?: string
}

export function useLogin(): UseMutationResult<User, Error, LoginPayload> {
  const setUser = useAuthStore((s) => s.setUser)
  return useMutation({
    mutationFn: async (data: LoginPayload) => {
      // VULN-04 fix: No longer storing access_token in JS memory.
      // The server sets it as an HTTP-only cookie; the browser sends it
      // automatically with withCredentials: true.
      await api.post('/auth/login', data)
      const { data: me } = await api.get<UserMeResponse>('/users/me')
      return mapUser(me)
    },
    onSuccess: (user) => {
      setUser(user)
      toast.success('Welcome back!')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Login failed'),
  })
}

export function useRegister(): UseMutationResult<User, Error, RegisterPayload> {
  const setUser = useAuthStore((s) => s.setUser)
  return useMutation({
    mutationFn: async (data: RegisterPayload) => {
      // VULN-04 fix: Same as useLogin — rely on HTTP-only cookie.
      await api.post('/auth/register', data)
      const { data: me } = await api.get<UserMeResponse>('/users/me')
      return mapUser(me)
    },
    onSuccess: (user) => {
      setUser(user)
      toast.success('Account created')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Registration failed'),
  })
}

export function useLogout(): UseMutationResult<void, Error, void> {
  const logout = useAuthStore((s) => s.logout)
  return useMutation({
    mutationFn: () => api.post('/auth/logout').then(() => undefined),
    onSuccess: () => {
      logout()
      toast.success('Logged out')
    },
    onError: () => logout(),
  })
}

export function useMe(): UseQueryResult<User, Error> {
  const setUser = useAuthStore((s) => s.setUser)
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated)
  const result = useQuery({
    queryKey: ['me'],
    queryFn: () => api.get<UserMeResponse>('/users/me').then((r) => mapUser(r.data)),
    enabled: isAuthenticated,
  })
  useEffect(() => {
    if (result.data) setUser(result.data)
  }, [result.data, setUser])
  return result
}

export function useUpdateMe(): UseMutationResult<User, Error, Partial<User>> {
  const setUser = useAuthStore((s) => s.setUser)
  return useMutation({
    mutationFn: (data: Partial<User>) =>
      api.patch<User>('/auth/me', data).then((r) => r.data),
    onSuccess: (data) => setUser(data),
  })
}
