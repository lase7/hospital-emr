import { useState } from 'react'
import { FilePlus2 } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import Modal from './Modal'
import { Alert, FormField, Spinner, inputClass } from './ui'

const EMPTY = {
  chief_complaint: '',
  diagnosis: '',
  notes: '',
  status: 'open',
}

/** Modal form that opens a new encounter for a patient. */
export default function NewEncounterForm({ open, onClose, patientId, onCreated }) {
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
      const { data } = await api.post('/encounters/', {
        patient_id: patientId,
        chief_complaint: form.chief_complaint.trim() || null,
        diagnosis: form.diagnosis.trim() || null,
        notes: form.notes.trim() || null,
        status: form.status,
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
      title="Log new encounter"
      subtitle="Record a clinical visit for this patient."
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
            form="new-encounter-form"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
          >
            {submitting ? <Spinner className="h-4 w-4" /> : <FilePlus2 className="h-4 w-4" />}
            {submitting ? 'Saving…' : 'Save encounter'}
          </button>
        </>
      }
    >
      <form id="new-encounter-form" onSubmit={handleSubmit} className="space-y-4">
        {error ? <Alert tone="red">{error}</Alert> : null}

        <FormField label="Chief complaint" htmlFor="chief_complaint" required>
          <input
            id="chief_complaint"
            required
            value={form.chief_complaint}
            onChange={(event) => update('chief_complaint', event.target.value)}
            className={inputClass}
            placeholder="e.g. Persistent cough and fever"
          />
        </FormField>

        <FormField label="Diagnosis" htmlFor="diagnosis">
          <input
            id="diagnosis"
            value={form.diagnosis}
            onChange={(event) => update('diagnosis', event.target.value)}
            className={inputClass}
            placeholder="e.g. Community-acquired pneumonia"
          />
        </FormField>

        <FormField label="Status" htmlFor="status">
          <select
            id="status"
            value={form.status}
            onChange={(event) => update('status', event.target.value)}
            className={inputClass}
          >
            <option value="open">Open</option>
            <option value="closed">Closed</option>
          </select>
        </FormField>

        <FormField label="Clinical notes" htmlFor="notes">
          <textarea
            id="notes"
            rows={4}
            value={form.notes}
            onChange={(event) => update('notes', event.target.value)}
            className={`${inputClass} resize-none`}
            placeholder="Assessment, plan, follow-up…"
          />
        </FormField>
      </form>
    </Modal>
  )
}
