import { useCallback, useEffect, useRef, useState } from 'react'
import { circleSocketUrl } from './circles'

/**
 * Manages a single Live Healing Circle WebSocket for the lifetime of a room.
 *
 * Responsibilities:
 *  * open / close the socket as `circleId` / `enabled` change,
 *  * transparently reconnect after an unexpected drop (but *not* after a
 *    fatal close — expired token / not a member / unknown circle),
 *  * expose a `send(payload) => boolean` that returns `false` when the socket
 *    is not currently open, so callers can fall back to the REST endpoint.
 *
 * Every server event is forwarded verbatim to `onEvent({ type, ... })`.
 *
 * Note on rejections: the backend refuses an unauthorised socket *before*
 * accepting it (a Starlette ``WebSocketException``), which the ASGI server
 * reports to the browser as a failed handshake — so the browser sees close code
 * ``1006`` rather than the 44xx code. We therefore both honour the 44xx codes
 * (when talking to an in-process/inspection transport) *and* give up after a
 * handful of failed attempts, so a permanently-refused socket can never spin.
 */
const FATAL_CLOSE_CODES = new Set([4401, 4403, 4404])
const BASE_RETRY_MS = 1500
const MAX_RETRY_MS = 15000
const MAX_ATTEMPTS = 5

export default function useCircleSocket({ circleId, enabled, onEvent }) {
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

  useEffect(() => {
    if (!enabled || !circleId) {
      setStatus('idle')
      return undefined
    }

    let disposed = false
    let attempts = 0

    function connect() {
      if (disposed) return
      setStatus('connecting')
      const socket = new WebSocket(circleSocketUrl(circleId))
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
  }, [circleId, enabled])

  return { status, send }
}
