import type { ReactNode } from 'react'
import { Toaster, toast as sonnerToast } from 'sonner'

type ToastVariant = 'success' | 'error' | 'warning' | 'info'

interface ToastContextValue {
  toast: (message: string, variant?: ToastVariant) => void
}

export function ToastProvider({ children }: { children: ReactNode }) {
  return (
    <>
      {children}
      <Toaster
        position="bottom-right"
        toastOptions={{ style: { fontFamily: 'inherit' } }}
        theme="system"
        richColors
      />
    </>
  )
}

export function useToast(): ToastContextValue {
  const toast = (message: string, variant: ToastVariant = 'info') => {
    if (variant === 'success') sonnerToast.success(message)
    else if (variant === 'error') sonnerToast.error(message)
    else if (variant === 'warning') sonnerToast.warning(message)
    else sonnerToast.info(message)
  }
  return { toast }
}
