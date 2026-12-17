import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'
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
      .catch(() => {
        // No valid session cookie — will redirect to login when a protected route is accessed
      })
      .finally(() => setLoading(false))
  }, [isAuthenticated, setUser, setLoading])

  return <>{children}</>
}
