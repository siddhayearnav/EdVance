# Development progress

_Last updated: 23 Dec 2026_

## Status

The MVP is functionally complete: all three portals, the 7-stage QC engine, eligibility engine, workflow, analytics, admin configuration, Docker setup and documentation are implemented and committed on `main`.

## Completed features

**Backend (FastAPI, `backend/app`)**
- Auth: student registration, login/logout with httpOnly cookie sessions and server-side revocation, change password, bcrypt hashing. Failed sign-ins are throttled per email and per IP address.
- RBAC with object-level checks (students: own data only; managers: write only assigned applications; admins: read all, configure system; decision authority flag for sanctions).
- Applications: create (max 3 open), 7-section update, completeness validation before submit, submit, withdraw, status history, workflow state machine.
- Documents: validated upload, immutable versions, replace, delete, authorised streaming preview/download (audited), reprocess.
- Quality check: Celery or inline execution, report history, discrepancy resolution (confirm/override with reason), anomaly flag review, complete-review gate, broker-failure fallback to REVIEW.
- Manager verification: confirm / correct / add field, verify / reject document, confirm type, flag discrepancy, request replacement or additional documents, verification history.
- Eligibility: 20 metrics, 11 operators, configurable rules with `when` conditions, advisory outcome, recommended amount.
- Decisions: sanction (amount, rate, tenure, conditions) / reject, only by authorised managers and only after eligibility.
- Payouts and repayment: schedule payouts, mark them paid or cancelled (records only, no money moves; the student is notified), and an estimated monthly repayment plan calculated from the approved amount, rate and tenure.
- Admin: users, managers, assignments and reassignment, loan products, checklist requirements, rules and QC tolerances, institutions and courses, audit logs, system health.
- Analytics from live data: volumes, statuses, QC outcomes, processing time, manual review rate, trend, common errors, document types, OCR field accuracy.
- Notifications and audit log throughout. Student updates are also emailed (console or SMTP).
- "Forgot password" for students with single-use emailed links.

**QC engine (`backend/ai_engine`)**: ingestion validation, classification, OCR (Tesseract + OpenCV preprocessing; PaddleOCR adapter), per-type field extraction with evidence, completeness, cross-document validation with fuzzy matching, anomaly screening, decision logic with PASS safeguards (code path + DB constraint).

**Frontend (Next.js 16, `frontend`)**
- Student: overview, applications list, new application, 7-step form, document checklist/upload/replace, live status tracking with QC feedback, loan payouts and repayment plan, notifications, profile.
- Loan manager: overview, all applications, review queue, verification, QC reports, eligibility, decisions, analytics, application detail (overview / documents / QC / eligibility / decision / history), document verification page (preview left, extracted fields with confidence right).
- Admin: overview, applications (read-only list, detail and document view), users, loan managers, assignments, document checklist, validation rules (eligibility + QC tolerances), loan products and institutions, analytics, audit logs, system monitoring, notifications.

**Ops and docs**: Dockerfiles (API/worker with Tesseract, standalone Next.js), `docker-compose.yml` (db, redis, migrate+seed, api, scalable worker, web), `.env.example`, README, docs (setup, architecture, API, OCR workers), synthetic sample documents and a demo loader that drives the real API.

## Key files

| Path | Purpose |
|---|---|
| `backend/ai_engine/pipeline.py` | QC orchestration and decision rules |
| `backend/app/quality_check/service.py` | QC persistence, status transitions, notifications |
| `backend/app/managers/router.py` | Manual verification and decisions |
| `backend/app/eligibility/engine.py` | Eligibility metrics and rules |
| `backend/migrations/versions/427d61b66614_initial_schema.py` | Schema |
| `backend/app/seed.py` | Reference data and demo staff |
| `backend/scripts/seed_demo.py` | Demo applications through the real API |
| `frontend/app/manager/applications/[id]/documents/[docId]/page.tsx` | Document verification UI |
| `frontend/components/manager/qc-report-panel.tsx` | QC report UI |

## Tests performed

- **Backend pytest: 116 passed** against PostgreSQL 16 with real Tesseract 5.3.4 and inline QC. Covers each AI stage on synthetic documents (classification of all 11 samples, extraction values, invalid file rejection, name matching, tolerances), auth and permissions isolation, clean application → PASS → eligibility → decision (including a manager without decision authority being refused), discrepant → REVIEW → resolve → request documents → replace → re-run, missing document → INCOMPLETE → resubmit → QC_CLEARED, simulated OCR outage → REVIEW with `pipeline_complete=false`, analytics and system health.
- **Frontend**: `tsc --noEmit` clean; `next build` succeeds (33 routes).
- **End to end on a live stack** (uvicorn + Celery worker + Redis + PostgreSQL + `next start`): `scripts/seed_demo.py` through the Next.js proxy produced PASS, REVIEW and INCOMPLETE for the three scenarios via the Celery worker (about 3 s per QC run). Headless Chrome (Playwright) logged in as student, manager and admin and loaded about 20 pages across the three portals (dashboards, QC report, verification page, every admin page) with no page errors; an admin reassigned an application through the UI, and a manager corrected a date of birth on the verification page, which recorded previous value, corrected value, reviewer and reason in the history.
- Unauthenticated document preview returns 401; previews are served with `no-store` and a restrictive CSP.

## Known issues and limitations

- The Docker stack has been run on a Windows laptop (13 Dec 2026): all five containers were healthy and sign-in worked as admin, manager and student. Package downloads timed out during that build, so the backend image reused packages from earlier images. A build from scratch has not been repeated since.
- PaddleOCR and S3 adapters are implemented but untested.
- Classification and extraction are rule-based and tuned on synthetic documents. Phone photos, Hindi and bilingual layouts are now covered by simulated samples (`python -m scripts.ocr_benchmark`), but accuracy on real paper is still unmeasured, and other regional languages and handwriting are not supported.
- No external verification (credit bureau, DigiLocker, NSDL PAN, university APIs) by design; credit score is entered manually only with recorded consent.
- Sign-in throttling is temporary (5 failures per email or 20 per IP address in 15 minutes by default). There is no permanent account lockout.
- Email goes to students only and has not been tested with a real provider. No SMS.
- No frontend unit/E2E test suite committed (the Playwright run above was ad hoc).
- Next.js rewrites read `BACKEND_URL` at build time; rebuild the frontend image when the API address changes.

## Next tasks

1. Build the Docker images from scratch on a clean machine and load the demo data.
2. Add CSRF tokens if the cookie policy is relaxed from SameSite=Lax.
3. Commit a Playwright E2E suite based on the ad hoc run (student submit → manager verify → decision).
4. Evaluate OCR and extraction on a representative anonymised document set; add more layouts and regional languages.

## Continuing development

```bash
git clone https://github.com/siddhayearnav/EdVance.git && cd EdVance
cp .env.example .env   # set SECRET_KEY etc.
# native: follow docs/SETUP.md   |   docker: docker compose up --build
cd backend && pytest -q                     # must stay green
cd frontend && npx tsc --noEmit && npm run build
```

Conventions: business rules live in the backend; the AI engine stays free of web/DB imports; every reviewer or admin action writes an audit entry and requires a reason where it changes data; nothing in the QC path may produce PASS when a stage failed.
