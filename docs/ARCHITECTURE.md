# Architecture

EDVANCE is a **modular monolith** (one FastAPI codebase, one PostgreSQL database) with **horizontally scalable AI workers** (Celery processes running the same codebase, consuming the `qc` queue).

```
Browser ──► Next.js (3000) ──/api/* proxy──► FastAPI API (8000) ──► PostgreSQL
                                                │       │
                                                │       └─► Private document storage (local dir or S3)
                                                ▼
                                        Redis (qc queue) ──► Celery OCR/QC workers ──► PostgreSQL + storage
```

## Backend modules (`backend/app`)

| Module | Responsibility |
|---|---|
| `core` | settings, DB session, password hashing and session tokens, auth dependencies and object-level access, error model, storage abstraction |
| `auth` | register (students), login, logout (server-side revocation), me, change password, emailed single-use password reset links for students |
| `students` | profile, catalog (products, institutions, document types, checklist) |
| `applications` | create, multi-section update, submit, withdraw, status history; workflow state machine |
| `documents` | upload (validated), list, detail, authorised preview/download streaming, replace (new immutable version), delete, reprocess |
| `quality_check` | enqueue/run QC, persist reports, results and flags, manager resolution of findings, complete review |
| `managers` | assignment, field confirm/correct/add, document verify/reject/type, request replacement or documents, decisions, disbursements |
| `eligibility` | rules engine, metrics, assessment runs |
| `admin` | users, managers, assignments, products, checklist, rules, institutions/courses, audit logs, system health |
| `analytics` | aggregates computed from live data |
| `mail` | email outbox: queued in the same transaction as the change, delivered with retries by a background thread in the API |
| `notifications`, `audit` | in-app notifications (students are also emailed); append-only audit log writer |

## QC engine (`backend/ai_engine`)

Pure-Python package with no web or DB dependencies; `pipeline.py` orchestrates it and `app/quality_check/service.py` adapts it to the database.

| Stage | Module | What it does |
|---|---|---|
| 1. Ingestion | `ingestion/validator.py` | Extension allow-list, size limit, magic-byte sniffing, extension/content mismatch, full parse with PyMuPDF/Pillow (corruption), encrypted PDFs, metadata (producer, creator, dates, incremental updates), SHA-256 |
| 2. Classification | `classification/classifier.py` | Weighted keyword/regex features per document type; confidence from strength and margin over the runner-up; `unknown` below threshold. The student's declared type is never trusted blindly. |
| 3. OCR + extraction | `ocr/`, `extraction/` | PDF text layer when present, otherwise rasterise; OpenCV preprocessing (grayscale, upscale, denoise, deskew, adaptive threshold); Tesseract (PaddleOCR adapter optional); retry on failure. Per-type extractors return value, normalised value, confidence, page and evidence. Missing fields are reported as `not_found`; values are never invented. |
| 4. Completeness | `completeness/checker.py` | Configurable checklist (mandatory / optional / conditional with a small condition language), min count, required fields, expiry, max age, duplicates, unreadable or unclassified files, declared vs detected type |
| 5. Cross-document validation | `cross_validation/validator.py` | Name, DOB, father's name, PAN, Aadhaar last 4, institution, course, duration, admission status, marks and percentage, income and income holder, fees and requested amount. Fuzzy matching with configurable tolerances (admin-editable `qc_tolerances` rule). |
| 6. Anomaly screening | `anomaly_detection/screening.py` | Editing-software metadata, modified after creation, multiple revisions, missing pages, future dates, unusual formatting, poor image quality, duplicate files within and across applications. These are indicators for a human, not fraud verdicts. |
| 7. QC decision | `pipeline.decide_status` | See below |

### QC decision rules

1. Any stage or document failed to process → **REVIEW** (pipeline incomplete).
2. Any blocking completeness finding (missing mandatory document, unreadable file) → **INCOMPLETE**.
3. Any finding requiring review, any anomaly flag, overall confidence < 0.60, no configured requirements, or no documents → **REVIEW**.
4. Otherwise, and only if every applicable mandatory requirement is satisfied → **PASS**.

Guarantees: exceptions in any stage are caught and turn into REVIEW; a broker failure on enqueue records a REVIEW report; the `quality_check_reports` table has `CHECK (status <> 'PASS' OR pipeline_complete)`. A PASS moves the application to `QC_CLEARED`, which is not an approval.

Manager overrides never overwrite source data: corrected fields keep `original_value`, and every action writes a `document_verification_results` row (previous value, corrected value, reviewer, timestamp, reason) plus an audit log entry. Re-running QC never overwrites confirmed or corrected fields.

## Eligibility engine

Rules live in `validation_rules` (scope `eligibility`) as `{metric, operator, value, when?}`. 20 metrics are computed from the application, preferring verified document values over declared form values (academic percentage, co-applicant income, FOIR with estimated EMI, cost coverage, collateral coverage, product limits, age, institution recognition, admission status, credit score when consented, ...). Each rule yields pass / fail / unresolved (data missing) / not applicable. The summary is MEETS_CRITERIA, DOES_NOT_MEET or UNRESOLVED with a recommended amount. It is advisory: only a manager with `can_record_decisions` can record SANCTIONED or REJECTED.

## Application workflow

```
DRAFT → SUBMITTED → PROCESSING → QC_CLEARED → ELIGIBILITY_ASSESSED → SANCTIONED
                          │            ▲                 │
                          ├→ MANUAL_REVIEW ──────────────┤→ REJECTED
                          └→ INCOMPLETE → (student fixes) → SUBMITTED
DRAFT / INCOMPLETE → WITHDRAWN
```

Transitions are enforced in `applications/workflow.py` and recorded in `application_status_history`. Students can edit only in DRAFT and INCOMPLETE. New submissions are auto-assigned to the least-loaded available manager with free capacity.

## Data model (30 tables, UUID primary keys)

Identity: `roles`, `users`, `user_sessions`, `students`, `loan_managers`.
Catalog/config: `institutions`, `courses`, `loan_products`, `loan_requirements`, `validation_rules`.
Application: `applications` (with applicant snapshot), `co_applicants`, `academic_records`, `financial_details`.
Documents: `documents`, `document_versions` (immutable; sha256, metadata, OCR text, classification), `extracted_document_data`, `document_verification_results`.
QC and eligibility: `quality_check_reports`, `validation_results`, `risk_flags`, `eligibility_assessments`.
Workflow: `application_assignments` (partial unique index: one active per application), `application_status_history`, `notifications`, `email_outbox`, `audit_logs`, `loan_sanctions`, `disbursements`.

## Security model

- **Authentication**: bcrypt (cost 12) password hashes; HS256 session JWT in an httpOnly, SameSite=Lax cookie; each token maps to a `user_sessions` row so logout, password reset and deactivation revoke it immediately.
- **Authorisation**: role checks plus object-level checks in `core/deps.load_application_for_user`: students see only their own applications (others return 404); managers can read submitted applications but write only those actively assigned to them; admins can read everything but cannot edit application content; only managers with decision authority can record decisions.
- **Documents**: stored outside any web root under random keys with 0600 permissions (or a private S3 bucket), Fernet encryption at rest (required in production), streamed only through authorised endpoints with `Cache-Control: private, no-store`, `nosniff` and a sandboxing CSP; every view is audited. No public URLs.
- **Uploads**: allow-listed types, size limit, magic-byte check, full parse; rejected files never reach storage.
- **Secrets**: only from environment; the app refuses to start without `SECRET_KEY`. Seed passwords come from env or are generated and printed once.
- **Audit**: logins, document views, uploads, verification actions, QC runs, resolutions, eligibility runs, decisions and all admin changes go to `audit_logs`.
- **Headers**: API adds `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`; Next.js adds the same for pages.

## Frontend (`frontend`)

Next.js 16 App Router, React 19, TypeScript, Tailwind 4, Radix primitives styled in the shadcn/ui pattern, Lucide icons, Recharts. Client components fetch through `lib/api.ts` (same-origin `/api`, cookie auth). `components/layout/app-shell.tsx` provides role-based navigation and redirects users away from portals they cannot access; the API enforces the same rules server-side.
