import { ChevronLeft, ChevronRight, Download, AlertTriangle } from 'lucide-react'
import { Spinner } from '../ui/Spinner'
import { Badge } from '../ui/Badge'
import { Button } from '../ui/Button'
import { useFiles, type AttachmentItem } from '../../hooks/useFiles'

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function formatDate(iso: string): string {
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(iso))
}

type BadgeVariant = 'default' | 'success' | 'warning' | 'error' | 'info'

function uploadStatusVariant(status: string): BadgeVariant {
  switch (status) {
    case 'UPLOADED': return 'success'
    case 'PENDING': return 'warning'
    case 'FAILED': return 'error'
    default: return 'default'
  }
}

function scanStatusVariant(status: string): BadgeVariant {
  switch (status) {
    case 'CLEAN': return 'success'
    case 'QUARANTINED': return 'error'
    case 'PENDING': return 'warning'
    case 'SCANNING': return 'info'
    default: return 'default'
  }
}

function ActionCell({ item }: { item: AttachmentItem }) {
  if (item.scan_status === 'QUARANTINED') {
    return (
      <span className="inline-flex items-center gap-1 text-xs font-semibold text-red-600 bg-red-50 px-2.5 py-1 rounded-full">
        <AlertTriangle size={12} aria-hidden="true" />
        Quarantined
      </span>
    )
  }
  if (item.download_url) {
    return (
      <a
        href={item.download_url}
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex items-center gap-1.5 text-sm text-blue-600 hover:text-blue-800 font-medium transition-colors"
        aria-label={`Download ${item.original_filename}`}
      >
        <Download size={14} aria-hidden="true" />
        Download
      </a>
    )
  }
  return <span className="text-sm text-gray-400">—</span>
}

interface PaginationControlsProps {
  page: number
  totalPages: number
  total: number
  limit: number
  offset: number
  goToPage: (n: number) => void
  nextPage: () => void
  prevPage: () => void
}

function PaginationControls({
  page,
  totalPages,
  total,
  limit,
  offset,
  goToPage,
  nextPage,
  prevPage,
}: PaginationControlsProps) {
  if (totalPages <= 1 && total === 0) return null

  const start = total === 0 ? 0 : offset + 1
  const end = Math.min(offset + limit, total)

  const getPageNumbers = (): (number | '…')[] => {
    if (totalPages <= 5) {
      return Array.from({ length: totalPages }, (_, i) => i + 1)
    }
    const pages: (number | '…')[] = []
    if (page <= 3) {
      pages.push(1, 2, 3, 4, 5)
      if (totalPages > 5) pages.push('…', totalPages)
    } else if (page >= totalPages - 2) {
      pages.push(1, '…')
      for (let i = totalPages - 4; i <= totalPages; i++) pages.push(i)
    } else {
      pages.push(1, '…', page - 1, page, page + 1, '…', totalPages)
    }
    return pages
  }

  return (
    <div className="mt-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 px-1">
      <p className="text-xs text-gray-500">
        Showing <span className="font-semibold text-gray-700">{start}</span>–
        <span className="font-semibold text-gray-700">{end}</span> of{' '}
        <span className="font-semibold text-gray-700">{total}</span>
      </p>
      <nav aria-label="File list pagination" className="flex items-center gap-1">
        <Button
          variant="ghost"
          size="sm"
          onClick={prevPage}
          disabled={page === 1}
          aria-label="Previous page"
          className="px-2"
        >
          <ChevronLeft size={16} aria-hidden="true" />
        </Button>

        {getPageNumbers().map((num, idx) =>
          num === '…' ? (
            <span key={`ellipsis-${idx}`} className="px-2 text-sm text-gray-400 select-none">
              …
            </span>
          ) : (
            <button
              key={num}
              type="button"
              onClick={() => goToPage(num as number)}
              aria-label={`Page ${num}`}
              aria-current={num === page ? 'page' : undefined}
              className={`min-w-[2rem] h-8 px-2 rounded-md text-sm font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-blue-400 ${
                num === page
                  ? 'bg-blue-600 text-white'
                  : 'text-gray-700 hover:bg-gray-100'
              }`}
            >
              {num}
            </button>
          )
        )}

        <Button
          variant="ghost"
          size="sm"
          onClick={nextPage}
          disabled={page === totalPages}
          aria-label="Next page"
          className="px-2"
        >
          <ChevronRight size={16} aria-hidden="true" />
        </Button>
      </nav>
    </div>
  )
}

export function FileList() {
  const {
    items,
    total,
    limit,
    offset,
    page,
    totalPages,
    isLoading,
    error,
    goToPage,
    nextPage,
    prevPage,
  } = useFiles()

  if (isLoading) {
    return (
      <div className="flex justify-center py-16">
        <Spinner />
      </div>
    )
  }

  if (error) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-center">
        <p className="text-sm font-semibold text-red-700 mb-1">Could not load files</p>
        <p className="text-xs text-red-500">{error.message}</p>
      </div>
    )
  }

  if (total === 0) {
    return (
      <div className="bg-white rounded-2xl shadow-sm border border-blue-100 p-12 text-center">
        <p className="text-sm text-gray-500 font-medium">No files uploaded yet.</p>
        <p className="text-xs text-gray-400 mt-1">
          Upload a resume or other document to see it listed here.
        </p>
      </div>
    )
  }

  return (
    <div>
      <div className="bg-white rounded-2xl shadow-sm border border-blue-100 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead>
              <tr className="border-b border-blue-100 bg-blue-50/50">
                <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500">
                  Name
                </th>
                <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500">
                  Type
                </th>
                <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500">
                  Size
                </th>
                <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500">
                  Status
                </th>
                <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500">
                  Uploaded
                </th>
                <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr
                  key={item.id}
                  className="border-b border-blue-50 last:border-0 hover:bg-blue-50/40 transition-colors"
                >
                  <td className="py-4 px-5">
                    <span
                      className="text-sm font-medium text-blue-900 max-w-[200px] truncate block"
                      title={item.original_filename}
                    >
                      {item.original_filename}
                    </span>
                  </td>
                  <td className="py-4 px-5">
                    <span className="text-xs text-gray-500">{item.mime_type}</span>
                  </td>
                  <td className="py-4 px-5">
                    <span className="text-sm text-gray-600">{formatBytes(item.size_bytes)}</span>
                  </td>
                  <td className="py-4 px-5">
                    <div className="flex flex-col gap-1">
                      <Badge variant={uploadStatusVariant(item.upload_status)} size="sm">
                        {item.upload_status}
                      </Badge>
                      <Badge variant={scanStatusVariant(item.scan_status)} size="sm">
                        {item.scan_status}
                      </Badge>
                    </div>
                  </td>
                  <td className="py-4 px-5">
                    <span className="text-sm text-gray-500">{formatDate(item.created_at)}</span>
                  </td>
                  <td className="py-4 px-5">
                    <ActionCell item={item} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <PaginationControls
        page={page}
        totalPages={totalPages}
        total={total}
        limit={limit}
        offset={offset}
        goToPage={goToPage}
        nextPage={nextPage}
        prevPage={prevPage}
      />
    </div>
  )
}
