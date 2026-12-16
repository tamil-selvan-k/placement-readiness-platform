import { useWsStore } from '../stores/wsStore'

type MessageHandler = (data: unknown) => void

export class InterviewWsClient {
  private ws: WebSocket | null = null
  private attemptId: string = ''
  private reconnectAttempts: number = 0
  private readonly maxReconnects: number = 5
  private listeners: Map<string, Set<MessageHandler>> = new Map()
  private token?: string

  connect(attemptId: string, token?: string): void {
    this.attemptId = attemptId
    this.token = token
    const apiBase = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')
    const wsBase = apiBase
      ? apiBase.replace(/^http/, 'ws')
      : `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}`
    // /api prefix mirrors the nginx and Vite proxy rules that forward /api/* → FastAPI
    const url = `${wsBase}/api/interviews/${attemptId}/ws${token ? `?token=${token}` : ''}`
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
      if (event.code !== 1000) this.reconnect()
    }
  }

  disconnect(): void {
    if (this.ws) {
      this.ws.onclose = null
      this.ws.close(1000)
      this.ws = null
    }
    useWsStore.getState().setStatus('disconnected')
    useWsStore.getState().setAttemptId(null)
  }

  send(type: string, data: unknown): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type, data }))
    }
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
    setTimeout(() => this.connect(this.attemptId, this.token), delay)
  }

  private handleMessage(event: MessageEvent): void {
    try {
      const parsed = JSON.parse(event.data as string) as { type: string; data: unknown }
      const handlers = this.listeners.get(parsed.type)
      handlers?.forEach((h) => h(parsed.data))
      this.listeners.get('*')?.forEach((h) => h(parsed))
    } catch {
      // ignore parse errors
    }
  }
}

export const interviewWsClient = new InterviewWsClient()
