import { useCallback, useEffect, useRef, useState } from 'react'
import { messagesSocketUrl } from './messages'

/**
 * Manages the single live private-inbox WebSocket (`/ws/messages`).
 *
 * One socket serves *every* conversation the signed-in user takes part in, so
 * both the patient portal inbox and the staff desk mount this hook for as long
 * as the page is open. It:
 *
 *  * opens the socket when `enabled` is true and closes it on unmount,
 *  * transparently reconnects after an unexpected drop (but *not* after a
 *    fatal close — expired token / wrong role), and
 *  * exposes `send(payload)` (returns `false` when offline, so callers can fall
 *    back to the REST endpoint) plus `notifyTyping(conversationId)`.
 *
 * Every server event is forwarded verbatim to `onEvent({ type, ... })`:
 *   * `ready`   — `{ conversation_ids }` once the socket is authenticated,
 *   * `message` — `{ conversation_id, message }` for any conversation,
 *   * `typing`  — `{ conversation_id, sender_handle | sender_name, ... }`.
 *
 * The backend refuses an unauthorised socket *before* accepting it, which the
 * ASGI server reports to the browser as close code `1006`; we therefore honour
 * the 44xx codes too *and* give up after a handful of failed attempts so a
 * permanently-refused socket can never spin.
 */
const FATAL_CLOSE_CODES = new Set([4401, 4403, 4404])
const BASE_RETRY_MS = 1500
const MAX_RETRY_MS = 15000
const MAX_ATTEMPTS = 5

export default function useMessagesSocket({ enabled = true, onEvent } = {}) {
  const [status, setStatus] = useState('idle') // idle | connecting | online | offline | blocked
  const socketRef = useRef(null)
  const retryRef = useRef(null)
  const handlerRef = useRef(onEvent)

  // Always dispatch to the latest callback without re-opening the socket.
  useEffect(() => {
    handlerRef.current = onEvent
  }, [onEvent])

  const send = useCallback((payload) => {
    const socket = socketRef.current
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify(payload))
      return true
    }
    return false
  }, [])

  const notifyTyping = useCallback(
    (conversationId) => send({ type: 'typing', conversation_id: conversationId }),
    [send],
  )

  useEffect(() => {
    if (!enabled) {
      setStatus('idle')
      return undefined
    }

    let disposed = false
    let attempts = 0

    function connect() {
      if (disposed) return
      setStatus('connecting')
      const socket = new WebSocket(messagesSocketUrl())
      socketRef.current = socket

      socket.onopen = () => {
        if (disposed) return
        attempts = 0
        setStatus('online')
      }

      socket.onmessage = (event) => {
        let payload
        try {
          payload = JSON.parse(event.data)
        } catch {
          return
        }
        if (payload && typeof payload.type === 'string') {
          handlerRef.current?.(payload)
        }
      }

      socket.onerror = () => {
        try {
          socket.close()
        } catch {
          /* already closing */
        }
      }

      socket.onclose = (event) => {
        socketRef.current = null
        if (disposed) return
        attempts += 1
        if (FATAL_CLOSE_CODES.has(event.code) || attempts >= MAX_ATTEMPTS) {
          setStatus('blocked')
          return
        }
        setStatus('offline')
        const delay = Math.min(BASE_RETRY_MS * 2 ** (attempts - 1), MAX_RETRY_MS)
        retryRef.current = setTimeout(connect, delay)
      }
    }

    connect()

    return () => {
      disposed = true
      if (retryRef.current) clearTimeout(retryRef.current)
      const socket = socketRef.current
      socketRef.current = null
      if (socket && socket.readyState <= WebSocket.OPEN) {
        try {
          socket.close()
        } catch {
          /* already closing */
        }
      }
    }
  }, [enabled])

  return { status, send, notifyTyping }
}
