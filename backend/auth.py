"""JWT authentication and password helpers for the Hospital EMR."""
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from database import get_db
from models import User

SECRET_KEY = (
    os.getenv("SECRET_KEY")
    # ``EMR_SECRET_KEY`` is kept as a legacy alias for existing deployments.
    or os.getenv("EMR_SECRET_KEY")
    # Dev-only default; must be >= 32 bytes for HS256. Override in production.
    or "dev-secret-change-me-in-production-please-set-SECRET_KEY"
)
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("EMR_TOKEN_EXPIRE_MINUTES", "120"))

# Password-reset tokens are short-lived, single-purpose JWTs. The distinct
# ``purpose`` claim stops one from ever being replayed as a normal access token
# (``decode_access_token`` rejects it outright).
PASSWORD_RESET_PURPOSE = "password_reset"
PASSWORD_RESET_EXPIRE_MINUTES = int(
    os.getenv("EMR_PASSWORD_RESET_EXPIRE_MINUTES", "15")
)
PASSWORD_MIN_LENGTH = 8
# One generic message so a caller can never tell whether an email is registered
# (prevents account enumeration).
FORGOT_PASSWORD_MESSAGE = (
    "If an account exists for that email, a reset link has been sent."
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")


# --------------------------------------------------------------------------- #
# Role groups (shared by the router guards)
# --------------------------------------------------------------------------- #
SUPER_ADMIN_ROLES = ("super_admin", "admin")
CLINICAL_ROLES = ("super_admin", "admin", "doctor", "nurse")
MANAGE_ROLES = ("super_admin", "admin", "doctor")
# Everyone who legitimately needs to see a patient's chart.
CARE_TEAM_ROLES = ("super_admin", "admin", "doctor", "nurse", "lab_tech", "pharmacist")
ALL_ROLES = (
    "super_admin",
    "admin",
    "doctor",
    "nurse",
    "pharmacist",
    "lab_tech",
    "storekeeper",
    "patient",
)
PHARMACY_ROLES = ("super_admin", "admin", "pharmacist")
LAB_TECH_ROLES = ("super_admin", "admin", "lab_tech")
STORE_ROLES = ("super_admin", "admin", "storekeeper")
# Roles a member of the public may request through the self-service staff
# onboarding form. Privileged admin roles and ``patient`` are excluded so a
# public sign-up can never escalate privileges.
STAFF_SIGNUP_ROLES = ("doctor", "nurse", "pharmacist", "lab_tech", "storekeeper")
# Scan4Safety storekeeper workspace: the stores desk plus the pharmacists and
# admins who legitimately receive, issue and quarantine stock.
STORE_CONSOLE_ROLES = ("super_admin", "admin", "storekeeper", "pharmacist")
# Staff who may raise and read hospital invoices (billing desk).
BILLING_ROLES = ("super_admin", "admin", "doctor", "nurse", "pharmacist")
# Settling an invoice from a cash/offline payment is an admin-only privilege.
BILLING_SETTLE_ROLES = SUPER_ADMIN_ROLES
# Scriptural-healing chaplaincy desk: super admins and the clinical care team
# may review prayer requests and mark them as prayed for.
CHAPLAINCY_ROLES = ("super_admin", "admin", "doctor", "nurse")
# Hospital staff who take part in patient care-team messaging (Stage 2). These
# roles may use the staff messaging desk and be the staff counterpart of a
# patient's ``care_team`` conversation. Every staff role is messaging-capable so
# the same WhatsApp-style inbox is available to the whole care team; the
# ``patient`` role uses the separate portal inbox instead.
MESSAGING_STAFF_ROLES = (
    "super_admin",
    "admin",
    "doctor",
    "nurse",
    "pharmacist",
    "lab_tech",
    "storekeeper",
)


# --------------------------------------------------------------------------- #
# Password hashing (bcrypt)
# --------------------------------------------------------------------------- #
def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Check a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


# --------------------------------------------------------------------------- #
# JWT helpers
# --------------------------------------------------------------------------- #
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed JWT access token."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Decode a JWT, raising 401 on any validation failure.

    A password-reset token (``purpose == "password_reset"``) is explicitly
    rejected so it can never be swapped in for a normal bearer token.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if payload.get("purpose") == PASSWORD_RESET_PURPOSE:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def create_password_reset_token(user_id: int) -> str:
    """Mint a short-lived, single-purpose JWT used to reset one user's password.

    The token carries ``purpose="password_reset"`` and ``sub=<user id>`` so it
    is useless as a login credential (see :func:`decode_access_token`).
    """
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "purpose": PASSWORD_RESET_PURPOSE,
        "iat": now,
        "exp": now + timedelta(minutes=PASSWORD_RESET_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_password_reset_token(token: str) -> dict:
    """Validate a password-reset JWT and return its claims.

    Checks the signature and expiry (via :func:`jwt.decode`) plus the
    ``purpose`` claim. Every failure raises a single generic ``400`` so the
    client cannot distinguish a malformed token from an expired one.
    """
    invalid = HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Invalid or expired reset link. Please request a new one.",
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        raise invalid
    if payload.get("purpose") != PASSWORD_RESET_PURPOSE or not payload.get("sub"):
        raise invalid
    return payload


# --------------------------------------------------------------------------- #
# Dependencies
# --------------------------------------------------------------------------- #
def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve the authenticated user from the bearer token."""
    payload = decode_access_token(token)
    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.get(User, int(user_id))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User no longer exists",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )
    # Self-registered staff cannot use the console until an admin verifies them.
    account_status = user.account_status or "active"
    if account_status == "pending_approval":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff account is awaiting administrator approval",
        )
    if account_status == "suspended":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account has been suspended. Contact an administrator.",
        )
    return user


def require_roles(*roles: str):
    """Dependency factory: only allow the given roles through."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires one of roles: {', '.join(roles)}",
            )
        return current_user

    return _checker


def require_patient(current_user: User = Depends(get_current_user)) -> User:
    """Dependency: only allow users whose role is exactly ``patient``.

    Used by the ``/portal/**`` routes; per-record ownership (i.e. that the
    resource really belongs to the caller's linked Patient) is enforced
    separately by the portal router.
    """
    if current_user.role != "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Patient portal access only",
        )
    return current_user
