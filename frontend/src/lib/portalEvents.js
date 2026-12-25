/**
 * Cross-component DOM events for the patient portal.
 *
 * The mobile shell shows an "unpaid bills" badge in its tab bar, but the
 * authoritative invoice list lives inside <PortalBilling />. Rather than
 * poll, that page announces changes here and the shell listens — so the badge
 * stays correct after a payment without either component importing the other.
 */

/** Fired whenever the patient's invoice state may have changed. */
export const PORTAL_BILLS_CHANGED = 'portal:bills-changed'

/** Announce the current number of unpaid invoices (best-effort). */
export function announceBillsChanged(unpaidCount) {
  if (typeof window === 'undefined') return
  window.dispatchEvent(
    new CustomEvent(PORTAL_BILLS_CHANGED, { detail: { unpaidCount } }),
  )
}
