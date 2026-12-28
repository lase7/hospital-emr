import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  Activity,
  AlertOctagon,
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  ChevronRight,
  Clock,
  EyeOff,
  FlaskConical,
  HandHeart,
  Receipt,
  ShieldCheck,
  UserRound,
  Wallet,
  X,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import {
  AppointmentStatusChart,
  CHART_COLORS,
  RevenueBillingChart,
} from '../components/AnalyticsCharts'
import BillPatientModal from '../components/BillPatientModal'
import MoodAlertsCard from '../components/MoodAlertsCard'
import { News2Badge, VitalSeverityBadge } from '../components/VitalSafetyBadge'
import {
  Alert,
  Badge,
  Card,
  CardHeader,
  EmptyState,
  FullPageLoader,
  Phi,
} from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { formatCurrency, formatDate, initials, patientName } from '../lib/format'
import { navItemsFor } from '../lib/nav'
import { can, roleLabel } from '../lib/roles'
import { recordSeverity } from '../lib/vitals'
import { isNews2Escalation, news2Order, news2Risk } from '../lib/news2'

/** How a queued visit is surfaced (pill label + icon + tone). */
const QUEUE_STATUS = {
  scheduled: { label: 'Scheduled', tone: 'neutral', Icon: Clock },
  in_progress: { label: 'In progress', tone: 'brand', Icon: Activity },
  completed: { label: 'Completed', tone: 'green', Icon: CheckCircle2 },
}

/**
 * Snapshot of "now" captured once at module load. The dashboard is a
 * point-in-time picture, so reading the clock here (rather than during render)
 * keeps the React purity lint happy.
 */
const NOW_MS = Date.now()

/** Local calendar-day comparison (appointments arrive as ISO timestamps). */
function isSameDay(value, reference) {
  const a = new Date(value)
  return (
    a.getFullYear() === reference.getFullYear() &&
    a.getMonth() === reference.getMonth() &&
    a.getDate() === reference.getDate()
  )
}

function timeLabel(value) {
  return new Date(value).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

/** Derived, non-terminal status for a queued visit. */
function queueStatus(appt) {
  if (appt.status === 'completed') return 'completed'
  if (appt.status === 'cancelled') return 'cancelled'
  return new Date(appt.scheduled_at).getTime() <= Date.now() ? 'in_progress' : 'scheduled'
}

function KpiCard({ icon: Icon, label, value, hint, tone = 'neutral', to, onClick }) {
  const tones = {
    neutral: 'bg-slate-100 text-slate-600',
    brand: 'bg-brand-50 text-brand-600',
    sky: 'bg-sky-50 text-sky-600',
    amber: 'bg-amber-50 text-amber-600',
    red: 'bg-rose-50 text-rose-600',
  }
  const alert = tone === 'amber' || tone === 'red'
  const border = alert
    ? tone === 'red'
      ? 'border-rose-200'
      : 'border-amber-200'
    : 'border-slate-200'
  const interactive = Boolean(to || onClick)
  const body = (
    <>
      <span
        className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${
          tones[tone] ?? tones.neutral
        }`}
      >
        <Icon className="h-5 w-5" />
      </span>
      <div className="min-w-0">
        <p
          className={`truncate text-2xl font-semibold tracking-tight ${
            alert ? (tone === 'red' ? 'text-rose-600' : 'text-amber-600') : 'text-slate-900'
          }`}
        >
          {value}
        </p>
        <p className="truncate text-xs font-medium text-slate-500">{label}</p>
        {hint ? <p className="truncate text-[11px] text-slate-400">{hint}</p> : null}
      </div>
      {interactive ? (
        <ChevronRight className="ml-auto h-4 w-4 shrink-0 text-slate-300 transition group-hover:text-brand-500" />
      ) : null}
    </>
  )
  const base = `group flex items-center gap-4 rounded-xl border bg-white p-5 shadow-sm transition ${border}`
  if (to) {
    // A router link may *also* carry an onClick (e.g. a scroll/analytics side
    // effect); wire both so neither behaviour is silently dropped.
    return (
      <Link
        to={to}
        onClick={onClick}
        className={`${base} cursor-pointer hover:border-brand-300 hover:shadow focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40`}
      >
        {body}
      </Link>
    )
  }
  if (onClick) {
    return (
      <button
        type="button"
        onClick={onClick}
        className={`${base} w-full cursor-pointer text-left hover:border-brand-300 hover:shadow focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40`}
      >
        {body}
      </button>
    )
  }
  return <div className={base}>{body}</div>
}

function SeverityIcon({ severity }) {
  const critical = severity === 'critical'
  const Icon = critical ? AlertOctagon : AlertTriangle
  return (
    <span
      className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
        critical ? 'bg-rose-50 text-rose-600' : 'bg-amber-50 text-amber-600'
      }`}
    >
      <Icon className="h-4 w-4" />
    </span>
  )
}

export default function Dashboard() {
  const { user } = useAuth()
  const role = user?.role
  const navigate = useNavigate()

  const [loading, setLoading] = useState(true)
  const [appointments, setAppointments] = useState([])
  const [vitals, setVitals] = useState([])
  const [patients, setPatients] = useState([])
  const [encounters, setEncounters] = useState([])
  const [labOrders, setLabOrders] = useState([])
  const [invoices, setInvoices] = useState([])
  const [prayers, setPrayers] = useState([])
  const [moodAlerts, setMoodAlerts] = useState([])
  const [billOpen, setBillOpen] = useState(false)
  const [billPreset, setBillPreset] = useState(null)
  const [banner, setBanner] = useState('')
  const [railError, setRailError] = useState('')
  const [acknowledgingId, setAcknowledgingId] = useState(null)
  const [messagingId, setMessagingId] = useState(null)
  // Drives the brief rose ring flash on the "Clinical safety" panel.
  const [highlightSafety, setHighlightSafety] = useState(false)

  // Auto-clear the flash ring a moment after it is triggered.
  useEffect(() => {
    if (!highlightSafety) return undefined
    const timer = window.setTimeout(() => setHighlightSafety(false), 1500)
    return () => window.clearTimeout(timer)
  }, [highlightSafety])

  useEffect(() => {
    let active = true

    async function load() {
      const requests = []
      const apply = (promise, setter) =>
        requests.push(
          promise
            .then(({ data }) => {
              if (active) setter(data)
            })
            .catch(() => {}),
        )

      if (can(role, 'viewAppointments')) apply(api.get('/appointments/'), setAppointments)
      if (can(role, 'viewVitals')) apply(api.get('/vitals/', { params: { limit: 200 } }), setVitals)
      if (can(role, 'viewPatients')) apply(api.get('/patients/', { params: { limit: 200 } }), setPatients)
      if (can(role, 'viewEncounters')) apply(api.get('/encounters/', { params: { limit: 200 } }), setEncounters)
      if (can(role, 'viewLab')) apply(api.get('/lab/', { params: { status: 'pending', limit: 200 } }), setLabOrders)
      if (can(role, 'viewBilling')) apply(api.get('/invoices'), setInvoices)
      // Shared mood / spirit check-ins for the triage rail (clinical roles only).
      if (can(role, 'viewMoodAlerts')) apply(api.get('/check-ins/alerts'), setMoodAlerts)
      // Chaplaincy rail is reserved for the Super Admin desk.
      if (role === 'super_admin') {
        apply(api.get('/prayer-requests', { params: { status: 'pending' } }), setPrayers)
      }

      await Promise.all(requests)
      if (active) setLoading(false)
    }

    load()
    return () => {
      active = false
    }
  }, [role])

  const patientById = useMemo(
    () => Object.fromEntries(patients.map((item) => [item.id, item])),
    [patients],
  )
  const encounterById = useMemo(
    () => Object.fromEntries(encounters.map((item) => [item.id, item])),
    [encounters],
  )

  // --- Today's clinical queue -------------------------------------------- //
  const todaysQueue = useMemo(
    () =>
      appointments
        .filter(
          (appt) => appt.status !== 'cancelled' && isSameDay(appt.scheduled_at, new Date(NOW_MS)),
        )
        .sort((a, b) => new Date(a.scheduled_at) - new Date(b.scheduled_at)),
    [appointments],
  )
  const queueRows = useMemo(() => {
    if (todaysQueue.length > 0) return todaysQueue
    return appointments
      .filter(
        (appt) => appt.status === 'scheduled' && new Date(appt.scheduled_at).getTime() >= NOW_MS,
      )
      .sort((a, b) => new Date(a.scheduled_at) - new Date(b.scheduled_at))
      .slice(0, 6)
  }, [todaysQueue, appointments])
  const upcomingCount = useMemo(
    () =>
      appointments.filter(
        (appt) => appt.status === 'scheduled' && new Date(appt.scheduled_at).getTime() > NOW_MS,
      ).length,
    [appointments],
  )

  // --- Clinical safety (recent abnormal vitals, one row per patient) ----- //
  // A reading is surfaced when it trips a clinical-safety flag *or* its NEWS2
  // early-warning score crosses into an escalation band.
  const patientAlerts = useMemo(() => {
    const seen = new Set()
    const rows = []
    const flagged = vitals
      .filter(
        (reading) =>
          recordSeverity(reading) !== 'normal' || isNews2Escalation(reading),
      )
      .sort((a, b) => new Date(b.recorded_at) - new Date(a.recorded_at))
    for (const reading of flagged) {
      const encounter = encounterById[reading.encounter_id]
      const patient = encounter ? patientById[encounter.patient_id] : null
      if (!patient || seen.has(patient.id)) continue
      seen.add(patient.id)
      rows.push({
        patient,
        reading,
        severity: recordSeverity(reading),
        escalation: isNews2Escalation(reading),
      })
    }
    const rank = (severity) => (severity === 'critical' ? 0 : 1)
    // Most-acute NEWS2 first, then clinical-safety severity, then recency.
    return rows.sort((a, b) => {
      const byRisk = news2Order(b.reading) - news2Order(a.reading)
      if (byRisk !== 0) return byRisk
      if (rank(a.severity) !== rank(b.severity)) return rank(a.severity) - rank(b.severity)
      return new Date(b.reading.recorded_at) - new Date(a.reading.recorded_at)
    })
  }, [vitals, encounterById, patientById])
  const escalationCount = patientAlerts.filter((row) => row.escalation).length
  const hasCritical =
    patientAlerts.some((row) => row.severity === 'critical') ||
    patientAlerts.some((row) => news2Risk(row.reading) === 'high')

  const openEncounters = encounters.filter((item) => item.status === 'open').length

  // --- Billing ------------------------------------------------------------ //
  const unpaidInvoices = invoices.filter((invoice) => invoice.status === 'unpaid')
  const paidInvoices = invoices.filter((invoice) => invoice.status === 'paid')
  const sumAmount = (rows) => rows.reduce((total, row) => total + Number(row.amount || 0), 0)
  const unpaidTotal = sumAmount(unpaidInvoices)
  const paidTotal = sumAmount(paidInvoices)
  const currency = invoices[0]?.currency ?? 'NGN'

  const apptStatusData = useMemo(() => {
    const counts = { scheduled: 0, completed: 0, cancelled: 0 }
    appointments.forEach((appt) => {
      if (counts[appt.status] != null) counts[appt.status] += 1
    })
    return [
      { name: 'Scheduled', value: counts.scheduled, fill: CHART_COLORS.scheduled },
      { name: 'Completed', value: counts.completed, fill: CHART_COLORS.completed },
      { name: 'Cancelled', value: counts.cancelled, fill: CHART_COLORS.cancelled },
    ]
  }, [appointments])

  // --- Actionable KPIs (only what this role may see) --------------------- //
  const kpis = []
  if (can(role, 'viewAppointments')) {
    kpis.push({
      key: 'appointments',
      icon: CalendarClock,
      label: "Today's appointments",
      value: todaysQueue.length,
      hint: upcomingCount > 0 ? `${upcomingCount} upcoming` : 'Nothing else booked',
      tone: 'brand',
      to: '/appointments',
    })
  }
  if (can(role, 'viewVitals')) {
    kpis.push({
      key: 'alerts',
      icon: hasCritical ? AlertOctagon : AlertTriangle,
      label: 'Clinical alerts',
      value: patientAlerts.length,
      hint:
        escalationCount > 0
          ? `${escalationCount} NEWS2 escalation${escalationCount === 1 ? '' : 's'}`
          : patientAlerts.length > 0
            ? 'abnormal vitals'
            : 'all recent vitals normal',
      tone: hasCritical ? 'red' : patientAlerts.length > 0 ? 'amber' : 'neutral',
      onClick: handleClinicalAlertsClick,
    })
  }
  if (can(role, 'viewLab')) {
    kpis.push({
      key: 'labs',
      icon: FlaskConical,
      label: 'Pending lab orders',
      value: labOrders.length,
      hint: labOrders.length > 0 ? 'awaiting results' : 'queue clear',
      tone: 'sky',
      to: '/lab',
    })
  }
  if (can(role, 'viewBilling')) {
    kpis.push({
      key: 'billing',
      icon: Wallet,
      label: 'Outstanding balance',
      value: formatCurrency(unpaidTotal, currency),
      hint: `${unpaidInvoices.length} unpaid invoice${unpaidInvoices.length === 1 ? '' : 's'}`,
      tone: 'neutral',
      to: '/billing',
    })
  }

  const quickLinks = navItemsFor(role).filter((item) => item.to !== '/dashboard')

  /**
   * Scrolls the "Clinical safety" panel into view and briefly flashes a rose
   * ring so the eye lands right on it. If the panel is not rendered for the
   * current view, fall back to the full Clinical Worklist.
   */
  function handleClinicalAlertsClick() {
    const target = document.getElementById('clinical-safety')
    if (!target) {
      navigate('/worklist')
      return
    }
    target.scrollIntoView({ behavior: 'smooth', block: 'center' })
    setHighlightSafety(true)
  }

  function handleQuickBill(appt, patient) {
    setBillPreset(patient ?? patientById[appt.patient_id] ?? null)
    setBillOpen(true)
  }

  async function handleAcknowledgeAlert(alert) {
    setAcknowledgingId(alert.id)
    setRailError('')
    try {
      await api.patch(`/check-ins/${alert.id}/acknowledge`)
      setMoodAlerts((rows) => rows.filter((row) => row.id !== alert.id))
      setBanner('Mood alert acknowledged — thanks for following up.')
    } catch (err) {
      setRailError(getErrorMessage(err))
    } finally {
      setAcknowledgingId(null)
    }
  }

  async function handleMessagePatient(alert) {
    if (!alert.patient_id) return
    setMessagingId(alert.id)
    setRailError('')
    try {
      const { data } = await api.post('/messages/conversations', {
        patient_id: alert.patient_id,
      })
      navigate('/messages', { state: { conversationId: data.id } })
    } catch (err) {
      setRailError(getErrorMessage(err))
    } finally {
      setMessagingId(null)
    }
  }

  if (loading) return <FullPageLoader label="Loading dashboard…" />

  const firstName = user?.full_name?.split(' ').slice(-1)[0] ?? 'there'

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">
              Good to see you, {firstName}
            </h1>
            <Badge tone="brand">{roleLabel(role)}</Badge>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            Your command center — what needs attention right now.
          </p>
        </div>
        {can(role, 'viewPatients') ? (
          <Link
            to="/patients"
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700"
          >
            Open Patient Directory
          </Link>
        ) : null}
      </div>

      {banner ? (
        <Alert tone="green">
          <div className="flex items-center justify-between gap-3">
            <span className="inline-flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4" />
              {banner}
            </span>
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

      {railError ? (
        <Alert tone="red">
          <div className="flex items-center justify-between gap-3">
            <span>{railError}</span>
            <button
              type="button"
              onClick={() => setRailError('')}
              className="text-rose-600 hover:text-rose-800"
              aria-label="Dismiss"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </Alert>
      ) : null}

      {/* Actionable KPIs */}
      {kpis.length > 0 ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {kpis.map((kpi) => (
            <KpiCard key={kpi.key} {...kpi} />
          ))}
        </div>
      ) : null}

      {/* Clinical workspace: queue + triage rail */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <Card>
            <CardHeader
              icon={CalendarClock}
              title={todaysQueue.length > 0 ? "Today's clinical queue" : 'Upcoming appointments'}
              subtitle={
                todaysQueue.length > 0
                  ? `${queueRows.length} visit${queueRows.length === 1 ? '' : 's'} today${
                      openEncounters
                        ? ` · ${openEncounters} open encounter${openEncounters === 1 ? '' : 's'}`
                        : ''
                    }`
                  : 'Nothing booked for today — showing what is next.'
              }
              action={
                <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-emerald-600">
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
                  Live
                </span>
              }
            />
            {queueRows.length === 0 ? (
              <EmptyState
                icon={CalendarClock}
                title="Nothing in the queue"
                description="Appointments and check-ins will appear here as they are booked."
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {queueRows.map((appt) => (
                  <QueueRow
                    key={appt.id}
                    appt={appt}
                    patient={patientById[appt.patient_id]}
                    status={queueStatus(appt)}
                    canQuickBill={can(role, 'viewBilling')}
                    onQuickBill={handleQuickBill}
                  />
                ))}
              </ul>
            )}
          </Card>
        </div>

        <div className="space-y-5">
          {can(role, 'viewMoodAlerts') ? (
            <MoodAlertsCard
              alerts={moodAlerts}
              onAcknowledge={handleAcknowledgeAlert}
              onMessage={handleMessagePatient}
              acknowledgingId={acknowledgingId}
              messagingId={messagingId}
            />
          ) : null}

          <Card
            id="clinical-safety"
            className={`scroll-mt-24 transition-all duration-500 ${
              highlightSafety
                ? 'ring-2 ring-rose-400 ring-offset-2 shadow-md shadow-rose-100'
                : ''
            }`}
          >
            <CardHeader
              icon={Activity}
              title="Clinical safety"
              subtitle="Patients flagged by vitals or NEWS2 early-warning score"
              action={
                patientAlerts.length > 0 ? (
                  <Badge tone={hasCritical ? 'red' : 'amber'}>
                    {escalationCount > 0
                      ? `${escalationCount} escalate`
                      : `${patientAlerts.length} flagged`}
                  </Badge>
                ) : (
                  <Badge tone="green">All clear</Badge>
                )
              }
            />
            {patientAlerts.length === 0 ? (
              <div className="flex items-center gap-3 px-5 py-6">
                <ShieldCheck className="h-5 w-5 shrink-0 text-emerald-500" />
                <p className="text-sm text-slate-500">
                  No clinical-safety or NEWS2 escalations in recent readings.
                </p>
              </div>
            ) : (
              <>
                <ul className="divide-y divide-slate-100">
                  {patientAlerts.slice(0, 5).map(({ patient, reading, severity, escalation }) => (
                    <li key={patient.id}>
                      <Link
                        to={`/patients/${patient.id}`}
                        className="flex items-start gap-3 px-5 py-3 transition hover:bg-slate-50"
                      >
                        <SeverityIcon severity={escalation && severity === 'normal' ? 'warning' : severity} />
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-medium text-slate-800">
                            <Phi>{patientName(patient)}</Phi>
                          </p>
                          <p className="truncate font-mono text-[11px] text-slate-400">
                            <Phi>{patient.mrn}</Phi>
                          </p>
                          <p
                            className="mt-1 truncate text-xs text-slate-500"
                            title={reading.flags?.map((flag) => flag.message).join('\n')}
                          >
                            {reading.flags?.length
                              ? reading.flags.map((flag) => flag.label).join(' · ')
                              : reading.news2?.response}
                          </p>
                        </div>
                        <div className="flex shrink-0 flex-col items-end gap-1">
                          <VitalSeverityBadge severity={severity} flags={reading.flags} />
                          <News2Badge reading={reading} />
                        </div>
                      </Link>
                    </li>
                  ))}
                </ul>
                {can(role, 'viewWorklist') ? (
                  <div className="border-t border-slate-100 px-5 py-2.5 text-right">
                    <Link
                      to="/worklist"
                      className="inline-flex items-center gap-1 text-xs font-semibold text-brand-600 hover:text-brand-700"
                    >
                      Open clinical worklist
                      <ChevronRight className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                ) : null}
              </>
            )}
          </Card>

          {role === 'super_admin' ? (
            <Card>
              <CardHeader
                icon={HandHeart}
                title="Chaplaincy requests"
                subtitle="Prayer & support requests to cover"
                action={<Badge tone="amber">{prayers.length} pending</Badge>}
              />
              {prayers.length === 0 ? (
                <div className="flex items-center gap-3 px-5 py-6">
                  <ShieldCheck className="h-5 w-5 shrink-0 text-emerald-500" />
                  <p className="text-sm text-slate-500">No open prayer requests right now.</p>
                </div>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {prayers.slice(0, 4).map((prayer) => (
                    <li key={prayer.id} className="px-5 py-3.5">
                      <p className="text-sm text-slate-700">{prayer.request_text}</p>
                      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-400">
                        {prayer.is_anonymous ? (
                          <span className="inline-flex items-center gap-1">
                            <EyeOff className="h-3 w-3" />
                            Anonymous
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-slate-500">
                            <UserRound className="h-3 w-3" />
                            <Phi>{prayer.patient_name ?? 'Patient'}</Phi>
                          </span>
                        )}
                        <span>{formatDate(prayer.created_at)}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          ) : null}
        </div>
      </div>

      {/* Operational analytics */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader
            icon={Receipt}
            title="Revenue & billing"
            subtitle={`Paid vs. outstanding in ${currency}`}
          />
          <div className="px-3 py-4 sm:px-5">
            <RevenueBillingChart paid={paidTotal} unpaid={unpaidTotal} currency={currency} />
          </div>
        </Card>
        <Card>
          <CardHeader
            icon={CalendarClock}
            title="Appointment status"
            subtitle="Mix across the whole schedule"
          />
          <div className="px-3 py-4 sm:px-5">
            <AppointmentStatusChart data={apptStatusData} />
          </div>
        </Card>
      </div>

      {quickLinks.length > 0 ? (
        <Card className="p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
            Your workspace
          </p>
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {quickLinks.map(({ to, label, icon: Icon }) => (
              <Link
                key={to}
                to={to}
                className="group flex items-center gap-3 rounded-xl border border-slate-200 px-4 py-3 transition hover:border-brand-300 hover:bg-brand-50/50"
              >
                <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                  <Icon className="h-4 w-4" />
                </span>
                <span className="text-sm font-medium text-slate-700">{label}</span>
                <ArrowRight className="ml-auto h-4 w-4 text-slate-300 transition group-hover:text-brand-500" />
              </Link>
            ))}
          </div>
        </Card>
      ) : null}

      {billOpen ? (
        <BillPatientModal
          open
          presetPatient={billPreset}
          onClose={() => {
            setBillOpen(false)
            setBillPreset(null)
          }}
          onCreated={(invoice, patient) => {
            setBillOpen(false)
            const label = patient ? patientName(patient) : 'the patient'
            setBanner(
              `Invoice #INV-${invoice.id} for ${formatCurrency(
                invoice.amount,
                invoice.currency,
              )} raised for ${label}.`,
            )
          }}
        />
      ) : null}
    </div>
  )
}

function QueueRow({ appt, patient, status, canQuickBill, onQuickBill }) {
  const meta = QUEUE_STATUS[status] ?? QUEUE_STATUS.scheduled
  const Icon = meta.Icon
  const name = patient ? patientName(patient) : appt.patient_name ?? `Patient #${appt.patient_id}`
  const avatar = patient ? initials(patient) : '—'
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3.5">
      <div className="w-14 shrink-0">
        <p className="text-sm font-semibold text-slate-800">{timeLabel(appt.scheduled_at)}</p>
        <p className="text-[10px] uppercase tracking-wide text-slate-400">
          {status === 'completed' ? 'done' : 'today'}
        </p>
      </div>
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-50 text-xs font-semibold text-brand-700">
        {avatar}
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium text-slate-800">
          <Phi>{name}</Phi>
        </p>
        <p className="truncate text-xs text-slate-400">
          {patient ? <Phi className="font-mono">{patient.mrn}</Phi> : null}
          {patient && appt.reason ? ' · ' : null}
          {appt.reason}
        </p>
      </div>
      <Badge tone={meta.tone}>
        <Icon className="h-3.5 w-3.5" />
        {meta.label}
      </Badge>
      <div className="flex shrink-0 items-center gap-2">
        <Link
          to={`/patients/${appt.patient_id}`}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-semibold text-slate-600 transition hover:border-brand-300 hover:text-brand-700"
        >
          Open chart
        </Link>
        {canQuickBill ? (
          <button
            type="button"
            onClick={() => onQuickBill(appt, patient)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-semibold text-slate-600 transition hover:border-brand-300 hover:text-brand-700"
          >
            <Receipt className="h-3.5 w-3.5" />
            Quick bill
          </button>
        ) : null}
      </div>
    </li>
  )
}
