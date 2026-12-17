import { useEffect, useMemo, useState } from 'react'
import {
  Activity,
  CalendarDays,
  FlaskConical,
  Pill,
  Stethoscope,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Alert, Badge, Card, EmptyState, FullPageLoader, StatusBadge } from '../components/ui'
import VitalTrendChart from '../components/VitalTrendChart'
import { VitalReadingBadge } from '../components/VitalSafetyBadge'
import { formatDate, formatDateTime } from '../lib/format'

const TABS = [
  { key: 'encounters', label: 'Encounters', icon: CalendarDays },
  { key: 'vitals', label: 'Vitals', icon: Activity },
  { key: 'labs', label: 'Lab Results', icon: FlaskConical },
  { key: 'prescriptions', label: 'Prescriptions', icon: Pill },
]

function RxBadge({ status }) {
  return (
    <Badge tone={status === 'dispensed' ? 'green' : 'amber'}>
      {status === 'dispensed' ? 'Dispensed' : 'Pending'}
    </Badge>
  )
}

function TabButton({ active, icon: Icon, label, count, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex items-center gap-2 border-b-2 px-3.5 py-2.5 text-sm font-medium transition ${
        active
          ? 'border-brand-600 text-brand-700'
          : 'border-transparent text-slate-500 hover:text-slate-800'
      }`}
    >
      <Icon className="h-4 w-4" />
      {label}
      <span
        className={`rounded-full px-1.5 text-[11px] ${
          active ? 'bg-brand-50 text-brand-700' : 'bg-slate-100 text-slate-500'
        }`}
      >
        {count}
      </span>
    </button>
  )
}

export default function PortalRecords() {
  const [tab, setTab] = useState('encounters')
  const [encounters, setEncounters] = useState([])
  const [vitals, setVitals] = useState([])
  const [labs, setLabs] = useState([])
  const [prescriptions, setPrescriptions] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const [encRes, vitRes, labRes, rxRes] = await Promise.all([
          api.get('/portal/encounters'),
          api.get('/portal/vitals'),
          api.get('/portal/lab-results'),
          api.get('/portal/prescriptions'),
        ])
        if (!active) return
        setEncounters(encRes.data)
        setVitals(vitRes.data)
        setLabs(labRes.data)
        setPrescriptions(rxRes.data)
        setError('')
      } catch (err) {
        if (active) setError(getErrorMessage(err))
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => {
      active = false
    }
  }, [])

  const counts = useMemo(
    () => ({
      encounters: encounters.length,
      vitals: vitals.length,
      labs: labs.length,
      prescriptions: prescriptions.length,
    }),
    [encounters, vitals, labs, prescriptions],
  )

  if (loading) return <FullPageLoader label="Loading your medical records…" />

  return (
    <div className="animate-fade-in space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">
          Medical Records
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Your visits, vitals, laboratory results and prescribed medications.
        </p>
      </div>

      {error ? <Alert tone="red">{error}</Alert> : null}

      <Card>
        {/* Tab bar */}
        <div className="flex flex-wrap gap-1 border-b border-slate-100 px-2">
          {TABS.map((t) => (
            <TabButton
              key={t.key}
              active={tab === t.key}
              icon={t.icon}
              label={t.label}
              count={counts[t.key]}
              onClick={() => setTab(t.key)}
            />
          ))}
        </div>

        <div className="p-5">
          {tab === 'encounters' ? <EncountersTab encounters={encounters} /> : null}
          {tab === 'vitals' ? <VitalsTab vitals={vitals} /> : null}
          {tab === 'labs' ? <LabsTab labs={labs} /> : null}
          {tab === 'prescriptions' ? <PrescriptionsTab prescriptions={prescriptions} /> : null}
        </div>
      </Card>
    </div>
  )
}

function EncountersTab({ encounters }) {
  if (encounters.length === 0) {
    return (
      <EmptyState
        icon={Stethoscope}
        title="No encounters recorded"
        description="Your clinical visits will appear here once they are logged."
      />
    )
  }
  return (
    <ul className="space-y-3">
      {encounters.map((enc) => (
        <li key={enc.id} className="rounded-lg border border-slate-200 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <CalendarDays className="h-4 w-4 text-slate-400" />
              <span className="text-sm font-semibold text-slate-800">
                {formatDateTime(enc.visit_date)}
              </span>
            </div>
            <StatusBadge status={enc.status} />
          </div>
          <dl className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
            <div>
              <dt className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
                Chief complaint
              </dt>
              <dd className="text-sm text-slate-700">{enc.chief_complaint || '—'}</dd>
            </div>
            <div>
              <dt className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
                Diagnosis
              </dt>
              <dd className="text-sm text-slate-700">{enc.diagnosis || '—'}</dd>
            </div>
          </dl>
        </li>
      ))}
    </ul>
  )
}

function VitalsTab({ vitals }) {
  if (vitals.length === 0) {
    return (
      <EmptyState
        icon={Activity}
        title="No vitals recorded"
        description="Measurements taken during your visits will appear here."
      />
    )
  }
  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-200 bg-slate-50/40 px-2 py-4 sm:px-4">
        <p className="mb-2 px-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
          Trends over time
        </p>
        <VitalTrendChart vitals={vitals} />
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[620px] text-left text-sm">
          <thead>
            <tr className="border-b border-slate-100 text-[11px] uppercase tracking-wide text-slate-400">
              <th className="px-3 py-2 font-semibold">Date</th>
              <th className="px-3 py-2 font-semibold">Blood pressure</th>
              <th className="px-3 py-2 font-semibold">Heart rate</th>
              <th className="px-3 py-2 font-semibold">Temp</th>
              <th className="px-3 py-2 font-semibold">SpO₂</th>
              <th className="px-3 py-2 font-semibold">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-50">
            {vitals.map((v) => (
              <tr key={v.id} className="text-slate-600">
                <td className="whitespace-nowrap px-3 py-2">
                  {formatDateTime(v.recorded_at)}
                </td>
                <td className="px-3 py-2">
                  {v.bp_systolic ?? '—'}/{v.bp_diastolic ?? '—'} mmHg
                </td>
                <td className="px-3 py-2">{v.heart_rate ?? '—'} bpm</td>
                <td className="px-3 py-2">{v.temp_c ?? '—'} °C</td>
                <td className="px-3 py-2">{v.spo2 ?? '—'} %</td>
                <td className="px-3 py-2">
                  <VitalReadingBadge reading={v} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function LabsTab({ labs }) {
  if (labs.length === 0) {
    return (
      <EmptyState
        icon={FlaskConical}
        title="No lab results"
        description="Completed laboratory investigations will appear here."
      />
    )
  }
  return (
    <ul className="space-y-3">
      {labs.map((lab) => (
        <li
          key={lab.id}
          className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 p-4"
        >
          <div>
            <p className="text-sm font-semibold text-slate-800">{lab.test_name}</p>
            <p className="mt-0.5 text-[11px] text-slate-400">
              Completed {formatDate(lab.completed_at)}
              {lab.reference_range ? ` · Reference: ${lab.reference_range}` : ''}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-sm font-semibold text-slate-700">
              {lab.result_value ?? '—'}
            </span>
            {lab.is_abnormal ? <Badge tone="red">Abnormal</Badge> : <Badge tone="green">Normal</Badge>}
          </div>
        </li>
      ))}
    </ul>
  )
}

function PrescriptionsTab({ prescriptions }) {
  if (prescriptions.length === 0) {
    return (
      <EmptyState
        icon={Pill}
        title="No prescriptions"
        description="Medications prescribed to you will appear here."
      />
    )
  }
  return (
    <ul className="space-y-3">
      {prescriptions.map((rx) => (
        <li
          key={rx.id}
          className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 p-4"
        >
          <div>
            <p className="text-sm font-semibold text-slate-800">{rx.medication_name}</p>
            <p className="mt-0.5 text-xs text-slate-500">
              {[rx.dosage, rx.frequency, rx.duration_days ? `${rx.duration_days} days` : null]
                .filter(Boolean)
                .join(' · ') || '—'}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-xs text-slate-500">Qty {rx.quantity}</span>
            <RxBadge status={rx.status} />
          </div>
        </li>
      ))}
    </ul>
  )
}
