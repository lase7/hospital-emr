/**
 * Frontend presentation helpers for the NEWS2 early-warning score.
 *
 * The backend already returns a complete `news2` breakdown on every vitals
 * reading (see `backend/news2.py`), so this module only maps those risk bands
 * to labels / tones / ordering — mirroring the `<Badge />` tone names.
 */

export const NEWS2_RISK_META = {
  low: { label: 'Low', full: 'NEWS2 Low', tone: 'green', dot: 'bg-emerald-500' },
  low_medium: {
    label: 'Low-Medium',
    full: 'NEWS2 Low-Medium',
    tone: 'amber',
    dot: 'bg-amber-500',
  },
  medium: { label: 'Medium', full: 'NEWS2 Medium', tone: 'amber', dot: 'bg-amber-500' },
  high: { label: 'High', full: 'NEWS2 High', tone: 'red', dot: 'bg-rose-500' },
}

/** Ascending clinical acuity, for sorting most-critical first. */
export const NEWS2_RISK_ORDER = {
  low: 0,
  low_medium: 1,
  medium: 2,
  high: 3,
}

/** The `news2` object attached to a vitals reading (or `null`). */
export function news2For(record) {
  return record?.news2 ?? null
}

export function news2Risk(record) {
  return record?.news2?.risk ?? null
}

export function news2Meta(record) {
  return NEWS2_RISK_META[news2Risk(record)] ?? null
}

/** True when a reading's NEWS2 band warrants more than routine monitoring. */
export function isNews2Escalation(record) {
  const risk = news2Risk(record)
  return risk === 'low_medium' || risk === 'medium' || risk === 'high'
}

export function news2Order(record) {
  return NEWS2_RISK_ORDER[news2Risk(record)] ?? -1
}

/** Human-readable rendering of a single NEWS2 parameter value. */
export function formatNews2Value(key, value) {
  if (value === null || value === undefined) return '—'
  if (key === 'on_supplemental_oxygen') return value ? 'On oxygen' : 'On air'
  if (key === 'consciousness') {
    if (typeof value === 'string' && value.length > 0) {
      return value.charAt(0).toUpperCase() + value.slice(1)
    }
    return String(value)
  }
  return String(value)
}

/**
 * A faithful mirror of the backend NEWS2 chart, used only for the *live preview*
 * in the vitals form. The authoritative score always comes back from the API on
 * the saved reading — this exists so a clinician sees the band before saving.
 * Kept here (not in a component) so it can be unit-tested alongside the labels.
 */
const SCORERS = {
  respiratory_rate: (v) =>
    v == null ? null : v <= 8 ? 3 : v <= 11 ? 1 : v <= 20 ? 0 : v <= 24 ? 2 : 3,
  spo2: (v) => (v == null ? null : v <= 91 ? 3 : v <= 93 ? 2 : v <= 95 ? 1 : 0),
  on_supplemental_oxygen: (v) => (v ? 2 : 0),
  bp_systolic: (v) =>
    v == null ? null : v <= 90 ? 3 : v <= 100 ? 2 : v <= 110 ? 1 : v <= 219 ? 0 : 3,
  heart_rate: (v) =>
    v == null
      ? null
      : v <= 40
        ? 3
        : v <= 50
          ? 1
          : v <= 90
            ? 0
            : v <= 110
              ? 1
              : v <= 130
                ? 2
                : 3,
  consciousness: (v) =>
    !v || String(v).trim().toLowerCase() === 'alert' ? 0 : 3,
  temp_c: (v) =>
    v == null ? null : v <= 35 ? 3 : v <= 36 ? 1 : v <= 38 ? 0 : v <= 39 ? 1 : 2,
}

/** The seven NEWS2 parameters, in official chart order. */
export const NEWS2_PARAMETERS = [
  { key: 'respiratory_rate', label: 'Respiration rate' },
  { key: 'spo2', label: 'SpO2' },
  { key: 'on_supplemental_oxygen', label: 'Air / oxygen' },
  { key: 'bp_systolic', label: 'Systolic BP' },
  { key: 'heart_rate', label: 'Pulse' },
  { key: 'consciousness', label: 'Consciousness' },
  { key: 'temp_c', label: 'Temperature' },
]

/** Score a plain object of measurements; returns a backend-shaped breakdown. */
export function scoreNews2(values) {
  const parameters = []
  const unscored = []
  for (const spec of NEWS2_PARAMETERS) {
    const value = values[spec.key]
    const score = SCORERS[spec.key](value)
    if (score == null) {
      unscored.push(spec.key)
      continue
    }
    parameters.push({ key: spec.key, label: spec.label, value, score })
  }
  const total = parameters.reduce((sum, parameter) => sum + parameter.score, 0)
  const maxSingle = parameters.reduce(
    (worst, parameter) => Math.max(worst, parameter.score),
    0,
  )
  let risk = 'low'
  if (total >= 7) risk = 'high'
  else if (total >= 5) risk = 'medium'
  else if (maxSingle >= 3) risk = 'low_medium'
  return {
    score: total,
    risk,
    risk_label: NEWS2_RISK_META[risk].label,
    max_single: maxSingle,
    partial: unscored.length > 0,
    unscored,
    parameters,
  }
}
