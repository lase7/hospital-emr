import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  BedDouble,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ClipboardSignature,
  ClipboardList,
  Clock,
  Pill,
  RefreshCw,
  ShieldAlert,
  UserRound,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Alert, Badge, Card, CardHeader, EmptyState, Phi, Spinner } from '../components/ui'
import { News2Badge } from '../components/VitalSafetyBadge'
import SbarHandoverForm from '../components/SbarHandoverForm'
import { formatDateTime } from '../lib/format'
import { NEWS2_RISK_META } from '../lib/news2'
import { SBAR_FIELDS, shiftLabel } from '../lib/nursing'

function initials(name = '') {
  return (
    name
      .split(' ')
      .filter(Boolean)
      .map((part) => part[0])
      .slice(0, 2)
      .join('')
      .toUpperCase() || '??'
  )
}

function SummaryChip({ icon: Icon, label, value, tone = 'slate', pulse = false }) {
  const tones = {
    slate: 'border-slate-200 bg-white text-slate-900',
    rose: 'border-rose-200 bg-rose-50/60 text-rose-600',
    amber: 'border-amber-200 bg-amber-50/60 text-amber-600',
    brand: 'border-brand-200 bg-brand-50/60 text-brand-700',
  }
  const iconTones = {
    slate: 'text-slate-400',
    rose: 'text-rose-500',
    amber: 'text-amber-500',
    brand: 'text-brand-500',
  }
  return (
    <div
      className={`flex items-center gap-2.5 rounded-xl border px-3.5 py-2.5 shadow-sm ${tones[tone] ?? tones.slate}`}
    >
      <Icon className={`h-4 w-4 shrink-0 ${iconTones[tone] ?? iconTones.slate} ${pulse ? 'animate-pulse' : ''}`} />
      <div>
        <p className="text-lg font-semibold leading-none">{value}</p>
        <p className="mt-0.5 text-[11px] font-medium text-slate-500">{label}</p>
      </div>
    </div>
  )
}

/** One ward-board patient row, ranked by acuity. */
function WardRow({ row, onHandover }) {
  const meta = NEWS2_RISK_META[row.news2_risk] ?? NEWS2_RISK_META.low
  return (
    <li
      className={`px-5 py-4 transition hover:bg-slate-50/60 ${
        row.escalation ? 'bg-rose-50/30' : ''
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <span
            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${
              row.escalation ? 'bg-rose-100 text-rose-700' : 'bg-brand-50 text-brand-700'
            }`}
          >
            {initials(row.patient_name)}
          </span>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Link
                to={`/patients/${row.patient_id}`}
                className="truncate text-sm font-semibold text-slate-800 hover:text-brand-700"
              >
                <Phi>{row.patient_name}</Phi>
              </Link>
              <News2Badge news2={row.news2} />
              {row.escalation ? (
                <Badge tone="red" title={row.news2?.response}>
                  <AlertTriangle className="h-3 w-3" />
                  Escalate
                </Badge>
              ) : null}
              {row.has_unacknowledged_handover ? (
                <Badge tone="amber" title="A shift handover is awaiting sign-off">
                  <ClipboardSignature className="h-3 w-3" />
                  Handover pending
                </Badge>
              ) : null}
            </div>
            <p className="mt-0.5 font-mono text-[11px] text-slate-400">
              <Phi>{row.patient_mrn}</Phi>
            </p>

            <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
              <span className="inline-flex items-center gap-1">
                <span className={`h-1.5 w-1.5 rounded-full ${meta.dot}`} />
                {meta.full}
              </span>
              <span className="inline-flex items-center gap-1">
                <Pill className="h-3.5 w-3.5 text-slate-400" />
                {row.active_medication_count} active med
                {row.active_medication_count === 1 ? '' : 's'}
              </span>
              <span className="inline-flex items-center gap-1" title="Last recorded dose">
                <Clock className="h-3.5 w-3.5 text-slate-400" />
                {row.last_medication_administered_at
                  ? `Last dose ${formatDateTime(row.last_medication_administered_at)}`
                  : 'No dose recorded'}
              </span>
            </div>

            {row.has_allergies ? (
              <div className="mt-2 inline-flex items-start gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-xs text-rose-700">
                <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>
                  <span className="font-semibold">Allergy:</span> <Phi>{row.allergies}</Phi>
                </span>
              </div>
            ) : null}
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <button
            type="button"
            onClick={() => onHandover(row)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:border-brand-300 hover:text-brand-700"
          >
            <ClipboardSignature className="h-3.5 w-3.5" />
            Handover
          </button>
          <Link
            to={`/patients/${row.patient_id}`}
            className="inline-flex items-center gap-1 rounded-lg bg-brand-600 px-2.5 py-1.5 text-xs font-semibold text-white transition hover:bg-brand-700"
          >
            Open chart
            <ChevronRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>
    </li>
  )
}

function HandoverCard({ handover, onAcknowledge, acknowledging }) {
  const [open, setOpen] = useState(false)
  const acknowledged = handover.is_acknowledged
  return (
    <li className="px-4 py-3.5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-semibold text-slate-800">
              <Phi>{handover.patient_name ?? 'Patient'}</Phi>
            </span>
            <Badge tone="neutral">{shiftLabel(handover.shift)}</Badge>
            {acknowledged ? (
              <Badge tone="green">
                <CheckCircle2 className="h-3 w-3" />
                Signed off
              </Badge>
            ) : (
              <Badge tone="amber">
                <Clock className="h-3 w-3" />
                Awaiting sign-off
              </Badge>
            )}
          </div>
          <p className="mt-0.5 text-[11px] text-slate-400">
            by <Phi>{handover.author_name ?? 'Unknown'}</Phi> ·{' '}
            {formatDateTime(handover.created_at)}
          </p>
        </div>
        <button
          type="button"
          onClick={() => setOpen((value) => !value)}
          className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-600"
          aria-label={open ? 'Collapse handover' : 'Expand handover'}
        >
          {open ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
        </button>
      </div>

      {open ? (
        <dl className="mt-2 space-y-1.5 rounded-lg border border-slate-100 bg-slate-50/60 px-3 py-2.5">
          {SBAR_FIELDS.map((field) => (
            <div key={field.key} className="flex gap-2 text-xs">
              <dt className="flex h-4 w-4 shrink-0 items-center justify-center rounded bg-brand-100 text-[10px] font-bold text-brand-700">
                {field.letter}
              </dt>
              <dd className="text-slate-600">{handover[field.key]}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <p className="mt-1 truncate text-xs text-slate-500">
          <span className="font-semibold text-slate-500">S:</span> {handover.situation}
        </p>
      )}

      {!acknowledged ? (
        <button
          type="button"
          onClick={() => onAcknowledge(handover)}
          disabled={acknowledging === handover.id}
          className="mt-2 inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50 px-2.5 py-1.5 text-xs font-semibold text-emerald-700 transition hover:bg-emerald-100 disabled:opacity-60"
        >
          {acknowledging === handover.id ? (
            <Spinner className="h-3.5 w-3.5 text-emerald-700" />
          ) : (
            <CheckCircle2 className="h-3.5 w-3.5" />
          )}
          Acknowledge
        </button>
      ) : handover.acknowledged_at ? (
        <p className="mt-2 text-[11px] text-emerald-600">
          Acknowledged by <Phi>{handover.acknowledged_by_name ?? 'Unknown'}</Phi> ·{' '}
          {formatDateTime(handover.acknowledged_at)}
        </p>
      ) : null}
    </li>
  )
}

/**
 * Nursing Ward Board — the nurse's first screen.
 *
 * Every admitted/active patient (open encounter) in one view, ranked by NEWS2
 * acuity, each row bundling the head-to-toe picture a ward nurse needs: acuity,
 * allergies, medication load, last dose and any handover still awaiting
 * sign-off. The side panel carries the SBAR shift handovers to acknowledge.
 */
export default function NursingWardBoard() {
  const [rows, setRows] = useState([])
  const [handovers, setHandovers] = useState([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [showOnlyPending, setShowOnlyPending] = useState(false)
  const [acknowledging, setAcknowledging] = useState(null)
  const [handoverFor, setHandoverFor] = useState(null)

  const load = useCallback(async () => {
    setRefreshing(true)
    try {
      const [boardRes, handoverRes] = await Promise.all([
        api.get('/nursing/ward-board'),
        api.get('/nursing/handovers', { params: { limit: 50 } }),
      ])
      setRows(boardRes.data)
      setHandovers(handoverRes.data)
      setError('')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  async function handleAcknowledge(handover) {
    setAcknowledging(handover.id)
    try {
      await api.patch(`/nursing/handovers/${handover.id}/acknowledge`)
      await load()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setAcknowledging(null)
    }
  }

  const stats = useMemo(() => {
    return {
      total: rows.length,
      escalations: rows.filter((row) => row.escalation).length,
      allergies: rows.filter((row) => row.has_allergies).length,
      pending: handovers.filter((handover) => !handover.is_acknowledged).length,
    }
  }, [rows, handovers])

  const visibleHandovers = useMemo(
    () =>
      showOnlyPending
        ? handovers.filter((handover) => !handover.is_acknowledged)
        : handovers,
    [handovers, showOnlyPending],
  )

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight text-slate-900">
            <BedDouble className="h-5 w-5 text-brand-600" />
            Nursing Ward Board
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Admitted patients ranked by NEWS2 acuity — most acute first — with
            allergies, medication load and shift handovers at a glance.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          disabled={refreshing}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50 disabled:opacity-60"
          aria-label="Refresh ward board"
        >
          {refreshing ? (
            <Spinner className="h-4 w-4 text-brand-600" />
          ) : (
            <RefreshCw className="h-4 w-4" />
          )}
          Refresh
        </button>
      </div>

      {error ? <Alert tone="red">{error}</Alert> : null}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <SummaryChip icon={BedDouble} label="Patients on ward" value={stats.total} tone="slate" />
        <SummaryChip
          icon={AlertTriangle}
          label="Escalations"
          value={stats.escalations}
          tone="rose"
          pulse={stats.escalations > 0}
        />
        <SummaryChip
          icon={ShieldAlert}
          label="Allergy alerts"
          value={stats.allergies}
          tone="rose"
        />
        <SummaryChip
          icon={ClipboardSignature}
          label="Handovers pending"
          value={stats.pending}
          tone="amber"
          pulse={stats.pending > 0}
        />
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Ward board */}
        <div className="lg:col-span-2">
          <Card>
            <CardHeader
              icon={ClipboardList}
              title="Ward board"
              subtitle={`${rows.length} patient${rows.length === 1 ? '' : 's'} · acuity-ranked`}
            />
            {loading ? (
              <div className="flex items-center justify-center gap-2 px-5 py-16 text-sm text-slate-500">
                <Spinner className="h-4 w-4 text-brand-600" />
                Loading ward board…
              </div>
            ) : rows.length === 0 ? (
              <EmptyState
                icon={BedDouble}
                title="No patients on the ward"
                description="Patients with an open encounter will appear here, ranked by acuity."
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {rows.map((row) => (
                  <WardRow
                    key={row.patient_id}
                    row={row}
                    onHandover={(target) =>
                      setHandoverFor({
                        patientId: target.patient_id,
                        patientName: target.patient_name,
                      })
                    }
                  />
                ))}
              </ul>
            )}
          </Card>
        </div>

        {/* Shift handovers */}
        <div className="lg:col-span-1">
          <Card>
            <CardHeader
              icon={ClipboardSignature}
              title="Shift handovers"
              subtitle="SBAR notes awaiting sign-off stay flagged on the board"
              action={
                <button
                  type="button"
                  onClick={() => setShowOnlyPending((value) => !value)}
                  className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                    showOnlyPending
                      ? 'border-amber-300 bg-amber-50 text-amber-700'
                      : 'border-slate-300 bg-white text-slate-600 hover:bg-slate-50'
                  }`}
                  aria-pressed={showOnlyPending}
                >
                  Awaiting
                </button>
              }
            />
            {loading ? (
              <div className="flex items-center justify-center gap-2 px-4 py-12 text-sm text-slate-500">
                <Spinner className="h-4 w-4 text-brand-600" />
                Loading…
              </div>
            ) : visibleHandovers.length === 0 ? (
              <EmptyState
                icon={ClipboardSignature}
                title={showOnlyPending ? 'Nothing awaiting sign-off' : 'No handovers yet'}
                description={
                  showOnlyPending
                    ? 'Every handover on the ward has been acknowledged.'
                    : 'Write an SBAR handover from a patient row to start the log.'
                }
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {visibleHandovers.map((handover) => (
                  <HandoverCard
                    key={handover.id}
                    handover={handover}
                    onAcknowledge={handleAcknowledge}
                    acknowledging={acknowledging}
                  />
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>

      <p className="text-xs text-slate-400">
        Ward board lists every patient with an open encounter, ranked by their
        latest NEWS2 early-warning score. A refused or held dose recorded on the
        eMAR must carry a clinical reason; an SBAR handover stays pending until
        the incoming shift acknowledges it.
      </p>

      <SbarHandoverForm
        open={Boolean(handoverFor)}
        onClose={() => setHandoverFor(null)}
        patientId={handoverFor?.patientId}
        patientName={handoverFor?.patientName}
        onCreated={load}
      />
    </div>
  )
}
