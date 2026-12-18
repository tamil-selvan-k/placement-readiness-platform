import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import api from '../lib/api'

const LIMIT = 20

export interface AttachmentItem {
  id: string
  original_filename: string
  mime_type: string
  size_bytes: number
  upload_status: string
  scan_status: string
  download_url: string | null
  created_at: string
  deleted_at: string | null
}

interface PaginatedAttachmentsResponse {
  items: AttachmentItem[]
  total: number
  limit: number
  offset: number
}

export function useFiles() {
  const [page, setPage] = useState(1)
  const offset = (page - 1) * LIMIT

  const { data, isLoading, error } = useQuery({
    queryKey: ['files', page],
    queryFn: () =>
      api
        .get<PaginatedAttachmentsResponse>('/files', {
          params: { limit: LIMIT, offset },
        })
        .then((r) => r.data),
  })

  const total = data?.total ?? 0
  const totalPages = Math.max(1, Math.ceil(total / LIMIT))

  const goToPage = (n: number) => setPage(Math.max(1, Math.min(n, totalPages)))
  const nextPage = () => setPage((p) => Math.min(p + 1, totalPages))
  const prevPage = () => setPage((p) => Math.max(p - 1, 1))

  return {
    items: data?.items ?? [],
    total,
    limit: LIMIT,
    offset,
    page,
    totalPages,
    isLoading,
    error: error as Error | null,
    goToPage,
    nextPage,
    prevPage,
  }
}
