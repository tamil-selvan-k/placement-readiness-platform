import { create } from 'zustand'

type WsStatus = 'disconnected' | 'connecting' | 'connected' | 'error'

interface WsState {
  status: WsStatus
  attemptId: string | null
  setStatus: (status: WsStatus) => void
  setAttemptId: (id: string | null) => void
}

export const useWsStore = create<WsState>((set) => ({
  status: 'disconnected',
  attemptId: null,
  setStatus: (status) => set({ status }),
  setAttemptId: (id) => set({ attemptId: id }),
}))
