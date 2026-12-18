import { CloudRain, Moon, Sparkles, Sun, Waves } from 'lucide-react'

/**
 * Shared metadata for the Daily Mood & Spirit Check-In (Stage 3).
 *
 * One source of truth for the mood set so the patient widget, the history
 * strip and the staff triage rail all agree. ``flagged`` moods are the ones
 * that earn a smart support response (matched scripture + suggested lounge)
 * and can be escalated to the care team / chaplain.
 */
export const MOODS = [
  { key: 'peaceful', label: 'Peaceful', icon: Sun },
  { key: 'hopeful', label: 'Hopeful', icon: Sparkles },
  { key: 'tired', label: 'Tired', icon: Moon, flagged: true },
  { key: 'lonely', label: 'Lonely', icon: CloudRain, flagged: true },
  { key: 'overwhelmed', label: 'Overwhelmed', icon: Waves, flagged: true },
]

export const MOOD_BY_KEY = Object.fromEntries(MOODS.map((mood) => [mood.key, mood]))

/** Tone used by the <Badge /> component for each mood. */
export const MOOD_BADGE_TONE = {
  peaceful: 'green',
  hopeful: 'brand',
  tired: 'amber',
  lonely: 'blue',
  overwhelmed: 'red',
}

/** Selected/unselected styling for a mood button. */
export const MOOD_STYLES = {
  peaceful: {
    selected: 'border-emerald-300 bg-emerald-50 text-emerald-700',
    icon: 'text-emerald-500',
  },
  hopeful: {
    selected: 'border-brand-300 bg-brand-50 text-brand-700',
    icon: 'text-brand-500',
  },
  tired: {
    selected: 'border-amber-300 bg-amber-50 text-amber-700',
    icon: 'text-amber-500',
  },
  lonely: {
    selected: 'border-sky-300 bg-sky-50 text-sky-700',
    icon: 'text-sky-500',
  },
  overwhelmed: {
    selected: 'border-rose-300 bg-rose-50 text-rose-700',
    icon: 'text-rose-500',
  },
}

export function moodLabel(key) {
  return MOOD_BY_KEY[key]?.label ?? 'Mood'
}

export function moodBadgeTone(key) {
  return MOOD_BADGE_TONE[key] ?? 'neutral'
}

/** Icon background classes used by the staff triage rail. */
export const MOOD_ROW_STYLES = {
  peaceful: { bg: 'bg-emerald-50 text-emerald-600' },
  hopeful: { bg: 'bg-brand-50 text-brand-600' },
  tired: { bg: 'bg-amber-50 text-amber-600' },
  lonely: { bg: 'bg-sky-50 text-sky-600' },
  overwhelmed: { bg: 'bg-rose-50 text-rose-600' },
}
