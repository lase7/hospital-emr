"""Patient Community Platform routes (Stage 1).

Self-scoped, pseudonymous peer support. Every route lives under
``/portal/community`` and requires an authenticated user with ``role ==
"patient"`` (``require_patient``); the caller's own ``Patient`` record is
resolved with ``_linked_patient``.

Privacy contract (enforced here, not just in the UI):

* A patient's real name, email, MRN and internal ``patient_id`` never appear in
  any response — only their chosen ``display_handle`` and ``avatar_color``.
* A patient may *browse* lounges/posts without opting in, but posting, replying,
  reacting and reporting all require ``opted_in == True`` (a handle + accepted
  guidelines).
* Reporting flags a post for staff/chaplaincy review. It never hides the post,
  never bans the author and never reveals the reporter.
"""
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

import audit
import schemas
from auth import SUPER_ADMIN_ROLES, require_patient, require_roles
from database import get_db
from models import (
    CommunityPost,
    CommunityProfile,
    Lounge,
    Patient,
    PostReaction,
    PostReply,
    User,
    utcnow,
)
from routers.portal import _linked_patient

router = APIRouter(prefix="/portal/community", tags=["community"])
# Staff/chaplaincy moderation surface (super-admin/admin only).
staff_router = APIRouter(prefix="/community", tags=["community"])
_staff_guard = require_roles(*SUPER_ADMIN_ROLES)

# Fixed order so reaction payloads are always deterministic and complete.
REACTION_TYPES = ("strength", "praying", "celebrating")
_ANONYMOUS_HANDLE = "Anonymous"
_DEFAULT_AVATAR = "slate"

# Returned to a patient who tries to write before joining the community.
_OPT_IN_REQUIRED = (
    "Join the community first — choose a display handle and accept the "
    "community guidelines before posting, replying or reacting."
)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _get_profile(db: Session, patient: Patient) -> Optional[CommunityProfile]:
    return (
        db.query(CommunityProfile)
        .filter(CommunityProfile.patient_id == patient.id)
        .first()
    )


def _require_opted_in(db: Session, patient: Patient) -> CommunityProfile:
    """Return the caller's opted-in profile, or raise 403."""
    profile = _get_profile(db, patient)
    if profile is None or not profile.opted_in:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=_OPT_IN_REQUIRED
        )
    return profile


def _handle_map(
    db: Session, patient_ids: List[int]
) -> Dict[int, CommunityProfile]:
    """Map ``patient_id -> CommunityProfile`` for a batch of authors."""
    unique_ids = {pid for pid in patient_ids if pid is not None}
    if not unique_ids:
        return {}
    profiles = (
        db.query(CommunityProfile)
        .filter(CommunityProfile.patient_id.in_(unique_ids))
        .all()
    )
    return {profile.patient_id: profile for profile in profiles}


def _author_identity(profile: Optional[CommunityProfile]) -> tuple:
    """Return ``(display_handle, avatar_color)`` — never a real identity."""
    if profile is None:
        return _ANONYMOUS_HANDLE, _DEFAULT_AVATAR
    return profile.display_handle, profile.avatar_color or "brand"


def _reaction_counts(db: Session, post_ids: List[int]) -> Dict[int, Dict[str, int]]:
    """Aggregate reaction counts per post for the given post ids."""
    counts: Dict[int, Dict[str, int]] = {}
    if post_ids:
        rows = (
            db.query(
                PostReaction.post_id,
                PostReaction.reaction_type,
                func.count(PostReaction.id),
            )
            .filter(PostReaction.post_id.in_(post_ids))
            .group_by(PostReaction.post_id, PostReaction.reaction_type)
            .all()
        )
        for post_id, reaction_type, count in rows:
            counts.setdefault(post_id, {})[reaction_type] = count
    return counts


def _my_reactions(
    db: Session, post_ids: List[int], patient_id: int
) -> Dict[int, List[str]]:
    """Reaction types the given patient has left, per post."""
    mine: Dict[int, List[str]] = {}
    if post_ids:
        rows = (
            db.query(PostReaction.post_id, PostReaction.reaction_type)
            .filter(
                PostReaction.post_id.in_(post_ids),
                PostReaction.patient_id == patient_id,
            )
            .all()
        )
        for post_id, reaction_type in rows:
            mine.setdefault(post_id, []).append(reaction_type)
    return mine


def _reply_counts(db: Session, post_ids: List[int]) -> Dict[int, int]:
    """Number of visible replies per post."""
    if not post_ids:
        return {}
    rows = (
        db.query(PostReply.post_id, func.count(PostReply.id))
        .filter(PostReply.post_id.in_(post_ids), PostReply.is_hidden.is_(False))
        .group_by(PostReply.post_id)
        .all()
    )
    return {post_id: count for post_id, count in rows}


def _ordered_reaction_counts(raw: Dict[str, int]) -> Dict[str, int]:
    """Guarantee every reaction type is present (0 when unused)."""
    return {reaction: int(raw.get(reaction, 0)) for reaction in REACTION_TYPES}


def _serialize_posts(
    db: Session, posts: List[CommunityPost], current_patient_id: int
) -> List[schemas.CommunityPostOut]:
    """Serialise posts with handles, reaction counts and reply counts."""
    post_ids = [post.id for post in posts]
    profiles = _handle_map(db, [post.author_patient_id for post in posts])
    counts = _reaction_counts(db, post_ids)
    mine = _my_reactions(db, post_ids, current_patient_id)
    reply_counts = _reply_counts(db, post_ids)

    out: List[schemas.CommunityPostOut] = []
    for post in posts:
        handle, color = _author_identity(profiles.get(post.author_patient_id))
        out.append(
            schemas.CommunityPostOut(
                id=post.id,
                post_type=post.post_type,
                lounge_id=post.lounge_id,
                title=post.title,
                body=post.body,
                created_at=post.created_at,
                author_handle=handle,
                author_avatar_color=color,
                reaction_counts=_ordered_reaction_counts(counts.get(post.id, {})),
                my_reactions=sorted(mine.get(post.id, [])),
                reply_count=int(reply_counts.get(post.id, 0)),
                is_reported=bool(post.is_reported),
            )
        )
    return out


def _serialize_replies(
    db: Session, replies: List[PostReply]
) -> List[schemas.PostReplyOut]:
    profiles = _handle_map(db, [reply.author_patient_id for reply in replies])
    out: List[schemas.PostReplyOut] = []
    for reply in replies:
        handle, color = _author_identity(profiles.get(reply.author_patient_id))
        out.append(
            schemas.PostReplyOut(
                id=reply.id,
                post_id=reply.post_id,
                body=reply.body,
                created_at=reply.created_at,
                author_handle=handle,
                author_avatar_color=color,
            )
        )
    return out


def _visible_post(db: Session, post_id: int) -> CommunityPost:
    """Fetch a non-hidden post or raise 404."""
    post = db.get(CommunityPost, post_id)
    if post is None or post.is_hidden:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Post not found"
        )
    return post


# --------------------------------------------------------------------------- #
# Profile (opt-in gate)
# --------------------------------------------------------------------------- #
@router.get("/profile", response_model=schemas.CommunityProfileOut)
def get_my_community_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Return the caller's community profile (opted-out default when new)."""
    patient = _linked_patient(db, current_user)
    profile = _get_profile(db, patient)
    if profile is None:
        return schemas.CommunityProfileOut(opted_in=False)
    return profile


@router.put("/profile", response_model=schemas.CommunityProfileOut)
def upsert_my_community_profile(
    payload: schemas.CommunityProfileUpsert,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Set/update the caller's pseudonymous handle, avatar, bio and opt-in."""
    patient = _linked_patient(db, current_user)
    profile = _get_profile(db, patient)

    if payload.opted_in and not payload.accepted_guidelines:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "You must accept the community guidelines before opting in. "
                + schemas.COMMUNITY_GUIDELINES
            ),
        )

    # Handles are unique, case-insensitively.
    clash = (
        db.query(CommunityProfile)
        .filter(
            func.lower(CommunityProfile.display_handle)
            == payload.display_handle.lower(),
            CommunityProfile.patient_id != patient.id,
        )
        .first()
    )
    if clash is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"The handle {payload.display_handle!r} is already taken.",
        )

    if profile is None:
        profile = CommunityProfile(
            patient_id=patient.id,
            display_handle=payload.display_handle,
            avatar_color=payload.avatar_color,
            bio=payload.bio,
            opted_in=payload.opted_in,
        )
        db.add(profile)
    else:
        profile.display_handle = payload.display_handle
        profile.avatar_color = payload.avatar_color
        profile.bio = payload.bio
        profile.opted_in = payload.opted_in

    if payload.accepted_guidelines and profile.accepted_guidelines_at is None:
        profile.accepted_guidelines_at = utcnow()

    db.commit()
    db.refresh(profile)
    return profile


# --------------------------------------------------------------------------- #
# Lounges
# --------------------------------------------------------------------------- #
@router.get("/lounges", response_model=List[schemas.LoungeOut])
def list_lounges(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List support lounges with their (visible) post counts."""
    _linked_patient(db, current_user)  # ensure the caller has a linked chart
    lounges = db.query(Lounge).order_by(Lounge.id).all()
    counts = dict(
        db.query(CommunityPost.lounge_id, func.count(CommunityPost.id))
        .filter(
            CommunityPost.is_hidden.is_(False),
            CommunityPost.post_type == "lounge",
            CommunityPost.lounge_id.isnot(None),
        )
        .group_by(CommunityPost.lounge_id)
        .all()
    )
    return [
        schemas.LoungeOut(
            id=lounge.id,
            slug=lounge.slug,
            name=lounge.name,
            description=lounge.description,
            category=lounge.category,
            icon=lounge.icon,
            post_count=int(counts.get(lounge.id, 0)),
        )
        for lounge in lounges
    ]


# --------------------------------------------------------------------------- #
# Posts
# --------------------------------------------------------------------------- #
@router.get("/posts", response_model=List[schemas.CommunityPostOut])
def list_posts(
    lounge_id: Optional[int] = Query(None, description="Filter to one lounge"),
    post_type: Optional[schemas.CommunityPostType] = Query(
        None, description="Filter to lounge posts or Hope Wall milestones"
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List visible posts (newest first), optionally filtered."""
    patient = _linked_patient(db, current_user)
    query = db.query(CommunityPost).filter(CommunityPost.is_hidden.is_(False))
    if lounge_id is not None:
        query = query.filter(CommunityPost.lounge_id == lounge_id)
    if post_type is not None:
        query = query.filter(CommunityPost.post_type == post_type)
    posts = query.order_by(
        CommunityPost.created_at.desc(), CommunityPost.id.desc()
    ).all()
    return _serialize_posts(db, posts, patient.id)


@router.post(
    "/posts",
    response_model=schemas.CommunityPostOut,
    status_code=status.HTTP_201_CREATED,
)
def create_post(
    payload: schemas.CommunityPostCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Create a lounge conversation or a Hope Wall milestone (opt-in required)."""
    patient = _linked_patient(db, current_user)
    _require_opted_in(db, patient)

    lounge_id: Optional[int] = None
    if payload.post_type == "lounge":
        if payload.lounge_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A lounge post must reference a lounge_id.",
            )
        lounge = db.get(Lounge, payload.lounge_id)
        if lounge is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Lounge not found"
            )
        lounge_id = lounge.id

    post = CommunityPost(
        lounge_id=lounge_id,
        author_patient_id=patient.id,
        post_type=payload.post_type,
        title=payload.title,
        body=payload.body,
        is_reported=False,
        is_hidden=False,
    )
    db.add(post)
    db.commit()
    db.refresh(post)
    return _serialize_posts(db, [post], patient.id)[0]


# --------------------------------------------------------------------------- #
# Replies (threaded under a post)
# --------------------------------------------------------------------------- #
@router.get(
    "/posts/{post_id}/replies", response_model=List[schemas.PostReplyOut]
)
def list_replies(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List a post's visible replies, oldest first."""
    _linked_patient(db, current_user)
    _visible_post(db, post_id)
    replies = (
        db.query(PostReply)
        .filter(PostReply.post_id == post_id, PostReply.is_hidden.is_(False))
        .order_by(PostReply.created_at.asc(), PostReply.id.asc())
        .all()
    )
    return _serialize_replies(db, replies)


@router.post(
    "/posts/{post_id}/replies",
    response_model=schemas.PostReplyOut,
    status_code=status.HTTP_201_CREATED,
)
def create_reply(
    post_id: int,
    payload: schemas.PostReplyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Add a reply to a post's thread (opt-in required)."""
    patient = _linked_patient(db, current_user)
    _require_opted_in(db, patient)
    _visible_post(db, post_id)

    reply = PostReply(
        post_id=post_id,
        author_patient_id=patient.id,
        body=payload.body,
    )
    db.add(reply)
    db.commit()
    db.refresh(reply)
    return _serialize_replies(db, [reply])[0]


# --------------------------------------------------------------------------- #
# Reactions (empathy toggles)
# --------------------------------------------------------------------------- #
@router.post(
    "/posts/{post_id}/reactions", response_model=schemas.ReactionSummaryOut
)
def toggle_reaction(
    post_id: int,
    payload: schemas.ReactionToggleIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Toggle one empathy reaction on a post (opt-in required)."""
    patient = _linked_patient(db, current_user)
    _require_opted_in(db, patient)
    _visible_post(db, post_id)

    existing = (
        db.query(PostReaction)
        .filter(
            PostReaction.post_id == post_id,
            PostReaction.patient_id == patient.id,
            PostReaction.reaction_type == payload.reaction_type,
        )
        .first()
    )
    if existing is not None:
        db.delete(existing)
    else:
        db.add(
            PostReaction(
                post_id=post_id,
                patient_id=patient.id,
                reaction_type=payload.reaction_type,
            )
        )
    db.commit()

    counts = _reaction_counts(db, [post_id]).get(post_id, {})
    mine = _my_reactions(db, [post_id], patient.id).get(post_id, [])
    return schemas.ReactionSummaryOut(
        post_id=post_id,
        reaction_counts=_ordered_reaction_counts(counts),
        my_reactions=sorted(mine),
    )


# --------------------------------------------------------------------------- #
# Reporting (staff/chaplaincy review — never a ban)
# --------------------------------------------------------------------------- #
@router.post(
    "/posts/{post_id}/report", response_model=schemas.CommunityReportOut
)
def report_post(
    post_id: int,
    payload: schemas.CommunityReportIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Flag a post for review. Never hides the post or bans the author."""
    patient = _linked_patient(db, current_user)
    _require_opted_in(db, patient)
    post = _visible_post(db, post_id)

    # Idempotent: keep the first reporter's reason, never auto-hide the post.
    if not post.is_reported:
        post.is_reported = True
        post.report_reason = payload.reason
        db.commit()

    return schemas.CommunityReportOut(post_id=post.id, is_reported=True)


# --------------------------------------------------------------------------- #
# Staff moderation (super-admin / admin). Hiding a post is a "soft delete": the
# row is kept for the audit trail but excluded from every patient-facing list.
# --------------------------------------------------------------------------- #
@staff_router.post(
    "/posts/{post_id}/moderate", response_model=schemas.ModeratedPostOut
)
def moderate_post(
    post_id: int,
    payload: schemas.ModeratePostIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(_staff_guard),
):
    """Hide (or restore) a community post and record a MODERATE_COMMUNITY_POST event."""
    post = db.get(CommunityPost, post_id)
    if post is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Post not found"
        )

    post.is_hidden = payload.is_hidden
    db.commit()
    db.refresh(post)

    audit.log_audit_event(
        db,
        current_user,
        audit.MODERATE_COMMUNITY_POST,
        target_type="community_post",
        target_id=post.id,
        request=request,
        details={"is_hidden": bool(post.is_hidden), "reason": payload.reason},
    )
    return schemas.ModeratedPostOut(post_id=post.id, is_hidden=bool(post.is_hidden))
