import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'
import axios from 'axios'
import api from '../lib/api'
import { mapRole } from '../lib/mapRole'
import { useAuthStore } from '../stores/authStore'

interface UserMeResponse {
  id: string
  email: string
  display_name: string
  account_status: string
  roles: string[]
  institution_id?: string
}

/** Re-hydrates auth state from the HTTP-only cookie on page load. */
export function AuthInitializer({ children }: { children: ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated)
  const setUser = useAuthStore((s) => s.setUser)
  const setLoading = useAuthStore((s) => s.setLoading)
  const attempted = useRef(false)

  useEffect(() => {
    if (isAuthenticated || attempted.current) return
    attempted.current = true
    setLoading(true)

    const tryFetch = (retryOnNetworkError: boolean): Promise<void> =>
      api
        .get<UserMeResponse>('/users/me')
        .then(({ data }) => {
          const role = mapRole(data.roles)
          setUser({
            id: data.id,
            email: data.email,
            role,
            displayName: data.display_name,
            institutionId: data.institution_id,
          })
        })
        .catch((err: unknown) => {
          if (axios.isAxiosError(err) && !err.response && retryOnNetworkError) {
            // No response — network error or timeout. Retry once after 2 s.
            return new Promise<void>((resolve) => {
              setTimeout(() => resolve(tryFetch(false)), 2000)
            })
          }
          // 401/403 or second failure — no valid session cookie.
          // The user will be redirected to login when a protected route is accessed.
        })

    tryFetch(true).finally(() => setLoading(false))
  }, [isAuthenticated, setUser, setLoading])

  return <>{children}</>
}
