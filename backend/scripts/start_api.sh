#!/bin/sh
# Default command of the API image. Vercel runs the image's own command (it ignores `command` for services in
# vercel.json), and sets VERCEL=1 there, so the choice is made here.
set -e
if [ -n "$VERCEL" ]; then exec sh scripts/start_vercel.sh; fi
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --timeout-keep-alive 75
