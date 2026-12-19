import { useCallback, useEffect, useState } from 'react'
import { CheckCircle2, FlaskConical, Plus, Share2, X } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import Modal from '../components/Modal'
import { useAuth } from '../context/AuthContext'
import { can } from '../lib/roles'
import { formatDate, formatDateTime } from '../lib/format'
import {
  Alert,
  Badge,
  Card,
  EmptyState,
  FormField,
  FullPageLoader,
  Spinner,
  inputClass,
} from '../components/ui'

const STATUS_TABS = [
  { key: 'pending', label: 'Pending' },
  { key: 'completed', label: 'Completed' },
  { key: 'all', label: 'All' },
]

function LabStatusBadge({ order }) {
  if (order.status === 'completed') {
    return (
      <Badge tone={order.is_abnormal ? 'red' : 'green'}>
        {order.is_abnormal ? 'Abnormal' : 'Completed'}
      </Badge>
    )
  }
  return <Badge tone="amber">Pending</Badge>
}

/** Modal: doctor/nurse orders a new lab test for a patient encounter. */
function LabOrderModal({ open, onClose, onCreated }) {
  const [patients, setPatients] = useState([])
  const [patientId, setPatientId] = useState('')
  const [encounters, setEncounters] = useState([])
  const [encounterId, setEncounterId] = useState('')
  const [testName, setTestName] = useState('')
  const [referenceRange, setReferenceRange] = useState('')
  const [loadingEncounters, setLoadingEncounters] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open) return
    setPatientId('')
    setEncounterId('')
    setTestName('')
    setReferenceRange('')
    setError('')
    api
      .get('/patients/', { params: { limit: 200 } })
      .then(({ data }) => setPatients(data))
      .catch((err) => setError(getErrorMessage(err)))
  }, [open])

  useEffect(() => {
    if (!patientId) {
      setEncounters([])
      setEncounterId('')
      return
    }
    let active = true
    setLoadingEncounters(true)
    api
      .get('/encounters/', { params: { patient_id: Number(patientId), limit: 100 } })
      .then(({ data }) => {
        if (!active) return
        setEncounters(data)
        setEncounterId(data[0] ? String(data[0].id) : '')
      })
      .catch((err) => active && setError(getErrorMessage(err)))
      .finally(() => active && setLoadingEncounters(false))
    return () => {
      active = false
    }
  }, [patientId])

  async function handleSubmit(event) {
    event.preventDefault()
    setSubmitting(true)
    setError('')
    try {
      const { data } = await api.post('/lab/', {
        encounter_id: Number(encounterId),
        test_name: testName.trim(),
        reference_range: referenceRange.trim() || null,
      })
      onCreated(data)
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
      title="Order laboratory test"
      subtitle="Raise a new lab order against a patient encounter."
      footer={
        <>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            form="lab-order-form"
            disabled={submitting || !encounterId || !testName.trim()}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
          >
            {submitting ? <Spinner className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
            Create order
          </button>
        </>
      }
    >
      <form id="lab-order-form" onSubmit={handleSubmit} className="space-y-4">
        {error ? <Alert tone="red">{error}</Alert> : null}

        <FormField label="Patient" htmlFor="lab-patient" required>
          <select
            id="lab-patient"
            value={patientId}
            onChange={(event) => setPatientId(event.target.value)}
            className={inputClass}
            required
          >
            <option value="">Select a patient…</option>
            {patients.map((patient) => (
              <option key={patient.id} value={patient.id}>
                {patient.last_name}, {patient.first_name} ({patient.mrn})
              </option>
            ))}
          </select>
        </FormField>

        <FormField
          label="Encounter"
          htmlFor="lab-encounter"
          required
          hint={
            patientId && !loadingEncounters && encounters.length === 0
              ? 'This patient has no encounters yet.'
              : undefined
          }
        >
          <select
            id="lab-encounter"
            value={encounterId}
            onChange={(event) => setEncounterId(event.target.value)}
            className={inputClass}
            disabled={!patientId || loadingEncounters}
            required
          >
            <option value="">
              {loadingEncounters ? 'Loading encounters…' : 'Select an encounter…'}
            </option>
            {encounters.map((encounter) => (
              <option key={encounter.id} value={encounter.id}>
                #{encounter.id} &middot; {encounter.chief_complaint || encounter.diagnosis || 'Encounter'}{' '}
                ({encounter.status})
              </option>
            ))}
          </select>
        </FormField>

        <FormField label="Test name" htmlFor="lab-test" required>
          <input
            id="lab-test"
            value={testName}
            onChange={(event) => setTestName(event.target.value)}
            className={inputClass}
            placeholder="e.g. Full Blood Count"
            required
          />
        </FormField>

        <FormField label="Reference range" htmlFor="lab-ref" hint="Optional">
          <input
            id="lab-ref"
            value={referenceRange}
            onChange={(event) => setReferenceRange(event.target.value)}
            className={inputClass}
            placeholder="e.g. 4.5–11.0 x10^9/L"
          />
        </FormField>
      </form>
    </Modal>
  )
}

/** Modal: lab technician records a result for a pending order. */
function LabResultModal({ open, onClose, order, onCompleted }) {
  const [resultValue, setResultValue] = useState('')
  const [referenceRange, setReferenceRange] = useState('')
  const [isAbnormal, setIsAbnormal] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open || !order) return
    setResultValue('')
    setReferenceRange(order.reference_range ?? '')
    setIsAbnormal(false)
    setError('')
  }, [open, order])

  async function handleSubmit(event) {
    event.preventDefault()
    setSubmitting(true)
    setError('')
    try {
      const { data } = await api.post(`/lab/${order.id}/complete`, {
        result_value: resultValue.trim(),
        reference_range: referenceRange.trim() || null,
        is_abnormal: isAbnormal,
      })
      onCompleted(data)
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
      title="Record lab result"
      subtitle={order ? `${order.test_name} · ${order.patient_name ?? order.patient_mrn ?? ''}` : ''}
      footer={
        <>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            form="lab-result-form"
            disabled={submitting || !resultValue.trim()}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
          >
            {submitting ? <Spinner className="h-4 w-4" /> : <CheckCircle2 className="h-4 w-4" />}
            Submit result
          </button>
        </>
      }
    >
      <form id="lab-result-form" onSubmit={handleSubmit} className="space-y-4">
        {error ? <Alert tone="red">{error}</Alert> : null}

        <FormField label="Result value" htmlFor="lab-result" required>
          <input
            id="lab-result"
            value={resultValue}
            onChange={(event) => setResultValue(event.target.value)}
            className={inputClass}
            placeholder="e.g. 13.2 x10^9/L"
            required
            autoFocus
          />
        </FormField>

        <FormField label="Reference range" htmlFor="lab-result-ref">
          <input
            id="lab-result-ref"
            value={referenceRange}
            onChange={(event) => setReferenceRange(event.target.value)}
            className={inputClass}
          />
        </FormField>

        <label className="flex items-center gap-2.5 rounded-lg border border-slate-200 px-3 py-2.5">
          <input
            type="checkbox"
            checked={isAbnormal}
            onChange={(event) => setIsAbnormal(event.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500/30"
          />
          <span className="text-sm text-slate-700">Flag this result as abnormal</span>
        </label>
      </form>
    </Modal>
  )
}

export default function LabQueue() {
  const { user } = useAuth()
  const canOrder = can(user?.role, 'orderLab')
  const canResult = can(user?.role, 'enterLabResults')

  const [filter, setFilter] = useState('pending')
  const [orders, setOrders] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [banner, setBanner] = useState('')
  const [orderOpen, setOrderOpen] = useState(false)
  const [resultOrder, setResultOrder] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = filter === 'all' ? { limit: 200 } : { status: filter, limit: 200 }
      const { data } = await api.get('/lab/', { params })
      setOrders(data)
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

  function handleCreated(order) {
    setBanner(`Lab order #${order.id} (${order.test_name}) created.`)
    if (filter !== 'pending') setFilter('pending')
    else load()
  }

  function handleCompleted(order) {
    setBanner(
      `Result recorded for ${order.test_name}${order.is_abnormal ? ' — flagged abnormal' : ''}.`,
    )
    load()
  }

  async function handleRelease(order) {
    setError('')
    try {
      const { data } = await api.post(`/lab/${order.id}/release`)
      setBanner(
        `Result for ${data.test_name} released to the patient's portal record.`,
      )
      load()
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Lab Queue</h1>
          <p className="mt-1 text-sm text-slate-500">
            Track laboratory investigations from order to result.
          </p>
        </div>
        {canOrder ? (
          <button
            type="button"
            onClick={() => setOrderOpen(true)}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700"
          >
            <Plus className="h-4 w-4" />
            Order Lab
          </button>
        ) : null}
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
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-4 py-3">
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
          <div className="ml-auto flex items-center gap-2 text-xs text-slate-500">
            {loading ? <Spinner className="h-3.5 w-3.5 text-brand-600" /> : null}
            <span>
              {loading ? 'Loading…' : `${orders.length} order${orders.length === 1 ? '' : 's'}`}
            </span>
          </div>
        </div>

        {loading ? (
          <FullPageLoader label="Loading lab orders…" />
        ) : orders.length === 0 ? (
          <EmptyState
            icon={FlaskConical}
            title="Nothing in the lab queue"
            description={
              filter === 'pending'
                ? 'No pending lab orders right now. Order a test to get started.'
                : 'No lab orders match this filter.'
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] border-collapse text-left">
              <thead>
                <tr className="border-b border-slate-100 text-[11px] uppercase tracking-wide text-slate-400">
                  <th className="px-5 py-3 font-semibold">Patient</th>
                  <th className="px-5 py-3 font-semibold">Test</th>
                  <th className="px-5 py-3 font-semibold">Status</th>
                  <th className="px-5 py-3 font-semibold">Reference</th>
                  <th className="px-5 py-3 font-semibold">Result</th>
                  <th className="px-5 py-3 font-semibold">Completed</th>
                  <th className="px-5 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {orders.map((order) => (
                  <tr key={order.id} className="transition hover:bg-slate-50">
                    <td className="px-5 py-3">
                      <p className="text-sm font-medium text-slate-800">
                        {order.patient_name ?? `Patient #${order.patient_id}`}
                      </p>
                      <p className="font-mono text-xs text-slate-400">
                        {order.patient_mrn ?? ''}
                      </p>
                    </td>
                    <td className="px-5 py-3 text-sm text-slate-700">{order.test_name}</td>
                    <td className="px-5 py-3">
                      <LabStatusBadge order={order} />
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-500">
                      {order.reference_range || '—'}
                    </td>
                    <td className="px-5 py-3">
                      {order.result_value ? (
                        <span
                          className={`text-sm font-medium ${
                            order.is_abnormal ? 'text-rose-600' : 'text-slate-700'
                          }`}
                        >
                          {order.result_value}
                        </span>
                      ) : (
                        <span className="text-sm text-slate-400">—</span>
                      )}
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-500">
                      {formatDateTime(order.completed_at)}
                      {order.released_to_patient_at ? (
                        <span className="mt-1 block">
                          <Badge tone="blue">
                            Released {formatDate(order.released_to_patient_at)}
                          </Badge>
                        </span>
                      ) : null}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        {order.status === 'pending' && canResult ? (
                          <button
                            type="button"
                            onClick={() => setResultOrder(order)}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Enter result
                          </button>
                        ) : null}
                        {order.status === 'completed' &&
                        !order.released_to_patient_at &&
                        canResult ? (
                          <button
                            type="button"
                            onClick={() => handleRelease(order)}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-brand-300 bg-brand-50 px-3 py-1.5 text-xs font-medium text-brand-700 transition hover:bg-brand-100"
                          >
                            <Share2 className="h-3.5 w-3.5" />
                            Release
                          </button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <LabOrderModal open={orderOpen} onClose={() => setOrderOpen(false)} onCreated={handleCreated} />
      <LabResultModal
        open={Boolean(resultOrder)}
        order={resultOrder}
        onClose={() => setResultOrder(null)}
        onCompleted={handleCompleted}
      />
    </div>
  )
}
