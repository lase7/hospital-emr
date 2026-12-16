import { useCallback, useEffect, useState } from 'react'
import { PackageCheck, Pill, X } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import Modal from '../components/Modal'
import { useAuth } from '../context/AuthContext'
import { can } from '../lib/roles'
import { formatDateTime } from '../lib/format'
import {
  Alert,
  Badge,
  Card,
  CardHeader,
  EmptyState,
  FullPageLoader,
  Spinner,
} from '../components/ui'

const STATUS_TABS = [
  { key: 'pending', label: 'Pending' },
  { key: 'dispensed', label: 'Dispensed' },
  { key: 'all', label: 'All' },
]

function DispenseStatusBadge({ status }) {
  return status === 'dispensed' ? (
    <Badge tone="green">Dispensed</Badge>
  ) : (
    <Badge tone="amber">Pending</Badge>
  )
}

/** Confirmation modal shown before a pharmacist dispenses a prescription. */
function DispenseModal({ open, onClose, prescription, onDispensed }) {
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (open) setError('')
  }, [open])

  async function handleConfirm() {
    setSubmitting(true)
    setError('')
    try {
      const { data } = await api.post(`/pharmacy/dispense/${prescription.id}`)
      onDispensed(data)
      onClose()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Dispense prescription"
      subtitle="Stock will be deducted automatically."
      footer={
        <>
          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-60"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={handleConfirm}
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
          >
            {submitting ? <Spinner className="h-4 w-4" /> : <PackageCheck className="h-4 w-4" />}
            Dispense
          </button>
        </>
      }
    >
      {error ? <Alert tone="red">{error}</Alert> : null}
      {prescription ? (
        <dl className="space-y-2 text-sm">
          <div className="flex justify-between gap-4">
            <dt className="text-slate-500">Patient</dt>
            <dd className="text-right font-medium text-slate-800">
              {prescription.patient_name ?? `Patient #${prescription.encounter_id}`}
            </dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-slate-500">Medication</dt>
            <dd className="text-right font-medium text-slate-800">
              {prescription.medication_name}
            </dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-slate-500">Dosage</dt>
            <dd className="text-right text-slate-700">
              {prescription.dosage || '—'}{' '}
              {prescription.frequency ? `· ${prescription.frequency}` : ''}
            </dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-slate-500">Quantity to dispense</dt>
            <dd className="text-right font-semibold text-slate-800">
              {prescription.quantity ?? 1}
            </dd>
          </div>
        </dl>
      ) : null}
    </Modal>
  )
}

export default function PharmacyQueue() {
  const { user } = useAuth()
  const canDispense = can(user?.role, 'dispense')

  const [filter, setFilter] = useState('pending')
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [banner, setBanner] = useState('')
  const [dispenseTarget, setDispenseTarget] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = filter === 'all' ? { limit: 200 } : { status: filter, limit: 200 }
      const { data } = await api.get('/pharmacy/queue', { params })
      setItems(data)
      setError('')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [filter])

  useEffect(() => {
    load()
  }, [load])

  function handleDispensed(result) {
    const rx = result?.prescription
    const remaining = result?.remaining_stock
    setBanner(
      `Dispensed ${rx?.medication_name ?? 'prescription'}${
        rx?.patient_name ? ` for ${rx.patient_name}` : ''
      }. Remaining stock: ${remaining ?? '—'}.`,
    )
    load()
  }

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Pharmacy</h1>
          <p className="mt-1 text-sm text-slate-500">
            Review the prescription queue and dispense medications.
          </p>
        </div>
      </div>

      {banner ? (
        <Alert tone="green">
          <div className="flex items-center justify-between gap-3">
            <span>{banner}</span>
            <button
              type="button"
              onClick={() => setBanner('')}
              className="text-emerald-600 hover:text-emerald-800"
              aria-label="Dismiss"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </Alert>
      ) : null}

      {error ? <Alert tone="red">{error}</Alert> : null}

      <Card>
        <CardHeader
          icon={Pill}
          title="Prescription queue"
          subtitle="Medications prescribed to patients, awaiting dispense"
          action={
            <div className="inline-flex rounded-lg bg-slate-100 p-0.5">
              {STATUS_TABS.map((tab) => (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => setFilter(tab.key)}
                  className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
                    filter === tab.key
                      ? 'bg-white text-slate-800 shadow-sm'
                      : 'text-slate-500 hover:text-slate-700'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          }
        />

        {loading ? (
          <FullPageLoader label="Loading prescriptions…" />
        ) : items.length === 0 ? (
          <EmptyState
            icon={Pill}
            title="Queue is empty"
            description={
              filter === 'pending'
                ? 'No prescriptions are waiting to be dispensed.'
                : 'No prescriptions match this filter.'
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] border-collapse text-left">
              <thead>
                <tr className="border-b border-slate-100 text-[11px] uppercase tracking-wide text-slate-400">
                  <th className="px-5 py-3 font-semibold">Patient</th>
                  <th className="px-5 py-3 font-semibold">Medication</th>
                  <th className="px-5 py-3 font-semibold">Dosage / Frequency</th>
                  <th className="px-5 py-3 font-semibold">Duration</th>
                  <th className="px-5 py-3 font-semibold">Qty</th>
                  <th className="px-5 py-3 font-semibold">Status</th>
                  <th className="px-5 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {items.map((rx) => (
                  <tr key={rx.id} className="transition hover:bg-slate-50">
                    <td className="px-5 py-3">
                      <p className="text-sm font-medium text-slate-800">
                        {rx.patient_name ?? `Patient #${rx.encounter_id}`}
                      </p>
                      <p className="font-mono text-xs text-slate-400">{rx.patient_mrn ?? ''}</p>
                    </td>
                    <td className="px-5 py-3 text-sm text-slate-700">{rx.medication_name}</td>
                    <td className="px-5 py-3 text-sm text-slate-600">
                      {rx.dosage || '—'}
                      {rx.frequency ? (
                        <span className="block text-xs text-slate-400">{rx.frequency}</span>
                      ) : null}
                    </td>
                    <td className="px-5 py-3 text-sm text-slate-600">
                      {rx.duration_days ? `${rx.duration_days} days` : '—'}
                    </td>
                    <td className="px-5 py-3 text-sm text-slate-600">{rx.quantity ?? 1}</td>
                    <td className="px-5 py-3">
                      <div className="flex flex-col items-start gap-1">
                        <DispenseStatusBadge status={rx.status} />
                        {rx.status === 'dispensed' && rx.dispensed_at ? (
                          <span className="text-[11px] text-slate-400">
                            {formatDateTime(rx.dispensed_at)}
                          </span>
                        ) : null}
                      </div>
                    </td>
                    <td className="px-5 py-3 text-right">
                      {rx.status === 'pending' && canDispense ? (
                        <button
                          type="button"
                          onClick={() => setDispenseTarget(rx)}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-brand-700"
                        >
                          <PackageCheck className="h-3.5 w-3.5" />
                          Dispense
                        </button>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <DispenseModal
        open={Boolean(dispenseTarget)}
        prescription={dispenseTarget}
        onClose={() => setDispenseTarget(null)}
        onDispensed={handleDispensed}
      />
    </div>
  )
}
