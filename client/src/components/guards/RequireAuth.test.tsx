import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { RequireAuth } from './RequireAuth'
import { useAuthStore } from '../../stores/authStore'

function makeRouter(isAuthenticated: boolean) {
  useAuthStore.setState({
    isAuthenticated,
    user: isAuthenticated
      ? { id: '1', email: 'test@test.com', role: 'STUDENT', displayName: 'Test' }
      : null,
    accessToken: isAuthenticated ? 'token' : null,
    isLoading: false,
  })
  return createMemoryRouter([
    {
      path: '/',
      element: (
        <RequireAuth>
          <div>Protected Content</div>
        </RequireAuth>
      ),
    },
    { path: '/login', element: <div>Login Page</div> },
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

describe('RequireAuth', () => {
  it('redirects to /login when not authenticated', () => {
    render(<RouterProvider router={makeRouter(false)} />)
    expect(screen.getByText('Login Page')).toBeInTheDocument()
    expect(screen.queryByText('Protected Content')).not.toBeInTheDocument()
  })

  it('renders children when authenticated', () => {
    render(<RouterProvider router={makeRouter(true)} />)
    expect(screen.getByText('Protected Content')).toBeInTheDocument()
    expect(screen.queryByText('Login Page')).not.toBeInTheDocument()
  })
})
