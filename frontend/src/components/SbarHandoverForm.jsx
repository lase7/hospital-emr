import { useEffect, useState } from 'react'
import { ClipboardSignature, Save } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Alert, FormField, Spinner, inputClass } from './ui'
import Modal from './Modal'
import { SBAR_FIELDS, SHIFT_META, SHIFT_OPTIONS } from '../lib/nursing'

const EMPTY = { situation: '', background: '', assessment: '', recommendation: '' }

/**
 * Write an SBAR (Situation / Background / Assessment / Recommendation) shift
 * handover for a patient. All four sections are required — an incomplete SBAR
 * is not a handover — and the note stays "pending" on the ward board until the
 * incoming nurse acknowledges it.
 */
export default function SbarHandoverForm({ open, onClose, patientId, patientName, onCreated }) {
  const [shift, setShift] = useState('day')
  const [fields, setFields] = useState(EMPTY)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (open) {
      setShift('day')
      setFields(EMPTY)
      setError('')
      setSaving(false)
    }
  }, [open])

  const incomplete = SBAR_FIELDS.some((field) => !fields[field.key].trim())

  function update(key, value) {
    setFields((previous) => ({ ...previous, [key]: value }))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (incomplete) {
      setError('Please complete all four SBAR sections before saving the handover.')
      return
    }
    setSaving(true)
    setError('')
    try {
      await api.post('/nursing/handovers', {
        patient_id: patientId,
        shift,
        situation: fields.situation.trim(),
        background: fields.background.trim(),
        assessment: fields.assessment.trim(),
        recommendation: fields.recommendation.trim(),
      })
      onCreated?.()
      onClose?.()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      size="lg"
      title="New SBAR shift handover"
      subtitle={patientName ? `Handover note for ${patientName}` : undefined}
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
            form="sbar-form"
            disabled={saving || incomplete}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
          >
            {saving ? <Spinner className="h-4 w-4" /> : <Save className="h-4 w-4" />}
            {saving ? 'Saving…' : 'Save handover'}
          </button>
        </>
      }
    >
      <form id="sbar-form" onSubmit={handleSubmit} className="space-y-4">
        <div className="flex items-center gap-2 rounded-lg border border-brand-100 bg-brand-50/60 px-3.5 py-2.5 text-xs text-brand-700">
          <ClipboardSignature className="h-4 w-4 shrink-0" />
          SBAR keeps the handover structured so nothing is lost between shifts.
        </div>

        {error ? <Alert tone="red">{error}</Alert> : null}

        <FormField label="Shift" htmlFor="sbar-shift" required>
          <select
            id="sbar-shift"
            className={inputClass}
            value={shift}
            onChange={(event) => setShift(event.target.value)}
          >
            {SHIFT_OPTIONS.map((value) => (
              <option key={value} value={value}>
                {SHIFT_META[value].label}
              </option>
            ))}
          </select>
        </FormField>

        {SBAR_FIELDS.map((field) => (
          <FormField
            key={field.key}
            label={`${field.letter} — ${field.label}`}
            htmlFor={`sbar-${field.key}`}
            required
          >
            <textarea
              id={`sbar-${field.key}`}
              rows={2}
              className={inputClass}
              value={fields[field.key]}
              onChange={(event) => update(field.key, event.target.value)}
              placeholder={field.placeholder}
            />
          </FormField>
        ))}
      </form>
    </Modal>
  )
}
