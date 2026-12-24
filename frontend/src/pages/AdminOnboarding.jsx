import { useCallback, useEffect, useState } from 'react'
import { BadgeCheck, Check, Inbox, UserPlus, X } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import ConfirmDialog from '../components/ConfirmDialog'
import { ROLE_TONES, roleLabel } from '../lib/roles'
import {
  Alert,
  Badge,
  Card,
  EmptyState,
  FullPageLoader,
  Spinner,
} from '../components/ui'

const TABS = [
  { key: 'pending_approval', label: 'Awaiting approval' },
  { key: 'active', label: 'Approved' },
  { key: 'suspended', label: 'Suspended' },
]

const STATUS_META = {
  pending_approval: { label: 'Pending', tone: 'amber' },
  active: { label: 'Active', tone: 'green' },
  suspended: { label: 'Suspended', tone: 'red' },
}

function formatDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

export default function AdminOnboarding() {
  const [tab, setTab] = useState('pending_approval')
  const [requests, setRequests] = useState([])
  const [pendingCount, setPendingCount] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [banner, setBanner] = useState('')
  const [busyId, setBusyId] = useState(null)
  const [rejectTarget, setRejectTarget] = useState(null)
  const [rejecting, setRejecting] = useState(false)

  const load = useCallback(
    async (status) => {
      setLoading(true)
      try {
        const { data } = await api.get('/onboarding/requests', {
          params: { status },
        })
        setRequests(data.requests ?? [])
        setPendingCount(data.pending_count ?? 0)
        setError('')
      } catch (err) {
        setError(getErrorMessage(err))
      } finally {
        setLoading(false)
      }
    },
    [],
  )

  useEffect(() => {
    load(tab)
  }, [load, tab])

  async function handleApprove(request) {
    setBusyId(request.user_id)
    setError('')
    try {
      await api.post(`/onboarding/requests/${request.user_id}/approve`)
      setBanner(`Approved ${request.full_name}. They can now sign in.`)
      await load(tab)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setBusyId(null)
    }
  }

  async function handleReject() {
    setRejecting(true)
    try {
      await api.post(`/onboarding/requests/${rejectTarget.user_id}/reject`)
      setBanner(`Rejected ${rejectTarget.full_name}. Their account is suspended.`)
      setRejectTarget(null)
      await load(tab)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setRejecting(false)
    }
  }

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Staff Onboarding
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Review self-registered staff applications and verify their credentials.
          </p>
        </div>
        <Badge tone={pendingCount > 0 ? 'amber' : 'neutral'}>
          <UserPlus className="h-3.5 w-3.5" />
          {pendingCount} awaiting approval
        </Badge>
      </div>

      {banner ? (
        <Alert tone="green">
          <div className="flex items-center justify-between gap-3">
            <span>{banner}</span>
            <button
              type="button"
              onClick={() => setBanner('')}
              className="text-emerald-600 hover:text-emerald-800"
              aria-label="Dismiss"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </Alert>
      ) : null}

      {error ? <Alert tone="red">{error}</Alert> : null}

      {/* Status tabs */}
      <div className="flex flex-wrap gap-2">
        {TABS.map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setTab(item.key)}
            className={`rounded-full px-3.5 py-1.5 text-sm font-medium transition ${
              tab === item.key
                ? 'bg-brand-600 text-white shadow-sm'
                : 'bg-white text-slate-600 ring-1 ring-inset ring-slate-200 hover:bg-slate-50'
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      <Card>
        {loading ? (
          <FullPageLoader label="Loading applications…" />
        ) : requests.length === 0 ? (
          <EmptyState
            icon={Inbox}
            title="Nothing here"
            description={
              tab === 'pending_approval'
                ? 'No staff applications are awaiting review right now.'
                : 'No accounts in this state.'
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] border-collapse text-left">
              <thead>
                <tr className="border-b border-slate-100 text-[11px] uppercase tracking-wide text-slate-400">
                  <th className="px-5 py-3 font-semibold">Applicant</th>
                  <th className="px-5 py-3 font-semibold">Requested role</th>
                  <th className="px-5 py-3 font-semibold">Credentials</th>
                  <th className="px-5 py-3 font-semibold">Status</th>
                  <th className="px-5 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {requests.map((request) => {
                  const profile = request.staff_profile ?? {}
                  const status = STATUS_META[request.account_status] ?? {
                    label: request.account_status,
                    tone: 'neutral',
                  }
                  const isPending = request.account_status === 'pending_approval'
                  const isBusy = busyId === request.user_id
                  return (
                    <tr key={request.user_id} className="align-top transition hover:bg-slate-50">
                      <td className="px-5 py-4">
                        <p className="text-sm font-medium text-slate-800">
                          {request.full_name}
                        </p>
                        <p className="text-xs text-slate-500">{request.email}</p>
                        <p className="mt-1 text-[11px] text-slate-400">
                          Applied {formatDate(request.created_at)}
                        </p>
                      </td>
                      <td className="px-5 py-4">
                        <Badge tone={ROLE_TONES[request.role] ?? 'neutral'}>
                          {roleLabel(request.role)}
                        </Badge>
                      </td>
                      <td className="px-5 py-4 text-xs text-slate-600">
                        <p className="font-medium text-slate-700">
                          {profile.employee_id ?? '—'}
                          {profile.department ? ` · ${profile.department}` : ''}
                        </p>
                        {profile.specialty ? <p>{profile.specialty}</p> : null}
                        {profile.assigned_ward ? (
                          <p className="text-slate-400">{profile.assigned_ward}</p>
                        ) : null}
                        {profile.license_number ? (
                          <p className="text-slate-400">
                            Licence {profile.license_number}
                          </p>
                        ) : null}
                        {profile.bio ? (
                          <p className="mt-1 max-w-xs text-slate-500">{profile.bio}</p>
                        ) : null}
                      </td>
                      <td className="px-5 py-4">
                        <Badge tone={status.tone}>{status.label}</Badge>
                        {request.account_status === 'active' &&
                        profile.verified_by_name ? (
                          <p className="mt-1 flex items-center gap-1 text-[11px] text-slate-400">
                            <BadgeCheck className="h-3 w-3" />
                            by {profile.verified_by_name} ·{' '}
                            {formatDate(profile.verified_at)}
                          </p>
                        ) : null}
                      </td>
                      <td className="px-5 py-4">
                        {isPending ? (
                          <div className="flex items-center justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => handleApprove(request)}
                              disabled={isBusy}
                              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:opacity-60"
                            >
                              {isBusy ? (
                                <Spinner className="h-3.5 w-3.5" />
                              ) : (
                                <Check className="h-3.5 w-3.5" />
                              )}
                              Approve
                            </button>
                            <button
                              type="button"
                              onClick={() => setRejectTarget(request)}
                              disabled={isBusy}
                              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-white px-3 py-1.5 text-xs font-semibold text-rose-600 transition hover:bg-rose-50 disabled:opacity-60"
                            >
                              <X className="h-3.5 w-3.5" />
                              Reject
                            </button>
                          </div>
                        ) : (
                          <p className="text-right text-xs text-slate-300">—</p>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <ConfirmDialog
        open={Boolean(rejectTarget)}
        busy={rejecting}
        title="Reject application"
        message={`Reject ${rejectTarget?.full_name}'s application? Their account will be suspended and they will not be able to sign in.`}
        confirmLabel="Reject"
        onClose={() => setRejectTarget(null)}
        onConfirm={handleReject}
      />
    </div>
  )
}
