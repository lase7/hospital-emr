import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  ArrowLeft,
  Ban,
  BellOff,
  HeartHandshake,
  MessageSquarePlus,
  MessagesSquare,
  Search,
  ShieldCheck,
  Stethoscope,
  X,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import ChatThread, { Avatar } from '../components/ChatThread'
import { Alert, Badge, Card, EmptyState, FullPageLoader, Spinner } from '../components/ui'
import { formatMessagePreview } from '../lib/careStickers'
import { typingLabel as typingText } from '../lib/circles'
import { roleLabel } from '../lib/roles'
import useMessagesSocket from '../lib/useMessagesSocket'
import { announceMessagesRead } from '../lib/useUnreadMessages'

/** Relative-ish timestamp (e.g. "3h ago", "Jun 5"). */
function shortTime(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const diffMs = Date.now() - date.getTime()
  const mins = Math.floor(diffMs / 60000)
  if (mins < 1) return 'now'
  if (mins < 60) return `${mins}m`
  const hours = Math.floor(mins / 60)
  if (hours < 24) return `${hours}h`
  const days = Math.floor(hours / 24)
  if (days < 7) return `${days}d`
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

function ConversationRow({ conversation, active, onSelect }) {
  const { counterpart } = conversation
  const isPeer = conversation.conversation_type === 'peer_buddy'
  return (
    <button
      type="button"
      onClick={() => onSelect(conversation.id)}
      className={`flex w-full items-start gap-3 border-b border-slate-100 px-4 py-3 text-left transition ${
        active ? 'bg-brand-50/80' : 'hover:bg-slate-50'
      }`}
    >
      <Avatar
        label={counterpart?.display_name}
        color={isPeer ? counterpart?.avatar_color : 'brand'}
      />
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className="truncate text-sm font-semibold text-slate-800">
            {counterpart?.display_name ?? 'Conversation'}
          </span>
          <span className="shrink-0 text-[11px] text-slate-400">
            {shortTime(conversation.last_message_at)}
          </span>
        </div>
        <div className="mt-0.5 flex items-center gap-1.5">
          {isPeer ? (
            <Badge tone="blue" className="shrink-0">
              Peer
            </Badge>
          ) : (
            <Badge tone="brand" className="shrink-0">
              Care team
            </Badge>
          )}
          {conversation.is_muted ? (
            <BellOff className="h-3 w-3 shrink-0 text-slate-300" />
          ) : null}
        </div>
        <div className="mt-1 flex items-center justify-between gap-2">
          <span className="truncate text-xs text-slate-500">
            {formatMessagePreview(conversation.last_message_preview) ?? 'No messages yet'}
          </span>
          {conversation.unread_count > 0 && !conversation.is_muted ? (
            <span className="flex h-5 min-w-5 shrink-0 items-center justify-center rounded-full bg-brand-600 px-1.5 text-[11px] font-semibold text-white">
              {conversation.unread_count > 9 ? '9+' : conversation.unread_count}
            </span>
          ) : null}
        </div>
      </div>
    </button>
  )
}

function NewChatModal({ onClose, onStarted }) {
  const [tab, setTab] = useState('care_team')
  const [staff, setStaff] = useState([])
  const [peers, setPeers] = useState([])
  const [loading, setLoading] = useState(true)
  const [startingId, setStartingId] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const [staffRes, peerRes] = await Promise.all([
          api.get('/portal/messages/staff'),
          api.get('/portal/messages/community'),
        ])
        if (!active) return
        setStaff(staffRes.data)
        setPeers(peerRes.data)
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

  async function start(payload) {
    setError('')
    setStartingId(payload.staff_user_id ?? payload.peer_handle)
    try {
      const { data } = await api.post('/portal/messages/conversations', payload)
      onStarted(data)
    } catch (err) {
      setError(getErrorMessage(err))
      setStartingId(null)
    }
  }

  const tabs = [
    { key: 'care_team', label: 'Care team', icon: Stethoscope },
    { key: 'peer_buddy', label: 'Peer buddies', icon: HeartHandshake },
  ]

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 px-4 backdrop-blur-sm"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div className="animate-scale-in flex max-h-[80vh] w-full max-w-md flex-col overflow-hidden rounded-2xl bg-white shadow-2xl ring-1 ring-slate-900/5">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <h2 className="text-sm font-semibold text-slate-800">New conversation</h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-600"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex gap-1 border-b border-slate-100 px-3 pt-3">
          {tabs.map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={`inline-flex items-center gap-1.5 rounded-t-lg px-3 py-2 text-xs font-medium transition ${
                tab === key
                  ? 'border-b-2 border-brand-600 text-brand-700'
                  : 'border-b-2 border-transparent text-slate-500 hover:text-slate-700'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>

        {error ? (
          <div className="px-5 pt-4">
            <Alert tone="red">{error}</Alert>
          </div>
        ) : null}

        <div className="min-h-0 flex-1 overflow-y-auto py-2">
          {loading ? (
            <div className="flex justify-center py-10">
              <Spinner className="h-5 w-5 text-brand-600" />
            </div>
          ) : tab === 'care_team' ? (
            staff.length === 0 ? (
              <EmptyState
                icon={Stethoscope}
                title="No staff available"
                description="There are no care-team members to message right now."
              />
            ) : (
              staff.map((member) => (
                <button
                  key={member.id}
                  type="button"
                  disabled={startingId != null}
                  onClick={() =>
                    start({ conversation_type: 'care_team', staff_user_id: member.id })
                  }
                  className="flex w-full items-center gap-3 px-5 py-2.5 text-left transition hover:bg-slate-50 disabled:opacity-60"
                >
                  <Avatar label={member.full_name} color="brand" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-slate-800">
                      {member.full_name}
                    </p>
                    <p className="text-xs text-slate-500">{roleLabel(member.role)}</p>
                  </div>
                  {startingId === member.id ? <Spinner className="h-4 w-4" /> : null}
                </button>
              ))
            )
          ) : peers.length === 0 ? (
            <EmptyState
              icon={HeartHandshake}
              title="No peer buddies yet"
              description="No opted-in community members are available to chat with yet."
            />
          ) : (
            peers.map((peer) => (
              <button
                key={peer.display_handle}
                type="button"
                disabled={startingId != null}
                onClick={() =>
                  start({
                    conversation_type: 'peer_buddy',
                    peer_handle: peer.display_handle,
                  })
                }
                className="flex w-full items-center gap-3 px-5 py-2.5 text-left transition hover:bg-slate-50 disabled:opacity-60"
              >
                <Avatar label={peer.display_handle} color={peer.avatar_color} />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-800">
                    {peer.display_handle}
                  </p>
                  <p className="text-xs text-slate-500">Community peer</p>
                </div>
                {startingId === peer.display_handle ? (
                  <Spinner className="h-4 w-4" />
                ) : null}
              </button>
            ))
          )}
        </div>

        <p className="border-t border-slate-100 bg-slate-50 px-5 py-2.5 text-[11px] text-slate-400">
          Peer-buddy chats are pseudonymous — you only share your community handle.
        </p>
      </div>
    </div>
  )
}

/**
 * The "Blocked peers" manager (Stage 5).
 *
 * Blocking a peer is pseudonymous and admittedly a safety *net*: it hides them
 * from the contact picker and stops either side opening or continuing a
 * peer-buddy chat. This modal is where a patient reviews and lifts blocks.
 */
function BlockedPeersModal({ blocks, onClose, onUnblock }) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 px-4 backdrop-blur-sm"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div className="animate-scale-in flex max-h-[80vh] w-full max-w-md flex-col overflow-hidden rounded-2xl bg-white shadow-2xl ring-1 ring-slate-900/5">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-brand-600" />
            <h2 className="text-sm font-semibold text-slate-800">Blocked peers</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-600"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto py-2">
          {blocks.length === 0 ? (
            <EmptyState
              icon={ShieldCheck}
              title="No blocked peers"
              description="If a peer makes you feel unsafe, you can block them from any peer chat."
            />
          ) : (
            blocks.map((block) => (
              <div
                key={block.id}
                className="flex items-center gap-3 px-5 py-3"
              >
                <Avatar label={block.display_handle} color={block.avatar_color} />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-800">
                    {block.display_handle}
                  </p>
                  {block.reason ? (
                    <p className="truncate text-xs text-slate-500">{block.reason}</p>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={() => onUnblock(block.display_handle)}
                  className="shrink-0 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
                >
                  Unblock
                </button>
              </div>
            ))
          )}
        </div>

        <p className="border-t border-slate-100 bg-slate-50 px-5 py-2.5 text-[11px] text-slate-400">
          Blocks are mutual while they stand — you will not see or hear from each
          other in peer chats. Your care team is never affected.
        </p>
      </div>
    </div>
  )
}

export default function PortalMessages() {
  const [conversations, setConversations] = useState([])
  const [listLoading, setListLoading] = useState(true)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [listFilter, setListFilter] = useState('all')

  const [activeId, setActiveId] = useState(null)
  const [thread, setThread] = useState(null)
  const [threadLoading, setThreadLoading] = useState(false)
  const [muted, setMuted] = useState(false)

  const [newChatOpen, setNewChatOpen] = useState(false)

  // Stage 5: peer blocking + the live inbox socket.
  const [blocks, setBlocks] = useState([])
  const [blocksOpen, setBlocksOpen] = useState(false)
  const [typing, setTyping] = useState({})
  const activeIdRef = useRef(null)
  const lastTypingRef = useRef(0)

  const loadConversations = useCallback(async () => {
    try {
      const { data } = await api.get('/portal/messages/conversations')
      setConversations(data)
      return data
    } catch (err) {
      setError(getErrorMessage(err))
      return []
    } finally {
      setListLoading(false)
    }
  }, [])

  const openConversation = useCallback(async (id) => {
    setActiveId(id)
    setThreadLoading(true)
    try {
      const { data } = await api.get(`/portal/messages/conversations/${id}`)
      setThread(data)
      setMuted(Boolean(data.is_muted))
      // Reading clears the unread badge locally.
      setConversations((rows) =>
        rows.map((row) => (row.id === id ? { ...row, unread_count: 0 } : row)),
      )
      // ...and tells the global sidebar badge to re-sync straight away.
      announceMessagesRead()
    } catch (err) {
      setError(getErrorMessage(err))
      setThread(null)
    } finally {
      setThreadLoading(false)
    }
  }, [])

  useEffect(() => {
    loadConversations()
  }, [loadConversations])

  // Keep the socket handler pointed at the conversation currently on screen.
  useEffect(() => {
    activeIdRef.current = activeId
  }, [activeId])

  const loadBlocks = useCallback(async () => {
    try {
      const { data } = await api.get('/portal/messages/blocks')
      setBlocks(data)
      return data
    } catch {
      return []
    }
  }, [])

  useEffect(() => {
    loadBlocks()
  }, [loadBlocks])

  // Lower-cased handles currently blocked, for quick membership checks.
  const blockedHandles = useMemo(
    () => new Set(blocks.map((block) => (block.display_handle ?? '').toLowerCase())),
    [blocks],
  )

  // One socket serves the whole inbox: new messages for *any* of the caller's
  // conversations arrive here, whether they were sent over REST or the socket.
  const handleSocketEvent = useCallback(
    (event) => {
      const threadId = event?.thread_id ?? event?.conversation_id
      if (event.type === 'new_message' || event.type === 'message') {
        const incoming = event.message
        if (!incoming) return
        if (threadId === activeIdRef.current) {
          setThread((current) => {
            if (!current || current.id !== threadId) return current
            if (current.messages.some((m) => m.id === incoming.id)) return current
            return { ...current, messages: [...current.messages, incoming] }
          })
          // The thread is open, so mark the new message read server-side too.
          // That also fans `messages_read` out to every other tab/device.
          if (!incoming.is_mine) {
            api.get(`/portal/messages/conversations/${threadId}`).catch(() => {})
          }
        }
        // Refresh inbox ordering / previews / unread badges.
        loadConversations()
      } else if (event.type === 'messages_read') {
        // A thread was read (here or in another tab) — clear its badge.
        setConversations((rows) =>
          rows.map((row) => (row.id === threadId ? { ...row, unread_count: 0 } : row)),
        )
      } else if (event.type === 'typing') {
        if (threadId !== activeIdRef.current) return
        const who = event.sender_handle || event.sender_name
        if (!who) return
        setTyping((current) => ({ ...current, [threadId]: who }))
        window.setTimeout(() => {
          setTyping((current) => {
            if (current[threadId] !== who) return current
            const next = { ...current }
            delete next[threadId]
            return next
          })
        }, 4000)
      }
    },
    [loadConversations],
  )

  const { status: socketStatus, notifyTyping } = useMessagesSocket({
    onEvent: handleSocketEvent,
  })

  async function handleSend(body) {
    if (!activeId) return
    try {
      const { data } = await api.post(
        `/portal/messages/conversations/${activeId}/messages`,
        { body },
      )
      setThread((current) => {
        if (!current) return current
        // The socket echo may already have appended it — never double up.
        if (current.messages.some((message) => message.id === data.id)) return current
        return { ...current, messages: [...current.messages, data] }
      })
      // Refresh inbox ordering / previews.
      loadConversations()
    } catch (err) {
      setError(getErrorMessage(err))
      throw err
    }
  }

  /** Throttled "typing" signal, relayed to the counterpart over the socket. */
  function handleTyping() {
    if (!activeId) return
    const now = Date.now()
    if (now - lastTypingRef.current < 2000) return
    lastTypingRef.current = now
    notifyTyping(activeId)
  }

  /** Block / unblock a peer by handle (mutual while the block stands). */
  async function toggleBlock(handle) {
    if (!handle) return
    try {
      if (blockedHandles.has(handle.toLowerCase())) {
        await api.delete(`/portal/messages/blocks/${encodeURIComponent(handle)}`)
      } else {
        await api.post('/portal/messages/blocks', { handle })
      }
      await loadBlocks()
      await loadConversations()
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  async function toggleMute() {
    try {
      const { data } = await api.patch(`/portal/messages/conversations/${activeId}/mute`)
      setMuted(Boolean(data.is_muted))
      setConversations((rows) =>
        rows.map((row) => (row.id === activeId ? { ...row, is_muted: data.is_muted } : row)),
      )
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  async function handleStarted(conversation) {
    setNewChatOpen(false)
    await loadConversations()
    openConversation(conversation.id)
  }

  const filtered = useMemo(() => {
    let rows = conversations
    if (listFilter === 'care_team') {
      rows = rows.filter((conversation) => conversation.conversation_type === 'care_team')
    } else if (listFilter === 'peer_buddy') {
      rows = rows.filter((conversation) => conversation.conversation_type === 'peer_buddy')
    }
    const term = query.trim().toLowerCase()
    if (term) {
      rows = rows.filter((conversation) =>
        (conversation.counterpart?.display_name ?? '').toLowerCase().includes(term),
      )
    }
    return rows
  }, [conversations, query, listFilter])

  const counterpart = thread?.counterpart
  const isPeerThread = thread?.conversation_type === 'peer_buddy'

  const activeBlocked = Boolean(
    isPeerThread &&
      counterpart?.handle &&
      blockedHandles.has(counterpart.handle.toLowerCase()),
  )
  const typingWho = activeId ? typing[activeId] : null
  const activeTypingLabel = typingWho ? typingText([typingWho]) : ''

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Messages</h1>
          <p className="mt-1 text-sm text-slate-500">
            Chat privately with your care team, or connect with a peer buddy.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {socketStatus === 'online' ? (
            <span className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-600">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              Live
            </span>
          ) : null}
          <button
            type="button"
            onClick={() => setBlocksOpen(true)}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-600 shadow-sm transition hover:border-slate-300 hover:bg-slate-50"
          >
            <ShieldCheck className="h-4 w-4" />
            Blocked
            {blocks.length > 0 ? (
              <span className="rounded-full bg-slate-200 px-1.5 text-[11px] font-semibold text-slate-600">
                {blocks.length}
              </span>
            ) : null}
          </button>
          <button
            type="button"
            onClick={() => setNewChatOpen(true)}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-3.5 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-brand-700"
          >
            <MessageSquarePlus className="h-4 w-4" />
            New chat
          </button>
        </div>
      </div>

      {error ? <Alert tone="red">{error}</Alert> : null}

      <Card className="overflow-hidden">
        <div className="grid h-[calc(100vh-15rem)] min-h-[30rem] grid-cols-1 lg:grid-cols-[320px_1fr]">
          {/* Conversation list */}
          <div
            className={`min-h-0 flex-col border-r border-slate-100 ${
              activeId ? 'hidden lg:flex' : 'flex'
            }`}
          >
            <div className="flex gap-1 border-b border-slate-100 px-3 pt-3">
              {[
                { key: 'all', label: 'All' },
                { key: 'care_team', label: 'Care team' },
                { key: 'peer_buddy', label: 'Peers' },
              ].map(({ key, label }) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setListFilter(key)}
                  className={`rounded-t-lg px-3 py-1.5 text-xs font-medium transition ${
                    listFilter === key
                      ? 'border-b-2 border-brand-600 text-brand-700'
                      : 'border-b-2 border-transparent text-slate-500 hover:text-slate-700'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-2 border-b border-slate-100 px-4 py-3">
              <Search className="h-4 w-4 text-slate-400" />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search conversations…"
                className="min-w-0 flex-1 border-0 bg-transparent text-sm text-slate-800 placeholder:text-slate-400 focus:outline-none"
              />
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto">
              {listLoading ? (
                <div className="flex justify-center py-10">
                  <Spinner className="h-5 w-5 text-brand-600" />
                </div>
              ) : filtered.length === 0 ? (
                <EmptyState
                  icon={MessagesSquare}
                  title={query ? 'No matches' : 'No conversations yet'}
                  description={
                    query
                      ? 'Try a different name.'
                      : 'Start a chat with your care team or a peer buddy.'
                  }
                />
              ) : (
                filtered.map((conversation) => (
                  <ConversationRow
                    key={conversation.id}
                    conversation={conversation}
                    active={conversation.id === activeId}
                    onSelect={openConversation}
                  />
                ))
              )}
            </div>
          </div>

          {/* Thread */}
          <div className={`min-h-0 flex-col ${activeId ? 'flex' : 'hidden lg:flex'}`}>
            {!activeId ? (
              <div className="flex h-full items-center justify-center">
                <EmptyState
                  icon={MessagesSquare}
                  title="Select a conversation"
                  description="Choose a chat on the left, or start a new one."
                />
              </div>
            ) : threadLoading ? (
              <FullPageLoader label="Loading messages…" />
            ) : (
              <>
                <div className="flex items-center gap-3 border-b border-slate-100 px-4 py-3">
                  <button
                    type="button"
                    onClick={() => setActiveId(null)}
                    className="rounded-lg p-1 text-slate-500 transition hover:bg-slate-100 lg:hidden"
                    aria-label="Back to conversations"
                  >
                    <ArrowLeft className="h-4 w-4" />
                  </button>
                  <Avatar
                    label={counterpart?.display_name}
                    color={isPeerThread ? counterpart?.avatar_color : 'brand'}
                  />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-slate-800">
                      {counterpart?.display_name ?? 'Conversation'}
                    </p>
                    <p className="truncate text-xs text-slate-500">
                      {isPeerThread
                        ? 'Community peer · pseudonymous'
                        : counterpart?.role
                          ? roleLabel(counterpart.role)
                          : 'Care team'}
                    </p>
                  </div>
                  {!isPeerThread ? (
                    <button
                      type="button"
                      onClick={toggleMute}
                      className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                        muted
                          ? 'border-amber-200 bg-amber-50 text-amber-700'
                          : 'border-slate-200 text-slate-500 hover:border-slate-300'
                      }`}
                      title={muted ? 'Unmute conversation' : 'Mute conversation'}
                    >
                      <BellOff className="h-3.5 w-3.5" />
                      {muted ? 'Muted' : 'Mute'}
                    </button>
                  ) : null}
                  {isPeerThread ? (
                    <>
                      <button
                        type="button"
                        onClick={() => toggleBlock(counterpart?.handle)}
                        className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                          activeBlocked
                            ? 'border-rose-200 bg-rose-50 text-rose-700'
                            : 'border-slate-200 text-slate-500 hover:border-slate-300'
                        }`}
                        title={activeBlocked ? 'Unblock this peer' : 'Block this peer'}
                      >
                        <Ban className="h-3.5 w-3.5" />
                        {activeBlocked ? 'Unblock' : 'Block'}
                      </button>
                      <Badge tone="blue">Peer buddy</Badge>
                    </>
                  ) : (
                    <Badge tone="brand">Care team</Badge>
                  )}
                </div>
                {activeBlocked ? (
                  <div className="border-b border-rose-100 bg-rose-50 px-4 py-2 text-xs text-rose-700">
                    You have blocked this peer. Messaging is paused both ways until
                    you unblock them.
                  </div>
                ) : null}
                <div className="min-h-0 flex-1">
                  <ChatThread
                    messages={thread?.messages ?? []}
                    type={thread?.conversation_type}
                    onSend={handleSend}
                    typingLabel={activeTypingLabel}
                    onTyping={handleTyping}
                  />
                </div>
              </>
            )}
          </div>
        </div>
      </Card>

      {newChatOpen ? (
        <NewChatModal
          onClose={() => setNewChatOpen(false)}
          onStarted={handleStarted}
        />
      ) : null}

      {blocksOpen ? (
        <BlockedPeersModal
          blocks={blocks}
          onClose={() => setBlocksOpen(false)}
          onUnblock={toggleBlock}
        />
      ) : null}
    </div>
  )
}
