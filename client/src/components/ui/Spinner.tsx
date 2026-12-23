interface SpinnerProps {
  size?: 'sm' | 'md' | 'lg'
  color?: string
}

const BAR_DELAYS = [0, 0.1, 0.2, 0.3, 0.15, 0.25, 0.05]

const sizeMap = {
  sm: { barW: 2, barH: 10, gap: 2, containerH: 14 },
  md: { barW: 3, barH: 14, gap: 2, containerH: 20 },
  lg: { barW: 4, barH: 20, gap: 3, containerH: 28 },
}

export function Spinner({ size = 'md', color = '#2563eb' }: SpinnerProps) {
  const { barW, barH, gap, containerH } = sizeMap[size]
  const barColor = color === 'text-blue-600' || color === 'text-current' ? '#2563eb' : color

  return (
    <div
      role="status"
      aria-label="Loading"
      className="inline-flex items-end"
      style={{ height: containerH, gap }}
    >
      {BAR_DELAYS.map((delay, i) => (
        <div
          key={i}
          style={{
            width: barW,
            height: barH,
            backgroundColor: barColor,
            borderRadius: 2,
            animation: 'waveBar 0.8s ease-in-out infinite',
            animationDelay: `${delay}s`,
            transformOrigin: 'center',
          }}
        />
      ))}
    </div>
  )
}
