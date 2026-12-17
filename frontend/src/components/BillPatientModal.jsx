import { useEffect, useMemo, useState } from 'react'
import { Receipt, Search, UserRoundCheck } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import Modal from './Modal'
import { formatCurrency, patientName } from '../lib/format'
import { Alert, FormField, Spinner, inputClass } from './ui'

/** Handy descriptions so the desk can bill common charges in one click. */
const QUICK_CHARGES = [
  'General outpatient consultation',
  'Specialist consultation',
  'Laboratory test',
  'Medication dispensed',
  'Nursing procedure',
  'X-Ray / Imaging',
]

/**
 * Raises an unpaid invoice for a patient. The invoice lands in the shared
 * `invoices` table, so it appears in that patient's portal under
 * "Billing & Payments" immediately, ready to be settled via Flutterwave.
 *
 * Mounted only while open (see StaffBilling), so every opening starts from a
 * clean slate without any reset effects.
 */
export default function BillPatientModal({ open, onClose, onCreated, presetPatient = null }) {
  const [patients, setPatients] = useState([])
  const [loadError, setLoadError] = useState('')
  const [search, setSearch] = useState('')
  const [patient, setPatient] = useState(presetPatient)
  const [form, setForm] = useState({ description: '', amount: '' })
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  // Load the patient register once, on mount.
  useEffect(() => {
    let active = true
    api
      .get('/patients/', { params: { limit: 500 } })
      .then(({ data }) => {
        if (active) setPatients(data)
      })
      .catch((err) => {
        if (active) setLoadError(getErrorMessage(err))
      })
    return () => {
      active = false
    }
  }, [])

  const matches = useMemo(() => {
    const term = search.trim().toLowerCase()
    if (!term) return patients
    return patients.filter((item) =>
      `${item.first_name} ${item.last_name} ${item.mrn}`.toLowerCase().includes(term),
    )
  }, [patients, search])

  const amountValue = Number(form.amount)
  const amountValid = Number.isFinite(amountValue) && amountValue > 0
  const canSubmit = Boolean(patient) && form.description.trim().length > 0 && amountValid

  function handleClose() {
    if (submitting) return
    onClose()
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (!patient) {
      setError('Select the patient this charge belongs to.')
      return
    }
    if (!amountValid) {
      setError('Enter an amount greater than zero.')
      return
    }

    setSubmitting(true)
    setError('')
    try {
      const { data } = await api.post('/invoices', {
        patient_id: patient.id,
        description: form.description.trim(),
        amount: Number(amountValue.toFixed(2)),
        currency: 'NGN',
      })
      onCreated?.(data, patient)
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
      onClose={handleClose}
      title="Bill patient"
      subtitle="Raise an unpaid invoice charged in NGN."
      size="lg"
      footer={
        <>
          <button
            type="button"
            onClick={handleClose}
            disabled={submitting}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50 disabled:opacity-60"
          >
            Cancel
          </button>
          <button
            type="submit"
            form="bill-patient-form"
            disabled={submitting || !canSubmit}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? <Spinner className="h-4 w-4" /> : <Receipt className="h-4 w-4" />}
            {submitting ? 'Creating…' : 'Create invoice'}
          </button>
        </>
      }
    >
      <form id="bill-patient-form" onSubmit={handleSubmit} className="space-y-4">
        {error ? <Alert tone="red">{error}</Alert> : null}
        {loadError ? <Alert tone="red">{loadError}</Alert> : null}

        {/* Patient picker */}
        <FormField
          label="Patient"
          htmlFor="bill-patient-search"
          required
          hint="Search the register by name or MRN."
        >
          {patient ? (
            <div className="flex items-center justify-between gap-3 rounded-lg border border-brand-200 bg-brand-50 px-3 py-2">
              <span className="flex min-w-0 items-center gap-2">
                <UserRoundCheck className="h-4 w-4 shrink-0 text-brand-600" />
                <span className="min-w-0">
                  <span className="block truncate text-sm font-semibold text-brand-800">
                    {patientName(patient)}
                  </span>
                  <span className="block font-mono text-[11px] text-brand-700/70">
                    {patient.mrn}
                  </span>
                </span>
              </span>
              <button
                type="button"
                onClick={() => setPatient(null)}
                className="shrink-0 rounded-md px-2 py-1 text-xs font-semibold text-brand-700 transition hover:bg-brand-100"
              >
                Change
              </button>
            </div>
          ) : (
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                id="bill-patient-search"
                autoComplete="off"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                className={`${inputClass} pl-9`}
                placeholder="e.g. Ada Obi or MRN-100001"
              />
            </div>
          )}
        </FormField>

        {patient ? null : (
          <div className="max-h-44 overflow-y-auto rounded-lg border border-slate-200">
            {patients.length === 0 ? (
              <p className="flex items-center gap-2 px-3 py-6 text-sm text-slate-500">
                {loadError ? (
                  'Patient register unavailable.'
                ) : (
                  <>
                    <Spinner className="h-4 w-4" /> Loading patients…
                  </>
                )}
              </p>
            ) : matches.length === 0 ? (
              <p className="px-3 py-6 text-center text-sm text-slate-500">
                No patients match “{search.trim()}”.
              </p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {matches.slice(0, 50).map((item) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => setPatient(item)}
                      className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left transition hover:bg-slate-50"
                    >
                      <span className="min-w-0">
                        <span className="block truncate text-sm font-medium text-slate-800">
                          {patientName(item)}
                        </span>
                        <span className="block font-mono text-[11px] text-slate-400">
                          {item.mrn}
                        </span>
                      </span>
                      <span className="shrink-0 text-[11px] capitalize text-slate-400">
                        {item.gender ?? ''}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}

        {/* Charge details */}
        <FormField
          label="Description"
          htmlFor="bill-description"
          required
          hint="What is being billed for — shown to the patient in their portal."
        >
          <input
            id="bill-description"
            value={form.description}
            onChange={(event) =>
              setForm((prev) => ({ ...prev, description: event.target.value }))
            }
            className={inputClass}
            placeholder="General outpatient consultation"
            maxLength={255}
          />
        </FormField>

        <div className="flex flex-wrap gap-1.5">
          {QUICK_CHARGES.map((charge) => (
            <button
              key={charge}
              type="button"
              onClick={() => setForm((prev) => ({ ...prev, description: charge }))}
              className="rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-600 transition hover:border-brand-300 hover:text-brand-700"
            >
              {charge}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Amount" htmlFor="bill-amount" required hint="Charged in Nigerian Naira (NGN).">
            <div className="relative">
              <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm font-semibold text-slate-400">
                ₦
              </span>
              <input
                id="bill-amount"
                type="number"
                inputMode="decimal"
                min="0.01"
                step="0.01"
                value={form.amount}
                onChange={(event) =>
                  setForm((prev) => ({ ...prev, amount: event.target.value }))
                }
                className={`${inputClass} pl-7`}
                placeholder="15000.00"
              />
            </div>
          </FormField>

          <FormField label="Currency" htmlFor="bill-currency">
            <input
              id="bill-currency"
              value="NGN — Nigerian Naira"
              readOnly
              disabled
              className={inputClass}
            />
          </FormField>
        </div>

        <p className="rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-500">
          The invoice is created as <span className="font-semibold text-slate-700">unpaid</span>
          {amountValid ? ` (${formatCurrency(amountValue, 'NGN')})` : ''} and appears in the
          patient&apos;s portal straight away, ready to be paid via Flutterwave.
        </p>
      </form>
    </Modal>
  )
}
