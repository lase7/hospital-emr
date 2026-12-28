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

It also seeds the community side of the portal: support lounges and posts, the
Stage 3 mood check-in history, three **live healing circles** with their
memberships and starter conversations, and one Stage 5 **peer block** (the
portal patient has blocked a peer) so the messaging inbox is fully populated.

The onboarding pipeline is seeded too: every demo staff account (doctors, nurse,
pharmacist, lab tech, storekeeper) carries a verified HR/credential profile, and
two self-registered staff applications (`grace.okafor@hospital.local`,
`tom.alvarez@hospital.local`) sit **awaiting approval** so the admin review queue
at `/onboarding` has real content on the first run.

## Self-service onboarding (staff & patient registration)

Two public sign-up flows feed one admin review pipeline
(`routers/onboarding.py`): staff apply for an account (pending approval) while
patients self-register for portal access (auto-approved).

| Method | Path | Roles | Purpose |
| ------ | ---- | ----- | ------- |
| `POST` | `/onboarding/staff` | public | Apply for a staff account — creates the `role` user + `StaffProfile` with `account_status="pending_approval"` |
| `POST` | `/onboarding/patient` | public | Self-register a patient — creates a `role="patient"` login linked to a fresh `Patient` chart (MRN auto-allocated), auto-approved |
| `GET`  | `/onboarding/me` | any authenticated | The caller's account status (+ their linked patient) |
| `GET`  | `/onboarding/requests` | super_admin, admin | The staff review queue (`?status=pending_approval\|active\|suspended`, defaults to pending) |
| `POST` | `/onboarding/requests/{user_id}/approve` | super_admin, admin | Activate the account and stamp the verifying admin (`verified_by` / `verified_at`) |
| `POST` | `/onboarding/requests/{user_id}/reject` | super_admin, admin | Suspend the application (`account_status="suspended"`, `is_active=False`) |

* **No privilege escalation.** The public staff form only accepts the
  non-privileged clinical/ops roles (`doctor`, `nurse`, `pharmacist`, `lab_tech`,
  `storekeeper`); `super_admin` / `admin` (and `patient`, which has its own form)
  are rejected with `422`. Admin accounts are only ever created by admins.
* **Pending staff cannot sign in.** Login returns `403`, and any issued token
  resolves to `403`, until an admin approves — the account lifecycle is enforced
  in `auth.get_current_user`, not merely in the UI.
* **Audited.** Self-registration and both decisions are written to the audit
  trail (`SELF_REGISTER_STAFF`, `APPROVE_STAFF_ACCOUNT`, `REJECT_STAFF_ACCOUNT`).

### Onboarding status emails (`email_service.py`)

Applicants are kept informed automatically via FastAPI `BackgroundTasks`, so the
email is sent *after* the API response and can never slow down or break a
request. Two messages are sent through [Resend](https://resend.com):

* **On application** — a warm acknowledgement confirming the application is
  under review (typically **24–48 hours**).
* **On approval** — a welcome email naming the assigned role with a teal
  **"Sign in to MGJ Hospital"** button linking to `{FRONTEND_URL}/login`.

| Variable | Required | Description |
| -------- | -------- | ----------- |
| `RESEND_API_KEY` | No | Resend API key. When unset the service logs the email (subject + recipient) to the console instead of sending — so local dev and tests keep working |
| `EMAIL_FROM` | No | Verified sender (default `MGJ Hospital <onboarding@resend.dev>`) |
| `FRONTEND_URL` | No | Base URL for the sign-in link (default `https://hospital-emr-253v.vercel.app`) |

Email failures are caught and logged as warnings, never raised.

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

## Security & hardening

The API applies a defensive perimeter by default; the only switch is `ENV`.

* **Fail-closed signing key.** In production (`ENV=production`) the process
  refuses to start unless `SECRET_KEY` is set to a strong value (>= 32 chars and
  not a well-known placeholder). In development it falls back to a documented
  dev-only default so local runs and the test suite keep working.
* **Short-lived tokens.** Access tokens are capped at **8 hours**
  (`MAX_ACCESS_TOKEN_EXPIRE_MINUTES`); a larger `EMR_TOKEN_EXPIRE_MINUTES` is
  clamped down rather than honoured.
* **Single-use password resets.** Reset links carry a `pwfp` fingerprint of the
  user's current password hash, so a link stops working the moment the password
  changes (a replay returns `400`). Reset passwords must be >= 10 characters.
* **Rate limiting.** `slowapi` throttles the public auth surface per client IP
  (Render/Cloudflare-aware): `10/min` on `/auth/login`, `5/min` on
  `/auth/register`, `/auth/forgot-password` and `/auth/reset-password`. A
  throttled request gets `429` with a `Retry-After` header. `/health` and the
  Flutterwave webhook are exempt.
* **Failed logins are audited** (`LOGIN_FAILED`) with the attempted email and
  source IP — never the password.
* **Security headers** (`X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, `Permissions-Policy`, and `Strict-Transport-Security` in
  production) are added to every response.
* **Docs are disabled in production** (`/docs`, `/redoc`, `/openapi.json`).
* **CORS** is an explicit allow-list built from `FRONTEND_URL` /
  `ALLOWED_ORIGINS` (legacy `CORS_ORIGINS` still works); the Vite dev origin is
  only allowed outside production and `*` is never used.
* **Unhandled errors** are logged server-side with their traceback and returned
  as an opaque `{"detail": "Internal server error"}`.
* **`/health`** answers both `GET` and `HEAD` (for Render / UptimeRobot).

| Variable | Required | Description |
| -------- | -------- | ----------- |
| `SECRET_KEY` | Yes in production | JWT signing key (>= 32 chars). Legacy alias `EMR_SECRET_KEY` |
| `ENV` | No | `production` enables the fail-closed posture (docs off, HSTS, strict CORS) |
| `FRONTEND_URL` | No | Primary allowed browser origin |
| `ALLOWED_ORIGINS` | No | Extra comma-separated allowed origins (`CORS_ORIGINS` also accepted) |
| `EMR_TOKEN_EXPIRE_MINUTES` | No | Access-token lifetime (default 120, clamped to 480) |
| `EMR_PASSWORD_RESET_EXPIRE_MINUTES` | No | Reset-link lifetime (default 15) |

## Billing & Flutterwave payments (Phase 4)

Patients can view their invoices and settle outstanding balances through
Flutterwave *Standard* checkout. Relevant endpoints:

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `GET`  | `/portal/invoices` | List the signed-in patient's own invoices |
| `POST` | `/portal/invoices/{id}/pay` | Start a checkout, returns `checkout_url` + `tx_ref` |
| `GET`  | `/portal/payments/{tx_ref}` | Poll a payment's status (settles on success) |
| `POST` | `/payments/flutterwave/webhook` | Gateway callback (v3 + v4 signature, amount & currency, idempotent) |
| `POST` | `/webhooks/flutterwave` | Alias of the webhook above |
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
| `FLW_SECRET_HASH` | Yes in production | Shared secret used to verify webhook signatures (v4 `flutterwave-signature` + v3 `verif-hash`). The legacy `FLW_WEBHOOK_HASH` name also works |
| `ENV` | No | Set to `production` to reject unsigned webhooks when no secret hash is configured |
| `FLW_BASE_URL` | No | API base (default `https://api.flutterwave.com/v3`) |
| `FLW_BACKEND_URL` | No | Public base URL of this API (for the mock link) |
| `FLW_REDIRECT_URL` | No | Where the browser returns after payment |

**Mock mode.** If `FLW_SECRET_KEY` is not set, `/portal/invoices/{id}/pay`
returns a `checkout_url` pointing at the local
`/payments/mock-checkout/{tx_ref}` endpoint, which simulates a successful
payment and redirects back to the portal. This lets the entire flow run in
local development and tests without real credentials.

**Webhook security.** The raw request body is read *before* JSON parsing so the
signature is computed over the exact bytes Flutterwave signed. With
`FLW_SECRET_HASH` configured, the v4 `flutterwave-signature` header
(`base64(HMAC-SHA256(secret, raw_body))`) is checked first, then the v3
`verif-hash` header, both with `hmac.compare_digest`; a request matching neither
is rejected with `401`. Without a hash, unsigned webhooks are logged and accepted
only when `ENV != "production"` (they are always rejected in production).
Incoming amounts and currencies are validated against the recorded payment
before settling, settlement is **idempotent** (an already-paid invoice is acked
with `200` and never double-processed) and every settlement writes an
`INVOICE_PAID` audit entry with `actor_name="Flutterwave Webhook"`.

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

## Live Healing Circles (Patient Community Platform, Stage 4)

Themed, real-time peer-support rooms (`routers/circles.py`). A patient browses
the rooms, joins the ones they want, and then talks with everyone else in the
room live — messages, presence ("who is here now") and typing indicators all
arrive over a single WebSocket.

| Method | Path | Roles | Purpose |
| ------ | ---- | ----- | ------- |
| `GET`    | `/portal/circles` | patient | List the circles with member / message counts, live `online_count`, `is_member` and a last-message preview |
| `GET`    | `/portal/circles/{id}` | patient | A single circle's metadata |
| `POST`   | `/portal/circles/{id}/join` | patient | Join a circle (idempotent; opt-in required) |
| `DELETE` | `/portal/circles/{id}/join` | patient | Leave a circle (idempotent) |
| `GET`    | `/portal/circles/{id}/messages` | patient (member) | Read the room history, oldest first (`?limit=1..500`) |
| `POST`   | `/portal/circles/{id}/messages` | patient (member) | Post a message; broadcast to every member connected over a socket |
| `WS`     | `/portal/circles/{id}/ws?token=…` | patient (member) | The live room |

### Access rules

Every circle route is patient-only and the access contract is enforced in the
router, not just the UI:

* **Opt-in is required to join.** A patient must have an opted-in
  `CommunityProfile` (a display handle + accepted guidelines) to join a circle;
  the circle *list* stays browsable so someone can see what is on offer.
* **Membership is required to read or post.** A non-member gets `403`, an
  unknown or inactive circle gets `404`. Leaving revokes access immediately.
* **Only a handle is ever exposed.** No response carries a real name, email,
  MRN or internal `patient_id` — only `author_handle` / `author_avatar_color`.

### The live room (WebSocket)

The bearer token travels as a `token` query parameter, because browsers cannot
set an `Authorization` header on a WebSocket. Authentication and authorisation
happen **before** the socket is accepted; a rejected connection therefore fails
the handshake (the ASGI server reports it as an HTTP 403, which the browser
surfaces as close code `1006`).

Server → client events (see `schemas.CircleSocketEvent`):

| `type` | Payload | Meaning |
| ------ | ------- | ------- |
| `ready` | `handle`, `avatar_color`, `online_count` | Sent once, right after the socket is accepted |
| `presence` | `online_count` | A member joined or left the room |
| `message` | `message` (a `CircleMessageOut`) | A new message was posted to the room |
| `typing` | `handle`, `avatar_color` | Another member is composing a message |

Client → server frames are `{"type": "message", "body": "…"}` and
`{"type": "typing"}`. Malformed JSON and blank bodies are ignored rather than
closing the socket.

Presence is tracked by an in-process hub (`CircleHub`) holding one outbox queue
per connection. Because all socket handling runs on the single uvicorn event
loop, hub mutations are atomic and no lock is required. **This means presence is
per-process**: running multiple uvicorn workers would report partial counts, and
a multi-worker deployment should swap the hub for Redis pub/sub.

Posting over REST (`POST /portal/circles/{id}/messages`) fans the message out to
every connected socket too, so the two transports always agree. The React client
prefers the socket and falls back to REST when it is offline.

## Safe, Real-Time Patient Messaging (Patient Community Platform, Stage 5)

Stage 5 turns the messaging inbox into a genuinely *safe* place: private,
live-updating conversations plus a peer-block safety net (`routers/messaging.py`).

| Method   | Path | Roles | Purpose |
| -------- | ---- | ----- | ------- |
| `GET`    | `/portal/messages/blocks` | patient | List the peers the caller has blocked |
| `POST`   | `/portal/messages/blocks` | patient | Block a peer by `handle` (+ optional `reason`); idempotent |
| `DELETE` | `/portal/messages/blocks/{handle}` | patient | Lift a block (idempotent) |
| `WS`     | `/ws/messages?token=…` | patient, super_admin, doctor, nurse, admin | The live inbox for **all** of the caller's conversations |

### Peer blocking

A block is **mutual while it stands** and is enforced in the data layer, not just
the UI. Two shared helpers (`_conversation_peer_blocked` / `_ensure_messaging_allowed`)
gate every path that can carry a message, so the block holds identically over
REST and the socket:

* The blocked peer disappears from the other's `/portal/messages/community`
  contact picker (and vice-versa).
* **Neither** side can start a *new* peer-buddy chat (`403`).
* **Neither** side can post into an *existing* peer-buddy thread (`403`) —
  though both may still **read** the history they already have (`200`).
* Care-team threads are never affected: patients can always reach their
  clinicians.
* Blocks are pseudonymous — no real name, email, MRN or `patient_id` is exposed.

### The live inbox (WebSocket)

One socket serves **every** conversation the signed-in user belongs to, so both
the patient portal and the staff desk keep a single connection open for the page.
Authentication/authorisation happen before the socket is accepted (bearer token
as a `token` query parameter; role-checked). An invalid/expired token, a
non-messaging role or a patient with no linked chart is closed with `1008`
(Policy Violation) **without** being accepted.

Server → client events (see `schemas.MessageSocketEvent`):

| `type` | Payload | Meaning |
| ------ | ------- | ------- |
| `ready` | `conversation_ids` | Sent once, right after the socket is accepted |
| `new_message` | `thread_id`, `conversation_id`, `message` (a `MessageOut`) | A new message in any of the caller's conversations (one copy per viewer, so `is_mine` is correct) |
| `messages_read` | `thread_id`, `conversation_id` | A thread the caller takes part in was marked read (also fires in the sender's other tabs) |
| `typing` | `conversation_id`, `sender_handle` / `sender_name`, `sender_avatar_color` | The counterpart is composing |

Client → server frames are `{"type": "message", "conversation_id": …, "body": "…"}`
and `{"type": "typing", "conversation_id": …}`. A raw `ping` text frame is
answered with a raw `pong` (keeps idle proxies from dropping the socket).
Malformed JSON, blank bodies and frames for conversations the caller is not part
of are ignored rather than closing the socket.

Delivery is fanned out by the in-process `ConnectionManager`
(`ws_manager.py`), which holds one outbox queue per connection. A `new_message`
event goes to every participant with the per-recipient `is_mine` flag computed at
serialisation time (the sender also gets a `messages_read` for the thread); a
`typing` frame goes to the counterpart only.
Like the circle hub this is **per-process**: a multi-worker deployment should swap it for Redis pub/sub. Sending over REST
(`POST /portal/messages/conversations/{id}/messages`) or the socket fans the
message out to every connected participant, so both transports always agree —
and the React client de-duplicates by message id in case it sees both.

## Nurse Workspace (Stage 6)

Two ward-facing additions in `routers/emar.py` and `routers/nursing.py`: the
**eMAR** (electronic Medication Administration Record) and **SBAR shift
handovers** with an acuity-sorted **Nursing Ward Board**. Both are clinical-only
(`super_admin`, `admin`, `doctor`, `nurse`); any other role gets a `403`.

### eMAR — medication administration (`routers/emar.py`)

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `GET`  | `/patients/{id}/emar` | Active prescriptions (open encounters only) with their dose history, newest first |
| `POST` | `/patients/{id}/emar` | Record one dose event (`prescription_id`, `status`, `dose_given`, `notes`) |

`status` is one of `given`, `refused`, `held`, `missed`. The write path is
defensive by design:

* The prescription must belong to the patient (`400`) and sit on an **open**
  encounter (`400`); an unknown prescription or patient is a `404`.
* A `refused` or `held` dose **must** carry a reason in `notes` (`400`
  otherwise) — a withheld dose always has to explain itself.
* Every successful write is recorded in the audit trail as
  `LOG_EMAR_ADMINISTRATION`.

### SBAR handovers + Ward Board (`routers/nursing.py`)

| Method  | Path | Purpose |
| ------- | ---- | ------- |
| `GET`   | `/nursing/ward-board` | Admitted patients (open encounters) ranked by NEWS2 acuity, most acute first |
| `GET`   | `/nursing/handovers` | SBAR handovers (`?patient_id=`, `?unacknowledged_only=`) |
| `POST`  | `/nursing/handovers` | Write an SBAR handover (`patient_id`, `shift`, `situation`, `background`, `assessment`, `recommendation`) |
| `PATCH` | `/nursing/handovers/{id}/acknowledge` | Incoming nurse signs off a handover (idempotent) |

Each ward-board row bundles the head-to-toe picture a ward nurse needs at a
glance: acuity (`news2_score` / `news2_risk` / `escalation`), allergies,
`active_medication_count`, `last_medication_administered_at` and
`has_unacknowledged_handover`. A handover stays "pending" (and keeps flagging
its patient on the board) until acknowledged.



