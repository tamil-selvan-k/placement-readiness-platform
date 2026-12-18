import type { ReactNode } from 'react'

interface PageHeroProps {
  title: string
  subtitle?: string
  badge?: string
  children?: ReactNode
  className?: string
}

/** Animated gradient hero banner — replicates the login page's left-panel design language. */
export function PageHero({ title, subtitle, badge, children, className = '' }: PageHeroProps) {
  return (
    <div
      className={`pr-panel relative overflow-hidden rounded-2xl px-8 py-10 mb-8 shadow-xl ${className}`}
    >
      {/* Decorative concentric rings */}
      <div
        className="pr-pulse-ring pointer-events-none absolute -top-16 -right-16 w-64 h-64 rounded-full border border-white/10"
        aria-hidden="true"
      />
      <div
        className="pr-pulse-ring pointer-events-none absolute -bottom-20 -left-20 w-72 h-72 rounded-full border border-blue-300/10"
        aria-hidden="true"
        style={{ animationDelay: '1s' }}
      />

      {/* Shimmer overlay */}
      <div className="pr-shimmer pointer-events-none absolute inset-0 rounded-2xl" aria-hidden="true" />

      {/* Content */}
      <div className="relative z-10">
        {badge && (
          <div
            className="pr-fade-in-up inline-flex items-center gap-2 bg-white/15 backdrop-blur-sm border border-white/20 rounded-full px-3 py-1 mb-4"
            style={{ animationDelay: '0.05s' }}
          >
            <span className="w-1.5 h-1.5 rounded-full bg-blue-300" />
            <span className="text-xs font-semibold tracking-widest uppercase text-white/90">{badge}</span>
          </div>
        )}
        <h1
          className="pr-fade-in-up text-3xl font-bold text-white mb-1"
          style={{ animationDelay: '0.1s' }}
        >
          {title}
        </h1>
        {subtitle && (
          <p
            className="pr-fade-in-up text-sm text-blue-200/80 mt-1"
            style={{ animationDelay: '0.18s' }}
          >
            {subtitle}
          </p>
        )}
        {children && (
          <div
            className="pr-fade-in-up mt-5"
            style={{ animationDelay: '0.26s' }}
          >
            {children}
          </div>
        )}
      </div>
    </div>
  )
}
