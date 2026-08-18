# Clinic Queue — Digital Token & Live Queue System

Multi-tenant FastAPI + PostgreSQL backend with two built-in web UIs (no
separate frontend deploy needed):

- **Staff app** (`/`) — login, live queue dashboard per doctor (Next / Skip /
  No-show), walk-in entry, doctor management, billing status.
- **Patient page** (`/book/{clinic-slug}`) — no app install, opens in any
  mobile browser: pick a doctor, enter name + mobile, get a token, watch the
  queue live. Also doubles as a **waiting-room TV display** at `/q/{doctor_id}`
  — just the live "now serving" number, nothing patient-specific.

Every clinic's data is scoped to its `clinic_id` — nothing leaks across
clinics. Sold per-clinic, one deployment serves many.

## Quick start (local)

```bash
cp _env.example .env    # fill in DATABASE_URL and JWT_SECRET
pip install -r requirements.txt --break-system-packages
uvicorn main:app --reload --port 8000
```

Open **http://localhost:8000** for the staff app. Sign up a clinic, add a
doctor, then open `http://localhost:8000/book/<your-clinic-slug>` (shown on
the Queue tab after login) to try the patient side.

No Postgres yet? Skip `DATABASE_URL` in `.env` and it falls back to a local
`dev.db` SQLite file — fine for development.

## Testing it end-to-end

```bash
python3 smoke_test.py
```

29 checks covering signup, doctor setup, walk-ins, online booking, the full
call-next/skip/no-show flow, public patient status, the live queue board,
the dashboard summary, and multi-tenant isolation between two clinics.

## Deploying it live

**Render (recommended, has a free tier):**
1. Push this folder to a GitHub repo.
2. In Render, "New +" → "Blueprint" → point it at your repo. `render.yaml`
   sets up the web service *and* a free Postgres database automatically, and
   generates `JWT_SECRET` for you.
3. First deploy takes ~2 minutes. Your clinic's app is then live at
   `https://<your-service-name>.onrender.com`.

Free tiers on Render sleep after inactivity — first request after idle can
take 20-30s. Fine for a demo, worth a paid tier once a real clinic depends on
it (patients waiting on a slow-loading queue page is a bad look).

## What's built (MVP)

- Multi-tenant `Clinic` → `User` (staff login), `Doctor`, `Token` models.
- JWT auth, trial/subscription gating (14-day trial, same pattern as our
  other product — data-mutating endpoints return 402 once it lapses, billing
  status endpoint always stays reachable).
- Sequential per-doctor-per-day token numbers, shared between online
  bookings and walk-ins (`app/services/queue.py`).
- `POST /queue/{doctor_id}/next` — completes whoever's being served, promotes
  the next WAITING token, fires WhatsApp notifications to patients who just
  crossed the "approaching" or "go now" threshold (`QUEUE_APPROACHING_THRESHOLD`
  / `QUEUE_NOW_THRESHOLD` env vars, default 3 / 1).
- `POST /queue/{doctor_id}/skip` and `POST /queue/token/{id}/no-show` for the
  messy real-world cases.
- Estimated wait = doctor's average consultation minutes × patients ahead —
  an estimate, not a guarantee, and it says so in the UI.
- Public, no-auth endpoints for booking and status polling — patients never
  need an account or the app installed.
- `GET /dashboard/summary` — today's totals across all doctors, for the
  Queue tab's link box and future admin views.

## API summary

| Endpoint | Purpose |
|---|---|
| `POST /auth/signup`, `POST /auth/login` | Clinic + staff auth, returns JWT |
| `GET/PATCH /auth/me` | Staff profile, incl. WhatsApp number for future staff alerts |
| `POST/GET/PATCH/DELETE /doctors` | Doctor management |
| `POST /queue/walkin` | Add a walk-in patient to a doctor's queue |
| `GET /queue/{doctor_id}` | Full queue state for the staff dashboard |
| `POST /queue/{doctor_id}/next` | Call next patient (fires notifications) |
| `POST /queue/{doctor_id}/skip` | Skip the current patient |
| `POST /queue/token/{id}/no-show` | Mark a waiting token no-show |
| `GET /public/clinic/{slug}/doctors` | Doctor list for the booking page |
| `POST /public/book` | Patient books a token (no auth) |
| `GET /public/status/{public_code}` | Patient's personal live status |
| `GET /public/queue/{doctor_id}` | Public live queue board (TV display) |
| `GET /dashboard/summary` | Today's totals across all doctors |
| `GET /billing/status` | Trial/subscription status (always reachable) |

## Not built yet

- Actual payment processor integration — billing status is tracked, not charged
- Appointment-slot booking (currently token/queue-based only, as scoped for the MVP)
- Multiple branches per clinic
- Receptionist/cashier role split (currently one `owner` role)
- Patient history across visits
- SMS fallback when a patient has no WhatsApp (Twilio SMS is a small addition
  to `app/services/notifications.py` if needed later)
