"""Tests for the Scriptural Healing (spiritual care) module.

Covers scripture listing + the deterministic "Verse of the Day", category
filtering, submitting & listing prayer requests, cross-patient ownership
isolation, the staff chaplaincy review desk (including anonymity handling) and
the mark-prayed action.
"""
import pytest

import models

SCRIPTURES_PATH = "/portal/scriptures"
PRAYER_PATH = "/portal/prayer-requests"
STAFF_PATH = "/prayer-requests"

# (title, reference, text, category) — a small, fixed library for assertions.
SCRIPTURES = [
    ("By His Wounds", "Isaiah 53:5", "By his wounds we are healed.", "healing"),
    ("He Heals the Brokenhearted", "Psalm 147:3", "He binds up their wounds.", "healing"),
    ("Peace Beyond Understanding", "Philippians 4:7", "The peace of God guards.", "peace"),
    ("Come to Me and Rest", "Matthew 11:28", "Come to me, all who are weary.", "peace"),
    ("I Can Do All Things", "Philippians 4:13", "Strength through him.", "strength"),
    ("Renewed Strength", "Isaiah 40:31", "They will renew their strength.", "strength"),
    ("Plans to Give You Hope", "Jeremiah 29:11", "Plans to give you hope.", "hope"),
    ("Give Thanks", "1 Thessalonians 5:18", "Give thanks in all things.", "gratitude"),
]


def _seed_scriptures(db_session, rows=None):
    for title, reference, text, category in rows or SCRIPTURES:
        db_session.add(
            models.Scripture(
                title=title,
                reference=reference,
                text=text,
                category=category,
            )
        )
    db_session.commit()


def _payload(**overrides):
    data = {
        "request_text": "Please pray for a calm and restful night.",
        "is_anonymous": False,
    }
    data.update(overrides)
    return data


# --------------------------------------------------------------------------- #
# Auth + role gates
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("path", [SCRIPTURES_PATH, PRAYER_PATH, STAFF_PATH])
def test_read_endpoints_require_auth(client, path):
    assert client.get(path).status_code == 401


def test_post_prayer_requires_auth(client):
    assert client.post(PRAYER_PATH, json=_payload()).status_code == 401


def test_mark_prayed_requires_auth(client):
    assert client.patch(f"{STAFF_PATH}/1/mark-prayed").status_code == 401


def test_non_patient_cannot_browse_portal_scriptures(client, auth_headers):
    assert client.get(SCRIPTURES_PATH, headers=auth_headers).status_code == 403
    assert client.get(PRAYER_PATH, headers=auth_headers).status_code == 403


def test_patient_without_linked_record_gets_404(client, patient_headers):
    assert client.get(PRAYER_PATH, headers=patient_headers).status_code == 404


# --------------------------------------------------------------------------- #
# Scriptures + Verse of the Day
# --------------------------------------------------------------------------- #
def test_lists_all_scriptures(client, portal_setup, db_session):
    _seed_scriptures(db_session)

    res = client.get(SCRIPTURES_PATH, headers=portal_setup["headers_a"])
    assert res.status_code == 200
    data = res.json()
    assert data["count"] == len(SCRIPTURES)
    assert len(data["scriptures"]) == len(SCRIPTURES)
    first = data["scriptures"][0]
    assert {"id", "title", "reference", "text", "category", "created_at"} <= set(first)


def test_filters_scriptures_by_category(client, portal_setup, db_session):
    _seed_scriptures(db_session)

    res = client.get(
        SCRIPTURES_PATH,
        params={"category": "healing"},
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 200
    data = res.json()
    assert data["count"] == 2
    assert all(item["category"] == "healing" for item in data["scriptures"])


def test_unknown_category_is_rejected(client, portal_setup):
    res = client.get(
        SCRIPTURES_PATH,
        params={"category": "not-a-real-category"},
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 422


def test_verse_of_the_day_is_deterministic(client, portal_setup, db_session):
    _seed_scriptures(db_session)
    headers = portal_setup["headers_a"]

    first = client.get(SCRIPTURES_PATH, headers=headers).json()["verse_of_the_day"]
    second = client.get(SCRIPTURES_PATH, headers=headers).json()["verse_of_the_day"]

    assert first is not None
    assert first == second
    assert first["reference"] in {row[1] for row in SCRIPTURES}


def test_verse_of_the_day_survives_category_filter(client, portal_setup, db_session):
    """The daily verse is global — it must not shift when a filter is applied."""
    _seed_scriptures(db_session)
    headers = portal_setup["headers_a"]

    unfiltered = client.get(SCRIPTURES_PATH, headers=headers).json()["verse_of_the_day"]
    filtered = client.get(
        SCRIPTURES_PATH, params={"category": "hope"}, headers=headers
    ).json()["verse_of_the_day"]

    assert unfiltered == filtered


def test_empty_library_returns_no_verse(client, portal_setup):
    """With nothing seeded the feed is empty but still well-formed."""
    res = client.get(SCRIPTURES_PATH, headers=portal_setup["headers_a"])
    assert res.status_code == 200
    data = res.json()
    assert data["count"] == 0
    assert data["scriptures"] == []
    assert data["verse_of_the_day"] is None


# --------------------------------------------------------------------------- #
# Prayer requests — submission & personal listing
# --------------------------------------------------------------------------- #
def test_patient_can_submit_and_list_own_request(client, portal_setup):
    res = client.post(
        PRAYER_PATH, json=_payload(), headers=portal_setup["headers_a"]
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "pending"
    assert body["is_anonymous"] is False
    assert body["request_text"] == _payload()["request_text"]
    # The patient's internal id is never echoed back.
    assert "patient_id" not in body

    listing = client.get(PRAYER_PATH, headers=portal_setup["headers_a"]).json()
    assert [item["id"] for item in listing] == [body["id"]]


def test_anonymous_flag_is_persisted(client, portal_setup):
    res = client.post(
        PRAYER_PATH,
        json=_payload(is_anonymous=True),
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 201
    assert res.json()["is_anonymous"] is True


def test_blank_request_text_is_rejected(client, portal_setup):
    res = client.post(
        PRAYER_PATH,
        json=_payload(request_text="   "),
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 422


def test_requests_are_listed_newest_first(client, portal_setup):
    first = client.post(
        PRAYER_PATH, json=_payload(request_text="First"), headers=portal_setup["headers_a"]
    ).json()
    second = client.post(
        PRAYER_PATH, json=_payload(request_text="Second"), headers=portal_setup["headers_a"]
    ).json()

    listing = client.get(PRAYER_PATH, headers=portal_setup["headers_a"]).json()
    assert [item["id"] for item in listing] == [second["id"], first["id"]]


# --------------------------------------------------------------------------- #
# Ownership isolation
# --------------------------------------------------------------------------- #
def test_prayer_requests_are_scoped_to_the_owner(client, portal_setup):
    created = client.post(
        PRAYER_PATH, json=_payload(), headers=portal_setup["headers_a"]
    ).json()

    # Patient B sees nothing of patient A's.
    b_listing = client.get(PRAYER_PATH, headers=portal_setup["headers_b"]).json()
    assert b_listing == []

    # Patient A still sees their own.
    a_listing = client.get(PRAYER_PATH, headers=portal_setup["headers_a"]).json()
    assert [item["id"] for item in a_listing] == [created["id"]]


# --------------------------------------------------------------------------- #
# Staff / chaplaincy desk
# --------------------------------------------------------------------------- #
def test_staff_sees_requests_from_every_patient(client, portal_setup, auth_headers):
    client.post(PRAYER_PATH, json=_payload(), headers=portal_setup["headers_a"])
    client.post(PRAYER_PATH, json=_payload(), headers=portal_setup["headers_b"])

    res = client.get(STAFF_PATH, headers=auth_headers)
    assert res.status_code == 200
    assert len(res.json()) == 2


def test_named_request_exposes_patient_identity(client, portal_setup, auth_headers):
    created = client.post(
        PRAYER_PATH,
        json=_payload(is_anonymous=False),
        headers=portal_setup["headers_a"],
    ).json()

    listing = client.get(STAFF_PATH, headers=auth_headers).json()
    entry = next(item for item in listing if item["id"] == created["id"])
    assert entry["is_anonymous"] is False
    assert entry["patient_id"] == portal_setup["patient_a"].id
    assert entry["patient_name"] == "Alice Adams"
    assert entry["patient_mrn"] == "MRN-PORTAL-A"


def test_anonymous_request_hides_patient_identity(client, portal_setup, auth_headers):
    created = client.post(
        PRAYER_PATH,
        json=_payload(is_anonymous=True),
        headers=portal_setup["headers_a"],
    ).json()

    listing = client.get(STAFF_PATH, headers=auth_headers).json()
    entry = next(item for item in listing if item["id"] == created["id"])
    assert entry["is_anonymous"] is True
    assert entry["patient_id"] is None
    assert entry["patient_name"] is None
    assert entry["patient_mrn"] is None
    # The request text itself is still visible for chaplaincy care.
    assert entry["request_text"] == _payload()["request_text"]


def test_staff_can_filter_requests_by_status(client, portal_setup, auth_headers):
    created = client.post(
        PRAYER_PATH, json=_payload(), headers=portal_setup["headers_a"]
    ).json()
    client.patch(f"{STAFF_PATH}/{created['id']}/mark-prayed", headers=auth_headers)

    pending = client.get(STAFF_PATH, params={"status": "pending"}, headers=auth_headers)
    assert pending.status_code == 200
    assert pending.json() == []

    prayed = client.get(
        STAFF_PATH, params={"status": "prayed_for"}, headers=auth_headers
    )
    assert [item["id"] for item in prayed.json()] == [created["id"]]


def test_mark_prayed_updates_status_and_timestamp(client, portal_setup, auth_headers):
    created = client.post(
        PRAYER_PATH, json=_payload(), headers=portal_setup["headers_a"]
    ).json()

    res = client.patch(f"{STAFF_PATH}/{created['id']}/mark-prayed", headers=auth_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "prayed_for"
    assert body["prayed_at"] is not None

    # The patient sees the updated status on their own list.
    listing = client.get(PRAYER_PATH, headers=portal_setup["headers_a"]).json()
    assert listing[0]["status"] == "prayed_for"


def test_mark_prayed_unknown_request_returns_404(client, auth_headers):
    res = client.patch(f"{STAFF_PATH}/999999/mark-prayed", headers=auth_headers)
    assert res.status_code == 404


def test_mark_prayed_is_idempotent(client, portal_setup, auth_headers):
    created = client.post(
        PRAYER_PATH, json=_payload(), headers=portal_setup["headers_a"]
    ).json()
    url = f"{STAFF_PATH}/{created['id']}/mark-prayed"

    assert client.patch(url, headers=auth_headers).status_code == 200
    second = client.patch(url, headers=auth_headers)
    assert second.status_code == 200
    assert second.json()["status"] == "prayed_for"


def test_super_admin_and_nurse_can_review(client, super_admin_headers, nurse_headers):
    assert client.get(STAFF_PATH, headers=super_admin_headers).status_code == 200
    assert client.get(STAFF_PATH, headers=nurse_headers).status_code == 200


def test_patient_cannot_review_prayer_requests(client, portal_setup):
    headers = portal_setup["headers_a"]
    assert client.get(STAFF_PATH, headers=headers).status_code == 403
    assert client.patch(f"{STAFF_PATH}/1/mark-prayed", headers=headers).status_code == 403


def test_storekeeper_cannot_review_prayer_requests(client, storekeeper_headers):
    assert client.get(STAFF_PATH, headers=storekeeper_headers).status_code == 403
