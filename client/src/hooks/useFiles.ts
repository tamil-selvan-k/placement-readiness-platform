import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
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
  const queryClient = useQueryClient()

  const { data, isLoading, error } = useQuery({
    queryKey: ['files', page],
    queryFn: () =>
      api
        .get<PaginatedAttachmentsResponse>('/files', {
          params: { limit: LIMIT, offset },
        })
        .then((r) => r.data),
  })

  const deleteMutation = useMutation({
    mutationFn: (assetId: string) => api.delete(`/files/${assetId}`),
    onSuccess: () => {
      // If we just deleted the last item on a non-first page, step back one page
      // so the user doesn't land on an empty page while other items exist.
      const currentData = queryClient.getQueryData<PaginatedAttachmentsResponse>(['files', page])
      if (currentData && currentData.items.length <= 1 && page > 1) {
        setPage((prev) => prev - 1)
      }
      queryClient.invalidateQueries({ queryKey: ['files'] })
      toast.success('File deleted')
    },
    onError: (error: Error) => toast.error(error.message ?? 'Delete failed'),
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
    deleteFile: deleteMutation.mutate,
    isDeleting: deleteMutation.isPending,
    deletingId: deleteMutation.variables as string | undefined,
    deleteError: deleteMutation.error as Error | null,
  }
}

export function useFile(assetId: string | undefined) {
  return useQuery({
    queryKey: ['file', assetId],
    queryFn: () =>
      api.get<AttachmentItem>(`/files/${assetId}`).then((r) => r.data),
    enabled: !!assetId,
    staleTime: 1000 * 60 * 5,
  })
}
