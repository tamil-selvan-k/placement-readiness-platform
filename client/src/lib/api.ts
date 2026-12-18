import axios from 'axios'
import type { AxiosInstance, InternalAxiosRequestConfig } from 'axios'
import { useAuthStore } from '../stores/authStore'

export interface ApiError {
  message: string
  status: number
  detail?: unknown
}

const baseURL = (import.meta.env.VITE_API_URL ?? '/api').replace(/\/$/, '')

const api: AxiosInstance = axios.create({
  baseURL,
  withCredentials: true,
})

let isRefreshing = false
type QueueEntry = { resolve: () => void; reject: (err: unknown) => void }
let refreshQueue: QueueEntry[] = []

// VULN-04 fix: Removed the request interceptor that attached Authorization: Bearer
// header from in-memory accessToken. The browser sends the access_token HTTP-only
// cookie automatically with withCredentials: true.

api.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (!axios.isAxiosError(error)) return Promise.reject(error)
    const originalRequest = error.config as InternalAxiosRequestConfig & { _retry?: boolean }
    if (error.response?.status === 401 && !originalRequest._retry) {
      originalRequest._retry = true
      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          refreshQueue.push({
            resolve: () => {
              resolve(api(originalRequest))
            },
            reject,
          })
        })
      }
      isRefreshing = true
      try {
        await axios.post(
          `${baseURL}/auth/refresh`,
          {},
          { withCredentials: true }
        )
        refreshQueue.forEach(({ resolve }) => resolve())
        refreshQueue = []
        return api(originalRequest)
      } catch (refreshError) {
        refreshQueue.forEach(({ reject }) => reject(refreshError))
        refreshQueue = []
        useAuthStore.getState().logout()
        return Promise.reject(error)
      } finally {
        isRefreshing = false
      }
    }
    return Promise.reject(error)
  }
)

export default api
