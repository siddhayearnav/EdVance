"""Stage 1 - document ingestion checks.

Validates the extension, the declared size limit, the *actual* file format (magic bytes, not the
client-supplied content type) and that the file can be fully parsed (corruption check). It also
collects technical metadata later used by anomaly screening.
"""
from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

ALLOWED_EXTENSIONS = {"pdf": "application/pdf", "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}
MAGIC = {
    "application/pdf": [b"%PDF-"],
    "image/jpeg": [b"\xff\xd8\xff"],
    "image/png": [b"\x89PNG\r\n\x1a\n"],
}
MAX_PAGES = 50
MAX_IMAGE_PIXELS = 60_000_000


class IngestionError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class IngestionResult:
    mime_type: str
    extension: str
    size_bytes: int
    sha256: str
    page_count: int
    metadata: dict[str, Any] = field(default_factory=dict)


def detect_mime(data: bytes) -> str | None:
    for mime, sigs in MAGIC.items():
        if any(data.startswith(s) for s in sigs):
            return mime
    return None


def _pdf_date(value: str | None) -> str | None:
    if not value:
        return None
    v = value[2:] if value.startswith("D:") else value
    try:
        return datetime.strptime(v[:14], "%Y%m%d%H%M%S").isoformat()
    except ValueError:
        try:
            return datetime.strptime(v[:8], "%Y%m%d").isoformat()
        except ValueError:
            return None


def inspect_pdf(data: bytes) -> tuple[int, dict]:
    import pymupdf as fitz

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise IngestionError("corrupted_file", f"The PDF could not be opened: {exc}") from exc
    try:
        if doc.needs_pass or doc.is_encrypted:
            raise IngestionError("encrypted_pdf", "Password-protected PDFs are not accepted. Please upload an unprotected copy.")
        if doc.page_count == 0:
            raise IngestionError("empty_document", "The PDF has no pages")
        if doc.page_count > MAX_PAGES:
            raise IngestionError("too_many_pages", f"The PDF has more than {MAX_PAGES} pages")
        # Force every page to be parsed so truncated/corrupted files are caught now.
        text_chars = 0
        image_count = 0
        for page in doc:
            text_chars += len(page.get_text("text").strip())
            image_count += len(page.get_images(full=False))
        md = doc.metadata or {}
        meta = {
            "format": "pdf",
            "producer": md.get("producer") or None,
            "creator": md.get("creator") or None,
            "author": md.get("author") or None,
            "title": md.get("title") or None,
            "created": _pdf_date(md.get("creationDate")),
            "modified": _pdf_date(md.get("modDate")),
            "has_text_layer": text_chars > 20,
            "text_chars": text_chars,
            "image_count": image_count,
            "incremental_updates": data.count(b"%%EOF"),
            "page_sizes": [[round(p.rect.width), round(p.rect.height)] for p in doc][:10],
        }
        return doc.page_count, meta
    finally:
        doc.close()


def inspect_image(data: bytes, mime: str) -> tuple[int, dict]:
    from PIL import ExifTags, Image

    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    try:
        with Image.open(io.BytesIO(data)) as img:
            if img.width * img.height > MAX_IMAGE_PIXELS:  # Pillow itself only warns up to twice its limit
                raise IngestionError("image_too_large", "The image resolution is too large")
            img.verify()  # structural integrity
        with Image.open(io.BytesIO(data)) as img:
            img.load()  # full decode catches truncated files
            width, height = img.size
            exif = {}
            try:
                raw = img.getexif()
                for k, v in raw.items():
                    name = ExifTags.TAGS.get(k, str(k))
                    if name in ("Software", "DateTime", "Make", "Model", "DateTimeOriginal"):
                        exif[name] = str(v)
            except Exception:
                pass
            meta = {"format": img.format.lower() if img.format else mime.split("/")[1], "width": width, "height": height, "mode": img.mode, "exif": exif}
    except IngestionError:
        raise
    except Image.DecompressionBombError as exc:
        raise IngestionError("image_too_large", "The image resolution is too large") from exc
    except Exception as exc:
        raise IngestionError("corrupted_file", f"The image could not be decoded: {exc}") from exc
    if width < 200 or height < 200:
        raise IngestionError("image_too_small", "The image is too small to be readable (minimum 200x200 pixels)")
    return 1, meta


def validate_upload(filename: str, data: bytes, max_bytes: int) -> IngestionResult:
    if not filename or "." not in filename:
        raise IngestionError("invalid_extension", "File must have a .pdf, .jpg, .jpeg or .png extension")
    ext = filename.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise IngestionError("invalid_extension", "Only PDF, JPG, JPEG and PNG files are accepted")
    size = len(data)
    if size == 0:
        raise IngestionError("empty_file", "The file is empty")
    if size > max_bytes:
        raise IngestionError("file_too_large", f"The file exceeds the {max_bytes // (1024 * 1024)} MB limit")
    actual = detect_mime(data)
    if actual is None:
        raise IngestionError("invalid_format", "The file content is not a valid PDF, JPEG or PNG")
    if actual != ALLOWED_EXTENSIONS[ext]:
        raise IngestionError("format_mismatch", f"The file extension .{ext} does not match its actual content ({actual})")
    if actual == "application/pdf":
        pages, meta = inspect_pdf(data)
    else:
        pages, meta = inspect_image(data, actual)
    return IngestionResult(mime_type=actual, extension=ext, size_bytes=size, sha256=hashlib.sha256(data).hexdigest(), page_count=pages, metadata=meta)
