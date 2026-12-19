import { useCallback, useEffect, useState } from 'react'
import { Download, Eye, Lock, ShieldCheck } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import {
  Alert,
  Badge,
  Card,
  CardHeader,
  EmptyState,
  FullPageLoader,
  Spinner,
} from '../components/ui'
import { roleLabel } from '../lib/roles'
import { auditActionLabel, auditActionTone, downloadJson } from '../lib/audit'
import { formatDateTime } from '../lib/format'

export default function PortalPrivacy() {
  const [entries, setEntries] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const { data } = await api.get('/portal/privacy/access-log', { params: { limit: 200 } })
      setEntries(data)
      setError('')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  async function handleExport() {
    setExporting(true)
    setExportError('')
    try {
      const { data } = await api.get('/portal/fhir')
      downloadJson(data, 'my-health-record.fhir.json')
    } catch (err) {
      setExportError(getErrorMessage(err))
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="animate-fade-in space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">
          Privacy &amp; Access
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Transparency about who has looked at your record, and a portable copy you can
          take with you.
        </p>
      </div>

      {error ? <Alert tone="red">{error}</Alert> : null}

      {/* Portable health record */}
      <Card>
        <CardHeader
          icon={Download}
          title="Portable health record"
          subtitle="Download your chart as a standard FHIR R4 bundle"
        />
        <div className="space-y-3 px-5 py-4">
          <p className="text-sm text-slate-600">
            Your export is generated just for you. For your safety, clinical notes marked
            <span className="mx-1 font-medium text-slate-800">confidential</span>
            by your care team and laboratory results that have not yet been released are
            withheld automatically.
          </p>
          {exportError ? <Alert tone="red">{exportError}</Alert> : null}
          <button
            type="button"
            onClick={handleExport}
            disabled={exporting}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
          >
            {exporting ? (
              <Spinner className="h-4 w-4" />
            ) : (
              <Download className="h-4 w-4" />
            )}
            Download my record (FHIR)
          </button>
        </div>
      </Card>

      {/* Who accessed my chart */}
      <Card>
        <CardHeader
          icon={Eye}
          title="Who accessed my chart"
          subtitle="Every member of staff who has opened your record"
        />
        {loading ? (
          <FullPageLoader label="Loading access history…" />
        ) : entries.length === 0 ? (
          <EmptyState
            icon={ShieldCheck}
            title="No access recorded yet"
            description="When a member of your care team opens your chart, it will appear here."
          />
        ) : (
          <ul className="divide-y divide-slate-100">
            {entries.map((entry) => (
              <li
                key={entry.id}
                className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5"
              >
                <div className="flex items-center gap-3">
                  <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-slate-500">
                    <Lock className="h-4 w-4" />
                  </span>
                  <div>
                    <p className="text-sm font-medium text-slate-800">
                      {entry.actor_name ?? 'A staff member'}
                    </p>
                    <p className="text-xs text-slate-400">
                      {entry.actor_role ? roleLabel(entry.actor_role) : 'Staff'}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <Badge tone={auditActionTone(entry.action)}>
                    {auditActionLabel(entry.action)}
                  </Badge>
                  <span className="whitespace-nowrap text-xs text-slate-400">
                    {formatDateTime(entry.created_at)}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
