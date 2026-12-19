import { useCallback, useEffect, useRef, useState } from 'react'
import api from '../api/client'
import { useAuth } from '../context/AuthContext'
import { can } from './roles'
import useMessagesSocket from './useMessagesSocket'

/**
 * Global WhatsApp-style unread badge for the **Messages** nav item.
 *
 * Mounted once, high in the authenticated shell (`Layout.jsx`) so the badge is
 * live on *every* page — not just while the messaging inbox is open. It:
 *
 *  * fetches `/portal/messages/unread-count` for patients, or
 *    `/messages/unread-count` for staff, on mount (and whenever the user
 *    changes),
 *  * listens to the live `/ws/messages` socket so a new message anywhere bumps
 *    the badge straight away,
 *  * keeps a lightweight 15s fallback poll in case the socket is blocked,
 *  * listens for a custom `messages:read` event (dispatched as soon as a
 *    conversation is opened) so the badge clears immediately.
 */

/** DOM event dispatched whenever the user opens/reads a conversation. */
export const MESSAGES_READ_EVENT = 'messages:read'

/** Fallback polling interval (ms) when the live socket is unavailable. */
const POLL_INTERVAL_MS = 15000

/**
 * Tell the global badge that a conversation has just been read.
 *
 * The read itself happens server-side (opening a thread stamps
 * `last_read_at`); this event simply asks the hook to re-sync the total so the
 * pill disappears without waiting for the next poll.
 */
export function announceMessagesRead() {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(MESSAGES_READ_EVENT))
  }
}

/** The unread-count endpoint for a role, or `null` when messaging is absent. */
function endpointForRole(role) {
  if (role === 'patient') return '/portal/messages/unread-count'
  if (can(role, 'viewMessages')) return '/messages/unread-count'
  return null
}

export default function useUnreadMessages() {
  const { user } = useAuth()
  const endpoint = endpointForRole(user?.role)
  const enabled = Boolean(endpoint)

  const [unreadCount, setUnreadCount] = useState(0)
  const mountedRef = useRef(true)

  const refresh = useCallback(async () => {
    if (!endpoint) return
    try {
      const { data } = await api.get(endpoint)
      if (mountedRef.current) {
        setUnreadCount(Number(data?.unread_count) || 0)
      }
    } catch {
      // A transient failure must never disrupt the app shell — keep the last
      // known count and try again on the next poll / socket event.
    }
  }, [endpoint])

  // Fetch on mount / when the signed-in role (and therefore endpoint) changes.
  useEffect(() => {
    mountedRef.current = true
    if (!enabled) {
      setUnreadCount(0)
      return undefined
    }
    refresh()
    return () => {
      mountedRef.current = false
    }
  }, [enabled, refresh])

  // Live socket: any new message for any of the user's conversations -> re-sync
  // the total. The server emits `message` events (aliased as `message:new`).
  const handleSocketEvent = useCallback(
    (event) => {
      const type = event?.type
      if (type === 'message' || type === 'message:new') {
        refresh()
      }
    },
    [refresh],
  )
  useMessagesSocket({ enabled, onEvent: handleSocketEvent })

  // Lightweight fallback poll in case the socket never connects.
  useEffect(() => {
    if (!enabled) return undefined
    const timer = setInterval(refresh, POLL_INTERVAL_MS)
    return () => clearInterval(timer)
  }, [enabled, refresh])

  // Clear the badge the moment a conversation is opened/read.
  useEffect(() => {
    if (!enabled) return undefined
    function handleRead() {
      refresh()
    }
    window.addEventListener(MESSAGES_READ_EVENT, handleRead)
    return () => window.removeEventListener(MESSAGES_READ_EVENT, handleRead)
  }, [enabled, refresh])

  return unreadCount
}
