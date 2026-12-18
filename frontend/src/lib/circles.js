import {
  Activity,
  HeartHandshake,
  HeartPulse,
  Moon,
  Sparkles,
  Sun,
} from 'lucide-react'
import { API_BASE_URL, getToken } from '../api/client'

/**
 * Presentation helpers for the Live Healing Circles (Stage 4).
 *
 * Circle `icon` values come from the backend as short names (e.g. "Sun",
 * "Moon"); map them to the matching Lucide component with a safe fallback.
 */
export const CIRCLE_ICONS = {
  Sun,
  Moon,
  Activity,
  HeartPulse,
  HeartHandshake,
  Sparkles,
}

/** Fallback glyph for an unknown / missing circle icon name. */
export const FALLBACK_CIRCLE_ICON = HeartPulse

/**
 * The live-room WebSocket URL. The bearer token rides as a query parameter
 * because browsers cannot set an `Authorization` header on a WebSocket.
 */
export function circleSocketUrl(circleId) {
  const base = API_BASE_URL.replace(/\/+$/, '').replace(/^http/i, 'ws')
  const token = getToken() ?? ''
  return `${base}/portal/circles/${circleId}/ws?token=${encodeURIComponent(token)}`
}

/** Short, human-ish timestamp for a chat row (e.g. "3m", "5h", "Jun 5"). */
export function relativeTime(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const mins = Math.floor((Date.now() - date.getTime()) / 60000)
  if (mins < 1) return 'now'
  if (mins < 60) return `${mins}m`
  const hours = Math.floor(mins / 60)
  if (hours < 24) return `${hours}h`
  const days = Math.floor(hours / 24)
  if (days < 7) return `${days}d`
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

/** A friendly summary of who is typing, or `''` when nobody is. */
export function typingLabel(handles) {
  const names = (handles ?? []).filter(Boolean)
  if (names.length === 0) return ''
  if (names.length === 1) return `${names[0]} is typing…`
  if (names.length === 2) return `${names[0]} and ${names[1]} are typing…`
  return `${names[0]} and ${names.length - 1} others are typing…`
}
