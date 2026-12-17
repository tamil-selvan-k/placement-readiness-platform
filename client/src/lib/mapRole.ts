import type { User } from '../stores/authStore'

/**
 * Maps backend role strings to the client-side role enum.
 * Single source of truth — imported by both AuthInitializer and useAuth.
 */
export function mapRole(roles: string[]): User['role'] {
  if (roles.includes('SUPER_ADMIN')) return 'SUPER_ADMIN'
  if (roles.includes('TRAINER') || roles.includes('ADMIN')) return 'TRAINER'
  return 'STUDENT'
}
