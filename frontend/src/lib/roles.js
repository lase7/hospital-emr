/** Role metadata, demo accounts and the permission matrix for Phase 3 RBAC. */

export const ROLE_LABELS = {
  super_admin: 'Super Admin',
  admin: 'Administrator',
  doctor: 'Physician',
  nurse: 'Nurse',
  pharmacist: 'Pharmacist',
  lab_tech: 'Lab Technician',
  storekeeper: 'Storekeeper',
  patient: 'Patient',
}

export function roleLabel(role) {
  if (!role) return 'User'
  return ROLE_LABELS[role] ?? role
}

// Tone used for role badges (maps to the <Badge /> component tones).
export const ROLE_TONES = {
  super_admin: 'brand',
  admin: 'blue',
  doctor: 'brand',
  nurse: 'green',
  pharmacist: 'amber',
  lab_tech: 'blue',
  storekeeper: 'neutral',
  patient: 'neutral',
}

/**
 * Permission -> roles that hold it. Kept in one place so the sidebar, route
 * guards and in-page action buttons all agree with the backend's guards.
 */
export const PERMISSIONS = {
  viewPatients: ['super_admin', 'admin', 'doctor', 'nurse', 'lab_tech', 'pharmacist'],
  managePatients: ['super_admin', 'admin', 'doctor'],
  viewEncounters: ['super_admin', 'admin', 'doctor', 'nurse', 'lab_tech', 'pharmacist'],
  manageEncounters: ['super_admin', 'admin', 'doctor', 'nurse'],
  viewVitals: ['super_admin', 'admin', 'doctor', 'nurse'],
  viewPrescriptions: ['super_admin', 'admin', 'doctor', 'nurse', 'lab_tech', 'pharmacist'],
  viewLab: ['super_admin', 'admin', 'doctor', 'nurse', 'lab_tech'],
  orderLab: ['super_admin', 'admin', 'doctor', 'nurse'],
  enterLabResults: ['super_admin', 'admin', 'lab_tech'],
  viewPharmacy: ['super_admin', 'admin', 'doctor', 'nurse', 'pharmacist'],
  dispense: ['super_admin', 'admin', 'pharmacist'],
  // Pharmacist Clinical Screening Workspace: verify / query / dispense a
  // prescription (the safety-gated workflow). Pharmacists + the admins above them.
  screenPrescriptions: ['super_admin', 'admin', 'pharmacist'],
  viewInventory: ['super_admin', 'admin', 'storekeeper', 'pharmacist', 'doctor', 'nurse'],
  manageInventory: ['super_admin', 'admin', 'storekeeper'],
  manageUsers: ['super_admin', 'admin'],
  // Onboarding review queue: verify / reject self-registered staff applications.
  manageOnboarding: ['super_admin', 'admin'],
  // Security & Compliance: the hospital-wide clinical audit trail is strictly
  // super-admin (an administrator is refused, matching the backend guard).
  viewAuditLog: ['super_admin'],
  // Staff billing desk: raise/read invoices, settle cash payments.
  viewBilling: ['super_admin', 'admin', 'doctor', 'nurse', 'pharmacist'],
  markInvoicePaid: ['super_admin', 'admin'],
  // Patient portal (self-service). Only the `patient` role holds these.
  viewPatientPortal: ['patient'],
  viewStaffDashboard: [
    'super_admin',
    'admin',
    'doctor',
    'nurse',
    'pharmacist',
    'lab_tech',
    'storekeeper',
  ],
  // Staff-facing appointment board (care team only, no storekeeper).
  viewAppointments: ['super_admin', 'admin', 'doctor', 'nurse', 'pharmacist', 'lab_tech'],
  // Care Team messaging desk (Stage 2). Peer-buddy threads are patients-only and
  // never appear here. Every staff role gets the same WhatsApp-style inbox; the
  // `patient` role reaches it through the portal (`viewPatientPortal`).
  viewMessages: [
    'super_admin',
    'admin',
    'doctor',
    'nurse',
    'pharmacist',
    'lab_tech',
    'storekeeper',
  ],
  // Shared mood / spirit check-ins surfaced on the staff triage rail.
  viewMoodAlerts: ['super_admin', 'admin', 'doctor', 'nurse'],
  // Doctor clinical worklist: patients ranked by NEWS2 early-warning acuity.
  viewWorklist: ['super_admin', 'admin', 'doctor', 'nurse'],
  // Nurse Workspace: the ward board + SBAR handovers + the eMAR. Ward-facing
  // clinical roles only (a patient/storekeeper/lab tech/pharmacist gets a 403).
  viewNursing: ['super_admin', 'admin', 'doctor', 'nurse'],
  // Discharge summary / TTO workflow (clinical documentation).
  viewDischargeSummary: [
    'super_admin',
    'admin',
    'doctor',
    'nurse',
    'lab_tech',
    'pharmacist',
  ],
  manageDischargeSummary: ['super_admin', 'admin', 'doctor', 'nurse'],
  // Signing locks the summary: a prescriber-level action (doctor / super-admin).
  signDischargeSummary: ['super_admin', 'admin', 'doctor'],
}

/** True when `role` holds `permission`. */
export function can(role, permission) {
  const allowed = PERMISSIONS[permission]
  if (!allowed) return false
  return allowed.includes(role)
}

/** Demo logins created by `python seed.py` (all share DEMO_PASSWORD). */
export const DEMO_PASSWORD = 'password123'

export const DEMO_ACCOUNTS = [
  { role: 'doctor', label: 'Doctor', email: 'doctor@hospital.local' },
  { role: 'super_admin', label: 'Super Admin', email: 'super_admin@hospital.local' },
  { role: 'nurse', label: 'Nurse', email: 'nurse@hospital.local' },
  { role: 'pharmacist', label: 'Pharmacist', email: 'pharmacist@hospital.local' },
  { role: 'lab_tech', label: 'Lab Tech', email: 'lab@hospital.local' },
  { role: 'storekeeper', label: 'Storekeeper', email: 'storekeeper@hospital.local' },
  { role: 'patient', label: 'Patient', email: 'patient@hospital.local' },
]
