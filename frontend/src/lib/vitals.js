/**
 * Clinical-safety helpers shared by the trend charts and safety badges.
 *
 * The backend is the source of truth: every serialised vitals reading carries
 * a `flags` array (see `backend/clinical_safety.py`). These helpers only shape
 * that data for presentational use and never re-implement the clinical rules.
 */
import { formatDate } from './format'

/** Display metadata for each severity level. */
export const SEVERITY_META = {
  normal: { label: 'Normal', tone: 'green' },
  warning: { label: 'Warning', tone: 'amber' },
  critical: { label: 'Critical', tone: 'red' },
}

/** Backend flag `field` -> chart metric key. */
export const FIELD_TO_METRIC = {
  bp_systolic: 'systolic',
  bp_diastolic: 'diastolic',
  heart_rate: 'heartRate',
  temp_c: 'temperature',
  spo2: 'spo2',
}

/**
 * Upper/lower boundaries of the "normal" band for each metric. Used to draw
 * the reference lines on the trend chart (mirrors the backend thresholds).
 */
export const NORMAL_RANGES = {
  systolic: { min: 90, max: 140 },
  diastolic: { min: 60, max: 90 },
  heartRate: { min: 60, max: 100 },
  spo2: { min: 95, max: 100 },
  temperature: { min: 36, max: 38 },
}

/** Safe accessor for a reading's flags. */
export function flagsFor(record) {
  return Array.isArray(record?.flags) ? record.flags : []
}

/** Highest severity across a reading: 'critical' | 'warning' | 'normal'. */
export function recordSeverity(record) {
  const flags = flagsFor(record)
  if (flags.length === 0) return 'normal'
  if (flags.some((flag) => flag.severity === 'critical')) return 'critical'
  return 'warning'
}

/** Severity ('critical' | 'warning' | null) raised for a specific field. */
export function severityForField(record, field) {
  const flag = flagsFor(record).find((item) => item.field === field)
  return flag ? flag.severity : null
}

/** Combine several severities, returning the most severe one. */
export function highestSeverity(...severities) {
  if (severities.includes('critical')) return 'critical'
  if (severities.includes('warning')) return 'warning'
  return 'normal'
}

/** Severity for a group of fields (e.g. the two blood-pressure components). */
export function metricSeverity(record, fields) {
  return highestSeverity(...fields.map((field) => severityForField(record, field)))
}

/**
 * Shape a list of readings for recharts: oldest first, one row per reading,
 * with a short axis label and the raw timestamp for tooltips.
 */
export function buildTrendData(vitals) {
  return [...(vitals ?? [])]
    .filter((record) => record?.recorded_at)
    .sort((a, b) => new Date(a.recorded_at) - new Date(b.recorded_at))
    .map((record) => ({
      id: record.id,
      label: formatDate(record.recorded_at),
      recordedAt: record.recorded_at,
      systolic: record.bp_systolic ?? null,
      diastolic: record.bp_diastolic ?? null,
      heartRate: record.heart_rate ?? null,
      temperature: record.temp_c ?? null,
      spo2: record.spo2 ?? null,
      severity: recordSeverity(record),
    }))
}
