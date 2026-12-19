import { create } from 'zustand'

export type SessionState =
  | 'IDLE'
  | 'CONNECTING'
  | 'READY'
  | 'IN_PROGRESS'
  | 'COMPLETED'
  | 'PAUSED'
  | 'FAILED'
  | 'EXPIRED'
  | 'CANCELLED'

export type ConnectionStatus = 'disconnected' | 'connecting' | 'connected' | 'error'

/** Matches the QUESTION_DELIVER server→client WS message shape (server/app/schemas/ws.py). */
export interface CurrentQuestion {
  question_id: string
  text: string
  section: string
  question_type: string
  time_limit_seconds: number | null
}

interface InterviewStoreState {
  currentAttemptId: string | null
  sessionState: SessionState
  currentQuestion: CurrentQuestion | null
  currentSection: string
  timeRemaining: number
  connectionStatus: ConnectionStatus
}

interface InterviewStoreActions {
  setAttemptId: (id: string | null) => void
  setQuestion: (question: CurrentQuestion | null) => void
  setTimer: (seconds: number) => void
  setSessionState: (state: SessionState) => void
  setSection: (section: string) => void
  setConnectionStatus: (status: ConnectionStatus) => void
  resetSession: () => void
}

type InterviewStore = InterviewStoreState & InterviewStoreActions

const initialState: InterviewStoreState = {
  currentAttemptId: null,
  sessionState: 'IDLE',
  currentQuestion: null,
  currentSection: 'INTRODUCTION',
  timeRemaining: 0,
  connectionStatus: 'disconnected',
}

export const useInterviewStore = create<InterviewStore>((set) => ({
  ...initialState,
  setAttemptId: (id) => set({ currentAttemptId: id }),
  setQuestion: (question) => set({ currentQuestion: question }),
  setTimer: (seconds) => set({ timeRemaining: seconds }),
  setSessionState: (state) => set({ sessionState: state }),
  setSection: (section) => set({ currentSection: section }),
  setConnectionStatus: (status) => set({ connectionStatus: status }),
  resetSession: () => set(initialState),
}))
