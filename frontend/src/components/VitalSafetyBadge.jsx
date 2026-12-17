import { AlertOctagon, AlertTriangle, CheckCircle2 } from 'lucide-react'
import { Badge } from './ui'
import { SEVERITY_META, flagsFor, recordSeverity } from '../lib/vitals'

const ICONS = {
  normal: CheckCircle2,
  warning: AlertTriangle,
  critical: AlertOctagon,
}

/**
 * Colour-coded Normal / Warning / Critical pill for a vitals reading.
 *
 * Pass `flags` (a reading's backend flags) to attach a hover tooltip listing
 * the individual clinical-safety messages.
 */
export function VitalSeverityBadge({ severity = 'normal', flags, className = '' }) {
  const meta = SEVERITY_META[severity] ?? SEVERITY_META.normal
  const Icon = ICONS[severity] ?? ICONS.normal
  const messages = flagsFor({ flags })
    .map((flag) => flag.message)
    .join('\n')
  return (
    <Badge
      tone={meta.tone}
      className={className}
      title={messages || undefined}
    >
      <Icon className="h-3 w-3" />
      {meta.label}
    </Badge>
  )
}

/** Convenience wrapper: derives the severity from a reading's own flags. */
export function VitalReadingBadge({ reading, className = '' }) {
  return (
    <VitalSeverityBadge
      severity={recordSeverity(reading)}
      flags={reading?.flags}
      className={className}
    />
  )
}

/** A vertical list of the human-readable flags raised by a reading. */
export function VitalFlagList({ reading }) {
  const flags = flagsFor(reading)
  if (flags.length === 0) return null
  return (
    <ul className="space-y-1">
      {flags.map((flag) => (
        <li
          key={`${flag.field}-${flag.severity}`}
          className={`flex items-start gap-1.5 text-xs ${
            flag.severity === 'critical' ? 'text-rose-600' : 'text-amber-600'
          }`}
        >
          {flag.severity === 'critical' ? (
            <AlertOctagon className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          ) : (
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          )}
          <span>{flag.message}</span>
        </li>
      ))}
    </ul>
  )
}
