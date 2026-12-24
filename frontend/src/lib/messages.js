import { getToken, websocketBaseUrl } from '../api/client'

/**
 * Helpers for the safe, real-time private messaging inbox (Stage 5).
 */

/**
 * The live private-inbox WebSocket URL.
 *
 * A single socket (`/ws/messages`) serves *every* conversation the signed-in
 * user takes part in — patient portals and the staff desk alike. The bearer
 * token rides as a query parameter because browsers cannot set an
 * `Authorization` header on a WebSocket handshake.
 */
export function messagesSocketUrl() {
  const token = getToken() ?? ''
  return `${websocketBaseUrl()}/ws/messages?token=${encodeURIComponent(token)}`
}
