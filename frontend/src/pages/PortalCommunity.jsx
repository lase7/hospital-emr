import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Activity,
  ChevronDown,
  Flag,
  HandHeart,
  HeartHandshake,
  HeartPulse,
  MessageCircle,
  PartyPopper,
  Send,
  Sparkles,
  Stethoscope,
  Sun,
  Trophy,
} from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import {
  Alert,
  Badge,
  Card,
  CardHeader,
  EmptyState,
  FormField,
  FullPageLoader,
  Spinner,
  inputClass,
} from '../components/ui'
import Modal from '../components/Modal'
import { formatDateTime } from '../lib/format'

/**
 * Patient Community Platform — pseudonymous peer support.
 *
 * Every payload here is handle-only: no real name, MRN or email is ever shown,
 * so Privacy Mode has nothing to redact on this page (community content is not
 * PHI). The API enforces the same contract server-side.
 */
const GUIDELINES =
  'Peer support is for encouragement and shared experience — not medical advice. For urgent symptoms, contact your care team.'

const AVATAR_COLORS = [
  { key: 'brand', label: 'Teal', dot: 'bg-brand-500' },
  { key: 'rose', label: 'Rose', dot: 'bg-rose-500' },
  { key: 'amber', label: 'Amber', dot: 'bg-amber-500' },
  { key: 'emerald', label: 'Emerald', dot: 'bg-emerald-500' },
  { key: 'sky', label: 'Sky', dot: 'bg-sky-500' },
  { key: 'violet', label: 'Violet', dot: 'bg-violet-500' },
  { key: 'teal', label: 'Ocean', dot: 'bg-teal-500' },
  { key: 'slate', label: 'Slate', dot: 'bg-slate-500' },
]

const AVATAR_DOT = Object.fromEntries(AVATAR_COLORS.map((color) => [color.key, color.dot]))

const REACTION_META = {
  strength: { label: 'Sending Strength', icon: HandHeart },
  praying: { label: 'Praying', icon: Sparkles },
  celebrating: { label: 'Celebrating', icon: PartyPopper },
}
const REACTION_ORDER = ['strength', 'praying', 'celebrating']

const LOUNGE_ICONS = { Activity, HeartPulse, Stethoscope, Sun }

function initialsFor(handle) {
  const cleaned = (handle || '').replace(/[^A-Za-z0-9]/g, '')
  return cleaned.slice(0, 2).toUpperCase() || '?'
}

function Avatar({ handle, color = 'brand', size = 'md' }) {
  const sizes = { sm: 'h-7 w-7 text-[10px]', md: 'h-10 w-10 text-xs' }
  return (
    <span
      className={`flex shrink-0 items-center justify-center rounded-full font-semibold text-white ${
        sizes[size] ?? sizes.md
      } ${AVATAR_DOT[color] ?? AVATAR_DOT.brand}`}
      aria-hidden="true"
    >
      {initialsFor(handle)}
    </span>
  )
}

function ReactionBar({ post, onReact }) {
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2">
      {REACTION_ORDER.map((key) => {
        const meta = REACTION_META[key]
        const Icon = meta.icon
        const active = post.my_reactions.includes(key)
        const count = post.reaction_counts?.[key] ?? 0
        return (
          <button
            key={key}
            type="button"
            onClick={() => onReact(post, key)}
            aria-pressed={active}
            title={meta.label}
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition ${
              active
                ? 'border-brand-300 bg-brand-50 text-brand-700'
                : 'border-slate-200 bg-white text-slate-500 hover:border-slate-300 hover:text-slate-700'
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">{meta.label}</span>
            {count > 0 ? (
              <span className="rounded-full bg-slate-100 px-1.5 text-[11px] font-semibold text-slate-600">
                {count}
              </span>
            ) : null}
          </button>
        )
      })}
    </div>
  )
}

function RepliesDrawer({
  post,
  expanded,
  replies,
  loading,
  draft,
  onDraftChange,
  onSubmit,
  sending,
}) {
  if (!expanded) return null
  return (
    <div className="mt-3 rounded-lg border border-slate-100 bg-slate-50/70 p-3">
      {loading ? (
        <p className="flex items-center gap-2 text-xs text-slate-400">
          <Spinner className="h-3.5 w-3.5" />
          Loading replies…
        </p>
      ) : replies.length === 0 ? (
        <p className="text-xs text-slate-400">
          No replies yet — be the first to offer encouragement.
        </p>
      ) : (
        <ul className="space-y-3">
          {replies.map((reply) => (
            <li key={reply.id} className="flex items-start gap-2.5">
              <Avatar handle={reply.author_handle} color={reply.author_avatar_color} size="sm" />
              <div className="min-w-0">
                <p className="text-xs">
                  <span className="font-semibold text-slate-700">{reply.author_handle}</span>
                  <span className="ml-1.5 text-slate-400">{formatDateTime(reply.created_at)}</span>
                </p>
                <p className="mt-0.5 whitespace-pre-line text-sm text-slate-600">{reply.body}</p>
              </div>
            </li>
          ))}
        </ul>
      )}

      <form onSubmit={(event) => onSubmit(event, post.id)} className="mt-3 flex items-center gap-2">
        <input
          value={draft}
          onChange={(event) => onDraftChange(post.id, event.target.value)}
          className={inputClass}
          placeholder="Write an encouraging reply…"
          maxLength={2000}
          aria-label="Write a reply"
        />
        <button
          type="submit"
          disabled={sending || !draft.trim()}
          className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-lg bg-brand-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {sending ? <Spinner className="h-3.5 w-3.5" /> : <Send className="h-3.5 w-3.5" />}
          <span className="hidden sm:inline">Reply</span>
        </button>
      </form>
    </div>
  )
}

function PostCard({
  post,
  onReact,
  onToggleReplies,
  expanded,
  replies,
  repliesLoading,
  replyDrafts,
  onReplyDraftChange,
  onReplySubmit,
  replySending,
  onReport,
  variant = 'lounge',
}) {
  const replyCount = post.reply_count ?? 0
  return (
    <article
      className={`rounded-xl border bg-white p-4 shadow-sm transition hover:shadow ${
        variant === 'hope' ? 'border-amber-200' : 'border-slate-200'
      }`}
    >
      <div className="flex items-start gap-3">
        <Avatar handle={post.author_handle} color={post.author_avatar_color} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="text-sm font-semibold text-slate-800">{post.author_handle}</span>
            <span className="text-[11px] text-slate-400">{formatDateTime(post.created_at)}</span>
            {post.is_reported ? (
              <Badge tone="amber">
                <Flag className="h-3 w-3" />
                Under review
              </Badge>
            ) : null}
          </div>

          {post.title ? (
            <h3 className="mt-1.5 text-sm font-semibold text-slate-800">{post.title}</h3>
          ) : null}
          <p className="mt-1 whitespace-pre-line text-sm leading-relaxed text-slate-600">
            {post.body}
          </p>

          <ReactionBar post={post} onReact={onReact} />

          <button
            type="button"
            onClick={() => onToggleReplies(post.id)}
            aria-expanded={expanded}
            className="mt-3 inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 transition hover:text-brand-700"
          >
            <MessageCircle className="h-3.5 w-3.5" />
            {replyCount > 0
              ? `${replyCount} ${replyCount === 1 ? 'reply' : 'replies'}`
              : 'Reply'}
            <ChevronDown
              className={`h-3.5 w-3.5 transition-transform ${expanded ? 'rotate-180' : ''}`}
            />
          </button>

          <RepliesDrawer
            post={post}
            expanded={expanded}
            replies={replies}
            loading={repliesLoading}
            draft={replyDrafts[post.id] ?? ''}
            onDraftChange={onReplyDraftChange}
            onSubmit={onReplySubmit}
            sending={replySending}
          />
        </div>

        <button
          type="button"
          onClick={() => onReport(post)}
          title="Report this post for review"
          aria-label="Report this post"
          className="rounded-lg p-1.5 text-slate-300 transition hover:bg-rose-50 hover:text-rose-500"
        >
          <Flag className="h-4 w-4" />
        </button>
      </div>
    </article>
  )
}

export default function PortalCommunity() {
  const [searchParams] = useSearchParams()
  const requestedLounge = searchParams.get('lounge')

  const [profile, setProfile] = useState(null)
  const [lounges, setLounges] = useState([])
  const [posts, setPosts] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const [tab, setTab] = useState('lounges')
  const [activeLoungeId, setActiveLoungeId] = useState(null)

  // Onboarding (opt-in) form.
  const [handle, setHandle] = useState('')
  const [avatarColor, setAvatarColor] = useState('brand')
  const [bio, setBio] = useState('')
  const [agreed, setAgreed] = useState(false)
  const [joining, setJoining] = useState(false)
  const [joinError, setJoinError] = useState('')

  // Composer.
  const [composerTitle, setComposerTitle] = useState('')
  const [composerBody, setComposerBody] = useState('')
  const [posting, setPosting] = useState(false)
  const [formError, setFormError] = useState('')

  // Replies.
  const [expandedIds, setExpandedIds] = useState([])
  const [repliesByPost, setRepliesByPost] = useState({})
  const [loadingReplies, setLoadingReplies] = useState({})
  const [replyDrafts, setReplyDrafts] = useState({})
  const [sendingReply, setSendingReply] = useState({})

  // Reporting.
  const [reportTarget, setReportTarget] = useState(null)
  const [reportReason, setReportReason] = useState('')
  const [reporting, setReporting] = useState(false)
  const [reportError, setReportError] = useState('')

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const [profileRes, loungeRes, postRes] = await Promise.all([
          api.get('/portal/community/profile'),
          api.get('/portal/community/lounges'),
          api.get('/portal/community/posts'),
        ])
        if (!active) return
        setProfile(profileRes.data)
        setLounges(loungeRes.data)
        setPosts(postRes.data)
        setActiveLoungeId((current) => {
          if (current != null) return current
          // A ?lounge=<slug> deep link (e.g. from the mood check-in widget)
          // preselects the suggested room.
          if (requestedLounge) {
            const match = loungeRes.data.find((lounge) => lounge.slug === requestedLounge)
            if (match) return match.id
          }
          return loungeRes.data[0]?.id ?? null
        })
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
  }, [requestedLounge])

  const loungePosts = useMemo(
    () => posts.filter((post) => post.post_type === 'lounge' && post.lounge_id === activeLoungeId),
    [posts, activeLoungeId],
  )
  const milestones = useMemo(
    () => posts.filter((post) => post.post_type === 'hope_milestone'),
    [posts],
  )
  const activeLounge = lounges.find((lounge) => lounge.id === activeLoungeId) ?? null

  function patchPost(postId, updates) {
    setPosts((current) =>
      current.map((post) => (post.id === postId ? { ...post, ...updates } : post)),
    )
  }

  // ------------------------------------------------------------------ #
  // Onboarding
  // ------------------------------------------------------------------ #
  async function handleJoin(event) {
    event.preventDefault()
    if (handle.trim().length < 2) {
      setJoinError('Please choose a handle with at least 2 characters.')
      return
    }
    if (!agreed) {
      setJoinError('Please accept the community guidelines to join.')
      return
    }
    setJoining(true)
    setJoinError('')
    try {
      const { data } = await api.put('/portal/community/profile', {
        display_handle: handle.trim(),
        avatar_color: avatarColor,
        bio: bio.trim() || null,
        opted_in: true,
        accepted_guidelines: true,
      })
      setProfile(data)
      setNotice(`Welcome to the community, ${data.display_handle}.`)
    } catch (err) {
      setJoinError(getErrorMessage(err))
    } finally {
      setJoining(false)
    }
  }

  // ------------------------------------------------------------------ #
  // Posts
  // ------------------------------------------------------------------ #
  async function handleCreatePost(event) {
    event.preventDefault()
    if (!composerBody.trim()) {
      setFormError('Please write a short message first.')
      return
    }
    if (tab === 'lounges' && activeLoungeId == null) {
      setFormError('Choose a lounge to post in.')
      return
    }
    setPosting(true)
    setFormError('')
    setNotice('')
    try {
      const payload =
        tab === 'hope'
          ? {
              post_type: 'hope_milestone',
              title: composerTitle.trim() || null,
              body: composerBody.trim(),
            }
          : {
              post_type: 'lounge',
              lounge_id: activeLoungeId,
              title: composerTitle.trim() || null,
              body: composerBody.trim(),
            }
      const { data } = await api.post('/portal/community/posts', payload)
      setPosts((current) => [data, ...current])
      setComposerTitle('')
      setComposerBody('')
      setNotice(tab === 'hope' ? 'Your win is on the Hope Wall.' : 'Your post is live.')
    } catch (err) {
      setFormError(getErrorMessage(err))
    } finally {
      setPosting(false)
    }
  }

  async function handleReact(post, reactionType) {
    try {
      const { data } = await api.post(`/portal/community/posts/${post.id}/reactions`, {
        reaction_type: reactionType,
      })
      patchPost(post.id, {
        reaction_counts: data.reaction_counts,
        my_reactions: data.my_reactions,
      })
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  // ------------------------------------------------------------------ #
  // Replies
  // ------------------------------------------------------------------ #
  function toggleReplies(postId) {
    setExpandedIds((current) =>
      current.includes(postId)
        ? current.filter((id) => id !== postId)
        : [...current, postId],
    )
    if (!repliesByPost[postId]) loadReplies(postId)
  }

  async function loadReplies(postId) {
    setLoadingReplies((current) => ({ ...current, [postId]: true }))
    try {
      const { data } = await api.get(`/portal/community/posts/${postId}/replies`)
      setRepliesByPost((current) => ({ ...current, [postId]: data }))
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoadingReplies((current) => ({ ...current, [postId]: false }))
    }
  }

  function handleReplyDraftChange(postId, value) {
    setReplyDrafts((current) => ({ ...current, [postId]: value }))
  }

  async function handleReplySubmit(event, postId) {
    event.preventDefault()
    const text = (replyDrafts[postId] ?? '').trim()
    if (!text) return
    setSendingReply((current) => ({ ...current, [postId]: true }))
    try {
      const { data } = await api.post(`/portal/community/posts/${postId}/replies`, {
        body: text,
      })
      setRepliesByPost((current) => ({
        ...current,
        [postId]: [...(current[postId] ?? []), data],
      }))
      setReplyDrafts((current) => ({ ...current, [postId]: '' }))
      setPosts((current) =>
        current.map((post) =>
          post.id === postId ? { ...post, reply_count: (post.reply_count ?? 0) + 1 } : post,
        ),
      )
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSendingReply((current) => ({ ...current, [postId]: false }))
    }
  }

  // ------------------------------------------------------------------ #
  // Reporting
  // ------------------------------------------------------------------ #
  function openReport(post) {
    setReportTarget(post)
    setReportReason('')
    setReportError('')
  }

  async function handleReport(event) {
    event.preventDefault()
    if (!reportReason.trim()) {
      setReportError('Please add a short reason.')
      return
    }
    setReporting(true)
    setReportError('')
    try {
      await api.post(`/portal/community/posts/${reportTarget.id}/report`, {
        reason: reportReason.trim(),
      })
      patchPost(reportTarget.id, { is_reported: true })
      setReportTarget(null)
      setNotice('Thank you — a member of our care team will review this post.')
    } catch (err) {
      setReportError(getErrorMessage(err))
    } finally {
      setReporting(false)
    }
  }

  if (loading) return <FullPageLoader label="Loading the community…" />

  if (error && !profile) return <Alert tone="red">{error}</Alert>

  const needsOnboarding = !profile?.opted_in

  const sharedPostProps = {
    onReact: handleReact,
    onToggleReplies: toggleReplies,
    replyDrafts,
    onReplyDraftChange: handleReplyDraftChange,
    onReplySubmit: handleReplySubmit,
    onReport: openReport,
  }

  return (
    <div className="animate-fade-in space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">Community</h1>
        <p className="mt-1 text-sm text-slate-500">
          A kinder place to share, encourage and celebrate — under a handle you choose,
          never your real name.
        </p>
      </div>

      {error ? <Alert tone="red">{error}</Alert> : null}
      {notice ? <Alert tone="green">{notice}</Alert> : null}

      {needsOnboarding ? (
        <div className="mx-auto max-w-2xl">
          <Card>
            <CardHeader
              icon={HeartHandshake}
              title="Join the community"
              subtitle="Pseudonymous peer support — your identity stays private"
            />
            <form onSubmit={handleJoin} className="space-y-4 px-5 py-5">
              {joinError ? <Alert tone="red">{joinError}</Alert> : null}
              <Alert tone="blue">{GUIDELINES}</Alert>

              <FormField
                label="Choose a display handle"
                htmlFor="community-handle"
                required
                hint="The only name other members will ever see. Your real name, MRN and email stay private."
              >
                <input
                  id="community-handle"
                  className={inputClass}
                  value={handle}
                  maxLength={32}
                  onChange={(event) => setHandle(event.target.value)}
                  placeholder="e.g. QuietRiver"
                />
              </FormField>

              <div>
                <p className="text-xs font-medium text-slate-600">Pick an avatar colour</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {AVATAR_COLORS.map((color) => (
                    <button
                      key={color.key}
                      type="button"
                      onClick={() => setAvatarColor(color.key)}
                      aria-label={color.label}
                      aria-pressed={avatarColor === color.key}
                      className={`h-8 w-8 rounded-full ${color.dot} transition ${
                        avatarColor === color.key
                          ? 'ring-2 ring-slate-400 ring-offset-2'
                          : 'opacity-80 hover:opacity-100'
                      }`}
                    />
                  ))}
                </div>
              </div>

              <FormField
                label="Short bio (optional)"
                htmlFor="community-bio"
                hint="One sentence to introduce yourself."
              >
                <input
                  id="community-bio"
                  className={inputClass}
                  value={bio}
                  maxLength={280}
                  onChange={(event) => setBio(event.target.value)}
                  placeholder="Taking it one day at a time."
                />
              </FormField>

              <label className="flex items-start gap-2.5">
                <input
                  type="checkbox"
                  checked={agreed}
                  onChange={(event) => setAgreed(event.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                />
                <span className="text-xs text-slate-600">
                  I understand and accept the community guidelines.
                </span>
              </label>

              <button
                type="submit"
                disabled={joining}
                className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {joining ? <Spinner className="h-4 w-4" /> : <HeartHandshake className="h-4 w-4" />}
                {joining ? 'Joining…' : 'Join the community'}
              </button>
            </form>
          </Card>
        </div>
      ) : (
        <>
          {/* Tab switch */}
          <div className="inline-flex rounded-lg border border-slate-200 bg-white p-1 shadow-sm">
            <button
              type="button"
              onClick={() => setTab('lounges')}
              className={`inline-flex items-center gap-2 rounded-md px-3.5 py-1.5 text-sm font-medium transition ${
                tab === 'lounges' ? 'bg-brand-600 text-white shadow-sm' : 'text-slate-500 hover:text-slate-700'
              }`}
            >
              <MessageCircle className="h-4 w-4" />
              Support Lounges
            </button>
            <button
              type="button"
              onClick={() => setTab('hope')}
              className={`inline-flex items-center gap-2 rounded-md px-3.5 py-1.5 text-sm font-medium transition ${
                tab === 'hope' ? 'bg-brand-600 text-white shadow-sm' : 'text-slate-500 hover:text-slate-700'
              }`}
            >
              <Trophy className="h-4 w-4" />
              The Hope Wall
            </button>
          </div>

          {tab === 'lounges' ? (
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-4">
              {/* Lounge selector */}
              <aside className="lg:col-span-1">
                <Card className="overflow-hidden">
                  <CardHeader icon={HeartHandshake} title="Lounges" subtitle="Pick a room" />
                  <ul className="p-2">
                    {lounges.map((lounge) => {
                      const Icon = LOUNGE_ICONS[lounge.icon] ?? HeartHandshake
                      const active = lounge.id === activeLoungeId
                      return (
                        <li key={lounge.id}>
                          <button
                            type="button"
                            onClick={() => setActiveLoungeId(lounge.id)}
                            className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2.5 text-left text-sm transition ${
                              active
                                ? 'bg-brand-50 text-brand-700 ring-1 ring-brand-200'
                                : 'text-slate-600 hover:bg-slate-50'
                            }`}
                          >
                            <Icon className="h-4 w-4 shrink-0" />
                            <span className="min-w-0 flex-1 truncate font-medium">{lounge.name}</span>
                            <span className="text-[11px] text-slate-400">{lounge.post_count}</span>
                          </button>
                        </li>
                      )
                    })}
                  </ul>
                </Card>
              </aside>

              {/* Lounge feed */}
              <div className="space-y-5 lg:col-span-3">
                {activeLounge ? (
                  <div className="rounded-xl border border-slate-200 bg-white px-5 py-4 shadow-sm">
                    <h2 className="text-sm font-semibold text-slate-800">{activeLounge.name}</h2>
                    <p className="mt-0.5 text-xs text-slate-500">{activeLounge.description}</p>
                  </div>
                ) : null}

                <Card>
                  <CardHeader
                    icon={Send}
                    title="Share something"
                    subtitle={`Posting as ${profile.display_handle}`}
                  />
                  <form onSubmit={handleCreatePost} className="space-y-3 px-5 py-4">
                    {formError ? <Alert tone="red">{formError}</Alert> : null}
                    <input
                      className={inputClass}
                      value={composerTitle}
                      maxLength={120}
                      onChange={(event) => setComposerTitle(event.target.value)}
                      placeholder="Title (optional)"
                      aria-label="Post title"
                    />
                    <textarea
                      rows={3}
                      maxLength={4000}
                      className={inputClass}
                      value={composerBody}
                      onChange={(event) => setComposerBody(event.target.value)}
                      placeholder="Share an update or offer encouragement…"
                      aria-label="Post body"
                    />
                    <div className="flex items-center justify-between gap-3">
                      <p className="text-[11px] text-slate-400">{GUIDELINES}</p>
                      <button
                        type="submit"
                        disabled={posting}
                        className="inline-flex shrink-0 items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {posting ? <Spinner className="h-4 w-4" /> : <Send className="h-4 w-4" />}
                        {posting ? 'Posting…' : 'Post'}
                      </button>
                    </div>
                  </form>
                </Card>

                {loungePosts.length === 0 ? (
                  <Card>
                    <EmptyState
                      icon={MessageCircle}
                      title="No posts in this lounge yet"
                      description="Be the first to say hello and get the conversation going."
                    />
                  </Card>
                ) : (
                  <div className="space-y-3">
                    {loungePosts.map((post) => (
                      <PostCard
                        key={post.id}
                        post={post}
                        variant="lounge"
                        expanded={expandedIds.includes(post.id)}
                        replies={repliesByPost[post.id] ?? []}
                        repliesLoading={Boolean(loadingReplies[post.id])}
                        replySending={Boolean(sendingReply[post.id])}
                        {...sharedPostProps}
                      />
                    ))}
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="space-y-5">
              <Card>
                <CardHeader
                  icon={Trophy}
                  title="Share a Win"
                  subtitle={`Celebrating as ${profile.display_handle}`}
                />
                <form onSubmit={handleCreatePost} className="space-y-3 px-5 py-4">
                  {formError ? <Alert tone="red">{formError}</Alert> : null}
                  <input
                    className={inputClass}
                    value={composerTitle}
                    maxLength={120}
                    onChange={(event) => setComposerTitle(event.target.value)}
                    placeholder="What are you celebrating?"
                    aria-label="Milestone title"
                  />
                  <textarea
                    rows={2}
                    maxLength={4000}
                    className={inputClass}
                    value={composerBody}
                    onChange={(event) => setComposerBody(event.target.value)}
                    placeholder="Tell us about your win — big or small…"
                    aria-label="Milestone body"
                  />
                  <div className="flex justify-end">
                    <button
                      type="submit"
                      disabled={posting}
                      className="inline-flex items-center gap-2 rounded-lg bg-amber-500 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-amber-600 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {posting ? <Spinner className="h-4 w-4" /> : <Sparkles className="h-4 w-4" />}
                      {posting ? 'Adding…' : 'Add to the wall'}
                    </button>
                  </div>
                </form>
              </Card>

              {milestones.length === 0 ? (
                <Card>
                  <EmptyState
                    icon={Trophy}
                    title="The Hope Wall is waiting"
                    description="Every recovery step counts. Share the first win."
                  />
                </Card>
              ) : (
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {milestones.map((post) => (
                    <PostCard
                      key={post.id}
                      post={post}
                      variant="hope"
                      expanded={expandedIds.includes(post.id)}
                      replies={repliesByPost[post.id] ?? []}
                      repliesLoading={Boolean(loadingReplies[post.id])}
                      replySending={Boolean(sendingReply[post.id])}
                      {...sharedPostProps}
                    />
                  ))}
                </div>
              )}
            </div>
          )}
        </>
      )}

      <Modal
        open={Boolean(reportTarget)}
        onClose={() => setReportTarget(null)}
        title="Report this post"
        subtitle="This flags the post for staff and chaplaincy review. The author is never told who reported it."
        footer={
          <>
            <button
              type="button"
              onClick={() => setReportTarget(null)}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={handleReport}
              disabled={reporting}
              className="inline-flex items-center gap-2 rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-rose-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {reporting ? <Spinner className="h-4 w-4" /> : <Flag className="h-4 w-4" />}
              {reporting ? 'Submitting…' : 'Submit report'}
            </button>
          </>
        }
      >
        {reportError ? <Alert tone="red">{reportError}</Alert> : null}
        <textarea
          rows={4}
          maxLength={500}
          className={`${inputClass} mt-3`}
          value={reportReason}
          onChange={(event) => setReportReason(event.target.value)}
          placeholder="Tell us briefly what concerned you…"
          aria-label="Report reason"
        />
      </Modal>
    </div>
  )
}
