import { render, screen } from '@testing-library/react'
import { vi, describe, it, expect, beforeEach } from 'vitest'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

vi.mock('../../../hooks/useReports', () => ({
  useReport: (_id: string) => ({
    data: {
      id: 'report-1',
      attempt_id: 'attempt-1',
      status: 'READY',
      overall_score: 78,
      technical_score: 80,
      communication_score: 65,
      strengths: ['Strong data structures knowledge', 'Clear problem decomposition'],
      areas_for_improvement: ['System design depth', 'Time complexity analysis'],
      knowledge_gaps: ['Distributed systems', 'Kubernetes'],
      consent_list: [],
      created_at: '2026-12-01T10:00:00Z',
    },
    isLoading: false,
  }),
  useEvaluations: () => ({
    data: [
      {
        id: 'ev1',
        name: 'Problem Solving',
        dimension_code: 'PROBLEM_SOLVING',
        score: 80,
        max_score: 100,
        weight: 0.4,
        rationale: 'Demonstrated systematic approach.',
        evidence: ['Correctly identified edge cases.'],
      },
    ],
    isLoading: false,
  }),
  useRecommendations: () => ({
    data: [],
    isLoading: false,
  }),
  useGrantConsent: () => ({ mutate: vi.fn(), isPending: false }),
  useRevokeConsent: () => ({ mutate: vi.fn(), isPending: false }),
}))

import ReportPage from '../ReportPage'

function renderReportPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={['/student/reports/report-1']}>
        <Routes>
          <Route path="/student/reports/:id" element={<ReportPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  )
}

describe('ReportPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders overall score from mocked useReport hook', () => {
    renderReportPage()
    expect(screen.getByTestId('overall-score')).toHaveTextContent('78')
  })

  it('renders strengths list', () => {
    renderReportPage()
    expect(screen.getByText('Strong data structures knowledge')).toBeInTheDocument()
  })

  it('renders areas for improvement', () => {
    renderReportPage()
    expect(screen.getByText('System design depth')).toBeInTheDocument()
  })

  it('renders knowledge gap chips', () => {
    renderReportPage()
    expect(screen.getByText('Distributed systems')).toBeInTheDocument()
    expect(screen.getByText('Kubernetes')).toBeInTheDocument()
  })

  it('renders score breakdown bars', () => {
    renderReportPage()
    expect(screen.getByText('Technical')).toBeInTheDocument()
    expect(screen.getByText('Communication')).toBeInTheDocument()
  })

  it('renders dimension accordion', () => {
    renderReportPage()
    expect(screen.getByText('Problem Solving')).toBeInTheDocument()
  })
})
