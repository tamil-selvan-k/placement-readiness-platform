import { useWsStore } from '../stores/wsStore'
import api from './api'

type MessageHandler = (data: unknown) => void

export class InterviewWsClient {
  private ws: WebSocket | null = null
  private attemptId: string = ''
  private reconnectAttempts: number = 0
  private readonly maxReconnects: number = 5
  private listeners: Map<string, Set<MessageHandler>> = new Map()

  connect(attemptId: string): void {
    this.attemptId = attemptId
    const apiBase = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')
    const wsBase = apiBase
      ? apiBase.replace(/^http/, 'ws')
      : `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}`
    // /api prefix mirrors the nginx and Vite proxy rules that forward /api/* → FastAPI
    // Authentication uses the HTTP-only access_token cookie (SameSite=Strict, same-origin)
    // which the browser includes automatically on the WS upgrade request.
    // Never append tokens to the URL — they would appear in proxy/CDN logs and browser history.
    const url = `${wsBase}/api/interviews/${attemptId}/ws`
    useWsStore.getState().setStatus('connecting')
    useWsStore.getState().setAttemptId(attemptId)
    this.ws = new WebSocket(url)
    this.ws.onopen = () => {
      this.reconnectAttempts = 0
      useWsStore.getState().setStatus('connected')
    }
    this.ws.onmessage = (event: MessageEvent) => this.handleMessage(event)
    this.ws.onerror = () => useWsStore.getState().setStatus('error')
    this.ws.onclose = (event: CloseEvent) => {
      useWsStore.getState().setStatus('disconnected')
      // 4002 = validation error (EXPIRED/CANCELLED/COMPLETED — terminal, don't retry)
      // 4003 = not found / internal error (terminal)
      // 4000 = kicked by newer connection (terminal for this socket — new one is active)
      const terminal = event.code === 1000 || event.code === 4002 || event.code === 4003 || event.code === 4000
      if (terminal && event.code !== 1000) {
        // Emit synthetic event so the page can show a contextual terminal-error screen
        this.listeners.get('__CLOSE__')?.forEach((h) => h({ code: event.code, reason: event.reason }))
      }
      if (!terminal) this.reconnect()
    }
  }

  disconnect(): void {
    if (this.ws) {
      this.ws.onclose = null
      this.ws.close(1000)
      this.ws = null
    }
    // Reset reconnect budget so a subsequent connect() starts fresh
    this.reconnectAttempts = 0
    useWsStore.getState().setStatus('disconnected')
    useWsStore.getState().setAttemptId(null)
  }

  send(type: string, data: Record<string, unknown> = {}): boolean {
    if (this.ws?.readyState !== WebSocket.OPEN) return false
    this.ws.send(JSON.stringify({ type, ...data }))
    return true
  }

  on(type: string, handler: MessageHandler): () => void {
    if (!this.listeners.has(type)) this.listeners.set(type, new Set())
    this.listeners.get(type)!.add(handler)
    return () => this.listeners.get(type)?.delete(handler)
  }

  private reconnect(): void {
    if (this.reconnectAttempts >= this.maxReconnects) return
    const delay = Math.min(1000 * Math.pow(2, this.reconnectAttempts), 30000)
    this.reconnectAttempts++
    // Null old socket's handlers before closing to prevent double-reconnect
    if (this.ws) {
      this.ws.onclose = null
      this.ws.onerror = null
      this.ws.close(1000)
      this.ws = null
    }
    setTimeout(async () => {
      // Refresh the auth cookie before reconnecting so an expired token is
      // renewed by the axios 401 interceptor before the WS upgrade request.
      try {
        await api.get('/users/me')
      } catch {
        // If the refresh itself fails (network is gone or auth is revoked),
        // skip this reconnect attempt — the interceptor already handles token
        // renewal; if it can't, there's no point opening a new socket.
        return
      }
      this.connect(this.attemptId)
    }, delay)
  }

  private handleMessage(event: MessageEvent): void {
    try {
      const parsed = JSON.parse(event.data as string) as Record<string, unknown>
      const { type, ...rest } = parsed
      const handlers = this.listeners.get(type as string)
      handlers?.forEach((h) => h(rest))
      this.listeners.get('*')?.forEach((h) => h(parsed))
    } catch {
      // ignore parse errors
    }
  }
}

export const interviewWsClient = new InterviewWsClient()
