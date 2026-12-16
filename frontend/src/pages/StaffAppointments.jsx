import { useEffect, useState } from 'react'
import { CalendarClock, RefreshCw } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Alert, Badge, Card, EmptyState, FullPageLoader, inputClass } from '../components/ui'
import { formatDateTime } from '../lib/format'

const STATUS_TONES = {
  scheduled: 'brand',
  completed: 'green',
  cancelled: 'red',
}

const STATUS_OPTIONS = [
  { value: '', label: 'All statuses' },
  { value: 'scheduled', label: 'Scheduled' },
  { value: 'completed', label: 'Completed' },
  { value: 'cancelled', label: 'Cancelled' },
]

function ApptStatus({ status }) {
  return (
    <Badge tone={STATUS_TONES[status] ?? 'neutral'}>
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </Badge>
  )
}

export default function StaffAppointments() {
  const [appointments, setAppointments] = useState([])
  const [statusFilter, setStatusFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function run() {
      try {
        const params = statusFilter ? { status: statusFilter } : {}
        const { data } = await api.get('/appointments/', { params })
        if (!active) return
        setAppointments(data)
        setError('')
      } catch (err) {
        if (active) setError(getErrorMessage(err))
      } finally {
        if (active) setLoading(false)
      }
    }
    run()
    return () => {
      active = false
    }
  }, [statusFilter])

  if (loading) return <FullPageLoader label="Loading appointments…" />

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Appointments</h1>
          <p className="mt-1 text-sm text-slate-500">
            All booked visits across the hospital.
          </p>
        </div>
        <label className="flex items-center gap-2 text-xs font-medium text-slate-500">
          <RefreshCw className="h-3.5 w-3.5" />
          <select
            className={`${inputClass} w-44`}
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value)}
          >
            {STATUS_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
      </div>

      {error ? <Alert tone="red">{error}</Alert> : null}

      <Card>
        {appointments.length === 0 ? (
          <EmptyState
            icon={CalendarClock}
            title="No appointments found"
            description={
              statusFilter
                ? 'Try a different status filter.'
                : 'Booked appointments will appear here.'
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-[11px] uppercase tracking-wide text-slate-400">
                  <th className="px-5 py-3 font-semibold">Patient</th>
                  <th className="px-5 py-3 font-semibold">Doctor</th>
                  <th className="px-5 py-3 font-semibold">Scheduled</th>
                  <th className="px-5 py-3 font-semibold">Reason</th>
                  <th className="px-5 py-3 font-semibold">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {appointments.map((appt) => (
                  <tr key={appt.id} className="text-slate-600">
                    <td className="px-5 py-3">
                      <span className="font-medium text-slate-800">
                        {appt.patient_name ?? `Patient #${appt.patient_id}`}
                      </span>
                    </td>
                    <td className="px-5 py-3">{appt.doctor_name ?? `Doctor #${appt.doctor_id}`}</td>
                    <td className="whitespace-nowrap px-5 py-3">
                      {formatDateTime(appt.scheduled_at)}
                    </td>
                    <td className="px-5 py-3">{appt.reason || '—'}</td>
                    <td className="px-5 py-3">
                      <ApptStatus status={appt.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
