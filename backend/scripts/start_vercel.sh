#!/bin/sh
# Start command for the API on Vercel (run by start_api.sh, see docs/VERCEL.md). Secrets come from the project settings.
set -e
# Vercel sends traffic to port 80, which this unprivileged user may not open, unless the project sets PORT.
: "${PORT:?Set PORT=8000 in the Vercel project settings}"
export ENVIRONMENT=production SERVERLESS=true COOKIE_SECURE=true
export QC_EXECUTION_MODE=inline QC_STALE_AFTER_MINUTES=6 OMP_THREAD_LIMIT=1
export STORAGE_BACKEND="${STORAGE_BACKEND:-vercel_blob}" MAX_UPLOAD_MB="${MAX_UPLOAD_MB:-4}"
export EMAIL_BACKEND="${EMAIL_BACKEND:-off}"
python -m app.release
# Only Vercel's proxy can reach this process, and it overwrites X-Forwarded-For with the real client address.
exec uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --proxy-headers --forwarded-allow-ips '*' --timeout-keep-alive 75
