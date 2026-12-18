import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { LayoutDashboard, User } from 'lucide-react'
import { Sidebar } from '../Sidebar'

const NAV_ITEMS = [
  { label: 'Dashboard', href: '/student/', icon: LayoutDashboard, roles: ['STUDENT' as const] },
  { label: 'Profile', href: '/student/profile', icon: User, roles: ['STUDENT' as const] },
]

function renderSidebarAt(initialPath: string) {
  const router = createMemoryRouter(
    [
      {
        path: '*',
        element: (
          <div style={{ display: 'flex' }}>
            <Sidebar navItems={NAV_ITEMS} userRole="STUDENT" />
            <div>content</div>
          </div>
        ),
      },
    ],
    { initialEntries: [initialPath] }
  )
  return render(<RouterProvider router={router} />)
}

describe('Sidebar active state', () => {
  it('highlights Dashboard when on /student/', () => {
    renderSidebarAt('/student/')
    const links = screen.getAllByRole('link', { name: 'Dashboard' })
    // Desktop NavLink should have active class (bg-blue-600)
    expect(links.some((l) => l.className.includes('bg-blue-600'))).toBe(true)
  })

  it('does NOT highlight Dashboard when on /student/profile', () => {
    renderSidebarAt('/student/profile')
    // Dashboard links should NOT have active class
    const dashboardLinks = screen.getAllByRole('link', { name: 'Dashboard' })
    dashboardLinks.forEach((link) => {
      expect(link.className).not.toContain('bg-blue-600')
    })
    // Profile link should be active
    const profileLinks = screen.getAllByRole('link', { name: 'Profile' })
    expect(profileLinks.some((l) => l.className.includes('bg-blue-600'))).toBe(true)
  })

  it('highlights Profile when on /student/profile and not Dashboard', () => {
    renderSidebarAt('/student/profile')
    const profileLinks = screen.getAllByRole('link', { name: 'Profile' })
    expect(profileLinks.some((l) => l.className.includes('bg-blue-600'))).toBe(true)
  })
})
