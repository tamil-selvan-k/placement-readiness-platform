import { render, screen, fireEvent } from '@testing-library/react'
import { vi, describe, it, expect, beforeEach } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

vi.mock('../../../hooks/useAdmin', () => ({
  useInstitutions: vi.fn(),
  useAllUsers: vi.fn(),
  useTransfers: vi.fn(),
  useCreditUsage: vi.fn(),
}))

import {
  useInstitutions,
  useAllUsers,
  useTransfers,
  useCreditUsage,
} from '../../../hooks/useAdmin'
import AdminDashboard from '../AdminDashboard'

const mockUseInstitutions = vi.mocked(useInstitutions)
const mockUseAllUsers = vi.mocked(useAllUsers)
const mockUseTransfers = vi.mocked(useTransfers)
const mockUseCreditUsage = vi.mocked(useCreditUsage)

type MR<T> = ReturnType<T extends (...args: unknown[]) => infer R ? () => R : never>

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  )
}

describe('AdminDashboard', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockUseInstitutions.mockReturnValue(
      { data: [], isLoading: false } as unknown as MR<typeof useInstitutions>
    )
    mockUseAllUsers.mockReturnValue(
      { data: [], isLoading: false } as unknown as MR<typeof useAllUsers>
    )
    mockUseTransfers.mockReturnValue(
      { data: [], isLoading: false } as unknown as MR<typeof useTransfers>
    )
    mockUseCreditUsage.mockReturnValue(
      { data: undefined, isLoading: false } as unknown as MR<typeof useCreditUsage>
    )
  })

  it('renders dashboard heading', () => {
    wrap(<AdminDashboard />)
    expect(screen.getByRole('heading', { name: /dashboard/i })).toBeInTheDocument()
  })

  it('renders Super Admin label', () => {
    wrap(<AdminDashboard />)
    expect(screen.getByText(/super admin/i)).toBeInTheDocument()
  })

  it('shows zero institution count when no institutions', () => {
    wrap(<AdminDashboard />)
    // Multiple "Institutions" labels exist; just confirm at least one is in the DOM
    expect(screen.getAllByText(/institutions/i, { selector: 'p' }).length).toBeGreaterThan(0)
    expect(screen.getAllByText('0').length).toBeGreaterThan(0)
  })

  it('shows institution count from data', () => {
    mockUseInstitutions.mockReturnValue(
      {
        data: [
          { id: '1', name: 'MIT', slug: 'mit', institution_type: 'UNIVERSITY', institution_status: 'ACTIVE', created_at: '2026-01-01T00:00:00Z' },
          { id: '2', name: 'Harvard', slug: 'harvard', institution_type: 'UNIVERSITY', institution_status: 'ACTIVE', created_at: '2026-01-01T00:00:00Z' },
        ],
        isLoading: false,
      } as unknown as MR<typeof useInstitutions>
    )
    wrap(<AdminDashboard />)
    expect(screen.getAllByText('2').length).toBeGreaterThan(0)
  })

  it('shows pending transfers count and review link', () => {
    mockUseTransfers.mockReturnValue(
      {
        data: [
          { id: 't1', from_membership_id: 'm1', target_institution_id: 'i1', reason: 'Moving', transfer_status: 'PENDING', created_at: '2026-01-01T00:00:00Z', decision_note: null, resulting_membership_id: null },
          { id: 't2', from_membership_id: 'm2', target_institution_id: 'i2', reason: 'Job', transfer_status: 'APPROVED', created_at: '2026-01-01T00:00:00Z', decision_note: null, resulting_membership_id: null },
        ],
        isLoading: false,
      } as unknown as MR<typeof useTransfers>
    )
    wrap(<AdminDashboard />)
    expect(screen.getAllByText('1').length).toBeGreaterThan(0)
    expect(screen.getByRole('link', { name: /review/i })).toBeInTheDocument()
  })

  it('shows — for credits debited when no institution selected', () => {
    mockUseCreditUsage.mockReturnValue(
      {
        data: {
          total_credits_granted: 500,
          total_credits_debited: 320,
          total_credits_refunded: 10,
          active_wallets: 50,
        },
        isLoading: false,
      } as unknown as MR<typeof useCreditUsage>
    )
    wrap(<AdminDashboard />)
    expect(screen.getByText('—')).toBeInTheDocument()
  })

  it('shows credits debited after selecting an institution', () => {
    mockUseInstitutions.mockReturnValue(
      {
        data: [{ id: 'i1', name: 'MIT', slug: 'mit', institution_type: 'UNIVERSITY', institution_status: 'ACTIVE', created_at: '2026-01-01T00:00:00Z' }],
        isLoading: false,
      } as unknown as MR<typeof useInstitutions>
    )
    mockUseCreditUsage.mockReturnValue(
      {
        data: {
          total_credits_granted: 500,
          total_credits_debited: 320,
          total_credits_refunded: 10,
          active_wallets: 50,
        },
        isLoading: false,
      } as unknown as MR<typeof useCreditUsage>
    )
    wrap(<AdminDashboard />)
    // CustomSelect is a button+listbox — click trigger to open, then mousedown the option
    fireEvent.click(screen.getByRole('combobox'))
    fireEvent.mouseDown(screen.getByRole('option', { name: 'MIT' }))
    expect(screen.getByText('320')).toBeInTheDocument()
  })

  it('shows skeleton while institutions are loading', () => {
    mockUseInstitutions.mockReturnValue(
      { data: undefined, isLoading: true } as unknown as MR<typeof useInstitutions>
    )
    wrap(<AdminDashboard />)
    // skeleton renders instead of heading during loading
    expect(screen.queryByRole('heading', { name: /dashboard/i })).not.toBeInTheDocument()
    expect(document.querySelector('.animate-pulse')).toBeInTheDocument()
  })

  it('shows empty state when no institutions in list', () => {
    mockUseInstitutions.mockReturnValue(
      { data: [], isLoading: false } as unknown as MR<typeof useInstitutions>
    )
    wrap(<AdminDashboard />)
    expect(screen.getByText(/no institutions yet/i)).toBeInTheDocument()
  })

  it('shows institution names in list', () => {
    mockUseInstitutions.mockReturnValue(
      {
        data: [
          { id: '1', name: 'Stanford University', slug: 'stanford', institution_type: 'UNIVERSITY', institution_status: 'ACTIVE', created_at: '2026-01-01T00:00:00Z' },
        ],
        isLoading: false,
      } as unknown as MR<typeof useInstitutions>
    )
    wrap(<AdminDashboard />)
    // appears in the institution table row; dropdown options only render when open
    expect(screen.getAllByText('Stanford University')).toHaveLength(1)
    expect(screen.getByText('ACTIVE')).toBeInTheDocument()
  })

  it('renders quick navigation links', () => {
    wrap(<AdminDashboard />)
    expect(screen.getAllByRole('link', { name: /trainers/i }).length).toBeGreaterThan(0)
    expect(screen.getAllByRole('link', { name: /rubrics/i }).length).toBeGreaterThan(0)
    expect(screen.getAllByRole('link', { name: /analytics/i }).length).toBeGreaterThan(0)
  })
})
