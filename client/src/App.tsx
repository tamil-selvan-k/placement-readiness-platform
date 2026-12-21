import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider } from 'react-router-dom'
import { ToastProvider, WaveformLoader } from './components/ui'
import { AuthInitializer } from './components/AuthInitializer'
import { router } from './router'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 1000 * 60 * 5,
    },
  },
})

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <AuthInitializer>
          <RouterProvider router={router} />
          <WaveformLoader />
        </AuthInitializer>
      </ToastProvider>
    </QueryClientProvider>
  )
}
