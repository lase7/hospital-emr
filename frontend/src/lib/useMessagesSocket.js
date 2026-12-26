import { useCallback, useEffect, useRef, useSyncExternalStore } from 'react'
import { messagesSocketUrl } from './messages'

/**
 * The shared, live private-inbox WebSocket (`/ws/messages`).
 *
 * One socket serves *every* conversation the signed-in user takes part in. The
 * connection lives at module scope (a singleton) so the global unread badge and
 * the inbox page share a single socket per tab instead of opening one each.
 *
 * Behaviour:
 *  * opens on the first subscriber (`enabled`), closes when the last leaves,
 *  * reconnects with a 2s -> 5s -> 10s -> 30s exponential backoff,
 *  * sends a raw `"ping"` every 25s and ignores the server's `"pong"` (this
 *    keeps Render's proxy from closing an idle socket),
 *  * gives up on fatal closes (1008 / 44xx: expired token, wrong role).
 *
 * Every JSON event is forwarded verbatim to `onEvent({ type, ... })`:
 *   * `ready`         — `{ conversation_ids }` after authentication,
 *   * `new_message`   — `{ thread_id, conversation_id, message }`,
 *   * `messages_read` — `{ thread_id, conversation_id }`,
 *   * `typing`        — `{ conversation_id, sender_handle | sender_name, ... }`.
 */
const FATAL_CLOSE_CODES = new Set([1008, 4401, 4403, 4404])
const BACKOFF_MS = [2000, 5000, 10000, 30000]
const HEARTBEAT_MS = 25000

// --- module-level singleton connection ------------------------------------ //
const eventListeners = new Set()
const statusListeners = new Set()

let socket = null
let status = 'idle' // idle | connecting | online | offline | blocked
let attempt = 0
let refCount = 0
let heartbeatTimer = null
let retryTimer = null

function emitStatus(next) {
  if (status === next) return
  status = next
  for (const listener of [...statusListeners]) listener()
}

function emitEvent(event) {
  for (const listener of [...eventListeners]) listener(event)
}

// `useSyncExternalStore` adapters for the shared status string.
function subscribeStatus(listener) {
  statusListeners.add(listener)
  return () => statusListeners.delete(listener)
}

function getStatus() {
  return status
}

function stopHeartbeat() {
  if (heartbeatTimer) {
    clearInterval(heartbeatTimer)
    heartbeatTimer = null
  }
}

function startHeartbeat(ws) {
  stopHeartbeat()
  heartbeatTimer = setInterval(() => {
    if (ws.readyState === WebSocket.OPEN) {
      try {
        // Raw text, not JSON — the backend answers with a raw "pong".
        ws.send('ping')
      } catch {
        /* closing; onclose will reconnect */
      }
    }
  }, HEARTBEAT_MS)
}

function scheduleReconnect() {
  if (refCount === 0 || retryTimer) return
  const delay = BACKOFF_MS[Math.min(attempt, BACKOFF_MS.length - 1)]
  attempt += 1
  retryTimer = setTimeout(() => {
    retryTimer = null
    start()
  }, delay)
}

function start() {
  if (socket || refCount === 0) return
  emitStatus('connecting')

  let ws
  try {
    ws = new WebSocket(messagesSocketUrl())
  } catch {
    emitStatus('offline')
    scheduleReconnect()
    return
  }
  socket = ws

  ws.onopen = () => {
    attempt = 0
    emitStatus('online')
    startHeartbeat(ws)
  }

  ws.onmessage = (raw) => {
    if (raw.data === 'pong') return // heartbeat reply, not an event
    let payload
    try {
      payload = JSON.parse(raw.data)
    } catch {
      return
    }
    if (payload && typeof payload.type === 'string') emitEvent(payload)
  }

  ws.onerror = () => {
    try {
      ws.close()
    } catch {
      /* already closing */
    }
  }

  ws.onclose = (event) => {
    if (socket === ws) socket = null
    stopHeartbeat()
    if (refCount === 0) return
    if (FATAL_CLOSE_CODES.has(event.code)) {
      // Expired token / wrong role: reconnecting cannot help.
      emitStatus('blocked')
      return
    }
    emitStatus('offline')
    scheduleReconnect()
  }
}

function stop() {
  if (retryTimer) {
    clearTimeout(retryTimer)
    retryTimer = null
  }
  stopHeartbeat()
  attempt = 0
  const ws = socket
  socket = null
  if (ws) {
    ws.onopen = null
    ws.onmessage = null
    ws.onerror = null
    ws.onclose = null
    if (ws.readyState <= WebSocket.OPEN) {
      try {
        ws.close()
      } catch {
        /* already closing */
      }
    }
  }
  emitStatus('idle')
}

/**
 * Subscribe to the shared inbox socket.
 *
 * @param {object}   options
 * @param {boolean}  options.enabled   hold the socket open while true
 * @param {function} options.onEvent    receives every JSON event
 * @returns {{status: string, send: function, notifyTyping: function}}
 */
export default function useMessagesSocket({ enabled = true, onEvent } = {}) {
  const status_ = useSyncExternalStore(subscribeStatus, getStatus)
  const handlerRef = useRef(onEvent)

  // Always dispatch to the latest callback without re-opening the socket.
  useEffect(() => {
    handlerRef.current = onEvent
  }, [onEvent])

  useEffect(() => {
    const listener = (event) => handlerRef.current?.(event)
    eventListeners.add(listener)
    return () => eventListeners.delete(listener)
  }, [])

  // Reference-count the connection so the last consumer closes it.
  useEffect(() => {
    if (!enabled) return undefined
    refCount += 1
    start()
    return () => {
      refCount = Math.max(0, refCount - 1)
      if (refCount === 0) stop()
    }
  }, [enabled])

  const send = useCallback((payload) => {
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

  return { status: status_, send, notifyTyping }
}
