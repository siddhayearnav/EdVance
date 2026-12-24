# Setup

## Prerequisites

| Component | Version tested | Notes |
|---|---|---|
| Python | 3.13 | 3.12+ should work |
| Node.js | 22 | for the Next.js 16 frontend |
| PostgreSQL | 16 | |
| Redis | 7 | Celery broker and result backend |
| Tesseract OCR | 5.3 | with English and Hindi language data |

Ubuntu/Debian:

```bash
sudo apt-get install -y postgresql redis-server tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-osd fonts-noto-core libgl1 libglib2.0-0
```

macOS: `brew install postgresql@16 redis tesseract tesseract-lang`. Windows: use WSL2 or Docker.

## 1. Environment variables

```bash
cp .env.example .env
```

The backend reads `.env` from `backend/` or the repository root. Required:

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Signs session tokens. At least 32 random characters. The app refuses to start without it. |
| `DATABASE_URL` | `postgresql+psycopg://user:pass@host:5432/edvance` |
| `REDIS_URL` | `redis://localhost:6379/0` |

Important optional settings:

| Variable | Default | Purpose |
|---|---|---|
| `QC_EXECUTION_MODE` | `celery` | `celery` sends QC to workers; `inline` runs it in the API process (development, tests and [Vercel](VERCEL.md) only). If the broker is unreachable the QC report is recorded as REVIEW, never PASS. |
| `STORAGE_BACKEND` | `local` | `local`, `s3` or `vercel_blob` |
| `STORAGE_LOCAL_ROOT` | `./storage/private` | Must be outside any web root. Files are written 0600 in 0700 directories and only ever streamed through authorised API endpoints. |
| `STORAGE_ENCRYPTION_KEY` | empty | Fernet key that encrypts uploaded documents before they are stored. Required in production. Back it up: without it they cannot be read. Files stored before it was set stay readable |
| `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` | | S3 adapter, not yet tested against a real bucket. Keep the bucket private. |
| `MAX_UPLOAD_MB` | `10` | Per-file upload limit |
| `OCR_ENGINE` | `tesseract` | `tesseract` or `paddle` (see OCR_WORKERS.md) |
| `OCR_LANGUAGES` | `eng+hin` | Tesseract language packs. A missing pack is skipped with a warning and shown under System monitoring |
| `COOKIE_SECURE` | `false` | Set `true` behind HTTPS |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Only needed if the browser calls the API directly |
| `EMAIL_BACKEND` | `console` | `console`, `smtp` or `off` (see Email below) |
| `APP_BASE_URL` | `http://localhost:3000` | Public address of the web app, used for links in email |
| `PASSWORD_RESET_EXPIRE_MINUTES` | `60` | How long a "forgot password" link works |
| `SEED_ADMIN_PASSWORD`, `SEED_MANAGER_PASSWORD` | generated | Demo staff passwords used by the seed script |
| `BACKEND_URL` (frontend) | `http://localhost:8000` | Where Next.js proxies `/api/*`. Read at **build** time. |

### Email

Students are emailed every update they get in the app, plus password reset links. Staff notifications stay in the app.

- `EMAIL_BACKEND=console` (default) sends nothing. Each message is written to the API log, so to try "Forgot password" locally, copy the link from there (`docker compose logs api`).
- `EMAIL_BACKEND=smtp` sends through any provider that offers SMTP. Set `EMAIL_FROM` (an address the provider lets you send from), `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME` and `SMTP_PASSWORD`. `SMTP_SECURITY` is `starttls` (default, port 587), `ssl` (port 465) or `none`.
- `EMAIL_BACKEND=off` keeps updates in the app only. "Forgot password" then sends nothing, so an administrator has to reset passwords.

Messages wait in the `email_outbox` table and are sent by the API process, normally within a few seconds. A failed message is retried for about half an hour, then marked `failed` with the reason in `last_error`.

With `smtp`, the demo applicants from `seed_demo.py` have made-up addresses, so do not load them on a server that sends real email.

## 2. Database

```bash
sudo -u postgres psql -c "CREATE USER edvance WITH PASSWORD 'choose-a-password';"
sudo -u postgres psql -c "CREATE DATABASE edvance OWNER edvance;"
# for the test suite
sudo -u postgres psql -c "CREATE DATABASE edvance_test OWNER edvance;"
```

Apply migrations and seed reference data (roles, loan products, institutions, document checklist, eligibility rules, QC tolerances, demo staff):

```bash
cd backend
python -m venv ../venv && source ../venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
python -m app.seed          # prints generated staff passwords if SEED_* are not set
```

To create a new migration after changing models: `alembic revision --autogenerate -m "describe change"`.

## 3. Run

Four processes (each in its own terminal, venv activated for the Python ones):

```bash
# API
cd backend && uvicorn app.main:app --reload --port 8000

# OCR / QC worker (scale by starting more, on any machine that can reach Redis, Postgres and the storage)
cd backend && celery -A workers.celery_app worker -Q qc --concurrency=2 --loglevel=info

# Frontend
cd frontend && npm install && npm run dev      # http://localhost:3000
```

The browser only talks to the Next.js origin; `/api/*` is proxied to FastAPI so the httpOnly session cookie stays first-party. Interactive API docs: http://localhost:8000/api/docs.

Optional demo data (requires the API and a worker running):

```bash
cd backend
python scripts/generate_sample_documents.py   # already committed under tests/fixtures/documents
python scripts/seed_demo.py --base-url http://localhost:8000
```

## 4. Tests

```bash
cd backend && pytest -q
```

The suite uses the `edvance_test` database (override with `TEST_DATABASE_URL`), drops and re-migrates the schema, runs QC inline, and uses real Tesseract on the synthetic documents. It covers the AI engine stages, authentication and object-level permissions, the full PASS / REVIEW / INCOMPLETE workflows, manual verification, eligibility, decisions and analytics.

Frontend type check and production build:

```bash
cd frontend && npx tsc --noEmit && npm run build
```

## 5. Production notes

- Serve behind HTTPS, set `COOKIE_SECURE=true` and `ENVIRONMENT=production`.
- Use a managed PostgreSQL with backups, and S3 (private bucket, server-side encryption) or encrypted local volumes for documents.
- Run workers separately from the API and size their concurrency to CPU cores (OCR is CPU-bound).
- Rotate `SECRET_KEY` to invalidate every session.
- Set `EMAIL_BACKEND` to `smtp` or `off` and `APP_BASE_URL` to the https address. The app refuses to start with `console`, which would write reset links to the logs.
- The app limits failed sign-ins (`LOGIN_MAX_FAILURES_PER_EMAIL`, `LOGIN_MAX_FAILURES_PER_IP`, `LOGIN_FAILURE_WINDOW_MINUTES`). For general request limits, add a rate limiter at the reverse proxy or gateway.
