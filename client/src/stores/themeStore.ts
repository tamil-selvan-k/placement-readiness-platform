import { create } from 'zustand'

const STORAGE_KEY = 'pr-theme-dark'

function readDark(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'true'
  } catch {
    return false
  }
}

interface ThemeState {
  dark: boolean
  toggle: () => void
}

export const useThemeStore = create<ThemeState>((set, get) => ({
  dark: readDark(),
  toggle: () => {
    const next = !get().dark
    set({ dark: next })
    document.documentElement.classList.toggle('dark', next)
    try { localStorage.setItem(STORAGE_KEY, String(next)) } catch { /* ignore */ }
  },
}))

export function initTheme(): void {
  try {
    if (localStorage.getItem(STORAGE_KEY) === 'true') {
      document.documentElement.classList.add('dark')
    }
  } catch { /* ignore */ }
}
