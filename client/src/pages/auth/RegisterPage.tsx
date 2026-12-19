import { useState } from 'react'
import { useNavigate, useParams, Link } from 'react-router-dom'
import { Button } from '../../components/ui/Button'
import { Input } from '../../components/ui/Input'
import { useRegister } from '../../hooks/useAuth'

export default function RegisterPage() {
  const navigate = useNavigate()
  const { groupKey } = useParams<{ groupKey?: string }>()
  const { mutate: register, isPending, error } = useRegister()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [displayName, setDisplayName] = useState('')

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    register(
      { email, password, displayName, groupKey },
      { onSuccess: () => navigate('/student/') }
    )
  }

  const errorMessage =
    error instanceof Error ? error.message : error ? 'Registration failed' : undefined

  return (
    <div className="min-h-screen flex">
      {/* Left panel */}
      <div className="hidden md:flex md:w-1/2 bg-blue-700 flex-col p-10">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 bg-white rounded-md flex items-center justify-center">
            <span className="text-blue-700 text-sm font-bold">P</span>
          </div>
          <span className="font-bold text-white text-lg">PlaceReady</span>
        </div>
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
          <h1 className="text-2xl font-bold text-gray-900 mb-1">Create your account</h1>
          <p className="text-sm text-gray-500 mb-6">Join thousands of students getting placement ready</p>

          {groupKey && (
            <p className="text-sm text-blue-600 mb-4">
              Registering with group key: <strong>{groupKey}</strong>
            </p>
          )}

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <Input
              label="Display Name"
              type="text"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              required
              autoComplete="name"
            />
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
              autoComplete="new-password"
            />
            {errorMessage && (
              <p className="text-sm text-red-600" role="alert">
                {errorMessage}
              </p>
            )}
            <Button type="submit" loading={isPending} className="w-full">
              Create account
            </Button>
          </form>

          <p className="mt-4 text-sm text-gray-600 text-center">
            Already have an account?{' '}
            <Link to="/login" className="text-blue-600 hover:underline">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  )
}
