"""Tests for the Patient Community Platform (``/portal/community``).

Covers the opt-in gate, privacy isolation (real names / MRNs / emails never
leak), lounge listing with post counts, post creation & filtering, reaction
toggling, threaded replies and post reporting.
"""
import json

import pytest

import models

BASE = "/portal/community"
PROFILE = f"{BASE}/profile"
LOUNGES = f"{BASE}/lounges"
POSTS = f"{BASE}/posts"

REACTION_TYPES = ("strength", "praying", "celebrating")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _seed_lounges(db_session):
    rows = [
        ("recovery-rehab", "Recovery & Rehab", "recovery", "Activity"),
        ("chronic-care-warriors", "Chronic Care Warriors", "chronic", "HeartPulse"),
        ("post-surgery-support", "Post-Surgery Support", "surgery", "Stethoscope"),
        ("daily-encouragement", "Daily Encouragement", "encouragement", "Sun"),
    ]
    lounges = []
    for slug, name, category, icon in rows:
        lounge = models.Lounge(
            slug=slug,
            name=name,
            description=f"{name} description",
            category=category,
            icon=icon,
        )
        db_session.add(lounge)
        lounges.append(lounge)
    db_session.commit()
    for lounge in lounges:
        db_session.refresh(lounge)
    return lounges


def _join(client, headers, handle, color="brand", bio=None):
    """Opt the caller into the community with a handle."""
    return client.put(
        PROFILE,
        json={
            "display_handle": handle,
            "avatar_color": color,
            "bio": bio,
            "opted_in": True,
            "accepted_guidelines": True,
        },
        headers=headers,
    )


def _create_lounge_post(client, headers, lounge_id, body="Hello lounge", title=None):
    return client.post(
        POSTS,
        json={
            "post_type": "lounge",
            "lounge_id": lounge_id,
            "title": title,
            "body": body,
        },
        headers=headers,
    )


# --------------------------------------------------------------------------- #
# Auth + role gates
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("path", [PROFILE, LOUNGES, POSTS])
def test_endpoints_require_auth(client, path):
    assert client.get(path).status_code == 401


def test_non_patient_role_is_forbidden(client, auth_headers):
    assert client.get(PROFILE, headers=auth_headers).status_code == 403
    assert client.get(POSTS, headers=auth_headers).status_code == 403
    assert client.put(
        PROFILE,
        json={"display_handle": "Doc", "opted_in": True, "accepted_guidelines": True},
        headers=auth_headers,
    ).status_code == 403


def test_patient_without_linked_record_gets_404(client, patient_headers):
    assert client.get(PROFILE, headers=patient_headers).status_code == 404
    assert client.get(LOUNGES, headers=patient_headers).status_code == 404


# --------------------------------------------------------------------------- #
# Profile / opt-in
# --------------------------------------------------------------------------- #
def test_new_profile_defaults_to_opted_out(client, portal_setup):
    res = client.get(PROFILE, headers=portal_setup["headers_a"])
    assert res.status_code == 200
    data = res.json()
    assert data["opted_in"] is False
    assert data["display_handle"] is None
    # No real identity is ever echoed back.
    assert "patient_id" not in data
    assert "first_name" not in data
    assert "mrn" not in data


def test_opt_in_requires_accepted_guidelines(client, portal_setup):
    res = client.put(
        PROFILE,
        json={
            "display_handle": "BraveSoul",
            "avatar_color": "rose",
            "opted_in": True,
            "accepted_guidelines": False,
        },
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 400


def test_can_opt_in_with_handle_and_avatar(client, portal_setup):
    res = _join(client, portal_setup["headers_a"], "BraveSoul", color="rose")
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["opted_in"] is True
    assert data["display_handle"] == "BraveSoul"
    assert data["avatar_color"] == "rose"
    assert data["accepted_guidelines_at"] is not None
    assert "patient_id" not in data


def test_handle_is_unique_case_insensitively(client, portal_setup):
    assert _join(client, portal_setup["headers_a"], "SteadyStep").status_code == 200
    clash = _join(client, portal_setup["headers_b"], "steadystep")
    assert clash.status_code == 409


def test_handle_with_illegal_characters_is_rejected(client, portal_setup):
    res = _join(client, portal_setup["headers_a"], "bad<script>")
    assert res.status_code == 422


def test_profile_can_be_updated(client, portal_setup):
    _join(client, portal_setup["headers_a"], "FirstHandle")
    res = client.put(
        PROFILE,
        json={
            "display_handle": "NewHandle",
            "avatar_color": "sky",
            "bio": "Still here, still hopeful.",
            "opted_in": True,
            "accepted_guidelines": True,
        },
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 200
    assert res.json()["display_handle"] == "NewHandle"
    assert res.json()["bio"] == "Still here, still hopeful."


# --------------------------------------------------------------------------- #
# Opt-in enforcement on writes
# --------------------------------------------------------------------------- #
def test_unopted_patient_cannot_post(client, portal_setup, db_session):
    lounges = _seed_lounges(db_session)
    res = _create_lounge_post(client, portal_setup["headers_a"], lounges[0].id)
    assert res.status_code == 403


def test_unopted_patient_cannot_reply_or_react(client, portal_setup, db_session):
    lounges = _seed_lounges(db_session)
    _join(client, portal_setup["headers_b"], "Helper")
    post = _create_lounge_post(
        client, portal_setup["headers_b"], lounges[0].id
    ).json()

    reply = client.post(
        f"{POSTS}/{post['id']}/replies",
        json={"body": "Hi"},
        headers=portal_setup["headers_a"],
    )
    assert reply.status_code == 403

    reaction = client.post(
        f"{POSTS}/{post['id']}/reactions",
        json={"reaction_type": "strength"},
        headers=portal_setup["headers_a"],
    )
    assert reaction.status_code == 403


def test_opted_in_patient_can_post(client, portal_setup, db_session):
    lounges = _seed_lounges(db_session)
    _join(client, portal_setup["headers_a"], "QuietRiver")
    res = _create_lounge_post(
        client,
        portal_setup["headers_a"],
        lounges[0].id,
        title="First post",
        body="Happy to be here.",
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["author_handle"] == "QuietRiver"
    assert data["post_type"] == "lounge"
    assert data["lounge_id"] == lounges[0].id
    assert data["reply_count"] == 0
    assert "author_patient_id" not in data


def test_lounge_post_requires_lounge_id(client, portal_setup, db_session):
    _seed_lounges(db_session)
    _join(client, portal_setup["headers_a"], "QuietRiver")
    res = client.post(
        POSTS,
        json={"post_type": "lounge", "body": "no lounge"},
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 400


def test_lounge_post_with_unknown_lounge_is_404(client, portal_setup, db_session):
    _seed_lounges(db_session)
    _join(client, portal_setup["headers_a"], "QuietRiver")
    res = _create_lounge_post(client, portal_setup["headers_a"], 999999)
    assert res.status_code == 404


def test_hope_milestone_needs_no_lounge(client, portal_setup):
    _join(client, portal_setup["headers_a"], "BrightPath")
    res = client.post(
        POSTS,
        json={
            "post_type": "hope_milestone",
            "title": "Walked today",
            "body": "Ten minutes in the sun.",
        },
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 201
    body = res.json()
    assert body["post_type"] == "hope_milestone"
    assert body["lounge_id"] is None


# --------------------------------------------------------------------------- #
# Lounges
# --------------------------------------------------------------------------- #
def test_lounges_list_with_post_counts(client, portal_setup, db_session):
    lounges = _seed_lounges(db_session)
    _join(client, portal_setup["headers_a"], "QuietRiver")
    _create_lounge_post(client, portal_setup["headers_a"], lounges[0].id)
    _create_lounge_post(client, portal_setup["headers_a"], lounges[0].id)

    res = client.get(LOUNGES, headers=portal_setup["headers_a"])
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 4
    counts = {item["slug"]: item["post_count"] for item in data}
    assert counts["recovery-rehab"] == 2
    assert counts["daily-encouragement"] == 0


def test_hidden_posts_are_excluded_from_counts_and_listing(
    client, portal_setup, db_session
):
    lounges = _seed_lounges(db_session)
    _join(client, portal_setup["headers_a"], "QuietRiver")
    created = _create_lounge_post(
        client, portal_setup["headers_a"], lounges[0].id
    ).json()

    # Hide it directly (moderation is a staff action, out of scope here).
    post = db_session.get(models.CommunityPost, created["id"])
    post.is_hidden = True
    db_session.commit()

    listing = client.get(POSTS, headers=portal_setup["headers_a"]).json()
    assert listing == []

    counts = {
        item["slug"]: item["post_count"]
        for item in client.get(LOUNGES, headers=portal_setup["headers_a"]).json()
    }
    assert counts["recovery-rehab"] == 0


# --------------------------------------------------------------------------- #
# Post listing & filtering
# --------------------------------------------------------------------------- #
def test_posts_filter_by_type(client, portal_setup, db_session):
    lounges = _seed_lounges(db_session)
    _join(client, portal_setup["headers_a"], "QuietRiver")
    _create_lounge_post(client, portal_setup["headers_a"], lounges[0].id)
    client.post(
        POSTS,
        json={"post_type": "hope_milestone", "body": "A win!"},
        headers=portal_setup["headers_a"],
    )

    milestones = client.get(
        POSTS, params={"post_type": "hope_milestone"}, headers=portal_setup["headers_a"]
    ).json()
    assert len(milestones) == 1
    assert milestones[0]["post_type"] == "hope_milestone"


def test_posts_filter_by_lounge(client, portal_setup, db_session):
    lounges = _seed_lounges(db_session)
    _join(client, portal_setup["headers_a"], "QuietRiver")
    _create_lounge_post(client, portal_setup["headers_a"], lounges[0].id, body="A")
    _create_lounge_post(client, portal_setup["headers_a"], lounges[1].id, body="B")

    filtered = client.get(
        POSTS,
        params={"lounge_id": lounges[1].id},
        headers=portal_setup["headers_a"],
    ).json()
    assert len(filtered) == 1
    assert filtered[0]["lounge_id"] == lounges[1].id


# --------------------------------------------------------------------------- #
# Reactions
# --------------------------------------------------------------------------- #
def _counts(post):
    return post["reaction_counts"]


def test_reaction_toggle(client, portal_setup, db_session):
    lounges = _seed_lounges(db_session)
    _join(client, portal_setup["headers_a"], "QuietRiver")
    post = _create_lounge_post(client, portal_setup["headers_a"], lounges[0].id).json()
    url = f"{POSTS}/{post['id']}/reactions"

    on = client.post(
        url, json={"reaction_type": "strength"}, headers=portal_setup["headers_a"]
    )
    assert on.status_code == 200
    body = on.json()
    assert _counts(body)["strength"] == 1
    assert body["my_reactions"] == ["strength"]
    # Every reaction type is always present for a stable UI.
    assert set(_counts(body)) == set(REACTION_TYPES)

    off = client.post(
        url, json={"reaction_type": "strength"}, headers=portal_setup["headers_a"]
    )
    assert _counts(off.json())["strength"] == 0
    assert off.json()["my_reactions"] == []


def test_reactions_are_counted_per_patient(client, portal_setup, db_session):
    lounges = _seed_lounges(db_session)
    _join(client, portal_setup["headers_a"], "QuietRiver")
    _join(client, portal_setup["headers_b"], "GraceNote")
    post = _create_lounge_post(client, portal_setup["headers_a"], lounges[0].id).json()
    url = f"{POSTS}/{post['id']}/reactions"

    client.post(url, json={"reaction_type": "praying"}, headers=portal_setup["headers_a"])
    last = client.post(
        url, json={"reaction_type": "praying"}, headers=portal_setup["headers_b"]
    ).json()
    assert _counts(last)["praying"] == 2
    # Patient B only sees their own reaction as "mine".
    assert last["my_reactions"] == ["praying"]

    # And it surfaces on the post listing for patient A (who reacted).
    listing = client.get(POSTS, headers=portal_setup["headers_a"]).json()
    assert listing[0]["reaction_counts"]["praying"] == 2
    assert listing[0]["my_reactions"] == ["praying"]


def test_invalid_reaction_type_is_rejected(client, portal_setup, db_session):
    lounges = _seed_lounges(db_session)
    _join(client, portal_setup["headers_a"], "QuietRiver")
    post = _create_lounge_post(client, portal_setup["headers_a"], lounges[0].id).json()
    res = client.post(
        f"{POSTS}/{post['id']}/reactions",
        json={"reaction_type": "highfive"},
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 422


# --------------------------------------------------------------------------- #
# Threaded replies
# --------------------------------------------------------------------------- #
def test_threaded_replies(client, portal_setup, db_session):
    lounges = _seed_lounges(db_session)
    _join(client, portal_setup["headers_a"], "QuietRiver")
    _join(client, portal_setup["headers_b"], "GraceNote")
    post = _create_lounge_post(client, portal_setup["headers_a"], lounges[0].id).json()
    url = f"{POSTS}/{post['id']}/replies"

    first = client.post(
        url, json={"body": "Sending strength!"}, headers=portal_setup["headers_b"]
    )
    assert first.status_code == 201, first.text
    assert first.json()["author_handle"] == "GraceNote"
    assert "author_patient_id" not in first.json()

    client.post(url, json={"body": "Thank you."}, headers=portal_setup["headers_a"])

    listing = client.get(url, headers=portal_setup["headers_a"]).json()
    assert [reply["body"] for reply in listing] == ["Sending strength!", "Thank you."]
    assert listing[0]["post_id"] == post["id"]

    # The post's reply_count reflects the thread.
    posts = client.get(POSTS, headers=portal_setup["headers_a"]).json()
    assert posts[0]["reply_count"] == 2


def test_reply_to_unknown_post_is_404(client, portal_setup):
    _join(client, portal_setup["headers_a"], "QuietRiver")
    res = client.post(
        f"{POSTS}/999999/replies",
        json={"body": "hi"},
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 404


# --------------------------------------------------------------------------- #
# Reporting
# --------------------------------------------------------------------------- #
def test_report_flags_post_but_keeps_it_visible(client, portal_setup, db_session):
    lounges = _seed_lounges(db_session)
    _join(client, portal_setup["headers_a"], "QuietRiver")
    _join(client, portal_setup["headers_b"], "GraceNote")
    post = _create_lounge_post(client, portal_setup["headers_a"], lounges[0].id).json()

    res = client.post(
        f"{POSTS}/{post['id']}/report",
        json={"reason": "This felt unkind to me."},
        headers=portal_setup["headers_b"],
    )
    assert res.status_code == 200
    assert res.json()["is_reported"] is True

    # The author is never auto-banned and the post stays visible.
    listing = client.get(POSTS, headers=portal_setup["headers_a"]).json()
    assert len(listing) == 1
    assert listing[0]["is_reported"] is True

    db_post = db_session.get(models.CommunityPost, post["id"])
    assert db_post.is_reported is True
    assert db_post.is_hidden is False
    assert db_post.report_reason == "This felt unkind to me."


def test_blank_report_reason_is_rejected(client, portal_setup, db_session):
    lounges = _seed_lounges(db_session)
    _join(client, portal_setup["headers_a"], "QuietRiver")
    post = _create_lounge_post(client, portal_setup["headers_a"], lounges[0].id).json()
    res = client.post(
        f"{POSTS}/{post['id']}/report",
        json={"reason": "   "},
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 422


# --------------------------------------------------------------------------- #
# Privacy isolation
# --------------------------------------------------------------------------- #
def test_community_payloads_never_leak_real_identity(client, portal_setup, db_session):
    lounges = _seed_lounges(db_session)
    # Patient A ("Alice Adams", MRN-PORTAL-A) and B ("Bob Brown", MRN-PORTAL-B).
    _join(client, portal_setup["headers_a"], "QuietRiver")
    _join(client, portal_setup["headers_b"], "GraceNote")
    post = _create_lounge_post(
        client,
        portal_setup["headers_a"],
        lounges[0].id,
        body="Recovering slowly. Grateful to be here.",
    ).json()
    client.post(
        f"{POSTS}/{post['id']}/replies",
        json={"body": "You are not alone."},
        headers=portal_setup["headers_b"],
    )
    client.post(
        f"{POSTS}/{post['id']}/reactions",
        json={"reaction_type": "strength"},
        headers=portal_setup["headers_b"],
    )

    # Gather every community payload a patient can read.
    payloads = {
        "posts": client.get(POSTS, headers=portal_setup["headers_a"]).json(),
        "replies": client.get(
            f"{POSTS}/{post['id']}/replies", headers=portal_setup["headers_a"]
        ).json(),
        "profile": client.get(PROFILE, headers=portal_setup["headers_a"]).json(),
        "lounges": client.get(LOUNGES, headers=portal_setup["headers_a"]).json(),
    }
    blob = json.dumps(payloads)

    # Pseudonymous handles are present...
    assert "QuietRiver" in blob
    assert "GraceNote" in blob

    # ...but no real-world identifiers ever appear.
    for secret in [
        "Alice",
        "Adams",
        "Bob",
        "Brown",
        "MRN-PORTAL-A",
        "MRN-PORTAL-B",
        "portal.alice@test.local",
        "portal.bob@test.local",
    ]:
        assert secret not in blob, f"leaked {secret!r}"


def test_posts_payload_omits_author_patient_id(client, portal_setup, db_session):
    lounges = _seed_lounges(db_session)
    _join(client, portal_setup["headers_a"], "QuietRiver")
    _create_lounge_post(client, portal_setup["headers_a"], lounges[0].id)
    post = client.get(POSTS, headers=portal_setup["headers_a"]).json()[0]
    assert "author_patient_id" not in post
    assert "report_reason" not in post
