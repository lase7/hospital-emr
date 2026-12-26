import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { ArrowLeft, Inbox, MessagesSquare, Search } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import ChatThread, { Avatar } from '../components/ChatThread'
import { Alert, Badge, Card, EmptyState, FullPageLoader, Phi, Spinner } from '../components/ui'
import { formatMessagePreview } from '../lib/careStickers'
import { typingLabel as typingText } from '../lib/circles'
import useMessagesSocket from '../lib/useMessagesSocket'
import { announceMessagesRead } from '../lib/useUnreadMessages'

/** Compact relative timestamp (e.g. "3h", "Jun 5"). */
function shortTime(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const mins = Math.floor((Date.now() - date.getTime()) / 60000)
  if (mins < 1) return 'now'
  if (mins < 60) return `${mins}m`
  const hours = Math.floor(mins / 60)
  if (hours < 24) return `${hours}h`
  const days = Math.floor(hours / 24)
  if (days < 7) return `${days}d`
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

function ConversationRow({ conversation, active, onSelect }) {
  return (
    <button
      type="button"
      onClick={() => onSelect(conversation.id)}
      className={`flex w-full items-start gap-3 border-b border-slate-100 px-4 py-3 text-left transition ${
        active ? 'bg-brand-50/80' : 'hover:bg-slate-50'
      }`}
    >
      <Avatar label={conversation.patient_name} color="brand" />
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className="truncate text-sm font-semibold text-slate-800">
            <Phi>{conversation.patient_name ?? 'Patient'}</Phi>
          </span>
          <span className="shrink-0 text-[11px] text-slate-400">
            {shortTime(conversation.last_message_at)}
          </span>
        </div>
        <p className="mt-0.5 font-mono text-[11px] text-slate-400">
          <Phi>{conversation.patient_mrn ?? '—'}</Phi>
        </p>
                        <div className="mt-1 flex items-center justify-between gap-2">
          <span className="truncate text-xs text-slate-500">
            {formatMessagePreview(conversation.last_message_preview) ?? 'No messages yet'}
          </span>
          {conversation.unread_count > 0 ? (
            <span className="flex h-5 min-w-5 shrink-0 items-center justify-center rounded-full bg-brand-600 px-1.5 text-[11px] font-semibold text-white">
              {conversation.unread_count > 9 ? '9+' : conversation.unread_count}
            </span>
          ) : null}
        </div>
      </div>
    </button>
  )
}

export default function StaffMessages() {
  const location = useLocation()
  // The triage rail's "Message Patient" shortcut navigates here with the
  // conversation it just opened/created so we can jump straight into the thread.
  const initialConversationId = location.state?.conversationId ?? null

  const [conversations, setConversations] = useState([])
  const [listLoading, setListLoading] = useState(true)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')

    const [activeId, setActiveId] = useState(null)
  const [thread, setThread] = useState(null)
  const [threadLoading, setThreadLoading] = useState(false)

  // Stage 5: the live inbox socket + typing indicator.
  const [typing, setTyping] = useState({})
  const activeIdRef = useRef(null)
  const lastTypingRef = useRef(0)


  const loadConversations = useCallback(async () => {
    try {
      const { data } = await api.get('/messages/conversations')
      setConversations(data)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setListLoading(false)
    }
  }, [])

  const openConversation = useCallback(async (id) => {
    setActiveId(id)
    setThreadLoading(true)
    try {
      const { data } = await api.get(`/messages/conversations/${id}`)
            setThread(data)
      setConversations((rows) =>
        rows.map((row) => (row.id === id ? { ...row, unread_count: 0 } : row)),
      )
      // Let the global sidebar badge re-sync as soon as the thread is read.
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

    // Auto-open the conversation handed to us by the triage rail shortcut.
  useEffect(() => {
    if (initialConversationId) {
      openConversation(initialConversationId)
    }
  }, [initialConversationId, openConversation])

  // Keep the socket handler pointed at the conversation currently on screen.
  useEffect(() => {
    activeIdRef.current = activeId
  }, [activeId])

  // The single live inbox socket: patient replies for *any* care-team thread
  // land here, whether they were sent over REST or the socket.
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
            api.get(`/messages/conversations/${threadId}`).catch(() => {})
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
        const who = event.sender_name || event.sender_handle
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
      const { data } = await api.post(`/messages/conversations/${activeId}/messages`, {
        body,
      })
      setThread((current) => {
        if (!current) return current
        // The socket echo may already have appended it — never double up.
        if (current.messages.some((message) => message.id === data.id)) return current
        return { ...current, messages: [...current.messages, data] }
      })
      loadConversations()
    } catch (err) {
      setError(getErrorMessage(err))
      throw err
    }
  }

  /** Throttled "typing" signal, relayed to the patient over the socket. */
  function handleTyping() {
    if (!activeId) return
    const now = Date.now()
    if (now - lastTypingRef.current < 2000) return
    lastTypingRef.current = now
    notifyTyping(activeId)
  }


  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase()
    if (!term) return conversations
    return conversations.filter((conversation) => {
      const name = (conversation.patient_name ?? '').toLowerCase()
      const mrn = (conversation.patient_mrn ?? '').toLowerCase()
      return name.includes(term) || mrn.includes(term)
    })
  }, [conversations, query])

  const totalUnread = conversations.reduce(
    (sum, conversation) => sum + (conversation.unread_count ?? 0),
    0,
  )
  const counterpart = thread?.counterpart
  const typingWho = activeId ? typing[activeId] : null
  const activeTypingLabel = typingWho ? typingText([typingWho]) : ''

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Patient Messages
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Care-team conversations with your patients.
          </p>
        </div>
                <div className="flex items-center gap-2">
          {socketStatus === 'online' ? (
            <span className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-600">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              Live
            </span>
          ) : null}
          {totalUnread > 0 ? (
            <Badge tone="brand">
              {totalUnread} unread message{totalUnread === 1 ? '' : 's'}
            </Badge>
          ) : null}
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
            <div className="flex items-center gap-2 border-b border-slate-100 px-4 py-3">
              <Search className="h-4 w-4 text-slate-400" />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search patients…"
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
                  icon={Inbox}
                  title={query ? 'No matches' : 'No patient messages'}
                  description={
                    query
                      ? 'Try a different name or MRN.'
                      : 'Patients will appear here when they message your care team.'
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
                  description="Choose a patient thread on the left to read and reply."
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
                  <Avatar label={counterpart?.display_name} color="brand" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-slate-800">
                      <Phi>{counterpart?.display_name ?? 'Patient'}</Phi>
                    </p>
                    <p className="truncate font-mono text-xs text-slate-500">
                      <Phi>{counterpart?.mrn ?? '—'}</Phi>
                    </p>
                  </div>
                  <Badge tone="brand">Care team</Badge>
                </div>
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
    </div>
  )
}
