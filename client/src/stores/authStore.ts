import { create } from 'zustand'

export interface User {
  id: string
  email: string
  role: 'STUDENT' | 'TRAINER' | 'SUPER_ADMIN'
  displayName: string
  institutionId?: string
}

interface AuthState {
  user: User | null
  accessToken: string | null
  isLoading: boolean
  isAuthenticated: boolean
  setUser: (user: User) => void
  setAccessToken: (token: string | null) => void
  setLoading: (loading: boolean) => void
  logout: () => void
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  accessToken: null,
  isLoading: true,
  isAuthenticated: false,
  setUser: (user) => set({ user, isAuthenticated: true }),
  setAccessToken: (token) => set({ accessToken: token }),
  setLoading: (loading) => set({ isLoading: loading }),
  logout: () => set({ user: null, accessToken: null, isAuthenticated: false, isLoading: false }),
}))
