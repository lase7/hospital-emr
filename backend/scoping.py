"""Per-user data scoping for the staff console.

Hospital-wide visibility is reserved for the super admins (``super_admin`` plus
the legacy ``admin`` alias) and for the function-specific consoles (nurse,
lab_tech, pharmacist, storekeeper) that legitimately work across the whole
hospital. An individual physician (``doctor``) only sees the records tied to
their own work: the appointments booked with them, the encounters they own, and
the patients / labs / check-ins / invoices that flow from those encounters.

Fixes the bug where a newly onboarded doctor's dashboard showed the entire
seeded hospital instead of their own (empty) workspace.
"""
from sqlalchemy import select

from models import Encounter

# Roles whose console *list* views are narrowed to the records they own.
SCOPED_ROLES = ("doctor",)


def scoped_to_user(user) -> bool:
    """True when ``user``'s list queries should be narrowed to their own records."""
    return user is not None and user.role in SCOPED_ROLES


def owned_encounter_ids(user):
    """Sub-query of the encounter ids owned by a doctor (``doctor_id == user.id``)."""
    return select(Encounter.id).where(Encounter.doctor_id == user.id)


def assigned_patient_ids(user):
    """Sub-query of patient ids assigned to a doctor through their encounters."""
    return select(Encounter.patient_id).where(Encounter.doctor_id == user.id)