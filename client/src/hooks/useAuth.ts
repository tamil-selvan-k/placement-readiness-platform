import { useEffect } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
import api from '../lib/api'
import type { User } from '../stores/authStore'
import { useAuthStore } from '../stores/authStore'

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
  user: User
}

export function useLogin(): UseMutationResult<AuthResponse, Error, LoginPayload> {
  const setUser = useAuthStore((s) => s.setUser)
  const setAccessToken = useAuthStore((s) => s.setAccessToken)
  return useMutation({
    mutationFn: (data: LoginPayload) =>
      api.post<AuthResponse>('/auth/login', data).then((r) => r.data),
    onSuccess: (data) => {
      setAccessToken(data.access_token)
      setUser(data.user)
    },
  })
}

export function useRegister(): UseMutationResult<AuthResponse, Error, RegisterPayload> {
  const setUser = useAuthStore((s) => s.setUser)
  const setAccessToken = useAuthStore((s) => s.setAccessToken)
  return useMutation({
    mutationFn: (data: RegisterPayload) =>
      api.post<AuthResponse>('/auth/register', data).then((r) => r.data),
    onSuccess: (data) => {
      setAccessToken(data.access_token)
      setUser(data.user)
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
    queryFn: () => api.get<User>('/auth/me').then((r) => r.data),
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
