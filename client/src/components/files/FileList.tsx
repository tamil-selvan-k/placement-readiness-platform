import { useState } from 'react'
import { ChevronLeft, ChevronRight, Download, AlertTriangle, Trash2, X } from 'lucide-react'
import { Spinner } from '../ui/Spinner'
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

function StatusDot({ uploadStatus, scanStatus }: { uploadStatus: string; scanStatus: string }) {
  if (uploadStatus === 'FAILED') {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs text-red-600 dark:text-red-400 font-medium">
        <span className="w-1.5 h-1.5 rounded-full bg-red-500 flex-shrink-0" />
        Upload failed
      </span>
    )
  }
  if (uploadStatus === 'PENDING') {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs text-amber-600 dark:text-amber-400 font-medium">
        <span className="w-1.5 h-1.5 rounded-full bg-amber-400 flex-shrink-0" />
        Uploading…
      </span>
    )
  }
  if (scanStatus === 'QUARANTINED') {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs text-red-600 dark:text-red-400 font-medium">
        <span className="w-1.5 h-1.5 rounded-full bg-red-500 flex-shrink-0" />
        Quarantined
      </span>
    )
  }
  if (scanStatus === 'PENDING' || scanStatus === 'SCANNING') {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs text-amber-600 dark:text-amber-400 font-medium">
        <span className="w-1.5 h-1.5 rounded-full bg-amber-400 flex-shrink-0" />
        Scanning
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-green-700 dark:text-green-400 font-medium">
      <span className="w-1.5 h-1.5 rounded-full bg-green-500 flex-shrink-0" />
      Clean
    </span>
  )
}

interface ActionCellProps {
  item: AttachmentItem
  onDelete: (id: string) => void
  isDeleting: boolean
}

function ActionCell({ item, onDelete, isDeleting }: ActionCellProps) {
  const [confirmId, setConfirmId] = useState<string | null>(null)

  const handleDeleteClick = () => setConfirmId(item.id)
  const handleCancel = () => setConfirmId(null)
  const handleConfirm = () => {
    setConfirmId(null)
    onDelete(item.id)
  }

  if (confirmId === item.id) {
    return (
      <div className="flex items-center gap-2">
        <span className="text-xs text-gray-600 dark:text-gray-300">Delete?</span>
        <button
          type="button"
          onClick={handleConfirm}
          disabled={isDeleting}
          className="text-xs font-semibold text-red-600 hover:text-red-800 disabled:opacity-50"
        >
          Yes
        </button>
        <button
          type="button"
          onClick={handleCancel}
          className="text-xs font-semibold text-gray-500 hover:text-gray-700"
        >
          No
        </button>
      </div>
    )
  }

  return (
    <div className="flex items-center gap-3">
      {item.scan_status === 'QUARANTINED' ? (
        <span className="inline-flex items-center gap-1 text-xs font-semibold text-red-600 bg-red-50 px-2.5 py-1 rounded-full">
          <AlertTriangle size={12} aria-hidden="true" />
          Quarantined
        </span>
      ) : item.download_url ? (
        <a
          href={item.download_url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 text-sm text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300 font-medium transition-colors"
          aria-label={`Download ${item.original_filename}`}
        >
          <Download size={14} aria-hidden="true" />
          Download
        </a>
      ) : (
        <span className="text-sm text-gray-400">—</span>
      )}

      <button
        type="button"
        onClick={handleDeleteClick}
        disabled={isDeleting}
        className="inline-flex items-center gap-1 text-xs text-red-500 hover:text-red-700 disabled:opacity-40 transition-colors"
        aria-label={`Delete ${item.original_filename}`}
        title="Delete file"
      >
        <Trash2 size={14} aria-hidden="true" />
      </button>
    </div>
  )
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
      <p className="text-xs text-gray-500 dark:text-gray-400">
        Showing <span className="font-semibold text-gray-700 dark:text-gray-200">{start}</span>–
        <span className="font-semibold text-gray-700 dark:text-gray-200">{end}</span> of{' '}
        <span className="font-semibold text-gray-700 dark:text-gray-200">{total}</span>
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
              className={`min-w-[2rem] h-8 px-2 rounded-md text-sm font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400 ${
                num === page
                  ? 'bg-blue-600 text-white'
                  : 'text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700'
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
  // Track which error message was dismissed so a new error always shows
  const [dismissedErrMsg, setDismissedErrMsg] = useState<string | null>(null)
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
    deleteFile,
    isDeleting,
    deletingId,
    deleteError,
  } = useFiles()

  const visibleDeleteError =
    deleteError && deleteError.message !== dismissedErrMsg ? deleteError : null

  if (isLoading) {
    return (
      <div className="flex justify-center py-16">
        <Spinner />
      </div>
    )
  }

  if (error) {
    return (
      <div className="bg-red-50 dark:bg-red-950 border border-red-200 dark:border-red-800 rounded-xl p-6 text-center">
        <p className="text-sm font-semibold text-red-700 dark:text-red-300 mb-1">Could not load files</p>
        <p className="text-xs text-red-500 dark:text-red-400">{error.message}</p>
      </div>
    )
  }

  if (total === 0) {
    return (
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-blue-100 dark:border-gray-700 p-12 text-center">
        <p className="text-sm text-gray-500 dark:text-gray-400 font-medium">No files uploaded yet.</p>
        <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">
          Upload a resume or other document to see it listed here.
        </p>
      </div>
    )
  }

  return (
    <div>
      {visibleDeleteError && (
        <div className="mb-3 flex items-center justify-between gap-3 bg-red-50 dark:bg-red-950 border border-red-200 dark:border-red-800 rounded-xl px-4 py-3">
          <p className="text-sm text-red-700 dark:text-red-300 font-medium">
            Could not delete file — {visibleDeleteError.message}
          </p>
          <button
            type="button"
            onClick={() => setDismissedErrMsg(visibleDeleteError.message)}
            className="text-red-400 hover:text-red-600 flex-shrink-0"
            aria-label="Dismiss error"
          >
            <X size={16} />
          </button>
        </div>
      )}
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-blue-100 dark:border-gray-700 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead>
              <tr className="border-b border-blue-100 dark:border-gray-700 bg-blue-50/50 dark:bg-gray-700/60">
                <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500 dark:text-blue-400">
                  Name
                </th>
                <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500 dark:text-blue-400">
                  Type
                </th>
                <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500 dark:text-blue-400">
                  Size
                </th>
                <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500 dark:text-blue-400">
                  Status
                </th>
                <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500 dark:text-blue-400">
                  Uploaded
                </th>
                <th className="py-3 px-5 text-xs font-semibold uppercase tracking-widest text-blue-500 dark:text-blue-400">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr
                  key={item.id}
                  className="border-b border-blue-50 dark:border-gray-700 last:border-0 hover:bg-blue-50/40 dark:hover:bg-gray-700/40 transition-colors"
                >
                  <td className="py-4 px-5">
                    <span
                      className="text-sm font-medium text-blue-900 dark:text-blue-300 max-w-[200px] truncate block"
                      title={item.original_filename}
                    >
                      {item.original_filename}
                    </span>
                  </td>
                  <td className="py-4 px-5">
                    <span className="text-xs text-gray-500 dark:text-gray-400">{item.mime_type}</span>
                  </td>
                  <td className="py-4 px-5">
                    <span className="text-sm text-gray-600 dark:text-gray-300">{formatBytes(item.size_bytes)}</span>
                  </td>
                  <td className="py-4 px-5">
                    <StatusDot uploadStatus={item.upload_status} scanStatus={item.scan_status} />
                  </td>
                  <td className="py-4 px-5">
                    <span className="text-sm text-gray-500 dark:text-gray-400">{formatDate(item.created_at)}</span>
                  </td>
                  <td className="py-4 px-5">
                    <ActionCell
                      item={item}
                      onDelete={deleteFile}
                      isDeleting={isDeleting && deletingId === item.id}
                    />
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
