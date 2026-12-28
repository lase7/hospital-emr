import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import {
  ArrowLeft,
  HeartPulse,
  KeyRound,
  Lock,
  ShieldCheck,
  TriangleAlert,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Alert, Spinner, inputClass } from '../components/ui'

const MIN_PASSWORD_LENGTH = 8

export default function ResetPassword() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const token = searchParams.get('token') || ''

  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')

    if (password.length < MIN_PASSWORD_LENGTH) {
      setError(`Password must be at least ${MIN_PASSWORD_LENGTH} characters long.`)
      return
    }
    if (password !== confirm) {
      setError('Those passwords do not match. Please re-enter them.')
      return
    }

    setSubmitting(true)
    try {
      await api.post('/auth/reset-password', {
        token,
        new_password: password,
      })
      // Hand the success notice to the sign-in screen via router state.
      navigate('/login', {
        replace: true,
        state: { message: 'Your password has been reset. Please sign in.' },
      })
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  const hasToken = Boolean(token)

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
            Choose a new password.
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-300">
            Pick something strong and unique &mdash; at least {MIN_PASSWORD_LENGTH}{' '}
            characters. You&apos;ll use it to sign in from now on.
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
            Set a new password
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Enter and confirm your new password below.
          </p>

          {!hasToken ? (
            <div className="mt-6 space-y-4">
              <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-4">
                <div className="flex items-start gap-3">
                  <TriangleAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
                  <div>
                    <p className="text-sm font-semibold text-amber-800">
                      This reset link is incomplete
                    </p>
                    <p className="mt-1 text-sm leading-relaxed text-amber-700">
                      The link is missing its security token. Please request a fresh
                      reset link to continue.
                    </p>
                  </div>
                </div>
              </div>
              <Link
                to="/forgot-password"
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700"
              >
                Request a new link
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              {error ? <Alert tone="red">{error}</Alert> : null}

              <div className="space-y-1.5">
                <label htmlFor="password" className="text-xs font-medium text-slate-600">
                  New password
                </label>
                <div className="relative">
                  <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input
                    id="password"
                    type="password"
                    autoComplete="new-password"
                    required
                    minLength={MIN_PASSWORD_LENGTH}
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    className={`${inputClass} pl-9`}
                    placeholder="••••••••"
                  />
                </div>
                <p className="text-xs text-slate-400">
                  At least {MIN_PASSWORD_LENGTH} characters.
                </p>
              </div>

              <div className="space-y-1.5">
                <label htmlFor="confirm" className="text-xs font-medium text-slate-600">
                  Confirm new password
                </label>
                <div className="relative">
                  <KeyRound className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input
                    id="confirm"
                    type="password"
                    autoComplete="new-password"
                    required
                    minLength={MIN_PASSWORD_LENGTH}
                    value={confirm}
                    onChange={(event) => setConfirm(event.target.value)}
                    className={`${inputClass} pl-9`}
                    placeholder="••••••••"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 focus:outline-none focus:ring-2 focus:ring-brand-500/40 disabled:opacity-60"
              >
                {submitting ? <Spinner className="h-4 w-4" /> : null}
                {submitting ? 'Resetting password…' : 'Reset password'}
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
