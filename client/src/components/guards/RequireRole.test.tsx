import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { RequireRole } from './RequireRole'
import { useAuthStore } from '../../stores/authStore'
import type { User } from '../../stores/authStore'

function makeRouter(role: User['role'], allowedRoles: Array<User['role']>) {
  useAuthStore.setState({
    isAuthenticated: true,
    user: { id: '1', email: 'test@test.com', role, displayName: 'Test' },
    accessToken: 'token',
    isLoading: false,
  })
  return createMemoryRouter([
    {
      path: '/',
      element: (
        <RequireRole allowedRoles={allowedRoles}>
          <div>Role Content</div>
        </RequireRole>
      ),
    },
    { path: '/student/', element: <div>Student Dashboard</div> },
    { path: '/trainer/', element: <div>Trainer Dashboard</div> },
    { path: '/admin/', element: <div>Admin Dashboard</div> },
  ])
}

afterEach(() => {
  useAuthStore.setState({
    isAuthenticated: false,
    user: null,
    accessToken: null,
    isLoading: false,
  })
})

describe('RequireRole', () => {
  it('renders children when role matches', () => {
    render(<RouterProvider router={makeRouter('STUDENT', ['STUDENT'])} />)
    expect(screen.getByText('Role Content')).toBeInTheDocument()
  })

  it('redirects to role dashboard when role does not match', () => {
    render(<RouterProvider router={makeRouter('TRAINER', ['STUDENT'])} />)
    expect(screen.getByText('Trainer Dashboard')).toBeInTheDocument()
    expect(screen.queryByText('Role Content')).not.toBeInTheDocument()
  })

  it('renders when user has one of multiple allowed roles', () => {
    render(<RouterProvider router={makeRouter('TRAINER', ['STUDENT', 'TRAINER'])} />)
    expect(screen.getByText('Role Content')).toBeInTheDocument()
  })
})
