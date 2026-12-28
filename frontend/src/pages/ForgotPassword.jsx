import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, CheckCircle2, HeartPulse, Mail, ShieldCheck } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Alert, Spinner, inputClass } from '../components/ui'

export default function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [sent, setSent] = useState(false)
  // Holds the server's confirmation copy (must match the API contract).
  const [message, setMessage] = useState(
    'If an account exists for that email, a reset link has been sent.',
  )

  async function handleSubmit(event) {
    event.preventDefault()
    setSubmitting(true)
    setError('')
    try {
      const { data } = await api.post('/auth/forgot-password', {
        email: email.trim(),
      })
      // The backend always returns a generic message (no account enumeration),
      // so we simply surface whatever it says.
      if (data?.message) setMessage(data.message)
      setSent(true)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Brand panel (mirrors the sign-in screen) */}
      <div className="relative hidden w-1/2 flex-col justify-between overflow-hidden bg-ink-950 p-10 text-white lg:flex xl:w-[55%]">
        <div
          className="pointer-events-none absolute -right-24 -top-24 h-96 w-96 rounded-full bg-brand-500/20 blur-3xl"
          aria-hidden="true"
        />
        <div
          className="pointer-events-none absolute -bottom-32 -left-16 h-96 w-96 rounded-full bg-brand-700/30 blur-3xl"
          aria-hidden="true"
        />
        <Link to="/login" className="relative flex items-center gap-2.5">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-500/20 text-brand-200 ring-1 ring-brand-400/30">
            <HeartPulse className="h-5 w-5" />
          </span>
          <div className="leading-tight">
            <p className="text-sm font-semibold">MGJ Hospital</p>
            <p className="text-xs text-slate-400">Electronic Medical Records</p>
          </div>
        </Link>
        <div className="relative max-w-md">
          <h1 className="text-3xl font-semibold leading-tight tracking-tight xl:text-4xl">
            Forgot your password?
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-300">
            It happens. Enter the email tied to your account and we&apos;ll send a
            secure link to choose a new password.
          </p>
        </div>
        <p className="relative flex items-center gap-2 text-xs text-slate-500">
          <ShieldCheck className="h-4 w-4" />
          Reset links expire after 15 minutes for your security.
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
            Reset your password
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            We&apos;ll email you a link to set a new password.
          </p>

          {sent ? (
            <div className="mt-6 space-y-4">
              <div className="animate-fade-in rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-4">
                <div className="flex items-start gap-3">
                  <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
                  <div>
                    <p className="text-sm font-semibold text-emerald-800">
                      Check your inbox
                    </p>
                    <p className="mt-1 text-sm leading-relaxed text-emerald-700">
                      {message}
                    </p>
                  </div>
                </div>
              </div>
              <p className="text-xs leading-relaxed text-slate-500">
                Didn&apos;t get it? Check your spam folder, or{' '}
                <button
                  type="button"
                  onClick={() => setSent(false)}
                  className="font-semibold text-brand-600 transition hover:text-brand-700"
                >
                  try another email
                </button>
                .
              </p>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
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

              <button
                type="submit"
                disabled={submitting}
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 focus:outline-none focus:ring-2 focus:ring-brand-500/40 disabled:opacity-60"
              >
                {submitting ? <Spinner className="h-4 w-4" /> : null}
                {submitting ? 'Sending reset link…' : 'Send reset link'}
              </button>
            </form>
          )}

          <Link
            to="/login"
            className="mt-6 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 transition hover:text-slate-800"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to sign in
          </Link>
        </div>
      </div>
    </div>
  )
}
