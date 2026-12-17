/** Small platform helpers (kept separate so components stay fast-refresh clean). */

/** True when running on an Apple platform (affects the shortcut hint). */
export function isApplePlatform() {
  if (typeof navigator === 'undefined') return false
  return /Mac|iPhone|iPad|iPod/.test(navigator.platform || navigator.userAgent || '')
}

/** Human-readable label for the ⌘K / Ctrl+K shortcut. */
export function commandShortcutLabel() {
  return isApplePlatform() ? '⌘K' : 'Ctrl K'
}
