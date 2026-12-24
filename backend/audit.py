"""Audit-trail helpers for the Hospital EMR.

A single ``log_audit_event`` call records one sensitive action (viewing a chart,
releasing a lab result, toggling clinical confidentiality, moderating community
content, exporting an FHIR bundle) as an immutable :class:`~models.AuditLog`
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
    """Persist one audit entry and return it (or ``None`` if logging failed).

    ``db`` is the request-scoped session; the helper commits its own row so a
    caller that raises later (e.g. a 404) still leaves an audit trail when it has
    already performed the sensitive read/action.
    """
    try:
        entry = AuditLog(
            actor_user_id=getattr(user, "id", None),
            actor_name=getattr(user, "full_name", None),
            actor_role=getattr(user, "role", None),
            action=action,
            target_type=target_type,
            target_id=None if target_id is None else str(target_id),
            patient_id=patient_id,
            ip_address=client_ip(request),
            details=details,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return entry
    except Exception:  # pragma: no cover - auditing must never break a request
        db.rollback()
        return None
