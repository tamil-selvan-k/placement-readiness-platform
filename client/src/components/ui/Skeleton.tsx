/** Skeleton loading primitives — all use animate-pulse + dark mode. */

export function Skeleton({ className = '' }: { className?: string }) {
  return (
    <div className={`animate-pulse rounded-md bg-gray-200 dark:bg-gray-700 ${className}`} />
  )
}

export function SkeletonText({
  lines = 3,
  className = '',
}: {
  lines?: number
  className?: string
}) {
  return (
    <div className={`space-y-2 ${className}`}>
      {Array.from({ length: lines }).map((_, i) => (
        <Skeleton
          key={i}
          className={`h-4 ${i === lines - 1 && lines > 1 ? 'w-3/4' : 'w-full'}`}
        />
      ))}
    </div>
  )
}

export function SkeletonCard({ className = '' }: { className?: string }) {
  return (
    <div
      className={`animate-pulse rounded-2xl bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 p-6 ${className}`}
    >
      <Skeleton className="h-5 w-2/5 mb-3" />
      <SkeletonText lines={2} />
    </div>
  )
}

export function SkeletonTable({
  rows = 5,
  cols = 4,
}: {
  rows?: number
  cols?: number
}) {
  return (
    <div className="animate-pulse rounded-2xl bg-white dark:bg-gray-800 border border-blue-100 dark:border-gray-700 overflow-hidden">
      {/* header row */}
      <div className="flex gap-4 px-5 py-3 bg-blue-50/50 dark:bg-gray-700/60 border-b border-blue-100 dark:border-gray-700">
        {Array.from({ length: cols }).map((_, i) => (
          <Skeleton key={i} className="h-3 flex-1" />
        ))}
      </div>
      {/* data rows */}
      {Array.from({ length: rows }).map((_, r) => (
        <div
          key={r}
          className="flex gap-4 px-5 py-4 border-b border-blue-50 dark:border-gray-700 last:border-0"
        >
          {Array.from({ length: cols }).map((_, c) => (
            <Skeleton
              key={c}
              className={`h-4 flex-1 ${c === 0 ? 'max-w-[180px]' : ''}`}
            />
          ))}
        </div>
      ))}
    </div>
  )
}

export function SkeletonAvatar({ size = 'md' }: { size?: 'sm' | 'md' | 'lg' }) {
  const dim = size === 'sm' ? 'w-8 h-8' : size === 'lg' ? 'w-16 h-16' : 'w-12 h-12'
  return <Skeleton className={`${dim} rounded-full`} />
}

export function SkeletonBadge({ className = '' }: { className?: string }) {
  return <Skeleton className={`h-6 w-20 rounded-full ${className}`} />
}

export function SkeletonButton({ className = '' }: { className?: string }) {
  return <Skeleton className={`h-9 w-28 rounded-lg ${className}`} />
}

/** Full-page hero block skeleton — matches PageHero gradient variant height */
export function SkeletonHero() {
  return (
    <div className="animate-pulse rounded-2xl bg-blue-600/20 dark:bg-blue-900/30 px-8 py-10 mb-8">
      <Skeleton className="h-5 w-24 rounded-full mb-4 bg-white/30 dark:bg-white/10" />
      <Skeleton className="h-8 w-56 mb-2 bg-white/30 dark:bg-white/10" />
      <Skeleton className="h-4 w-72 bg-white/20 dark:bg-white/10" />
    </div>
  )
}

/** Stat card row (e.g. dashboard KPI tiles) */
export function SkeletonStatRow({ count = 3 }: { count?: number }) {
  return (
    <div className={`grid grid-cols-1 sm:grid-cols-${count} gap-4 mb-6`}>
      {Array.from({ length: count }).map((_, i) => (
        <div
          key={i}
          className="animate-pulse rounded-2xl bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 p-5"
        >
          <Skeleton className="h-3 w-24 mb-3" />
          <Skeleton className="h-8 w-16 mb-1" />
          <Skeleton className="h-3 w-32" />
        </div>
      ))}
    </div>
  )
}
