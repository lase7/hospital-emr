import { useEffect, useState } from 'react'
import { Pill, Save } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Alert, FormField, Spinner, inputClass } from './ui'
import Modal from './Modal'
import {
  MED_STATUS_META,
  MED_STATUS_OPTIONS,
  medStatusReasonRequired,
} from '../lib/nursing'

/**
 * Record one dose event against a prescription on the eMAR.
 *
 * A *refused* or *held* dose withholds a scheduled medication, so a clinical
 * reason is mandatory — enforced here (disabled submit + inline hint) and again
 * server-side (a 400) so the audit trail always explains the omission.
 */
export default function RecordDoseModal({
  open,
  onClose,
  patientId,
  prescription,
  onRecorded,
}) {
  const [status, setStatus] = useState('given')
  const [doseGiven, setDoseGiven] = useState('')
  const [notes, setNotes] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  // Reset the form each time the modal (re)opens for a prescription.
  useEffect(() => {
    if (open) {
      setStatus('given')
      setDoseGiven(prescription?.dosage ?? '')
      setNotes('')
      setError('')
      setSaving(false)
    }
  }, [open, prescription])

  const reasonRequired = medStatusReasonRequired(status)
  const missingReason = reasonRequired && !notes.trim()

  async function handleSubmit(event) {
    event.preventDefault()
    if (missingReason) {
      setError('A reason is required when a dose is refused or held.')
      return
    }
    setSaving(true)
    setError('')
    try {
      await api.post(`/patients/${patientId}/emar`, {
        prescription_id: prescription.id,
        status,
        dose_given: doseGiven.trim() || null,
        notes: notes.trim() || null,
      })
      onRecorded?.()
      onClose?.()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  if (!prescription) return null

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Record medication dose"
      subtitle="Log a dose event on the electronic Medication Administration Record."
      footer={
        <>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            form="record-dose-form"
            disabled={saving || missingReason}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
          >
            {saving ? <Spinner className="h-4 w-4" /> : <Save className="h-4 w-4" />}
            {saving ? 'Saving…' : 'Record dose'}
          </button>
        </>
      }
    >
      <form id="record-dose-form" onSubmit={handleSubmit} className="space-y-4">
        <div className="flex items-start gap-3 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-3">
          <span className="mt-0.5 flex h-8 w-8 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
            <Pill className="h-4 w-4" />
          </span>
          <div className="min-w-0">
            <p className="text-sm font-semibold text-slate-800">
              {prescription.medication_name}
            </p>
            <p className="text-xs text-slate-500">
              {[prescription.dosage, prescription.frequency].filter(Boolean).join(' · ') ||
                'No dosage / frequency recorded'}
            </p>
          </div>
        </div>

        {error ? <Alert tone="red">{error}</Alert> : null}

        <FormField label="Status" htmlFor="dose-status" required>
          <select
            id="dose-status"
            className={inputClass}
            value={status}
            onChange={(event) => setStatus(event.target.value)}
          >
            {MED_STATUS_OPTIONS.map((value) => (
              <option key={value} value={value}>
                {MED_STATUS_META[value].label}
              </option>
            ))}
          </select>
        </FormField>

        <FormField
          label="Dose given"
          htmlFor="dose-given"
          hint="Optional — the dose actually administered, if it differs from the prescription."
        >
          <input
            id="dose-given"
            className={inputClass}
            value={doseGiven}
            onChange={(event) => setDoseGiven(event.target.value)}
            placeholder="e.g. 500 mg"
          />
        </FormField>

        <FormField
          label="Reason / note"
          htmlFor="dose-notes"
          required={reasonRequired}
          hint={
            reasonRequired
              ? 'Required: explain why this dose was refused or held.'
              : 'Optional clinical note.'
          }
        >
          <textarea
            id="dose-notes"
            rows={3}
            className={inputClass}
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
            placeholder={
              reasonRequired
                ? 'e.g. Patient declined the dose; awaiting updated INR.'
                : 'Any additional details…'
            }
          />
        </FormField>
      </form>
    </Modal>
  )
}
