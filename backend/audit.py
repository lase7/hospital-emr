"""Audit-trail helpers for the Hospital EMR.

A single ``log_audit`` call records one sensitive action -- a chart view, a lab
release, a confidentiality toggle, a moderation decision, an FHIR export, or a
clinical mutation (creating/updating a user, patient chart, encounter or
invoice, or resetting a password) -- as an immutable :class:`~models.AuditLog`
row. Logging must never break the primary request, so every failure is swallowed
and rolled back in isolation.

Action codes are plain strings so new ones can be added without a migration; the
shared constants below keep routers and the UI referring to the same values.
"""
from typing import Any, Optional

from fastapi import Request
from sqlalchemy.orm import Session

from models import AuditLog, User

# --- Action vocabulary (kept in sync with the frontend labels) ------------- #
VIEW_PATIENT_CHART = "VIEW_PATIENT_CHART"
RELEASE_LAB_RESULT = "RELEASE_LAB_RESULT"
TOGGLE_CONFIDENTIAL = "TOGGLE_CONFIDENTIAL"
MODERATE_COMMUNITY_POST = "MODERATE_COMMUNITY_POST"
HIDE_CIRCLE_MESSAGE = "HIDE_CIRCLE_MESSAGE"
EXPORT_FHIR = "EXPORT_FHIR"
# ePMA clinical-safety: a prescriber overrode a drug-drug interaction warning.
OVERRIDE_DDI_WARNING = "OVERRIDE_DDI_WARNING"
# A prescriber signed (locked) a discharge summary.
SIGN_DISCHARGE_SUMMARY = "SIGN_DISCHARGE_SUMMARY"
# A nurse logged a dose (given / refused / held / missed) on the eMAR.
LOG_EMAR_ADMINISTRATION = "LOG_EMAR_ADMINISTRATION"
# Pharmacy screening workflow: a pharmacist clinically verified a prescription,
# queried it back to the prescriber, or dispensed it from the queue.
VERIFY_PRESCRIPTION = "VERIFY_PRESCRIPTION"
QUERY_PRESCRIPTION = "QUERY_PRESCRIPTION"
DISPENSE_PRESCRIPTION = "DISPENSE_PRESCRIPTION"
# Scan4Safety storekeeper workspace: receiving a batch of stock, issuing stock
# out to a ward/clinic, and quarantining a recalled or damaged batch.
RECEIVE_INVENTORY_BATCH = "RECEIVE_INVENTORY_BATCH"
ISSUE_INVENTORY_BATCH = "ISSUE_INVENTORY_BATCH"
QUARANTINE_INVENTORY_BATCH = "QUARANTINE_INVENTORY_BATCH"
# Onboarding: a member of staff self-registers, and an admin verifies (or
# rejects) that pending application.
SELF_REGISTER_STAFF = "SELF_REGISTER_STAFF"
APPROVE_STAFF_ACCOUNT = "APPROVE_STAFF_ACCOUNT"
REJECT_STAFF_ACCOUNT = "REJECT_STAFF_ACCOUNT"
# Clinical audit trail (mutations): the change-tracking actions recorded by the
# admin/users, patients, encounters, invoices and auth routers.
USER_CREATED = "USER_CREATED"
USER_APPROVED = "USER_APPROVED"
USER_UPDATED = "USER_UPDATED"
ROLE_UPDATED = "ROLE_UPDATED"
USER_DELETED = "USER_DELETED"
PATIENT_CREATED = "PATIENT_CREATED"
PATIENT_UPDATED = "PATIENT_UPDATED"
PATIENT_DELETED = "PATIENT_DELETED"
ENCOUNTER_CREATED = "ENCOUNTER_CREATED"
ENCOUNTER_UPDATED = "ENCOUNTER_UPDATED"
INVOICE_CREATED = "INVOICE_CREATED"
INVOICE_PAID = "INVOICE_PAID"
PASSWORD_RESET = "PASSWORD_RESET"
# Authentication perimeter: a login attempt with bad credentials. Recorded so
# repeated guessing against one account or from one IP is visible in the trail
# (never stores the attempted password).
LOGIN_FAILED = "LOGIN_FAILED"

ALL_ACTIONS = (
    VIEW_PATIENT_CHART,
    RELEASE_LAB_RESULT,
    TOGGLE_CONFIDENTIAL,
    MODERATE_COMMUNITY_POST,
    HIDE_CIRCLE_MESSAGE,
    EXPORT_FHIR,
    OVERRIDE_DDI_WARNING,
    SIGN_DISCHARGE_SUMMARY,
    LOG_EMAR_ADMINISTRATION,
    VERIFY_PRESCRIPTION,
    QUERY_PRESCRIPTION,
    DISPENSE_PRESCRIPTION,
    RECEIVE_INVENTORY_BATCH,
    ISSUE_INVENTORY_BATCH,
    QUARANTINE_INVENTORY_BATCH,
    SELF_REGISTER_STAFF,
    APPROVE_STAFF_ACCOUNT,
    REJECT_STAFF_ACCOUNT,
    USER_CREATED,
    USER_APPROVED,
    USER_UPDATED,
    ROLE_UPDATED,
    USER_DELETED,
    PATIENT_CREATED,
    PATIENT_UPDATED,
    PATIENT_DELETED,
    ENCOUNTER_CREATED,
    ENCOUNTER_UPDATED,
    INVOICE_CREATED,
    INVOICE_PAID,
    PASSWORD_RESET,
    LOGIN_FAILED,
)


def client_ip(request: Optional[Request]) -> Optional[str]:
    """Best-effort client IP, honouring a reverse-proxy ``X-Forwarded-For``."""
    if request is None:
        return None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        # The left-most entry is the original client.
        return forwarded.split(",")[0].strip() or None
    if request.client is not None:
        return request.client.host
    return None


def _normalise_details(details: Optional[Any]) -> Optional[dict]:
    """Coerce the ``details`` argument into the JSON dict the column stores.

    A short human-readable string (the most common shape for a mutation summary)
    is wrapped as ``{"summary": ...}`` so the column stays structured and never
    leaks a password or raw token.
    """
    if details is None:
        return None
    if isinstance(details, str):
        return {"summary": details}
    return details


def log_audit(
    db: Session,
    actor: Optional[User],
    action: str,
    resource_type: Optional[str] = None,
    resource_id: Optional[Any] = None,
    details: Optional[Any] = None,
    request: Optional[Request] = None,
    *,
    patient_id: Optional[int] = None,
    actor_name: Optional[str] = None,
) -> Optional[AuditLog]:
    """Persist one clinical audit entry and return it (or ``None`` on failure).

    The single entry point for the change-tracking trail: ``actor`` is the user
    who performed the action (``None`` for a system / public event such as a
    self-service sign-up or a gateway webhook), ``action`` is a stable code from
    this module, ``resource_type`` / ``resource_id`` identify what changed and
    ``details`` is a brief human-readable summary of the change.

    ``actor_name`` overrides the name denormalised from ``actor`` — used for
    non-user actors such as ``"Flutterwave Webhook"`` where there is no
    :class:`~models.User` to read a name from.

    ``db`` is the request-scoped session; the helper commits its own row so a
    caller that raises later (e.g. a 404) still leaves a trail. Every failure is
    swallowed (and rolled back in isolation) so auditing can never break a
    clinical API request.
    """
    try:
        entry = AuditLog(
            actor_id=getattr(actor, "id", None),
            actor_name=actor_name or getattr(actor, "full_name", None),
            actor_role=getattr(actor, "role", None),
            action=action,
            resource_type=resource_type,
            resource_id=None if resource_id is None else str(resource_id),
            patient_id=patient_id,
            ip_address=client_ip(request),
            details=_normalise_details(details),
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return entry
    except Exception:  # pragma: no cover - auditing must never break a request
        db.rollback()
        return None


def log_audit_event(
    db: Session,
    user: Optional[User],
    action: str,
    *,
    target_type: Optional[str] = None,
    target_id: Optional[Any] = None,
    patient_id: Optional[int] = None,
    request: Optional[Request] = None,
    details: Optional[dict] = None,
) -> Optional[AuditLog]:
    """Backwards-compatible alias for :func:`log_audit`.

    Kept so the existing callers that still use the ``target_type`` /
    ``target_id`` keyword names keep working; new code should call
    :func:`log_audit` directly.
    """
    return log_audit(
        db,
        user,
        action,
        resource_type=target_type,
        resource_id=target_id,
        details=details,
        request=request,
        patient_id=patient_id,
    )
