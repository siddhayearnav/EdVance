# OCR and QC workers

Document processing (OCR, classification, extraction, validation) runs in **Celery workers** so the API stays responsive and processing capacity scales independently.

## How a QC run flows

1. A student submits (or a manager re-runs QC / reprocesses a document).
2. The API creates a `quality_check_reports` row with status `PROCESSING`, moves the application to `PROCESSING`, and enqueues `edvance.run_quality_check(report_id)` on the `qc` queue.
3. A worker loads the application, processes each document version that has not been processed (or was forced), runs the seven QC stages, and writes results, flags, extracted fields and the final status in one transaction.
4. The student and the assigned manager get notifications; the UI polls the status.

If Redis is unreachable at enqueue time, the report is immediately completed as **REVIEW** with `pipeline_complete = false`, so a broker outage can never produce a PASS.

## Running workers

```bash
cd backend
celery -A workers.celery_app worker -Q qc --concurrency=2 --loglevel=info
```

- Workers need the same environment as the API (`DATABASE_URL`, `REDIS_URL`, `SECRET_KEY`, storage settings) and access to the same document storage (shared volume or S3).
- OCR is CPU-bound: set `--concurrency` to about the number of cores. Scale out by starting more workers on more machines (`docker compose up --scale worker=4`).
- Tasks use `acks_late` and `prefetch_multiplier=1`, so a crashed worker's task is redelivered, and one long document does not block a queue of others.
- Time limits: soft 12 minutes, hard 15 minutes per QC run. A timeout or crash leaves the report incomplete and it is treated as REVIEW.
- Health: the admin **System monitoring** page pings workers and shows the queue length, last-24h run counts, average duration and pipeline failures (`GET /api/admin/system/health`).

For development without Redis, set `QC_EXECUTION_MODE=inline` to run QC inside the API request (the test suite does this).

## OCR engines

| Engine | Setting | Status |
|---|---|---|
| Tesseract 5 | `OCR_ENGINE=tesseract` (default) | Implemented and tested. Requires the `tesseract` binary with `eng`, `hin` and `osd` data (`OCR_LANGUAGES`). Set `TESSERACT_CMD` if it is not on `PATH`. |
| PaddleOCR | `OCR_ENGINE=paddle` | Adapter implemented (`ai_engine/ocr/engines.py`), **not tested** in this environment. Install `paddleocr` and `paddlepaddle` in the worker image. |

Processing details (`ai_engine/ocr/service.py`):

- PDFs with an embedded text layer (at least 40 characters on the page) use that text directly (confidence 0.99). Otherwise pages are rasterised at `OCR_DPI` (default 200).
- Images go through OpenCV preprocessing: grayscale, upscaling of small images, removing shadows and uneven light, undoing the camera angle (from the outline of the page) and straightening.
- If the page reads poorly (mean confidence under 75% or fewer than 8 words) it is tried in the other three directions, most likely first, and the clearest reading is kept. This is what handles sideways and upside-down photos.
- English and Hindi are read together, with English first because the Hindi pack misreads ordinary digits. Hindi numerals (०-९) are understood, but values printed that way are always marked low confidence: Tesseract confuses similar ones, such as २ and १, without noticing.
- A name printed in Hindi is kept in Hindi. When it sounds like the name on the form, QC raises `name_other_script` for a person to confirm. It never passes automatically.
- Per-page text, mean word confidence, method and word count are stored on the document version and visible to managers on the verification page.
- Any engine failure raises `OCRUnavailableError`, the document is marked failed, and the QC result is REVIEW.

## Tuning

- `CLASSIFICATION_MIN_CONFIDENCE` (0.55) and `EXTRACTION_MIN_CONFIDENCE` (0.60) control when a document type or field is treated as low confidence.
- Cross-document tolerances (name, institution and course similarity; percentage, income and fee tolerances) are stored in the `qc_tolerances` rule and editable by admins under **Validation rules**.
- Classification features and extraction patterns are in `ai_engine/classification/classifier.py` and `ai_engine/extraction/extractors.py`. They are rule-based and were tuned on the synthetic sample documents in `backend/tests/fixtures/documents`. Before production, evaluate them on a representative, consented, anonymised set of real documents and extend the patterns; `/api/analytics/overview` reports OCR field accuracy from manager confirmations versus corrections to track this.

## Sample documents

`python scripts/generate_sample_documents.py` regenerates synthetic documents (clean, discrepant and invalid sets) for one fictional applicant. They are used by the tests and by `scripts/seed_demo.py`.

## Measuring the reader on realistic uploads

`python -m scripts.ocr_benchmark` (run from `backend/`) draws fictional bilingual cards, Hindi certificates and fee tables, simulates how they are captured (flat, crooked scan, phone photo, shadow, sideways, upside down, sent through a messaging app), runs the real reader and reports how many document types and values it gets right. The number to watch is **wrong**: values reported as reliable that are not what the page says. `--people heldout` uses a fictional person, fonts and amounts that were not used for tuning.

These samples are drawn by a computer. They catch regressions but do not show accuracy on real paper: creases, stamps over text, handwriting, laminated cards with glare, worn print and state-specific certificate layouts are not covered. Check those with real documents, with the applicants' consent, before relying on the reader.
