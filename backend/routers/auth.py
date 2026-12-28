"""Authentication & user registration routes."""
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    status,
)
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

import audit
import schemas
from auth import (
    FORGOT_PASSWORD_MESSAGE,
    PASSWORD_MIN_LENGTH,
    create_access_token,
    create_password_reset_token,
    decode_password_reset_token,
    get_current_user,
    hash_password,
    verify_password,
)
from database import get_db
from email_service import _frontend_url, send_password_reset_email
from models import User

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=schemas.UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: schemas.UserCreate, db: Session = Depends(get_db)) -> User:
    """Register a new user (bootstrap-friendly for Phase 1)."""
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=schemas.Token)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> schemas.Token:
    """Exchange email + password for a JWT access token."""
    user = db.query(User).filter(User.email == form_data.username).first()
    if user is None or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Surface the onboarding lifecycle at the door so a pending applicant gets a
    # clear message instead of a session that is immediately refused.
    account_status = user.account_status or "active"
    if account_status == "pending_approval":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is awaiting administrator approval.",
        )
    if account_status == "suspended":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been suspended. Contact an administrator.",
        )

    token = create_access_token({"sub": str(user.id), "role": user.role})
    return schemas.Token(access_token=token, token_type="bearer")


@router.get("/me", response_model=schemas.UserOut)
def read_current_user(current_user: User = Depends(get_current_user)) -> User:
    """Return the currently authenticated user."""
    return current_user


# --------------------------------------------------------------------------- #
# Password reset (public, unauthenticated)
# --------------------------------------------------------------------------- #
@router.post("/forgot-password", response_model=schemas.MessageResponse)
def forgot_password(
    payload: schemas.ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> schemas.MessageResponse:
    """Email a password-reset link.

    Always returns the same generic ``200`` message regardless of whether the
    email is registered, so the endpoint cannot be used to enumerate accounts.
    """
    email = (payload.email or "").strip()
    user = db.query(User).filter(User.email == email).first()

    if user is not None:
        token = create_password_reset_token(user.id)
        reset_url = f"{_frontend_url()}/reset-password?token={token}"
        # Sent after the response is returned; a mail failure never breaks it.
        background_tasks.add_task(
            send_password_reset_email, user.email, user.full_name, reset_url
        )

    return schemas.MessageResponse(message=FORGOT_PASSWORD_MESSAGE)


@router.post("/reset-password", response_model=schemas.MessageResponse)
def reset_password(
    payload: schemas.ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> schemas.MessageResponse:
    """Consume a reset token and set the user's new password."""
    if len(payload.new_password or "") < PASSWORD_MIN_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Password must be at least {PASSWORD_MIN_LENGTH} characters long.",
        )

    claims = decode_password_reset_token(payload.token)
    user = db.get(User, int(claims["sub"]))
    if user is None:
        # The subject may have been deleted since the link was issued.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset link. Please request a new one.",
        )

    user.hashed_password = hash_password(payload.new_password)
    db.commit()

    # Record the successful reset (never the password or the raw token).
    audit.log_audit(
        db,
        user,
        audit.PASSWORD_RESET,
        resource_type="user",
        resource_id=user.id,
        details={"email": user.email, "method": "reset-link"},
        request=request,
    )

    return schemas.MessageResponse(
        message="Your password has been reset. You can now sign in."
    )
