import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  CalendarDays,
  Droplet,
  Mail,
  Phone,
  ShieldCheck,
  User,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Alert, Badge, Card, CardHeader, FullPageLoader } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { calculateAge, formatDate, hasAllergies, initials, patientName } from '../lib/format'

function InfoRow({ icon: Icon, label, value }) {
  return (
    <div className="flex items-start gap-3">
      <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-500">
        <Icon className="h-4 w-4" />
      </span>
      <div className="min-w-0">
        <p className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
          {label}
        </p>
        <p className="truncate text-sm font-medium capitalize text-slate-700">
          {value || '—'}
        </p>
      </div>
    </div>
  )
}

export default function PortalProfile() {
  const { user } = useAuth()
  const [profile, setProfile] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const { data } = await api.get('/portal/profile')
        if (!active) return
        setProfile(data)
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

  if (loading) return <FullPageLoader label="Loading your profile…" />

  if (error && !profile) return <Alert tone="red">{error}</Alert>

  const allergyFlag = hasAllergies(profile?.allergies)
  const age = calculateAge(profile?.dob)

  return (
    <div className="animate-fade-in space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">My Profile</h1>
        <p className="mt-1 text-sm text-slate-500">
          Your personal and medical details on file.
        </p>
      </div>

      {error ? <Alert tone="red">{error}</Alert> : null}

      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center gap-4 border-b border-slate-100 bg-gradient-to-r from-slate-50 to-white px-6 py-5">
          <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-600 text-lg font-semibold text-white shadow-sm">
            {initials(profile) || 'P'}
          </span>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold tracking-tight text-slate-900">
                {patientName(profile)}
              </h2>
              {profile?.blood_group ? <Badge tone="red">{profile.blood_group}</Badge> : null}
            </div>
            <p className="mt-0.5 font-mono text-xs text-slate-500">{profile?.mrn}</p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-5 px-6 py-5 sm:grid-cols-2 lg:grid-cols-3">
          <InfoRow
            icon={CalendarDays}
            label="Date of birth"
            value={formatDate(profile?.dob)}
          />
          <InfoRow icon={User} label="Age" value={age != null ? `${age} years` : '—'} />
          <InfoRow icon={User} label="Gender" value={profile?.gender} />
          <InfoRow icon={Phone} label="Phone" value={profile?.phone} />
          <InfoRow icon={Droplet} label="Blood group" value={profile?.blood_group} />
          <InfoRow icon={Mail} label="Account email" value={user?.email} />
        </div>
      </Card>

      <Card>
        <CardHeader icon={AlertTriangle} title="Allergies" subtitle="Recorded sensitivities" />
        <div className="px-5 py-4">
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

      <Alert tone="blue">
        Need to update your details? Contact your care team — profile changes are managed
        by the hospital to keep your medical record accurate.
      </Alert>
    </div>
  )
}
