import { useCallback, useEffect, useState } from 'react'
import {
  ChevronDown,
  ChevronRight,
  History,
  Pill,
  RefreshCw,
  Syringe,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Alert, Badge, Card, CardHeader, EmptyState, Phi, Spinner } from './ui'
import RecordDoseModal from './RecordDoseModal'
import { formatDateTime } from '../lib/format'
import { MED_STATUS_META } from '../lib/nursing'

function StatusPill({ status }) {
  const meta = MED_STATUS_META[status] ?? MED_STATUS_META.given
  return (
    <Badge tone={meta.tone}>
      <span className={`h-1.5 w-1.5 rounded-full ${meta.dot}`} />
      {meta.label}
    </Badge>
  )
}

function AdministrationRow({ entry }) {
  return (
    <li className="flex items-start gap-3 px-3 py-2">
      <span className="mt-1.5">
        <StatusPill status={entry.status} />
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-xs text-slate-600">
          {entry.dose_given ? (
            <span className="font-medium text-slate-700">{entry.dose_given}</span>
          ) : (
            <span className="text-slate-400">No dose administered</span>
          )}
          <span className="text-slate-400"> · {formatDateTime(entry.administered_at)}</span>
        </p>
        {entry.notes ? (
          <p className="mt-0.5 text-xs italic text-slate-500">“{entry.notes}”</p>
        ) : null}
        <p className="mt-0.5 text-[11px] text-slate-400">
          by <Phi>{entry.administered_by_name ?? 'Unknown'}</Phi>
        </p>
      </div>
    </li>
  )
}

function PrescriptionRow({ entry, onRecord, expanded, onToggleHistory }) {
  const rx = entry.prescription
  return (
    <li className="px-5 py-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
              <Pill className="h-4 w-4" />
            </span>
            <span className="text-sm font-semibold text-slate-800">
              {rx.medication_name}
            </span>
            {entry.last_status ? <StatusPill status={entry.last_status} /> : null}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {[rx.dosage, rx.frequency, rx.duration_days ? `${rx.duration_days}d` : null]
              .filter(Boolean)
              .join(' · ') || 'No dosage / frequency recorded'}
          </p>
          <p className="mt-0.5 text-[11px] text-slate-400">
            {entry.last_administered_at
              ? `Last recorded ${formatDateTime(entry.last_administered_at)}`
              : 'No doses recorded yet'}
            {entry.administrations.length
              ? ` · ${entry.administrations.length} event${entry.administrations.length === 1 ? '' : 's'}`
              : ''}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <button
            type="button"
            onClick={onToggleHistory}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:border-brand-300 hover:text-brand-700"
          >
            <History className="h-3.5 w-3.5" />
            History
            {expanded ? (
              <ChevronDown className="h-3.5 w-3.5" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5" />
            )}
          </button>
          <button
            type="button"
            onClick={onRecord}
            className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-2.5 py-1.5 text-xs font-semibold text-white transition hover:bg-brand-700"
          >
            <Syringe className="h-3.5 w-3.5" />
            Record dose
          </button>
        </div>
      </div>

      {expanded ? (
        entry.administrations.length === 0 ? (
          <p className="mt-2 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-400">
            No dose events recorded for this medication yet.
          </p>
        ) : (
          <ul className="mt-2 divide-y divide-slate-100 rounded-lg border border-slate-100 bg-slate-50/60">
            {entry.administrations.map((administration) => (
              <AdministrationRow key={administration.id} entry={administration} />
            ))}
          </ul>
        )
      ) : null}
    </li>
  )
}

/**
 * The eMAR (electronic Medication Administration Record) tab on the patient
 * chart: every active prescription with its dose history, and a one-click
 * "record dose" action for the nurse. Only *active* prescriptions (those on an
 * open encounter) are shown, matching the backend contract.
 */
export default function EmarSection({ patientId, onRecorded }) {
  const [entries, setEntries] = useState([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [expanded, setExpanded] = useState(() => new Set())
  const [selected, setSelected] = useState(null)

  const load = useCallback(async () => {
    setRefreshing(true)
    try {
      const { data } = await api.get(`/patients/${patientId}/emar`)
      setEntries(data)
      setError('')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [patientId])

  useEffect(() => {
    setLoading(true)
    load()
  }, [load])

  function toggleHistory(id) {
    setExpanded((previous) => {
      const next = new Set(previous)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  async function handleRecorded() {
    await load()
    onRecorded?.()
  }

  const activeCount = entries.length
  const lastDoses = entries.filter((entry) => entry.last_administered_at).length

  return (
    <>
      <Card>
        <CardHeader
          icon={Syringe}
          title="Medication administration (eMAR)"
          subtitle={
            loading
              ? 'Loading active medications…'
              : `${activeCount} active medication${activeCount === 1 ? '' : 's'} · ${lastDoses} with a recorded dose`
          }
          action={
            <button
              type="button"
              onClick={load}
              disabled={refreshing}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50 disabled:opacity-60"
              aria-label="Refresh eMAR"
            >
              {refreshing ? (
                <Spinner className="h-3.5 w-3.5 text-brand-600" />
              ) : (
                <RefreshCw className="h-3.5 w-3.5" />
              )}
              Refresh
            </button>
          }
        />
        {error ? (
          <div className="px-5 py-4">
            <Alert tone="red">{error}</Alert>
          </div>
        ) : loading ? (
          <div className="flex items-center justify-center gap-2 px-5 py-12 text-sm text-slate-500">
            <Spinner className="h-4 w-4 text-brand-600" />
            Loading eMAR…
          </div>
        ) : entries.length === 0 ? (
          <EmptyState
            icon={Syringe}
            title="No active medications"
            description="Medications prescribed on an open encounter appear here for administration recording."
          />
        ) : (
          <ul className="divide-y divide-slate-100">
            {entries.map((entry) => (
              <PrescriptionRow
                key={entry.prescription.id}
                entry={entry}
                expanded={expanded.has(entry.prescription.id)}
                onToggleHistory={() => toggleHistory(entry.prescription.id)}
                onRecord={() => setSelected(entry.prescription)}
              />
            ))}
          </ul>
        )}
      </Card>

      <RecordDoseModal
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        patientId={patientId}
        prescription={selected}
        onRecorded={handleRecorded}
      />
    </>
  )
}
