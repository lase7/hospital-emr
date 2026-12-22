import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  BadgeCheck,
  CalendarDays,
  ClipboardList,
  Download,
  Droplet,
  FilePlus2,
  Lock,
  LockOpen,
  Phone,
  Pill,
  Plus,
  ShieldCheck,
  Stethoscope,
  TrendingUp,
  User,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Alert, Badge, Card, CardHeader, EmptyState, FullPageLoader, StatusBadge } from '../components/ui'
import NewEncounterForm from '../components/NewEncounterForm'
import VitalsForm from '../components/VitalsForm'
import PrescriptionForm from '../components/PrescriptionForm'
import DischargeSummarySection from '../components/DischargeSummarySection'
import EmarSection from '../components/EmarSection'
import VitalTrendChart from '../components/VitalTrendChart'
import PharmacyStatusBadge from '../components/PharmacyStatusBadge'
import PharmacyInlineActions from '../components/PharmacyInlineActions'
import { News2Badge, News2Detail, VitalFlagList, VitalReadingBadge, VitalSeverityBadge } from '../components/VitalSafetyBadge'
import { useAuth } from '../context/AuthContext'
import { can } from '../lib/roles'
import { downloadJson } from '../lib/audit'
import { metricSeverity, recordSeverity, severityForField } from '../lib/vitals'
import { calculateAge, formatDate, formatDateTime, hasAllergies, initials, patientName } from '../lib/format'

function DemographicItem({ icon: Icon, label, value }) {
  return (
    <div className="flex items-start gap-3">
      <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-500">
        <Icon className="h-4 w-4" />
      </span>
      <div className="min-w-0">
        <p className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
          {label}
        </p>
        <p className="truncate text-sm font-medium capitalize text-slate-700">{value || '—'}</p>
      </div>
    </div>
  )
}

function VitalStat({ label, value, unit, severity = 'normal' }) {
  const tones = {
    normal: 'text-slate-800',
    warning: 'text-amber-600',
    critical: 'text-rose-600',
  }
  return (
    <div className="rounded-lg bg-slate-50 px-3 py-2 text-center">
      <p className="text-[10px] font-medium uppercase tracking-wide text-slate-400">{label}</p>
      <p className={`text-sm font-semibold ${tones[severity] ?? tones.normal}`}>
        {value ?? '—'}
        {value != null && unit ? (
          <span className="ml-0.5 text-[10px] font-normal text-slate-400">{unit}</span>
        ) : null}
      </p>
      <div className="mt-1 flex justify-center">
        <VitalSeverityBadge severity={severity} className="!px-1.5 !py-0 !text-[10px]" />
      </div>
    </div>
  )
}

/** Map a single NEWS2 parameter's points to the shared severity tone. */
function news2ParamSeverity(reading, key) {
  const parameter = reading?.news2?.parameters?.find((item) => item.key === key)
  if (!parameter) return 'normal'
  if (parameter.score >= 3) return 'critical'
  if (parameter.score >= 1) return 'warning'
  return 'normal'
}

export default function PatientChart() {
  const { patientId } = useParams()
  const navigate = useNavigate()
  const { user } = useAuth()
  const canManageEncounter = can(user?.role, 'manageEncounters')
  const canViewVitals = can(user?.role, 'viewVitals')
  const canViewPrescriptions = can(user?.role, 'viewPrescriptions')
  // Exporting the chart / flagging a note confidential is a clinical action.
  const canExportFhir = can(user?.role, 'viewPatients')
  const canManageConfidentiality = canManageEncounter
  const canViewDischarge = can(user?.role, 'viewDischargeSummary')
  // The eMAR tab (record medication doses) is part of the Nurse Workspace.
  const canViewEmar = can(user?.role, 'viewNursing')
  // Pharmacist screening actions (verify / query / dispense) are pharmacist-only.
  const canScreenPharmacy = can(user?.role, 'screenPrescriptions')

  const [patient, setPatient] = useState(null)
  const [encounters, setEncounters] = useState([])
  const [vitalsByEncounter, setVitalsByEncounter] = useState({})
  const [rxByEncounter, setRxByEncounter] = useState({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [banner, setBanner] = useState('')
  const [exporting, setExporting] = useState(false)

  const [encounterModal, setEncounterModal] = useState(false)
  const [vitalsModalEncounter, setVitalsModalEncounter] = useState(null)
  const [rxModalEncounter, setRxModalEncounter] = useState(null)

  const loadChart = useCallback(async () => {
    try {
      const patientRes = await api.get(`/patients/${patientId}`)
      setPatient(patientRes.data)

      const encountersRes = await api.get('/encounters/', {
        params: { patient_id: patientId, limit: 200 },
      })
      const encounterList = encountersRes.data
      setEncounters(encounterList)

      // Only fetch records this role is permitted to see, so restricted roles
      // (e.g. pharmacist/lab tech) don't hit a 403 while opening a chart.
      const vitalsLists = canViewVitals
        ? await Promise.all(
            encounterList.map((enc) =>
              api.get('/vitals/', { params: { encounter_id: enc.id } }).then((r) => r.data),
            ),
          )
        : encounterList.map(() => [])
      const rxLists = canViewPrescriptions
        ? await Promise.all(
            encounterList.map((enc) =>
              api
                .get('/prescriptions/', { params: { encounter_id: enc.id } })
                .then((r) => r.data),
            ),
          )
        : encounterList.map(() => [])

      const vitalsMap = {}
      const rxMap = {}
      encounterList.forEach((enc, index) => {
        vitalsMap[enc.id] = vitalsLists[index]
        rxMap[enc.id] = rxLists[index]
      })
      setVitalsByEncounter(vitalsMap)
      setRxByEncounter(rxMap)
      setError('')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [patientId, canViewVitals, canViewPrescriptions])

  useEffect(() => {
    setLoading(true)
    loadChart()
  }, [loadChart])

  async function handleExportFhir() {
    setExporting(true)
    setBanner('')
    try {
      const { data } = await api.get(`/patients/${patientId}/fhir`)
      downloadJson(data, `${patient?.mrn ?? 'patient'}.fhir.json`)
      setBanner('FHIR R4 bundle exported (the read is recorded in the audit log).')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setExporting(false)
    }
  }

  async function handleToggleConfidentiality(encounter) {
    setBanner('')
    try {
      const { data } = await api.post(`/encounters/${encounter.id}/confidentiality`, {
        is_confidential: !encounter.is_confidential,
      })
      setBanner(
        data.is_confidential
          ? 'Encounter marked confidential (hidden from the patient record).'
          : 'Encounter confidentiality removed.',
      )
      await loadChart()
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  // Called after a pharmacist screens a prescription from the chart; refreshes
  // the encounter cards so the new pharmacy state is reflected immediately.
  async function handlePharmacyChanged(message) {
    if (message) setBanner(message)
    await loadChart()
  }

  // Flatten all vitals across encounters, newest first.
  const vitalsHistory = useMemo(() => {
    return encounters
      .flatMap((enc) =>
        (vitalsByEncounter[enc.id] ?? []).map((record) => ({ ...record, encounter: enc })),
      )
      .sort((a, b) => new Date(b.recorded_at) - new Date(a.recorded_at))
  }, [encounters, vitalsByEncounter])

  const latestVitals = vitalsHistory[0]
  const openEncounters = encounters.filter((enc) => enc.status === 'open').length
  const allPrescriptions = useMemo(
    () => encounters.flatMap((enc) => rxByEncounter[enc.id] ?? []),
    [encounters, rxByEncounter],
  )
  const totalPrescriptions = allPrescriptions.length

  if (loading) return <FullPageLoader label="Loading patient chart…" />

  if (error && !patient) {
    return (
      <div className="mx-auto max-w-lg space-y-4 py-16">
        <Alert tone="red">{error}</Alert>
        <Link
          to="/patients"
          className="inline-flex items-center gap-2 text-sm font-medium text-brand-600 hover:text-brand-700"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Patient Directory
        </Link>
      </div>
    )
  }

  const allergyFlag = hasAllergies(patient?.allergies)

  return (
    <div className="animate-fade-in space-y-5">
      {/* Breadcrumb + actions */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => navigate('/patients')}
          className="inline-flex items-center gap-2 text-sm font-medium text-slate-500 transition hover:text-slate-800"
        >
          <ArrowLeft className="h-4 w-4" />
          Patient Directory
        </button>
          <div className="flex flex-wrap items-center gap-2">
          {canExportFhir ? (
            <button
              type="button"
              onClick={handleExportFhir}
              disabled={exporting}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm transition hover:bg-slate-50 disabled:opacity-60"
            >
              <Download className="h-4 w-4" />
              {exporting ? 'Exporting…' : 'Export FHIR'}
            </button>
          ) : null}
          {canManageEncounter ? (
            <button
              type="button"
              onClick={() => setEncounterModal(true)}
              className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700"
            >
              <FilePlus2 className="h-4 w-4" />
              Log Encounter
            </button>
        ) : null}
        </div>
      </div>

      {banner ? <Alert tone="green">{banner}</Alert> : null}
      {error ? <Alert tone="red">{error}</Alert> : null}

      {/* Chart header */}
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 bg-gradient-to-r from-slate-50 to-white px-6 py-5">
          <div className="flex items-center gap-4">
            <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-600 text-lg font-semibold text-white shadow-sm">
              {initials(patient)}
            </span>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-lg font-semibold tracking-tight text-slate-900">
                  {patientName(patient)}
                </h1>
                {patient.blood_group ? <Badge tone="red">{patient.blood_group}</Badge> : null}
              </div>
              <p className="mt-0.5 font-mono text-xs text-slate-500">{patient.mrn}</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-6">
            <div className="text-center">
              <p className="text-lg font-semibold text-slate-800">{encounters.length}</p>
              <p className="text-[11px] uppercase tracking-wide text-slate-400">Encounters</p>
            </div>
            <div className="text-center">
              <p className="text-lg font-semibold text-amber-600">{openEncounters}</p>
              <p className="text-[11px] uppercase tracking-wide text-slate-400">Open</p>
            </div>
            <div className="text-center">
              <p className="text-lg font-semibold text-slate-800">{totalPrescriptions}</p>
              <p className="text-[11px] uppercase tracking-wide text-slate-400">Rx</p>
            </div>
          </div>
        </div>

        {/* Allergies banner */}
        <div className="px-6 py-4">
          {allergyFlag ? (
            <div className="flex items-start gap-3 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-500" />
              <div>
                <p className="text-sm font-semibold text-rose-700">Allergy alert</p>
                <p className="text-sm text-rose-600">{patient.allergies}</p>
              </div>
            </div>
          ) : (
            <div className="flex items-center gap-3 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3">
              <ShieldCheck className="h-5 w-5 shrink-0 text-emerald-500" />
              <p className="text-sm font-medium text-emerald-700">
                No known allergies recorded
              </p>
            </div>
          )}
        </div>

        {/* Demographics */}
        <div className="grid grid-cols-2 gap-4 border-t border-slate-100 px-6 py-5 sm:grid-cols-3 lg:grid-cols-5">
          <DemographicItem icon={CalendarDays} label="Date of birth" value={formatDate(patient.dob)} />
          <DemographicItem
            icon={User}
            label="Age"
            value={calculateAge(patient.dob) != null ? `${calculateAge(patient.dob)} years` : '—'}
          />
          <DemographicItem icon={User} label="Gender" value={patient.gender} />
          <DemographicItem icon={Phone} label="Phone" value={patient.phone} />
          <DemographicItem icon={Droplet} label="Blood group" value={patient.blood_group} />
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Encounters */}
        <div className="space-y-5 lg:col-span-2">
          <Card>
            <CardHeader
              icon={ClipboardList}
              title="Encounters"
              subtitle={`${encounters.length} recorded visit${encounters.length === 1 ? '' : 's'}`}
              action={
                canManageEncounter ? (
                  <button
                    type="button"
                    onClick={() => setEncounterModal(true)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    New
                  </button>
                ) : null
              }
            />
            {encounters.length === 0 ? (
              <EmptyState
                icon={Stethoscope}
                title="No encounters recorded"
                description="Log the first clinical encounter for this patient."
                action={
                  canManageEncounter ? (
                    <button
                      type="button"
                      onClick={() => setEncounterModal(true)}
                      className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-3.5 py-2 text-sm font-semibold text-white transition hover:bg-brand-700"
                    >
                      <FilePlus2 className="h-4 w-4" />
                      Log Encounter
                    </button>
                  ) : null
                }
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {encounters.map((enc) => (
                  <EncounterCard
                    key={enc.id}
                    encounter={enc}
                    vitals={vitalsByEncounter[enc.id] ?? []}
                    prescriptions={rxByEncounter[enc.id] ?? []}
                    canManage={canManageEncounter}
                    canManageConfidentiality={canManageConfidentiality}
                    canScreenPharmacy={canScreenPharmacy}
                    onAddVitals={() => setVitalsModalEncounter(enc)}
                    onAddPrescription={() => setRxModalEncounter(enc)}
                    onToggleConfidential={() => handleToggleConfidentiality(enc)}
                    onPharmacyChanged={handlePharmacyChanged}
                  />
                ))}
              </ul>
            )}
          </Card>
        </div>

        {/* Vitals history */}
        <div className="space-y-5">
          <Card>
            <CardHeader
              icon={Activity}
              title="Latest vitals"
              subtitle={latestVitals ? formatDateTime(latestVitals.recorded_at) : 'No data'}
              action={
                latestVitals ? (
                  <div className="flex flex-wrap items-center justify-end gap-1.5">
                    <VitalReadingBadge reading={latestVitals} />
                    <News2Badge reading={latestVitals} />
                  </div>
                ) : null
              }
            />
            <div className="px-5 py-4">
              {latestVitals ? (
                <>
                  <div className="grid grid-cols-2 gap-2">
                    <VitalStat
                      label="Blood pressure"
                      value={`${latestVitals.bp_systolic ?? '—'}/${latestVitals.bp_diastolic ?? '—'}`}
                      unit="mmHg"
                      severity={metricSeverity(latestVitals, ['bp_systolic', 'bp_diastolic'])}
                    />
                    <VitalStat
                      label="Heart rate"
                      value={latestVitals.heart_rate}
                      unit="bpm"
                      severity={severityForField(latestVitals, 'heart_rate') ?? 'normal'}
                    />
                    <VitalStat
                      label="Temperature"
                      value={latestVitals.temp_c}
                      unit="°C"
                      severity={severityForField(latestVitals, 'temp_c') ?? 'normal'}
                    />
                    <VitalStat
                      label="SpO₂"
                      value={latestVitals.spo2}
                      unit="%"
                      severity={severityForField(latestVitals, 'spo2') ?? 'normal'}
                    />
                    <VitalStat
                      label="Respiration"
                      value={latestVitals.respiratory_rate}
                      unit="/min"
                      severity={news2ParamSeverity(latestVitals, 'respiratory_rate')}
                    />
                    <VitalStat
                      label="Consciousness"
                      value={
                        latestVitals.consciousness
                          ? latestVitals.consciousness.charAt(0).toUpperCase() +
                            latestVitals.consciousness.slice(1)
                          : null
                      }
                      severity={news2ParamSeverity(latestVitals, 'consciousness')}
                    />
                  </div>
                  {latestVitals.on_supplemental_oxygen ? (
                    <p className="mt-2 text-[11px] font-medium text-brand-600">
                      On supplemental oxygen
                    </p>
                  ) : null}
                  {latestVitals.flags?.length ? (
                    <div
                      className={`mt-3 rounded-lg border px-3 py-2 ${
                        recordSeverity(latestVitals) === 'critical'
                          ? 'border-rose-200 bg-rose-50/60'
                          : 'border-amber-200 bg-amber-50/60'
                      }`}
                    >
                      <VitalFlagList reading={latestVitals} />
                    </div>
                  ) : null}
                  <News2Detail reading={latestVitals} className="mt-3" />
                </>
              ) : (
                <p className="py-6 text-center text-sm text-slate-400">
                  No vitals recorded yet.
                </p>
              )}
            </div>
          </Card>

          <Card>
            <CardHeader
              icon={TrendingUp}
              title="Vitals trend"
              subtitle={`${vitalsHistory.length} reading${vitalsHistory.length === 1 ? '' : 's'} over time`}
            />
            <div className="px-2 py-4 sm:px-4">
              <VitalTrendChart vitals={vitalsHistory} />
            </div>
          </Card>

          <Card>
            <CardHeader
              icon={Activity}
              title="Vitals history"
              subtitle={`${vitalsHistory.length} reading${vitalsHistory.length === 1 ? '' : 's'}`}
            />
            {vitalsHistory.length === 0 ? (
              <p className="px-5 py-8 text-center text-sm text-slate-400">
                Vitals recorded in encounters will appear here.
              </p>
            ) : (
              <div className="max-h-[420px] overflow-y-auto">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-slate-50 text-[10px] uppercase tracking-wide text-slate-400">
                    <tr>
                      <th className="px-3 py-2 font-semibold">Date</th>
                      <th className="px-3 py-2 font-semibold">BP</th>
                      <th className="px-3 py-2 font-semibold">HR</th>
                      <th className="px-3 py-2 font-semibold">SpO₂</th>
                      <th className="px-3 py-2 font-semibold">NEWS2</th>
                      <th className="px-3 py-2 font-semibold">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-50">
                    {vitalsHistory.map((record) => (
                      <tr key={record.id} className="text-slate-600">
                        <td className="whitespace-nowrap px-3 py-2">
                          {formatDate(record.recorded_at)}
                        </td>
                        <td className="px-3 py-2">
                          {record.bp_systolic ?? '—'}/{record.bp_diastolic ?? '—'}
                        </td>
                        <td className="px-3 py-2">{record.heart_rate ?? '—'}</td>
                        <td className="px-3 py-2">{record.spo2 ?? '—'}</td>
                        <td className="px-3 py-2">
                          <News2Badge reading={record} showBand={false} />
                        </td>
                        <td className="px-3 py-2">
                          <VitalReadingBadge reading={record} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      </div>

      {/* Discharge summary builder / TTO workflow */}
      {canViewDischarge ? (
        <DischargeSummarySection
          key={patientId}
          patientId={Number(patientId)}
          patient={patient}
          prescriptions={allPrescriptions}
        />
      ) : null}

      {/* eMAR — record medication doses (Nurse Workspace). */}
      {canViewEmar ? (
        <EmarSection patientId={Number(patientId)} onRecorded={loadChart} />
      ) : null}

      {/* Data-entry modals */}
      <NewEncounterForm
        open={encounterModal}
        onClose={() => setEncounterModal(false)}
        patientId={Number(patientId)}
        onCreated={loadChart}
      />
      <VitalsForm
        open={Boolean(vitalsModalEncounter)}
        onClose={() => setVitalsModalEncounter(null)}
        encounterId={vitalsModalEncounter?.id}
        onCreated={loadChart}
      />
      <PrescriptionForm
        open={Boolean(rxModalEncounter)}
        onClose={() => setRxModalEncounter(null)}
        encounterId={rxModalEncounter?.id}
        patientAllergies={patient?.allergies}
        onCreated={loadChart}
      />
    </div>
  )
}

function EncounterCard({
  encounter,
  vitals,
  prescriptions,
  canManage,
  canManageConfidentiality,
  canScreenPharmacy,
  onAddVitals,
  onAddPrescription,
  onToggleConfidential,
  onPharmacyChanged,
}) {
  const latest = vitals[0]
  return (
    <li className="px-5 py-4 transition hover:bg-slate-50/60">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <CalendarDays className="h-4 w-4 text-slate-400" />
            <span className="text-sm font-semibold text-slate-800">
              {formatDateTime(encounter.visit_date)}
            </span>
            <StatusBadge status={encounter.status} />
            {encounter.is_confidential ? (
              <Badge tone="amber">
                <Lock className="h-3 w-3" />
                Confidential
              </Badge>
            ) : null}
          </div>
          <p className="mt-1.5 text-sm text-slate-600">
            <span className="font-medium text-slate-500">Complaint:</span>{' '}
            {encounter.chief_complaint || '—'}
          </p>
          <p className="mt-0.5 text-sm text-slate-600">
            <span className="font-medium text-slate-500">Diagnosis:</span>{' '}
            {encounter.diagnosis || '—'}
          </p>
          {encounter.notes ? (
            <p className="mt-1.5 rounded-md bg-slate-50 px-3 py-2 text-xs leading-relaxed text-slate-500">
              {encounter.notes}
            </p>
          ) : null}
        </div>
        {canManage || canManageConfidentiality ? (
          <div className="flex shrink-0 gap-2">
            {canManageConfidentiality ? (
              <button
                type="button"
                onClick={onToggleConfidential}
                title={
                  encounter.is_confidential
                    ? 'Remove confidentiality'
                    : 'Mark as confidential (hidden from patient record)'
                }
                className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                  encounter.is_confidential
                    ? 'border-amber-300 bg-amber-50 text-amber-700 hover:bg-amber-100'
                    : 'border-slate-300 text-slate-600 hover:border-brand-300 hover:text-brand-700'
                }`}
              >
                {encounter.is_confidential ? (
                  <LockOpen className="h-3.5 w-3.5" />
                ) : (
                  <Lock className="h-3.5 w-3.5" />
                )}
                {encounter.is_confidential ? 'Unlock' : 'Confidential'}
              </button>
            ) : null}
            {canManage ? (
              <>
                <button
                  type="button"
                  onClick={onAddVitals}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:border-brand-300 hover:text-brand-700"
                >
                  <Activity className="h-3.5 w-3.5" />
                  Vitals
                </button>
                <button
                  type="button"
                  onClick={onAddPrescription}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:border-brand-300 hover:text-brand-700"
                >
                  <Pill className="h-3.5 w-3.5" />
                  Rx
                </button>
              </>
            ) : null}
          </div>
        ) : null}
      </div>

      {/* Inline vitals summary */}
      {latest ? (
        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
          <span className="inline-flex items-center gap-1">
            <BadgeCheck className="h-3.5 w-3.5 text-brand-500" />
            Latest vitals
          </span>
          <span>
            BP <strong className="text-slate-700">{latest.bp_systolic ?? '—'}/{latest.bp_diastolic ?? '—'}</strong>
          </span>
          <span>
            HR <strong className="text-slate-700">{latest.heart_rate ?? '—'}</strong>
          </span>
          <span>
            Temp <strong className="text-slate-700">{latest.temp_c ?? '—'}°C</strong>
          </span>
          <span>
            SpO₂ <strong className="text-slate-700">{latest.spo2 ?? '—'}%</strong>
          </span>
          {latest.respiratory_rate != null ? (
            <span>
              RR <strong className="text-slate-700">{latest.respiratory_rate}</strong>
            </span>
          ) : null}
          <News2Badge reading={latest} />
        </div>
      ) : null}

      {/* Prescriptions */}
      <div className="mt-3">
        <p className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
          <Pill className="h-3.5 w-3.5" />
          Prescriptions ({prescriptions.length})
        </p>
        {prescriptions.length === 0 ? (
          <p className="text-xs text-slate-400">No medications prescribed.</p>
        ) : (
          <ul className="flex flex-wrap gap-2">
            {prescriptions.map((rx) => (
              <li
                key={rx.id}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
              >
                <span className="font-medium text-slate-700">{rx.medication_name}</span>
                <PharmacyStatusBadge status={rx.pharmacy_status} className="ml-1.5" />
                <PharmacyInlineActions
                  prescription={rx}
                  canScreen={canScreenPharmacy}
                  onChanged={onPharmacyChanged}
                />
                {rx.dosage ? <span className="text-slate-500"> · {rx.dosage}</span> : null}
                {rx.frequency ? (
                  <span className="text-slate-400"> · {rx.frequency}</span>
                ) : null}
                {rx.duration_days ? (
                  <span className="text-slate-400"> · {rx.duration_days}d</span>
                ) : null}
                {rx.is_tto ? (
                  <span className="ml-1.5 rounded-full bg-brand-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-brand-600 ring-1 ring-inset ring-brand-200">
                    TTO
                  </span>
                ) : null}
                {rx.pharmacy_verified_at ? (
                  <span
                    className="ml-1 text-[10px] text-emerald-600"
                    title={`Pharmacy verified ${formatDateTime(rx.pharmacy_verified_at)}`}
                  >
                    ✓ verified
                  </span>
                ) : null}
                {rx.pharmacy_query_note ? (
                  <span className="mt-1.5 flex w-full items-start gap-1.5 rounded-md bg-rose-50 px-2 py-1 text-[11px] text-rose-700">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>
                      <span className="font-semibold">Queried by pharmacy:</span>{" "}
                      {rx.pharmacy_query_note}
                    </span>
                  </span>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </div>
    </li>
  )
}
