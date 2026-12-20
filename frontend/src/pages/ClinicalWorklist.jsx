import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  ChevronRight,
  ListChecks,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Alert, Card, EmptyState, Phi, Spinner } from '../components/ui'
import { News2Badge, VitalReadingBadge } from '../components/VitalSafetyBadge'
import { formatDateTime } from '../lib/format'
import { NEWS2_RISK_META } from '../lib/news2'

/** Display order for the summary band chips (most acute first). */
const BAND_ORDER = ['high', 'medium', 'low_medium', 'low']

function nameInitials(name = '') {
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

/** Compact, human-readable vitals line for a worklist row. */
function vitalsSummary(item) {
  const parts = []
  if (item.bp_systolic != null || item.bp_diastolic != null) {
    parts.push(`BP ${item.bp_systolic ?? '–'}/${item.bp_diastolic ?? '–'}`)
  }
  if (item.heart_rate != null) parts.push(`HR ${item.heart_rate}`)
  if (item.spo2 != null) parts.push(`SpO₂ ${item.spo2}%`)
  if (item.respiratory_rate != null) parts.push(`RR ${item.respiratory_rate}`)
  if (item.temp_c != null) parts.push(`${item.temp_c}°C`)
  if (item.on_supplemental_oxygen) parts.push('on O₂')
  return parts
}

function BandChip({ band, count }) {
  const meta = NEWS2_RISK_META[band] ?? NEWS2_RISK_META.low
  return (
    <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 shadow-sm">
      <span className={`h-2 w-2 rounded-full ${meta.dot}`} />
      <div>
        <p className="text-lg font-semibold leading-none text-slate-900">{count}</p>
        <p className="mt-0.5 text-[11px] font-medium text-slate-500">{meta.full}</p>
      </div>
    </div>
  )
}

/**
 * Doctor Clinical Worklist — patients ranked by NEWS2 early-warning acuity.
 *
 * One row per patient, most-acute first, so a clinician can see who needs
 * attention before opening any individual chart. Read-only; every row links to
 * the full patient chart.
 */
export default function ClinicalWorklist() {
  const [rows, setRows] = useState([])
  const [summary, setSummary] = useState(null)
  const [onlyEscalations, setOnlyEscalations] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [refreshing, setRefreshing] = useState(false)

  useEffect(() => {
    let active = true

    async function load() {
      setRefreshing(true)
      try {
        const [listRes, summaryRes] = await Promise.all([
          api.get('/worklist/', {
            params: onlyEscalations ? { only_escalations: true } : undefined,
          }),
          api.get('/worklist/summary'),
        ])
        if (!active) return
        setRows(listRes.data)
        setSummary(summaryRes.data)
        setError('')
      } catch (err) {
        if (active) setError(getErrorMessage(err))
      } finally {
        if (active) {
          setLoading(false)
          setRefreshing(false)
        }
      }
    }

    load()
    return () => {
      active = false
    }
  }, [onlyEscalations])

  const escalations = summary?.escalations ?? 0
  const bandCounts = useMemo(() => summary?.by_risk ?? {}, [summary])

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight text-slate-900">
            <ListChecks className="h-5 w-5 text-brand-600" />
            Clinical Worklist
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Patients ranked by NEWS2 early-warning score — most acute first.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setOnlyEscalations((value) => !value)}
            className={`inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-sm font-semibold transition ${
              onlyEscalations
                ? 'border-rose-300 bg-rose-50 text-rose-700'
                : 'border-slate-300 bg-white text-slate-600 hover:bg-slate-50'
            }`}
            aria-pressed={onlyEscalations}
          >
            <AlertTriangle className="h-4 w-4" />
            Escalations only
          </button>
          <button
            type="button"
            onClick={() => setOnlyEscalations((value) => value)}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50 disabled:opacity-60"
            disabled={refreshing}
            aria-label="Refresh worklist"
          >
            {refreshing ? (
              <Spinner className="h-4 w-4 text-brand-600" />
            ) : (
              <RefreshCw className="h-4 w-4" />
            )}
            Refresh
          </button>
        </div>
      </div>

      {error ? <Alert tone="red">{error}</Alert> : null}

      {/* Acuity summary */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 shadow-sm">
          <span className="h-2 w-2 rounded-full bg-slate-400" />
          <div>
            <p className="text-lg font-semibold leading-none text-slate-900">
              {summary?.total ?? rows.length}
            </p>
            <p className="mt-0.5 text-[11px] font-medium text-slate-500">Patients scored</p>
          </div>
        </div>
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50/60 px-3.5 py-2.5 shadow-sm">
          <AlertTriangle className="h-4 w-4 text-rose-500" />
          <div>
            <p className="text-lg font-semibold leading-none text-rose-600">{escalations}</p>
            <p className="mt-0.5 text-[11px] font-medium text-slate-500">Escalations</p>
          </div>
        </div>
        {BAND_ORDER.map((band) => (
          <BandChip key={band} band={band} count={bandCounts[band] ?? 0} />
        ))}
      </div>

      <Card>
        {loading ? (
          <div className="flex items-center justify-center gap-2 px-5 py-16 text-sm text-slate-500">
            <Spinner className="h-4 w-4 text-brand-600" />
            Loading worklist…
          </div>
        ) : rows.length === 0 ? (
          <EmptyState
            icon={onlyEscalations ? ShieldCheck : ListChecks}
            title={onlyEscalations ? 'No active escalations' : 'No vitals on file yet'}
            description={
              onlyEscalations
                ? 'Every patient’s latest NEWS2 score is within the routine-monitoring band.'
                : 'Record vitals against an encounter and patients will appear here ranked by acuity.'
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] border-collapse text-left">
              <thead>
                <tr className="border-b border-slate-100 text-[11px] uppercase tracking-wide text-slate-400">
                  <th className="px-5 py-3 font-semibold">Patient</th>
                  <th className="px-5 py-3 font-semibold">NEWS2</th>
                  <th className="px-5 py-3 font-semibold">Latest vitals</th>
                  <th className="px-5 py-3 font-semibold">Clinical safety</th>
                  <th className="px-5 py-3 font-semibold">Recorded</th>
                  <th className="px-5 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {rows.map((item) => (
                  <tr
                    key={item.patient_id}
                    className={`transition hover:bg-slate-50 ${
                      item.escalation ? 'bg-rose-50/30' : ''
                    }`}
                  >
                    <td className="px-5 py-3">
                      <Link
                        to={`/patients/${item.patient_id}`}
                        className="flex items-center gap-3"
                      >
                        <span className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-50 text-xs font-semibold text-brand-700">
                          {nameInitials(item.patient_name)}
                        </span>
                        <span className="min-w-0">
                          <span className="block truncate text-sm font-medium text-slate-800">
                            <Phi>{item.patient_name}</Phi>
                          </span>
                          <span className="block truncate font-mono text-[11px] text-slate-400">
                            <Phi>{item.patient_mrn}</Phi>
                          </span>
                        </span>
                      </Link>
                    </td>
                    <td className="px-5 py-3">
                      <div className="flex flex-col items-start gap-1">
                        <News2Badge reading={item} />
                        <span
                          className="max-w-[190px] text-[11px] leading-tight text-slate-500"
                          title={item.news2?.response}
                        >
                          {item.news2?.response}
                        </span>
                      </div>
                    </td>
                    <td className="px-5 py-3">
                      <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600">
                        {vitalsSummary(item).map((part) => (
                          <span key={part}>{part}</span>
                        ))}
                        {vitalsSummary(item).length === 0 ? (
                          <span className="text-slate-400">No measurements</span>
                        ) : null}
                      </div>
                      {item.news2?.partial ? (
                        <p className="mt-1 text-[10px] italic text-amber-600">
                          Partial reading ({item.news2.unscored.length} missing)
                        </p>
                      ) : null}
                    </td>
                    <td className="px-5 py-3">
                      <VitalReadingBadge reading={item} />
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-500">
                      {formatDateTime(item.recorded_at)}
                      <span className="mt-0.5 block text-[10px] capitalize text-slate-400">
                        encounter {item.encounter_status ?? 'open'}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Link
                        to={`/patients/${item.patient_id}`}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-semibold text-slate-600 transition hover:border-brand-300 hover:text-brand-700"
                      >
                        Open chart
                        <ChevronRight className="h-3.5 w-3.5" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <p className="text-xs text-slate-400">
        NEWS2 aggregates seven physiological parameters into a 0–20 early-warning
        score: 0–4 low, any single parameter scoring 3 → low-medium, 5–6 medium,
        7+ high. Scores are shown for the patient’s most recent recorded reading.
      </p>
    </div>
  )
}
