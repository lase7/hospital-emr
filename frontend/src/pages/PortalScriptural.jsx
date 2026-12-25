import { useEffect, useMemo, useState } from 'react'
import {
  BookHeart,
  CheckCircle2,
  Clock,
  EyeOff,
  HandHeart,
  Heart,
  Quote,
  Send,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import {
  Alert,
  Badge,
  Card,
  CardHeader,
  EmptyState,
  FullPageLoader,
  Spinner,
  inputClass,
} from '../components/ui'
import { formatDateTime } from '../lib/format'

const CATEGORIES = [
  { key: 'all', label: 'All' },
  { key: 'healing', label: 'Healing' },
  { key: 'peace', label: 'Peace' },
  { key: 'strength', label: 'Strength' },
  { key: 'hope', label: 'Hope' },
  { key: 'gratitude', label: 'Gratitude' },
]

const CATEGORY_LABELS = Object.fromEntries(
  CATEGORIES.filter((item) => item.key !== 'all').map((item) => [item.key, item.label]),
)

function categoryLabel(key) {
  return CATEGORY_LABELS[key] ?? key
}

function PrayerStatus({ status }) {
  const prayed = status === 'prayed_for'
  return (
    <Badge tone={prayed ? 'green' : 'amber'}>
      {prayed ? <CheckCircle2 className="h-3.5 w-3.5" /> : <Clock className="h-3.5 w-3.5" />}
      {prayed ? 'Prayed for' : 'Pending'}
    </Badge>
  )
}

export default function PortalScriptural() {
  const [verse, setVerse] = useState(null)
  const [scriptures, setScriptures] = useState([])
  const [prayers, setPrayers] = useState([])
  const [category, setCategory] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const [requestText, setRequestText] = useState('')
  const [isAnonymous, setIsAnonymous] = useState(false)
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const [scriptureRes, prayerRes] = await Promise.all([
          api.get('/portal/scriptures'),
          api.get('/portal/prayer-requests'),
        ])
        if (!active) return
        setVerse(scriptureRes.data.verse_of_the_day ?? null)
        setScriptures(scriptureRes.data.scriptures ?? [])
        setPrayers(prayerRes.data)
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

  const shown = useMemo(
    () =>
      category === 'all'
        ? scriptures
        : scriptures.filter((scripture) => scripture.category === category),
    [scriptures, category],
  )

  async function handleSubmit(event) {
    event.preventDefault()
    if (!requestText.trim()) {
      setFormError('Please write a short prayer request.')
      return
    }
    setSaving(true)
    setFormError('')
    setNotice('')
    try {
      const { data } = await api.post('/portal/prayer-requests', {
        request_text: requestText.trim(),
        is_anonymous: isAnonymous,
      })
      setPrayers((current) => [data, ...current])
      setRequestText('')
      setIsAnonymous(false)
      setNotice('Your prayer request has been shared with our chaplaincy team.')
    } catch (err) {
      setFormError(getErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <FullPageLoader label="Loading scripture and prayer…" />

  return (
    <div className="animate-fade-in space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">
          Scriptural Healing
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Words of comfort for your journey, and a quiet place to share a prayer request.
        </p>
      </div>

      {error ? <Alert tone="red">{error}</Alert> : null}
      {notice ? <Alert tone="green">{notice}</Alert> : null}

      {/* Verse of the Day */}
      {verse ? (
        <Card className="overflow-hidden border-amber-200">
          <div className="bg-gradient-to-br from-amber-50 via-white to-brand-50 px-6 py-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-2 rounded-full bg-amber-100 px-3 py-1 text-[11px] font-semibold uppercase tracking-wide text-amber-700">
                <Sparkles className="h-3.5 w-3.5" />
                Verse of the Day
              </span>
              <Badge tone="amber">{categoryLabel(verse.category)}</Badge>
            </div>
            <div className="mt-4 flex min-w-0 gap-3">
              <Quote className="h-7 w-7 shrink-0 rotate-180 text-amber-300" />
              <div className="min-w-0 break-words">
                <p className="font-serif text-base italic leading-relaxed text-slate-700 sm:text-lg">
                  {verse.text}
                </p>
                <p className="mt-3 text-sm font-semibold text-slate-800">{verse.reference}</p>
                <p className="text-xs text-slate-500">{verse.title}</p>
              </div>
            </div>
          </div>
        </Card>
      ) : null}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Scripture library */}
        <div className="lg:col-span-2">
          <Card>
            <CardHeader
              icon={BookHeart}
              title="Scripture library"
              subtitle="Verses of healing and comfort, by theme"
            />

            <div className="flex flex-wrap gap-1.5 border-b border-slate-100 px-4 py-3">
              {CATEGORIES.map((item) => {
                const active = category === item.key
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => setCategory(item.key)}
                    className={`rounded-full px-3.5 py-1.5 text-xs font-medium transition ${
                      active
                        ? 'bg-brand-600 text-white shadow-sm'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                    }`}
                  >
                    {item.label}
                  </button>
                )
              })}
            </div>

            <div className="p-4">
              {shown.length === 0 ? (
                <EmptyState
                  icon={BookHeart}
                  title="No scriptures in this theme"
                  description="Choose another theme to keep reading."
                />
              ) : (
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {shown.map((scripture) => (
                    <article
                      key={scripture.id}
                      className="flex h-full flex-col rounded-lg border border-slate-200 bg-white p-4 transition hover:border-brand-300 hover:shadow-sm"
                    >
                      <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-brand-600">
                        <Heart className="h-3.5 w-3.5" />
                        {categoryLabel(scripture.category)}
                      </span>
                      <p className="mt-2 font-serif text-sm italic leading-relaxed text-slate-600">
                        {scripture.text}
                      </p>
                      <div className="mt-3 border-t border-slate-100 pt-3">
                        <p className="text-sm font-semibold text-slate-800">
                          {scripture.reference}
                        </p>
                        <p className="text-xs text-slate-500">{scripture.title}</p>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </div>
          </Card>
        </div>

        {/* Prayer request form + list */}
        <div className="space-y-5">
          <Card>
            <CardHeader
              icon={HandHeart}
              title="Share a prayer request"
              subtitle="Our chaplaincy team prays over every request"
            />
            <form onSubmit={handleSubmit} className="space-y-3 px-5 py-4">
              {formError ? <Alert tone="red">{formError}</Alert> : null}
              <textarea
                rows={4}
                maxLength={2000}
                className={inputClass}
                placeholder="Write a prayer for yourself or a loved one…"
                value={requestText}
                onChange={(event) => setRequestText(event.target.value)}
              />
              <div className="flex items-center justify-between gap-3">
                <button
                  type="button"
                  role="switch"
                  aria-checked={isAnonymous}
                  onClick={() => setIsAnonymous((value) => !value)}
                  className="inline-flex items-center gap-2"
                >
                  <span
                    className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors ${
                      isAnonymous ? 'bg-brand-600' : 'bg-slate-300'
                    }`}
                  >
                    <span
                      className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
                        isAnonymous ? 'translate-x-4' : 'translate-x-0.5'
                      }`}
                    />
                  </span>
                  <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-600">
                    <EyeOff className="h-3.5 w-3.5" />
                    Submit anonymously
                  </span>
                </button>
                <span className="text-[11px] text-slate-400">{requestText.length}/2000</span>
              </div>
              <p className="text-[11px] text-slate-400">
                Anonymous requests are shared without your name or medical record number.
              </p>
              <button
                type="submit"
                disabled={saving}
                className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {saving ? (
                  <>
                    <Spinner className="h-4 w-4" />
                    Sending…
                  </>
                ) : (
                  <>
                    <Send className="h-4 w-4" />
                    Submit request
                  </>
                )}
              </button>
            </form>
          </Card>

          <Card>
            <CardHeader
              icon={ShieldCheck}
              title="My prayer requests"
              subtitle="What you have shared with the team"
            />
            {prayers.length === 0 ? (
              <EmptyState
                icon={HandHeart}
                title="No requests yet"
                description="Your prayer requests will appear here once you share one."
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {prayers.map((prayer) => (
                  <li key={prayer.id} className="px-5 py-3.5">
                    <div className="flex items-start justify-between gap-3">
                      <p className="text-sm text-slate-700">{prayer.request_text}</p>
                      <PrayerStatus status={prayer.status} />
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
                      <span>{formatDateTime(prayer.created_at)}</span>
                      {prayer.is_anonymous ? (
                        <span className="inline-flex items-center gap-1">
                          <EyeOff className="h-3 w-3" />
                          Anonymous
                        </span>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  )
}
