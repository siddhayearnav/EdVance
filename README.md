# EDVANCE

AI-assisted education loan management and document quality assurance.

Students apply for education loans and upload their documents. An automated **Quality Check (QC) engine** reads every document (OCR), works out what it is, extracts the key fields, checks the file set is complete, cross-checks values between documents and the application form, and screens for anomalies. Loan managers then verify the documents side by side with the extracted data, run a configurable **eligibility assessment**, and an authorised officer records the final lending decision.

> **Human in the loop by design.** A QC PASS only means the documents are complete and consistent. It is never a loan approval. An AI or pipeline failure always produces REVIEW, never PASS (also enforced by a database constraint). Eligibility results are advisory; only authorised bank personnel can sanction or reject a loan.

All people, institutions and numbers in the sample data are synthetic.

## What's in the box

| Area | Highlights |
|---|---|
| Student portal | Registration, 7-step application form, document checklist with upload/replace, live QC status tracking, notifications |
| Loan manager portal | Review queue, QC report with discrepancies and anomaly flags, **document verification UI** (original on the left, extracted fields with confidence on the right; confirm / correct / flag / request replacement, full audit history), eligibility runs, decision recording (sanction / reject / conditions), payouts (schedule, mark paid, cancel), analytics |
| Admin console | Users, loan managers (capacity, decision authority), assignments, document checklist, eligibility rules and QC tolerances, loan products and institutions, audit logs, system monitoring, analytics |
| QC engine (`backend/ai_engine`) | 7 stages: ingestion validation, classification, OCR + field extraction, completeness, cross-document validation, anomaly screening, QC decision (PASS / REVIEW / INCOMPLETE) |
| Platform | FastAPI + SQLAlchemy + PostgreSQL (30 tables, Alembic), Celery + Redis OCR workers, private document storage (local, S3 or Vercel Blob, encryption at rest, required in production), cookie sessions with server-side revocation, RBAC with object-level checks, audit log |

## Quick start (Docker)

```bash
cp .env.example .env          # set SECRET_KEY, POSTGRES_PASSWORD, SEED_* passwords
docker compose up --build     # db, redis, migrate (+seed), api, worker, web
```

Open http://localhost:3000. Staff accounts are `admin@edvance-demo.in`, `manager@edvance-demo.in` (can record decisions) and `officer@edvance-demo.in` (review only), with the passwords you set in `.env` (or the generated ones printed by the `migrate` container).

Load demo applications through the real pipeline:

```bash
docker compose exec api python scripts/seed_demo.py --base-url http://localhost:8000
```

This creates three synthetic applicants whose documents produce PASS, REVIEW and INCOMPLETE respectively.

## Not yet tested

- S3 document storage and the optional PaddleOCR engine are written but have not been tested. Local storage and Tesseract are the tested defaults.
- Email has not been tested with a real provider.
- Document reading has only been measured on synthetic samples, not real scans.

See [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) for all known limitations.

## Manual setup

See [docs/SETUP.md](docs/SETUP.md) for installing PostgreSQL, Redis and Tesseract, environment variables, database migrations and running each process.

## Documentation

- [docs/SETUP.md](docs/SETUP.md): installation, environment, database, running locally, tests
- [docs/VERCEL.md](docs/VERCEL.md): running a demo on Vercel
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): modules, data model, QC pipeline, security model, workflow
- [docs/API.md](docs/API.md): REST API reference (interactive docs at `/api/docs`)
- [docs/OCR_WORKERS.md](docs/OCR_WORKERS.md): running and scaling OCR/QC workers, engines, tuning
- [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md): what is done, what was tested, known limitations, next steps

## Repository layout

```
backend/
  app/            FastAPI app: auth, applications, documents, quality_check, managers, eligibility, admin, analytics, ...
  ai_engine/      QC engine: ingestion, ocr, classification, extraction, completeness, cross_validation, anomaly_detection, pipeline
  workers/        Celery app and tasks
  migrations/     Alembic migrations
  scripts/        sample document generator, demo data loader
  tests/          pytest suite (real Tesseract + PostgreSQL)
frontend/
  app/            Next.js App Router pages: student/, manager/, admin/, (auth)/
  components/     UI kit (Radix + Tailwind), shared, manager, admin components
docs/             setup, architecture, API, OCR workers
docker-compose.yml
```
