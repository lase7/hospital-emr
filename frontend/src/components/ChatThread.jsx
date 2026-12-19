import { useEffect, useId, useMemo, useRef, useState } from 'react'
import EmojiPicker from 'emoji-picker-react'
import { Send, Smile, Sparkles } from 'lucide-react'
import { Spinner } from './ui'
import { formatDateTime } from '../lib/format'
import {
  CARE_STICKERS,
  getSticker,
  stickerIdFromBody,
  stickerMessageBody,
} from '../lib/careStickers'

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

// A message made up solely of emoji graphemes (no words) — matched with the
// Unicode pictographic properties so skin tones, ZWJ sequences and the
// variation selector all count as a single glyph.
const EMOJI_ONLY_PATTERN = /^[\p{Extended_Pictographic}\p{Emoji_Modifier}\uFE0F\u200D]+$/u

/** Number of emoji graphemes when ``body`` is emoji-only, else ``0``. */
function emojiOnlyCount(body) {
  if (typeof body !== 'string') return 0
  const stripped = body.replace(/\s+/g, '')
  if (!stripped || stripped.length > 32 || !EMOJI_ONLY_PATTERN.test(stripped)) return 0
  if (typeof Intl !== 'undefined' && Intl.Segmenter) {
    return [...new Intl.Segmenter(undefined, { granularity: 'grapheme' }).segment(stripped)]
      .length
  }
  return [...stripped].length
}

// Static Tailwind classes (so v4 can statically extract them) that tint a
// sticker card. Keyed by the `tone` recorded on each care sticker.
const STICKER_TONES = {
  rose: 'border-rose-100 bg-rose-50',
  violet: 'border-violet-100 bg-violet-50',
  sky: 'border-sky-100 bg-sky-50',
  amber: 'border-amber-100 bg-amber-50',
  indigo: 'border-indigo-100 bg-indigo-50',
  emerald: 'border-emerald-100 bg-emerald-50',
  pink: 'border-pink-100 bg-pink-50',
  fuchsia: 'border-fuchsia-100 bg-fuchsia-50',
}

function stickerTone(tone) {
  return STICKER_TONES[tone] ?? STICKER_TONES.rose
}

/**
 * Renders a sticker's raw SVG markup. A per-instance id replaces the `__uid__`
 * token so gradient/mask defs stay unique even when the sticker repeats.
 */
function StickerArt({ sticker, className = '' }) {
  const instanceId = useId().replace(/[^a-zA-Z0-9]/g, '')
  const markup = useMemo(
    () => sticker.svg.replaceAll('__uid__', `cs${instanceId}`),
    [sticker.svg, instanceId],
  )
  return (
    <span
      className={`inline-block ${className}`}
      aria-hidden="true"
      dangerouslySetInnerHTML={{ __html: markup }}
    />
  )
}

/** A colourful illustrated sticker card shown in place of a plain bubble. */
function StickerCard({ sticker }) {
  return (
    <div
      className={`inline-flex max-w-[13rem] flex-col items-center gap-2 rounded-2xl border px-3.5 py-3 shadow-sm ${stickerTone(
        sticker.tone,
      )}`}
    >
      <StickerArt sticker={sticker} className="h-20 w-20" />
      <span className="text-center text-xs font-semibold text-slate-700">
        {sticker.label}
      </span>
    </div>
  )
}

/** The two panes of the composer tray, mirroring WhatsApp's tabbed picker. */
const TRAY_TABS = [
  { id: 'emoji', label: 'Emojis', icon: Smile },
  { id: 'sticker', label: 'Care Stickers', icon: Sparkles },
]

/** Shared pane height so flipping tabs never makes the tray jump. */
const TRAY_PANE_HEIGHT = 340

/** The illustrated Care &amp; Encouragement grid shown under the sticker tab. */
function StickerPanel({ onPick }) {
  return (
    <div
      className="overflow-y-auto p-3"
      style={{ height: TRAY_PANE_HEIGHT }}
    >
      <div className="grid grid-cols-2 gap-2">
        {CARE_STICKERS.map((sticker) => (
          <button
            key={sticker.id}
            type="button"
            onClick={() => onPick(sticker)}
            className={`flex flex-col items-center gap-1.5 rounded-xl border px-2 py-2.5 text-center transition hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 ${stickerTone(
              sticker.tone,
            )}`}
          >
            <StickerArt sticker={sticker} className="h-12 w-12" />
            <span className="text-[11px] font-semibold leading-tight text-slate-700">
              {sticker.label}
            </span>
          </button>
        ))}
      </div>
    </div>
  )
}

/**
 * WhatsApp-style unified tray above the composer: a searchable emoji library
 * (categories, skin tones, recently used) and the custom Care &amp;
 * Encouragement stickers, flipped with a two-tab switcher. Picking an emoji
 * leaves the tray open so several can be tapped in a row.
 */
function EmojiTray({ tab, onTabChange, onPickEmoji, onPickSticker }) {
  return (
    <div className="w-[21rem] max-w-[calc(100vw-2rem)] overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl">
      <div
        role="tablist"
        aria-label="Emoji and sticker tray"
        className="flex gap-1 border-b border-slate-100 bg-slate-50 px-2 pt-2"
      >
        {TRAY_TABS.map(({ id, label, icon: Icon }) => {
          const active = tab === id
          return (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onTabChange(id)}
              className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-t-lg px-3 py-2 text-xs font-semibold transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 ${
                active
                  ? 'border-b-2 border-brand-600 bg-white text-brand-700'
                  : 'border-b-2 border-transparent text-slate-500 hover:text-slate-700'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          )
        })}
      </div>
      {tab === 'emoji' ? (
        <EmojiPicker
          emojiStyle="native"
          theme="light"
          searchPlaceholder="Search emojis..."
          lazyLoadEmojis
          width="100%"
          height={TRAY_PANE_HEIGHT}
          autoFocusSearch={false}
          previewConfig={{ showPreview: false }}
          onEmojiClick={(emojiData) => onPickEmoji(emojiData.emoji)}
          style={{
            border: 'none',
            borderRadius: 0,
            boxShadow: 'none',
            width: '100%',
            height: TRAY_PANE_HEIGHT,
          }}
        />
      ) : (
        <StickerPanel onPick={onPickSticker} />
      )}
    </div>
  )
}

function Bubble({ message, isPeer }) {
  const mine = message.is_mine
  const label = senderLabel(message)
  const sticker = getSticker(stickerIdFromBody(message.body))
  const emojiCount = sticker ? 0 : emojiOnlyCount(message.body)
  const jumbo = emojiCount >= 1 && emojiCount <= 3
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
        {sticker ? (
          <StickerCard sticker={sticker} />
        ) : jumbo ? (
          // Emoji-only messages (1–3) get WhatsApp's "jumbo" treatment: no
          // bubble, just a larger, selectable glyph on the thread background.
          <p className="select-none whitespace-pre-wrap break-words px-1 text-3xl leading-tight">
            {message.body}
          </p>
        ) : (
          <div
            className={`whitespace-pre-wrap break-words rounded-2xl px-3.5 py-2 text-sm shadow-sm ${
              mine
                ? 'rounded-br-sm bg-brand-600 text-white'
                : 'rounded-bl-sm border border-slate-200 bg-white text-slate-700'
            }`}
          >
            {message.body}
          </div>
        )}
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
 * @param {string}   typingLabel  e.g. "QuietRiver is typing…" (never blocks)
 * @param {function} onTyping     called (unthrottled) as the user types
 */
export default function ChatThread({
  messages = [],
  type,
  onSend,
  typingLabel = '',
  onTyping,
}) {
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [trayOpen, setTrayOpen] = useState(false)
  const [trayTab, setTrayTab] = useState('emoji') // 'emoji' | 'sticker'
  const scrollRef = useRef(null)
  const inputRef = useRef(null)
  const composerRef = useRef(null)
  const isPeer = type === 'peer_buddy'

  // Keep the newest message in view whenever the thread changes.
  useEffect(() => {
    const node = scrollRef.current
    if (node) node.scrollTop = node.scrollHeight
  }, [messages])

  // Clicking outside or pressing Escape closes the tray. Capture phase keeps
  // Escape working even when the picker's search input swallows the event.
  useEffect(() => {
    if (!trayOpen) return undefined
    function handlePointerDown(event) {
      if (composerRef.current && !composerRef.current.contains(event.target)) {
        setTrayOpen(false)
      }
    }
    function handleEscape(event) {
      if (event.key === 'Escape') setTrayOpen(false)
    }
    document.addEventListener('mousedown', handlePointerDown)
    document.addEventListener('keydown', handleEscape, true)
    return () => {
      document.removeEventListener('mousedown', handlePointerDown)
      document.removeEventListener('keydown', handleEscape, true)
    }
  }, [trayOpen])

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

  /**
   * Insert an emoji at the caret and keep the textarea focused (and the tray
   * open) so several emojis can be tapped in a row.
   */
  function insertEmoji(emoji) {
    const input = inputRef.current
    const value = input ? input.value : draft
    const start = input ? input.selectionStart : value.length
    const end = input ? input.selectionEnd : value.length
    setDraft(`${value.slice(0, start)}${emoji}${value.slice(end)}`)
    requestAnimationFrame(() => {
      const node = inputRef.current
      if (!node) return
      node.focus()
      const caret = start + emoji.length
      node.setSelectionRange(caret, caret)
    })
  }

  /** Stickers send straight away as a ``[sticker:<id>]`` message. */
  async function sendSticker(sticker) {
    if (sending) return
    setTrayOpen(false)
    setSending(true)
    try {
      await onSend(stickerMessageBody(sticker.id))
    } finally {
      setSending(false)
    }
  }

  /**
   * Toggle the tray. Re-clicking the same trigger closes it; the other trigger
   * opens the tray already switched to its pane (Emojis / Care Stickers).
   */
  function toggleTray(tab) {
    if (trayOpen && trayTab === tab) {
      setTrayOpen(false)
      return
    }
    setTrayTab(tab)
    setTrayOpen(true)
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

      {typingLabel ? (
        <div className="border-t border-slate-100 bg-slate-50/70 px-4 py-1.5 text-[11px] italic text-slate-400">
          {typingLabel}
        </div>
      ) : null}

      <form
        ref={composerRef}
        onSubmit={submit}
        className="relative flex items-end gap-2 border-t border-slate-100 bg-white px-3 py-3 sm:px-4"
      >
        {trayOpen ? (
          <div className="absolute bottom-full left-2 z-20 mb-2">
            <EmojiTray
              tab={trayTab}
              onTabChange={setTrayTab}
              onPickEmoji={insertEmoji}
              onPickSticker={sendSticker}
            />
          </div>
        ) : null}
        <button
          type="button"
          onClick={() => toggleTray('emoji')}
          aria-label="Insert emoji"
          aria-expanded={trayOpen && trayTab === 'emoji'}
          title="Insert emoji"
          className={`inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border transition ${
            trayOpen && trayTab === 'emoji'
              ? 'border-brand-300 bg-brand-50 text-brand-700'
              : 'border-slate-200 text-slate-500 hover:border-slate-300 hover:bg-slate-50'
          }`}
        >
          <Smile className="h-5 w-5" />
        </button>
        <button
          type="button"
          onClick={() => toggleTray('sticker')}
          aria-label="Send a care sticker"
          aria-expanded={trayOpen && trayTab === 'sticker'}
          title="Send a care sticker"
          className={`inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border transition ${
            trayOpen && trayTab === 'sticker'
              ? 'border-brand-300 bg-brand-50 text-brand-700'
              : 'border-slate-200 text-slate-500 hover:border-slate-300 hover:bg-slate-50'
          }`}
        >
          <Sparkles className="h-5 w-5" />
        </button>
        <textarea
          ref={inputRef}
          value={draft}
          onChange={(event) => {
            setDraft(event.target.value)
            onTyping?.()
          }}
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
