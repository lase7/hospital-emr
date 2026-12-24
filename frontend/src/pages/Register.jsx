import { useState } from 'react'
import { Link } from 'react-router-dom'
import { HeartPulse, IdCard, ShieldCheck, Stethoscope, UserRound } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Alert, Card, FormField, Spinner, inputClass } from '../components/ui'
import { ROLE_LABELS } from '../lib/roles'

// Roles a member of the public may apply for (mirrors backend STAFF_SIGNUP_ROLES).
const STAFF_ROLES = ['doctor', 'nurse', 'pharmacist', 'lab_tech', 'storekeeper']

const GENDERS = ['female', 'male', 'other']

const EMPTY_STAFF = {
  full_name: '',
  email: '',
  password: '',
  role: 'doctor',
  employee_id: '',
  department: 'General',
  license_number: '',
  specialty: '',
  assigned_ward: '',
  phone: '',
  bio: '',
}

const EMPTY_PATIENT = {
  full_name: '',
  email: '',
  password: '',
  first_name: '',
  last_name: '',
  dob: '',
  gender: 'female',
  phone: '',
  blood_group: '',
  allergies: '',
  address: '',
  emergency_contact_name: '',
  emergency_contact_phone: '',
  insurance_provider: '',
  insurance_number: '',
}

/** Drop blank optional strings so the API receives clean payloads. */
function compact(payload) {
  return Object.fromEntries(
    Object.entries(payload).filter(([, value]) => value !== '' && value != null),
  )
}

export default function Register() {
  const [mode, setMode] = useState('staff')
  const [staff, setStaff] = useState(EMPTY_STAFF)
  const [patient, setPatient] = useState(EMPTY_PATIENT)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  function setStaffField(field, value) {
    setStaff((prev) => ({ ...prev, [field]: value }))
  }
  function setPatientField(field, value) {
    setPatient((prev) => ({ ...prev, [field]: value }))
  }

  async function handleStaffSubmit(event) {
    event.preventDefault()
    setSubmitting(true)
    setError('')
    setNotice('')
    try {
      await api.post('/onboarding/staff', compact(staff))
      setNotice(
        'Application received. An administrator will review your credentials — ' +
          'you will be able to sign in once your account is approved.',
      )
      setStaff(EMPTY_STAFF)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  async function handlePatientSubmit(event) {
    event.preventDefault()
    setSubmitting(true)
    setError('')
    setNotice('')
    try {
      const { data } = await api.post('/onboarding/patient', compact(patient))
      setNotice(
        `Welcome aboard! Your medical record ${data.mrn} was created. ` +
          'You can now sign in to the patient portal.',
      )
      setPatient(EMPTY_PATIENT)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
        <Link to="/login" className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white">
            <HeartPulse className="h-5 w-5" />
          </span>
          <div className="leading-tight">
            <p className="text-sm font-semibold text-slate-900">MGJ Hospital</p>
            <p className="text-[11px] text-slate-400">Electronic Medical Records</p>
          </div>
        </Link>
        <Link
          to="/login"
          className="text-sm font-medium text-brand-600 transition hover:text-brand-700"
        >
          Already have an account? Sign in
        </Link>
      </header>

      <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-5 px-4 py-8">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Create an account
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Register as a member of staff (administrator approval required) or as a
            patient for portal access.
          </p>
        </div>

        {/* Mode switch */}
        <div className="grid grid-cols-2 gap-2 rounded-xl bg-slate-100 p-1">
          {[
            { key: 'staff', label: 'Staff sign-up', icon: Stethoscope },
            { key: 'patient', label: 'Patient sign-up', icon: UserRound },
          ].map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              type="button"
              onClick={() => {
                setMode(key)
                setError('')
                setNotice('')
              }}
              className={`inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition ${
                mode === key
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-500 hover:text-slate-700'
              }`}
            >
              <Icon className="h-4 w-4" />
              {label}
            </button>
          ))}
        </div>

        {error ? <Alert tone="red">{error}</Alert> : null}
        {notice ? (
          <Alert tone="green">
            {notice}{' '}
            <Link to="/login" className="font-semibold underline">
              Go to sign in
            </Link>
          </Alert>
        ) : null}

        <Card className="p-6">
          {mode === 'staff' ? (
            <form onSubmit={handleStaffSubmit} className="space-y-5">
              <div className="grid gap-4 sm:grid-cols-2">
                <FormField label="Full name" htmlFor="s-name" required>
                  <input
                    id="s-name"
                    value={staff.full_name}
                    onChange={(e) => setStaffField('full_name', e.target.value)}
                    className={inputClass}
                    placeholder="Dr. Jane Doe"
                    required
                  />
                </FormField>
                <FormField label="Email" htmlFor="s-email" required>
                  <input
                    id="s-email"
                    type="email"
                    value={staff.email}
                    onChange={(e) => setStaffField('email', e.target.value)}
                    className={inputClass}
                    placeholder="jane.doe@hospital.local"
                    required
                  />
                </FormField>
                <FormField
                  label="Password"
                  htmlFor="s-password"
                  required
                  hint="At least 6 characters."
                >
                  <input
                    id="s-password"
                    type="password"
                    value={staff.password}
                    onChange={(e) => setStaffField('password', e.target.value)}
                    className={inputClass}
                    placeholder="••••••••"
                    minLength={6}
                    required
                  />
                </FormField>
                <FormField label="Requested role" htmlFor="s-role" required>
                  <select
                    id="s-role"
                    value={staff.role}
                    onChange={(e) => setStaffField('role', e.target.value)}
                    className={inputClass}
                  >
                    {STAFF_ROLES.map((role) => (
                      <option key={role} value={role}>
                        {ROLE_LABELS[role] ?? role}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField
                  label="Employee ID"
                  htmlFor="s-empid"
                  required
                  hint="Your hospital staff/external reference number."
                >
                  <input
                    id="s-empid"
                    value={staff.employee_id}
                    onChange={(e) => setStaffField('employee_id', e.target.value)}
                    className={inputClass}
                    placeholder="EMP-1234"
                    required
                  />
                </FormField>
                <FormField label="Department" htmlFor="s-dept" required>
                  <input
                    id="s-dept"
                    value={staff.department}
                    onChange={(e) => setStaffField('department', e.target.value)}
                    className={inputClass}
                    placeholder="Cardiology"
                    required
                  />
                </FormField>
                <FormField label="Professional licence" htmlFor="s-licence">
                  <input
                    id="s-licence"
                    value={staff.license_number}
                    onChange={(e) => setStaffField('license_number', e.target.value)}
                    className={inputClass}
                    placeholder="MD-12345"
                  />
                </FormField>
                <FormField label="Specialty" htmlFor="s-specialty">
                  <input
                    id="s-specialty"
                    value={staff.specialty}
                    onChange={(e) => setStaffField('specialty', e.target.value)}
                    className={inputClass}
                    placeholder="Interventional Cardiology"
                  />
                </FormField>
                <FormField label="Assigned ward" htmlFor="s-ward">
                  <input
                    id="s-ward"
                    value={staff.assigned_ward}
                    onChange={(e) => setStaffField('assigned_ward', e.target.value)}
                    className={inputClass}
                    placeholder="Ward B"
                  />
                </FormField>
                <FormField label="Contact phone" htmlFor="s-phone">
                  <input
                    id="s-phone"
                    value={staff.phone}
                    onChange={(e) => setStaffField('phone', e.target.value)}
                    className={inputClass}
                    placeholder="+1-202-555-0100"
                  />
                </FormField>
              </div>
              <FormField label="Short bio" htmlFor="s-bio">
                <textarea
                  id="s-bio"
                  value={staff.bio}
                  onChange={(e) => setStaffField('bio', e.target.value)}
                  className={`${inputClass} min-h-[80px]`}
                  placeholder="A sentence about your role and experience."
                />
              </FormField>
              <div className="flex items-center justify-between gap-4">
                <p className="flex items-center gap-2 text-xs text-slate-500">
                  <ShieldCheck className="h-4 w-4 text-slate-400" />
                  Staff accounts are activated by an administrator.
                </p>
                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
                >
                  {submitting ? <Spinner className="h-4 w-4" /> : null}
                  Submit application
                </button>
              </div>
            </form>
          ) : (
            <form onSubmit={handlePatientSubmit} className="space-y-5">
              <div className="grid gap-4 sm:grid-cols-2">
                <FormField label="Full name" htmlFor="p-name" required>
                  <input
                    id="p-name"
                    value={patient.full_name}
                    onChange={(e) => setPatientField('full_name', e.target.value)}
                    className={inputClass}
                    placeholder="Jordan Blake"
                    required
                  />
                </FormField>
                <FormField label="Email" htmlFor="p-email" required>
                  <input
                    id="p-email"
                    type="email"
                    value={patient.email}
                    onChange={(e) => setPatientField('email', e.target.value)}
                    className={inputClass}
                    placeholder="you@example.com"
                    required
                  />
                </FormField>
                <FormField
                  label="Password"
                  htmlFor="p-password"
                  required
                  hint="At least 6 characters."
                >
                  <input
                    id="p-password"
                    type="password"
                    value={patient.password}
                    onChange={(e) => setPatientField('password', e.target.value)}
                    className={inputClass}
                    placeholder="••••••••"
                    minLength={6}
                    required
                  />
                </FormField>
                <FormField label="First name" htmlFor="p-first" required>
                  <input
                    id="p-first"
                    value={patient.first_name}
                    onChange={(e) => setPatientField('first_name', e.target.value)}
                    className={inputClass}
                    required
                  />
                </FormField>
                <FormField label="Last name" htmlFor="p-last" required>
                  <input
                    id="p-last"
                    value={patient.last_name}
                    onChange={(e) => setPatientField('last_name', e.target.value)}
                    className={inputClass}
                    required
                  />
                </FormField>
                <FormField label="Date of birth" htmlFor="p-dob" required>
                  <input
                    id="p-dob"
                    type="date"
                    value={patient.dob}
                    onChange={(e) => setPatientField('dob', e.target.value)}
                    className={inputClass}
                    required
                  />
                </FormField>
                <FormField label="Gender" htmlFor="p-gender" required>
                  <select
                    id="p-gender"
                    value={patient.gender}
                    onChange={(e) => setPatientField('gender', e.target.value)}
                    className={inputClass}
                  >
                    {GENDERS.map((g) => (
                      <option key={g} value={g}>
                        {g.charAt(0).toUpperCase() + g.slice(1)}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField label="Phone" htmlFor="p-phone">
                  <input
                    id="p-phone"
                    value={patient.phone}
                    onChange={(e) => setPatientField('phone', e.target.value)}
                    className={inputClass}
                    placeholder="+1-202-555-0100"
                  />
                </FormField>
                <FormField label="Blood group" htmlFor="p-blood">
                  <input
                    id="p-blood"
                    value={patient.blood_group}
                    onChange={(e) => setPatientField('blood_group', e.target.value)}
                    className={inputClass}
                    placeholder="O+"
                  />
                </FormField>
                <FormField label="Known allergies" htmlFor="p-allergies">
                  <input
                    id="p-allergies"
                    value={patient.allergies}
                    onChange={(e) => setPatientField('allergies', e.target.value)}
                    className={inputClass}
                    placeholder="Penicillin, latex…"
                  />
                </FormField>
              </div>
              <FormField label="Home address" htmlFor="p-address">
                <input
                  id="p-address"
                  value={patient.address}
                  onChange={(e) => setPatientField('address', e.target.value)}
                  className={inputClass}
                  placeholder="1 Care Street, Springfield"
                />
              </FormField>
              <div className="grid gap-4 sm:grid-cols-2">
                <FormField label="Emergency contact" htmlFor="p-ec-name">
                  <input
                    id="p-ec-name"
                    value={patient.emergency_contact_name}
                    onChange={(e) =>
                      setPatientField('emergency_contact_name', e.target.value)
                    }
                    className={inputClass}
                    placeholder="Next of kin"
                  />
                </FormField>
                <FormField label="Emergency contact phone" htmlFor="p-ec-phone">
                  <input
                    id="p-ec-phone"
                    value={patient.emergency_contact_phone}
                    onChange={(e) =>
                      setPatientField('emergency_contact_phone', e.target.value)
                    }
                    className={inputClass}
                    placeholder="+1-202-555-0101"
                  />
                </FormField>
                <FormField label="Insurance provider" htmlFor="p-ins-prov">
                  <input
                    id="p-ins-prov"
                    value={patient.insurance_provider}
                    onChange={(e) =>
                      setPatientField('insurance_provider', e.target.value)
                    }
                    className={inputClass}
                    placeholder="Acme Health"
                  />
                </FormField>
                <FormField label="Insurance number" htmlFor="p-ins-num">
                  <input
                    id="p-ins-num"
                    value={patient.insurance_number}
                    onChange={(e) =>
                      setPatientField('insurance_number', e.target.value)
                    }
                    className={inputClass}
                    placeholder="ACME-000123"
                  />
                </FormField>
              </div>
              <div className="flex items-center justify-between gap-4">
                <p className="flex items-center gap-2 text-xs text-slate-500">
                  <IdCard className="h-4 w-4 text-slate-400" />
                  A medical record number is generated automatically.
                </p>
                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
                >
                  {submitting ? <Spinner className="h-4 w-4" /> : null}
                  Create my account
                </button>
              </div>
            </form>
          )}
        </Card>
      </main>
    </div>
  )
}
