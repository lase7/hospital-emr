import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  CalendarClock,
  CalendarDays,
  CalendarPlus,
  ClipboardList,
  FlaskConical,
  HeartPulse,
  Pill,
  ShieldCheck,
  Stethoscope,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import {
  Alert,
  Badge,
  Card,
  CardHeader,
  EmptyState,
  FullPageLoader,
  StatusBadge,
} from '../components/ui'
import { useAuth } from '../context/AuthContext'
import {
  calculateAge,
  formatDate,
  formatDateTime,
  hasAllergies,
  initials,
  isFuture,
} from '../lib/format'

function StatCard({ icon: Icon, label, value, tone = 'brand' }) {
  const tones = {
    brand: 'bg-brand-50 text-brand-700',
    green: 'bg-emerald-50 text-emerald-700',
    amber: 'bg-amber-50 text-amber-700',
    blue: 'bg-sky-50 text-sky-700',
  }
  return (
    <Card className="flex items-center gap-3 px-4 py-3.5">
      <span className={`flex h-10 w-10 items-center justify-center rounded-lg ${tones[tone]}`}>
        <Icon className="h-5 w-5" />
      </span>
      <div>
        <p className="text-lg font-semibold leading-tight text-slate-800">{value}</p>
        <p className="text-[11px] uppercase tracking-wide text-slate-400">{label}</p>
      </div>
    </Card>
  )
}

export default function PortalOverview() {
  const { user } = useAuth()
  const [profile, setProfile] = useState(null)
  const [encounters, setEncounters] = useState([])
  const [vitals, setVitals] = useState([])
  const [labs, setLabs] = useState([])
  const [prescriptions, setPrescriptions] = useState([])
  const [appointments, setAppointments] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const [profileRes, encountersRes, vitalsRes, labsRes, rxRes, apptRes] =
          await Promise.all([
            api.get('/portal/profile'),
            api.get('/portal/encounters'),
            api.get('/portal/vitals'),
            api.get('/portal/lab-results'),
            api.get('/portal/prescriptions'),
            api.get('/portal/appointments'),
          ])
        if (!active) return
        setProfile(profileRes.data)
        setEncounters(encountersRes.data)
        setVitals(vitalsRes.data)
        setLabs(labsRes.data)
        setPrescriptions(rxRes.data)
        setAppointments(apptRes.data)
        setError('')
      } catch (err) {
        if (active) setError(getErrorMessage(err))
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => {
      active = false
    }
  }, [])

  if (loading) return <FullPageLoader label="Loading your health summary…" />

  if (error && !profile) return <Alert tone="red">{error}</Alert>

  const latestVitals = vitals[0]
  const openEncounters = encounters.filter((enc) => enc.status === 'open').length
  const pendingRx = prescriptions.filter((rx) => rx.status === 'pending').length
  const recentEncounters = encounters.slice(0, 4)
  const recentLabs = labs.slice(0, 4)
  const nextAppointment = appointments
    .filter((appt) => appt.status === 'scheduled' && isFuture(appt.scheduled_at))
    .sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at))[0]
  const allergyFlag = hasAllergies(profile?.allergies)

  return (
    <div className="animate-fade-in space-y-5">
      {error ? <Alert tone="red">{error}</Alert> : null}

      {/* Greeting header */}
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 bg-gradient-to-r from-slate-50 to-white px-6 py-5">
          <div className="flex items-center gap-4">
            <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-600 text-lg font-semibold text-white shadow-sm">
              {initials(profile) || 'P'}
            </span>
            <div>
              <h1 className="text-lg font-semibold tracking-tight text-slate-900">
                Welcome back, {profile?.first_name ?? user?.full_name ?? 'there'}
              </h1>
              <div className="mt-1 flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs text-slate-500">{profile?.mrn}</span>
                {profile?.blood_group ? <Badge tone="red">{profile.blood_group}</Badge> : null}
                {profile?.dob ? (
                  <span className="text-xs text-slate-400">
                    {calculateAge(profile.dob)} years old
                  </span>
                ) : null}
              </div>
            </div>
          </div>
          <Link
            to="/portal/profile"
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-medium text-slate-600 transition hover:border-brand-300 hover:text-brand-700"
          >
            <ClipboardList className="h-4 w-4" />
            View profile
          </Link>
        </div>

        {/* Allergy banner */}
        <div className="px-6 py-4">
          {allergyFlag ? (
            <div className="flex items-start gap-3 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-500" />
              <div>
                <p className="text-sm font-semibold text-rose-700">Allergy alert</p>
                <p className="text-sm text-rose-600">{profile.allergies}</p>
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
      </Card>

      {/* Stat cards */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard icon={Stethoscope} label="Total visits" value={encounters.length} tone="brand" />
        <StatCard icon={HeartPulse} label="Open visits" value={openEncounters} tone="green" />
        <StatCard icon={Pill} label="Active prescriptions" value={pendingRx} tone="amber" />
        <StatCard icon={FlaskConical} label="Lab results" value={labs.length} tone="blue" />
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Recent visits */}
        <div className="lg:col-span-2">
          <Card>
            <CardHeader
              icon={CalendarDays}
              title="Recent visits"
              subtitle="Your latest clinical encounters"
              action={
                <Link
                  to="/portal/records"
                  className="text-xs font-medium text-brand-600 hover:text-brand-700"
                >
                  View all
                </Link>
              }
            />
            {recentEncounters.length === 0 ? (
              <EmptyState
                icon={Stethoscope}
                title="No visits yet"
                description="Your clinical encounters will appear here after your first appointment."
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {recentEncounters.map((enc) => (
                  <li key={enc.id} className="px-5 py-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <CalendarDays className="h-4 w-4 text-slate-400" />
                        <span className="text-sm font-semibold text-slate-800">
                          {formatDateTime(enc.visit_date)}
                        </span>
                        <StatusBadge status={enc.status} />
                      </div>
                    </div>
                    <p className="mt-1 text-sm text-slate-600">
                      <span className="font-medium text-slate-500">Complaint:</span>{' '}
                      {enc.chief_complaint || '—'}
                    </p>
                    <p className="mt-0.5 text-sm text-slate-600">
                      <span className="font-medium text-slate-500">Diagnosis:</span>{' '}
                      {enc.diagnosis || '—'}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>

        {/* Next appointment + latest vitals + recent labs */}
        <div className="space-y-5">
          <Card>
            <CardHeader
              icon={CalendarClock}
              title="Next appointment"
              subtitle="Your upcoming visit"
              action={
                <Link
                  to="/portal/appointments"
                  className="text-xs font-medium text-brand-600 hover:text-brand-700"
                >
                  Manage
                </Link>
              }
            />
            <div className="px-5 py-4">
              {nextAppointment ? (
                <div className="flex items-start gap-3">
                  <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                    <CalendarClock className="h-5 w-5" />
                  </span>
                  <div>
                    <p className="text-sm font-semibold text-slate-800">
                      {formatDateTime(nextAppointment.scheduled_at)}
                    </p>
                    <p className="text-xs text-slate-500">
                      with {nextAppointment.doctor_name ?? 'your care team'}
                    </p>
                    {nextAppointment.reason ? (
                      <p className="mt-1 text-sm text-slate-600">{nextAppointment.reason}</p>
                    ) : null}
                  </div>
                </div>
              ) : (
                <div className="flex flex-col items-center gap-2 py-3 text-center">
                  <p className="text-sm text-slate-500">No upcoming appointments.</p>
                  <Link
                    to="/portal/appointments"
                    className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-brand-700"
                  >
                    <CalendarPlus className="h-3.5 w-3.5" />
                    Book appointment
                  </Link>
                </div>
              )}
            </div>
          </Card>

          <Card>
            <CardHeader
              icon={Activity}
              title="Latest vitals"
              subtitle={latestVitals ? formatDateTime(latestVitals.recorded_at) : 'No data'}
            />
            <div className="px-5 py-4">
              {latestVitals ? (
                <div className="grid grid-cols-2 gap-2">
                  <VitalStat
                    label="Blood pressure"
                    value={`${latestVitals.bp_systolic ?? '—'}/${latestVitals.bp_diastolic ?? '—'}`}
                    unit="mmHg"
                  />
                  <VitalStat label="Heart rate" value={latestVitals.heart_rate} unit="bpm" />
                  <VitalStat label="Temperature" value={latestVitals.temp_c} unit="°C" />
                  <VitalStat label="SpO₂" value={latestVitals.spo2} unit="%" />
                </div>
              ) : (
                <p className="py-6 text-center text-sm text-slate-400">
                  No vitals recorded yet.
                </p>
              )}
            </div>
          </Card>

          <Card>
            <CardHeader
              icon={FlaskConical}
              title="Recent lab results"
              subtitle="Completed investigations"
              action={
                <Link
                  to="/portal/records"
                  className="text-xs font-medium text-brand-600 hover:text-brand-700"
                >
                  View all
                </Link>
              }
            />
            {recentLabs.length === 0 ? (
              <p className="px-5 py-6 text-center text-sm text-slate-400">
                No results available.
              </p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {recentLabs.map((lab) => (
                  <li key={lab.id} className="flex items-center justify-between gap-3 px-5 py-2.5">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-700">
                        {lab.test_name}
                      </p>
                      <p className="text-[11px] text-slate-400">{formatDate(lab.completed_at)}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-slate-700">
                        {lab.result_value ?? '—'}
                      </span>
                      {lab.is_abnormal ? <Badge tone="red">Abnormal</Badge> : <Badge tone="green">Normal</Badge>}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  )
}

function VitalStat({ label, value, unit }) {
  return (
    <div className="rounded-lg bg-slate-50 px-3 py-2 text-center">
      <p className="text-[10px] font-medium uppercase tracking-wide text-slate-400">{label}</p>
      <p className="text-sm font-semibold text-slate-800">
        {value ?? '—'}
        {value != null && unit ? (
          <span className="ml-0.5 text-[10px] font-normal text-slate-400">{unit}</span>
        ) : null}
      </p>
    </div>
  )
}
