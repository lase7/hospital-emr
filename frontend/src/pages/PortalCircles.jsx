import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowLeft,
  Globe2,
  HeartHandshake,
  LogOut,
  Radio,
  Send,
  Users,
  WifiOff,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import { Avatar } from '../components/ChatThread'
import {
  Alert,
  Badge,
  Card,
  EmptyState,
  FullPageLoader,
  Spinner,
} from '../components/ui'
import {
  CIRCLE_ICONS,
  FALLBACK_CIRCLE_ICON,
  relativeTime,
  typingLabel,
} from '../lib/circles'
import { formatDateTime } from '../lib/format'
import useCircleSocket from '../lib/useCircleSocket'

/**
 * Live Healing Circles — real-time, pseudonymous group support (Stage 4).
 *
 * A two-pane room browser on the left and a live chat room on the right. The
 * room is backed by a WebSocket: messages, presence (who is here now) and
 * typing indicators all arrive instantly. Only the patient's community handle
 * is ever shown — never a real name.
 */

function ConnectionBadge({ status }) {
  if (status === 'online') {
    return (
      <Badge tone="green">
        <Radio className="h-3 w-3" />
        Live
      </Badge>
    )
  }
  if (status === 'blocked') {
    return (
      <Badge tone="red">
        <WifiOff className="h-3 w-3" />
        Unavailable
      </Badge>
    )
  }
  if (status === 'connecting' || status === 'offline') {
    return (
      <Badge tone="amber">
        <Spinner className="h-3 w-3" />
        {status === 'connecting' ? 'Connecting…' : 'Reconnecting…'}
      </Badge>
    )
  }
  return null
}

function CircleRow({ circle, active, onSelect }) {
  const Icon = CIRCLE_ICONS[circle.icon] ?? FALLBACK_CIRCLE_ICON
  const live = circle.online_count > 0
  return (
    <button
      type="button"
      onClick={() => onSelect(circle.id)}
      className={`flex w-full items-start gap-3 border-b border-slate-100 px-4 py-3 text-left transition ${
        active ? 'bg-brand-50/80' : 'hover:bg-slate-50'
      }`}
    >
      <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
        <Icon className="h-4 w-4" />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className="truncate text-sm font-semibold text-slate-800">
            {circle.name}
          </span>
          <span className="shrink-0 text-[11px] text-slate-400">
            {relativeTime(circle.last_message_at)}
          </span>
        </div>
        <div className="mt-1 flex flex-wrap items-center gap-2">
          {live ? (
            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-600">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
              {circle.online_count} here now
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
              <Users className="h-3 w-3" />
              {circle.member_count} member{circle.member_count === 1 ? '' : 's'}
            </span>
          )}
          {circle.is_member ? <Badge tone="brand">Joined</Badge> : null}
        </div>
        <p className="mt-1 truncate text-xs text-slate-500">
          {circle.last_message_preview || circle.description || 'No messages yet'}
        </p>
      </div>
    </button>
  )
}

function MessageBubble({ message }) {
  const mine = message.is_mine
  return (
    <div className={`flex items-end gap-2.5 ${mine ? 'flex-row-reverse' : ''}`}>
      {!mine ? (
        <Avatar label={message.author_handle} color={message.author_avatar_color} size="sm" />
      ) : null}
      <div className={`flex max-w-[78%] flex-col ${mine ? 'items-end' : 'items-start'}`}>
        {!mine ? (
          <span className="mb-0.5 px-1 text-[11px] font-medium text-slate-400">
            {message.author_handle}
          </span>
        ) : null}
        <div
          className={`whitespace-pre-wrap break-words rounded-2xl px-3.5 py-2 text-sm shadow-sm ${
            mine
              ? 'rounded-br-sm bg-brand-600 text-white'
              : 'rounded-bl-sm border border-slate-200 bg-white text-slate-700'
          }`}
        >
          {message.body}
        </div>
        <span className="mt-1 px-1 text-[10px] text-slate-400">
          {formatDateTime(message.created_at)}
        </span>
      </div>
    </div>
  )
}

export default function PortalCircles() {
  const [profile, setProfile] = useState(null)
  const [profileLoading, setProfileLoading] = useState(true)
  const [circles, setCircles] = useState([])
  const [listLoading, setListLoading] = useState(true)
  const [error, setError] = useState('')

  const [activeId, setActiveId] = useState(null)
  const [messages, setMessages] = useState([])
  const [threadLoading, setThreadLoading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [draft, setDraft] = useState('')
  const [onlineCount, setOnlineCount] = useState(0)
  const [typing, setTyping] = useState({})

  const scrollRef = useRef(null)
  const typingTimers = useRef({})
  const lastTypingSentAt = useRef(0)

  const optedIn = Boolean(profile?.opted_in)
  const myHandle = profile?.display_handle ?? null
  const activeCircle = useMemo(
    () => circles.find((circle) => circle.id === activeId) ?? null,
    [circles, activeId],
  )
  const isMember = Boolean(activeCircle?.is_member)

  // --- data loading ------------------------------------------------------- //
  useEffect(() => {
    let alive = true
    async function load() {
      try {
        const [profileRes, circlesRes] = await Promise.all([
          api.get('/portal/community/profile'),
          api.get('/portal/circles'),
        ])
        if (!alive) return
        setProfile(profileRes.data)
        setCircles(circlesRes.data)
      } catch (err) {
        if (alive) setError(getErrorMessage(err))
      } finally {
        if (alive) {
          setProfileLoading(false)
          setListLoading(false)
        }
      }
    }
    load()
    return () => {
      alive = false
    }
  }, [])

  const refreshCircles = useCallback(async () => {
    try {
      const { data } = await api.get('/portal/circles')
      setCircles(data)
    } catch {
      /* a failed refresh should never disrupt the live room */
    }
  }, [])

  const loadMessages = useCallback(async (id) => {
    setThreadLoading(true)
    try {
      const { data } = await api.get(`/portal/circles/${id}/messages`)
      setMessages(data)
    } catch (err) {
      setError(getErrorMessage(err))
      setMessages([])
    } finally {
      setThreadLoading(false)
    }
  }, [])

  // --- live socket -------------------------------------------------------- //
  const handleEvent = useCallback(
    (payload) => {
      if (payload.type === 'ready') {
        setOnlineCount(payload.online_count ?? 0)
        return
      }
      if (payload.type === 'presence') {
        setOnlineCount(payload.online_count ?? 0)
        setCircles((rows) =>
          rows.map((row) =>
            row.id === payload.circle_id
              ? { ...row, online_count: payload.online_count ?? 0 }
              : row,
          ),
        )
        return
      }
      if (payload.type === 'message') {
        const message = payload.message
        if (!message) return
        setMessages((current) =>
          current.some((row) => row.id === message.id) ? current : [...current, message],
        )
        // The author has clearly stopped typing.
        setTyping((current) => {
          if (!current[message.author_handle]) return current
          const next = { ...current }
          delete next[message.author_handle]
          return next
        })
        return
      }
      if (payload.type === 'typing') {
        const handle = payload.handle
        if (!handle || handle === myHandle) return
        setTyping((current) => ({ ...current, [handle]: true }))
        if (typingTimers.current[handle]) clearTimeout(typingTimers.current[handle])
        typingTimers.current[handle] = setTimeout(() => {
          setTyping((current) => {
            const next = { ...current }
            delete next[handle]
            return next
          })
          delete typingTimers.current[handle]
        }, 5000)
      }
    },
    [myHandle],
  )

  const { status: socketStatus, send } = useCircleSocket({
    circleId: activeId,
    enabled: isMember,
    onEvent: handleEvent,
  })

  useEffect(
    () => () => {
      Object.values(typingTimers.current).forEach(clearTimeout)
    },
    [],
  )

  // Keep the newest message in view.
  useEffect(() => {
    const node = scrollRef.current
    if (node) node.scrollTop = node.scrollHeight
  }, [messages, typing])

  // --- actions ------------------------------------------------------------ //
  function selectCircle(id) {
    setActiveId(id)
    setMessages([])
    setTyping({})
    setOnlineCount(0)
    setDraft('')
    const circle = circles.find((row) => row.id === id)
    if (circle?.is_member) loadMessages(id)
  }

  async function joinCircle() {
    if (!activeId) return
    setBusy(true)
    setError('')
    try {
      await api.post(`/portal/circles/${activeId}/join`)
      await refreshCircles()
      await loadMessages(activeId)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  async function leaveCircle() {
    if (!activeId) return
    setBusy(true)
    setError('')
    try {
      await api.delete(`/portal/circles/${activeId}/join`)
      setMessages([])
      setTyping({})
      setOnlineCount(0)
      await refreshCircles()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  async function submit(event) {
    event.preventDefault()
    const body = draft.trim()
    if (!body || !activeId || busy) return
    setDraft('')

    // Prefer the live socket; fall back to the REST endpoint when offline.
    if (send({ type: 'message', body })) {
      return
    }
    try {
      const { data } = await api.post(`/portal/circles/${activeId}/messages`, { body })
      setMessages((current) =>
        current.some((row) => row.id === data.id) ? current : [...current, data],
      )
    } catch (err) {
      setError(getErrorMessage(err))
      setDraft(body)
    }
  }

  function handleDraftChange(event) {
    setDraft(event.target.value)
    if (!isMember) return
    const now = Date.now()
    if (now - lastTypingSentAt.current > 2000) {
      lastTypingSentAt.current = now
      send({ type: 'typing' })
    }
  }

  const typingHandles = Object.keys(typing)

  if (profileLoading) return <FullPageLoader label="Loading live circles…" />

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Healing Circles
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Live, pseudonymous peer support — talk with others who understand, in real
            time.
          </p>
        </div>
        <Badge tone="blue">
          <Globe2 className="h-3 w-3" />
          Anonymous · handle only
        </Badge>
      </div>

      {error ? <Alert tone="red">{error}</Alert> : null}

      {!optedIn ? (
        <Alert tone="amber">
          You are browsing as a guest. To join a circle and talk with others,{' '}
          <Link to="/portal/community" className="font-semibold underline">
            set up your community handle
          </Link>
          .
        </Alert>
      ) : null}

      <Card className="overflow-hidden">
        <div className="grid h-[calc(100vh-16rem)] min-h-[30rem] grid-cols-1 lg:grid-cols-[320px_1fr]">
          {/* Circle browser */}
          <div
            className={`min-h-0 flex-col border-r border-slate-100 ${
              activeId ? 'hidden lg:flex' : 'flex'
            }`}
          >
            <div className="flex items-center gap-2 border-b border-slate-100 px-4 py-3">
              <HeartHandshake className="h-4 w-4 text-brand-600" />
              <h2 className="text-sm font-semibold text-slate-800">Live circles</h2>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto">
              {listLoading ? (
                <div className="flex justify-center py-10">
                  <Spinner className="h-5 w-5 text-brand-600" />
                </div>
              ) : circles.length === 0 ? (
                <EmptyState
                  icon={HeartHandshake}
                  title="No circles yet"
                  description="Live healing circles will appear here once they are created."
                />
              ) : (
                circles.map((circle) => (
                  <CircleRow
                    key={circle.id}
                    circle={circle}
                    active={circle.id === activeId}
                    onSelect={selectCircle}
                  />
                ))
              )}
            </div>
          </div>

          {/* Live room */}
          <div className={`min-h-0 flex-col ${activeId ? 'flex' : 'hidden lg:flex'}`}>
            {!activeCircle ? (
              <div className="flex h-full items-center justify-center">
                <EmptyState
                  icon={Radio}
                  title="Choose a circle"
                  description="Pick a room on the left to join the conversation."
                />
              </div>
            ) : (
              <>
                <div className="flex items-center gap-3 border-b border-slate-100 px-4 py-3">
                  <button
                    type="button"
                    onClick={() => setActiveId(null)}
                    className="rounded-lg p-1 text-slate-500 transition hover:bg-slate-100 lg:hidden"
                    aria-label="Back to circles"
                  >
                    <ArrowLeft className="h-4 w-4" />
                  </button>
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                    {(() => {
                      const Icon = CIRCLE_ICONS[activeCircle.icon] ?? FALLBACK_CIRCLE_ICON
                      return <Icon className="h-4 w-4" />
                    })()}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-slate-800">
                      {activeCircle.name}
                    </p>
                    <p className="truncate text-xs text-slate-500">
                      {isMember
                        ? `${onlineCount} member${onlineCount === 1 ? '' : 's'} here now`
                        : activeCircle.description || 'Peer support room'}
                    </p>
                  </div>
                  {isMember ? <ConnectionBadge status={socketStatus} /> : null}
                  {isMember ? (
                    <button
                      type="button"
                      onClick={leaveCircle}
                      disabled={busy}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-500 transition hover:border-slate-300 hover:text-slate-700 disabled:opacity-60"
                      title="Leave this circle"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      Leave
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={joinCircle}
                      disabled={busy || !optedIn}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300"
                    >
                      {busy ? <Spinner className="h-3.5 w-3.5" /> : null}
                      Join circle
                    </button>
                  )}
                </div>

                {!isMember ? (
                  <div className="flex min-h-0 flex-1 items-center justify-center">
                    <EmptyState
                      icon={HeartHandshake}
                      title="Join to take part"
                      description={
                        optedIn
                          ? 'Members can read the room and talk with everyone here. Join to see the conversation.'
                          : 'Set up your community handle first, then join the room.'
                      }
                      action={
                        optedIn ? (
                          <button
                            type="button"
                            onClick={joinCircle}
                            disabled={busy}
                            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-3.5 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
                          >
                            {busy ? <Spinner className="h-4 w-4" /> : null}
                            Join {activeCircle.name}
                          </button>
                        ) : (
                          <Link
                            to="/portal/community"
                            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-3.5 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-brand-700"
                          >
                            Set up my handle
                          </Link>
                        )
                      }
                    />
                  </div>
                ) : (
                  <>
                    <div
                      ref={scrollRef}
                      className="min-h-0 flex-1 space-y-4 overflow-y-auto bg-slate-50/70 px-4 py-5 sm:px-6"
                    >
                      {threadLoading ? (
                        <div className="flex justify-center py-10">
                          <Spinner className="h-5 w-5 text-brand-600" />
                        </div>
                      ) : messages.length === 0 ? (
                        <p className="py-12 text-center text-sm text-slate-400">
                          No messages yet. Be the first to say hello.
                        </p>
                      ) : (
                        messages.map((message) => (
                          <MessageBubble key={message.id} message={message} />
                        ))
                      )}
                    </div>

                    {/* Typing indicator + composer */}
                    <div className="border-t border-slate-100 bg-white px-3 py-2 sm:px-4">
                      <p className="h-4 px-1 text-[11px] italic text-slate-400">
                        {typingLabel(typingHandles)}
                      </p>
                      <form onSubmit={submit} className="flex items-end gap-2 pb-1">
                        <textarea
                          value={draft}
                          onChange={handleDraftChange}
                          onKeyDown={(event) => {
                            if (event.key === 'Enter' && !event.shiftKey) {
                              event.preventDefault()
                              submit(event)
                            }
                          }}
                          rows={1}
                          maxLength={2000}
                          placeholder="Share something with the circle…  (Enter to send)"
                          className="max-h-32 min-h-[2.5rem] flex-1 resize-none rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 placeholder:text-slate-400 shadow-sm transition focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
                        />
                        <button
                          type="submit"
                          disabled={!draft.trim()}
                          className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-600 text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300"
                          aria-label="Send message"
                        >
                          <Send className="h-4 w-4" />
                        </button>
                      </form>
                    </div>
                  </>
                )}
              </>
            )}
          </div>
        </div>
      </Card>

      <p className="text-center text-[11px] text-slate-400">
        Peer support is for encouragement and shared experience — not medical advice.
        For urgent symptoms, contact your care team.
      </p>
    </div>
  )
}
