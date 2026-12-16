"""Admin user-management routes (super admins only)."""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

import schemas
from auth import ALL_ROLES, SUPER_ADMIN_ROLES, hash_password, require_roles
from database import get_db
from models import User

router = APIRouter(prefix="/users", tags=["users"])

_ADMIN = require_roles(*SUPER_ADMIN_ROLES)


@router.get("/roles", response_model=schemas.RoleList)
def list_roles(_: User = Depends(_ADMIN)) -> schemas.RoleList:
    """Return the set of roles that can be assigned to a user."""
    return schemas.RoleList(roles=list(ALL_ROLES))


@router.get("/", response_model=List[schemas.UserOut])
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(_ADMIN),
):
    """List every user account."""
    return db.query(User).order_by(User.id).all()


@router.post("/", response_model=schemas.UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: schemas.UserCreate,
    db: Session = Depends(get_db),
    _: User = Depends(_ADMIN),
):
    """Create a new user with the given role."""
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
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


@router.put("/{user_id}", response_model=schemas.UserOut)
def update_user(
    user_id: int,
    payload: schemas.UserUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(_ADMIN),
):
    """Update a user's profile, role, password or active status."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    updates = payload.model_dump(exclude_unset=True)
    password = updates.pop("password", None)

    if "email" in updates and updates["email"] != user.email:
        if db.query(User).filter(User.email == updates["email"]).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
            )

    for field, value in updates.items():
        setattr(user, field, value)

    if password:
        user.hashed_password = hash_password(password)

    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(_ADMIN),
):
    """Delete a user account (cannot delete yourself)."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot delete your own account"
        )
    db.delete(user)
    db.commit()
    return None
