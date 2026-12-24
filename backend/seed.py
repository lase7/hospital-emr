"""Seed the Hospital EMR database with demo users, patients, encounters, vitals,
prescriptions, lab orders and inventory.

Run from the ``backend/`` directory:

    python seed.py            # seed only if the DB looks empty
    python seed.py --force    # drop & recreate the schema, then seed

Default logins created (all with password ``password123``):
    super_admin@hospital.local   (role: super_admin)
    doctor@hospital.local        (role: doctor)
    nurse@hospital.local         (role: nurse)
    pharmacist@hospital.local    (role: pharmacist)
    lab@hospital.local           (role: lab_tech)
    storekeeper@hospital.local   (role: storekeeper)
    patient@hospital.local       (role: patient)

The ``patient@hospital.local`` login is additionally linked to its own Patient
chart (MRN-100006, Jordan Blake) with sample encounters, vitals, lab results,
prescriptions, appointments and billing invoices so the patient portal has data
to display. A secondary physician login, ``doctor2@hospital.local``, is also
created so the patient booking flow has more than one doctor to choose from.

Finally, a curated library of 12 healing and comfort scriptures is seeded for
the Scriptural Healing (spiritual care) module, along with a few sample prayer
requests (including an anonymous one) tied to the portal patient.

For the Patient Community Platform (Stage 1) the database is seeded with the
four support lounges, pseudonymous community profiles for every demo patient,
and a set of realistic starter posts, Hope Wall milestones, replies and empathy
reactions so the lounges and wall feel alive immediately.

For Stage 2 (Care Team & Peer Buddy Messaging) a second patient login
(``patient2@hospital.local``, linked to Aisha Khan's chart) is created and two
sample conversations are seeded: a ``care_team`` thread between the portal
patient and Dr. Evelyn Stone, and a ``peer_buddy`` thread between the portal
patient and Aisha's opted-in community handle.

For Stage 3 (Daily Mood & Spirit Check-In) a week of mood check-ins is seeded
for the portal patient, including one shared, unacknowledged ``lonely`` entry
so the staff triage rail shows a live alert out of the box.

For Stage 4 (Live Healing Circles) three themed, real-time rooms are seeded, the
demo patients are joined up, and each room carries a short, realistic
conversation so the live chat has history the moment it opens.

For Stage 5 (safe, real-time private messaging) the portal patient has blocked
one community peer, so the messaging inbox's "Blocked peers" panel has a
realistic entry and the mutual-block guard is demonstrable out of the box. Live
delivery itself needs no seed data — it is driven by the ``/ws/messages`` socket.

For the Doctor Clinical Worklist (NEWS2 early-warning scoring) every recorded
reading carries the seven NEWS2 parameters, including a documented flare-up for
the portal patient and a spread of low / medium / high scores across the demo
patients, so the ``/worklist`` acuity ranking and the escalation flags on the
staff triage rail are populated out of the box.

For Security & Compliance the database is seeded with a handful of realistic
audit events (chart views, a released lab, an FHIR export and a confidentiality
toggle) so the staff Audit Log table and the patient's "Who Accessed My Chart"
view are populated immediately. One demo encounter is flagged confidential and
completed lab results carry a ``released_to_patient_at`` stamp, so the patient
FHIR export's ethics filter is also demonstrable out of the box.

For the Doctor Pass 2 clinical-safety workflow the seed includes an active
Warfarin prescription (so prescribing an NSAID such as Ibuprofen triggers a
"major" drug-drug interaction alert), TTO (To Take Out / discharge) medications
flagged with ``is_tto``, and one signed & released :class:`DischargeSummary` for
the portal patient so the printable discharge view is populated.

For the Nurse Workspace (Stage 6) the open ward carries three realistic eMAR
dose events (one given, one refused and one held, both with a clinical reason)
and two SBAR shift handovers (one signed off, one still awaiting the incoming
nurse) so both the eMAR tab on the patient chart and the acuity-sorted Nursing
Ward Board are populated the moment the app starts.

For the Pharmacist Clinical Screening Workspace the prescriptions are spread
across every workflow state -- ``pending_screen`` (including a prescription with
a documented drug-interaction override), ``queried`` (with a clinical reason),
``verified`` (a TTO discharge antibiotic ready to hand out) and ``dispensed``
(with the dispensing pharmacist, quantity and batch number) -- so the tabbed
``/pharmacy`` console has realistic content the moment the app starts.

For Onboarding every demo staff account is given a verified HR / credential
profile, and two self-registered staff applications (a doctor and a nurse) are
left ``pending_approval`` so the admin review queue at ``/onboarding/requests``
is populated out of the box.
"""
import argparse
from datetime import date, timedelta

from auth import hash_password
from database import Base, SessionLocal, engine
from models import (
    Appointment,
    AuditLog,
    CircleMembership,
    CircleMessage,
    CommunityPost,
    CommunityProfile,
    Conversation,
    ConversationParticipant,
    DischargeSummary,
    Encounter,
    HealingCircle,
    InventoryItem,
    Invoice,
    LabOrder,
    Lounge,
    MedicationAdministration,
    Message,
    MoodCheckIn,
    NursingHandover,
    Patient,
    Payment,
    PeerBlock,
    PostReaction,
    PostReply,
    PrayerRequest,
    Prescription,
    Scripture,
    StaffProfile,
    User,
    Vitals,
    utcnow,
)

DEFAULT_PASSWORD = "password123"

DEMO_USERS = [
    ("Dr. Evelyn Stone", "doctor@hospital.local", "doctor"),
    ("Alan Reyes", "super_admin@hospital.local", "super_admin"),
    ("Nina Patel", "nurse@hospital.local", "nurse"),
    ("Priya Raman", "pharmacist@hospital.local", "pharmacist"),
    ("Leo Fernandes", "lab@hospital.local", "lab_tech"),
    ("Sam Okoro", "storekeeper@hospital.local", "storekeeper"),
    ("Jordan Blake", "patient@hospital.local", "patient"),
]

INVENTORY_DATA = [
    # (name, sku, category, quantity_in_stock, reorder_level, unit_price)
    ("Amoxicillin 500mg Cap", "MED-AMOX-500", "Medication", 240, 50, 0.35),
    ("Atorvastatin 20mg Tab", "MED-ATOR-020", "Medication", 60, 40, 0.20),
    ("Aspirin 81mg Tab", "MED-ASPR-081", "Medication", 30, 40, 0.05),
    ("Paracetamol 1g Tab", "MED-PARA-1G", "Medication", 500, 100, 0.08),
    ("Sumatriptan 50mg Tab", "MED-SUMA-050", "Medication", 45, 20, 1.10),
    ("Metformin 1000mg Tab", "MED-METF-1G", "Medication", 180, 60, 0.15),
    ("Lisinopril 10mg Tab", "MED-LSIN-010", "Medication", 90, 50, 0.12),
    ("Ibuprofen 400mg Tab", "MED-IBUP-400", "Medication", 75, 80, 0.09),
    ("Warfarin 5mg Tab", "MED-WARF-005", "Medication", 120, 40, 0.11),
    ("Omeprazole 20mg Cap", "MED-OMEP-020", "Medication", 160, 50, 0.14),
    ("Saline 500ml IV", "SUP-SALN-500", "Supplies", 120, 40, 1.50),
    ("Surgical Gloves (M)", "SUP-GLOV-M", "Supplies", 25, 50, 0.10),
    ("Syringe 5ml", "SUP-SYRJ-5", "Supplies", 300, 100, 0.07),
    ("Face Mask N95", "SUP-MASK-N95", "Supplies", 15, 100, 0.60),
]

# Curated "Scriptural Healing" verses for the patient portal, spread across the
# five categories (healing / peace / strength / hope / gratitude).
SCRIPTURES_DATA = [
    # (title, reference, text, category)
    (
        "By His Wounds",
        "Isaiah 53:5",
        "But he was pierced for our transgressions, he was crushed for our "
        "iniquities; the punishment that brought us peace was on him, and by "
        "his wounds we are healed.",
        "healing",
    ),
    (
        "He Heals the Brokenhearted",
        "Psalm 147:3",
        "He heals the brokenhearted and binds up their wounds.",
        "healing",
    ),
    (
        "Forget Not His Benefits",
        "Psalm 103:2-3",
        "Praise the Lord, my soul, and forget not all his benefits \u2014 who "
        "forgives all your sins and heals all your diseases.",
        "healing",
    ),
    (
        "Peace Beyond Understanding",
        "Philippians 4:6-7",
        "Do not be anxious about anything, but in every situation, by prayer and "
        "petition, with thanksgiving, present your requests to God. And the peace "
        "of God, which transcends all understanding, will guard your hearts and "
        "your minds in Christ Jesus.",
        "peace",
    ),
    (
        "Come to Me and Rest",
        "Matthew 11:28",
        "Come to me, all you who are weary and burdened, and I will give you rest.",
        "peace",
    ),
    (
        "My Peace I Give You",
        "John 14:27",
        "Peace I leave with you; my peace I give you. I do not give to you as the "
        "world gives. Do not let your hearts be troubled and do not be afraid.",
        "peace",
    ),
    (
        "I Can Do All Things",
        "Philippians 4:13",
        "I can do all this through him who gives me strength.",
        "strength",
    ),
    (
        "Renewed Strength",
        "Isaiah 40:31",
        "But those who hope in the Lord will renew their strength. They will soar "
        "on wings like eagles; they will run and not grow weary, they will walk "
        "and not be faint.",
        "strength",
    ),
    (
        "Plans to Give You Hope",
        "Jeremiah 29:11",
        "\u201cFor I know the plans I have for you,\u201d declares the Lord, "
        "\u201cplans to prosper you and not to harm you, plans to give you hope "
        "and a future.\u201d",
        "hope",
    ),
    (
        "Hope Does Not Disappoint",
        "Romans 5:5",
        "And hope does not put us to shame, because God\u2019s love has been "
        "poured out into our hearts through the Holy Spirit, who has been given "
        "to us.",
        "hope",
    ),
    (
        "Give Thanks in All Circumstances",
        "1 Thessalonians 5:18",
        "Give thanks in all circumstances; for this is God\u2019s will for you "
        "in Christ Jesus.",
        "gratitude",
    ),
    (
        "Every Good and Perfect Gift",
        "James 1:17",
        "Every good and perfect gift is from above, coming down from the Father "
        "of the heavenly lights, who does not change like shifting shadows.",
        "gratitude",
    ),
]

# A few sample prayer requests so the patient portal page has content to show.
# (patient, request_text, is_anonymous, status)
PRAYER_REQUESTS_DATA = [
    (
        "portal",
        "Please pray for relief from my recurring migraines and for peaceful rest.",
        False,
        "pending",
    ),
    (
        "portal",
        "Praying for strength and comfort as I await my MRI results.",
        True,
        "prayed_for",
    ),
    (
        "asha",
        "Thank you for the care team \u2014 praying for a full recovery.",
        False,
        "pending",
    ),
]


# --------------------------------------------------------------------------- #
# Patient Community Platform (Stage 1): pseudonymous support lounges, starter
# posts, Hope Wall milestones, threaded replies and empathy reactions.
# --------------------------------------------------------------------------- #
LOUNGES_DATA = [
    # (slug, name, description, category, icon)
    (
        "recovery-rehab",
        "Recovery & Rehab",
        "Cheer each other on through physical recovery and rehabilitation.",
        "recovery",
        "Activity",
    ),
    (
        "chronic-care-warriors",
        "Chronic Care Warriors",
        "A steady place for those living with long-term conditions.",
        "chronic",
        "HeartPulse",
    ),
    (
        "post-surgery-support",
        "Post-Surgery Support",
        "Healing together, one day at a time, after a procedure.",
        "surgery",
        "Stethoscope",
    ),
    (
        "daily-encouragement",
        "Daily Encouragement",
        "A kind word and a bright start to every day.",
        "encouragement",
        "Sun",
    ),
]

# (display_handle, patient_index, avatar_color, bio) — all opted-in members.
COMMUNITY_PROFILES_DATA = [
    ("BrightPath", 5, "brand", "Taking it one day at a time, grateful for every small win."),
    ("SteadySteps", 0, "sky", "Heart-health journey — walking a little further each week."),
    ("GraceWalker", 1, "rose", "Finding grace in the slow days. Breathing easier now."),
    ("QuietStrength", 2, "violet", "Learning to be gentle with myself through the headaches."),
    ("HopeAnchor", 3, "emerald", "Twelve years with diabetes and still hopeful."),
    ("GentleRiver", 4, "teal", "Recovering slowly and cheering everyone else on."),
]

# (post_type, lounge_slug or None, author_handle, title, body, days_ago, reported)
COMMUNITY_POSTS_DATA = [
    (
        "lounge",
        "recovery-rehab",
        "SteadySteps",
        "First full walk around the block!",
        "After weeks of short walks, I made it all the way around the block today without stopping. Tired legs, full heart.",
        4,
        False,
    ),
    (
        "lounge",
        "recovery-rehab",
        "GentleRiver",
        "Physio milestone: stairs, unaided",
        "Took the stairs at home today without holding the rail. A small thing to most people, enormous to me.",
        2,
        False,
    ),
    (
        "lounge",
        "chronic-care-warriors",
        "HopeAnchor",
        "Hello from a fellow traveller",
        "New here. Twelve years managing type 2 and some days still feel like day one. Glad to find a place like this.",
        6,
        False,
    ),
    (
        "lounge",
        "chronic-care-warriors",
        "QuietStrength",
        "Any gentle movement ideas?",
        "Looking for something low-impact for the days my head is pounding. What helps you on the hard days?",
        3,
        False,
    ),
    (
        "lounge",
        "post-surgery-support",
        "GraceWalker",
        "Two weeks post-op and smiling",
        "The swelling is finally down and I slept through the night for the first time since surgery. Thank you all for the encouragement.",
        5,
        False,
    ),
    (
        "lounge",
        "post-surgery-support",
        "SteadySteps",
        "Recovering can be lonely",
        "Grateful for this lounge. The quiet evenings at home are the toughest part. How do you keep your spirits up?",
        1,
        False,
    ),
    (
        "lounge",
        "daily-encouragement",
        "BrightPath",
        "A gentle reminder for today",
        "You are more than your diagnosis. Be as kind to yourself as you would be to a dear friend.",
        0,
        False,
    ),
    (
        "lounge",
        "daily-encouragement",
        "HopeAnchor",
        "Small wins count",
        "Drank enough water and took my meds on time today. That counts. Encouraging anyone who needed to hear it.",
        2,
        False,
    ),
    (
        "hope_milestone",
        None,
        "BrightPath",
        "Completed round 3",
        "Finished the third round of treatment today. I rang the little bell quietly and cried happy tears in the car.",
        1,
        False,
    ),
    (
        "hope_milestone",
        None,
        "SteadySteps",
        "Walked 10 minutes today",
        "Ten whole minutes on the treadmill \u2014 a month ago that felt impossible. Progress, not perfection.",
        3,
        False,
    ),
    (
        "hope_milestone",
        None,
        "GraceWalker",
        "First full night's sleep",
        "Slept eight hours straight for the first time in months. I feel human again.",
        2,
        False,
    ),
    (
        "hope_milestone",
        None,
        "QuietStrength",
        "Headache-free for a week",
        "Seven days without a migraine. I went for a walk in the sunshine just because I could.",
        4,
        False,
    ),
    (
        "hope_milestone",
        None,
        "GentleRiver",
        "Back to the garden",
        "Knelt down and planted herbs this morning. Slow and steady, but I was out there in the sun.",
        5,
        False,
    ),
    (
        "hope_milestone",
        None,
        "HopeAnchor",
        "A1c down again",
        "My latest results are the best they have been in years. The small daily choices really do add up.",
        6,
        False,
    ),
]

# (post_index, author_handle, body, hours_after_post)
POST_REPLIES_DATA = [
    (0, "GraceWalker", "This made my morning. Congratulations \u2014 enjoy every step of that block!", 6),
    (0, "QuietStrength", "So proud of you. Gentle progress is still progress.", 10),
    (2, "BrightPath", "Welcome! You are among friends here. Day one or day three thousand, we are glad you came.", 8),
    (3, "HopeAnchor", "Warm water and slow stretching helps me. Also, sometimes rest *is* the movement. Be gentle with yourself.", 5),
    (4, "BrightPath", "Sleep is everything. So happy for you \u2014 keep resting and healing.", 4),
    (5, "GentleRiver", "Evenings are the hardest for me too. I call a friend or put on a comfort show. You are not alone.", 3),
]

# (post_index, handle, reaction_type)
POST_REACTIONS_DATA = [
    (0, "BrightPath", "celebrating"),
    (0, "GraceWalker", "strength"),
    (0, "QuietStrength", "celebrating"),
    (1, "BrightPath", "celebrating"),
    (2, "GraceWalker", "strength"),
    (3, "HopeAnchor", "strength"),
    (3, "BrightPath", "praying"),
    (4, "SteadySteps", "celebrating"),
    (4, "QuietStrength", "praying"),
    (5, "GraceWalker", "praying"),
    (6, "GraceWalker", "strength"),
    (6, "HopeAnchor", "strength"),
    (8, "GraceWalker", "celebrating"),
    (8, "SteadySteps", "celebrating"),
    (8, "HopeAnchor", "praying"),
    (9, "BrightPath", "celebrating"),
    (9, "GraceWalker", "strength"),
    (10, "QuietStrength", "celebrating"),
    (11, "HopeAnchor", "celebrating"),
    (12, "GraceWalker", "strength"),
    (13, "BrightPath", "celebrating"),
]

# --------------------------------------------------------------------------- #
# Patient Community Platform (Stage 3): Daily Mood & Spirit Check-Ins.
#
# A week of check-ins for the portal patient (Jordan Blake) so the mood widget
# has a history + streak to show. One recent ``lonely`` check-in is shared with
# the care team and left unacknowledged so the staff triage rail has a live
# alert; an older ``overwhelmed`` one is shared *and* already acknowledged to
# demonstrate the settled state.
#
# (days_ago, mood, note, shared_with_care_team, acknowledged)
# --------------------------------------------------------------------------- #
MOOD_CHECK_INS_DATA = [
    (7, "peaceful", "A quiet, steady morning. Grateful for small mercies.", False, False),
    (6, "hopeful", "Started a new book and felt a little spark of joy.", False, False),
    (5, "peaceful", "Slept well and feel more like myself today.", False, False),
    (4, "overwhelmed", "So many appointments and forms this week.", True, True),
    (3, "hopeful", "A friend called and it really lifted my spirits.", False, False),
    (2, "tired", "Long night, low energy today. Taking it slow.", False, False),
    (1, "lonely", "The evenings feel long and quiet. I miss having someone to talk to.", True, False),
]

# --------------------------------------------------------------------------- #
# Patient Community Platform (Stage 4): Live Healing Circles.
#
# Three themed real-time peer-support rooms. The portal patient ("BrightPath")
# is a member of every room, and each carries a short, realistic conversation so
# the live chat has history the moment it is opened.
#
# (slug, name, description, topic, icon)
# --------------------------------------------------------------------------- #
CIRCLES_DATA = [
    (
        "morning-hope",
        "Morning Hope Circle",
        "Start the day with encouragement, gratitude and a shared word of hope.",
        "Encouragement",
        "Sun",
    ),
    (
        "quiet-night",
        "Quiet Night Circle",
        "For the long, sleepless hours \u2014 a calm place to talk to someone.",
        "Companionship",
        "Moon",
    ),
    (
        "healing-together",
        "Healing Together",
        "Share your recovery journey \u2014 the setbacks and the wins alike.",
        "Recovery",
        "HeartHandshake",
    ),
]

# (circle_slug, display_handle)
CIRCLE_MEMBERSHIPS_DATA = [
    ("morning-hope", "BrightPath"),
    ("morning-hope", "GraceWalker"),
    ("morning-hope", "SteadySteps"),
    ("morning-hope", "HopeAnchor"),
    ("morning-hope", "GentleRiver"),
    ("quiet-night", "QuietStrength"),
    ("quiet-night", "BrightPath"),
    ("quiet-night", "GraceWalker"),
    ("healing-together", "SteadySteps"),
    ("healing-together", "GentleRiver"),
    ("healing-together", "HopeAnchor"),
    ("healing-together", "BrightPath"),
    ("healing-together", "QuietStrength"),
]

# (circle_slug, author_handle, body, minutes_ago)
CIRCLE_MESSAGES_DATA = [
    (
        "morning-hope",
        "BrightPath",
        "Good morning, friends. Starting today with gratitude \u2014 I actually "
        "slept right through the night.",
        480,
    ),
    (
        "morning-hope",
        "GraceWalker",
        "That is wonderful, BrightPath. Sleep changes everything. Wishing "
        "everyone a gentle morning.",
        420,
    ),
    (
        "morning-hope",
        "SteadySteps",
        "Morning all. Heading out for a short walk before the heat sets in. "
        "Small steps still count.",
        300,
    ),
    (
        "morning-hope",
        "HopeAnchor",
        "Cheering you on, SteadySteps \u2014 I will join you in spirit from my "
        "kitchen.",
        250,
    ),
    (
        "morning-hope",
        "GentleRiver",
        "Needed this thread today. Thank you for the encouragement.",
        90,
    ),
    (
        "quiet-night",
        "QuietStrength",
        "Anyone else awake? The house is too quiet and my head will not switch "
        "off.",
        240,
    ),
    (
        "quiet-night",
        "BrightPath",
        "I am here. A quiet podcast usually helps me drift off \u2014 you are "
        "not alone tonight.",
        220,
    ),
    (
        "quiet-night",
        "GraceWalker",
        "Same here. A warm drink and some slow breathing. Rest well, both of "
        "you.",
        180,
    ),
    (
        "quiet-night",
        "QuietStrength",
        "Thank you both. Just knowing someone else is up makes it feel lighter.",
        120,
    ),
    (
        "healing-together",
        "SteadySteps",
        "Physio was hard today but I finished the whole set. Counting it as a "
        "win.",
        360,
    ),
    (
        "healing-together",
        "GentleRiver",
        "That is a big win. Proud of you.",
        330,
    ),
    (
        "healing-together",
        "HopeAnchor",
        "Rest well tonight \u2014 recovery is real work.",
        150,
    ),
    (
        "healing-together",
        "BrightPath",
        "Thank you for sharing. These updates keep me going on my own slow days.",
        60,
    ),
]


# --------------------------------------------------------------------------- #
# Patient Community Platform (Stage 5): safe, real-time private messaging.
#
# The portal patient ("BrightPath") has blocked one community peer so the
# "Blocked peers" panel in the messaging inbox has a realistic entry out of the
# box. A block is enforced mutually: neither side can open or continue a
# peer-buddy chat while it stands.
#
# (blocker_handle, blocked_handle, reason)
# --------------------------------------------------------------------------- #
PEER_BLOCKS_DATA = [
    (
        "BrightPath",
        "GraceWalker",
        "Sent repeated unsolicited messages asking for my phone number.",
    ),
]


def _reset_schema() -> None:
    """Drop and recreate every table so the schema matches the models."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def seed(force: bool = False) -> None:
    if force:
        # Rebuild the schema first so new Phase 4 tables/columns exist before
        # any ORM query runs against the (possibly stale) database file.
        _reset_schema()

    db = SessionLocal()
    try:
        already_seeded = db.query(User).count() > 0 or db.query(Patient).count() > 0
        if already_seeded and not force:
            print("Database already contains data. Re-run with --force to reseed.")
            return

        # ------------------------------------------------------------------ #
        # Users (one demo login per role)
        # ------------------------------------------------------------------ #
        users = {}
        for full_name, email, role in DEMO_USERS:
            user = User(
                full_name=full_name,
                email=email,
                hashed_password=hash_password(DEFAULT_PASSWORD),
                role=role,
            )
            db.add(user)
            users[role] = user
        db.commit()
        for user in users.values():
            db.refresh(user)

        doctor = users["doctor"]
        pharmacist = users["pharmacist"]
        lab_tech = users["lab_tech"]
        patient_user = users["patient"]

        # A second physician so the patient booking flow has someone to choose.
        doctor2 = User(
            full_name="Dr. Marcus Webb",
            email="doctor2@hospital.local",
            hashed_password=hash_password(DEFAULT_PASSWORD),
            role="doctor",
        )
        db.add(doctor2)
        db.commit()
        db.refresh(doctor2)

        # A second patient login, linked to Aisha Khan's chart below, so the
        # Stage 2 peer-buddy messaging flow has a real counterpart to chat with.
        patient_user2 = User(
            full_name="Aisha Khan",
            email="patient2@hospital.local",
            hashed_password=hash_password(DEFAULT_PASSWORD),
            role="patient",
        )
        db.add(patient_user2)
        db.commit()
        db.refresh(patient_user2)

        # ------------------------------------------------------------------ #
        # Onboarding: staff credential profiles + pending applications
        #
        # Every demo staff account gets a verified HR / credential profile, and
        # two self-registered staff applications are left awaiting approval so
        # the admin onboarding review queue is populated out of the box.
        # ------------------------------------------------------------------ #
        staff_profile_specs = [
            (
                doctor,
                "EMP-1001",
                "MED-1001",
                "Internal Medicine",
                "Consultant Physician",
                "Ward A",
                "+1-202-555-0201",
                "Leads the general medical team and the morning ward round.",
            ),
            (
                doctor2,
                "EMP-1002",
                "MED-1002",
                "Cardiology",
                "Consultant Cardiologist",
                "Ward C",
                "+1-202-555-0202",
                "Cardiology lead; runs the chest-pain pathway.",
            ),
            (
                users["nurse"],
                "EMP-1003",
                None,
                "Nursing",
                "Charge Nurse",
                "Ward A",
                "+1-202-555-0203",
                "Ward A charge nurse.",
            ),
            (
                pharmacist,
                "EMP-1004",
                "PHM-1004",
                "Pharmacy",
                "Clinical Pharmacist",
                None,
                "+1-202-555-0204",
                "Screens prescriptions and runs the DDI safety checks.",
            ),
            (
                lab_tech,
                "EMP-1005",
                "LAB-1005",
                "Laboratory",
                "Biomedical Scientist",
                None,
                "+1-202-555-0205",
                "Haematology and biochemistry bench.",
            ),
            (
                users["storekeeper"],
                "EMP-1006",
                None,
                "Stores",
                "Storekeeper",
                None,
                "+1-202-555-0206",
                "Scan4Safety stock controller.",
            ),
        ]
        for (
            user,
            employee_id,
            license_number,
            department,
            specialty,
            ward,
            phone,
            bio,
        ) in staff_profile_specs:
            db.add(
                StaffProfile(
                    user_id=user.id,
                    employee_id=employee_id,
                    license_number=license_number,
                    department=department,
                    specialty=specialty,
                    assigned_ward=ward,
                    phone=phone,
                    bio=bio,
                    verified_by_user_id=users["super_admin"].id,
                    verified_at=utcnow(),
                )
            )
        db.commit()

        pending_specs = [
            (
                "Dr. Grace Okafor",
                "grace.okafor@hospital.local",
                "doctor",
                "EMP-2001",
                "MED-2001",
                "Emergency Medicine",
                "Registrar",
                "Ward E",
                "+1-202-555-0211",
                "Registrar rotating through the emergency department.",
            ),
            (
                "Tom Alvarez",
                "tom.alvarez@hospital.local",
                "nurse",
                "EMP-2002",
                None,
                "Nursing",
                "Staff Nurse",
                "Ward B",
                "+1-202-555-0212",
                "Newly qualified staff nurse.",
            ),
        ]
        pending_users = []
        for (
            full_name,
            email,
            role,
            employee_id,
            license_number,
            department,
            specialty,
            ward,
            phone,
            bio,
        ) in pending_specs:
            applicant = User(
                full_name=full_name,
                email=email,
                hashed_password=hash_password(DEFAULT_PASSWORD),
                role=role,
                phone=phone,
                account_status="pending_approval",
                is_active=True,
            )
            db.add(applicant)
            db.flush()
            db.add(
                StaffProfile(
                    user_id=applicant.id,
                    employee_id=employee_id,
                    license_number=license_number,
                    department=department,
                    specialty=specialty,
                    assigned_ward=ward,
                    phone=phone,
                    bio=bio,
                )
            )
            pending_users.append(applicant)
        db.commit()

        # ------------------------------------------------------------------ #
        # Inventory
        # ------------------------------------------------------------------ #
        inventory = {}
        for name, sku, category, qty, reorder, price in INVENTORY_DATA:
            item = InventoryItem(
                name=name,
                sku=sku,
                category=category,
                quantity_in_stock=qty,
                reorder_level=reorder,
                unit_price=price,
            )
            db.add(item)
            inventory[name] = item
        db.commit()
        for item in inventory.values():
            db.refresh(item)

        # Medication name used in prescriptions -> inventory SKU.
        med_to_item = {
            "Amoxicillin": inventory["Amoxicillin 500mg Cap"],
            "Atorvastatin": inventory["Atorvastatin 20mg Tab"],
            "Aspirin": inventory["Aspirin 81mg Tab"],
            "Paracetamol": inventory["Paracetamol 1g Tab"],
            "Sumatriptan": inventory["Sumatriptan 50mg Tab"],
            "Metformin": inventory["Metformin 1000mg Tab"],
            "Lisinopril": inventory["Lisinopril 10mg Tab"],
            "Ibuprofen": inventory["Ibuprofen 400mg Tab"],
        }

        # ------------------------------------------------------------------ #
        # Patients
        # ------------------------------------------------------------------ #
        patients_data = [
            dict(
                mrn="MRN-100001",
                first_name="James",
                last_name="Carter",
                dob=date(1958, 3, 12),
                gender="male",
                phone="+1-202-555-0143",
                blood_group="O+",
                allergies="Penicillin, Sulfa",
            ),
            dict(
                mrn="MRN-100002",
                first_name="Maria",
                last_name="Gonzalez",
                dob=date(1979, 7, 30),
                gender="female",
                phone="+1-202-555-0187",
                blood_group="A+",
                allergies="None known",
            ),
            dict(
                mrn="MRN-100003",
                first_name="Aisha",
                last_name="Khan",
                dob=date(1992, 11, 5),
                gender="female",
                phone="+1-202-555-0110",
                blood_group="B-",
                allergies="Sulfa drugs",
                # Linked to the ``patient2@hospital.local`` login so the Stage 2
                # peer-buddy messaging flow has a second real participant.
                user_id=patient_user2.id,
            ),
            dict(
                mrn="MRN-100004",
                first_name="Thomas",
                last_name="Nguyen",
                dob=date(1965, 1, 22),
                gender="male",
                phone="+1-202-555-0164",
                blood_group="AB+",
                allergies="Latex",
            ),
            dict(
                mrn="MRN-100005",
                first_name="Sofia",
                last_name="Rossi",
                dob=date(2001, 9, 18),
                gender="female",
                phone="+1-202-555-0199",
                blood_group="O-",
                allergies="Aspirin",
            ),
            # This record is linked to the seeded ``patient@hospital.local``
            # login so the patient portal can resolve "my" chart.
            dict(
                mrn="MRN-100006",
                first_name="Jordan",
                last_name="Blake",
                dob=date(1986, 4, 27),
                gender="male",
                phone="+1-202-555-0122",
                blood_group="A-",
                allergies="None known",
                user_id=patient_user.id,
            ),
        ]
        patients = [Patient(**data) for data in patients_data]
        db.add_all(patients)
        db.commit()
        for patient in patients:
            db.refresh(patient)

        # ------------------------------------------------------------------ #
        # Encounters + vitals + prescriptions + lab orders
        # ------------------------------------------------------------------ #
        now = utcnow()

        # Pharmacy screening overrides, keyed by (encounter index, medication), so
        # the pharmacist workspace opens with a realistic mix of prescriptions in
        # every workflow state (pending_screen / queried / verified / dispensed).
        pharmacy_overrides = {
            # A documented DDI override: aspirin continued next to warfarin.
            (0, "Aspirin"): {
                "pharmacy_status": "pending_screen",
                "ddi_override_reason": (
                    "Continued for secondary prevention alongside warfarin; "
                    "bleeding risk accepted with gastric protection and INR checks."
                ),
            },
            # TTO discharge antibiotic, already clinically verified by pharmacy and
            # waiting to be handed out.
            (1, "Amoxicillin"): {"pharmacy_status": "verified"},
            # Paracetamol for the same closed encounter was dispensed on the day.
            (1, "Paracetamol"): {"pharmacy_status": "dispensed"},
            # A prescription the pharmacist flagged back to the prescriber.
            (3, "Metformin"): {
                "pharmacy_status": "queried",
                "pharmacy_query_note": (
                    "Dose appears high next to the last recorded eGFR - please "
                    "confirm renal function and the intended dose."
                ),
            },
            # The portal patient's discharge antihypertensive was supplied on exit.
            (6, "Lisinopril"): {"pharmacy_status": "dispensed"},
        }

        encounters_spec = [
            # (patient, days_ago, complaint, diagnosis, status, vitals, rxs, labs)
            # Each rx tuple is (medication, dosage, frequency, days, qty) with an
            # optional 6th element ``is_tto`` (discharge/"To Take Out" flag).
            (
                patients[0],
                0,
                "Chest tightness on exertion",
                "Stable angina",
                "open",
                dict(
                    bp_systolic=148,
                    bp_diastolic=92,
                    heart_rate=88,
                    temp_c=36.8,
                    spo2=93,
                    respiratory_rate=24,
                    on_supplemental_oxygen=True,
                    consciousness="alert",
                ),
                [
                    ("Atorvastatin", "20 mg", "once daily", 30, 30),
                    ("Aspirin", "81 mg", "once daily", 30, 30),
                    # An active anticoagulant so the drug-drug interaction engine
                    # is demonstrable out of the box: prescribing an NSAID (e.g.
                    # Ibuprofen) alongside Warfarin raises a "major" bleeding flag.
                    ("Warfarin", "5 mg", "once daily", 30, 30),
                ],
                [
                    ("Lipid Panel", "completed", "LDL 4.1 mmol/L", "< 3.4 mmol/L", True),
                    ("Troponin I", "completed", "0.01 ng/mL", "< 0.04 ng/mL", False),
                    ("ECG", "pending", None, "Normal sinus rhythm", False),
                ],
            ),
            (
                patients[1],
                2,
                "Persistent cough and fever",
                "Community-acquired pneumonia",
                "closed",
                dict(
                    bp_systolic=118,
                    bp_diastolic=76,
                    heart_rate=96,
                    temp_c=38.6,
                    spo2=92,
                    respiratory_rate=26,
                    on_supplemental_oxygen=True,
                    consciousness="alert",
                ),
                [
                    # The discharge antibiotic is flagged TTO (To Take Out) so
                    # the pharmacy-verification workflow has a real example.
                    ("Amoxicillin", "500 mg", "three times daily", 7, 21, True),
                    ("Paracetamol", "1 g", "as needed", 5, 10),
                ],
                [
                    ("CRP", "completed", "128 mg/L", "< 5 mg/L", True),
                    ("Chest X-Ray", "completed", "Right lower lobe infiltrate", "Clear lungs", True),
                ],
            ),
            (
                patients[2],
                5,
                "Recurrent headaches",
                "Migraine without aura",
                "open",
                dict(
                    bp_systolic=124,
                    bp_diastolic=80,
                    heart_rate=72,
                    temp_c=36.6,
                    spo2=99,
                    respiratory_rate=16,
                    on_supplemental_oxygen=False,
                    consciousness="alert",
                ),
                [("Sumatriptan", "50 mg", "as needed", 10, 6)],
                [("CBC", "pending", None, "4.5-11.0 x10^9/L", False)],
            ),
            (
                patients[3],
                9,
                "Routine diabetes review",
                "Type 2 diabetes mellitus",
                "closed",
                dict(
                    bp_systolic=138,
                    bp_diastolic=84,
                    heart_rate=78,
                    temp_c=36.7,
                    spo2=98,
                    respiratory_rate=18,
                    on_supplemental_oxygen=False,
                    consciousness="alert",
                ),
                [
                    ("Metformin", "1000 mg", "twice daily", 90, 180),
                    ("Lisinopril", "10 mg", "once daily", 90, 90),
                ],
                [
                    ("HbA1c", "completed", "8.2 %", "< 7.0 %", True),
                    ("Fasting Glucose", "completed", "9.1 mmol/L", "3.9-5.5 mmol/L", True),
                ],
            ),
            (
                patients[4],
                1,
                "Sore throat and fatigue",
                "Acute viral pharyngitis",
                "open",
                dict(
                    bp_systolic=112,
                    bp_diastolic=70,
                    heart_rate=84,
                    temp_c=37.9,
                    spo2=98,
                    respiratory_rate=18,
                    on_supplemental_oxygen=False,
                    consciousness="alert",
                ),
                [("Ibuprofen", "400 mg", "three times daily", 3, 9)],
                [
                    ("Rapid Strep Test", "completed", "Negative", "Negative", False),
                    ("Throat Swab Culture", "pending", None, "No growth", False),
                ],
            ),
            # --- Patient-portal account (Jordan Blake) ---------------------
            (
                patients[5],
                3,
                "Recurring headaches with light sensitivity",
                "Migraine without aura",
                "open",
                dict(bp_systolic=128, bp_diastolic=82, heart_rate=76, temp_c=36.7, spo2=98),
                [("Sumatriptan", "50 mg", "as needed", 10, 6)],
                [
                    ("CBC", "completed", "6.1 x10^9/L", "4.5-11.0 x10^9/L", False),
                    ("MRI Brain", "pending", None, "No acute findings", False),
                ],
            ),
            (
                patients[5],
                20,
                "Annual physical review",
                "Hypertension, stage 1",
                "closed",
                dict(
                    bp_systolic=142,
                    bp_diastolic=90,
                    heart_rate=80,
                    temp_c=36.6,
                    spo2=99,
                    respiratory_rate=16,
                    on_supplemental_oxygen=False,
                    consciousness="alert",
                ),
                # Antihypertensive continued on discharge -> flagged TTO so the
                # portal patient's discharge summary carries a medication list.
                [("Lisinopril", "10 mg", "once daily", 90, 90, True)],
                [("Lipid Panel", "completed", "LDL 3.9 mmol/L", "< 3.4 mmol/L", True)],
            ),
        ]

        lab_order_count = 0
        confidential_encounter_id = None
        for encounter_index, (
            patient,
            days_ago,
            complaint,
            diagnosis,
            enc_status,
            vitals_data,
            rxs,
            labs,
        ) in enumerate(encounters_spec):
            visit_date = now - timedelta(days=days_ago)
            # Flag the very first encounter as confidential so the patient FHIR
            # export's ethics filter is demonstrable straight away.
            is_confidential = encounter_index == 0
            encounter = Encounter(
                patient_id=patient.id,
                doctor_id=doctor.id,
                visit_date=visit_date,
                chief_complaint=complaint,
                diagnosis=diagnosis,
                notes=f"Seen by Dr. Evelyn Stone. Follow-up as needed. ({diagnosis})",
                status=enc_status,
                is_confidential=is_confidential,
            )
            db.add(encounter)
            db.commit()
            db.refresh(encounter)
            if is_confidential:
                confidential_encounter_id = encounter.id

            db.add(
                Vitals(
                    encounter_id=encounter.id,
                    recorded_at=visit_date + timedelta(minutes=15),
                    **vitals_data,
                )
            )

            for rx in rxs:
                med, dosage, frequency, days, qty = rx[:5]
                is_tto = bool(rx[5]) if len(rx) > 5 else False
                item = med_to_item.get(med)
                rx_fields = dict(
                    encounter_id=encounter.id,
                    medication_name=med,
                    dosage=dosage,
                    frequency=frequency,
                    duration_days=days,
                    quantity=qty,
                    inventory_item_id=item.id if item else None,
                    is_tto=is_tto,
                )
                # Layer the curated pharmacy screening state on top of the base
                # prescription (see ``pharmacy_overrides`` above).
                rx_fields.update(pharmacy_overrides.get((encounter_index, med), {}))
                pharmacy_status = rx_fields.get("pharmacy_status", "pending_screen")
                if pharmacy_status in ("verified", "dispensed"):
                    rx_fields.setdefault("pharmacy_verified_at", visit_date + timedelta(hours=1))
                    rx_fields.setdefault("pharmacy_verified_by_user_id", pharmacist.id)
                if pharmacy_status == "dispensed":
                    rx_fields.setdefault("status", "dispensed")
                    rx_fields.setdefault("dispensed_at", visit_date + timedelta(hours=2))
                    rx_fields.setdefault("dispensed_by_user_id", pharmacist.id)
                    rx_fields.setdefault("dispense_quantity", qty)
                    rx_fields.setdefault("batch_number", f"BATCH-{encounter.id:04d}-{med[:3].upper()}")
                db.add(Prescription(**rx_fields))

            for test_name, lab_status, result_value, reference_range, abnormal in labs:
                completed = lab_status == "completed"
                db.add(
                    LabOrder(
                        encounter_id=encounter.id,
                        patient_id=patient.id,
                        test_name=test_name,
                        status=lab_status,
                        result_value=result_value,
                        reference_range=reference_range,
                        is_abnormal=abnormal,
                        completed_by=lab_tech.id if completed else None,
                        completed_at=visit_date + timedelta(hours=3) if completed else None,
                        released_to_patient_at=(
                            visit_date + timedelta(hours=4) if completed else None
                        ),
                        created_at=visit_date + timedelta(minutes=20),
                    )
                )
                lab_order_count += 1

            db.commit()

        # ------------------------------------------------------------------ #
        # Discharge summary (TTO discharge workflow)
        #
        # One signed & released discharge summary for the portal patient so the
        # staff chart's "Discharge Summary" section and the patient's printable
        # "Discharge" view both have a real document out of the box. It snapshots
        # the patient's TTO (To Take Out) medications at the point of discharge.
        # ------------------------------------------------------------------ #
        summary_patient = patients[5]
        discharge_encounter = (
            db.query(Encounter)
            .filter(
                Encounter.patient_id == summary_patient.id,
                Encounter.status == "closed",
            )
            .order_by(Encounter.visit_date.desc())
            .first()
        )
        discharge_meds = (
            db.query(Prescription)
            .filter(
                Prescription.encounter_id == discharge_encounter.id,
                Prescription.is_tto.is_(True),
            )
            .all()
        )
        discharge_summary = DischargeSummary(
            patient_id=summary_patient.id,
            encounter_id=discharge_encounter.id,
            author_user_id=doctor.id,
            status="signed",
            primary_diagnosis=discharge_encounter.diagnosis,
            clinical_summary=(
                "Reviewed in clinic for stage 1 hypertension. Blood pressure is "
                "improving on therapy with no evidence of end-organ damage. "
                "Discharged home in a stable condition."
            ),
            procedures_performed="Full blood count, renal profile and lipid panel.",
            follow_up_plan=(
                "GP review in 2 weeks with a home blood-pressure diary; repeat "
                "renal profile in 4 weeks."
            ),
            red_flag_advice=(
                "Seek urgent care if you develop chest pain, a severe headache, "
                "visual disturbance or weakness on one side of the body."
            ),
            tto_medication_ids=[rx.id for rx in discharge_meds],
            signed_at=now - timedelta(days=2),
            signed_by_user_id=doctor.id,
            released_to_patient_at=now - timedelta(days=2) + timedelta(hours=2),
        )
        db.add(discharge_summary)
        db.commit()
        db.refresh(discharge_summary)

        # ------------------------------------------------------------------ #
        # Rich vitals history for the portal patient (trend charts).
        #
        # The patient-portal account (Jordan Blake) gets a dense, timestamped
        # series of readings — including deliberately abnormal ones — so the
        # BP / heart-rate / SpO2 trend chart and the clinical-safety badges
        # have meaningful history to display.
        # ------------------------------------------------------------------ #
        portal_encounters = (
            db.query(Encounter)
            .filter(Encounter.patient_id == patients[5].id)
            .order_by(Encounter.visit_date)
            .all()
        )
        trend_encounter = portal_encounters[-1]
        # (days_ago, systolic, diastolic, heart_rate, temp_c, spo2,
        #  respiratory_rate, on_supplemental_oxygen, consciousness)
        vitals_trend = [
            (150, 134, 86, 78, 36.6, 98, 16, False, "alert"),
            (120, 138, 88, 82, 36.7, 97, 18, False, "alert"),
            (95, 142, 90, 84, 36.5, 97, 18, False, "alert"),
            (60, 136, 85, 80, 36.8, 98, 16, False, "alert"),
            (45, 130, 82, 74, 36.6, 99, 16, False, "alert"),
            # A documented flare-up: on oxygen, tachypnoeic, desaturating.
            # NEWS2 = 6 (medium) so the trend history shows a real escalation.
            (30, 148, 94, 88, 37.9, 93, 24, True, "alert"),
            (21, 140, 89, 79, 36.7, 98, 18, False, "alert"),
            (14, 128, 80, 72, 36.6, 99, 16, False, "alert"),
            (7, 126, 78, 70, 36.5, 99, 16, False, "alert"),
        ]
        for (
            days_ago,
            sys,
            dia,
            hr,
            temp,
            spo2,
            resp_rate,
            on_oxygen,
            consciousness,
        ) in vitals_trend:
            db.add(
                Vitals(
                    encounter_id=trend_encounter.id,
                    recorded_at=now - timedelta(days=days_ago),
                    bp_systolic=sys,
                    bp_diastolic=dia,
                    heart_rate=hr,
                    temp_c=temp,
                    spo2=spo2,
                    respiratory_rate=resp_rate,
                    on_supplemental_oxygen=on_oxygen,
                    consciousness=consciousness,
                )
            )
        db.commit()

        # ------------------------------------------------------------------ #
        # Appointments (upcoming, past and cancelled)
        # ------------------------------------------------------------------ #
        appointments_spec = [
            # (patient, doctor, offset_days_from_now, reason, status)
            (patients[5], doctor, 7, "Follow-up: migraine review", "scheduled"),
            (patients[5], doctor2, 21, "Blood pressure check", "scheduled"),
            (patients[5], doctor, -10, "Acute headache visit", "completed"),
            (patients[5], doctor, -35, "Annual physical", "completed"),
            (patients[5], doctor2, -5, "Follow-up consultation", "cancelled"),
            (patients[0], doctor, 3, "Cardiology follow-up", "scheduled"),
            (patients[1], doctor2, 5, "Post-pneumonia review", "scheduled"),
            (patients[3], doctor, -2, "Diabetes review", "completed"),
        ]
        for patient, doc, offset_days, reason, appt_status in appointments_spec:
            db.add(
                Appointment(
                    patient_id=patient.id,
                    doctor_id=doc.id,
                    scheduled_at=now + timedelta(days=offset_days),
                    reason=reason,
                    status=appt_status,
                )
            )
        db.commit()

        # ------------------------------------------------------------------ #
        # Invoices & payments (Phase 4 billing)
        #
        # A mix of paid and unpaid NGN invoices — the patient-portal account
        # (Jordan Blake) carries several so the Billing page has data. Settled
        # invoices get a matching successful Flutterwave payment row.
        # ------------------------------------------------------------------ #
        invoices_spec = [
            # (patient, description, amount, status, created_days_ago, paid_days_ago)
            (patients[5], "General outpatient consultation", 15000.00, "unpaid", 5, None),
            (patients[5], "Complete Blood Count (CBC)", 7500.00, "unpaid", 3, None),
            (patients[5], "Brain MRI (with contrast)", 120000.00, "unpaid", 12, None),
            (patients[5], "Neurology consultation", 20000.00, "paid", 20, 18),
            (patients[5], "Lipid panel", 9500.00, "paid", 22, 21),
            (patients[0], "Cardiology review + ECG", 35000.00, "unpaid", 1, None),
            (patients[1], "Chest X-Ray", 18000.00, "paid", 6, 5),
        ]

        invoice_count = 0
        payment_count = 0
        for index, (
            patient,
            description,
            amount,
            inv_status,
            created_days_ago,
            paid_days_ago,
        ) in enumerate(invoices_spec):
            created_at = now - timedelta(days=created_days_ago)
            is_paid = inv_status == "paid"
            invoice = Invoice(
                patient_id=patient.id,
                description=description,
                amount=amount,
                currency="NGN",
                status=inv_status,
                created_at=created_at,
                paid_at=(now - timedelta(days=paid_days_ago))
                if is_paid and paid_days_ago is not None
                else None,
            )
            db.add(invoice)
            db.commit()
            db.refresh(invoice)
            invoice_count += 1

            if is_paid:
                db.add(
                    Payment(
                        invoice_id=invoice.id,
                        gateway="flutterwave",
                        tx_ref=f"EMR-{invoice.id}-seed{index:03d}",
                        flutterwave_tx_id=f"SEED-{index:05d}",
                        amount=amount,
                        currency="NGN",
                        status="successful",
                        created_at=created_at,
                        updated_at=invoice.paid_at or created_at,
                    )
                )
                payment_count += 1
            db.commit()

        # ------------------------------------------------------------------ #
        # Scriptural Healing: curated verses + sample prayer requests
        # ------------------------------------------------------------------ #
        for title, reference, text, category in SCRIPTURES_DATA:
            db.add(
                Scripture(
                    title=title,
                    reference=reference,
                    text=text,
                    category=category,
                )
            )
        db.commit()

        patient_lookup = {"portal": patients[5], "asha": patients[2]}
        prayer_count = 0
        for who, request_text, anonymous, pr_status in PRAYER_REQUESTS_DATA:
            prayed_for = pr_status == "prayed_for"
            db.add(
                PrayerRequest(
                    patient_id=patient_lookup[who].id,
                    request_text=request_text,
                    is_anonymous=anonymous,
                    status=pr_status,
                    prayed_at=now if prayed_for else None,
                    prayed_by=users["nurse"].id if prayed_for else None,
                )
            )
            prayer_count += 1
        db.commit()

        # ------------------------------------------------------------------ #
        # Patient Community Platform (Stage 1)
        # ------------------------------------------------------------------ #
        lounges = {}
        for slug, name, description, category, icon in LOUNGES_DATA:
            lounge = Lounge(
                slug=slug,
                name=name,
                description=description,
                category=category,
                icon=icon,
            )
            db.add(lounge)
            lounges[slug] = lounge
        db.commit()
        for lounge in lounges.values():
            db.refresh(lounge)

        # Pseudonymous community profiles for the seeded patients (all opted in
        # so the community feels alive the moment the portal is opened).
        profiles = {}
        for handle, patient_index, avatar_color, bio in COMMUNITY_PROFILES_DATA:
            profile = CommunityProfile(
                patient_id=patients[patient_index].id,
                display_handle=handle,
                avatar_color=avatar_color,
                bio=bio,
                opted_in=True,
                accepted_guidelines_at=now,
            )
            db.add(profile)
            profiles[handle] = profile
        db.commit()
        for profile in profiles.values():
            db.refresh(profile)

        handle_to_patient = {
            handle: patients[patient_index]
            for handle, patient_index, _color, _bio in COMMUNITY_PROFILES_DATA
        }

        # Starter lounge posts + Hope Wall milestones.
        posts = []
        for index, (
            post_type,
            lounge_slug,
            author_handle,
            title,
            body,
            days_ago,
            reported,
        ) in enumerate(COMMUNITY_POSTS_DATA):
            post = CommunityPost(
                lounge_id=lounges[lounge_slug].id if lounge_slug else None,
                author_patient_id=handle_to_patient[author_handle].id,
                post_type=post_type,
                title=title,
                body=body,
                is_reported=reported,
                is_hidden=False,
                created_at=now - timedelta(days=days_ago, hours=index),
            )
            db.add(post)
            posts.append(post)
        db.commit()
        for post in posts:
            db.refresh(post)

        # Threaded replies.
        reply_count = 0
        for post_index, author_handle, body, hours_after in POST_REPLIES_DATA:
            db.add(
                PostReply(
                    post_id=posts[post_index].id,
                    author_patient_id=handle_to_patient[author_handle].id,
                    body=body,
                    created_at=posts[post_index].created_at
                    + timedelta(hours=hours_after),
                )
            )
            reply_count += 1

        # Empathy reactions (unique per post + patient + reaction type).
        reaction_count = 0
        seen_reactions = set()
        for post_index, handle, reaction_type in POST_REACTIONS_DATA:
            key = (posts[post_index].id, handle_to_patient[handle].id, reaction_type)
            if key in seen_reactions:
                continue
            seen_reactions.add(key)
            db.add(
                PostReaction(
                    post_id=posts[post_index].id,
                    patient_id=handle_to_patient[handle].id,
                    reaction_type=reaction_type,
                )
            )
            reaction_count += 1
        db.commit()

        # ------------------------------------------------------------------ #
        # Care Team & Peer Buddy Messaging (Stage 2)
        #
        # Two seeded threads for the portal patient (Jordan Blake):
        #   * a ``care_team`` chat with Dr. Evelyn Stone, and
        #   * a ``peer_buddy`` chat with Aisha Khan (handle "QuietStrength").
        # Each leaves the patient with one unread message so the inbox badge is
        # visible straight away.
        # ------------------------------------------------------------------ #
        def _seed_conversation(conv_type, participant_ids, message_spec, read_upto):
            """Create a conversation, its messages and per-participant read state.

            ``message_spec`` is a list of ``(sender_user_id, body, minutes_ago)``
            and ``read_upto`` maps ``user_id -> minutes_ago`` of their last read.
            """
            conversation = Conversation(conversation_type=conv_type)
            db.add(conversation)
            db.commit()
            db.refresh(conversation)

            for uid in participant_ids:
                minutes = read_upto.get(uid)
                db.add(
                    ConversationParticipant(
                        conversation_id=conversation.id,
                        user_id=uid,
                        last_read_at=(now - timedelta(minutes=minutes))
                        if minutes is not None
                        else None,
                    )
                )
            db.commit()

            last_moment = None
            for sender_id, body, minutes_ago in message_spec:
                moment = now - timedelta(minutes=minutes_ago)
                db.add(
                    Message(
                        conversation_id=conversation.id,
                        sender_user_id=sender_id,
                        body=body,
                        created_at=moment,
                    )
                )
                last_moment = moment
            if last_moment is not None:
                conversation.updated_at = last_moment
            db.commit()
            db.refresh(conversation)
            return conversation

        # care_team: patient <-> Dr. Evelyn Stone.
        _seed_conversation(
            "care_team",
            [patient_user.id, doctor.id],
            [
                (
                    doctor.id,
                    "Hi Jordan, just checking in on how you've been feeling "
                    "since your last visit.",
                    2880,
                ),
                (
                    patient_user.id,
                    "Thanks, Dr. Stone. The headaches are a bit better but I "
                    "still get them in the afternoons.",
                    2760,
                ),
                (
                    doctor.id,
                    "That's good to hear. Keep a note of when they start and "
                    "we'll review at your next appointment.",
                    1500,
                ),
            ],
            # Patient read up to the 2nd message -> the 3rd is unread (1).
            {patient_user.id: 2760, doctor.id: 1500},
        )

        # peer_buddy: patient <-> Aisha (handle "QuietStrength").
        _seed_conversation(
            "peer_buddy",
            [patient_user.id, patient_user2.id],
            [
                (
                    patient_user2.id,
                    "Hi! I saw your post about the migraines — I get them too, "
                    "you're not alone.",
                    2000,
                ),
                (
                    patient_user.id,
                    "Thank you, that really helps. Some days it's hard to "
                    "explain to people who haven't been through it.",
                    1900,
                ),
                (
                    patient_user2.id,
                    "I know exactly what you mean. Here if you ever want to "
                    "talk — one day at a time.",
                    900,
                ),
            ],
            {patient_user.id: 1900, patient_user2.id: 900},
        )

        # ------------------------------------------------------------------ #
        # Daily Mood & Spirit Check-Ins (Stage 3)
        #
        # A week of check-ins for the portal patient, including one shared,
        # unacknowledged ``lonely`` entry (a live triage-rail alert) and one
        # already-acknowledged ``overwhelmed`` entry (a settled example).
        # ------------------------------------------------------------------ #
        mood_count = 0
        shared_open = 0
        for days_ago, mood, note, shared, acknowledged in MOOD_CHECK_INS_DATA:
            created_at = now - timedelta(days=days_ago, hours=2)
            db.add(
                MoodCheckIn(
                    patient_id=patients[5].id,
                    mood=mood,
                    note=note,
                    shared_with_care_team=shared,
                    care_team_acknowledged_at=(
                        created_at + timedelta(hours=4) if acknowledged else None
                    ),
                    acknowledged_by_user_id=(
                        users["doctor"].id if acknowledged else None
                    ),
                    created_at=created_at,
                )
            )
            mood_count += 1
            if shared and not acknowledged:
                shared_open += 1
        db.commit()

        # ------------------------------------------------------------------ #
        # Live Healing Circles (Stage 4)
        #
        # Three themed real-time rooms, their memberships and a short starter
        # conversation. The portal patient ("BrightPath") joins every room.
        # ------------------------------------------------------------------ #
        circles = {}
        for slug, name, description, topic, icon in CIRCLES_DATA:
            circle = HealingCircle(
                slug=slug,
                name=name,
                description=description,
                topic=topic,
                icon=icon,
            )
            db.add(circle)
            circles[slug] = circle
        db.commit()
        for circle in circles.values():
            db.refresh(circle)

        membership_count = 0
        for slug, handle in CIRCLE_MEMBERSHIPS_DATA:
            db.add(
                CircleMembership(
                    circle_id=circles[slug].id,
                    patient_id=handle_to_patient[handle].id,
                    joined_at=now - timedelta(days=14),
                    last_read_at=now - timedelta(hours=2),
                )
            )
            membership_count += 1
        db.commit()

        circle_message_count = 0
        for slug, handle, body, minutes_ago in CIRCLE_MESSAGES_DATA:
            db.add(
                CircleMessage(
                    circle_id=circles[slug].id,
                    author_patient_id=handle_to_patient[handle].id,
                    body=body,
                    created_at=now - timedelta(minutes=minutes_ago),
                )
            )
            circle_message_count += 1
        db.commit()

        # ------------------------------------------------------------------ #
        # Safe, real-time private messaging (Stage 5)
        #
        # A peer block so the messaging inbox's "Blocked peers" panel has data,
        # and so the mutual-block guard is demonstrable out of the box.
        # ------------------------------------------------------------------ #
        for blocker_handle, blocked_handle, reason in PEER_BLOCKS_DATA:
            db.add(
                PeerBlock(
                    blocker_patient_id=handle_to_patient[blocker_handle].id,
                    blocked_patient_id=handle_to_patient[blocked_handle].id,
                    reason=reason,
                    created_at=now - timedelta(days=2),
                )
            )
        db.commit()

        # ------------------------------------------------------------------ #
        # Nurse Workspace (Stage 6): eMAR administrations + SBAR handovers
        #
        # A few realistic dose events on the open ward (including a *refused*
        # dose with a clinical reason) so the eMAR tab has history, plus two
        # SBAR shift handovers -- one already signed off and one still awaiting
        # the incoming nurse -- so the Ward Board's "handover pending" flag is
        # demonstrable out of the box.
        # ------------------------------------------------------------------ #
        nurse_user = users["nurse"]

        def _open_prescription(patient, medication):
            """The patient's open-encounter prescription for ``medication``."""
            return (
                db.query(Prescription)
                .join(Encounter, Prescription.encounter_id == Encounter.id)
                .filter(
                    Encounter.patient_id == patient.id,
                    Encounter.status == "open",
                    Prescription.medication_name == medication,
                )
                .order_by(Prescription.id.desc())
                .first()
            )

        medication_admin_specs = [
            # (patient, medication, status, dose_given, notes, minutes_ago)
            (patients[0], "Atorvastatin", "given", "20 mg", None, 180),
            (
                patients[0],
                "Warfarin",
                "refused",
                None,
                "Patient declined this dose \u2014 awaiting an updated INR "
                "before taking another anticoagulant.",
                90,
            ),
            (
                patients[4],
                "Ibuprofen",
                "held",
                None,
                "Held: patient reported epigastric pain; reviewed for possible "
                "gastritis.",
                45,
            ),
        ]
        medication_admin_count = 0
        for (
            patient,
            medication,
            admin_status,
            dose_given,
            notes,
            minutes_ago,
        ) in medication_admin_specs:
            prescription = _open_prescription(patient, medication)
            if prescription is None:
                continue
            db.add(
                MedicationAdministration(
                    prescription_id=prescription.id,
                    patient_id=patient.id,
                    administered_by_user_id=nurse_user.id,
                    status=admin_status,
                    dose_given=dose_given,
                    notes=notes,
                    administered_at=now - timedelta(minutes=minutes_ago),
                )
            )
            medication_admin_count += 1
        db.commit()

        handover_specs = [
            # (patient, shift, situation, background, assessment,
            #  recommendation, acknowledged?)
            (
                patients[0],
                "night",
                "Reports chest tightness at rest with new shortness of breath "
                "overnight.",
                "Known stable angina on aspirin, atorvastatin and warfarin. "
                "NEWS2 has risen on the latest round of observations.",
                "Possible unstable angina \u2014 vitals trending worse and the "
                "patient looks uncomfortable.",
                "Please review for an ECG and serial troponins, and keep "
                "continuous SpO2 monitoring overnight.",
                False,
            ),
            (
                patients[4],
                "day",
                "Persistent sore throat with painful swallowing; pain 4/10 at "
                "rest.",
                "Acute viral pharyngitis, started regular ibuprofen and "
                "paracetamol; throat swab still pending.",
                "Comfort measures and analgesia are working; observations are "
                "reassuring.",
                "Continue analgesia, encourage oral fluids and chase the throat "
                "swab in the morning.",
                True,
            ),
        ]
        handover_count = 0
        for (
            patient,
            shift,
            situation,
            background,
            assessment,
            recommendation,
            acknowledged,
        ) in handover_specs:
            db.add(
                NursingHandover(
                    patient_id=patient.id,
                    author_user_id=nurse_user.id,
                    shift=shift,
                    situation=situation,
                    background=background,
                    assessment=assessment,
                    recommendation=recommendation,
                    acknowledged_by_user_id=nurse_user.id if acknowledged else None,
                    acknowledged_at=(
                        now - timedelta(hours=6) if acknowledged else None
                    ),
                    created_at=now - timedelta(hours=8),
                )
            )
            handover_count += 1
        db.commit()

        # ------------------------------------------------------------------ #
        # Security & Compliance: audit trail
        #
        # Seed a handful of realistic access events so the staff Audit Log table
        # and the patient portal's "Who Accessed My Chart" view are populated
        # the moment the app starts.
        # ------------------------------------------------------------------ #
        portal_patient = next(p for p in patients if p.user_id == patient_user.id)
        audit_entries = [
            (
                users["doctor"],
                "VIEW_PATIENT_CHART",
                "patient",
                str(portal_patient.id),
                portal_patient.id,
                "10.0.0.12",
                {"context": "chart open"},
            ),
            (
                users["nurse"],
                "VIEW_PATIENT_CHART",
                "patient",
                str(portal_patient.id),
                portal_patient.id,
                "10.0.0.31",
                {"context": "triage review"},
            ),
            (
                users["lab_tech"],
                "RELEASE_LAB_RESULT",
                "lab_order",
                None,
                portal_patient.id,
                "10.0.0.44",
                {"test_name": "CBC"},
            ),
            (
                users["doctor"],
                "EXPORT_FHIR",
                "patient",
                str(portal_patient.id),
                portal_patient.id,
                "10.0.0.12",
                {"format": "fhir-r4", "scope": "staff"},
            ),
            (
                users["doctor"],
                "TOGGLE_CONFIDENTIAL",
                "encounter",
                str(confidential_encounter_id),
                patients[0].id,
                "10.0.0.12",
                {"is_confidential": True},
            ),
        ]
        for offset, (
            actor,
            action,
            target_type,
            target_id,
            patient_id,
            ip,
            details,
        ) in enumerate(audit_entries):
            db.add(
                AuditLog(
                    actor_user_id=actor.id,
                    actor_name=actor.full_name,
                    actor_role=actor.role,
                    action=action,
                    target_type=target_type,
                    target_id=target_id,
                    patient_id=patient_id,
                    ip_address=ip,
                    details=details,
                    created_at=now - timedelta(hours=offset + 1),
                )
            )
        db.commit()

        print("Seed complete.")
        print(
            f"  Users:        {len(DEMO_USERS) + 2 + len(pending_users)} "
            f"(all password {DEFAULT_PASSWORD!r})"
        )
        for full_name, email, role in DEMO_USERS:
            print(f"    {role:<12} {email:<30} {full_name}")
        print(
            f"    {'doctor':<12} {doctor2.email:<30} {doctor2.full_name}  (secondary)"
        )
        print(
            f"    {'patient':<12} {patient_user2.email:<30} {patient_user2.full_name}  (peer-buddy)"
        )
        print(f"  Patients:     {len(patients)}")
        print(f"  Encounters:   {len(encounters_spec)}")
        print(
            f"  Vitals:       {len(encounters_spec) + len(vitals_trend)} readings "
            f"({len(vitals_trend)} for the portal patient's trend chart)"
        )
        news2_rows = db.query(Vitals).all()
        news2_escalations = sum(1 for row in news2_rows if row.escalation)
        news2_high = sum(1 for row in news2_rows if row.news2["risk"] == "high")
        news2_medium = sum(1 for row in news2_rows if row.news2["risk"] == "medium")
        print(
            f"  NEWS2:        {len(news2_rows)} scored readings "
            f"({news2_escalations} escalate: {news2_high} high, {news2_medium} medium) "
            "-> /worklist ranks by acuity"
        )
        print(f"  Appointments: {len(appointments_spec)}")
        print(f"  Inventory:    {len(INVENTORY_DATA)} items ({sum(1 for i in inventory.values() if i.is_low_stock)} low stock)")
        print(f"  Lab orders:   {lab_order_count}")
        print(f"  Audit events: {len(audit_entries)} (staff log + patient access log)")
        print(f"  Invoices:     {invoice_count} ({sum(1 for i in invoices_spec if i[3] == 'unpaid')} unpaid, {payment_count} paid)")
        print(f"  Scriptures:   {len(SCRIPTURES_DATA)} across healing/peace/strength/hope/gratitude")
        print(f"  Prayers:      {prayer_count} requests ({sum(1 for r in PRAYER_REQUESTS_DATA if r[3] == 'prayed_for')} prayed for)")
        print(
            f"  Community:    {len(LOUNGES_DATA)} lounges, "
            f"{len(COMMUNITY_PROFILES_DATA)} profiles, {len(COMMUNITY_POSTS_DATA)} posts "
            f"({sum(1 for p in COMMUNITY_POSTS_DATA if p[0] == 'hope_milestone')} Hope Wall), "
            f"{reply_count} replies, {reaction_count} reactions"
        )
        print(
            "  Messaging:    2 conversations "
            "(1 care_team with Dr. Stone, 1 peer_buddy with QuietStrength), "
            "3 messages each"
        )
        print(
            f"  Mood check-ins: {mood_count} over the past week "
            f"({shared_open} shared & unacknowledged for the triage rail)"
        )
        print(
            f"  Circles:      {len(CIRCLES_DATA)} live rooms, "
            f"{membership_count} memberships, {circle_message_count} messages"
        )
        print(
            f"  Peer blocks:  {len(PEER_BLOCKS_DATA)} "
            f"(BrightPath has blocked GraceWalker)"
        )
        tto_count = db.query(Prescription).filter(Prescription.is_tto.is_(True)).count()
        print(
            f"  Discharge:    1 signed & released summary, "
            f"{tto_count} TTO medication(s); Warfarin active for the DDI demo"
        )
        pharmacy_counts = {
            state: db.query(Prescription)
            .filter(Prescription.pharmacy_status == state)
            .count()
            for state in ("pending_screen", "queried", "verified", "dispensed")
        }
        print(
            "  Pharmacy:     "
            f"{pharmacy_counts['pending_screen']} awaiting screening, "
            f"{pharmacy_counts['queried']} queried, "
            f"{pharmacy_counts['verified']} verified, "
            f"{pharmacy_counts['dispensed']} dispensed -> /pharmacy"
        )
        pending_handovers = sum(1 for spec in handover_specs if not spec[6])
        print(
            f"  Nurse eMAR:   {medication_admin_count} dose event(s) "
            "(1 given, 1 refused, 1 held)"
        )
        print(
            f"  SBAR:         {handover_count} handover(s) "
            f"({pending_handovers} awaiting sign-off) -> /nursing/ward-board"
        )
        print(
            f"  Onboarding:   {len(staff_profile_specs)} verified staff profile(s), "
            f"{len(pending_users)} pending application(s) -> /onboarding/requests"
        )
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed the Hospital EMR database.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Drop & recreate tables, then seed fresh data.",
    )
    args = parser.parse_args()
    seed(force=args.force)
