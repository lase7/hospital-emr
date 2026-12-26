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
 *    `/messages/unread-count` for staff, on mount (and whenever the role
 *    changes),
 *  * listens to the shared `/ws/messages` socket: `new_message` bumps the badge
 *    instantly, while `messages_read` (and `ready`, after a reconnect) re-syncs
 *    it with the server,
 *  * only falls back to a gentle 15s poll while the socket is *not* online,
 *  * listens for a custom `messages:read` event so the badge clears the moment
 *    a conversation is opened.
 */

/** DOM event dispatched whenever the user opens/reads a conversation. */
export const MESSAGES_READ_EVENT = 'messages:read'

/** Fallback polling interval (ms), used only while the live socket is down. */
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
      // known count and try again on the next socket event / poll.
    }
  }, [endpoint])

  // Fetch on mount / when the signed-in role (and therefore endpoint) changes.
  useEffect(() => {
    mountedRef.current = true
    if (enabled) refresh()
    return () => {
      mountedRef.current = false
    }
  }, [enabled, refresh])

  const handleSocketEvent = useCallback(
    (event) => {
      const type = event?.type
      if (type === 'new_message' || type === 'message' || type === 'message:new') {
        // A sender's *other* tabs also receive the event, flagged `is_mine`;
        // those must not bump the badge.
        if (event?.message?.is_mine) return
        // Bump immediately for a snappy badge, then reconcile with the server.
        setUnreadCount((count) => count + 1)
        refresh()
      } else if (type === 'messages_read' || type === 'ready') {
        // Another tab read a thread, or we just (re)connected after being
        // offline — re-sync so we never miss anything.
        refresh()
      }
    },
    [refresh],
  )

  const { status } = useMessagesSocket({ enabled, onEvent: handleSocketEvent })

  // Gentle fallback poll ONLY while the live socket is down. While online the
  // socket is the fast path; polling on top would be needless traffic.
  useEffect(() => {
    if (!enabled || status === 'online' || status === 'connecting') return undefined
    const timer = setInterval(refresh, POLL_INTERVAL_MS)
    return () => clearInterval(timer)
  }, [enabled, status, refresh])

  // Clear the badge the moment a conversation is opened/read.
  useEffect(() => {
    if (!enabled) return undefined
    function handleRead() {
      refresh()
    }
    window.addEventListener(MESSAGES_READ_EVENT, handleRead)
    return () => window.removeEventListener(MESSAGES_READ_EVENT, handleRead)
  }, [enabled, refresh])

  return enabled ? unreadCount : 0
}
