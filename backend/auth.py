"""JWT authentication and password helpers for the Hospital EMR."""
import hashlib
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from config import is_production
from database import get_db
from models import User

# --------------------------------------------------------------------------- #
# Fail-closed signing key
# --------------------------------------------------------------------------- #
# A signing key shorter than this is brute-forcible for HS256; the placeholders
# below are values people copy-paste from tutorials and must never reach
# production (where a leaked key lets anyone mint valid tokens).
MIN_SECRET_KEY_LENGTH = 32
_DEV_SECRET_KEY = "dev-secret-change-me-in-production-please-set-SECRET_KEY"
_PLACEHOLDER_SECRETS = {
    "secret",
    "changeme",
    "change-me",
    "change_me",
    "dev",
    "development",
    "test",
    "password",
    "secretkey",
    "secret-key",
    "your-secret-key",
    "mysecret",
    # The known dev-only default, lower-cased for the comparison.
    _DEV_SECRET_KEY.lower(),
}

# Login tokens last at most one clinical shift. Anything the env / caller asks
# for beyond this is clamped down so a mis-set variable (or a rogue call) can
# never hand out week-long bearer tokens.
MAX_ACCESS_TOKEN_EXPIRE_MINUTES = 8 * 60  # 480 minutes == 8 hours


def validate_secret_key(value: Optional[str], *, production: bool) -> str:
    """Return a vetted JWT signing key, failing closed in production.

    In development a missing key falls back to a well-known dev default so local
    runs and the test suite keep working. In production a missing, short or
    placeholder value raises :class:`RuntimeError`, refusing to start with a
    guessable signing key.
    """
    if not production:
        return value or _DEV_SECRET_KEY

    candidate = (value or "").strip()
    if not candidate:
        raise RuntimeError(
            "SECRET_KEY must be set when ENV=production; refusing to start."
        )
    if len(candidate) < MIN_SECRET_KEY_LENGTH:
        raise RuntimeError(
            "SECRET_KEY must be at least "
            f"{MIN_SECRET_KEY_LENGTH} characters when ENV=production."
        )
    if candidate.lower() in _PLACEHOLDER_SECRETS:
        raise RuntimeError(
            "SECRET_KEY is a common placeholder value; generate a strong random "
            "key before deploying to production."
        )
    return value  # type: ignore[return-value]


SECRET_KEY = validate_secret_key(
    # ``EMR_SECRET_KEY`` is kept as a legacy alias for existing deployments.
    os.getenv("SECRET_KEY") or os.getenv("EMR_SECRET_KEY"),
    production=is_production(),
)
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("EMR_TOKEN_EXPIRE_MINUTES", "120"))
# Never hand out a token that outlives a clinic shift, even if the env asks for
# it (a stale week-long token is a liability once a device is lost or stolen).
ACCESS_TOKEN_EXPIRE_MINUTES = max(
    1, min(ACCESS_TOKEN_EXPIRE_MINUTES, MAX_ACCESS_TOKEN_EXPIRE_MINUTES)
)

# Password-reset tokens are short-lived, single-purpose JWTs. The distinct
# ``purpose`` claim stops one from ever being replayed as a normal access token
# (``decode_access_token`` rejects it outright).
PASSWORD_RESET_PURPOSE = "password_reset"
PASSWORD_RESET_EXPIRE_MINUTES = int(
    os.getenv("EMR_PASSWORD_RESET_EXPIRE_MINUTES", "15")
)
# Minimum length for a clinic-app password, shared by every reset / registration
# surface so the policy lives in one place.
PASSWORD_MIN_LENGTH = 10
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
    """Create a signed JWT access token, capped at one clinic shift.

    The requested lifetime is clamped to ``MAX_ACCESS_TOKEN_EXPIRE_MINUTES`` so
    neither a mis-configured environment nor a caller can mint a long-lived
    (week-long) bearer token.
    """
    to_encode = data.copy()
    lifetime = expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    max_lifetime = timedelta(minutes=MAX_ACCESS_TOKEN_EXPIRE_MINUTES)
    if lifetime > max_lifetime:
        lifetime = max_lifetime
    expire = datetime.now(timezone.utc) + lifetime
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


def password_fingerprint(hashed_password: str) -> str:
    """Short SHA-256 fingerprint of a stored password hash.

    Embedded in reset tokens as ``"pwfp"`` so the token is bound to the exact
    password it was issued against. Rotating the password (i.e. using the link
    once) changes the hash and invalidates any still-outstanding token.
    """
    digest = hashlib.sha256((hashed_password or "").encode("utf-8")).hexdigest()
    return digest[:16]


def create_password_reset_token(user_id: int, hashed_password: str) -> str:
    """Mint a short-lived, single-purpose JWT used to reset one user's password.

    The token carries ``purpose="password_reset"``, ``sub=<user id>`` and a
    ``pwfp`` fingerprint of the user's *current* password hash. The fingerprint
    makes the link single-use: once the password changes, the token can never be
    replayed (see the ``/auth/reset-password`` router).
    """
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "purpose": PASSWORD_RESET_PURPOSE,
        "iat": now,
        "exp": now + timedelta(minutes=PASSWORD_RESET_EXPIRE_MINUTES),
        "pwfp": password_fingerprint(hashed_password),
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
