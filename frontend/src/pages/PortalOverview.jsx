import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  BookHeart,
  CalendarClock,
  CalendarDays,
  CalendarPlus,
  ChevronRight,
  ClipboardList,
  CreditCard,
  FlaskConical,
  HeartPulse,
  Pill,
  ShieldCheck,
  Stethoscope,
  TrendingUp,
  Wallet,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import {
  Alert,
  Badge,
  Card,
  CardHeader,
  EmptyState,
  FullPageLoader,
  Phi,
  StatusBadge,
} from '../components/ui'
import VitalTrendChart from '../components/VitalTrendChart'
import { VitalReadingBadge } from '../components/VitalSafetyBadge'
import MoodCheckInWidget from '../components/MoodCheckInWidget'
import { useAuth } from '../context/AuthContext'
import {
  calculateAge,
  formatCurrency,
  formatDate,
  formatDateTime,
  hasAllergies,
  initials,
  isFuture,
} from '../lib/format'

const SNAPSHOT_TONES = {
  brand: 'bg-brand-50 text-brand-600',
  green: 'bg-emerald-50 text-emerald-600',
  amber: 'bg-amber-50 text-amber-600',
  blue: 'bg-sky-50 text-sky-600',
}

/** One calm, empowering health/account snapshot tile. */
function SnapshotCard({ icon: Icon, label, value, hint, tone = 'brand', badge, children }) {
  return (
    <Card className="flex flex-col p-5">
      <div className="flex items-center justify-between">
        <span
          className={`flex h-10 w-10 items-center justify-center rounded-xl ${
            SNAPSHOT_TONES[tone] ?? SNAPSHOT_TONES.brand
          }`}
        >
          <Icon className="h-5 w-5" />
        </span>
        {badge}
      </div>
      <p className="mt-3 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
        {label}
      </p>
      <p className="truncate text-lg font-semibold text-slate-800">{value}</p>
      {hint ? <p className="mt-0.5 text-xs text-slate-400">{hint}</p> : null}
      {children ? <div className="mt-auto pt-3">{children}</div> : null}
    </Card>
  )
}

/** Trim a verse so the hero strip stays serene, not text-heavy. */
function shortVerse(text, max = 180) {
  if (!text) return ''
  return text.length > max ? `${text.slice(0, max).trimEnd()}…` : text
}

export default function PortalOverview() {
  const { user } = useAuth()
  const [profile, setProfile] = useState(null)
  const [encounters, setEncounters] = useState([])
  const [vitals, setVitals] = useState([])
  const [labs, setLabs] = useState([])
  const [prescriptions, setPrescriptions] = useState([])
  const [appointments, setAppointments] = useState([])
  const [invoices, setInvoices] = useState([])
  const [verse, setVerse] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const [
          profileRes,
          encountersRes,
          vitalsRes,
          labsRes,
          rxRes,
          apptRes,
          invoiceRes,
          scriptureRes,
        ] = await Promise.all([
          api.get('/portal/profile'),
          api.get('/portal/encounters'),
          api.get('/portal/vitals'),
          api.get('/portal/lab-results'),
          api.get('/portal/prescriptions'),
          api.get('/portal/appointments'),
          api.get('/portal/invoices'),
          api.get('/portal/scriptures'),
        ])
        if (!active) return
        setProfile(profileRes.data)
        setEncounters(encountersRes.data)
        setVitals(vitalsRes.data)
        setLabs(labsRes.data)
        setPrescriptions(rxRes.data)
        setAppointments(apptRes.data)
        setInvoices(invoiceRes.data)
        setVerse(scriptureRes.data?.verse_of_the_day ?? null)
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
  const pendingRx = prescriptions.filter((rx) => rx.status === 'pending').length
  const recentEncounters = encounters.slice(0, 4)
  const recentLabs = labs.slice(0, 4)
  const nextAppointment = appointments
    .filter((appt) => appt.status === 'scheduled' && isFuture(appt.scheduled_at))
    .sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at))[0]
  const allergyFlag = hasAllergies(profile?.allergies)
  const unpaidInvoices = invoices.filter((invoice) => invoice.status === 'unpaid')
  const unpaidTotal = unpaidInvoices.reduce(
    (sum, invoice) => sum + Number(invoice.amount || 0),
    0,
  )
  const billingCurrency = invoices[0]?.currency ?? 'NGN'
  const latestBp =
    latestVitals && (latestVitals.bp_systolic != null || latestVitals.bp_diastolic != null)
      ? `${latestVitals.bp_systolic ?? '—'}/${latestVitals.bp_diastolic ?? '—'} mmHg`
      : null

  return (
    <div className="animate-fade-in space-y-5">
      {error ? <Alert tone="red">{error}</Alert> : null}

      {/* Hero greeting — greeting + next appointment + verse of the day */}
      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 bg-gradient-to-r from-brand-50/60 via-white to-white px-6 py-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex min-w-0 items-center gap-4">
              <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-brand-600 text-lg font-semibold text-white shadow-sm">
                {initials(profile) || 'P'}
              </span>
              <div className="min-w-0 break-words">
                <h1 className="text-lg font-semibold tracking-tight text-slate-900">
                  Welcome back, {profile?.first_name ?? user?.full_name ?? 'there'}
                </h1>
                <div className="mt-1 flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs text-slate-500">
                    <Phi>{profile?.mrn}</Phi>
                  </span>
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
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-600 transition hover:border-brand-300 hover:text-brand-700"
            >
              <ClipboardList className="h-4 w-4" />
              View profile
            </Link>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 px-6 py-5 lg:grid-cols-2">
          {/* Next appointment */}
          <div className="rounded-xl border border-slate-200 p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
              Next appointment
            </p>
            {nextAppointment ? (
              <>
                <p className="mt-1 text-base font-semibold text-slate-800">
                  {formatDateTime(nextAppointment.scheduled_at)}
                </p>
                <p className="text-xs text-slate-500">
                  with {nextAppointment.doctor_name ?? 'your care team'}
                </p>
                {nextAppointment.reason ? (
                  <p className="mt-1 text-sm text-slate-600">{nextAppointment.reason}</p>
                ) : null}
                <Link
                  to="/portal/appointments"
                  className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-brand-700"
                >
                  <CalendarClock className="h-3.5 w-3.5" />
                  Reschedule / View
                </Link>
              </>
            ) : (
              <>
                <p className="mt-1 text-sm text-slate-500">No upcoming visits scheduled.</p>
                <Link
                  to="/portal/appointments"
                  className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-brand-700"
                >
                  <CalendarPlus className="h-3.5 w-3.5" />
                  Book appointment
                </Link>
              </>
            )}
          </div>

          {/* Verse of the day */}
          <div className="flex min-w-0 flex-col break-words rounded-xl border border-brand-100 bg-brand-50/40 p-4">
            <p className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-brand-600">
              <BookHeart className="h-3.5 w-3.5" />
              Verse of the day
            </p>
            {verse ? (
              <>
                <p className="mt-1.5 text-sm italic leading-relaxed text-slate-700">
                  “{shortVerse(verse.text)}”
                </p>
                <p className="mt-1 text-xs font-semibold text-brand-700">{verse.reference}</p>
              </>
            ) : (
              <p className="mt-1.5 text-sm text-slate-500">
                Take a quiet moment with today&apos;s scripture.
              </p>
          )}
            <Link
              to="/portal/scriptural"
              className="mt-auto inline-flex items-center gap-1 pt-3 text-xs font-semibold text-brand-700 hover:text-brand-800"
            >
              Open Scriptural Healing
              <ChevronRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>
      </Card>

      {/* Daily Mood & Spirit check-in (Stage 3) */}
      <MoodCheckInWidget />

      {/* Allergy safety strip */}
      {allergyFlag ? (
        <div className="flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-500" />
          <div>
            <p className="text-sm font-semibold text-rose-700">Allergy alert</p>
            <p className="text-sm text-rose-600">
              <Phi>{profile.allergies}</Phi>
            </p>
          </div>
        </div>
      ) : (
        <div className="flex items-center gap-3 rounded-xl border border-emerald-200 bg-emerald-50/70 px-4 py-2.5">
          <ShieldCheck className="h-5 w-5 shrink-0 text-emerald-500" />
          <p className="text-sm font-medium text-emerald-700">No known allergies recorded</p>
        </div>
      )}

      {/* Health & account snapshot */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <SnapshotCard
          icon={HeartPulse}
          label="Latest vitals"
          value={latestBp ?? 'Not recorded'}
          hint={
            latestVitals
              ? `Recorded ${formatDateTime(latestVitals.recorded_at)}`
              : 'No readings yet'
          }
          tone="brand"
          badge={
            latestVitals ? (
              <VitalReadingBadge reading={latestVitals} />
            ) : (
              <Badge tone="neutral">No data</Badge>
            )
          }
        >
          <Link
            to="/portal/records"
            className="inline-flex items-center gap-1 text-xs font-semibold text-brand-600 hover:text-brand-700"
          >
            View health records
            <ChevronRight className="h-3.5 w-3.5" />
          </Link>
        </SnapshotCard>

        <SnapshotCard
          icon={Pill}
          label="Active prescriptions"
          value={pendingRx}
          hint={pendingRx > 0 ? 'Awaiting dispense' : 'Nothing pending'}
          tone="amber"
        >
          <Link
            to="/portal/records"
            className="inline-flex items-center gap-1 text-xs font-semibold text-brand-600 hover:text-brand-700"
          >
            View medications
            <ChevronRight className="h-3.5 w-3.5" />
          </Link>
        </SnapshotCard>

        <SnapshotCard
          icon={Wallet}
          label="Unpaid balance"
          value={formatCurrency(unpaidTotal, billingCurrency)}
          hint={
            unpaidInvoices.length > 0
              ? `${unpaidInvoices.length} invoice${unpaidInvoices.length === 1 ? '' : 's'} outstanding`
              : 'You are all paid up'
          }
          tone={unpaidInvoices.length > 0 ? 'amber' : 'green'}
          badge={unpaidInvoices.length === 0 ? <Badge tone="green">Settled</Badge> : null}
        >
          {unpaidInvoices.length > 0 ? (
            <Link
              to="/portal/billing"
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-brand-700"
            >
              <CreditCard className="h-3.5 w-3.5" />
              Pay now
            </Link>
          ) : (
            <Link
              to="/portal/billing"
              className="inline-flex items-center gap-1 text-xs font-semibold text-brand-600 hover:text-brand-700"
            >
              View billing history
              <ChevronRight className="h-3.5 w-3.5" />
            </Link>
          )}
        </SnapshotCard>
      </div>

      {/* Dual-scale vitals trend preview */}
      <Card>
        <CardHeader
          icon={TrendingUp}
          title="Vitals trend"
          subtitle={`${vitals.length} reading${vitals.length === 1 ? '' : 's'} over time`}
        />
        <div className="px-2 py-4 sm:px-4">
          <VitalTrendChart vitals={vitals} />
        </div>
      </Card>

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

        {/* Recent lab results */}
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
            <p className="px-5 py-6 text-center text-sm text-slate-400">No results available.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {recentLabs.map((lab) => (
                <li key={lab.id} className="flex items-center justify-between gap-3 px-5 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-700">{lab.test_name}</p>
                    <p className="text-[11px] text-slate-400">{formatDate(lab.completed_at)}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-slate-700">
                      <Phi>{lab.result_value ?? '—'}</Phi>
                    </span>
                    {lab.is_abnormal ? (
                      <Badge tone="red">Abnormal</Badge>
                    ) : (
                      <Badge tone="green">Normal</Badge>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  )
}
