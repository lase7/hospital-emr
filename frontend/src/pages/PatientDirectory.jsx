import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertTriangle,
  ChevronRight,
  Phone,
  Search,
  UserPlus,
  Users,
  X,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import RegisterPatientModal from '../components/RegisterPatientModal'
import { Badge, Alert, Card, EmptyState, Spinner } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { can } from '../lib/roles'
import { calculateAge, hasAllergies, initials, patientName } from '../lib/format'

export default function PatientDirectory() {
  const navigate = useNavigate()
  const { user } = useAuth()
  const canRegister = can(user?.role, 'managePatients')
  // The registry endpoint is staff-only: a patient calling it would receive a
  // 403, so the fetch below must never run for the patient role.
  const isStaff = Boolean(user?.role) && user.role !== 'patient'
  const [patients, setPatients] = useState([])
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(isStaff)
  const [error, setError] = useState('')
  const [modalOpen, setModalOpen] = useState(false)
  const [banner, setBanner] = useState('')
  const firstLoad = useRef(true)

  // Debounced, live search against the backend (staff only).
  useEffect(() => {
    if (!isStaff) return undefined

    const term = query.trim()
    const controller = new AbortController()

    // Skip the debounce delay on the very first render for snappier paint.
    const delay = firstLoad.current ? 0 : 300
    firstLoad.current = false

    setLoading(true)
    const timer = setTimeout(async () => {
      try {
        const { data } = await api.get('/patients/', {
          params: term ? { q: term } : { limit: 100 },
          signal: controller.signal,
        })
        setPatients(data)
        setError('')
      } catch (err) {
        if (err.name !== 'CanceledError' && err.code !== 'ERR_CANCELED') {
          setError(getErrorMessage(err))
        }
      } finally {
        setLoading(false)
      }
    }, delay)

    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [query, isStaff])

  function handleCreated(patient) {
    setBanner(`Patient ${patientName(patient)} (${patient.mrn}) registered.`)
    // If a search filter is active, clear it so the new patient is visible.
    if (query) {
      setQuery('')
    } else {
      setPatients((prev) => [...prev, patient])
    }
  }

  const summary = useMemo(() => `${patients.length} record${patients.length === 1 ? '' : 's'}`, [patients])

  // Patients have no access to the staff registry — show a clear notice instead
  // of firing a request that would 403.
  if (!isStaff) {
    return (
      <div className="animate-fade-in">
        <Card>
          <EmptyState
            icon={Users}
            title="Patient directory is staff-only"
            description="Your account doesn’t have access to the patient registry."
          />
        </Card>
      </div>
    )
  }

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Patient Directory
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Search the registry by name or MRN, or register a new patient.
          </p>
        </div>
        {canRegister ? (
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700"
          >
            <UserPlus className="h-4 w-4" />
            Register Patient
          </button>
        ) : null}
      </div>

      {banner ? (
        <Alert tone="green">
          <div className="flex items-center justify-between gap-3">
            <span>{banner}</span>
            <button
              type="button"
              onClick={() => setBanner('')}
              className="text-emerald-600 hover:text-emerald-800"
              aria-label="Dismiss"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </Alert>
      ) : null}

      {error ? <Alert tone="red">{error}</Alert> : null}

      <Card>
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-4 py-3">
          <div className="relative min-w-0 flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search by name or MRN…"
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-9 text-sm text-slate-800 placeholder:text-slate-400 shadow-sm transition focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
              autoFocus
            />
            {query ? (
              <button
                type="button"
                onClick={() => setQuery('')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-0.5 text-slate-400 hover:text-slate-600"
                aria-label="Clear search"
              >
                <X className="h-4 w-4" />
              </button>
            ) : null}
          </div>
          <div className="flex items-center gap-2 text-xs text-slate-500">
            {loading ? <Spinner className="h-3.5 w-3.5 text-brand-600" /> : null}
            <span>{loading ? 'Searching…' : summary}</span>
          </div>
        </div>

        {!loading && patients.length === 0 ? (
          <EmptyState
            icon={query ? Search : Users}
            title={query ? 'No matching patients' : 'No patients yet'}
            description={
              query
                ? `No records match “${query}”. Try a different name or MRN.`
                : 'Register your first patient to get started.'
            }
            action={
              !query && canRegister ? (
                <button
                  type="button"
                  onClick={() => setModalOpen(true)}
                  className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-3.5 py-2 text-sm font-semibold text-white transition hover:bg-brand-700"
                >
                  <UserPlus className="h-4 w-4" />
                  Register Patient
                </button>
              ) : null
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] border-collapse text-left">
              <thead>
                <tr className="border-b border-slate-100 text-[11px] uppercase tracking-wide text-slate-400">
                  <th className="px-5 py-3 font-semibold">Patient</th>
                  <th className="px-5 py-3 font-semibold">MRN</th>
                  <th className="px-5 py-3 font-semibold">Age / Gender</th>
                  <th className="px-5 py-3 font-semibold">Blood</th>
                  <th className="px-5 py-3 font-semibold">Contact</th>
                  <th className="px-5 py-3 font-semibold">Allergies</th>
                  <th className="px-5 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {patients.map((patient) => (
                  <tr
                    key={patient.id}
                    onClick={() => navigate(`/patients/${patient.id}`)}
                    className="cursor-pointer transition hover:bg-slate-50"
                  >
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-3">
                        <span className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-50 text-xs font-semibold text-brand-700">
                          {initials(patient)}
                        </span>
                        <span className="font-medium text-slate-800">
                          {patientName(patient)}
                        </span>
                      </div>
                    </td>
                    <td className="px-5 py-3 font-mono text-xs text-slate-500">
                      {patient.mrn}
                    </td>
                    <td className="px-5 py-3 text-sm text-slate-600">
                      {calculateAge(patient.dob)} yrs &middot;{' '}
                      <span className="capitalize">{patient.gender}</span>
                    </td>
                    <td className="px-5 py-3">
                      {patient.blood_group ? (
                        <Badge tone="red">{patient.blood_group}</Badge>
                      ) : (
                        <span className="text-sm text-slate-400">—</span>
                      )}
                    </td>
                    <td className="px-5 py-3 text-sm text-slate-600">
                      {patient.phone ? (
                        <span className="inline-flex items-center gap-1.5">
                          <Phone className="h-3.5 w-3.5 text-slate-400" />
                          {patient.phone}
                        </span>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="px-5 py-3">
                      {hasAllergies(patient.allergies) ? (
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-rose-600">
                          <AlertTriangle className="h-3.5 w-3.5" />
                          {patient.allergies}
                        </span>
                      ) : (
                        <span className="text-xs text-slate-400">None</span>
                      )}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <ChevronRight className="ml-auto h-4 w-4 text-slate-300" />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <RegisterPatientModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onCreated={handleCreated}
      />
    </div>
  )
}
