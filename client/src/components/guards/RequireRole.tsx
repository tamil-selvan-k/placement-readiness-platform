import { Navigate } from 'react-router-dom'
import type { ReactNode } from 'react'
import type { User } from '../../stores/authStore'
import { useAuthStore } from '../../stores/authStore'

interface RequireRoleProps {
  allowedRoles: Array<User['role']>
  children: ReactNode
}

const roleDashboard: Record<User['role'], string> = {
  STUDENT: '/student/',
  TRAINER: '/trainer/',
  SUPER_ADMIN: '/admin/',
}

export function RequireRole({ allowedRoles, children }: RequireRoleProps) {
  const user = useAuthStore((s) => s.user)

  if (!user || !allowedRoles.includes(user.role)) {
    const redirect = user ? roleDashboard[user.role] : '/login'
    return <Navigate to={redirect} replace />
  }

  return <>{children}</>
}
