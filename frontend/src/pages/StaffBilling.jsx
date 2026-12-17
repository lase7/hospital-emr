import { useCallback, useEffect, useMemo, useState } from 'react'
import { Banknote, CheckCircle2, RefreshCw, Receipt, Wallet, X } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import BillPatientModal from '../components/BillPatientModal'
import ConfirmDialog from '../components/ConfirmDialog'
import { useAuth } from '../context/AuthContext'
import { can } from '../lib/roles'
import { formatCurrency, formatDate, patientName } from '../lib/format'
import { Alert, Card, CardHeader, EmptyState, FullPageLoader } from '../components/ui'

const TABS = [
  { key: 'all', label: 'All' },
  { key: 'unpaid', label: 'Unpaid' },
  { key: 'paid', label: 'Paid' },
]

function InvoiceStatus({ status }) {
  const paid = status === 'paid'
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${
        paid
          ? 'bg-emerald-50 text-emerald-700 ring-emerald-200'
          : 'bg-amber-50 text-amber-700 ring-amber-200'
      }`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${paid ? 'bg-emerald-500' : 'bg-amber-500'}`} />
      {paid ? 'Paid' : 'Unpaid'}
    </span>
  )
}

function SummaryCard({ icon: Icon, label, value, tone = 'brand' }) {
  const tones = {
    brand: 'bg-brand-50 text-brand-700',
    green: 'bg-emerald-50 text-emerald-700',
    amber: 'bg-amber-50 text-amber-700',
  }
  return (
    <Card className="flex items-center gap-3 px-4 py-3.5">
      <span className={`flex h-10 w-10 items-center justify-center rounded-lg ${tones[tone]}`}>
        <Icon className="h-5 w-5" />
      </span>
      <div className="min-w-0">
        <p className="truncate text-lg font-semibold leading-tight text-slate-800">{value}</p>
        <p className="text-[11px] uppercase tracking-wide text-slate-400">{label}</p>
      </div>
    </Card>
  )
}

export default function StaffBilling() {
  const { user } = useAuth()
  const canMarkPaid = can(user?.role, 'markInvoicePaid')

  const [invoices, setInvoices] = useState([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [banner, setBanner] = useState('')
  const [tab, setTab] = useState('all')
  const [billOpen, setBillOpen] = useState(false)
  const [settleTarget, setSettleTarget] = useState(null)
  const [settling, setSettling] = useState(false)

  const load = useCallback(async () => {
    try {
      const { data } = await api.get('/invoices')
      setInvoices(data)
      setError('')
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }, [])

  useEffect(() => {
    let active = true
    async function init() {
      try {
        const { data } = await api.get('/invoices')
        if (active) {
          setInvoices(data)
          setError('')
        }
      } catch (err) {
        if (active) setError(getErrorMessage(err))
      } finally {
        if (active) setLoading(false)
      }
    }
    init()
    return () => {
      active = false
    }
  }, [])

  async function handleRefresh() {
    setRefreshing(true)
    await load()
    setRefreshing(false)
  }

  function handleCreated(invoice, patient) {
    setBanner(
      `Invoice #INV-${invoice.id} for ${formatCurrency(invoice.amount, invoice.currency)} ${
        patient ? `raised for ${patientName(patient)}` : 'created'
      }. It is now unpaid in the patient's portal, ready to be paid via Flutterwave.`,
    )
    setTab('unpaid')
    load()
  }

  async function handleMarkPaid() {
    if (!settleTarget) return
    setSettling(true)
    setError('')
    try {
      const { data } = await api.patch(`/invoices/${settleTarget.id}/mark-paid`)
      setBanner(
        `Invoice #INV-${data.id} marked as paid (${formatCurrency(
          data.amount,
          data.currency,
        )} received in cash/offline).`,
      )
      setSettleTarget(null)
      await load()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSettling(false)
    }
  }

  const totals = useMemo(() => {
    const unpaid = invoices.filter((invoice) => invoice.status === 'unpaid')
    const paid = invoices.filter((invoice) => invoice.status === 'paid')
    const sum = (rows) => rows.reduce((total, row) => total + Number(row.amount || 0), 0)
    return {
      unpaidCount: unpaid.length,
      paidCount: paid.length,
      unpaidTotal: sum(unpaid),
      paidTotal: sum(paid),
    }
  }, [invoices])

  const currency = invoices[0]?.currency ?? 'NGN'
  const shown = tab === 'all' ? invoices : invoices.filter((invoice) => invoice.status === tab)
  const counts = {
    all: invoices.length,
    unpaid: totals.unpaidCount,
    paid: totals.paidCount,
  }

  if (loading) return <FullPageLoader label="Loading hospital invoices…" />

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Billing</h1>
          <p className="mt-1 text-sm text-slate-500">
            Raise invoices for patients and settle cash payments at the desk.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleRefresh}
            disabled={refreshing}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-medium text-slate-600 transition hover:border-brand-300 hover:text-brand-700 disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => setBillOpen(true)}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-3.5 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700"
          >
            <Receipt className="h-4 w-4" />
            Bill Patient
          </button>
        </div>
      </div>

      {error ? <Alert tone="red">{error}</Alert> : null}
      {banner ? (
        <Alert tone="green">
          <div className="flex items-center justify-between gap-3">
            <span className="inline-flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4" />
              {banner}
            </span>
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

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <SummaryCard
          icon={Wallet}
          label="Outstanding"
          value={formatCurrency(totals.unpaidTotal, currency)}
          tone="amber"
        />
        <SummaryCard
          icon={Banknote}
          label="Collected"
          value={formatCurrency(totals.paidTotal, currency)}
          tone="green"
        />
        <SummaryCard
          icon={Receipt}
          label="Invoices raised"
          value={invoices.length}
          tone="brand"
        />
      </div>

      <Card>
        <CardHeader
          icon={Receipt}
          title="Hospital invoices"
          subtitle="Every charge raised across the hospital"
        />

        <div className="flex flex-wrap gap-1 border-b border-slate-100 px-2">
          {TABS.map((item) => {
            const active = tab === item.key
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => setTab(item.key)}
                className={`inline-flex items-center gap-2 border-b-2 px-3.5 py-2.5 text-sm font-medium transition ${
                  active
                    ? 'border-brand-600 text-brand-700'
                    : 'border-transparent text-slate-500 hover:text-slate-800'
                }`}
              >
                {item.label}
                <span
                  className={`rounded-full px-1.5 text-[11px] ${
                    active ? 'bg-brand-50 text-brand-700' : 'bg-slate-100 text-slate-500'
                  }`}
                >
                  {counts[item.key]}
                </span>
              </button>
            )
          })}
        </div>

        {shown.length === 0 ? (
          <EmptyState
            icon={Receipt}
            title={tab === 'unpaid' ? 'No unpaid invoices' : 'No invoices to show'}
            description={
              tab === 'unpaid'
                ? 'Every invoice has been settled.'
                : 'Raise a charge with “Bill Patient” and it will appear here.'
            }
            action={
              <button
                type="button"
                onClick={() => setBillOpen(true)}
                className="inline-flex items-center gap-2 rounded-lg border border-brand-200 bg-brand-50 px-3.5 py-2 text-sm font-semibold text-brand-700 transition hover:bg-brand-100"
              >
                <Receipt className="h-4 w-4" />
                Bill Patient
              </button>
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[880px] border-collapse text-left">
              <thead>
                <tr className="border-b border-slate-100 text-[11px] uppercase tracking-wide text-slate-400">
                  <th className="px-5 py-3 font-semibold">Invoice</th>
                  <th className="px-5 py-3 font-semibold">Patient</th>
                  <th className="px-5 py-3 font-semibold">Amount</th>
                  <th className="px-5 py-3 font-semibold">Issued</th>
                  <th className="px-5 py-3 font-semibold">Status</th>
                  <th className="px-5 py-3 text-right font-semibold">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {shown.map((invoice) => (
                  <tr key={invoice.id} className="transition hover:bg-slate-50">
                    <td className="px-5 py-3">
                      <p className="text-sm font-medium text-slate-800">{invoice.description}</p>
                      <p className="font-mono text-[11px] text-slate-400">#INV-{invoice.id}</p>
                    </td>
                    <td className="px-5 py-3">
                      <p className="text-sm font-medium text-slate-800">
                        {invoice.patient_name ?? `Patient #${invoice.patient_id}`}
                      </p>
                      <p className="font-mono text-[11px] text-slate-400">
                        {invoice.patient_mrn ?? ''}
                      </p>
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 text-sm font-semibold text-slate-800">
                      {formatCurrency(invoice.amount, invoice.currency)}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 text-sm text-slate-600">
                      {formatDate(invoice.created_at)}
                      {invoice.paid_at ? (
                        <span className="block text-[11px] text-slate-400">
                          Paid {formatDate(invoice.paid_at)}
                        </span>
                      ) : null}
                    </td>
                    <td className="px-5 py-3">
                      <InvoiceStatus status={invoice.status} />
                    </td>
                    <td className="px-5 py-3 text-right">
                      {invoice.status === 'unpaid' && canMarkPaid ? (
                        <button
                          type="button"
                          onClick={() => setSettleTarget(invoice)}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:border-emerald-300 hover:bg-emerald-50 hover:text-emerald-700"
                        >
                          <Banknote className="h-3.5 w-3.5" />
                          Mark Paid
                        </button>
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <p className="text-center text-[11px] text-slate-400">
        {canMarkPaid
          ? 'Mark Paid records a cash or offline payment received at the desk.'
          : 'Only a Super Admin can mark an invoice as paid in cash.'}{' '}
        Online payments settle automatically via Flutterwave.
      </p>

      {/* Mounted only while open so each session starts with a blank form. */}
      {billOpen ? (
        <BillPatientModal
          open
          onClose={() => setBillOpen(false)}
          onCreated={handleCreated}
        />
      ) : null}

      <ConfirmDialog
        open={Boolean(settleTarget)}
        onClose={() => setSettleTarget(null)}
        onConfirm={handleMarkPaid}
        busy={settling}
        tone="brand"
        title="Mark invoice as paid?"
        confirmLabel="Mark paid"
        message={
          settleTarget
            ? `Record a cash/offline payment of ${formatCurrency(
                settleTarget.amount,
                settleTarget.currency,
              )} for ${settleTarget.patient_name ?? 'this patient'} (#INV-${
                settleTarget.id
              })? The patient will no longer be able to pay it online.`
            : ''
        }
      />
    </div>
  )
}
