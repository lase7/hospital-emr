import { useState } from 'react'
import { AlertTriangle, LogOut, Pill, ShieldAlert } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import Modal from './Modal'
import { Alert, FormField, Spinner, inputClass } from './ui'
import { hasAllergies } from '../lib/format'

const EMPTY = {
  medication_name: '',
  dosage: '',
  frequency: '',
  duration_days: '',
  is_tto: false,
}

const MIN_OVERRIDE_REASON = 5

const SEVERITY_STYLES = {
  major: {
    ring: 'border-rose-300 bg-rose-50',
    heading: 'text-rose-800',
    body: 'text-rose-700',
    badge: 'bg-rose-600 text-white',
    label: 'Major',
  },
  moderate: {
    ring: 'border-amber-300 bg-amber-50',
    heading: 'text-amber-800',
    body: 'text-amber-700',
    badge: 'bg-amber-500 text-white',
    label: 'Moderate',
  },
}

/**
 * Modal form that adds a prescription to an encounter. Enforces the backend's
 * two clinical-safety guards:
 *
 * * ``409 allergy_conflict`` -> a prominent red "Clinical Safety Alert".
 * * ``409 drug_interaction`` -> a high-contrast "Drug-Drug Interaction Alert"
 *   listing every flagged pair (severity / risk / guidance). Because a DDI is
 *   a documented decision, overriding requires a clinical justification of at
 *   least 5 characters, sent as ``override_ddi_reason``.
 *
 * A "TTO (Discharge Medication)" toggle flags the prescription for pharmacy
 * verification before the patient leaves.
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
  const [ddi, setDdi] = useState(null)
  const [overrideReason, setOverrideReason] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function update(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }))
    // Editing the medication invalidates any previously-raised conflict.
    setConflict(null)
    setDdi(null)
  }

  function reset() {
    setForm(EMPTY)
    setError('')
    setConflict(null)
    setDdi(null)
    setOverrideReason('')
  }

  function handleClose() {
    if (submitting) return
    reset()
    onClose()
  }

  async function submit({ overrideAllergy = false, overrideDdi = false } = {}) {
    setError('')
    setSubmitting(true)
    try {
      const body = {
        encounter_id: encounterId,
        medication_name: form.medication_name.trim(),
        dosage: form.dosage.trim() || null,
        frequency: form.frequency.trim() || null,
        duration_days: form.duration_days === '' ? null : Number(form.duration_days),
        is_tto: Boolean(form.is_tto),
        override_allergy_warning: overrideAllergy,
      }
      if (overrideDdi) {
        body.override_ddi = true
        body.override_ddi_reason = overrideReason.trim()
      }

      const { data } = await api.post('/prescriptions/', body)
      onCreated?.(data)
      reset()
      onClose()
    } catch (err) {
      const detail = err?.response?.data?.detail
      const status = err?.response?.status
      if (status === 409 && detail?.error === 'allergy_conflict') {
        setConflict(detail)
        setDdi(null)
      } else if (status === 409 && detail?.error === 'drug_interaction') {
        setDdi(detail)
        setConflict(null)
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
  const interactions = ddi?.interactions ?? []
  const worstSeverity = interactions.some((item) => item.severity === 'major')
    ? 'major'
    : 'moderate'
  const reasonTooShort = overrideReason.trim().length < MIN_OVERRIDE_REASON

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
            disabled={submitting || Boolean(conflict) || Boolean(ddi)}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
          >
            {submitting && !conflict && !ddi ? (
              <Spinner className="h-4 w-4" />
            ) : conflict || ddi ? (
              <ShieldAlert className="h-4 w-4" />
            ) : (
              <Pill className="h-4 w-4" />
            )}
            {conflict
              ? 'Override required'
              : ddi
                ? 'Review interaction'
                : submitting
                  ? 'Saving…'
                  : 'Save prescription'}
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
        ) : ddi ? (
          <DdiAlert
            ddi={ddi}
            interactions={interactions}
            worstSeverity={worstSeverity}
            overrideReason={overrideReason}
            onReasonChange={setOverrideReason}
            reasonTooShort={reasonTooShort}
            submitting={submitting}
            onSubmit={() => submit({ overrideDdi: true })}
          />
        ) : error ? (
          <Alert tone="red">{error}</Alert>
        ) : null}

        {!conflict && !ddi && knownAllergy ? (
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

        <label
          htmlFor="is_tto"
          className={`flex cursor-pointer items-start gap-3 rounded-lg border px-3.5 py-3 transition ${
            form.is_tto
              ? 'border-brand-300 bg-brand-50'
              : 'border-slate-200 bg-slate-50 hover:bg-slate-100'
          }`}
        >
          <input
            id="is_tto"
            type="checkbox"
            checked={form.is_tto}
            onChange={(event) => update('is_tto', event.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
          />
          <span className="min-w-0">
            <span className="flex items-center gap-1.5 text-sm font-medium text-slate-800">
              <LogOut className="h-4 w-4 text-brand-600" />
              TTO (Discharge Medication)
            </span>
            <span className="mt-0.5 block text-xs text-slate-500">
              Flag this for pharmacy verification before the patient leaves. TTO
              medications are auto-suggested into the discharge summary.
            </span>
          </span>
        </label>
      </form>
    </Modal>
  )
}

/**
 * High-contrast drug-drug interaction alert. Overriding requires a clinical
 * justification (min 5 chars), stored on the prescription and audited.
 */
function DdiAlert({
  ddi,
  interactions,
  worstSeverity,
  overrideReason,
  onReasonChange,
  reasonTooShort,
  submitting,
  onSubmit,
}) {
  const style = SEVERITY_STYLES[worstSeverity] ?? SEVERITY_STYLES.moderate
  return (
    <div className={`rounded-xl border-2 p-4 ${style.ring}`}>
      <div className="flex items-start gap-3">
        <ShieldAlert
          className={`mt-0.5 h-6 w-6 shrink-0 ${
            worstSeverity === 'major' ? 'text-rose-500' : 'text-amber-500'
          }`}
        />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className={`text-sm font-bold ${style.heading}`}>
              Drug–Drug Interaction Alert
            </p>
            <span
              className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${style.badge}`}
            >
              {style.label} risk
            </span>
          </div>
          <p className={`mt-1 text-sm ${style.body}`}>{ddi.message}</p>

          <ul className="mt-2 space-y-2">
            {interactions.map((item, index) => (
              <li
                key={`${item.interacting_medication}-${index}`}
                className="rounded-lg border border-white/70 bg-white/70 p-2.5"
              >
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
                  <span className="font-semibold text-slate-800">
                    {item.new_drug} + {item.interacting_medication}
                  </span>
                  <span className="rounded-full bg-slate-800 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide text-white">
                    {item.severity}
                  </span>
                </div>
                <p className="mt-1 text-xs font-medium text-slate-700">
                  Risk: {item.risk}
                </p>
                {item.guidance ? (
                  <p className="mt-0.5 text-[11px] leading-relaxed text-slate-500">
                    {item.guidance}
                  </p>
                ) : null}
              </li>
            ))}
          </ul>

          <div className="mt-3 rounded-lg border border-white/70 bg-white/70 p-3">
            <label
              htmlFor="ddi_override_reason"
              className="text-xs font-semibold text-slate-700"
            >
              Override with clinical justification
            </label>
            <input
              id="ddi_override_reason"
              value={overrideReason}
              onChange={(event) => onReasonChange(event.target.value)}
              className={`${inputClass} mt-1.5`}
              placeholder="e.g. Short course, PPI cover, INR monitoring"
            />
            {overrideReason && reasonTooShort ? (
              <p className="mt-1 text-[11px] text-rose-500">
                Please give at least {MIN_OVERRIDE_REASON} characters so the decision is
                documented.
              </p>
            ) : null}
            <button
              type="button"
              onClick={onSubmit}
              disabled={submitting || reasonTooShort}
              className="mt-2.5 inline-flex items-center gap-2 rounded-lg bg-rose-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-rose-700 disabled:opacity-60"
            >
              {submitting ? (
                <Spinner className="h-3.5 w-3.5" />
              ) : (
                <AlertTriangle className="h-3.5 w-3.5" />
              )}
              Override &amp; prescribe anyway
            </button>
            <p className="mt-2 text-[11px] text-rose-500">
              Overriding a drug-interaction warning is an audited clinical decision and
              is stored on the prescription.
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
