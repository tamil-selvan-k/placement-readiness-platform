import { render, screen, act } from '@testing-library/react'
import { vi, describe, it, expect, beforeEach, afterEach } from 'vitest'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

// Use vi.hoisted so variables are available in the vi.mock factory (which is hoisted)
const { mockOn, mockConnect, mockDisconnect, mockSend } = vi.hoisted(() => ({
  mockOn: vi.fn(),
  mockConnect: vi.fn(),
  mockDisconnect: vi.fn(),
  mockSend: vi.fn(),
}))

vi.mock('../../../lib/wsClient', () => ({
  interviewWsClient: {
    connect: mockConnect,
    disconnect: mockDisconnect,
    send: mockSend,
    on: mockOn,
  },
}))

vi.mock('../../../stores/wsStore', () => ({
  useWsStore: (selector: (s: { status: string }) => string) =>
    selector({ status: 'connected' }),
}))

vi.mock('../../../stores/authStore', () => ({
  useAuthStore: (selector: (s: { accessToken: string | null }) => string | null) =>
    selector({ accessToken: 'test-token' }),
}))

import InterviewPage from '../InterviewPage'

function renderInterviewPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={['/student/interviews/attempt-123']}>
        <Routes>
          <Route path="/student/interviews/:id" element={<InterviewPage />} />
          <Route path="/student/reports/:id" element={<div>Report page</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  )
}

type Handler = (data: unknown) => void

describe('InterviewPage (Live Interview)', () => {
  const handlers: Record<string, Handler> = {}

  beforeEach(() => {
    vi.clearAllMocks()
    mockOn.mockImplementation((type: string, handler: Handler) => {
      handlers[type] = handler
      return () => { delete handlers[type] }
    })
  })

  afterEach(() => {
    vi.clearAllMocks()
  })

  it('connects to WebSocket on mount', () => {
    renderInterviewPage()
    expect(mockConnect).toHaveBeenCalledWith('attempt-123', 'test-token')
  })

  it('renders question text when QUESTION_DELIVER message is received', async () => {
    renderInterviewPage()

    await act(async () => {
      handlers['QUESTION_DELIVER']?.({
        question_id: 'q1',
        question_text: 'Tell me about your experience with React hooks.',
        section: 'TECHNICAL',
        question_type: 'TEXT',
      })
    })

    expect(
      screen.getByText('Tell me about your experience with React hooks.')
    ).toBeInTheDocument()
  })

  it('updates the overall timer display when TIMER_UPDATE message is received', async () => {
    renderInterviewPage()

    await act(async () => {
      handlers['TIMER_UPDATE']?.({ overall_remaining: 1800, section_remaining: 300 })
    })

    expect(screen.getByTestId('overall-timer')).toHaveTextContent('30:00')
    expect(screen.getByTestId('section-timer')).toHaveTextContent('05:00')
  })

  it('renders timer in mm:ss format for sub-minute values', async () => {
    renderInterviewPage()

    await act(async () => {
      handlers['TIMER_UPDATE']?.({ overall_remaining: 45, section_remaining: 90 })
    })

    expect(screen.getByTestId('overall-timer')).toHaveTextContent('00:45')
    expect(screen.getByTestId('section-timer')).toHaveTextContent('01:30')
  })

  it('shows completion screen when INTERVIEW_COMPLETE message is received', async () => {
    renderInterviewPage()

    await act(async () => {
      handlers['INTERVIEW_COMPLETE']?.({})
    })

    expect(screen.getByText('Interview Complete')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /view report/i })).toBeInTheDocument()
  })

  it('sends QUESTION_DELIVERED_ACK when a question is delivered', async () => {
    renderInterviewPage()

    await act(async () => {
      handlers['QUESTION_DELIVER']?.({
        question_id: 'q-ack-test',
        question_text: 'What is a closure?',
        section: 'TECHNICAL',
        question_type: 'TEXT',
      })
    })

    expect(mockSend).toHaveBeenCalledWith('QUESTION_DELIVERED_ACK', {
      question_id: 'q-ack-test',
    })
  })
})
