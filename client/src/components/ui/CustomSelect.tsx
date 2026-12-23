import { useState, useRef, useEffect, useId } from 'react'
import { ChevronDown, Check } from 'lucide-react'

export interface SelectOption {
  value: string
  label: string
}

interface CustomSelectProps {
  value: string
  onChange: (value: string) => void
  options: SelectOption[]
  placeholder?: string
  label?: string
  error?: string
  disabled?: boolean
  className?: string
  id?: string
}

export function CustomSelect({
  value,
  onChange,
  options,
  placeholder = 'Select…',
  label,
  error,
  disabled = false,
  className = '',
  id,
}: CustomSelectProps) {
  const [open, setOpen] = useState(false)
  const [focused, setFocused] = useState(-1)
  const containerRef = useRef<HTMLDivElement>(null)
  const listRef = useRef<HTMLUListElement>(null)
  const generatedId = useId()
  const selectId = id ?? generatedId
  const listId = `${selectId}-list`

  const selectedLabel = options.find((o) => o.value === value)?.label ?? placeholder
  const getOptionId = (idx: number) => `${listId}-opt-${idx}`

  // Close on outside click
  useEffect(() => {
    if (!open) return
    function handler(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false)
        setFocused(-1)
      }
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [open])

  // Scroll focused option into view
  useEffect(() => {
    if (!open || focused < 0 || !listRef.current) return
    const item = listRef.current.children[focused] as HTMLElement | undefined
    item?.scrollIntoView({ block: 'nearest' })
  }, [focused, open])

  function handleKeyDown(e: React.KeyboardEvent) {
    if (disabled) return
    switch (e.key) {
      case 'Enter':
      case ' ':
        e.preventDefault()
        if (!open) { setOpen(true); setFocused(options.findIndex(o => o.value === value)); return }
        if (focused >= 0) { onChange(options[focused].value); setOpen(false); setFocused(-1) }
        break
      case 'ArrowDown':
        e.preventDefault()
        if (!open) { setOpen(true); setFocused(0); return }
        setFocused((f) => Math.min(f + 1, options.length - 1))
        break
      case 'ArrowUp':
        e.preventDefault()
        setFocused((f) => Math.max(f - 1, 0))
        break
      case 'Escape':
        setOpen(false)
        setFocused(-1)
        break
      default:
        // Jump to first option starting with typed char
        if (e.key.length === 1) {
          const idx = options.findIndex(o => o.label.toLowerCase().startsWith(e.key.toLowerCase()))
          if (idx >= 0) { setOpen(true); setFocused(idx) }
        }
    }
  }

  return (
    <div className={`flex flex-col gap-1 ${className}`} ref={containerRef}>
      {label && (
        <label htmlFor={selectId} className="text-sm font-medium text-gray-700 dark:text-gray-300">
          {label}
        </label>
      )}

      {/* Trigger */}
      <button
        type="button"
        id={selectId}
        role="combobox"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        aria-activedescendant={open && focused >= 0 ? getOptionId(focused) : undefined}
        aria-disabled={disabled}
        disabled={disabled}
        onClick={() => { if (!disabled) { setOpen((o) => !o); setFocused(options.findIndex(o => o.value === value)) } }}
        onKeyDown={handleKeyDown}
        className={`w-full flex items-center justify-between gap-2 px-3 py-2 text-sm rounded-lg border transition-all outline-none
          bg-white dark:bg-gray-800
          border-gray-200 dark:border-gray-600
          text-gray-900 dark:text-gray-100
          hover:border-blue-400 dark:hover:border-blue-500
          focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:border-blue-500
          disabled:opacity-50 disabled:cursor-not-allowed
          ${open ? 'border-blue-500 ring-2 ring-blue-500/20' : ''}
          ${error ? 'border-red-500 focus-visible:ring-red-500' : ''}
        `}
      >
        <span className={value ? 'text-gray-900 dark:text-gray-100' : 'text-gray-400 dark:text-gray-500'}>
          {selectedLabel}
        </span>
        <ChevronDown
          size={16}
          className={`text-gray-400 dark:text-gray-500 flex-shrink-0 transition-transform duration-200 ${open ? 'rotate-180' : ''}`}
          aria-hidden="true"
        />
      </button>

      {/* Dropdown */}
      {open && (
        <div className="relative z-50">
          <ul
            ref={listRef}
            id={listId}
            role="listbox"
            aria-label={label}
            className="absolute top-1 left-0 right-0 max-h-60 overflow-y-auto rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-800 shadow-lg py-1 animate-in fade-in-0 zoom-in-95 duration-100"
          >
            {options.map((opt, idx) => {
              const isSelected = opt.value === value
              const isFocused = idx === focused
              return (
                <li
                  key={opt.value}
                  id={getOptionId(idx)}
                  role="option"
                  aria-selected={isSelected}
                  onMouseEnter={() => setFocused(idx)}
                  onMouseDown={(e) => {
                    e.preventDefault()
                    onChange(opt.value)
                    setOpen(false)
                    setFocused(-1)
                  }}
                  className={`flex items-center justify-between px-3 py-2 text-sm cursor-pointer transition-colors
                    ${isFocused ? 'bg-blue-50 dark:bg-blue-900/40 text-blue-700 dark:text-blue-300' : 'text-gray-900 dark:text-gray-100'}
                    ${isSelected && !isFocused ? 'text-blue-600 dark:text-blue-400' : ''}
                    hover:bg-blue-50 dark:hover:bg-blue-900/40
                  `}
                >
                  <span>{opt.label}</span>
                  {isSelected && <Check size={14} className="text-blue-600 dark:text-blue-400 flex-shrink-0" aria-hidden="true" />}
                </li>
              )
            })}
            {options.length === 0 && (
              <li className="px-3 py-2 text-sm text-gray-400 dark:text-gray-500">No options</li>
            )}
          </ul>
        </div>
      )}

      {error && <p className="text-xs text-red-600 dark:text-red-400" role="alert">{error}</p>}
    </div>
  )
}
