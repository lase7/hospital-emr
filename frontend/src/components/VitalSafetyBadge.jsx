import { AlertOctagon, AlertTriangle, CheckCircle2, Gauge } from 'lucide-react'
import { Badge } from './ui'
import { SEVERITY_META, flagsFor, recordSeverity } from '../lib/vitals'
import { NEWS2_RISK_META, formatNews2Value } from '../lib/news2'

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

/**
 * NEWS2 early-warning pill for a vitals reading ("NEWS2 6 · Medium").
 *
 * Accepts either a full `reading` (its embedded `news2` is used) or a bare
 * `news2` breakdown object. Renders nothing when the reading carries no score,
 * so it is safe to drop into tables and cards.
 */
export function News2Badge({ reading, news2, className = '', showBand = true }) {
  const data = news2 ?? reading?.news2
  if (!data) return null
  const meta = NEWS2_RISK_META[data.risk] ?? NEWS2_RISK_META.low
  const title = [
    `${meta.full} — ${data.risk_label} risk (score ${data.score})`,
    data.response,
    data.partial
      ? `Incomplete reading: ${data.unscored.length} parameter(s) not recorded.`
      : null,
  ]
    .filter(Boolean)
    .join('\n')
  return (
    <Badge tone={meta.tone} className={className} title={title}>
      <Gauge className="h-3 w-3" />
      NEWS2 {data.score}
      {showBand ? <span className="font-semibold">{meta.label}</span> : null}
    </Badge>
  )
}

/** Expanded NEWS2 breakdown: every parameter, its value and awarded points. */
export function News2Detail({ reading, className = '' }) {
  const data = reading?.news2
  if (!data) return null
  const meta = NEWS2_RISK_META[data.risk] ?? NEWS2_RISK_META.low
  return (
    <div className={`rounded-lg border border-slate-200 bg-slate-50/60 p-3 ${className}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600">
          <Gauge className="h-3.5 w-3.5" />
          NEWS2 early warning
        </span>
        <Badge tone={meta.tone}>
          {data.score} · {meta.label}
        </Badge>
      </div>
      <p className="mt-1 text-[11px] text-slate-500">{data.response}</p>
      <ul className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 sm:grid-cols-3">
        {data.parameters.map((parameter) => (
          <li
            key={parameter.key}
            className="flex items-center justify-between gap-2 text-[11px]"
          >
            <span className="truncate text-slate-500" title={parameter.label}>
              {parameter.label}
            </span>
            <span
              className={`shrink-0 font-medium ${
                parameter.score > 0 ? 'text-rose-600' : 'text-slate-600'
              }`}
            >
              {formatNews2Value(parameter.key, parameter.value)}
              <span className="ml-1 text-slate-400">({parameter.score})</span>
            </span>
          </li>
        ))}
      </ul>
      {data.partial ? (
        <p className="mt-2 text-[11px] italic text-amber-600">
          Partial reading — {data.unscored.length} parameter(s) not recorded.
        </p>
      ) : null}
    </div>
  )
}
