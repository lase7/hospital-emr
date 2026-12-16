import { AlertTriangle } from 'lucide-react'
import Modal from './Modal'
import { Spinner } from './ui'

/** A small confirmation dialog used before destructive actions. */
export default function ConfirmDialog({
  open,
  onClose,
  onConfirm,
  title = 'Are you sure?',
  message,
  confirmLabel = 'Confirm',
  tone = 'red',
  busy = false,
}) {
  const buttonTone =
    tone === 'red'
      ? 'bg-rose-600 hover:bg-rose-700 focus:ring-rose-500/40'
      : 'bg-brand-600 hover:bg-brand-700 focus:ring-brand-500/40'

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      size="md"
      footer={
        <>
          <button
            type="button"
            onClick={onClose}
            disabled={busy}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-60"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={busy}
            className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold text-white shadow-sm transition focus:outline-none focus:ring-2 disabled:opacity-60 ${buttonTone}`}
          >
            {busy ? <Spinner className="h-4 w-4" /> : null}
            {confirmLabel}
          </button>
        </>
      }
    >
      <div className="flex gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-rose-50 text-rose-600">
          <AlertTriangle className="h-4 w-4" />
        </span>
        <p className="text-sm text-slate-600">{message}</p>
      </div>
    </Modal>
  )
}
