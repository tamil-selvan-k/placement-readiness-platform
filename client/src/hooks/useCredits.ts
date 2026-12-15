import { useQuery } from '@tanstack/react-query'
import type { UseQueryResult } from '@tanstack/react-query'
import api from '../lib/api'

interface Wallet {
  balance: number
  currency: string
}

interface Transaction {
  id: string
  amount: number
  type: string
  createdAt: string
}

export function useWallet(): UseQueryResult<Wallet, Error> {
  return useQuery({
    queryKey: ['wallet'],
    queryFn: () => api.get<Wallet>('/credits/wallet').then((r) => r.data),
  })
}

export function useTransactions(): UseQueryResult<Transaction[], Error> {
  return useQuery({
    queryKey: ['transactions'],
    queryFn: () => api.get<Transaction[]>('/credits/transactions').then((r) => r.data),
  })
}
