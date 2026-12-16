import { useState } from 'react'
import { UserPlus, Wand2 } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import Modal from './Modal'
import { Alert, FormField, Spinner, inputClass } from './ui'

const BLOOD_GROUPS = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']

const EMPTY_FORM = {
  mrn: '',
  first_name: '',
  last_name: '',
  dob: '',
  gender: 'female',
  phone: '',
  blood_group: '',
  allergies: '',
}

function suggestMrn() {
  const random = Math.floor(100000 + Math.random() * 899999)
  return `MRN-${random}`
}

export default function RegisterPatientModal({ open, onClose, onCreated }) {
  const [form, setForm] = useState(EMPTY_FORM)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function update(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }))
  }

  function reset() {
    setForm(EMPTY_FORM)
    setError('')
  }

  function handleClose() {
    if (submitting) return
    reset()
    onClose()
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      const payload = {
        mrn: form.mrn.trim(),
        first_name: form.first_name.trim(),
        last_name: form.last_name.trim(),
        dob: form.dob,
        gender: form.gender,
        phone: form.phone.trim() || null,
        blood_group: form.blood_group || null,
        allergies: form.allergies.trim() || null,
      }
      const { data } = await api.post('/patients/', payload)
      onCreated?.(data)
      reset()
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
      title="Register new patient"
      subtitle="Create a patient record in the registry."
      size="lg"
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
            form="register-patient-form"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
          >
            {submitting ? <Spinner className="h-4 w-4" /> : <UserPlus className="h-4 w-4" />}
            {submitting ? 'Saving…' : 'Register patient'}
          </button>
        </>
      }
    >
      <form id="register-patient-form" onSubmit={handleSubmit} className="space-y-4">
        {error ? <Alert tone="red">{error}</Alert> : null}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Medical Record Number (MRN)" htmlFor="mrn" required>
            <div className="flex gap-2">
              <input
                id="mrn"
                required
                value={form.mrn}
                onChange={(event) => update('mrn', event.target.value)}
                className={inputClass}
                placeholder="MRN-100006"
              />
              <button
                type="button"
                onClick={() => update('mrn', suggestMrn())}
                className="shrink-0 rounded-lg border border-slate-300 px-2.5 text-slate-500 transition hover:bg-slate-50 hover:text-brand-600"
                title="Generate MRN"
                aria-label="Generate MRN"
              >
                <Wand2 className="h-4 w-4" />
              </button>
            </div>
          </FormField>

          <FormField label="Date of birth" htmlFor="dob" required>
            <input
              id="dob"
              type="date"
              required
              max={new Date().toISOString().slice(0, 10)}
              value={form.dob}
              onChange={(event) => update('dob', event.target.value)}
              className={inputClass}
            />
          </FormField>

          <FormField label="First name" htmlFor="first_name" required>
            <input
              id="first_name"
              required
              value={form.first_name}
              onChange={(event) => update('first_name', event.target.value)}
              className={inputClass}
              placeholder="Jane"
            />
          </FormField>

          <FormField label="Last name" htmlFor="last_name" required>
            <input
              id="last_name"
              required
              value={form.last_name}
              onChange={(event) => update('last_name', event.target.value)}
              className={inputClass}
              placeholder="Doe"
            />
          </FormField>

          <FormField label="Gender" htmlFor="gender" required>
            <select
              id="gender"
              value={form.gender}
              onChange={(event) => update('gender', event.target.value)}
              className={inputClass}
            >
              <option value="female">Female</option>
              <option value="male">Male</option>
              <option value="other">Other</option>
            </select>
          </FormField>

          <FormField label="Blood group" htmlFor="blood_group">
            <select
              id="blood_group"
              value={form.blood_group}
              onChange={(event) => update('blood_group', event.target.value)}
              className={inputClass}
            >
              <option value="">Unknown</option>
              {BLOOD_GROUPS.map((group) => (
                <option key={group} value={group}>
                  {group}
                </option>
              ))}
            </select>
          </FormField>

          <FormField label="Phone" htmlFor="phone">
            <input
              id="phone"
              value={form.phone}
              onChange={(event) => update('phone', event.target.value)}
              className={inputClass}
              placeholder="+1-202-555-0100"
            />
          </FormField>

          <FormField label="Allergies" htmlFor="allergies" hint="Comma-separated if multiple">
            <input
              id="allergies"
              value={form.allergies}
              onChange={(event) => update('allergies', event.target.value)}
              className={inputClass}
              placeholder="Penicillin, Latex"
            />
          </FormField>
        </div>
      </form>
    </Modal>
  )
}
