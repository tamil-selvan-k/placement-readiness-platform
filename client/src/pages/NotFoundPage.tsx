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
    <div className="min-h-screen flex items-center justify-center pr-panel px-4 relative overflow-hidden">
      {/* Decorative rings */}
      <div className="pr-pulse-ring pointer-events-none absolute -top-24 -right-24 w-96 h-96 rounded-full border border-white/10" />
      <div className="pr-pulse-ring pointer-events-none absolute -bottom-24 -left-24 w-80 h-80 rounded-full border border-white/10" style={{ animationDelay: '1.4s' }} />
      <div className="pr-shimmer pointer-events-none absolute inset-0" />

      <div className="relative z-10 pr-fade-in-up bg-white/10 backdrop-blur-md border border-white/20 rounded-2xl shadow-2xl p-10 max-w-md w-full text-center">
        <div className="mx-auto mb-4 w-16 h-16 rounded-2xl bg-white/20 flex items-center justify-center">
          <FileQuestion className="w-8 h-8 text-white" aria-hidden="true" />
        </div>
        <p className="text-xs font-semibold tracking-widest uppercase text-blue-200 mb-1" style={{ animationDelay: '0.1s' }}>
          404
        </p>
        <h1 className="pr-fade-in-up text-3xl font-bold text-white mb-2" style={{ animationDelay: '0.15s' }}>
          Page not found
        </h1>
        <p className="pr-fade-in-up text-sm text-blue-100/70 mb-8" style={{ animationDelay: '0.22s' }}>
          The page you are looking for does not exist or has been moved.
        </p>
        <div className="pr-fade-in-up" style={{ animationDelay: '0.3s' }}>
          <Link to={homeHref}>
            <Button size="md" className="rounded-full bg-white text-blue-700 hover:bg-blue-50 dark:hover:bg-blue-900/30 font-semibold shadow-lg">
              {user ? 'Back to dashboard' : 'Go to sign in'}
            </Button>
          </Link>
        </div>
      </div>
    </div>
  )
}
