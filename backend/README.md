# Hospital EMR — Backend (Phase 4)

FastAPI + SQLAlchemy + SQLite API for the Hospital EMR.

## Run locally

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

The API is served at `http://localhost:8000` (interactive docs at `/docs`).
CORS is pre-configured for the Vite dev server at `http://localhost:5173`.

## Seed demo data

```powershell
cd backend
.\.venv\Scripts\python.exe seed.py --force   # drop, recreate schema and reseed
```

This creates one login per role (all with password `password123`), six patients,
encounters, vitals, prescriptions, lab orders, appointments and a mix of paid /
unpaid invoices. The patient login `patient@hospital.local` is linked to its own
chart so the patient portal (including Billing) has data to display.

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

## Billing & Flutterwave payments (Phase 4)

Patients can view their invoices and settle outstanding balances through
Flutterwave *Standard* checkout. Relevant endpoints:

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `GET`  | `/portal/invoices` | List the signed-in patient's own invoices |
| `POST` | `/portal/invoices/{id}/pay` | Start a checkout, returns `checkout_url` + `tx_ref` |
| `GET`  | `/portal/payments/{tx_ref}` | Poll a payment's status (settles on success) |
| `POST` | `/payments/flutterwave/webhook` | Gateway callback (verifies `verif-hash`, amount & currency) |
| `GET`  | `/payments/mock-checkout/{tx_ref}` | Local-only simulated checkout (disabled when live) |

All patient-facing endpoints are strictly self-scoped: a patient can only ever
see and pay their **own** invoices.

### Staff billing desk (`routers/invoices.py`)

Staff (super_admin, doctor, nurse, pharmacist) raise invoices for any patient;
both views read the same `invoices` table, so a charge raised here appears in
that patient's portal immediately, ready to be paid via Flutterwave.

| Method  | Path | Roles | Purpose |
| ------- | ---- | ----- | ------- |
| `POST`  | `/invoices` | super_admin, doctor, nurse, pharmacist | Raise a new **unpaid** invoice (`patient_id`, `description`, `amount`, `currency="NGN"`) |
| `GET`   | `/invoices` | super_admin, doctor, nurse, pharmacist | List hospital invoices (`?patient_id=`, `?status=unpaid\|paid`) |
| `PATCH` | `/invoices/{id}/mark-paid` | super_admin (admin) | Record a cash/offline payment; 409 if already paid |

The `mark-paid` route is deliberately narrower than the rest: settling an
invoice by hand is an admin privilege, while any billing role may raise charges.

### Configuration

Environment variables are read from the process environment (see
`billing.py`). Export them before starting uvicorn.

| Variable | Required | Description |
| -------- | -------- | ----------- |
| `FLW_SECRET_KEY` | For live payments | Flutterwave secret key (`FLWSECK-...`) |
| `FLW_PUBLIC_KEY` | No | Public key (`FLWPUBK-...`), for inline checkout |
| `FLW_WEBHOOK_HASH` | Yes in production | Secret hash used to verify webhook `verif-hash` |
| `FLW_BASE_URL` | No | API base (default `https://api.flutterwave.com/v3`) |
| `FLW_BACKEND_URL` | No | Public base URL of this API (for the mock link) |
| `FLW_REDIRECT_URL` | No | Where the browser returns after payment |

**Mock mode.** If `FLW_SECRET_KEY` is not set, `/portal/invoices/{id}/pay`
returns a `checkout_url` pointing at the local
`/payments/mock-checkout/{tx_ref}` endpoint, which simulates a successful
payment and redirects back to the portal. This lets the entire flow run in
local development and tests without real credentials.

**Webhook security.** When `FLW_WEBHOOK_HASH` is configured the `verif-hash`
header must match (constant-time comparison). Without a hash, unsigned webhooks
are only accepted when no secret key is configured (pure dev mode); if a secret
key *is* present they are rejected. Incoming amounts and currencies are always
validated against the recorded payment before settling an invoice.

## Daily Mood & Spirit Check-In (Patient Community Platform, Stage 3)

A private daily check-in that lets a patient log how their spirit feels, with a
compassionate, scripture-backed follow-up when they are struggling.

| Method  | Path | Roles | Purpose |
| ------- | ---- | ----- | ------- |
| `GET`   | `/portal/check-ins` | patient | History (newest first) plus `checked_in_today` and the current `streak` |
| `POST`  | `/portal/check-ins` | patient | Log a mood (`peaceful\|hopeful\|tired\|lonely\|overwhelmed`) + optional note |
| `PATCH` | `/portal/check-ins/{id}/share` | patient | 1-click **Notify Care Team / Chaplain** escalation |
| `GET`   | `/check-ins/alerts` | super_admin, doctor, nurse | Shared, **unacknowledged** check-ins for the triage rail |
| `PATCH` | `/check-ins/{id}/acknowledge` | super_admin, doctor, nurse | Clear an alert from the triage rail |

Flagged moods (`tired`, `lonely`, `overwhelmed`) return a `support_response`
bundling an empathetic message, a matched scripture and a suggested support
lounge, so the portal can offer comfort and 1-click escalation.

The staff triage rail's **Message Patient** shortcut opens (or reuses) a
care-team thread via `POST /messages/conversations` (`{ "patient_id": … }`), so
a clinician can reach out straight from a mood alert. Patient-facing check-in
data is always self-scoped; the staff view carries the patient identity because
clinical roles legitimately need it to follow up.


