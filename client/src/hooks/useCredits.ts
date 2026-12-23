import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { UseMutationResult, UseQueryResult } from '@tanstack/react-query'
import { toast } from 'sonner'
import api from '../lib/api'

export interface Wallet {
  balance: number
  balance_credits: number
  currency?: string
}

export interface Transaction {
  id: string
  amount: number
  type: 'GRANT' | 'DEBIT' | 'REFUND' | 'REQUEST_APPROVED'
  description: string
  created_at: string
}

export interface TransactionsPage {
  items: Transaction[]
  total: number
  page: number
  page_size: number
}

export interface CreditRequest {
  id: string
  amount: number
  reason: string
  status: 'PENDING' | 'APPROVED' | 'REJECTED'
  created_at: string
  reviewed_at?: string
  review_note?: string
}

export interface RequestCreditsPayload {
  amount: number
  reason: string
  idempotency_key?: string
}

export function useWallet(): UseQueryResult<Wallet, Error> {
  return useQuery({
    queryKey: ['wallet'],
    queryFn: () =>
      api.get<Wallet>('/credits/wallet').then((r) => ({
        ...r.data,
        balance: r.data.balance ?? (r.data as Wallet).balance_credits,
      })),
  })
}

export function useTransactions(page = 1, pageSize = 20): UseQueryResult<TransactionsPage, Error> {
  return useQuery({
    queryKey: ['transactions', page, pageSize],
    queryFn: () =>
      api
        .get<TransactionsPage>('/credits/transactions', { params: { page, page_size: pageSize } })
        .then((r) => r.data),
  })
}

export function useCreditRequests(): UseQueryResult<CreditRequest[], Error> {
  return useQuery({
    queryKey: ['credit-requests'],
    // TODO: wire to real API once GET /credits/requests is implemented
    queryFn: () => api.get<CreditRequest[]>('/credits/requests').then((r) => r.data),
  })
}

export function useRequestCredits(): UseMutationResult<CreditRequest, Error, RequestCreditsPayload> {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: RequestCreditsPayload) =>
      api.post<CreditRequest>('/credits/request', data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['credit-requests'] })
      qc.invalidateQueries({ queryKey: ['wallet'] })
      toast.success('Credit request sent')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Could not send request'),
  })
}
