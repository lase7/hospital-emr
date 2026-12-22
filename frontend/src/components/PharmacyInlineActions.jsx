import { useState } from 'react'
import { ClipboardCheck, MessageSquareWarning, PackageCheck } from 'lucide-react'
import api from '../api/client'
import { DispenseModal, QueryModal } from '../pages/Pharmacy'
import { Spinner } from './ui'

/**
 * Compact pharmacist screening controls for a single prescription, used on the
 * patient chart. Self-contained: it owns its own query/dispense modals so it can
 * be dropped inside any prescription chip.
 *
 * `canScreen` gates the buttons to pharmacists/admins; after any action the
 * `onChanged(message)` callback lets the host refresh and show a banner.
 */
export default function PharmacyInlineActions({ prescription, canScreen, onChanged }) {
  const [busy, setBusy] = useState(false)
  const [queryOpen, setQueryOpen] = useState(false)
  const [dispenseOpen, setDispenseOpen] = useState(false)

  const rx = prescription
  const status = rx.pharmacy_status
  const dispensed = status === 'dispensed'

  async function handleVerify() {
    setBusy(true)
    try {
      await api.post(`/pharmacy/prescriptions/${rx.id}/verify`)
      onChanged?.(`Verified ${rx.medication_name} — ready to dispense.`)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      {canScreen && !dispensed ? (
        <span className="ml-1.5 inline-flex flex-wrap items-center gap-1">
          {status !== 'verified' ? (
            <button
              type="button"
              disabled={busy}
              onClick={handleVerify}
              className="inline-flex items-center gap-1 rounded-md bg-brand-600 px-2 py-0.5 text-[10px] font-semibold text-white transition hover:bg-brand-700 disabled:opacity-60"
            >
              {busy ? <Spinner className="h-3 w-3" /> : <ClipboardCheck className="h-3 w-3" />}
              Verify
            </button>
          ) : null}
          <button
            type="button"
            onClick={() => setQueryOpen(true)}
            className="inline-flex items-center gap-1 rounded-md border border-slate-300 px-2 py-0.5 text-[10px] font-semibold text-slate-600 transition hover:bg-slate-50"
          >
            <MessageSquareWarning className="h-3 w-3" />
            Query
          </button>
          {status === 'verified' ? (
            <button
              type="button"
              onClick={() => setDispenseOpen(true)}
              className="inline-flex items-center gap-1 rounded-md bg-emerald-600 px-2 py-0.5 text-[10px] font-semibold text-white transition hover:bg-emerald-700"
            >
              <PackageCheck className="h-3 w-3" />
              Dispense
            </button>
          ) : null}
        </span>
      ) : null}

      <QueryModal
        open={queryOpen}
        prescription={rx}
        onClose={() => setQueryOpen(false)}
        onDone={(result, message) => onChanged?.(message)}
      />
      <DispenseModal
        open={dispenseOpen}
        prescription={rx}
        onClose={() => setDispenseOpen(false)}
        onDone={(result, message) => onChanged?.(message)}
      />
    </>
  )
}
