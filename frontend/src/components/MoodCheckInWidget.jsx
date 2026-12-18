import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  BellRing,
  CheckCircle2,
  HeartHandshake,
  HeartPulse,
  Sun,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Alert, Badge, Card, CardHeader, Spinner, inputClass } from '../components/ui'
import { formatDate } from '../lib/format'
import { MOODS, MOOD_BY_KEY, MOOD_STYLES, moodLabel } from '../lib/moods'

/**
 * Daily Mood & Spirit Check-In widget (Patient Community Platform, Stage 3).
 *
 * A calm, private way to log how the patient's spirit feels today. Flagged
 * moods (tired / lonely / overwhelmed) return a smart support response — an
 * empathetic message, a matched scripture and a suggested support lounge — plus
 * a 1-click "Notify Care Team / Chaplain" escalation and a shortcut into Care
 * Team messaging.
 */
export default function MoodCheckInWidget() {
  const [history, setHistory] = useState({ checked_in_today: false, streak: 0, check_ins: [] })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const [selectedMood, setSelectedMood] = useState(null)
  const [note, setNote] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const [result, setResult] = useState(null)
  const [shared, setShared] = useState(false)
  const [sharing, setSharing] = useState(false)

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const { data } = await api.get('/portal/check-ins')
        if (active) setHistory(data)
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

  async function refreshHistory() {
    const { data } = await api.get('/portal/check-ins')
    setHistory(data)
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (!selectedMood) return
    setSubmitting(true)
    setError('')
    try {
      const { data } = await api.post('/portal/check-ins', {
        mood: selectedMood,
        note: note.trim() || null,
      })
      setResult(data)
      setShared(Boolean(data.check_in?.shared_with_care_team))
      setSelectedMood(null)
      setNote('')
      await refreshHistory()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleEscalate() {
    const checkInId = result?.check_in?.id
    if (!checkInId) return
    setSharing(true)
    setError('')
    try {
      const { data } = await api.patch(`/portal/check-ins/${checkInId}/share`)
      setShared(true)
      setResult((current) => (current ? { ...current, check_in: data } : current))
      await refreshHistory()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSharing(false)
    }
  }

  const support = result?.support_response
  const scripture = support?.scripture
  const lounge = support?.suggested_lounge
  const recent = history.check_ins.slice(0, 7)

  return (
    <Card className="overflow-hidden">
      <CardHeader
        icon={HeartPulse}
        title="How is your spirit today?"
        subtitle="A private daily check-in — it stays yours unless you choose to share it."
        action={
          history.streak > 0 ? (
            <Badge tone="brand">{history.streak}-day streak</Badge>
          ) : history.checked_in_today ? (
            <Badge tone="green">
              <CheckCircle2 className="h-3 w-3" />
              Logged today
            </Badge>
          ) : null
        }
      />

      <div className="space-y-4 px-5 py-4">
        {error ? <Alert tone="red">{error}</Alert> : null}

        {loading ? (
          <div className="flex justify-center py-6">
            <Spinner className="h-5 w-5 text-brand-600" />
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-3 gap-2 sm:grid-cols-5">
              {MOODS.map((mood) => {
                const Icon = mood.icon
                const styles = MOOD_STYLES[mood.key]
                const active = selectedMood === mood.key
                return (
                  <button
                    key={mood.key}
                    type="button"
                    onClick={() => setSelectedMood(mood.key)}
                    aria-pressed={active}
                    className={`flex flex-col items-center gap-1.5 rounded-xl border px-2 py-3 text-xs font-medium transition ${
                      active
                        ? styles.selected
                        : 'border-slate-200 bg-white text-slate-500 hover:border-slate-300 hover:text-slate-700'
                    }`}
                  >
                    <Icon className={`h-5 w-5 ${active ? styles.icon : 'text-slate-400'}`} />
                    {mood.label}
                  </button>
                )
              })}
            </div>

            <div>
              <label htmlFor="mood-note" className="text-xs font-medium text-slate-600">
                Add a note (optional)
              </label>
              <textarea
                id="mood-note"
                rows={2}
                maxLength={500}
                value={note}
                onChange={(event) => setNote(event.target.value)}
                placeholder="Anything you'd like to remember about today…"
                className={`${inputClass} mt-1`}
              />
              <p className="mt-1 text-[11px] text-slate-400">
                Your note is private and only shared if you escalate this check-in.
              </p>
            </div>

            <button
              type="submit"
              disabled={!selectedMood || submitting}
              className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {submitting ? <Spinner className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
              {submitting ? 'Saving…' : 'Save today’s check-in'}
            </button>
          </form>
        )}

        {/* Smart support response for a flagged mood */}
        {support ? (
          <div className="animate-fade-in rounded-xl border border-brand-100 bg-brand-50/50 p-4">
            <p className="text-sm leading-relaxed text-slate-700">{support.message}</p>

            {scripture ? (
              <blockquote className="mt-3 rounded-lg border-l-4 border-brand-300 bg-white px-4 py-3">
                <p className="text-sm italic leading-relaxed text-slate-700">
                  “{scripture.text}”
                </p>
                <p className="mt-1 text-xs font-semibold text-brand-700">
                  {scripture.reference}
                </p>
              </blockquote>
            ) : null}

            <div className="mt-3 flex flex-wrap items-center gap-2">
              {lounge ? (
                <Link
                  to={`/portal/community?lounge=${lounge.slug}`}
                  className="inline-flex items-center gap-2 rounded-lg border border-brand-200 bg-white px-3.5 py-2 text-xs font-semibold text-brand-700 transition hover:border-brand-300 hover:bg-brand-50"
                >
                  <HeartHandshake className="h-3.5 w-3.5" />
                  Open Support Lounge
                </Link>
              ) : null}

              {shared ? (
                <span className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-50 px-3.5 py-2 text-xs font-semibold text-emerald-700">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Care team notified
                </span>
              ) : (
                <button
                  type="button"
                  onClick={handleEscalate}
                  disabled={sharing}
                  className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {sharing ? (
                    <Spinner className="h-3.5 w-3.5" />
                  ) : (
                    <BellRing className="h-3.5 w-3.5" />
                  )}
                  Notify Care Team / Chaplain
                </button>
              )}
            </div>

            {shared ? (
              <Link
                to="/portal/messages"
                className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-brand-700 hover:text-brand-800"
              >
                Open your messages
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            ) : null}
          </div>
        ) : result?.check_in ? (
          <div className="animate-fade-in flex items-center gap-2 rounded-xl border border-emerald-100 bg-emerald-50/60 px-4 py-3 text-sm text-emerald-700">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            Thanks for checking in — your {moodLabel(result.check_in.mood).toLowerCase()}{' '}
            moment has been saved.
          </div>
        ) : null}

        {/* Recent mood history strip */}
        {recent.length > 0 ? (
          <div className="border-t border-slate-100 pt-4">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
              Recent moods
            </p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {recent.map((entry) => {
                const mood = MOOD_BY_KEY[entry.mood]
                const Icon = mood?.icon ?? Sun
                return (
                  <span
                    key={entry.id}
                    title={`${moodLabel(entry.mood)} · ${formatDate(entry.created_at)}`}
                    className={`flex h-9 w-9 items-center justify-center rounded-lg border ${
                      MOOD_STYLES[entry.mood]?.selected ?? 'border-slate-200 bg-white text-slate-400'
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                  </span>
                )
              })}
            </div>
          </div>
        ) : null}
      </div>
    </Card>
  )
}
