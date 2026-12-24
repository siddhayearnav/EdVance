# EDVANCE API and OCR worker image (same image, different command).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

# Tesseract OCR (+ English and Hindi data) and the libraries OpenCV/PyMuPDF need at runtime.
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-osd libglib2.0-0 libgl1 curl \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Run as an unprivileged user; uploaded documents live in a private volume, never in a web root.
RUN useradd --create-home --uid 10001 edvance \
 && mkdir -p /data/private && chown -R edvance:edvance /data /app
USER edvance
ENV STORAGE_LOCAL_ROOT=/data/private

EXPOSE 8000
# Idle connections stay open longer than the web proxy keeps them, so it never reuses one that is closing.
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD curl -fsS http://localhost:8000/api/health || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--timeout-keep-alive", "75"]
