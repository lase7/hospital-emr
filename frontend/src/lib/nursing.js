/**
 * Presentation helpers for the Nurse Workspace (eMAR + SBAR handovers).
 *
 * Mirrors the backend vocabulary (see `backend/routers/emar.py` and
 * `backend/schemas.py`) so the ward board, the eMAR panel and the audit log all
 * agree on wording. Tones map to the shared `<Badge />` tone names.
 */

/** Medication administration statuses recorded on the eMAR. */
export const MED_STATUS_META = {
  given: { label: 'Given', tone: 'green', dot: 'bg-emerald-500' },
  refused: { label: 'Refused', tone: 'red', dot: 'bg-rose-500' },
  held: { label: 'Held', tone: 'amber', dot: 'bg-amber-500' },
  missed: { label: 'Missed', tone: 'neutral', dot: 'bg-slate-400' },
}

export const MED_STATUS_OPTIONS = Object.keys(MED_STATUS_META)

/** Statuses that withhold a scheduled dose, so a clinical reason is required. */
export const MED_STATUS_REASON_REQUIRED = ['refused', 'held']

export function medStatusLabel(status) {
  return MED_STATUS_META[status]?.label ?? status
}

export function medStatusTone(status) {
  return MED_STATUS_META[status]?.tone ?? 'neutral'
}

export function medStatusReasonRequired(status) {
  return MED_STATUS_REASON_REQUIRED.includes(status)
}

/** Nursing shift labels for the SBAR handover. */
export const SHIFT_META = {
  day: { label: 'Day shift' },
  evening: { label: 'Evening shift' },
  night: { label: 'Night shift' },
}

export const SHIFT_OPTIONS = Object.keys(SHIFT_META)

export function shiftLabel(shift) {
  return SHIFT_META[shift]?.label ?? 'Shift'
}

/** The four SBAR letters, with labels + prompts for the handover form. */
export const SBAR_FIELDS = [
  {
    key: 'situation',
    letter: 'S',
    label: 'Situation',
    placeholder: 'What is happening right now with this patient?',
  },
  {
    key: 'background',
    letter: 'B',
    label: 'Background',
    placeholder: 'Relevant history, context and current treatment.',
  },
  {
    key: 'assessment',
    letter: 'A',
    label: 'Assessment',
    placeholder: 'What you think is going on (your clinical impression).',
  },
  {
    key: 'recommendation',
    letter: 'R',
    label: 'Recommendation',
    placeholder: 'What you need the incoming shift to do next.',
  },
]
