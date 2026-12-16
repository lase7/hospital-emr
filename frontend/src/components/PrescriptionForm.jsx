import { useState } from 'react'
import { Pill } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import Modal from './Modal'
import { Alert, FormField, Spinner, inputClass } from './ui'

const EMPTY = {
  medication_name: '',
  dosage: '',
  frequency: '',
  duration_days: '',
}

/** Modal form that adds a prescription to an encounter. */
export default function PrescriptionForm({ open, onClose, encounterId, onCreated }) {
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function update(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }))
  }

  function handleClose() {
    if (submitting) return
    setForm(EMPTY)
    setError('')
    onClose()
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      const { data } = await api.post('/prescriptions/', {
        encounter_id: encounterId,
        medication_name: form.medication_name.trim(),
        dosage: form.dosage.trim() || null,
        frequency: form.frequency.trim() || null,
        duration_days: form.duration_days === '' ? null : Number(form.duration_days),
      })
      onCreated?.(data)
      setForm(EMPTY)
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
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
          >
            {submitting ? <Spinner className="h-4 w-4" /> : <Pill className="h-4 w-4" />}
            {submitting ? 'Saving…' : 'Save prescription'}
          </button>
        </>
      }
    >
      <form id="prescription-form" onSubmit={handleSubmit} className="space-y-4">
        {error ? <Alert tone="red">{error}</Alert> : null}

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
