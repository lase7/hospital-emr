import { useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  FileSignature,
  FileText,
  Lock,
  PencilLine,
  Plus,
  Printer,
  Save,
  Send,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Alert, Badge, Card, CardHeader, EmptyState, Spinner, FormField, inputClass } from './ui'
import { useAuth } from '../context/AuthContext'
import { can } from '../lib/roles'
import { calculateAge, formatDate, formatDateTime, patientName } from '../lib/format'

const DOC_FIELDS = [
  'primary_diagnosis',
  'clinical_summary',
  'procedures_performed',
  'follow_up_plan',
  'red_flag_advice',
]

const EMPTY_DOC = {
  primary_diagnosis: '',
  clinical_summary: '',
  procedures_performed: '',
  follow_up_plan: '',
  red_flag_advice: '',
  tto_medication_ids: [],
}

function toForm(summary) {
  const doc = { ...EMPTY_DOC }
  DOC_FIELDS.forEach((field) => {
    doc[field] = summary?.[field] ?? ''
  })
  doc.tto_medication_ids = summary?.tto_medication_ids ?? []
  return doc
}

function buildPayload(doc) {
  const payload = {}
  DOC_FIELDS.forEach((field) => {
    payload[field] = doc[field]?.trim() ? doc[field].trim() : null
  })
  payload.tto_medication_ids = doc.tto_medication_ids
  return payload
}

/**
 * Discharge Summary Builder — a section within the patient chart.
 *
 * Lets a clinician draft a structured discharge summary (pre-filled from the
 * chart: the server auto-suggests the latest diagnosis and the patient's active
 * TTO medications), Save Draft, Sign & Lock & Release to the patient, and
 * Print / Save as PDF. A signed summary is immutable (the editor switches to a
 * read-only printable document).
 */
export default function DischargeSummarySection({ patientId, patient, prescriptions = [] }) {
  const { user } = useAuth()
  const canManage = can(user?.role, 'manageDischargeSummary')
  const canSign = can(user?.role, 'signDischargeSummary')

  const [summaries, setSummaries] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [banner, setBanner] = useState('')
  const [selectedId, setSelectedId] = useState(null)
  const [doc, setDoc] = useState(EMPTY_DOC)
  const [busy, setBusy] = useState('') // 'create' | 'save' | 'sign' | ''

  // Fetch on mount / when the patient changes. The parent remounts this section
  // per patient (keyed), so no synchronous state reset is needed here.
  useEffect(() => {
    let active = true
    async function fetchSummaries() {
      try {
        const { data } = await api.get(`/patients/${patientId}/discharge-summaries`)
        if (!active) return
        setSummaries(data)
        setError('')
      } catch (err) {
        if (active) setError(getErrorMessage(err))
      } finally {
        if (active) setLoading(false)
      }
    }
    fetchSummaries()
    return () => {
      active = false
    }
  }, [patientId])

  const selected = useMemo(
    () => summaries.find((item) => item.id === selectedId) ?? null,
    [summaries, selectedId],
  )

  function selectSummary(summary) {
    setSelectedId(summary.id)
    setDoc(toForm(summary))
    setError('')
    setBanner('')
  }

  async function handleCreate() {
    setBusy('create')
    setError('')
    setBanner('')
    try {
      const { data } = await api.post(`/patients/${patientId}/discharge-summaries`, {})
      setSummaries((prev) => [data, ...prev])
      selectSummary(data)
      setBanner('Draft created and pre-filled from the chart.')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setBusy('')
    }
  }

  async function handleSave() {
    if (!selected) return
    setBusy('save')
    setError('')
    setBanner('')
    try {
      const { data } = await api.patch(
        `/discharge-summaries/${selected.id}`,
        buildPayload(doc),
      )
      setSummaries((prev) => prev.map((item) => (item.id === data.id ? data : item)))
      setDoc(toForm(data))
      setBanner('Draft saved.')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setBusy('')
    }
  }

  async function handleSign() {
    if (!selected) return
    setBusy('sign')
    setError('')
    setBanner('')
    try {
      // Persist any unsaved edits first so the signed document is current.
      await api.patch(`/discharge-summaries/${selected.id}`, buildPayload(doc))
      const { data } = await api.post(`/discharge-summaries/${selected.id}/sign`, {
        release_to_patient: true,
      })
      setSummaries((prev) => prev.map((item) => (item.id === data.id ? data : item)))
      setDoc(toForm(data))
      setBanner('Signed, locked and released to the patient. This action was audited.')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setBusy('')
    }
  }

  function handlePrint() {
    window.print()
  }

  function toggleTto(id) {
    setDoc((prev) => {
      const has = prev.tto_medication_ids.includes(id)
      return {
        ...prev,
        tto_medication_ids: has
          ? prev.tto_medication_ids.filter((item) => item !== id)
          : [...prev.tto_medication_ids, id],
      }
    })
  }

  const isSigned = selected?.status === 'signed'
  const readonly = isSigned || !canManage

  return (
    <Card>
      <CardHeader
        icon={FileSignature}
        title="Discharge Summary"
        subtitle="Structured TTO / discharge documentation (NHS EPR style)."
        action={
          canManage ? (
            <button
              type="button"
              onClick={handleCreate}
              disabled={busy === 'create'}
              className="print-hide inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50 disabled:opacity-60"
            >
              {busy === 'create' ? (
                <Spinner className="h-3.5 w-3.5" />
              ) : (
                <Plus className="h-3.5 w-3.5" />
              )}
              New discharge summary
            </button>
          ) : null
        }
      />

      <div className="space-y-4 px-5 py-4">
        {banner ? <Alert tone="green">{banner}</Alert> : null}
        {error ? <Alert tone="red">{error}</Alert> : null}

        {loading ? (
          <div className="flex items-center justify-center gap-2 py-8 text-sm text-slate-400">
            <Spinner className="h-4 w-4" /> Loading discharge summaries…
          </div>
        ) : summaries.length === 0 ? (
          <EmptyState
            icon={FileText}
            title="No discharge summaries"
            description="Start a draft to document the patient's discharge plan and TTO medications."
            action={
              canManage ? (
                <button
                  type="button"
                  onClick={handleCreate}
                  className="print-hide inline-flex items-center gap-2 rounded-lg bg-brand-600 px-3.5 py-2 text-sm font-semibold text-white transition hover:bg-brand-700"
                >
                  <FileSignature className="h-4 w-4" />
                  New discharge summary
                </button>
              ) : null
            }
          />
        ) : (
          <>
            {/* Summary selector */}
            <ul className="print-hide flex flex-wrap gap-2">
              {summaries.map((summary) => (
                <li key={summary.id}>
                  <button
                    type="button"
                    onClick={() => selectSummary(summary)}
                    className={`inline-flex items-center gap-2 rounded-lg border px-3 py-2 text-left text-xs transition ${
                      summary.id === selectedId
                        ? 'border-brand-300 bg-brand-50 text-brand-700'
                        : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300'
                    }`}
                  >
                    {summary.status === 'signed' ? (
                      <Lock className="h-3.5 w-3.5 text-emerald-500" />
                    ) : (
                      <PencilLine className="h-3.5 w-3.5 text-amber-500" />
                    )}
                    <span className="font-medium">
                      {formatDate(summary.created_at)}
                    </span>
                    <Badge tone={summary.status === 'signed' ? 'green' : 'amber'}>
                      {summary.status === 'signed' ? 'Signed' : 'Draft'}
                    </Badge>
                  </button>
                </li>
              ))}
            </ul>

            {selected ? (
              <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
                {/* Editor */}
                <div className="print-hide space-y-4">
                  {isSigned ? (
                    <Alert tone="green">
                      <span className="inline-flex items-start gap-2">
                        <Lock className="mt-0.5 h-4 w-4 shrink-0" />
                        <span>
                          Signed by {selected.signed_by_name || 'clinician'} on{' '}
                          {formatDateTime(selected.signed_at)}. A signed summary is
                          locked and cannot be edited.
                          {selected.released_to_patient_at
                            ? ' It has been released to the patient portal.'
                            : ' It has not been released to the patient.'}
                        </span>
                      </span>
                    </Alert>
                  ) : null}

                  <FormField label="Primary diagnosis" htmlFor="ds_diagnosis">
                    <input
                      id="ds_diagnosis"
                      value={doc.primary_diagnosis}
                      onChange={(e) =>
                        setDoc((prev) => ({ ...prev, primary_diagnosis: e.target.value }))
                      }
                      disabled={readonly}
                      className={inputClass}
                      placeholder="e.g. Community-acquired pneumonia"
                    />
                  </FormField>

                  <FormField label="Clinical summary" htmlFor="ds_summary">
                    <textarea
                      id="ds_summary"
                      rows={3}
                      value={doc.clinical_summary}
                      onChange={(e) =>
                        setDoc((prev) => ({ ...prev, clinical_summary: e.target.value }))
                      }
                      disabled={readonly}
                      className={inputClass}
                      placeholder="Course of the admission and condition on discharge."
                    />
                  </FormField>

                  <FormField label="Procedures performed" htmlFor="ds_procedures">
                    <textarea
                      id="ds_procedures"
                      rows={2}
                      value={doc.procedures_performed}
                      onChange={(e) =>
                        setDoc((prev) => ({ ...prev, procedures_performed: e.target.value }))
                      }
                      disabled={readonly}
                      className={inputClass}
                      placeholder="Investigations and interventions."
                    />
                  </FormField>

                  <FormField label="Follow-up plan" htmlFor="ds_followup">
                    <textarea
                      id="ds_followup"
                      rows={2}
                      value={doc.follow_up_plan}
                      onChange={(e) =>
                        setDoc((prev) => ({ ...prev, follow_up_plan: e.target.value }))
                      }
                      disabled={readonly}
                      className={inputClass}
                      placeholder="Reviews, monitoring and who to contact."
                    />
                  </FormField>

                  <FormField
                    label="Red-flag / safety-net advice"
                    htmlFor="ds_redflags"
                    hint="What should bring the patient straight back."
                  >
                    <textarea
                      id="ds_redflags"
                      rows={2}
                      value={doc.red_flag_advice}
                      onChange={(e) =>
                        setDoc((prev) => ({ ...prev, red_flag_advice: e.target.value }))
                      }
                      disabled={readonly}
                      className={inputClass}
                      placeholder="e.g. Return if fever recurs or breathlessness worsens."
                    />
                  </FormField>

                  {/* TTO medication picker */}
                  <div>
                    <p className="text-xs font-medium text-slate-600">
                      TTO (To Take Out) medications
                    </p>
                    {prescriptions.length === 0 ? (
                      <p className="mt-1.5 text-xs text-slate-400">
                        No prescriptions on this chart yet.
                      </p>
                    ) : (
                      <ul className="mt-1.5 space-y-1.5">
                        {prescriptions.map((rx) => {
                          const checked = doc.tto_medication_ids.includes(rx.id)
                          return (
                            <li key={rx.id}>
                              <label
                                className={`flex cursor-pointer items-center gap-2.5 rounded-lg border px-3 py-2 text-xs transition ${
                                  checked
                                    ? 'border-brand-300 bg-brand-50'
                                    : 'border-slate-200 bg-white hover:bg-slate-50'
                                } ${readonly ? 'cursor-not-allowed opacity-80' : ''}`}
                              >
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  disabled={readonly}
                                  onChange={() => toggleTto(rx.id)}
                                  className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                                />
                                <span className="font-medium text-slate-700">
                                  {rx.medication_name}
                                </span>
                                {rx.dosage ? (
                                  <span className="text-slate-500">· {rx.dosage}</span>
                                ) : null}
                                {rx.frequency ? (
                                  <span className="text-slate-400">· {rx.frequency}</span>
                                ) : null}
                                {rx.is_tto ? (
                                  <Badge tone="brand" className="ml-auto">
                                    TTO
                                  </Badge>
                                ) : null}
                              </label>
                            </li>
                          )
                        })}
                      </ul>
                    )}
                  </div>

                  {canManage && !isSigned ? (
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={handleSave}
                        disabled={busy === 'save' || busy === 'sign'}
                        className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-60"
                      >
                        {busy === 'save' ? (
                          <Spinner className="h-4 w-4" />
                        ) : (
                          <Save className="h-4 w-4" />
                        )}
                        Save Draft
                      </button>
                      {canSign ? (
                        <button
                          type="button"
                          onClick={handleSign}
                          disabled={busy === 'sign' || busy === 'save'}
                          className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-3.5 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:opacity-60"
                        >
                          {busy === 'sign' ? (
                            <Spinner className="h-4 w-4" />
                          ) : (
                            <Send className="h-4 w-4" />
                          )}
                          Sign, Lock &amp; Release to Patient
                        </button>
                      ) : null}
                    </div>
                  ) : null}
                </div>

                {/* Printable document preview */}
                <div>
                  <div className="mb-2 flex items-center justify-between print-hide">
                    <p className="text-xs font-medium text-slate-500">
                      Document preview
                    </p>
                    <button
                      type="button"
                      onClick={handlePrint}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50"
                    >
                      <Printer className="h-3.5 w-3.5" />
                      Print / Save PDF
                    </button>
                  </div>
                  <DischargeDocument
                    summary={selected}
                    doc={doc}
                    patient={patient}
                    prescriptions={prescriptions}
                  />
                </div>
              </div>
            ) : (
              <p className="print-hide text-xs text-slate-400">
                Select a summary above to view or edit it.
              </p>
            )}
          </>
        )}
      </div>
    </Card>
  )
}

function DocRow({ label, value }) {
  if (!value) return null
  return (
    <div>
      <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
        {label}
      </p>
      <p className="mt-0.5 whitespace-pre-line text-sm leading-relaxed text-slate-700">
        {value}
      </p>
    </div>
  )
}

/** Clean, print-friendly rendering of a discharge summary document. */
function DischargeDocument({ summary, doc, patient, prescriptions }) {
  const medsById = useMemo(() => {
    const map = new Map()
    prescriptions.forEach((rx) => map.set(rx.id, rx))
    return map
  }, [prescriptions])

  const ttoMeds = doc.tto_medication_ids
    .map((id) => medsById.get(id) ?? summary?.tto_medications?.find((m) => m.id === id))
    .filter(Boolean)

  const signed = summary?.status === 'signed'

  return (
    <div className="printable rounded-xl border border-slate-200 bg-white p-6 text-slate-700 shadow-sm">
      <header className="flex items-start justify-between gap-4 border-b border-slate-200 pb-3">
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-widest text-brand-600">
            Northgate General Hospital
          </p>
          <h2 className="text-lg font-semibold text-slate-900">Discharge Summary</h2>
        </div>
        <div className="text-right text-[11px] text-slate-500">
          {signed ? (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700 ring-1 ring-inset ring-emerald-200">
              <Lock className="h-3 w-3" /> Signed
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 font-medium text-amber-700 ring-1 ring-inset ring-amber-200">
              <PencilLine className="h-3 w-3" /> Draft
            </span>
          )}
        </div>
      </header>

      <section className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
            Patient
          </p>
          <p className="mt-0.5 text-sm font-medium text-slate-800">
            {patient ? patientName(patient) : '—'}
          </p>
        </div>
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
            MRN
          </p>
          <p className="mt-0.5 font-mono text-sm text-slate-700">{patient?.mrn ?? '—'}</p>
        </div>
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
            Date of birth
          </p>
          <p className="mt-0.5 text-sm text-slate-700">
            {patient ? formatDate(patient.dob) : '—'}
            {patient?.dob ? ` (${calculateAge(patient.dob)}y)` : ''}
          </p>
        </div>
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
            Summary date
          </p>
          <p className="mt-0.5 text-sm text-slate-700">
            {formatDate(summary?.created_at)}
          </p>
        </div>
      </section>

      <div className="mt-4 space-y-4 border-t border-slate-100 pt-4">
        <DocRow label="Primary diagnosis" value={doc.primary_diagnosis} />
        <DocRow label="Clinical summary" value={doc.clinical_summary} />
        <DocRow label="Procedures performed" value={doc.procedures_performed} />
        <DocRow label="Follow-up plan" value={doc.follow_up_plan} />
      </div>

      <section className="mt-4 border-t border-slate-100 pt-4">
        <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
          To Take Out (TTO) medications
        </p>
        {ttoMeds.length === 0 ? (
          <p className="mt-1 text-sm text-slate-400">No discharge medications.</p>
        ) : (
          <table className="mt-2 w-full text-left text-xs">
            <thead className="text-[10px] uppercase tracking-wide text-slate-400">
              <tr>
                <th className="pb-1 pr-3 font-semibold">Medication</th>
                <th className="pb-1 pr-3 font-semibold">Dose</th>
                <th className="pb-1 pr-3 font-semibold">Frequency</th>
                <th className="pb-1 font-semibold">Duration</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {ttoMeds.map((med) => (
                <tr key={med.id} className="text-slate-700">
                  <td className="py-1.5 pr-3 font-medium">{med.medication_name}</td>
                  <td className="py-1.5 pr-3">{med.dosage || '—'}</td>
                  <td className="py-1.5 pr-3">{med.frequency || '—'}</td>
                  <td className="py-1.5">
                    {med.duration_days ? `${med.duration_days} days` : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {doc.red_flag_advice ? (
        <section className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3">
          <p className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wide text-rose-500">
            <AlertTriangle className="h-3.5 w-3.5" />
            Red-flag advice
          </p>
          <p className="mt-1 whitespace-pre-line text-sm leading-relaxed text-rose-700">
            {doc.red_flag_advice}
          </p>
        </section>
      ) : null}

      <footer className="mt-5 flex items-end justify-between border-t border-slate-200 pt-3 text-[11px] text-slate-500">
        <div>
          <p className="font-medium text-slate-600">Authorised by</p>
          <p>{summary?.signed_by_name || '—'}</p>
        </div>
        <div className="text-right">
          <p className="font-medium text-slate-600">Signed</p>
          <p>{summary?.signed_at ? formatDateTime(summary.signed_at) : '—'}</p>
        </div>
      </footer>
    </div>
  )
}
