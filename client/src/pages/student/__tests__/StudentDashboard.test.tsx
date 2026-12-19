import { render, screen } from '@testing-library/react'
import { vi, describe, it, expect, beforeEach } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

// Mock all hooks used by StudentDashboard
vi.mock('../../../hooks/useProfile', () => ({
  useProfile: () => ({
    data: { id: 'u1', email: 'test@example.com', display_name: 'Test User', role: 'STUDENT', resume_file_id: 'f1' },
    isLoading: false,
  }),
}))

vi.mock('../../../hooks/useCredits', () => ({
  useWallet: () => ({
    data: { balance: 42, currency: 'CREDITS' },
    isLoading: false,
  }),
}))

vi.mock('../../../hooks/useInterviews', () => ({
  useAttempts: () => ({
    data: [],
    isLoading: false,
  }),
}))

vi.mock('../../../hooks/useJobTarget', () => ({
  useJobTarget: () => ({
    data: { id: 'jt1', job_role_id: 'jr1', job_role_name: 'Software Engineer', created_at: '2026-01-01T00:00:00Z' },
    isLoading: false,
  }),
}))

vi.mock('../../../hooks/useReports', () => ({
  useReport: () => ({
    data: undefined,
    isLoading: false,
  }),
}))

import StudentDashboard from '../StudentDashboard'

function renderDashboard() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <StudentDashboard />
      </MemoryRouter>
    </QueryClientProvider>
  )
}

describe('StudentDashboard', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders credits balance from mocked useWallet hook', () => {
    renderDashboard()
    expect(screen.getByTestId('credits-balance')).toHaveTextContent('42')
  })

  it('renders job target name', () => {
    renderDashboard()
    expect(screen.getByText('Software Engineer')).toBeInTheDocument()
  })

  it('renders profile completion percentage', () => {
    renderDashboard()
    // display_name ✓, resume_file_id ✓, job target ✓ → 100%
    expect(screen.getByText('100%')).toBeInTheDocument()
  })

  it('renders Start Self-Service Interview button', () => {
    renderDashboard()
    expect(screen.getByRole('link', { name: /start self-service interview/i })).toBeInTheDocument()
  })

  it('renders empty state for interview history when no attempts', () => {
    renderDashboard()
    expect(screen.getByText('No completed interviews yet.')).toBeInTheDocument()
  })

  it('renders quick action strip with four actions', () => {
    renderDashboard()
    expect(screen.getByRole('link', { name: /start interview/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /upload resume/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /view reports/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /recommendations/i })).toBeInTheDocument()
  })

  it('renders upcoming interviews empty state with schedule CTA', () => {
    renderDashboard()
    expect(screen.getByText('No upcoming interviews')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /schedule one now/i })).toBeInTheDocument()
  })

  it('renders profile score ring (hero) and job target readiness level', () => {
    renderDashboard()
    // Hero ring shows the numeric score (without %)
    expect(screen.getByText('100')).toBeInTheDocument()
    // With 0 completed interviews, readiness level is Beginner
    expect(screen.getByText('Beginner')).toBeInTheDocument()
  })
})
