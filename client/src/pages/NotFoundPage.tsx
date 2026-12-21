import { Link } from 'react-router-dom'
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
    <div className="min-h-screen flex flex-col items-center justify-center bg-blue-50 dark:bg-gray-950 px-4 relative overflow-hidden select-none">
      {/* Floating decorative blobs */}
      <div className="pointer-events-none absolute top-1/4 -left-20 w-72 h-72 rounded-full bg-blue-200/30 dark:bg-blue-900/20 blur-3xl pr-float" />
      <div
        className="pointer-events-none absolute bottom-1/4 -right-16 w-64 h-64 rounded-full bg-indigo-200/30 dark:bg-indigo-900/15 blur-3xl pr-float"
        style={{ animationDelay: '2s' }}
      />
      <div
        className="pointer-events-none absolute top-10 right-1/4 w-40 h-40 rounded-full bg-blue-100/40 dark:bg-blue-800/10 blur-2xl pr-float"
        style={{ animationDelay: '1s' }}
      />

      {/* Animated 404 typography */}
      <div className="pr-fade-in-up relative mb-2">
        <span
          className="text-[10rem] sm:text-[12rem] md:text-[14rem] font-black leading-none tracking-tighter text-transparent bg-clip-text"
          style={{
            backgroundImage:
              'linear-gradient(135deg, #2563eb 0%, #3b82f6 30%, #818cf8 60%, #2563eb 100%)',
            backgroundSize: '300% 300%',
            animation: 'pr-gradient-shift 6s ease infinite',
          }}
        >
          404
        </span>
        {/* Subtle reflection below */}
        <span
          aria-hidden="true"
          className="absolute -bottom-4 left-0 right-0 text-[10rem] sm:text-[12rem] md:text-[14rem] font-black leading-none tracking-tighter text-transparent bg-clip-text opacity-[0.07] scale-y-[-1] blur-[1px]"
          style={{
            backgroundImage:
              'linear-gradient(135deg, #2563eb 0%, #3b82f6 30%, #818cf8 60%, #2563eb 100%)',
            backgroundSize: '300% 300%',
            animation: 'pr-gradient-shift 6s ease infinite',
          }}
        >
          404
        </span>
      </div>

      {/* Divider line */}
      <div
        className="pr-fade-in-up w-16 h-1 rounded-full bg-gradient-to-r from-blue-500 to-indigo-500 mb-6"
        style={{ animationDelay: '0.1s' }}
      />

      {/* Copy */}
      <h1
        className="pr-fade-in-up text-xl sm:text-2xl font-bold text-gray-900 dark:text-white mb-2 text-center"
        style={{ animationDelay: '0.15s' }}
      >
        This page doesn't exist
      </h1>
      <p
        className="pr-fade-in-up text-sm sm:text-base text-gray-500 dark:text-gray-400 mb-8 text-center max-w-sm"
        style={{ animationDelay: '0.22s' }}
      >
        The link may be broken, or the page may have been removed.
        Let's get you back on track.
      </p>

      {/* CTA */}
      <div className="pr-fade-in-up flex flex-col sm:flex-row items-center gap-3" style={{ animationDelay: '0.3s' }}>
        <Link
          to={homeHref}
          className="inline-flex items-center gap-2 px-6 py-2.5 rounded-full bg-blue-600 text-white text-sm font-semibold shadow-lg shadow-blue-600/25 hover:bg-blue-700 hover:shadow-blue-700/30 transition-all duration-200"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 20 20"
            fill="currentColor"
            className="w-4 h-4"
            aria-hidden="true"
          >
            <path
              fillRule="evenodd"
              d="M9.293 2.293a1 1 0 0 1 1.414 0l7 7A1 1 0 0 1 17 10.414V17a1 1 0 0 1-1 1h-3a1 1 0 0 1-1-1v-3a1 1 0 0 0-1-1H9a1 1 0 0 0-1 1v3a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-6.586a1 1 0 0 1 .293-.707l7-7Z"
              clipRule="evenodd"
            />
          </svg>
          {user ? 'Back to dashboard' : 'Go to sign in'}
        </Link>
        <button
          type="button"
          onClick={() => window.history.back()}
          className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-full text-sm font-medium text-gray-600 dark:text-gray-300 bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 hover:bg-gray-50 dark:hover:bg-gray-700 shadow-sm transition-all duration-200"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 20 20"
            fill="currentColor"
            className="w-4 h-4"
            aria-hidden="true"
          >
            <path
              fillRule="evenodd"
              d="M17 10a.75.75 0 0 1-.75.75H5.612l4.158 3.96a.75.75 0 1 1-1.04 1.08l-5.5-5.25a.75.75 0 0 1 0-1.08l5.5-5.25a.75.75 0 1 1 1.04 1.08L5.612 9.25H16.25A.75.75 0 0 1 17 10Z"
              clipRule="evenodd"
            />
          </svg>
          Go back
        </button>
      </div>

      {/* Floating micro-shapes (decorative) */}
      <div className="pointer-events-none absolute bottom-12 left-1/4">
        <div
          className="w-3 h-3 rounded-full bg-blue-400/40 dark:bg-blue-500/20 pr-float"
          style={{ animationDelay: '0.5s' }}
        />
      </div>
      <div className="pointer-events-none absolute top-1/3 right-1/3">
        <div
          className="w-2 h-2 rounded-full bg-indigo-400/40 dark:bg-indigo-500/20 pr-float"
          style={{ animationDelay: '1.5s' }}
        />
      </div>
      <div className="pointer-events-none absolute top-1/2 left-1/3">
        <div
          className="w-4 h-4 rounded-sm rotate-45 bg-blue-300/20 dark:bg-blue-600/10 pr-float"
          style={{ animationDelay: '2.5s' }}
        />
      </div>
    </div>
  )
}
