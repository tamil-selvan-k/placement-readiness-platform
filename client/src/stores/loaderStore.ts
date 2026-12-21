import { create } from 'zustand'
import { useEffect, useRef } from 'react'

interface LoaderState {
  _count: number
  isLoading: boolean
  show: () => void
  hide: () => void
}

export const useLoaderStore = create<LoaderState>((set) => ({
  _count: 0,
  isLoading: false,
  show: () => set((s) => { const c = s._count + 1; return { _count: c, isLoading: c > 0 } }),
  hide: () => set((s) => { const c = Math.max(0, s._count - 1); return { _count: c, isLoading: c > 0 } }),
}))

/** Returns show/hide actions for the global waveform loader */
export const useLoader = () => {
  const show = useLoaderStore((s) => s.show)
  const hide = useLoaderStore((s) => s.hide)
  return { show, hide }
}

// Delay before the waveform appears — prevents flash on fast/cached loads
const SHOW_DELAY_MS = 350

/**
 * Syncs a boolean loading flag (e.g. from React Query) to the global waveform loader.
 * Ref-counted so multiple callers on the same page don't clobber each other.
 */
export const useSyncLoader = (isLoading: boolean) => {
  const show = useLoaderStore((s) => s.show)
  const hide = useLoaderStore((s) => s.hide)
  const activeRef = useRef(false)

  useEffect(() => {
    if (!isLoading) {
      if (activeRef.current) {
        hide()
        activeRef.current = false
      }
      return
    }
    const t = setTimeout(() => {
      show()
      activeRef.current = true
    }, SHOW_DELAY_MS)
    return () => {
      clearTimeout(t)
      if (activeRef.current) {
        hide()
        activeRef.current = false
      }
    }
  }, [isLoading])
}
