import { CustomSelect } from './CustomSelect'

export interface SelectOption {
  value: string
  label: string
}

interface SelectProps {
  label?: string
  error?: string
  options: SelectOption[]
  value?: string
  onChange?: (value: string) => void
  placeholder?: string
  disabled?: boolean
  className?: string
  id?: string
}

export function Select({
  label,
  error,
  options,
  value = '',
  onChange,
  placeholder,
  disabled,
  className,
  id,
}: SelectProps) {
  return (
    <CustomSelect
      id={id}
      label={label}
      error={error}
      options={options}
      value={value}
      onChange={onChange ?? (() => {})}
      placeholder={placeholder}
      disabled={disabled}
      className={className}
    />
  )
}
