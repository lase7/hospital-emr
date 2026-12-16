import { useEffect, useState } from 'react'
import { CalendarClock, CalendarPlus, Stethoscope, XCircle } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import {
  Alert,
  Badge,
  Card,
  EmptyState,
  FormField,
  FullPageLoader,
  inputClass,
} from '../components/ui'
import Modal from '../components/Modal'
import { formatDateTime, isFuture } from '../lib/format'

const STATUS_TONES = {
  scheduled: 'brand',
  completed: 'green',
  cancelled: 'red',
}

function ApptStatus({ status }) {
  return (
    <Badge tone={STATUS_TONES[status] ?? 'neutral'}>
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </Badge>
  )
}

const TABS = [
  { key: 'upcoming', label: 'Upcoming' },
  { key: 'past', label: 'Past' },
]

export default function PortalAppointments() {
  const [appointments, setAppointments] = useState([])
  const [doctors, setDoctors] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [tab, setTab] = useState('upcoming')

  const [bookOpen, setBookOpen] = useState(false)
  const [form, setForm] = useState({ doctor_id: '', scheduled_at: '', reason: '' })
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')

  const [cancellingId, setCancellingId] = useState(null)

  useEffect(() => {
    let active = true
    async function run() {
      try {
        const [apptRes, docRes] = await Promise.all([
          api.get('/portal/appointments'),
          api.get('/portal/doctors'),
        ])
        if (!active) return
        setAppointments(apptRes.data)
        setDoctors(docRes.data)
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
  }, [])

  async function refresh() {
    const { data } = await api.get('/portal/appointments')
    setAppointments(data)
  }

  async function handleBook(event) {
    event.preventDefault()
    if (!form.doctor_id) return setFormError('Please choose a doctor.')
    if (!form.scheduled_at) return setFormError('Please choose a date and time.')
    if (!isFuture(form.scheduled_at)) {
      return setFormError('Please choose a date and time in the future.')
    }
    setSaving(true)
    setFormError('')
    try {
      await api.post('/portal/appointments', {
        doctor_id: Number(form.doctor_id),
        scheduled_at: form.scheduled_at,
        reason: form.reason || null,
      })
      setBookOpen(false)
      setForm({ doctor_id: '', scheduled_at: '', reason: '' })
      setTab('upcoming')
      setNotice('Your appointment has been booked.')
      await refresh()
    } catch (err) {
      setFormError(getErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  async function handleCancel(appointment) {
    setCancellingId(appointment.id)
    setError('')
    setNotice('')
    try {
      await api.patch(`/portal/appointments/${appointment.id}/cancel`)
      setNotice('Appointment cancelled.')
      await refresh()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setCancellingId(null)
    }
  }

  if (loading) return <FullPageLoader label="Loading your appointments…" />

  const isUpcoming = (appt) => appt.status === 'scheduled' && isFuture(appt.scheduled_at)
  const upcoming = appointments
    .filter(isUpcoming)
    .sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at))
  const past = appointments
    .filter((appt) => !isUpcoming(appt))
    .sort((a, b) => b.scheduled_at.localeCompare(a.scheduled_at))
  const shown = tab === 'upcoming' ? upcoming : past

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Appointments</h1>
          <p className="mt-1 text-sm text-slate-500">
            Book a visit and manage your upcoming appointments.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setFormError('')
            setBookOpen(true)
          }}
          className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700"
        >
          <CalendarPlus className="h-4 w-4" />
          Book appointment
        </button>
      </div>

      {error ? <Alert tone="red">{error}</Alert> : null}
      {notice ? <Alert tone="green">{notice}</Alert> : null}

      <Card>
        <div className="flex flex-wrap gap-1 border-b border-slate-100 px-2">
          {TABS.map((t) => {
            const count = t.key === 'upcoming' ? upcoming.length : past.length
            const active = tab === t.key
            return (
              <button
                key={t.key}
                type="button"
                onClick={() => setTab(t.key)}
                className={`inline-flex items-center gap-2 border-b-2 px-3.5 py-2.5 text-sm font-medium transition ${
                  active
                    ? 'border-brand-600 text-brand-700'
                    : 'border-transparent text-slate-500 hover:text-slate-800'
                }`}
              >
                {t.label}
                <span
                  className={`rounded-full px-1.5 text-[11px] ${
                    active ? 'bg-brand-50 text-brand-700' : 'bg-slate-100 text-slate-500'
                  }`}
                >
                  {count}
                </span>
              </button>
            )
          })}
        </div>

        <div className="p-5">
          {shown.length === 0 ? (
            <EmptyState
              icon={Stethoscope}
              title={tab === 'upcoming' ? 'No upcoming appointments' : 'No past appointments'}
              description={
                tab === 'upcoming'
                  ? 'Book an appointment to see it listed here.'
                  : 'Your completed and cancelled visits will appear here.'
              }
              action={
                tab === 'upcoming' ? (
                  <button
                    type="button"
                    onClick={() => {
                      setFormError('')
                      setBookOpen(true)
                    }}
                    className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-3.5 py-2 text-sm font-semibold text-white transition hover:bg-brand-700"
                  >
                    <CalendarPlus className="h-4 w-4" />
                    Book appointment
                  </button>
                ) : null
              }
            />
          ) : (
            <ul className="space-y-3">
              {shown.map((appt) => (
                <li key={appt.id} className="rounded-lg border border-slate-200 p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <span className="mt-0.5 flex h-10 w-10 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                        <CalendarClock className="h-5 w-5" />
                      </span>
                      <div>
                        <p className="text-sm font-semibold text-slate-800">
                          {formatDateTime(appt.scheduled_at)}
                        </p>
                        <p className="text-xs text-slate-500">
                          with {appt.doctor_name ?? 'your care team'}
                        </p>
                        {appt.reason ? (
                          <p className="mt-1.5 text-sm text-slate-600">{appt.reason}</p>
                        ) : null}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <ApptStatus status={appt.status} />
                      {isUpcoming(appt) ? (
                        <button
                          type="button"
                          onClick={() => handleCancel(appt)}
                          disabled={cancellingId === appt.id}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 px-3 py-1.5 text-xs font-semibold text-rose-600 transition hover:bg-rose-50 disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          <XCircle className="h-3.5 w-3.5" />
                          {cancellingId === appt.id ? 'Cancelling…' : 'Cancel'}
                        </button>
                      ) : null}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Card>

      <Modal
        open={bookOpen}
        onClose={() => setBookOpen(false)}
        title="Book an appointment"
        subtitle="Choose a doctor and a time that suits you."
        footer={
          <>
            <button
              type="button"
              onClick={() => setBookOpen(false)}
              className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              form="book-appointment-form"
              disabled={saving}
              className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {saving ? 'Booking…' : 'Book appointment'}
            </button>
          </>
        }
      >
        <form id="book-appointment-form" onSubmit={handleBook} className="space-y-4">
          {formError ? <Alert tone="red">{formError}</Alert> : null}
          <FormField label="Doctor" htmlFor="appt-doctor" required>
            <select
              id="appt-doctor"
              className={inputClass}
              value={form.doctor_id}
              onChange={(event) => setForm({ ...form, doctor_id: event.target.value })}
            >
              <option value="">Select a doctor…</option>
              {doctors.map((doc) => (
                <option key={doc.id} value={doc.id}>
                  {doc.full_name}
                </option>
              ))}
            </select>
          </FormField>
          <FormField label="Date & time" htmlFor="appt-when" required>
            <input
              id="appt-when"
              type="datetime-local"
              className={inputClass}
              value={form.scheduled_at}
              onChange={(event) => setForm({ ...form, scheduled_at: event.target.value })}
            />
          </FormField>
          <FormField
            label="Reason for visit"
            htmlFor="appt-reason"
            hint="Optional — helps the care team prepare."
          >
            <textarea
              id="appt-reason"
              rows={3}
              className={inputClass}
              value={form.reason}
              placeholder="e.g. Persistent headaches"
              onChange={(event) => setForm({ ...form, reason: event.target.value })}
            />
          </FormField>
        </form>
      </Modal>
    </div>
  )
}
