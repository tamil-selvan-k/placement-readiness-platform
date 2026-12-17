import { Link } from 'react-router-dom'
import { FileQuestion } from 'lucide-react'
import { Button } from '../components/ui/Button'
import { useAuthStore } from '../stores/authStore'

export default function NotFoundPage() {
  const user = useAuthStore((s) => s.user)
  const homeHref = !user
    ? '/login'
    : user.role === 'STUDENT'
      ? '/student/'
      : user.role === 'TRAINER'
        ? '/trainer/'
        : '/admin/'

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50 dark:bg-gray-900 px-4">
      <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-2xl shadow-sm p-10 max-w-md w-full text-center">
        <div className="mx-auto mb-4 w-14 h-14 rounded-2xl bg-blue-50 dark:bg-blue-950/60 flex items-center justify-center">
          <FileQuestion className="w-7 h-7 text-blue-600 dark:text-blue-400" aria-hidden="true" />
        </div>
        <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 dark:text-blue-400 mb-1">
          404
        </p>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100 mb-2">
          Page not found
        </h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mb-6">
          The page you are looking for does not exist or has been moved.
        </p>
        <Link to={homeHref}>
          <Button size="md" className="rounded-full">
            {user ? 'Back to dashboard' : 'Go to sign in'}
          </Button>
        </Link>
      </div>
    </div>
  )
}
