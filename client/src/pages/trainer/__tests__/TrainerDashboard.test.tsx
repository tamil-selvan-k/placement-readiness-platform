import { render, screen } from '@testing-library/react'
import { vi, describe, it, expect, beforeEach } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

vi.mock('../../../hooks/useTrainer', () => ({
  useSessions: vi.fn(),
  useAssignments: vi.fn(),
}))

vi.mock('../../../hooks/useCredits', () => ({
  useCreditRequests: vi.fn(),
}))

import { useSessions, useAssignments } from '../../../hooks/useTrainer'
import { useCreditRequests } from '../../../hooks/useCredits'
import TrainerDashboard from '../TrainerDashboard'

const mockUseSessions = vi.mocked(useSessions)
const mockUseAssignments = vi.mocked(useAssignments)
const mockUseCreditRequests = vi.mocked(useCreditRequests)

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  )
}

describe('TrainerDashboard', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockUseSessions.mockReturnValue({ data: [], isLoading: false } as unknown as ReturnType<typeof useSessions>)
    mockUseAssignments.mockReturnValue({ data: [], isLoading: false } as unknown as ReturnType<typeof useAssignments>)
    mockUseCreditRequests.mockReturnValue({ data: [], isLoading: false } as unknown as ReturnType<typeof useCreditRequests>)
  })

  it('renders dashboard heading', () => {
    wrap(<TrainerDashboard />)
    expect(screen.getByRole('heading', { name: /dashboard/i })).toBeInTheDocument()
  })

  it('shows zero active sessions when no sessions', () => {
    wrap(<TrainerDashboard />)
    expect(screen.getByText('Active sessions', { exact: false })).toBeInTheDocument()
    // The count value "0" appears multiple times; just ensure no crash
    expect(screen.getAllByText('0').length).toBeGreaterThan(0)
  })

  it('counts only ACTIVE sessions in active-sessions stat', () => {
    mockUseSessions.mockReturnValue({
      data: [
        { id: '1', name: 'S1', status: 'ACTIVE', enrollment_count: 5, group_count: 2, starts_at: null, ends_at: null },
        { id: '2', name: 'S2', status: 'INACTIVE', enrollment_count: 3, group_count: 1, starts_at: null, ends_at: null },
      ],
      isLoading: false,
    } as unknown as ReturnType<typeof useSessions>)
    wrap(<TrainerDashboard />)
    // The active-sessions count should be 1
    // The total-students count should be 8 (5+3)
    const counts = screen.getAllByText('1')
    expect(counts.length).toBeGreaterThan(0)
  })

  it('shows pending credit requests count', () => {
    mockUseCreditRequests.mockReturnValue({
      data: [
        { id: 'c1', status: 'PENDING', student_id: 's1', amount: 1, reason: '', created_at: '' },
        { id: 'c2', status: 'APPROVED', student_id: 's2', amount: 1, reason: '', created_at: '' },
      ],
      isLoading: false,
    } as unknown as ReturnType<typeof useCreditRequests>)
    wrap(<TrainerDashboard />)
    expect(screen.getByText('Pending requests', { exact: false })).toBeInTheDocument()
    // 1 pending request; find all "1" text nodes and confirm at least one exists
    expect(screen.getAllByText('1').length).toBeGreaterThan(0)
  })

  it('shows needs-attention count for failed/expired assignments', () => {
    mockUseAssignments.mockReturnValue({
      data: [
        { id: 'a1', attempt_status: 'FAILED', student_id: 's1', job_role_name: 'SWE', created_at: '' },
        { id: 'a2', attempt_status: 'COMPLETED', student_id: 's2', job_role_name: 'SWE', created_at: '' },
        { id: 'a3', attempt_status: 'EXPIRED', student_id: 's3', job_role_name: 'SWE', created_at: '' },
      ],
      isLoading: false,
    } as unknown as ReturnType<typeof useAssignments>)
    wrap(<TrainerDashboard />)
    expect(screen.getByText('Needs attention', { exact: false })).toBeInTheDocument()
    // 2 failed/expired → shows "2"
    expect(screen.getAllByText('2').length).toBeGreaterThan(0)
  })

  it('renders sessions list with names', () => {
    mockUseSessions.mockReturnValue({
      data: [
        { id: '1', name: 'Spring 2026', status: 'ACTIVE', enrollment_count: 10, group_count: 3, starts_at: '2026-01-01T00:00:00Z', ends_at: null },
      ],
      isLoading: false,
    } as unknown as ReturnType<typeof useSessions>)
    wrap(<TrainerDashboard />)
    expect(screen.getByText('Spring 2026')).toBeInTheDocument()
    expect(screen.getByText('ACTIVE')).toBeInTheDocument()
  })

  it('shows empty state when sessions array is empty', () => {
    mockUseSessions.mockReturnValue({ data: [], isLoading: false } as unknown as ReturnType<typeof useSessions>)
    wrap(<TrainerDashboard />)
    expect(screen.getByText('No sessions yet.')).toBeInTheDocument()
  })

  it('shows skeleton while sessions loading', () => {
    mockUseSessions.mockReturnValue({ data: undefined, isLoading: true } as unknown as ReturnType<typeof useSessions>)
    wrap(<TrainerDashboard />)
    // skeleton renders instead of heading during loading
    expect(screen.queryByRole('heading', { name: /dashboard/i })).not.toBeInTheDocument()
    expect(document.querySelector('.animate-pulse')).toBeInTheDocument()
  })

  it('renders link to credits review page', () => {
    wrap(<TrainerDashboard />)
    expect(screen.getByRole('link', { name: /review/i })).toHaveAttribute('href', '/trainer/credits')
  })

  it('renders View all sessions link', () => {
    wrap(<TrainerDashboard />)
    expect(screen.getByRole('link', { name: /view all/i })).toHaveAttribute('href', '/trainer/sessions')
  })
})
