import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import type { LucideIcon } from 'lucide-react'
import { ChevronLeft, ChevronRight, X } from 'lucide-react'
import type { User } from '../../stores/authStore'

interface NavItem {
  label: string
  href: string
  icon: LucideIcon
  roles?: Array<User['role']>
}

interface SidebarProps {
  navItems: NavItem[]
  userRole?: User['role']
  mobileOpen?: boolean
  onMobileClose?: () => void
}

// Normalize trailing slashes for exact-match comparison (mirrors NavLink `end` behavior)
function normPath(p: string): string {
  return p.replace(/\/$/, '') || '/'
}

interface SliderNavProps {
  items: NavItem[]
  collapsed?: boolean
  onItemClick?: () => void
  showLabels: boolean
}

function SliderNav({ items, collapsed = false, onItemClick, showLabels }: SliderNavProps) {
  const location = useLocation()
  const ulRef = useRef<HTMLUListElement>(null)
  const itemRefs = useRef<(HTMLLIElement | null)[]>([])
  const [pill, setPill] = useState<{ top: number; height: number } | null>(null)

  useLayoutEffect(() => {
    const activeIdx = items.findIndex(
      (item) => normPath(location.pathname) === normPath(item.href)
    )
    const li = itemRefs.current[activeIdx]
    const ul = ulRef.current
    if (!li || !ul) {
      setPill(null)
      return
    }
    setPill({ top: li.offsetTop, height: li.offsetHeight })
  }, [location.pathname, items, collapsed])

  return (
    <nav className="flex-1 py-4" aria-label="Main navigation">
      <ul ref={ulRef} className="relative space-y-1 px-2">
        {/* Sliding active indicator */}
        {pill && (
          <div
            aria-hidden="true"
            className="absolute left-2 right-2 bg-blue-600 rounded-md z-0 pointer-events-none"
            style={{
              top: pill.top,
              height: pill.height,
              transition: 'top 0.5s cubic-bezier(0.16,1,0.3,1), height 0.35s cubic-bezier(0.16,1,0.3,1)',
              willChange: 'top',
            }}
          />
        )}

        {items.map((item, idx) => {
          const Icon = item.icon
          return (
            <li key={item.href} ref={(el) => { itemRefs.current[idx] = el }}>
              <NavLink
                to={item.href}
                end
                onClick={onItemClick}
                aria-label={!showLabels ? item.label : undefined}
                className={({ isActive }) =>
                  `relative z-10 flex items-center gap-3 px-3 py-2 rounded-md text-sm outline-none focus-visible:ring-2 focus-visible:ring-blue-400 focus-visible:ring-offset-1 focus-visible:ring-offset-gray-900 transition-colors ${
                    isActive
                      ? 'text-white'
                      : 'text-gray-300 hover:text-white hover:bg-white/5'
                  }`
                }
              >
                <Icon size={18} aria-hidden="true" />
                {showLabels && <span>{item.label}</span>}
              </NavLink>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}

export function Sidebar({ navItems, userRole, mobileOpen = false, onMobileClose }: SidebarProps) {
  const [collapsed, setCollapsed] = useState(false)

  const filteredItems = useMemo(
    () => navItems.filter((item) => !item.roles || (userRole && item.roles.includes(userRole))),
    [navItems, userRole]
  )

  return (
    <>
      {/* Mobile overlay drawer */}
      <aside
        className={`fixed inset-y-0 left-0 z-30 flex flex-col w-64 bg-gray-900 dark:bg-gray-950 text-white transition-transform duration-200 md:hidden ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
        aria-label="Sidebar navigation"
        aria-hidden={!mobileOpen}
      >
        <div className="flex items-center justify-between px-4 py-4 border-b border-gray-700 dark:border-gray-800">
          <div className="flex items-center gap-2">
            <img src="/logo.png" alt="PlaceReady logo" className="w-7 h-7 object-contain rounded-md" />
            <span className="font-bold text-sm text-white">PlaceReady</span>
          </div>
          <button
            onClick={onMobileClose}
            className="p-1 rounded hover:bg-gray-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400"
            aria-label="Close navigation"
          >
            <X size={16} />
          </button>
        </div>
        <SliderNav
          items={filteredItems}
          onItemClick={onMobileClose}
          showLabels={true}
        />
      </aside>

      {/* Desktop collapsible sidebar */}
      <aside
        className={`hidden md:flex flex-col bg-gray-900 dark:bg-gray-950 text-white transition-all duration-200 ${collapsed ? 'w-16' : 'w-64'} flex-shrink-0`}
        aria-label="Sidebar navigation"
      >
        <div className="flex items-center justify-between px-4 py-4 border-b border-gray-700 dark:border-gray-800">
          {!collapsed && (
            <div className="flex items-center gap-2">
              <img src="/logo.png" alt="PlaceReady logo" className="w-7 h-7 object-contain rounded-md" />
              <span className="font-bold text-sm text-white">PlaceReady</span>
            </div>
          )}
          {collapsed && (
            <img src="/logo.png" alt="PlaceReady logo" className="w-7 h-7 object-contain rounded-md mx-auto" />
          )}
          <button
            onClick={() => setCollapsed((prev) => !prev)}
            className="p-1 rounded hover:bg-gray-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400 ml-auto"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
          </button>
        </div>
        <SliderNav
          items={filteredItems}
          collapsed={collapsed}
          showLabels={!collapsed}
        />
      </aside>
    </>
  )
}
