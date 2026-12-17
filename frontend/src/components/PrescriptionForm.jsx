import { useState } from 'react'
import { AlertTriangle, Pill, ShieldAlert } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import Modal from './Modal'
import { Alert, FormField, Spinner, inputClass } from './ui'
import { hasAllergies } from '../lib/format'

const EMPTY = {
  medication_name: '',
  dosage: '',
  frequency: '',
  duration_days: '',
}

/**
 * Modal form that adds a prescription to an encounter.
 *
 * Enforces the backend's clinical-safety guard: when the API rejects the
 * prescription with a ``409 allergy_conflict`` we surface a prominent red
 * "Clinical Safety Alert" and require an explicit "Override & prescribe
 * anyway" click (which re-sends ``override_allergy_warning=true``).
 */
export default function PrescriptionForm({
  open,
  onClose,
  encounterId,
  patientAllergies,
  onCreated,
}) {
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState('')
  const [conflict, setConflict] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  function update(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }))
    // Editing the medication invalidates any previously-raised conflict.
    setConflict(null)
  }

  function reset() {
    setForm(EMPTY)
    setError('')
    setConflict(null)
  }

  function handleClose() {
    if (submitting) return
    reset()
    onClose()
  }

  async function submit({ override = false } = {}) {
    setError('')
    setConflict(null)
    setSubmitting(true)
    try {
      const { data } = await api.post('/prescriptions/', {
        encounter_id: encounterId,
        medication_name: form.medication_name.trim(),
        dosage: form.dosage.trim() || null,
        frequency: form.frequency.trim() || null,
        duration_days: form.duration_days === '' ? null : Number(form.duration_days),
        override_allergy_warning: override,
      })
      onCreated?.(data)
      reset()
      onClose()
    } catch (err) {
      const detail = err?.response?.data?.detail
      if (err?.response?.status === 409 && detail?.error === 'allergy_conflict') {
        setConflict(detail)
      } else {
        setError(getErrorMessage(err))
      }
    } finally {
      setSubmitting(false)
    }
  }

  function handleSubmit(event) {
    event.preventDefault()
    submit()
  }

  const knownAllergy = hasAllergies(patientAllergies)

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title="Write prescription"
      subtitle="Add a medication to this encounter's plan."
      footer={
        <>
          <button
            type="button"
            onClick={handleClose}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            form="prescription-form"
            disabled={submitting || Boolean(conflict)}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
          >
            {submitting && !conflict ? (
              <Spinner className="h-4 w-4" />
            ) : conflict ? (
              <ShieldAlert className="h-4 w-4" />
            ) : (
              <Pill className="h-4 w-4" />
            )}
            {conflict ? 'Override required' : submitting ? 'Saving…' : 'Save prescription'}
          </button>
        </>
      }
    >
      <form id="prescription-form" onSubmit={handleSubmit} className="space-y-4">
        {conflict ? (
          <div className="rounded-xl border-2 border-rose-300 bg-rose-50 p-4">
            <div className="flex items-start gap-3">
              <ShieldAlert className="mt-0.5 h-6 w-6 shrink-0 text-rose-500" />
              <div className="min-w-0">
                <p className="text-sm font-bold text-rose-800">
                  Clinical Safety Alert — Allergy conflict
                </p>
                <p className="mt-1 text-sm text-rose-700">{conflict.message}</p>
                <dl className="mt-2 grid grid-cols-1 gap-1 text-xs text-rose-700 sm:grid-cols-2">
                  <div className="flex gap-1.5">
                    <dt className="font-semibold">Allergy:</dt>
                    <dd>{conflict.conflict?.allergy}</dd>
                  </div>
                  <div className="flex gap-1.5">
                    <dt className="font-semibold">Medication:</dt>
                    <dd>{conflict.conflict?.medication}</dd>
                  </div>
                  {conflict.conflict?.matched_on ? (
                    <div className="flex gap-1.5 sm:col-span-2">
                      <dt className="font-semibold">Match:</dt>
                      <dd>{conflict.conflict.matched_on}</dd>
                    </div>
                  ) : null}
                </dl>
                <button
                  type="button"
                  onClick={() => submit({ override: true })}
                  disabled={submitting}
                  className="mt-3 inline-flex items-center gap-2 rounded-lg bg-rose-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-rose-700 disabled:opacity-60"
                >
                  {submitting ? (
                    <Spinner className="h-3.5 w-3.5" />
                  ) : (
                    <AlertTriangle className="h-3.5 w-3.5" />
                  )}
                  Override &amp; prescribe anyway
                </button>
                <p className="mt-2 text-[11px] text-rose-500">
                  Overriding a documented allergy is an audited clinical decision.
                </p>
              </div>
            </div>
          </div>
        ) : error ? (
          <Alert tone="red">{error}</Alert>
        ) : null}

        {!conflict && knownAllergy ? (
          <Alert tone="amber">
            <span className="inline-flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>
                Recorded allergies: <strong>{patientAllergies}</strong>. A conflicting
                medication will be blocked by the safety check.
              </span>
            </span>
          </Alert>
        ) : null}

        <FormField label="Medication name" htmlFor="medication_name" required>
          <input
            id="medication_name"
            required
            value={form.medication_name}
            onChange={(event) => update('medication_name', event.target.value)}
            className={inputClass}
            placeholder="e.g. Amoxicillin"
          />
        </FormField>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Dosage" htmlFor="dosage">
            <input
              id="dosage"
              value={form.dosage}
              onChange={(event) => update('dosage', event.target.value)}
              className={inputClass}
              placeholder="500 mg"
            />
          </FormField>

          <FormField label="Frequency" htmlFor="frequency">
            <input
              id="frequency"
              value={form.frequency}
              onChange={(event) => update('frequency', event.target.value)}
              className={inputClass}
              placeholder="three times daily"
            />
          </FormField>
        </div>

        <FormField label="Duration (days)" htmlFor="duration_days">
          <input
            id="duration_days"
            type="number"
            min="0"
            value={form.duration_days}
            onChange={(event) => update('duration_days', event.target.value)}
            className={inputClass}
            placeholder="7"
          />
        </FormField>
      </form>
    </Modal>
  )
}
