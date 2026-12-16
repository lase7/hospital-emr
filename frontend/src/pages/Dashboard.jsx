import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  ArrowRight,
  ClipboardList,
  FlaskConical,
  HeartPulse,
  Package,
  Pill,
  Stethoscope,
  UserCog,
  Users,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import api from '../api/client'
import { calculateAge, initials, patientName } from '../lib/format'
import { can, roleLabel } from '../lib/roles'
import { navItemsFor } from '../lib/nav'
import { Badge, Card, CardHeader, FullPageLoader } from '../components/ui'

function StatCard({ icon: Icon, label, value, tone }) {
  const tones = {
    brand: 'bg-brand-50 text-brand-600',
    blue: 'bg-sky-50 text-sky-600',
    amber: 'bg-amber-50 text-amber-600',
    emerald: 'bg-emerald-50 text-emerald-600',
    rose: 'bg-rose-50 text-rose-600',
  }
  return (
    <Card className="p-5">
      <div className="flex items-center gap-4">
        <span
          className={`flex h-11 w-11 items-center justify-center rounded-xl ${tones[tone] ?? tones.brand}`}
        >
          <Icon className="h-5 w-5" />
        </span>
        <div>
          <p className="text-2xl font-semibold tracking-tight text-slate-900">{value}</p>
          <p className="text-xs font-medium text-slate-500">{label}</p>
        </div>
      </div>
    </Card>
  )
}

export default function Dashboard() {
  const { user } = useAuth()
  const role = user?.role

  const [loading, setLoading] = useState(true)
  const [patients, setPatients] = useState([])
  const [encounters, setEncounters] = useState([])
  const [labOrders, setLabOrders] = useState([])
  const [prescriptions, setPrescriptions] = useState([])
  const [inventory, setInventory] = useState([])
  const [users, setUsers] = useState([])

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

      if (can(role, 'viewPatients')) {
        apply(api.get('/patients/', { params: { limit: 100 } }), setPatients)
      }
      if (can(role, 'viewEncounters')) {
        apply(api.get('/encounters/', { params: { limit: 100 } }), setEncounters)
      }
      if (can(role, 'viewLab')) {
        apply(api.get('/lab/', { params: { limit: 200 } }), setLabOrders)
      }
      if (can(role, 'viewPharmacy')) {
        apply(api.get('/pharmacy/queue', { params: { status: 'pending', limit: 200 } }), setPrescriptions)
      }
      if (can(role, 'viewInventory')) {
        apply(api.get('/inventory/', { params: { limit: 300 } }), setInventory)
      }
      if (can(role, 'manageUsers')) {
        apply(api.get('/users/'), setUsers)
      }

      await Promise.all(requests)
      if (active) setLoading(false)
    }

    load()
    return () => {
      active = false
    }
  }, [role])

  if (loading) return <FullPageLoader label="Loading dashboard…" />

  const openEncounters = encounters.filter((item) => item.status === 'open').length
  const pendingLab = labOrders.filter((item) => item.status === 'pending').length
  const lowStock = inventory.filter((item) => item.is_low_stock).length
  const recentPatients = [...patients].sort((a, b) => b.id - a.id).slice(0, 5)

  const stats = []
  if (can(role, 'viewPatients')) {
    stats.push({ key: 'patients', icon: Users, label: 'Registered patients', value: patients.length, tone: 'brand' })
  }
  if (can(role, 'viewEncounters')) {
    stats.push({ key: 'enc', icon: ClipboardList, label: 'Total encounters', value: encounters.length, tone: 'blue' })
    stats.push({ key: 'open', icon: Activity, label: 'Open encounters', value: openEncounters, tone: 'amber' })
  }
  if (can(role, 'viewLab')) {
    stats.push({ key: 'lab', icon: FlaskConical, label: 'Pending lab orders', value: pendingLab, tone: 'blue' })
  }
  if (can(role, 'viewPharmacy')) {
    stats.push({ key: 'rx', icon: Pill, label: 'Awaiting dispense', value: prescriptions.length, tone: 'amber' })
  }
  if (can(role, 'viewInventory')) {
    stats.push({ key: 'inv', icon: Package, label: 'Low stock items', value: lowStock, tone: lowStock ? 'rose' : 'emerald' })
  }
  if (can(role, 'manageUsers')) {
    stats.push({ key: 'users', icon: UserCog, label: 'Active accounts', value: users.filter((u) => u.is_active).length, tone: 'emerald' })
  }

  const quickLinks = navItemsFor(role).filter((item) => item.to !== '/dashboard')

  const firstName = user?.full_name?.split(' ').slice(-1)[0] ?? 'there'

  return (
    <div className="animate-fade-in space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">
              Good to see you, {firstName}
            </h1>
            <Badge tone="brand">{roleLabel(role)}</Badge>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            Here&apos;s a snapshot of activity across the hospital.
          </p>
        </div>
        {can(role, 'viewPatients') ? (
          <Link
            to="/patients"
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700"
          >
            <Users className="h-4 w-4" />
            Go to Patient Directory
          </Link>
        ) : null}
      </div>

      {stats.length > 0 ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {stats.map((stat) => (
            <StatCard key={stat.key} icon={stat.icon} label={stat.label} value={stat.value} tone={stat.tone} />
          ))}
        </div>
      ) : null}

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

      {can(role, 'viewPatients') ? (
        <Card>
          <CardHeader
            icon={HeartPulse}
            title="Recently registered patients"
            subtitle="The latest additions to the patient registry"
            action={
              <Link
                to="/patients"
                className="inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:text-brand-700"
              >
                View all <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            }
          />
          {recentPatients.length === 0 ? (
            <div className="flex flex-col items-center gap-3 px-6 py-12 text-center">
              <span className="flex h-11 w-11 items-center justify-center rounded-full bg-slate-100 text-slate-400">
                <Stethoscope className="h-5 w-5" />
              </span>
              <p className="text-sm font-medium text-slate-600">No patients yet</p>
              <Link
                to="/patients"
                className="text-xs font-medium text-brand-600 hover:text-brand-700"
              >
                Register the first patient
              </Link>
            </div>
          ) : (
            <ul className="divide-y divide-slate-100">
              {recentPatients.map((patient) => (
                <li key={patient.id}>
                  <Link
                    to={`/patients/${patient.id}`}
                    className="flex items-center gap-4 px-5 py-3.5 transition hover:bg-slate-50"
                  >
                    <span className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-50 text-xs font-semibold text-brand-700">
                      {initials(patient)}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-slate-800">
                        {patientName(patient)}
                      </p>
                      <p className="truncate text-xs text-slate-400">
                        {patient.mrn} &middot; {calculateAge(patient.dob)} yrs &middot;{' '}
                        {patient.gender}
                      </p>
                    </div>
                    <ArrowRight className="h-4 w-4 text-slate-300" />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      ) : null}
    </div>
  )
}
