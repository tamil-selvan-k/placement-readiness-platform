import { useState } from 'react'
import { Navigate, useNavigate, Link } from 'react-router-dom'
import { Button } from '../../components/ui/Button'
import { Input } from '../../components/ui/Input'
import { useLogin } from '../../hooks/useAuth'
import { useAuthStore } from '../../stores/authStore'

export default function LoginPage() {
  const navigate = useNavigate()
  const { mutate: login, isPending, error } = useLogin()
  const user = useAuthStore((s) => s.user)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  if (user) {
    const to =
      user.role === 'STUDENT' ? '/student/' : user.role === 'TRAINER' ? '/trainer/' : '/admin/'
    return <Navigate to={to} replace />
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    login(
      { email, password },
      {
        onSuccess: () => {
          const role = useAuthStore.getState().user?.role
          if (role === 'STUDENT') navigate('/student/')
          else if (role === 'TRAINER') navigate('/trainer/')
          else navigate('/admin/')
        },
      }
    )
  }

  const errorMessage =
    error instanceof Error ? error.message : error ? 'Login failed' : undefined

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50">
      <div className="bg-white p-8 rounded-lg shadow-md w-full max-w-md">
        <h1 className="text-2xl font-bold text-gray-900 mb-6">Sign in</h1>
        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          <Input
            label="Email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            autoComplete="email"
          />
          <Input
            label="Password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            autoComplete="current-password"
          />
          {errorMessage && (
            <p className="text-sm text-red-600" role="alert">
              {errorMessage}
            </p>
          )}
          <Button type="submit" loading={isPending} className="w-full">
            Sign in
          </Button>
        </form>
        <p className="mt-4 text-sm text-gray-600 text-center">
          Don&apos;t have an account?{' '}
          <Link to="/register" className="text-blue-600 hover:underline">
            Register
          </Link>
        </p>
      </div>
    </div>
  )
}
