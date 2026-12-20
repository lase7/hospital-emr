import { useMemo, useState } from 'react'
import { Activity } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import Modal from './Modal'
import { Alert, FormField, Spinner, inputClass } from './ui'
import { News2Badge } from './VitalSafetyBadge'
import { scoreNews2 } from '../lib/news2'

const EMPTY = {
  bp_systolic: '',
  bp_diastolic: '',
  heart_rate: '',
  temp_c: '',
  spo2: '',
  respiratory_rate: '',
  on_supplemental_oxygen: false,
  consciousness: 'alert',
}

const CONSCIOUSNESS_LEVELS = [
  { value: 'alert', label: 'Alert' },
  { value: 'confusion', label: 'New confusion' },
  { value: 'voice', label: 'Responds to voice' },
  { value: 'pain', label: 'Responds to pain' },
  { value: 'unresponsive', label: 'Unresponsive' },
]

/** Modal form that records a vitals reading against an encounter. */
export default function VitalsForm({ open, onClose, encounterId, onCreated }) {
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function update(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }))
  }

  // Live NEWS2 preview so a clinician sees the early-warning band before saving.
  const news2Preview = useMemo(() => {
    const num = (value) => (value === '' ? null : Number(value))
    return scoreNews2({
      respiratory_rate: num(form.respiratory_rate),
      spo2: num(form.spo2),
      on_supplemental_oxygen: form.on_supplemental_oxygen,
      bp_systolic: num(form.bp_systolic),
      heart_rate: num(form.heart_rate),
      consciousness: form.consciousness,
      temp_c: num(form.temp_c),
    })
  }, [form])

  function handleClose() {
    if (submitting) return
    setForm(EMPTY)
    setError('')
    onClose()
  }

  function toNumber(value) {
    return value === '' ? null : Number(value)
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      const { data } = await api.post('/vitals/', {
        encounter_id: encounterId,
        bp_systolic: toNumber(form.bp_systolic),
        bp_diastolic: toNumber(form.bp_diastolic),
        heart_rate: toNumber(form.heart_rate),
        temp_c: toNumber(form.temp_c),
        spo2: toNumber(form.spo2),
        respiratory_rate: toNumber(form.respiratory_rate),
        on_supplemental_oxygen: form.on_supplemental_oxygen,
        consciousness: form.consciousness || null,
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
      title="Record vitals"
      subtitle="Capture the latest measurements for this encounter."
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
            form="vitals-form"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
          >
            {submitting ? <Spinner className="h-4 w-4" /> : <Activity className="h-4 w-4" />}
            {submitting ? 'Saving…' : 'Save vitals'}
          </button>
        </>
      }
    >
      <form id="vitals-form" onSubmit={handleSubmit} className="space-y-4">
        {error ? <Alert tone="red">{error}</Alert> : null}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Systolic BP (mmHg)" htmlFor="bp_systolic">
            <input
              id="bp_systolic"
              type="number"
              min="0"
              max="400"
              value={form.bp_systolic}
              onChange={(event) => update('bp_systolic', event.target.value)}
              className={inputClass}
              placeholder="120"
            />
          </FormField>

          <FormField label="Diastolic BP (mmHg)" htmlFor="bp_diastolic">
            <input
              id="bp_diastolic"
              type="number"
              min="0"
              max="400"
              value={form.bp_diastolic}
              onChange={(event) => update('bp_diastolic', event.target.value)}
              className={inputClass}
              placeholder="80"
            />
          </FormField>

          <FormField label="Heart rate (bpm)" htmlFor="heart_rate">
            <input
              id="heart_rate"
              type="number"
              min="0"
              max="400"
              value={form.heart_rate}
              onChange={(event) => update('heart_rate', event.target.value)}
              className={inputClass}
              placeholder="72"
            />
          </FormField>

          <FormField label="Temperature (°C)" htmlFor="temp_c">
            <input
              id="temp_c"
              type="number"
              step="0.1"
              min="0"
              max="60"
              value={form.temp_c}
              onChange={(event) => update('temp_c', event.target.value)}
              className={inputClass}
              placeholder="36.8"
            />
          </FormField>

          <FormField label="SpO₂ (%)" htmlFor="spo2">
            <input
              id="spo2"
              type="number"
              min="0"
              max="100"
              value={form.spo2}
              onChange={(event) => update('spo2', event.target.value)}
              className={inputClass}
              placeholder="98"
            />
          </FormField>

          <FormField label="Respiration rate (/min)" htmlFor="respiratory_rate">
            <input
              id="respiratory_rate"
              type="number"
              min="0"
              max="200"
              value={form.respiratory_rate}
              onChange={(event) => update('respiratory_rate', event.target.value)}
              className={inputClass}
              placeholder="16"
            />
          </FormField>

          <FormField label="Oxygen" htmlFor="on_supplemental_oxygen">
            <select
              id="on_supplemental_oxygen"
              value={form.on_supplemental_oxygen ? 'oxygen' : 'air'}
              onChange={(event) =>
                update('on_supplemental_oxygen', event.target.value === 'oxygen')
              }
              className={inputClass}
            >
              <option value="air">On air</option>
              <option value="oxygen">On supplemental oxygen</option>
            </select>
          </FormField>

          <FormField label="Consciousness (ACVPU)" htmlFor="consciousness">
            <select
              id="consciousness"
              value={form.consciousness}
              onChange={(event) => update('consciousness', event.target.value)}
              className={inputClass}
            >
              {CONSCIOUSNESS_LEVELS.map((level) => (
                <option key={level.value} value={level.value}>
                  {level.label}
                </option>
              ))}
            </select>
          </FormField>
        </div>
        <p className="text-xs text-slate-400">
          Leave any field blank if the measurement was not taken. Respiration
          rate, oxygen and consciousness complete the NEWS2 early-warning score.
        </p>

        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/60 px-3 py-2">
          <span className="text-xs font-medium text-slate-500">
            NEWS2 preview
          </span>
          <News2Badge news2={news2Preview} />
        </div>
      </form>
    </Modal>
  )
}
