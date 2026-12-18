import {
  Check,
  HeartHandshake,
  MessageCircle,
  ShieldCheck,
} from 'lucide-react'
import { Badge, Card, CardHeader, Phi, Spinner } from './ui'
import { formatDate } from '../lib/format'
import { MOOD_BY_KEY, MOOD_ROW_STYLES, moodBadgeTone, moodLabel } from '../lib/moods'

/** Compact relative timestamp (e.g. "3h", "Jun 5"). */
function shortTime(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const mins = Math.floor((Date.now() - date.getTime()) / 60000)
  if (mins < 1) return 'now'
  if (mins < 60) return `${mins}m`
  const hours = Math.floor(mins / 60)
  if (hours < 24) return `${hours}h`
  const days = Math.floor(hours / 24)
  if (days < 7) return `${days}d`
  return formatDate(value)
}

/**
 * Staff triage-rail card listing shared, unacknowledged mood / spirit check-ins.
 *
 * Patient identity is shown because clinical roles need it to follow up, but
 * every PHI field is wrapped in <Phi> so the global Privacy Mode blurs it on
 * shared workstations. Staff can jump straight into a care-team thread
 * ("Message Patient") or clear the alert ("Acknowledge").
 */
export default function MoodAlertsCard({
  alerts,
  onAcknowledge,
  onMessage,
  acknowledgingId,
  messagingId,
}) {
  return (
    <Card>
      <CardHeader
        icon={HeartHandshake}
        title="Spirit & mood"
        subtitle="Patients who shared how they're feeling"
        action={
          alerts.length > 0 ? (
            <Badge tone="amber">{alerts.length} to follow up</Badge>
          ) : (
            <Badge tone="green">All clear</Badge>
          )
        }
      />
      {alerts.length === 0 ? (
        <div className="flex items-center gap-3 px-5 py-6">
          <ShieldCheck className="h-5 w-5 shrink-0 text-emerald-500" />
          <p className="text-sm text-slate-500">No shared check-ins need attention.</p>
        </div>
      ) : (
        <ul className="divide-y divide-slate-100">
          {alerts.slice(0, 5).map((alert) => {
            const mood = MOOD_BY_KEY[alert.mood]
            const Icon = mood?.icon ?? HeartHandshake
            const styles = MOOD_ROW_STYLES[alert.mood] ?? { bg: 'bg-slate-100 text-slate-600' }
            const busy = acknowledgingId === alert.id || messagingId === alert.id
            return (
              <li key={alert.id} className="px-5 py-3.5">
                <div className="flex items-start gap-3">
                  <span
                    className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${styles.bg}`}
                  >
                    <Icon className="h-4 w-4" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <p className="truncate text-sm font-medium text-slate-800">
                        <Phi>{alert.patient_name ?? 'Patient'}</Phi>
                      </p>
                      <Badge tone={moodBadgeTone(alert.mood)}>{moodLabel(alert.mood)}</Badge>
                    </div>
                    <p className="truncate font-mono text-[11px] text-slate-400">
                      <Phi>{alert.patient_mrn ?? '—'}</Phi>
                      <span className="ml-1.5 font-sans not-italic">{shortTime(alert.created_at)}</span>
                    </p>
                    {alert.note ? (
                      <p className="mt-1 line-clamp-2 text-xs italic text-slate-500">
                        “{alert.note}”
                      </p>
                    ) : null}
                  </div>
                </div>
                <div className="mt-2.5 flex items-center gap-2 pl-11">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onMessage(alert)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-semibold text-slate-600 transition hover:border-brand-300 hover:text-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {messagingId === alert.id ? (
                      <Spinner className="h-3.5 w-3.5" />
                    ) : (
                      <MessageCircle className="h-3.5 w-3.5" />
                    )}
                    Message Patient
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onAcknowledge(alert)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-2.5 py-1.5 text-xs font-semibold text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {acknowledgingId === alert.id ? (
                      <Spinner className="h-3.5 w-3.5" />
                    ) : (
                      <Check className="h-3.5 w-3.5" />
                    )}
                    Acknowledge
                  </button>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </Card>
  )
}
