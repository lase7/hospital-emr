"""Security & Compliance routes: the audit trail.

Two views share one underlying ``audit_logs`` table:

* ``GET /audit-logs`` (super-admin only) — the hospital-wide trail with filters
  by action, resource type, actor role, patient and a free-text search, newest
  first. Patient identity is included because compliance officers need it.
* ``GET /portal/privacy/access-log`` (patient) — the self-scoped "Who Accessed
  My Chart" list. It only ever returns entries for the caller's own chart and
  never exposes another patient's identity.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import String, cast, func, or_
from sqlalchemy.orm import Session

import schemas
from auth import require_patient, require_roles
from database import get_db
from models import AuditLog, Patient, User
from routers.portal import _linked_patient

router = APIRouter(tags=["audit"])

# The hospital-wide audit trail is strictly super-admin (an ``admin`` gets 403).
_audit_guard = require_roles("super_admin")


def _serialize(log: AuditLog, patient: Optional[Patient] = None) -> schemas.AuditLogOut:
    patient = patient or log.patient
    return schemas.AuditLogOut(
        id=log.id,
        # Spec-named fields.
        actor_id=log.actor_id,
        resource_type=log.resource_type,
        resource_id=log.resource_id,
        # Legacy aliases (same underlying values).
        actor_user_id=log.actor_id,
        target_type=log.resource_type,
        target_id=log.resource_id,
        actor_name=log.actor_name,
        actor_role=log.actor_role,
        action=log.action,
        patient_id=log.patient_id,
        patient_name=(
            f"{patient.first_name} {patient.last_name}" if patient is not None else None
        ),
        patient_mrn=patient.mrn if patient is not None else None,
        ip_address=log.ip_address,
        details=log.details,
        created_at=log.created_at,
    )


@router.get("/audit-logs", response_model=List[schemas.AuditLogOut])
def list_audit_logs(
    action: Optional[str] = Query(None, description="Filter by action code"),
    resource_type: Optional[str] = Query(
        None, description="Filter by resource type (e.g. patient, encounter)"
    ),
    actor_role: Optional[str] = Query(None, description="Filter by actor role"),
    patient_id: Optional[int] = Query(None, description="Filter by patient"),
    search: Optional[str] = Query(
        None, description="Free-text search over actor name or details"
    ),
    q: Optional[str] = Query(None, description="Legacy alias for ``search``"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _user: User = Depends(_audit_guard),
):
    """List audit events (hospital-wide), newest first.

    Restricted to the ``super_admin`` role; any other role receives a ``403``.
    """
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action == action)
    if resource_type:
        query = query.filter(AuditLog.resource_type == resource_type)
    if actor_role:
        query = query.filter(AuditLog.actor_role == actor_role)
    if patient_id is not None:
        query = query.filter(AuditLog.patient_id == patient_id)

    term = (search or q or "").strip()
    if term:
        like = f"%{term.lower()}%"
        query = query.filter(
            or_(
                func.lower(func.coalesce(AuditLog.actor_name, "")).like(like),
                func.lower(
                    func.coalesce(cast(AuditLog.details, String), "")
                ).like(like),
                func.lower(func.coalesce(AuditLog.resource_id, "")).like(like),
            )
        )
    rows = (
        query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [_serialize(row) for row in rows]


@router.get(
    "/portal/privacy/access-log", response_model=List[schemas.PortalAccessLogOut]
)
def my_access_log(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List who accessed the caller's own chart (newest first)."""
    patient = _linked_patient(db, current_user)
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.patient_id == patient.id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [
        schemas.PortalAccessLogOut(
            id=row.id,
            actor_name=row.actor_name,
            actor_role=row.actor_role,
            action=row.action,
            target_type=row.resource_type,
            created_at=row.created_at,
        )
        for row in rows
    ]
