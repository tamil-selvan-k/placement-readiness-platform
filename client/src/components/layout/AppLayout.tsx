import { useState } from 'react'
import { Outlet } from 'react-router-dom'
import {
  LayoutDashboard,
  User,
  FileText,
  CreditCard,
  BookOpen,
  Users,
  Calendar,
  Settings,
  Building2,
  HelpCircle,
  BarChart3,
  ArrowLeftRight,
  Paperclip,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Sidebar } from './Sidebar'
import { Header } from './Header'
import type { User as UserType } from '../../stores/authStore'
import { useAuthStore } from '../../stores/authStore'

interface NavItem {
  label: string
  href: string
  icon: LucideIcon
  roles?: Array<UserType['role']>
}

const navItems: NavItem[] = [
  { label: 'Dashboard', href: '/student/', icon: LayoutDashboard, roles: ['STUDENT'] },
  { label: 'Profile', href: '/student/profile', icon: User, roles: ['STUDENT'] },
  { label: 'Interviews', href: '/student/interviews', icon: BookOpen, roles: ['STUDENT'] },
  { label: 'Credits', href: '/student/credits', icon: CreditCard, roles: ['STUDENT'] },
  { label: 'Recommendations', href: '/student/recommendations', icon: HelpCircle, roles: ['STUDENT'] },
  { label: 'Files', href: '/student/files', icon: Paperclip, roles: ['STUDENT'] },

  { label: 'Dashboard', href: '/trainer/', icon: LayoutDashboard, roles: ['TRAINER'] },
  { label: 'Sessions', href: '/trainer/sessions', icon: Calendar, roles: ['TRAINER'] },
  { label: 'Students', href: '/trainer/students', icon: Users, roles: ['TRAINER'] },
  { label: 'Interviews', href: '/trainer/interviews', icon: BookOpen, roles: ['TRAINER'] },
  { label: 'Reports', href: '/trainer/reports', icon: FileText, roles: ['TRAINER'] },
  { label: 'Credits', href: '/trainer/credits', icon: CreditCard, roles: ['TRAINER'] },

  { label: 'Dashboard', href: '/admin/', icon: LayoutDashboard, roles: ['SUPER_ADMIN'] },
  { label: 'Institutions', href: '/admin/institutions', icon: Building2, roles: ['SUPER_ADMIN'] },
  { label: 'Trainers', href: '/admin/trainers', icon: Users, roles: ['SUPER_ADMIN'] },
  { label: 'Questions', href: '/admin/questions', icon: HelpCircle, roles: ['SUPER_ADMIN'] },
  { label: 'Rubrics', href: '/admin/rubrics', icon: FileText, roles: ['SUPER_ADMIN'] },
  { label: 'Configurations', href: '/admin/configurations', icon: Settings, roles: ['SUPER_ADMIN'] },
  { label: 'Transfers', href: '/admin/transfers', icon: ArrowLeftRight, roles: ['SUPER_ADMIN'] },
  { label: 'Analytics', href: '/admin/analytics', icon: BarChart3, roles: ['SUPER_ADMIN'] },
]

export function AppLayout() {
  const user = useAuthStore((s) => s.user)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  const filteredNav = navItems.filter(
    (item) => !item.roles || (user?.role && item.roles.includes(user.role))
  )

  return (
    <div className="flex h-screen overflow-hidden dark:bg-gray-950">
      {/* Skip navigation link — visible on focus for keyboard users (WCAG 2.4.1) */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:px-4 focus:py-2 focus:rounded-md focus:bg-blue-600 focus:text-white focus:font-semibold focus:shadow-lg focus:outline-none"
      >
        Skip to main content
      </a>

      {/* Mobile backdrop */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 bg-black/40 z-20 md:hidden"
          onClick={() => setMobileMenuOpen(false)}
          aria-hidden="true"
        />
      )}

      <Sidebar
        navItems={filteredNav}
        userRole={user?.role}
        mobileOpen={mobileMenuOpen}
        onMobileClose={() => setMobileMenuOpen(false)}
      />

      <div className="flex flex-col flex-1 overflow-hidden min-w-0">
        <Header onMenuToggle={() => setMobileMenuOpen((prev) => !prev)} />
        <main id="main-content" className="flex-1 overflow-y-auto bg-gray-50 dark:bg-gray-900">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
