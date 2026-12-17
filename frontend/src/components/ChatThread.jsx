import { useEffect, useRef, useState } from 'react'
import { Send } from 'lucide-react'
import { Spinner } from './ui'
import { formatDateTime } from '../lib/format'

/**
 * Shared chat primitives for Care Team & Peer Buddy messaging.
 *
 * The same bubbles render for both the patient portal and the staff desk. In a
 * ``peer_buddy`` thread only the pseudonymous handle / avatar colour is ever
 * shown; in a ``care_team`` thread the sender's real name (staff or patient) is
 * used. The backend decides which fields are populated — the UI simply prefers
 * ``sender_handle`` for peer threads and ``sender_name`` otherwise.
 */

// Static Tailwind classes (so v4 can statically extract them) keyed by the
// named palette the backend stores on a CommunityProfile.
const AVATAR_TONES = {
  brand: 'bg-brand-600',
  rose: 'bg-rose-500',
  sky: 'bg-sky-500',
  violet: 'bg-violet-500',
  emerald: 'bg-emerald-500',
  teal: 'bg-teal-500',
  amber: 'bg-amber-500',
  slate: 'bg-slate-500',
}

function avatarTone(color) {
  return AVATAR_TONES[color] ?? AVATAR_TONES.brand
}

/** A round initials/letter avatar tinted with the given palette key. */
export function Avatar({ label, color, size = 'md' }) {
  const sizes = {
    sm: 'h-7 w-7 text-[11px]',
    md: 'h-9 w-9 text-xs',
    lg: 'h-11 w-11 text-sm',
  }
  const letter = (label || '?').trim().charAt(0).toUpperCase() || '?'
  return (
    <span
      className={`flex shrink-0 items-center justify-center rounded-full font-semibold text-white ${avatarTone(
        color,
      )} ${sizes[size] ?? sizes.md}`}
      aria-hidden="true"
    >
      {letter}
    </span>
  )
}

function senderLabel(message) {
  return message.sender_handle || message.sender_name || 'Unknown'
}

function Bubble({ message, isPeer }) {
  const mine = message.is_mine
  const label = senderLabel(message)
  return (
    <div className={`flex items-end gap-2.5 ${mine ? 'flex-row-reverse' : ''}`}>
      {!mine ? (
        <Avatar
          label={label}
          color={isPeer ? message.sender_avatar_color : 'brand'}
          size="sm"
        />
      ) : null}
      <div className={`flex max-w-[78%] flex-col ${mine ? 'items-end' : 'items-start'}`}>
        {!mine ? (
          <span className="mb-0.5 px-1 text-[11px] font-medium text-slate-400">
            {label}
            {!isPeer && message.sender_role ? (
              <span className="ml-1 capitalize text-slate-300">· {message.sender_role}</span>
            ) : null}
          </span>
        ) : null}
        <div
          className={`whitespace-pre-wrap break-words rounded-2xl px-3.5 py-2 text-sm shadow-sm ${
            mine
              ? 'rounded-br-sm bg-brand-600 text-white'
              : 'rounded-bl-sm border border-slate-200 bg-white text-slate-700'
          }`}
        >
          {message.body}
        </div>
        <span className="mt-1 px-1 text-[10px] text-slate-400">
          {formatDateTime(message.created_at)}
        </span>
      </div>
    </div>
  )
}

/**
 * Renders a conversation's messages plus a composer.
 *
 * @param {object[]} messages   ordered oldest-first
 * @param {string}   type       ``"care_team"`` or ``"peer_buddy"``
 * @param {function} onSend     async (body) => void
 */
export default function ChatThread({ messages = [], type, onSend }) {
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const scrollRef = useRef(null)
  const isPeer = type === 'peer_buddy'

  // Keep the newest message in view whenever the thread changes.
  useEffect(() => {
    const node = scrollRef.current
    if (node) node.scrollTop = node.scrollHeight
  }, [messages])

  async function submit(event) {
    event?.preventDefault()
    const body = draft.trim()
    if (!body || sending) return
    setSending(true)
    try {
      await onSend(body)
      setDraft('')
    } finally {
      setSending(false)
    }
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit()
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div
        ref={scrollRef}
        className="flex-1 space-y-4 overflow-y-auto bg-slate-50/70 px-4 py-5 sm:px-6"
      >
        {messages.length === 0 ? (
          <p className="py-12 text-center text-sm text-slate-400">
            No messages yet. Say hello to start the conversation.
          </p>
        ) : (
          messages.map((message) => (
            <Bubble key={message.id} message={message} isPeer={isPeer} />
          ))
        )}
      </div>

      <form
        onSubmit={submit}
        className="flex items-end gap-2 border-t border-slate-100 bg-white px-3 py-3 sm:px-4"
      >
        <textarea
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={handleKeyDown}
          rows={1}
          placeholder="Type a message…  (Enter to send, Shift+Enter for a new line)"
          className="max-h-32 min-h-[2.5rem] flex-1 resize-none rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 placeholder:text-slate-400 shadow-sm transition focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
        />
        <button
          type="submit"
          disabled={!draft.trim() || sending}
          className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-600 text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300"
          aria-label="Send message"
        >
          {sending ? <Spinner className="h-4 w-4" /> : <Send className="h-4 w-4" />}
        </button>
      </form>
    </div>
  )
}
