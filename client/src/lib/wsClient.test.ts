import { describe, expect, it, vi } from 'vitest'

import { InterviewWsClient } from './wsClient'

describe('InterviewWsClient.send', () => {
  it('returns false and does not send when the socket is not open', () => {
    const client = new InterviewWsClient()
    const socket = { readyState: WebSocket.CONNECTING, send: vi.fn() }
    Object.defineProperty(client, 'ws', { value: socket, writable: true })

    expect(client.send('RESPONSE_SUBMIT', { response_text: 'draft' })).toBe(false)
    expect(socket.send).not.toHaveBeenCalled()
  })

  it('returns true after sending when the socket is open', () => {
    const client = new InterviewWsClient()
    const socket = { readyState: WebSocket.OPEN, send: vi.fn() }
    Object.defineProperty(client, 'ws', { value: socket, writable: true })

    expect(client.send('RESPONSE_SUBMIT', { response_text: 'answer' })).toBe(true)
    expect(socket.send).toHaveBeenCalledWith(
      JSON.stringify({ type: 'RESPONSE_SUBMIT', response_text: 'answer' }),
    )
  })
})
