import { useCallback, useEffect, useState } from 'react'
import { RefreshCw, ShieldCheck } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import {
  Alert,
  Badge,
  Card,
  EmptyState,
  FormField,
  FullPageLoader,
  Phi,
  Spinner,
  inputClass,
} from '../components/ui'
import { ROLE_LABELS, roleLabel } from '../lib/roles'
import { AUDIT_ACTIONS, auditActionLabel, auditActionTone } from '../lib/audit'
import { formatDateTime } from '../lib/format'

const ROLE_OPTIONS = Object.keys(ROLE_LABELS)

export default function StaffAuditLog() {
  const [logs, setLogs] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const [action, setAction] = useState('')
  const [actorRole, setActorRole] = useState('')
  const [search, setSearch] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = { limit: 300 }
      if (action) params.action = action
      if (actorRole) params.actor_role = actorRole
      if (search.trim()) params.q = search.trim()
      const { data } = await api.get('/audit-logs', { params })
      setLogs(data)
      setError('')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [action, actorRole, search])

  useEffect(() => {
    load()
  }, [load])

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Audit Log</h1>
          <p className="mt-1 text-sm text-slate-500">
            Hospital-wide record of every sensitive action: chart views, lab releases,
            confidentiality changes, moderation and record exports.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-60"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {error ? <Alert tone="red">{error}</Alert> : null}

      <Card>
        <div className="grid grid-cols-1 gap-3 border-b border-slate-100 px-5 py-4 sm:grid-cols-3">
          <FormField label="Action" htmlFor="audit-action">
            <select
              id="audit-action"
              value={action}
              onChange={(event) => setAction(event.target.value)}
              className={inputClass}
            >
              <option value="">All actions</option>
              {Object.entries(AUDIT_ACTIONS).map(([code, meta]) => (
                <option key={code} value={code}>
                  {meta.label}
                </option>
              ))}
            </select>
          </FormField>
          <FormField label="Actor role" htmlFor="audit-role">
            <select
              id="audit-role"
              value={actorRole}
              onChange={(event) => setActorRole(event.target.value)}
              className={inputClass}
            >
              <option value="">All roles</option>
              {ROLE_OPTIONS.map((role) => (
                <option key={role} value={role}>
                  {roleLabel(role)}
                </option>
              ))}
            </select>
          </FormField>
          <FormField label="Search" htmlFor="audit-search" hint="Actor name or target id">
            <input
              id="audit-search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              className={inputClass}
              placeholder="e.g. Evelyn or 42"
            />
          </FormField>
        </div>

        <div className="flex items-center justify-end gap-2 px-5 py-2.5 text-xs text-slate-500">
          {loading ? <Spinner className="h-3.5 w-3.5 text-brand-600" /> : null}
          <span>
            {loading ? 'Loading…' : `${logs.length} event${logs.length === 1 ? '' : 's'}`}
          </span>
        </div>

        {loading ? (
          <FullPageLoader label="Loading audit trail…" />
        ) : logs.length === 0 ? (
          <EmptyState
            icon={ShieldCheck}
            title="No audit events"
            description="Sensitive actions will be recorded here as staff use the system."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] border-collapse text-left">
              <thead>
                <tr className="border-b border-slate-100 text-[11px] uppercase tracking-wide text-slate-400">
                  <th className="px-5 py-3 font-semibold">When</th>
                  <th className="px-5 py-3 font-semibold">Actor</th>
                  <th className="px-5 py-3 font-semibold">Action</th>
                  <th className="px-5 py-3 font-semibold">Target</th>
                  <th className="px-5 py-3 font-semibold">Patient</th>
                  <th className="px-5 py-3 font-semibold">IP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {logs.map((log) => (
                  <tr key={log.id} className="transition hover:bg-slate-50">
                    <td className="whitespace-nowrap px-5 py-3 text-xs text-slate-500">
                      {formatDateTime(log.created_at)}
                    </td>
                    <td className="px-5 py-3">
                      <p className="text-sm font-medium text-slate-800">
                        {log.actor_name ?? 'System'}
                      </p>
                      <p className="text-xs text-slate-400">
                        {log.actor_role ? roleLabel(log.actor_role) : '—'}
                      </p>
                    </td>
                    <td className="px-5 py-3">
                      <Badge tone={auditActionTone(log.action)}>
                        {auditActionLabel(log.action)}
                      </Badge>
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-500">
                      {log.target_type ? (
                        <>
                          {log.target_type}
                          {log.target_id ? ` #${log.target_id}` : ''}
                        </>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="px-5 py-3">
                      {log.patient_name ? (
                        <>
                          <Phi className="block text-sm text-slate-700">
                            {log.patient_name}
                          </Phi>
                          <span className="font-mono text-xs text-slate-400">
                            <Phi>{log.patient_mrn ?? ''}</Phi>
                          </span>
                        </>
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      )}
                    </td>
                    <td className="px-5 py-3 font-mono text-xs text-slate-400">
                      {log.ip_address ?? '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
