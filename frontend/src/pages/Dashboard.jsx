import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  ArrowRight,
  ClipboardList,
  HeartPulse,
  Stethoscope,
  UserPlus,
  Users,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import api from '../api/client'
import { calculateAge, initials, patientName } from '../lib/format'
import { Card, CardHeader, FullPageLoader } from '../components/ui'

function StatCard({ icon: Icon, label, value, tone }) {
  const tones = {
    brand: 'bg-brand-50 text-brand-600',
    blue: 'bg-sky-50 text-sky-600',
    amber: 'bg-amber-50 text-amber-600',
    emerald: 'bg-emerald-50 text-emerald-600',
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
  const [loading, setLoading] = useState(true)
  const [patients, setPatients] = useState([])
  const [encounters, setEncounters] = useState([])

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const [patientsRes, encountersRes] = await Promise.all([
          api.get('/patients/', { params: { limit: 100 } }),
          api.get('/encounters/', { params: { limit: 100 } }),
        ])
        if (!active) return
        setPatients(patientsRes.data)
        setEncounters(encountersRes.data)
      } catch {
        // Non-fatal for the dashboard; leave lists empty.
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => {
      active = false
    }
  }, [])

  if (loading) return <FullPageLoader label="Loading dashboard…" />

  const openEncounters = encounters.filter((item) => item.status === 'open').length
  const recentPatients = [...patients]
    .sort((a, b) => b.id - a.id)
    .slice(0, 5)

  const firstName = user?.full_name?.split(' ').slice(-1)[0] ?? 'there'

  return (
    <div className="animate-fade-in space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Good to see you, {firstName}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Here&apos;s a snapshot of activity across the hospital.
          </p>
        </div>
        <Link
          to="/patients"
          className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700"
        >
          <Users className="h-4 w-4" />
          Go to Patient Directory
        </Link>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard icon={Users} label="Registered patients" value={patients.length} tone="brand" />
        <StatCard icon={ClipboardList} label="Total encounters" value={encounters.length} tone="blue" />
        <StatCard icon={Activity} label="Open encounters" value={openEncounters} tone="amber" />
        <StatCard
          icon={Stethoscope}
          label="Closed encounters"
          value={encounters.length - openEncounters}
          tone="emerald"
        />
      </div>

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
              <UserPlus className="h-5 w-5" />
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
    </div>
  )
}
