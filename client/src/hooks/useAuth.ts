import { useEffect } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
import api from '../lib/api'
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
  const role = r.roles.includes('SUPER_ADMIN')
    ? 'SUPER_ADMIN'
    : r.roles.includes('TRAINER') || r.roles.includes('ADMIN')
    ? 'TRAINER'
    : 'STUDENT'
  return { id: r.id, email: r.email, role, displayName: r.display_name, institutionId: r.institution_id }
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

interface AuthResponse {
  access_token: string
}

export function useLogin(): UseMutationResult<User, Error, LoginPayload> {
  const setUser = useAuthStore((s) => s.setUser)
  const setAccessToken = useAuthStore((s) => s.setAccessToken)
  return useMutation({
    mutationFn: async (data: LoginPayload) => {
      const { data: auth } = await api.post<AuthResponse>('/auth/login', data)
      setAccessToken(auth.access_token)
      const { data: me } = await api.get<UserMeResponse>('/users/me')
      return mapUser(me)
    },
    onSuccess: (user) => {
      setUser(user)
    },
  })
}

export function useRegister(): UseMutationResult<User, Error, RegisterPayload> {
  const setUser = useAuthStore((s) => s.setUser)
  const setAccessToken = useAuthStore((s) => s.setAccessToken)
  return useMutation({
    mutationFn: async (data: RegisterPayload) => {
      const { data: auth } = await api.post<AuthResponse>('/auth/register', data)
      setAccessToken(auth.access_token)
      const { data: me } = await api.get<UserMeResponse>('/users/me')
      return mapUser(me)
    },
    onSuccess: (user) => {
      setUser(user)
    },
  })
}

export function useLogout(): UseMutationResult<void, Error, void> {
  const logout = useAuthStore((s) => s.logout)
  return useMutation({
    mutationFn: () => api.post('/auth/logout').then(() => undefined),
    onSuccess: () => logout(),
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
