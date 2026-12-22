import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  ClipboardCheck,
  MessageSquareWarning,
  PackageCheck,
  PackageX,
  Pill,
  ShieldAlert,
  TriangleAlert,
  X,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import Modal from '../components/Modal'
import PharmacyStatusBadge from '../components/PharmacyStatusBadge'
import { useAuth } from '../context/AuthContext'
import { can } from '../lib/roles'
import { formatDateTime } from '../lib/format'
import {
  Alert,
  Badge,
  Card,
  CardHeader,
  EmptyState,
  FormField,
  FullPageLoader,
  Phi,
  Spinner,
  inputClass,
} from '../components/ui'

/**
 * Pharmacist Clinical Screening Workspace.
 *
 * A tabbed console over the ``/pharmacy/queue`` endpoint. Prescriptions are
 * grouped by their screening state so the pharmacist can work them one stage at
 * a time, with the clinical context (allergies, latest NEWS2 acuity, drug-drug
 * interaction overrides and live stock) shown on every card.
 */

const TABS = [
  { key: 'pending_screen', label: 'Pending screening', icon: ClipboardCheck },
  { key: 'queried', label: 'Queried', icon: MessageSquareWarning },
  { key: 'verified', label: 'Ready to dispense', icon: PackageCheck },
  { key: 'dispensed', label: 'Dispensed history', icon: Pill },
]

const NEWS2_TONES = {
  low: 'green',
  low_medium: 'blue',
  medium: 'amber',
  high: 'red',
}

function allergyFlag(allergies) {
  if (!allergies) return false
  return !/^(none|none known|no known|nkda|nil)$/i.test(allergies.trim())
}

/** Clinical stock state for a prescription: enough / insufficient / no item. */
function stockState(rx) {
  if (rx.inventory_item_id == null) {
    return { tone: 'neutral', label: 'No linked stock item' }
  }
  const needed = rx.quantity ?? 1
  if (rx.inventory_stock == null || rx.inventory_stock === 0) {
    return { tone: 'red', label: `Out of stock (0 available, ${needed} required)` }
  }
  if (rx.inventory_stock < needed) {
    return {
      tone: 'red',
      label: `Insufficient stock (${rx.inventory_stock} available, ${needed} required)`,
    }
  }
  return { tone: 'green', label: `In stock (${rx.inventory_stock} available)` }
}

function News2Chip({ risk }) {
  if (!risk) {
    return (
      <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
        <Activity className="h-3.5 w-3.5" /> No recent vitals
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-slate-500">
      <Activity className="h-3.5 w-3.5" /> NEWS2
      <Badge tone={NEWS2_TONES[risk] ?? 'neutral'}>
        {risk.replace('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase())}
      </Badge>
    </span>
  )
}

/** Modal used by a pharmacist to flag a prescription back to the prescriber. */
export function QueryModal({ open, onClose, prescription, onDone }) {
  const [note, setNote] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (open) {
      setNote('')
      setError('')
    }
  }, [open])

  async function handleSubmit() {
    if (note.trim().length < 5) {
      setError('Enter a clinical reason of at least 5 characters.')
      return
    }
    setSubmitting(true)
    setError('')
    try {
      const { data } = await api.post(
        `/pharmacy/prescriptions/${prescription.id}/query`,
        { query_note: note.trim() },
      )
      onDone(data, 'Prescription queried back to the prescriber.')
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
      title="Query prescription"
      subtitle="Send the prescriber a clinical reason for stopping the dispense."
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
            onClick={handleSubmit}
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-rose-700 disabled:opacity-60"
          >
            {submitting ? <Spinner className="h-4 w-4" /> : <MessageSquareWarning className="h-4 w-4" />}
            Send query
          </button>
        </>
      }
    >
      {error ? <Alert tone="red">{error}</Alert> : null}
      {prescription ? (
        <p className="mb-3 text-sm text-slate-600">
          <span className="font-semibold text-slate-800">{prescription.medication_name}</span>{' '}
          for {prescription.patient_name ?? `patient #${prescription.encounter_id}`}.
        </p>
      ) : null}
      <FormField label="Reason for the query" htmlFor="query-note" required>
        <textarea
          id="query-note"
          rows={4}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          className={inputClass}
          placeholder="e.g. Dose appears high against the last recorded renal function — please confirm."
        />
      </FormField>
    </Modal>
  )
}

/** Modal used by a pharmacist to dispense a verified prescription. */
export function DispenseModal({ open, onClose, prescription, onDone }) {
  const [quantity, setQuantity] = useState('')
  const [batch, setBatch] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (open) {
      setQuantity(prescription?.quantity != null ? String(prescription.quantity) : '')
      setBatch('')
      setError('')
    }
  }, [open, prescription])

  const stock = prescription?.inventory_stock
  const needed = Number(quantity) || 0
  const insufficient =
    prescription?.inventory_item_id != null &&
    needed > 0 &&
    stock != null &&
    needed > stock

  async function handleSubmit() {
    setSubmitting(true)
    setError('')
    try {
      const payload = {}
      if (quantity !== '') payload.dispense_quantity = Number(quantity)
      if (batch.trim()) payload.batch_number = batch.trim()
      const { data } = await api.post(
        `/pharmacy/prescriptions/${prescription.id}/dispense`,
        payload,
      )
      onDone(data, 'Prescription dispensed.')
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
      subtitle="The prescription must be verified before it can be dispensed."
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
            onClick={handleSubmit}
            disabled={submitting || insufficient}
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
        <div className="space-y-3">
          <p className="text-sm text-slate-600">
            <span className="font-semibold text-slate-800">{prescription.medication_name}</span>
            {prescription.dosage ? ` · ${prescription.dosage}` : ''} for{' '}
            {prescription.patient_name ?? `patient #${prescription.encounter_id}`}.
          </p>
          {prescription.inventory_item_id != null ? (
            <p className="text-xs text-slate-500">
              Stock on hand: <strong className="text-slate-700">{stock ?? '—'}</strong>
            </p>
          ) : (
            <Alert tone="amber">
              No inventory item is linked to this medication; stock will not be
              reconciled.
            </Alert>
          )}
          {insufficient ? (
            <Alert tone="red">
              Insufficient stock: {stock} available, {needed} requested.
            </Alert>
          ) : null}
          <div className="grid grid-cols-2 gap-3">
            <FormField label="Quantity dispensed" htmlFor="dispense-qty">
              <input
                id="dispense-qty"
                type="number"
                min="1"
                value={quantity}
                onChange={(event) => setQuantity(event.target.value)}
                className={inputClass}
                placeholder="e.g. 10"
              />
            </FormField>
            <FormField label="Batch number" htmlFor="dispense-batch" hint="For recall traceability">
              <input
                id="dispense-batch"
                value={batch}
                onChange={(event) => setBatch(event.target.value)}
                className={inputClass}
                placeholder="e.g. BATCH-2024-018"
              />
            </FormField>
          </div>
        </div>
      ) : null}
    </Modal>
  )
}

function PrescriptionCard({ rx, canScreen, onVerify, onQuery, onDispense, busyId }) {
  const needsAllergyCaution = allergyFlag(rx.allergies)
  const stock = stockState(rx)
  const busy = busyId === rx.id
  const isDispensed = rx.pharmacy_status === 'dispensed'

  return (
    <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-sm font-semibold text-slate-800">
            <Phi>{rx.patient_name ?? `Patient #${rx.encounter_id}`}</Phi>
          </p>
          <p className="font-mono text-xs text-slate-400">
            <Phi>{rx.patient_mrn ?? ''}</Phi>
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-end gap-1.5">
          {rx.is_tto ? <Badge tone="brand">TTO</Badge> : null}
          <PharmacyStatusBadge status={rx.pharmacy_status} />
        </div>
      </div>

      <div className="rounded-lg bg-slate-50 px-3 py-2">
        <p className="text-sm font-semibold text-slate-800">{rx.medication_name}</p>
        <p className="mt-0.5 text-xs text-slate-500">
          {[rx.dosage, rx.frequency, rx.duration_days ? `${rx.duration_days} days` : null]
            .filter(Boolean)
            .join(' · ') || '—'}
          {` · Qty ${rx.quantity ?? 1}`}
        </p>
        {rx.prescriber_name ? (
          <p className="mt-1 text-[11px] text-slate-400">Prescribed by {rx.prescriber_name}</p>
        ) : null}
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
        <News2Chip risk={rx.news2_risk} />
        <Badge tone={stock.tone}>
          {stock.tone === 'red' ? <PackageX className="h-3 w-3" /> : <PackageCheck className="h-3 w-3" />}
          {stock.label}
        </Badge>
      </div>

      {needsAllergyCaution ? (
        <Alert tone="red">
          <span className="flex items-start gap-2">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              <strong className="font-semibold">Allergy alert:</strong> {rx.allergies}. Check
              for contraindications before dispensing.
            </span>
          </span>
        </Alert>
      ) : null}

      {rx.ddi_override_reason ? (
        <Alert tone="amber">
          <span className="flex items-start gap-2">
            <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              <strong className="font-semibold">Interaction override recorded:</strong>{' '}
              {rx.ddi_override_reason}
            </span>
          </span>
        </Alert>
      ) : null}

      {rx.pharmacy_query_note ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          <p className="font-semibold">Queried back to the prescriber</p>
          <p className="mt-0.5">{rx.pharmacy_query_note}</p>
        </div>
      ) : null}

      {isDispensed ? (
        <p className="text-[11px] text-slate-400">
          Dispensed {rx.dispensed_at ? formatDateTime(rx.dispensed_at) : ''}
          {rx.dispensed_by_name ? ` by ${rx.dispensed_by_name}` : ''}
          {rx.dispense_quantity != null ? ` · Qty ${rx.dispense_quantity}` : ''}
          {rx.batch_number ? ` · Batch ${rx.batch_number}` : ''}
        </p>
      ) : null}

      {canScreen && !isDispensed ? (
        <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
          {rx.pharmacy_status !== 'verified' ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => onVerify(rx)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-brand-700 disabled:opacity-60"
            >
              {busy ? <Spinner className="h-3.5 w-3.5" /> : <ClipboardCheck className="h-3.5 w-3.5" />}
              Verify
            </button>
          ) : null}
          <button
            type="button"
            disabled={busy}
            onClick={() => onQuery(rx)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-60"
          >
            <MessageSquareWarning className="h-3.5 w-3.5" />
            Query
          </button>
          {rx.pharmacy_status === 'verified' ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => onDispense(rx)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-60"
            >
              <PackageCheck className="h-3.5 w-3.5" />
              Dispense
            </button>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}

export default function Pharmacy() {
  const { user } = useAuth()
  const canScreen = can(user?.role, 'screenPrescriptions')

  const [tab, setTab] = useState('pending_screen')
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [banner, setBanner] = useState('')
  const [busyId, setBusyId] = useState(null)
  const [queryTarget, setQueryTarget] = useState(null)
  const [dispenseTarget, setDispenseTarget] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const { data } = await api.get('/pharmacy/queue', {
        params: { pharmacy_status: tab, limit: 200 },
      })
      setItems(data)
      setError('')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [tab])

  useEffect(() => {
    load()
  }, [load])

  const activeTab = useMemo(() => TABS.find((t) => t.key === tab), [tab])

  async function handleVerify(rx) {
    setBusyId(rx.id)
    try {
      await api.post(`/pharmacy/prescriptions/${rx.id}/verify`)
      setBanner(`Verified ${rx.medication_name} — ready to dispense.`)
      await load()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setBusyId(null)
    }
  }

  function handleActionDone(result, message) {
    const rx = result?.prescription
    setBanner(`${message} ${rx?.medication_name ? `(${rx.medication_name})` : ''}`.trim())
    load()
  }

  return (
    <div className="animate-fade-in space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">
          Pharmacist Clinical Screening
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Screen, query and dispense prescriptions. A prescription can only be dispensed once
          it has been clinically verified.
        </p>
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

      <div className="inline-flex flex-wrap gap-1 rounded-lg bg-slate-100 p-1">
        {TABS.map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
              tab === key
                ? 'bg-white text-slate-800 shadow-sm'
                : 'text-slate-500 hover:text-slate-700'
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            {label}
          </button>
        ))}
      </div>

      <Card>
        <CardHeader
          icon={activeTab?.icon ?? Pill}
          title={activeTab?.label ?? 'Queue'}
          subtitle={`${items.length} prescription${items.length === 1 ? '' : 's'}`}
        />
        {loading ? (
          <FullPageLoader label="Loading prescriptions…" />
        ) : items.length === 0 ? (
          <EmptyState
            icon={activeTab?.icon ?? Pill}
            title="Nothing here"
            description={`No prescriptions are currently in the "${activeTab?.label}" stage.`}
          />
        ) : (
          <div className="grid gap-3 p-4 sm:grid-cols-2 xl:grid-cols-3">
            {items.map((rx) => (
              <PrescriptionCard
                key={rx.id}
                rx={rx}
                canScreen={canScreen}
                busyId={busyId}
                onVerify={handleVerify}
                onQuery={setQueryTarget}
                onDispense={setDispenseTarget}
              />
            ))}
          </div>
        )}
      </Card>

      <QueryModal
        open={Boolean(queryTarget)}
        prescription={queryTarget}
        onClose={() => setQueryTarget(null)}
        onDone={handleActionDone}
      />
      <DispenseModal
        open={Boolean(dispenseTarget)}
        prescription={dispenseTarget}
        onClose={() => setDispenseTarget(null)}
        onDone={handleActionDone}
      />
    </div>
  )
}
