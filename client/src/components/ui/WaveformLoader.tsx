import { useLoaderStore } from '../../stores/loaderStore'

/** Staggered animation delays for the 7 waveform bars */
const BAR_DELAYS = [0, 0.1, 0.2, 0.3, 0.15, 0.25, 0.05]

/**
 * Global waveform loading indicator.
 * Renders a compact animated waveform (7 bars, brand blue) absolutely centred in
 * the viewport. Visibility is driven by the loaderStore — render it once at the
 * root and it will appear/disappear automatically.
 */
export function WaveformLoader() {
  const isLoading = useLoaderStore((s) => s.isLoading)

  if (!isLoading) return null

  return (
    <div
      className="fixed top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 z-50 pointer-events-none"
      aria-hidden="true"
      role="presentation"
    >
      <div
        className="flex items-end gap-[5px]"
        style={{ height: '48px' }}
      >
        {BAR_DELAYS.map((delay, i) => (
          <div
            key={i}
            style={{
              width: '6px',
              height: '32px',
              backgroundColor: '#2563eb',
              borderRadius: '2px',
              animation: 'waveBar 0.8s ease-in-out infinite',
              animationDelay: `${delay}s`,
              transformOrigin: 'center',
            }}
          />
        ))}
      </div>
    </div>
  )
}
