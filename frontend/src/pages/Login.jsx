import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, Link } from 'react-router-dom'
import { Activity, HeartPulse, Lock, Mail, ShieldCheck } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { API_BASE_URL, getErrorMessage } from '../api/client'
import { Alert, Spinner, inputClass } from '../components/ui'
import { DEMO_ACCOUNTS, DEMO_PASSWORD } from '../lib/roles'

export default function Login() {
  const { login, isAuthenticated, loading } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const [email, setEmail] = useState(DEMO_ACCOUNTS[0].email)
  const [password, setPassword] = useState(DEMO_PASSWORD)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [wakingUp, setWakingUp] = useState(false)
  // A success notice handed over by the reset-password screen, if any.
  const [notice] = useState(location.state?.message || '')
  const wakeTimer = useRef(null)

  const from = location.state?.from?.pathname || '/dashboard'

  // If a session already exists, skip the login screen.
  useEffect(() => {
    if (!loading && isAuthenticated) {
      navigate(from, { replace: true })
    }
  }, [loading, isAuthenticated, navigate, from])

  // Gently warm the (possibly sleeping) Render instance while the user types, so
  // the first real request isn't the one that pays the cold-start penalty. Uses a
  // bare fetch (not the axios client) so it stays silent and never triggers auth
  // redirects or error banners.
  useEffect(() => {
    const controller = new AbortController()
    fetch(`${API_BASE_URL}/health`, { signal: controller.signal }).catch(() => {})
    return () => controller.abort()
  }, [])

  // Never leave a dangling "waking up" timer behind if we unmount mid-request.
  useEffect(() => () => clearTimeout(wakeTimer.current), [])

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSubmitting(true)
    setWakingUp(false)
    // If the backend is cold, surface a calm notice only after a short grace period.
    clearTimeout(wakeTimer.current)
    wakeTimer.current = setTimeout(() => setWakingUp(true), 3000)
    try {
      await login(email.trim(), password)
      navigate(from, { replace: true })
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      // Success or an actual auth error both clear the notice immediately.
      clearTimeout(wakeTimer.current)
      wakeTimer.current = null
      setWakingUp(false)
      setSubmitting(false)
    }
  }

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Brand panel */}
      <div className="relative hidden w-1/2 flex-col justify-between overflow-hidden bg-ink-950 p-10 text-white lg:flex xl:w-[55%]">
        <div
          className="pointer-events-none absolute -right-24 -top-24 h-96 w-96 rounded-full bg-brand-500/20 blur-3xl"
          aria-hidden="true"
        />
        <div
          className="pointer-events-none absolute -bottom-32 -left-16 h-96 w-96 rounded-full bg-brand-700/30 blur-3xl"
          aria-hidden="true"
        />

        <div className="relative flex items-center gap-2.5">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-500/20 text-brand-200 ring-1 ring-brand-400/30">
            <HeartPulse className="h-5 w-5" />
          </span>
          <div className="leading-tight">
            <p className="text-sm font-semibold">MGJ Hospital</p>
            <p className="text-xs text-slate-400">Electronic Medical Records</p>
          </div>
        </div>

        <div className="relative max-w-md">
          <h1 className="text-3xl font-semibold leading-tight tracking-tight xl:text-4xl">
            Care, coordinated at a glance.
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-300">
            A secure clinical workspace for patient records, encounters, vitals and
            prescriptions &mdash; built for busy care teams.
          </p>

          <div className="mt-8 space-y-3">
            {[
              { icon: ShieldCheck, label: 'Role-based, JWT-secured access' },
              { icon: Activity, label: 'Longitudinal patient charts' },
            ].map(({ icon: Icon, label }) => (
              <div key={label} className="flex items-center gap-3 text-sm text-slate-300">
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-white/5 text-brand-300">
                  <Icon className="h-4 w-4" />
                </span>
                {label}
              </div>
            ))}
          </div>
        </div>

        <p className="relative text-xs text-slate-500">
          &copy; {new Date().getFullYear()} MGJ Hospital. For authorized clinical use only.
        </p>
      </div>

      {/* Form panel */}
      <div className="flex w-full items-center justify-center px-6 py-12 lg:w-1/2">
        <div className="w-full max-w-sm">
          <div className="mb-8 flex items-center gap-2.5 lg:hidden">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-600 text-white">
              <HeartPulse className="h-5 w-5" />
            </span>
            <div className="leading-tight">
              <p className="text-sm font-semibold text-slate-900">MGJ Hospital</p>
              <p className="text-xs text-slate-400">Electronic Medical Records</p>
            </div>
          </div>

          <h2 className="text-xl font-semibold tracking-tight text-slate-900">
            Clinician sign in
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Enter your credentials to access the EMR console.
          </p>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            {notice ? <Alert tone="green">{notice}</Alert> : null}
            {error ? <Alert tone="red">{error}</Alert> : null}

            <div className="space-y-1.5">
              <label htmlFor="email" className="text-xs font-medium text-slate-600">
                Email address
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  id="email"
                  type="email"
                  autoComplete="username"
                  required
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  className={`${inputClass} pl-9`}
                  placeholder="you@hospital.local"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="password" className="text-xs font-medium text-slate-600">
                Password
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  id="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  className={`${inputClass} pl-9`}
                  placeholder="••••••••"
                />
              </div>
            </div>

            <div className="flex justify-end">
              <Link
                to="/forgot-password"
                className="text-xs font-semibold text-brand-600 transition hover:text-brand-700"
              >
                Forgot password?
              </Link>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 focus:outline-none focus:ring-2 focus:ring-brand-500/40 disabled:opacity-60"
            >
              {submitting ? <Spinner className="h-4 w-4" /> : null}
              {submitting ? 'Signing in…' : 'Sign in'}
            </button>

            {wakingUp ? (
              <div
                role="status"
                aria-live="polite"
                className="flex items-start gap-2.5 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs leading-relaxed text-slate-600"
              >
                <Spinner className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-500" />
                <span>
                  Waking up the hospital server — this can take up to 30 seconds on the
                  first visit...
                </span>
              </div>
            ) : null}
          </form>

          <p className="mt-4 text-center text-sm text-slate-500">
            New to MGJ Hospital?{' '}
            <Link
              to="/register"
              className="font-semibold text-brand-600 transition hover:text-brand-700"
            >
              Create an account
            </Link>
          </p>

          <div className="mt-6 rounded-lg border border-dashed border-slate-300 bg-white px-4 py-3">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
              Demo accounts &middot; password{' '}
              <span className="font-mono normal-case text-slate-500">{DEMO_PASSWORD}</span>
            </p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  key={account.role}
                  type="button"
                  onClick={() => {
                    setEmail(account.email)
                    setPassword(DEMO_PASSWORD)
                  }}
                  className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                    email === account.email
                      ? 'border-brand-500 bg-brand-50 text-brand-700'
                      : 'border-slate-200 text-slate-600 hover:border-slate-300 hover:bg-slate-50'
                  }`}
                >
                  {account.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
