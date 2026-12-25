import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  BadgeCheck,
  CreditCard,
  FileText,
  Receipt,
  RefreshCw,
  Wallet,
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
} from '../components/ui'
import { formatCurrency, formatDate } from '../lib/format'
import { announceBillsChanged } from '../lib/portalEvents'

/** Count unpaid invoices so the mobile shell's tab-bar badge stays accurate. */
function unpaidCount(invoices) {
  return invoices.filter((invoice) => invoice.status === 'unpaid').length
}

const TABS = [
  { key: 'unpaid', label: 'Unpaid' },
  { key: 'paid', label: 'Paid' },
  { key: 'all', label: 'All' },
]

function InvoiceStatus({ status }) {
  const paid = status === 'paid'
  return (
    <Badge tone={paid ? 'green' : 'amber'}>
      <span className={`h-1.5 w-1.5 rounded-full ${paid ? 'bg-emerald-500' : 'bg-amber-500'}`} />
      {paid ? 'Paid' : 'Unpaid'}
    </Badge>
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

export default function PortalBilling() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [invoices, setInvoices] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [tab, setTab] = useState('unpaid')
  const [payingId, setPayingId] = useState(null)
  const [verifying, setVerifying] = useState(false)
  const handledTxRef = useRef(null)

  async function loadInvoices() {
    const { data } = await api.get('/portal/invoices')
    setInvoices(data)
    announceBillsChanged(unpaidCount(data))
  }

  useEffect(() => {
    let active = true
    async function init() {
      try {
        const { data } = await api.get('/portal/invoices')
        if (!active) return
        setInvoices(data)
        announceBillsChanged(unpaidCount(data))
        setError('')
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

  // Handle the gateway redirect back into the portal (?tx_ref=...&status=...).
  useEffect(() => {
    const txRef = searchParams.get('tx_ref')
    if (!txRef || handledTxRef.current === txRef) return undefined
    handledTxRef.current = txRef
    let active = true
    setVerifying(true)
    setError('')

    async function verify() {
      try {
        const { data } = await api.get(`/portal/payments/${txRef}`)
        if (!active) return
        if (data.invoice_status === 'paid') {
          setNotice('Payment received — thank you! Your invoice is now settled.')
        } else if (data.status === 'failed') {
          setError('That payment did not go through. Please try again.')
        } else {
          setNotice('Your payment is still processing. Refresh to see the latest status.')
        }
        const { data: fresh } = await api.get('/portal/invoices')
        if (active) {
          setInvoices(fresh)
          announceBillsChanged(unpaidCount(fresh))
        }
      } catch (err) {
        if (active) setError(getErrorMessage(err))
      } finally {
        if (active) {
          setVerifying(false)
          setSearchParams({}, { replace: true })
        }
      }
    }
    verify()
    return () => {
      active = false
    }
  }, [searchParams, setSearchParams])

  async function handlePay(invoice) {
    setPayingId(invoice.id)
    setError('')
    setNotice('')
    try {
      const { data } = await api.post(`/portal/invoices/${invoice.id}/pay`)
      if (data.checkout_url) {
        // Hand off to the Flutterwave-hosted checkout page. In local dev this
        // is the API's mock checkout, which settles the invoice and redirects
        // straight back here.
        window.location.assign(data.checkout_url)
        return
      }
      setError('Could not start the checkout. Please try again.')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setPayingId(null)
    }
  }

  if (loading) return <FullPageLoader label="Loading your invoices…" />

  const unpaid = invoices.filter((invoice) => invoice.status === 'unpaid')
  const paid = invoices.filter((invoice) => invoice.status === 'paid')
  const currency = invoices[0]?.currency ?? 'NGN'
  const unpaidTotal = unpaid.reduce((sum, invoice) => sum + Number(invoice.amount || 0), 0)
  const paidTotal = paid.reduce((sum, invoice) => sum + Number(invoice.amount || 0), 0)
  const shown = tab === 'unpaid' ? unpaid : tab === 'paid' ? paid : invoices
  const counts = { unpaid: unpaid.length, paid: paid.length, all: invoices.length }

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Billing &amp; Payments
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Review your invoices and settle any outstanding balance securely via Flutterwave.
          </p>
        </div>
        <button
          type="button"
          onClick={async () => {
            try {
              await loadInvoices()
              setNotice('Invoices refreshed.')
            } catch (err) {
              setError(getErrorMessage(err))
            }
          }}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-medium text-slate-600 transition hover:border-brand-300 hover:text-brand-700"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh
        </button>
      </div>

      {error ? <Alert tone="red">{error}</Alert> : null}
      {notice ? <Alert tone="green">{notice}</Alert> : null}
      {verifying ? (
        <Alert tone="blue">
          <span className="inline-flex items-center gap-2">
            <Spinner className="h-4 w-4" />
            Confirming your payment…
          </span>
        </Alert>
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <SummaryCard
          icon={Wallet}
          label="Outstanding balance"
          value={formatCurrency(unpaidTotal, currency)}
          tone="amber"
        />
        <SummaryCard
          icon={BadgeCheck}
          label="Paid to date"
          value={formatCurrency(paidTotal, currency)}
          tone="green"
        />
        <SummaryCard
          icon={FileText}
          label="Total invoices"
          value={invoices.length}
          tone="brand"
        />
      </div>

      <Card>
        <CardHeader
          icon={CreditCard}
          title="Your invoices"
          subtitle="Itemised charges raised against your account"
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

        <div className="p-5">
          {shown.length === 0 ? (
            <EmptyState
              icon={Receipt}
              title={tab === 'unpaid' ? 'No outstanding invoices' : 'Nothing to show'}
              description={
                tab === 'unpaid'
                  ? 'You are all paid up — no outstanding balance.'
                  : 'Your invoices will appear here once they are raised.'
              }
            />
          ) : (
            <ul className="space-y-3">
              {shown.map((invoice) => (
                <li
                  key={invoice.id}
                  className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-slate-200 p-4"
                >
                  <div className="flex min-w-0 items-start gap-3">
                    <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-500">
                      <Receipt className="h-5 w-5" />
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-800">
                        {invoice.description}
                      </p>
                      <p className="mt-0.5 text-[11px] text-slate-400">
                        Issued {formatDate(invoice.created_at)}
                        {invoice.paid_at ? ` · Paid ${formatDate(invoice.paid_at)}` : ''}
                        {` · #INV-${invoice.id}`}
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-4">
                    <div className="text-right">
                      <p className="text-sm font-semibold text-slate-800">
                        {formatCurrency(invoice.amount, invoice.currency)}
                      </p>
                      <InvoiceStatus status={invoice.status} />
                    </div>
                    {invoice.status === 'unpaid' ? (
                      <button
                        type="button"
                        onClick={() => handlePay(invoice)}
                        disabled={payingId === invoice.id}
                        className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-3.5 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {payingId === invoice.id ? (
                          <>
                            <Spinner className="h-4 w-4" />
                            Starting…
                          </>
                        ) : (
                          <>
                            <CreditCard className="h-4 w-4" />
                            Pay now
                          </>
                        )}
                      </button>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-700">
                        <BadgeCheck className="h-4 w-4" />
                        Settled
                      </span>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Card>

      <p className="text-center text-[11px] text-slate-400">
        Payments are processed securely by Flutterwave. Amounts are shown in {currency}.
      </p>
    </div>
  )
}
