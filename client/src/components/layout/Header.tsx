import { useState, useEffect, useRef } from 'react'
import type { ReactNode } from 'react'
import { Moon, Sun, ChevronDown, LogOut, User, Menu } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useAuthStore } from '../../stores/authStore'
import { useLogout } from '../../hooks/useAuth'
import { useThemeStore } from '../../stores/themeStore'

interface HeaderProps {
  breadcrumbs?: ReactNode
  onMenuToggle?: () => void
}

export function Header({ breadcrumbs, onMenuToggle }: HeaderProps) {
  const user = useAuthStore((s) => s.user)
  const { mutate: logout } = useLogout()
  const navigate = useNavigate()
  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)
  const dark = useThemeStore((s) => s.dark)

  function profilePath(): string {
    if (user?.role === 'STUDENT') return '/student/profile'
    if (user?.role === 'TRAINER') return '/trainer/profile'
    return '/admin/profile'
  }

  useEffect(() => {
    if (!menuOpen) return
    function handleOutside(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false)
      }
    }
    document.addEventListener('mousedown', handleOutside)
    return () => document.removeEventListener('mousedown', handleOutside)
  }, [menuOpen])
  const toggle = useThemeStore((s) => s.toggle)

  return (
    <header className="h-16 bg-white dark:bg-gray-900 border-b border-gray-200 dark:border-gray-700 flex items-center justify-between px-4 sm:px-6 flex-shrink-0">
      <div className="flex items-center gap-3">
        {/* Hamburger — mobile only */}
        <button
          onClick={onMenuToggle}
          className="md:hidden p-2 rounded-md text-gray-500 hover:bg-gray-100 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
          aria-label="Open navigation"
        >
          <Menu size={20} />
        </button>
        <div>{breadcrumbs}</div>
      </div>
      <div className="flex items-center gap-3">
        <button
          onClick={toggle}
          className="p-2 rounded-md text-gray-500 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
          aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'}
        >
          {dark ? <Sun size={18} /> : <Moon size={18} />}
        </button>
        {user && (
          <div className="relative" ref={menuRef}>
            <button
              onClick={() => setMenuOpen((prev) => !prev)}
              className="flex items-center gap-2 px-2 sm:px-3 py-1.5 rounded-md hover:bg-gray-100 dark:hover:bg-gray-800 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
              aria-haspopup="menu"
              aria-expanded={menuOpen}
              aria-label="User menu"
            >
              <div
                className="w-8 h-8 rounded-full bg-blue-600 flex items-center justify-center text-white text-sm font-medium"
                aria-hidden="true"
              >
                {user.displayName.charAt(0).toUpperCase()}
              </div>
              <span className="hidden sm:block text-sm font-medium text-gray-700 dark:text-gray-200">{user.displayName}</span>
              <ChevronDown size={14} className="text-gray-500 dark:text-gray-400" />
            </button>
            {menuOpen && (
              <div
                className="absolute right-0 mt-1 w-48 bg-white dark:bg-gray-800 rounded-md shadow-lg border border-gray-200 dark:border-gray-700 py-1 z-20"
                role="menu"
              >
                <button
                  className="flex items-center gap-2 w-full px-4 py-2 text-sm text-gray-700 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-700"
                  role="menuitem"
                  onClick={() => { setMenuOpen(false); navigate(profilePath()) }}
                >
                  <User size={16} />
                  Profile
                </button>
                <button
                  className="flex items-center gap-2 w-full px-4 py-2 text-sm text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false)
                    logout()
                  }}
                >
                  <LogOut size={16} />
                  Sign out
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </header>
  )
}
