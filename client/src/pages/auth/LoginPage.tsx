import { useState } from 'react'
import { Navigate, useNavigate, Link } from 'react-router-dom'
import { Eye, EyeOff } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { useLogin } from '../../hooks/useAuth'
import { useAuthStore } from '../../stores/authStore'

function PlaceReadyLogo({ white = false }: { white?: boolean }) {
  return (
    <div className="flex items-center gap-2">
      <div className={`w-8 h-8 rounded-md flex items-center justify-center ${white ? 'bg-white' : 'bg-blue-600'}`}>
        <span className={`text-sm font-bold ${white ? 'text-blue-700' : 'text-white'}`}>P</span>
      </div>
      <span className={`font-bold text-lg ${white ? 'text-white' : 'text-gray-900'}`}>PlaceReady</span>
    </div>
  )
}

export default function LoginPage() {
  const navigate = useNavigate()
  const { mutate: login, isPending, error } = useLogin()
  const user = useAuthStore((s) => s.user)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPw, setShowPw] = useState(false)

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
        onSuccess: (loggedInUser) => {
          if (loggedInUser.role === 'STUDENT') navigate('/student/')
          else if (loggedInUser.role === 'TRAINER') navigate('/trainer/')
          else navigate('/admin/')
        },
      }
    )
  }

  const errorMessage =
    error instanceof Error ? error.message : error ? 'Login failed' : undefined

  return (
    <div className="min-h-screen flex">
      {/* Left panel */}
      <div className="hidden md:flex md:w-1/2 bg-blue-700 flex-col p-10">
        <PlaceReadyLogo white />
        <div className="flex-1 flex flex-col items-center justify-center gap-6">
          <div className="bg-white rounded-xl w-full max-w-sm h-56 flex items-center justify-center shadow-lg">
            <span className="text-gray-400 text-sm">HERO ILLUSTRATION</span>
          </div>
          <div className="text-center">
            <p className="text-white font-semibold text-lg">Get placement ready with AI interviews</p>
            <div className="mt-3 space-y-1.5">
              <div className="h-1.5 bg-blue-500 rounded w-48 mx-auto" />
              <div className="h-1.5 bg-blue-500 rounded w-36 mx-auto" />
            </div>
          </div>
        </div>
      </div>

      {/* Right panel */}
      <div className="flex-1 flex items-center justify-center bg-white px-8 py-12">
        <div className="w-full max-w-sm">
          {/* Avatar circle */}
          <div className="w-16 h-16 bg-gray-200 rounded-full mx-auto mb-6" />

          <h1 className="text-2xl font-bold text-gray-900 text-center mb-1">Welcome back</h1>
          <p className="text-sm text-gray-500 text-center mb-8">Sign in to continue</p>

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div>
              <label htmlFor="email" className="block text-sm font-medium text-gray-700 mb-1">
                Email / Institution ID
              </label>
              <input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@college.edu"
                required
                autoComplete="email"
                className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
              />
            </div>

            <div>
              <label htmlFor="password" className="block text-sm font-medium text-gray-700 mb-1">
                Password
              </label>
              <div className="relative">
                <input
                  id="password"
                  type={showPw ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  autoComplete="current-password"
                  className="w-full px-3 py-2 pr-10 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
                />
                <button
                  type="button"
                  onClick={() => setShowPw((p) => !p)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
                  aria-label={showPw ? 'Hide password' : 'Show password'}
                >
                  {showPw ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            <div className="flex items-center justify-between text-sm">
              <label className="flex items-center gap-2 text-gray-600 cursor-pointer">
                <input type="checkbox" className="rounded border-gray-300" />
                Remember me
              </label>
              <a href="#" className="text-blue-600 hover:underline">Forgot password?</a>
            </div>

            {errorMessage && (
              <p className="text-sm text-red-600" role="alert">
                {errorMessage}
              </p>
            )}

            <Button type="submit" loading={isPending} className="w-full">
              Sign in
            </Button>
          </form>

          <div className="flex items-center gap-3 my-4">
            <div className="flex-1 h-px bg-gray-200" />
            <span className="text-xs text-gray-400">or</span>
            <div className="flex-1 h-px bg-gray-200" />
          </div>

          <button
            type="button"
            className="w-full px-4 py-2 border border-blue-600 text-blue-600 text-sm font-medium rounded-md hover:bg-blue-50"
          >
            Continue with institution SSO
          </button>

          <p className="mt-6 text-xs text-gray-400 text-center">
            Need access?{' '}
            <span className="text-gray-500">Contact your institution admin</span>
          </p>

          <p className="mt-3 text-sm text-gray-500 text-center">
            Don&apos;t have an account?{' '}
            <Link to="/register" className="text-blue-600 hover:underline">
              Register
            </Link>
          </p>
        </div>
      </div>
    </div>
  )
}
