import { useCallback, useEffect, useMemo, useState } from 'react'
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
import { roleLabel } from '../lib/roles'
import { AUDIT_ACTIONS, auditActionLabel, auditActionTone } from '../lib/audit'
import { formatDateTime } from '../lib/format'

// Resource types the clinical audit trail can record, for the filter dropdown.
const RESOURCE_OPTIONS = [
  'user',
  'patient',
  'encounter',
  'invoice',
  'prescription',
  'lab_order',
  'community_post',
  'circle_message',
  'discharge_summary',
  'system',
]

const KEY_LABELS = {
  summary: 'Summary',
  fields: 'Fields',
  email: 'Email',
  role: 'Role',
  mrn: 'MRN',
  name: 'Name',
  status: 'Status',
  method: 'Method',
  amount: 'Amount',
  currency: 'Currency',
  description: 'Description',
  chief_complaint: 'Complaint',
  previous_role: 'From role',
  new_role: 'To role',
}

function labelize(key) {
  return KEY_LABELS[key] ?? key.replace(/_/g, ' ')
}

function formatValue(value) {
  if (value === null || value === undefined) return '—'
  if (Array.isArray(value)) return value.length ? value.join(', ') : '—'
  if (typeof value === 'boolean') return value ? 'yes' : 'no'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function DetailsCell({ details }) {
  if (!details) return <span className="text-xs text-slate-400">—</span>
  if (typeof details === 'string') {
    return <Phi className="text-xs text-slate-600">{details}</Phi>
  }
  const entries = Object.entries(details)
  if (entries.length === 0) return <span className="text-xs text-slate-400">—</span>
  return (
    <div className="flex max-w-md flex-wrap gap-x-3 gap-y-0.5">
      {entries.map(([key, value]) => (
        <span key={key} className="text-xs text-slate-600">
          <span className="font-medium text-slate-400">{labelize(key)}:</span>{' '}
          <Phi>{formatValue(value)}</Phi>
        </span>
      ))}
    </div>
  )
}

export default function AuditLogs() {
  const [logs, setLogs] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const [action, setAction] = useState('')
  const [resourceType, setResourceType] = useState('')
  const [search, setSearch] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = { limit: 100 }
      if (action) params.action = action
      if (resourceType) params.resource_type = resourceType
      if (search.trim()) params.search = search.trim()
      const { data } = await api.get('/audit-logs', { params })
      setLogs(data)
      setError('')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [action, resourceType, search])

  useEffect(() => {
    load()
  }, [load])

  const actionOptions = useMemo(() => Object.entries(AUDIT_ACTIONS), [])

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Audit Logs
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Immutable, hospital-wide record of every sensitive action: user approvals and
            role changes, patient and encounter edits, billing settlements, password
            resets and chart access.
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
              {actionOptions.map(([code, meta]) => (
                <option key={code} value={code}>
                  {meta.label}
                </option>
              ))}
            </select>
          </FormField>
          <FormField label="Resource" htmlFor="audit-resource">
            <select
              id="audit-resource"
              value={resourceType}
              onChange={(event) => setResourceType(event.target.value)}
              className={inputClass}
            >
              <option value="">All resources</option>
              {RESOURCE_OPTIONS.map((resource) => (
                <option key={resource} value={resource}>
                  {resource}
                </option>
              ))}
            </select>
          </FormField>
          <FormField
            label="Search"
            htmlFor="audit-search"
            hint="Actor name or details"
          >
            <input
              id="audit-search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              className={inputClass}
              placeholder="e.g. Dr. Stone or INVOICE_PAID"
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
                  <th className="px-5 py-3 font-semibold">Timestamp</th>
                  <th className="px-5 py-3 font-semibold">Actor</th>
                  <th className="px-5 py-3 font-semibold">Action</th>
                  <th className="px-5 py-3 font-semibold">Resource</th>
                  <th className="px-5 py-3 font-semibold">Details</th>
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
                    <td className="whitespace-nowrap px-5 py-3 text-xs text-slate-500">
                      {log.resource_type ? (
                        <>
                          <span className="font-medium text-slate-600">
                            {log.resource_type}
                          </span>
                          {log.resource_id ? ` #${log.resource_id}` : ''}
                        </>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="px-5 py-3">
                      <DetailsCell details={log.details} />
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
