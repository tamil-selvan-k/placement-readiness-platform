/**
 * React hook wrapping the InterviewWsClient lifecycle.
 *
 * Connects on mount (or when attemptId changes), disconnects on unmount.
 * Exposes the connection status from wsStore and helpers for sending messages
 * and manually triggering a reconnect.
 *
 * Message types match server/app/schemas/ws.py exactly.
 */

import { useEffect, useCallback } from 'react'
import { interviewWsClient } from '../lib/wsClient'
import { useWsStore } from '../stores/wsStore'

/** All client→server message types (server/app/schemas/ws.py). */
export type ClientMessageType =
  | 'QUESTION_DELIVERED_ACK'
  | 'RESPONSE_SUBMIT'
  | 'CODE_SUBMIT'
  | 'INTERVIEW_COMPLETE_REQUEST'
  | 'PROCTORING_EVENT'
  | 'PING'

/** All server→client message types (server/app/schemas/ws.py). */
export type ServerMessageType =
  | 'QUESTION_DELIVER'
  | 'SECTION_TRANSITION'
  | 'FOLLOW_UP'
  | 'INTERVIEW_COMPLETE'
  | 'TIMER_UPDATE'
  | 'ERROR'
  | 'RECONNECTED'
  | 'PONG'

export type WsStatus = 'disconnected' | 'connecting' | 'connected' | 'error'

export interface UseInterviewWSReturn {
  /** Current WebSocket connection status (from wsStore). */
  status: WsStatus
  /**
   * Send a typed message to the server.
   * Silently no-ops if the socket is not open.
   */
  sendMessage: (type: ClientMessageType, data?: Record<string, unknown>) => void
  /**
   * Register a handler for a specific server message type.
   * Returns an unsubscribe function.
   */
  on: (type: ServerMessageType | '*', handler: (data: unknown) => void) => () => void
  /** Force a reconnect attempt (useful after an error). */
  reconnect: () => void
}

/**
 * Connect to the interview WebSocket for the given attempt.
 * The connection is opened on mount and closed on unmount.
 *
 * @param attemptId - The interview attempt UUID.
 */
export function useInterviewWS(attemptId: string): UseInterviewWSReturn {
  const status = useWsStore((s) => s.status)

  useEffect(() => {
    if (!attemptId) return
    // Authentication is handled via the HTTP-only access_token cookie.
    // The browser sends the cookie automatically on the WebSocket upgrade request
    // (SameSite=Strict, same-origin). No token is passed in the URL.
    interviewWsClient.connect(attemptId)
    return () => {
      interviewWsClient.disconnect()
    }
  }, [attemptId])

  const sendMessage = useCallback(
    (type: ClientMessageType, data?: Record<string, unknown>) => {
      interviewWsClient.send(type, data ?? {})
    },
    [],
  )

  const on = useCallback(
    (type: ServerMessageType | '*', handler: (data: unknown) => void): (() => void) => {
      return interviewWsClient.on(type, handler)
    },
    [],
  )

  const reconnect = useCallback(() => {
    if (!attemptId) return
    interviewWsClient.disconnect()
    interviewWsClient.connect(attemptId)
  }, [attemptId])

  return { status, sendMessage, on, reconnect }
}
