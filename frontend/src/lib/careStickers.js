/**
 * Care & Encouragement — the messaging expression registry shared by the
 * patient portal and the staff desk.
 *
 * Stickers are authored as raw SVG markup strings so this stays a plain,
 * JSX-free `.js` module that both the composer and the message renderer can
 * import. A `__uid__` token is substituted at paint time with a per-instance
 * id, so the gradient/mask defs never collide when the same sticker appears in
 * a thread (or is listed in the picker) more than once.
 *
 * Each sticker's `tone` maps to a Tailwind palette key that the UI uses to tint
 * the surrounding card; the full class strings live in the components so
 * Tailwind can statically extract them.
 */

export const CARE_STICKERS = [
  {
    id: 'sending-strength',
    label: 'Sending Strength',
    tone: 'rose',
    svg: `<svg viewBox="0 0 96 96" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="__uid__bg" x1="12" y1="10" x2="84" y2="86" gradientUnits="userSpaceOnUse">
      <stop stop-color="#fda4af"/>
      <stop offset="1" stop-color="#e11d48"/>
    </linearGradient>
  </defs>
  <circle cx="48" cy="48" r="44" fill="url(#__uid__bg)"/>
  <circle cx="33" cy="29" r="17" fill="#ffffff" opacity="0.16"/>
  <circle cx="48" cy="48" r="43" fill="none" stroke="#ffffff" stroke-width="2" opacity="0.35"/>
  <circle cx="38" cy="50" r="11.5" fill="#ffffff"/>
  <circle cx="54" cy="50" r="11.5" fill="#ffffff"/>
  <path d="M27.5 52h41L48 79z" fill="#ffffff"/>
  <circle cx="39.5" cy="53" r="8" fill="#fb7185"/>
  <circle cx="52.5" cy="53" r="8" fill="#fb7185"/>
  <path d="M33.5 55h29L48 74z" fill="#fb7185"/>
  <path d="M60 22L48 40l9 0-10 17 18-20-11 0z" fill="#fde047" stroke="#f59e0b" stroke-width="2" stroke-linejoin="round"/>
  <circle cx="72" cy="64" r="2.6" fill="#ffffff" opacity="0.85"/>
  <circle cx="25" cy="63" r="2" fill="#ffffff" opacity="0.7"/>
</svg>`,
  },
  {
    id: 'praying-for-you',
    label: 'Praying for You',
    tone: 'violet',
    svg: `<svg viewBox="0 0 96 96" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="__uid__bg" x1="12" y1="10" x2="84" y2="86" gradientUnits="userSpaceOnUse">
      <stop stop-color="#c4b5fd"/>
      <stop offset="1" stop-color="#6d28d9"/>
    </linearGradient>
  </defs>
  <circle cx="48" cy="48" r="44" fill="url(#__uid__bg)"/>
  <circle cx="33" cy="29" r="17" fill="#ffffff" opacity="0.16"/>
  <circle cx="48" cy="48" r="43" fill="none" stroke="#ffffff" stroke-width="2" opacity="0.35"/>
  <circle cx="42" cy="40" r="7" fill="#fde68a"/>
  <circle cx="56" cy="40" r="7" fill="#fde68a"/>
  <path d="M35 42h28L49 56z" fill="#fde68a"/>
  <path d="M26 54c0 15 10 24 22 24s22-9 22-24" fill="none" stroke="#ffffff" stroke-width="7" stroke-linecap="round"/>
  <path d="M26 54l-5 11" fill="none" stroke="#ffffff" stroke-width="7" stroke-linecap="round"/>
  <path d="M70 54l5 11" fill="none" stroke="#ffffff" stroke-width="7" stroke-linecap="round"/>
  <circle cx="72" cy="31" r="2.4" fill="#ffffff" opacity="0.85"/>
  <circle cx="24" cy="35" r="2" fill="#ffffff" opacity="0.7"/>
</svg>`,
  },
  {
    id: 'one-day-at-a-time',
    label: 'One Day at a Time',
    tone: 'sky',
    svg: `<svg viewBox="0 0 96 96" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="__uid__bg" x1="12" y1="10" x2="84" y2="86" gradientUnits="userSpaceOnUse">
      <stop stop-color="#7dd3fc"/>
      <stop offset="1" stop-color="#0369a1"/>
    </linearGradient>
  </defs>
  <circle cx="48" cy="48" r="44" fill="url(#__uid__bg)"/>
  <circle cx="33" cy="29" r="17" fill="#ffffff" opacity="0.16"/>
  <circle cx="48" cy="48" r="43" fill="none" stroke="#ffffff" stroke-width="2" opacity="0.35"/>
  <rect x="26" y="30" width="44" height="42" rx="9" fill="#ffffff"/>
  <path d="M26 39h44v-1a9 9 0 0 0-9-9H35a9 9 0 0 0-9 9z" fill="#0284c7"/>
  <rect x="26" y="39" width="44" height="6" fill="#0284c7"/>
  <line x1="37" y1="24" x2="37" y2="35" stroke="#e0f2fe" stroke-width="4.5" stroke-linecap="round"/>
  <line x1="59" y1="24" x2="59" y2="35" stroke="#e0f2fe" stroke-width="4.5" stroke-linecap="round"/>
  <circle cx="36" cy="53" r="2.4" fill="#bae6fd"/>
  <circle cx="48" cy="53" r="2.4" fill="#bae6fd"/>
  <circle cx="60" cy="53" r="2.4" fill="#bae6fd"/>
  <path d="M36 64l7 7 15-17" fill="none" stroke="#22c55e" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round"/>
</svg>`,
  },
  {
    id: 'proud-of-you',
    label: 'Proud of You!',
    tone: 'amber',
    svg: `<svg viewBox="0 0 96 96" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="__uid__bg" x1="12" y1="10" x2="84" y2="86" gradientUnits="userSpaceOnUse">
      <stop stop-color="#fcd34d"/>
      <stop offset="1" stop-color="#ea580c"/>
    </linearGradient>
  </defs>
  <circle cx="48" cy="48" r="44" fill="url(#__uid__bg)"/>
  <circle cx="33" cy="29" r="17" fill="#ffffff" opacity="0.16"/>
  <circle cx="48" cy="48" r="43" fill="none" stroke="#ffffff" stroke-width="2" opacity="0.35"/>
  <path d="M40 24l8 21-9 6-7-23z" fill="#fb923c"/>
  <path d="M56 24l-8 21 9 6 7-23z" fill="#ea580c"/>
  <circle cx="48" cy="58" r="19" fill="#fef3c7"/>
  <circle cx="48" cy="58" r="19" fill="none" stroke="#f59e0b" stroke-width="3"/>
  <path d="M48 45l3.4 8.4 9 .6-6.9 5.8 2.2 8.7L48 63.7l-7.7 4.8 2.2-8.7-6.9-5.8 9-.6z" fill="#f59e0b"/>
  <circle cx="73" cy="32" r="2.4" fill="#ffffff" opacity="0.85"/>
  <circle cx="24" cy="66" r="2" fill="#ffffff" opacity="0.7"/>
</svg>`,
  },
  {
    id: 'rest-well',
    label: 'Rest & Recover',
    tone: 'indigo',
    svg: `<svg viewBox="0 0 96 96" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="__uid__bg" x1="12" y1="10" x2="84" y2="86" gradientUnits="userSpaceOnUse">
      <stop stop-color="#a5b4fc"/>
      <stop offset="1" stop-color="#4338ca"/>
    </linearGradient>
    <mask id="__uid__moon">
      <rect width="96" height="96" fill="#000000"/>
      <circle cx="45" cy="48" r="25" fill="#ffffff"/>
      <circle cx="59" cy="40" r="22" fill="#000000"/>
    </mask>
  </defs>
  <circle cx="48" cy="48" r="44" fill="url(#__uid__bg)"/>
  <circle cx="33" cy="29" r="17" fill="#ffffff" opacity="0.16"/>
  <circle cx="48" cy="48" r="43" fill="none" stroke="#ffffff" stroke-width="2" opacity="0.35"/>
  <rect width="96" height="96" fill="#fde68a" mask="url(#__uid__moon)"/>
  <path d="M68 26l2 5 5 .6-4 3.4 1.2 5.1L68 37.5l-4.2 2.6 1.2-5.1-4-3.4 5-.6z" fill="#ffffff" opacity="0.9"/>
  <circle cx="72" cy="56" r="2.4" fill="#ffffff" opacity="0.8"/>
  <circle cx="28" cy="32" r="2" fill="#ffffff" opacity="0.7"/>
</svg>`,
  },
  {
    id: 'you-got-this',
    label: "You've Got This",
    tone: 'emerald',
    svg: `<svg viewBox="0 0 96 96" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="__uid__bg" x1="12" y1="10" x2="84" y2="86" gradientUnits="userSpaceOnUse">
      <stop stop-color="#6ee7b7"/>
      <stop offset="1" stop-color="#047857"/>
    </linearGradient>
  </defs>
  <circle cx="48" cy="48" r="44" fill="url(#__uid__bg)"/>
  <circle cx="33" cy="29" r="17" fill="#ffffff" opacity="0.16"/>
  <circle cx="48" cy="48" r="43" fill="none" stroke="#ffffff" stroke-width="2" opacity="0.35"/>
  <circle cx="27" cy="31" r="2.4" fill="#ffffff" opacity="0.85"/>
  <circle cx="71" cy="35" r="2" fill="#ffffff" opacity="0.7"/>
  <path d="M40 52l-13 11 3-17z" fill="#059669"/>
  <path d="M56 52l13 11-3-17z" fill="#059669"/>
  <path d="M48 20c10.5 8 15 21 15 33l-6.5 8.5h-17L33 53c0-12 4.5-25 15-33z" fill="#ffffff"/>
  <circle cx="48" cy="41" r="7.5" fill="#0ea5e9"/>
  <circle cx="48" cy="41" r="4.8" fill="#bae6fd"/>
  <path d="M43 61.5h10l-5 18z" fill="#fb923c"/>
  <path d="M45.5 61.5h5l-2.5 11z" fill="#fde047"/>
</svg>`,
  },
  {
    id: 'big-hug',
    label: 'Virtual Hug',
    tone: 'pink',
    svg: `<svg viewBox="0 0 96 96" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="__uid__bg" x1="12" y1="10" x2="84" y2="86" gradientUnits="userSpaceOnUse">
      <stop stop-color="#f9a8d4"/>
      <stop offset="1" stop-color="#be185d"/>
    </linearGradient>
  </defs>
  <circle cx="48" cy="48" r="44" fill="url(#__uid__bg)"/>
  <circle cx="33" cy="29" r="17" fill="#ffffff" opacity="0.16"/>
  <circle cx="48" cy="48" r="43" fill="none" stroke="#ffffff" stroke-width="2" opacity="0.35"/>
  <circle cx="47" cy="44" r="11.5" fill="#fde68a"/>
  <circle cx="62" cy="44" r="11.5" fill="#fde68a"/>
  <path d="M35.5 46h37L54 72z" fill="#fde68a"/>
  <circle cx="35" cy="52" r="9.5" fill="#ffffff"/>
  <circle cx="48" cy="52" r="9.5" fill="#ffffff"/>
  <path d="M25.5 54h31.5L41.5 76z" fill="#ffffff"/>
  <circle cx="72" cy="66" r="2.4" fill="#ffffff" opacity="0.85"/>
</svg>`,
  },
  {
    id: 'celebrating-win',
    label: 'Celebrating Your Win',
    tone: 'fuchsia',
    svg: `<svg viewBox="0 0 96 96" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="__uid__bg" x1="12" y1="10" x2="84" y2="86" gradientUnits="userSpaceOnUse">
      <stop stop-color="#f0abfc"/>
      <stop offset="1" stop-color="#86198f"/>
    </linearGradient>
  </defs>
  <circle cx="48" cy="48" r="44" fill="url(#__uid__bg)"/>
  <circle cx="33" cy="29" r="17" fill="#ffffff" opacity="0.16"/>
  <circle cx="48" cy="48" r="43" fill="none" stroke="#ffffff" stroke-width="2" opacity="0.35"/>
  <rect x="58" y="22" width="7" height="7" rx="1.6" fill="#fde047" transform="rotate(28 61.5 25.5)"/>
  <rect x="50" y="45" width="7" height="7" rx="1.6" fill="#fb7185" transform="rotate(-18 53.5 48.5)"/>
  <circle cx="72" cy="38" r="4" fill="#7dd3fc"/>
  <circle cx="69" cy="57" r="3.2" fill="#a3e635"/>
  <circle cx="77" cy="27" r="3" fill="#ffffff"/>
  <path d="M62 33l1.8 4.2 4.2 1.8-4.2 1.8L62 45l-1.8-4.2L56 39l4.2-1.8z" fill="#fde047"/>
  <path d="M28 72L40 34l24 24z" fill="#ffffff"/>
  <path d="M35 66l13 13" fill="none" stroke="#d946ef" stroke-width="3" stroke-linecap="round" opacity="0.45"/>
</svg>`,
  },
]

const STICKER_BODY_PATTERN = /^\[sticker:([a-z0-9-]+)\]$/

const STICKERS_BY_ID = new Map(CARE_STICKERS.map((sticker) => [sticker.id, sticker]))

/** The wire format for a sticker-only message: ``[sticker:<id>]``. */
export function stickerMessageBody(id) {
  return `[sticker:${id}]`
}

/** The sticker id encoded in a message body, or ``null`` when not a sticker. */
export function stickerIdFromBody(body) {
  if (typeof body !== 'string') return null
  const match = STICKER_BODY_PATTERN.exec(body.trim())
  return match ? match[1] : null
}

/** Look a sticker up by id (returns ``null`` for anything unknown). */
export function getSticker(id) {
  if (!id) return null
  return STICKERS_BY_ID.get(id) ?? null
}

/**
 * A friendly inbox preview for a raw message body — stickers become e.g.
 * "Sent a sticker: Sending Strength", everything else passes through unchanged.
 */
export function formatMessagePreview(body) {
  if (!body) return body ?? null
  const sticker = getSticker(stickerIdFromBody(body))
  return sticker ? `Sent a sticker: ${sticker.label}` : body
}
