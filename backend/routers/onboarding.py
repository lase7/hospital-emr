"""Self-service onboarding: staff / patient registration + admin verification.

Two kinds of self-service sign-up feed one review pipeline:

* ``POST /onboarding/staff``  -- a member of staff applies for an account. The
  resulting :class:`~models.User` starts as ``pending_approval`` and cannot sign
  in until an administrator approves it. A matching :class:`~models.StaffProfile`
  captures the credentials (employee id, licence, department, ward).
* ``POST /onboarding/patient`` -- a patient registers for portal access. This is
  auto-approved: a ``role="patient"`` login is created together with its linked
  :class:`~models.Patient` chart (a fresh MRN is allocated automatically).

Administrators (``super_admin`` / ``admin``) work the review queue:

* ``GET  /onboarding/requests``                 -- list pending staff applications
* ``POST /onboarding/requests/{id}/approve``    -- activate + stamp the verifier
* ``POST /onboarding/requests/{id}/reject``     -- suspend the application
"""
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    status,
)
from sqlalchemy.orm import Session

import audit
import schemas
from auth import (
    STAFF_SIGNUP_ROLES,
    SUPER_ADMIN_ROLES,
    get_current_user,
    hash_password,
    require_roles,
)
from database import get_db
from email_service import (
    send_onboarding_approved_email,
    send_onboarding_received_email,
)
from models import Patient, StaffProfile, User

router = APIRouter(prefix="/onboarding", tags=["onboarding"])

_ADMIN = require_roles(*SUPER_ADMIN_ROLES)
_MRN_PREFIX = "MRN-"


def _utcnow() -> datetime:
    """Naive UTC timestamp (matches how the rest of the app stores times)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _generate_mrn(db: Session) -> str:
    """Allocate the next sequential medical record number (``MRN-100007``…)."""
    highest = 100000
    rows = db.query(Patient.mrn).filter(Patient.mrn.like(f"{_MRN_PREFIX}%")).all()
    for (mrn,) in rows:
        suffix = (mrn or "")[len(_MRN_PREFIX):]
        if suffix.isdigit():
            highest = max(highest, int(suffix))
    return f"{_MRN_PREFIX}{highest + 1}"


def _profile_out(profile: Optional[StaffProfile]) -> Optional[schemas.StaffProfileOut]:
    if profile is None:
        return None
    return schemas.StaffProfileOut.model_validate(profile)


def _result_for(
    user: User, patient: Optional[Patient] = None
) -> schemas.OnboardingResult:
    """Build the signup / decision response for a user (and its patient chart)."""
    return schemas.OnboardingResult(
        user_id=user.id,
        email=user.email,
        role=user.role,
        account_status=user.account_status or "active",
        is_active=user.is_active,
        staff_profile=_profile_out(user.staff_profile),
        patient_id=patient.id if patient is not None else None,
        mrn=patient.mrn if patient is not None else None,
    )


def _request_out(user: User) -> schemas.OnboardingRequestOut:
    """Shape a pending staff user for the admin review queue."""
    profile = user.staff_profile
    return schemas.OnboardingRequestOut(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        account_status=user.account_status or "active",
        is_active=user.is_active,
        phone=user.phone,
        created_at=profile.created_at if profile is not None else None,
        staff_profile=_profile_out(profile),
    )


def _get_staff_application(db: Session, user_id: int) -> User:
    """Fetch a pending staff application or raise a descriptive 4xx."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )
    if user.role == "patient" or user.staff_profile is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That account is not a staff onboarding application",
        )
    return user


# --------------------------------------------------------------------------- #
# Public self-registration
# --------------------------------------------------------------------------- #
@router.post(
    "/staff", response_model=schemas.OnboardingResult, status_code=status.HTTP_201_CREATED
)
def register_staff(
    payload: schemas.StaffSignup,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> schemas.OnboardingResult:
    """Apply for a staff account (requires administrator approval)."""
    if payload.role not in STAFF_SIGNUP_ROLES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Role {payload.role!r} is not available for self-registration",
        )
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
        )
    if (
        db.query(StaffProfile)
        .filter(StaffProfile.employee_id == payload.employee_id)
        .first()
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Employee ID already registered",
        )

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        role=payload.role,
        phone=payload.phone,
        account_status="pending_approval",
        is_active=True,
    )
    db.add(user)
    db.flush()  # assign user.id without committing the half-built row.

    profile = StaffProfile(
        user_id=user.id,
        employee_id=payload.employee_id,
        license_number=payload.license_number,
        department=payload.department or "General",
        specialty=payload.specialty,
        assigned_ward=payload.assigned_ward,
        phone=payload.phone,
        bio=payload.bio,
    )
    db.add(profile)
    db.commit()
    db.refresh(user)
    db.refresh(profile)

    # Acknowledge receipt of the application (sent after the response is
    # returned; failures are logged and never break the request).
    background_tasks.add_task(
        send_onboarding_received_email, user.email, user.full_name
    )

    audit.log_audit_event(
        db,
        None,
        audit.SELF_REGISTER_STAFF,
        target_type="user",
        target_id=user.id,
        request=request,
        details={"role": user.role, "employee_id": profile.employee_id},
    )
    return _result_for(user)


@router.post(
    "/patient",
    response_model=schemas.OnboardingResult,
    status_code=status.HTTP_201_CREATED,
)
def register_patient(
    payload: schemas.PatientSignup,
    db: Session = Depends(get_db),
) -> schemas.OnboardingResult:
    """Register a patient for portal access (auto-approved)."""
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
        )

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        role="patient",
        phone=payload.phone,
        account_status="active",
        is_active=True,
    )
    db.add(user)
    db.flush()

    patient = Patient(
        mrn=_generate_mrn(db),
        first_name=payload.first_name,
        last_name=payload.last_name,
        dob=payload.dob,
        gender=payload.gender,
        phone=payload.phone,
        blood_group=payload.blood_group,
        allergies=payload.allergies,
        address=payload.address,
        emergency_contact_name=payload.emergency_contact_name,
        emergency_contact_phone=payload.emergency_contact_phone,
        insurance_provider=payload.insurance_provider,
        insurance_number=payload.insurance_number,
        user_id=user.id,
    )
    db.add(patient)
    db.commit()
    db.refresh(user)
    db.refresh(patient)
    return _result_for(user, patient)


# --------------------------------------------------------------------------- #
# Current user's own onboarding status
# --------------------------------------------------------------------------- #
@router.get("/me", response_model=schemas.OnboardingResult)
def my_onboarding_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> schemas.OnboardingResult:
    """Return the signed-in user's account status (+ their linked patient)."""
    patient = (
        db.query(Patient).filter(Patient.user_id == current_user.id).first()
        if current_user.role == "patient"
        else None
    )
    return _result_for(current_user, patient)


# --------------------------------------------------------------------------- #
# Admin review queue
# --------------------------------------------------------------------------- #
@router.get("/requests", response_model=schemas.OnboardingRequestList)
def list_requests(
    status_filter: Optional[schemas.AccountStatus] = Query(
        None, alias="status", description="Filter by account status."
    ),
    db: Session = Depends(get_db),
    _: User = Depends(_ADMIN),
) -> schemas.OnboardingRequestList:
    """List staff applications (defaults to those awaiting approval)."""
    query = db.query(User).filter(User.staff_profile.has())
    query = query.filter(
        User.account_status == (status_filter or "pending_approval")
    )
    users: List[User] = query.order_by(User.id.desc()).all()
    pending_count = (
        db.query(User)
        .filter(User.staff_profile.has(), User.account_status == "pending_approval")
        .count()
    )
    return schemas.OnboardingRequestList(
        requests=[_request_out(user) for user in users],
        pending_count=pending_count,
    )


@router.post(
    "/requests/{user_id}/approve", response_model=schemas.OnboardingResult
)
def approve_request(
    user_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    payload: Optional[schemas.OnboardingDecision] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(_ADMIN),
) -> schemas.OnboardingResult:
    """Approve a pending staff application and stamp the verifying admin."""
    user = _get_staff_application(db, user_id)

    user.account_status = "active"
    user.is_active = True
    profile = user.staff_profile
    profile.verified_by_user_id = current_user.id
    profile.verified_at = _utcnow()
    db.commit()
    db.refresh(user)

    # Welcome the newly approved member of staff with their sign-in link.
    background_tasks.add_task(
        send_onboarding_approved_email, user.email, user.full_name, user.role
    )

    audit.log_audit_event(
        db,
        current_user,
        audit.APPROVE_STAFF_ACCOUNT,
        target_type="user",
        target_id=user.id,
        request=request,
        details={"role": user.role, "note": payload.note if payload else None},
    )
    return _result_for(user)


@router.post("/requests/{user_id}/reject", response_model=schemas.OnboardingResult)
def reject_request(
    user_id: int,
    request: Request,
    payload: Optional[schemas.OnboardingDecision] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(_ADMIN),
) -> schemas.OnboardingResult:
    """Reject a pending staff application (suspends and disables the account)."""
    user = _get_staff_application(db, user_id)

    user.account_status = "suspended"
    user.is_active = False
    db.commit()
    db.refresh(user)

    audit.log_audit_event(
        db,
        current_user,
        audit.REJECT_STAFF_ACCOUNT,
        target_type="user",
        target_id=user.id,
        request=request,
        details={"role": user.role, "note": payload.note if payload else None},
    )
    return _result_for(user)
