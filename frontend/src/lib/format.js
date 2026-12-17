/** Presentation helpers shared across the app. */

export function formatDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

export function formatDateTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/** Format a monetary amount, defaulting to Nigerian Naira. */
export function formatCurrency(amount, currency = 'NGN') {
  if (amount == null) return '—'
  const value = Number(amount)
  if (Number.isNaN(value)) return '—'
  try {
    return new Intl.NumberFormat(undefined, {
      style: 'currency',
      currency,
      maximumFractionDigits: 2,
    }).format(value)
  } catch {
    return `${currency} ${value.toFixed(2)}`
  }
}

/** Whole-years age from an ISO date-of-birth string. */
export function calculateAge(dob) {
  if (!dob) return null
  const birth = new Date(dob)
  if (Number.isNaN(birth.getTime())) return null
  const now = new Date()
  let age = now.getFullYear() - birth.getFullYear()
  const monthDiff = now.getMonth() - birth.getMonth()
  if (monthDiff < 0 || (monthDiff === 0 && now.getDate() < birth.getDate())) {
    age -= 1
  }
  return age
}

export function patientName(patient) {
  if (!patient) return 'Unknown patient'
  return `${patient.first_name} ${patient.last_name}`.trim()
}

export function initials(patient) {
  if (!patient) return '??'
  const first = patient.first_name?.[0] ?? ''
  const last = patient.last_name?.[0] ?? ''
  return `${first}${last}`.toUpperCase() || '??'
}

/** True when a free-text allergy field represents a real allergy. */
export function hasAllergies(value) {
  if (!value) return false
  const normalised = value.trim().toLowerCase()
  return !['', 'none', 'none known', 'n/a', 'na', 'nil', 'no known allergies'].includes(
    normalised,
  )
}

/** True when `value` parses to a date/time at or after "now". */
export function isFuture(value) {
  if (!value) return false
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return false
  return date.getTime() >= Date.now()
}
