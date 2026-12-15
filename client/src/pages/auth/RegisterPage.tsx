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
    <div className="min-h-screen flex items-center justify-center bg-gray-50">
      <div className="bg-white p-8 rounded-lg shadow-md w-full max-w-md">
        <h1 className="text-2xl font-bold text-gray-900 mb-6">Create account</h1>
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
  )
}
