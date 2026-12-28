/**
 * Presentation helpers for the Security & Compliance surfaces.
 *
 * The backend records each sensitive action under a stable code (see
 * `backend/audit.py`); this module maps those codes to human labels and badge
 * tones so the staff Audit Log and the patient "Who Accessed My Chart" view
 * agree on wording.
 */

export const AUDIT_ACTIONS = {
  VIEW_PATIENT_CHART: { label: 'Viewed patient chart', tone: 'neutral' },
  RELEASE_LAB_RESULT: { label: 'Released lab result', tone: 'green' },
  TOGGLE_CONFIDENTIAL: { label: 'Changed note confidentiality', tone: 'amber' },
  MODERATE_COMMUNITY_POST: { label: 'Moderated community post', tone: 'red' },
  HIDE_CIRCLE_MESSAGE: { label: 'Hid healing-circle message', tone: 'red' },
  EXPORT_FHIR: { label: 'Exported FHIR health record', tone: 'blue' },
  OVERRIDE_DDI_WARNING: { label: 'Overrode drug-interaction warning', tone: 'red' },
  SIGN_DISCHARGE_SUMMARY: { label: 'Signed discharge summary', tone: 'green' },
  LOG_EMAR_ADMINISTRATION: { label: 'Recorded a medication dose (eMAR)', tone: 'blue' },
  SELF_REGISTER_STAFF: { label: 'Self-registered as staff', tone: 'amber' },
  APPROVE_STAFF_ACCOUNT: { label: 'Approved staff account', tone: 'green' },
  REJECT_STAFF_ACCOUNT: { label: 'Rejected staff application', tone: 'red' },
  // Clinical audit trail (mutations).
  USER_CREATED: { label: 'Created user', tone: 'blue' },
  USER_APPROVED: { label: 'Approved user', tone: 'green' },
  USER_UPDATED: { label: 'Updated user', tone: 'amber' },
  ROLE_UPDATED: { label: 'Changed user role', tone: 'amber' },
  USER_DELETED: { label: 'Deleted user', tone: 'red' },
  PATIENT_CREATED: { label: 'Created patient chart', tone: 'green' },
  PATIENT_UPDATED: { label: 'Updated patient chart', tone: 'amber' },
  PATIENT_DELETED: { label: 'Deleted patient chart', tone: 'red' },
  ENCOUNTER_CREATED: { label: 'Created encounter', tone: 'green' },
  ENCOUNTER_UPDATED: { label: 'Updated encounter', tone: 'amber' },
  INVOICE_CREATED: { label: 'Raised invoice', tone: 'blue' },
  INVOICE_PAID: { label: 'Marked invoice paid', tone: 'green' },
  PASSWORD_RESET: { label: 'Reset password', tone: 'red' },
}

/** All action codes, for populating filter dropdowns. */
export const AUDIT_ACTION_CODES = Object.keys(AUDIT_ACTIONS)

export function auditActionLabel(action) {
  return AUDIT_ACTIONS[action]?.label ?? action
}

export function auditActionTone(action) {
  return AUDIT_ACTIONS[action]?.tone ?? 'neutral'
}

/**
 * Trigger a client-side download of a JSON document (used for the portable
 * FHIR R4 bundle). Creating an object URL + programmatic click avoids needing
 * any server-side content-disposition handling.
 */
export function downloadJson(data, filename) {
  const blob = new Blob([JSON.stringify(data, null, 2)], {
    type: 'application/json',
  })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
