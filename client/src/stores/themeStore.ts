import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface ThemeState {
  dark: boolean
  toggle: () => void
}

export const useThemeStore = create<ThemeState>()(
  persist(
    (set, get) => ({
      dark: false,
      toggle: () => {
        const next = !get().dark
        set({ dark: next })
        document.documentElement.classList.toggle('dark', next)
      },
    }),
    { name: 'pr-theme' }
  )
)

export function initTheme(): void {
  const stored = localStorage.getItem('pr-theme')
  if (stored) {
    try {
      const parsed = JSON.parse(stored) as { state?: { dark?: boolean } }
      if (parsed.state?.dark) document.documentElement.classList.add('dark')
    } catch {
      // ignore malformed storage
    }
  }
}
