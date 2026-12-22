import { Badge } from './ui'

/**
 * The pharmacist screening workflow state of a prescription.
 *
 * ``pending_screen``  -> awaiting a pharmacist's clinical screen
 * ``queried``         -> flagged back to the prescriber with a reason
 * ``verified``        -> screened and ready to dispense
 * ``dispensed``       -> handed to the patient (terminal state)
 */
const PHARMACY_STATUS_META = {
  pending_screen: { tone: 'amber', label: 'Awaiting screening' },
  queried: { tone: 'red', label: 'Queried' },
  verified: { tone: 'blue', label: 'Ready to dispense' },
  dispensed: { tone: 'green', label: 'Dispensed' },
}

export default function PharmacyStatusBadge({ status, className = '' }) {
  const meta = PHARMACY_STATUS_META[status] ?? {
    tone: 'neutral',
    label: status ?? 'Unknown',
  }
  return (
    <Badge tone={meta.tone} className={className}>
      {meta.label}
    </Badge>
  )
}


