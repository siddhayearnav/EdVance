import logging
import uuid
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ai_engine.ingestion.validator import IngestionError, validate_upload
from app.applications.serializers import serialize_document
from app.applications.workflow import STUDENT_EDITABLE
from app.audit.service import record_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_user, load_application_for_user, require_staff, require_student
from app.core.errors import BadRequest, Conflict, NotFound, PayloadTooLarge, UnsupportedMedia
from app.core.storage import StorageError, get_storage
from app.models import Document, DocumentVersion, User
from app.models.enums import ApplicationStatus, DocumentType, RoleName
from app.quality_check.service import enqueue_quality_check, recover_stale_run

router = APIRouter(tags=["documents"])
log = logging.getLogger("edvance.documents")

UPLOADABLE_TYPES = [t.value for t in DocumentType if t != DocumentType.UNKNOWN]


def _read_and_validate(file: UploadFile) -> tuple[bytes, object]:
    settings = get_settings()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    file.file.seek(0)
    data = file.file.read(max_bytes + 1)
    try:
        result = validate_upload(file.filename or "", data, max_bytes)
    except IngestionError as e:
        if e.code == "file_too_large":
            raise PayloadTooLarge(e.message, details={"code": e.code})
        if e.code in ("invalid_extension", "invalid_format", "format_mismatch"):
            raise UnsupportedMedia(e.message, details={"code": e.code})
        raise BadRequest(e.message, details={"code": e.code})
    return data, result


def _store_version(db: Session, doc: Document, version_no: int, data: bytes, ing, filename: str, user: User, reason: str | None = None) -> DocumentVersion:
    storage = get_storage()
    key = f"applications/{doc.application_id}/{doc.id}/v{version_no}-{uuid.uuid4().hex}.{ing.extension}"
    try:
        storage.save(key, data)
    except StorageError as e:
        log.error("Could not store %s: %s", key, e)
        raise BadRequest("The file could not be stored. Please try again.")
    safe_name = "".join(c for c in (filename or "document") if c.isalnum() or c in "._- ")[:200] or "document"
    v = DocumentVersion(
        document_id=doc.id, version_no=version_no, storage_key=key, original_filename=safe_name, mime_type=ing.mime_type, size_bytes=ing.size_bytes,
        sha256=ing.sha256, page_count=ing.page_count, file_metadata=ing.metadata, encrypted=storage.encrypts, uploaded_by=user.id, replacement_reason=reason,
    )
    db.add(v)
    doc.versions.append(v)
    return v


# Upload handlers are plain `def` on purpose: they do blocking DB, file and hashing work, which
# FastAPI runs in its thread pool instead of on the event loop shared by every other request.
@router.post("/applications/{application_id}/documents", status_code=201)
def upload_document(
    application_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    declared_type: str = Form(...),
    belongs_to: str = Form("student"),
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    app = load_application_for_user(db, user, application_id, write=True)
    if ApplicationStatus(app.status) not in STUDENT_EDITABLE:
        raise Conflict("Documents can only be added while the application is a draft or has been returned for corrections")
    if declared_type not in UPLOADABLE_TYPES:
        raise BadRequest("Unknown document category")
    if belongs_to not in ("student", "co_applicant"):
        raise BadRequest("belongs_to must be 'student' or 'co_applicant'")
    if len([d for d in app.documents if d.status != "DELETED"]) >= 30:
        raise Conflict("Maximum number of documents reached for this application")
    data, ing = _read_and_validate(file)
    doc = Document(application_id=app.id, declared_type=declared_type, belongs_to=belongs_to, status="UPLOADED", current_version_no=1)
    db.add(doc)
    db.flush()
    _store_version(db, doc, 1, data, ing, file.filename, user)
    record_audit(db, actor=user, action="document.upload", entity_type="document", entity_id=doc.id,
                 details={"application_id": str(app.id), "declared_type": declared_type, "sha256": ing.sha256, "size": ing.size_bytes}, request=request)
    db.commit()
    db.refresh(doc)
    return serialize_document(doc)


@router.get("/applications/{application_id}/documents")
def list_documents(application_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id)
    return [serialize_document(d, detail=user.role_name != RoleName.STUDENT) for d in app.documents if d.status != "DELETED"]


def _load_doc(db: Session, user: User, document_id: uuid.UUID, write: bool = False) -> Document:
    doc = db.get(Document, document_id)
    if doc is None or doc.status == "DELETED":
        raise NotFound("Document not found")
    load_application_for_user(db, user, doc.application_id, write=write)
    if write:
        db.refresh(doc)  # it may have changed while waiting for the application's lock
        if doc.status == "DELETED":
            raise NotFound("Document not found")
    return doc


@router.get("/documents/{document_id}")
def get_document(document_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = _load_doc(db, user, document_id)
    return serialize_document(doc, detail=True)


def _stream(db: Session, user: User, doc: Document, version: DocumentVersion, request: Request, download: bool) -> Response:
    try:
        data = get_storage().load(version.storage_key)
    except StorageError:
        raise NotFound("File is no longer available in storage")
    record_audit(db, actor=user, action="document.view", entity_type="document", entity_id=doc.id, details={"version": version.version_no}, request=request)
    db.commit()
    disposition = "attachment" if download else "inline"
    return Response(
        content=data,
        media_type=version.mime_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(version.original_filename)}",  # names can be in any script
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            # Chrome refuses to render PDFs inside a CSP sandbox, so PDFs get a strict policy without it.
            "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'self'"
            + ("" if version.mime_type == "application/pdf" else "; sandbox"),
        },
    )


@router.get("/documents/{document_id}/preview")
def preview_document(document_id: uuid.UUID, request: Request, download: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = _load_doc(db, user, document_id)
    return _stream(db, user, doc, doc.current_version, request, download)


@router.get("/documents/{document_id}/versions/{version_no}/preview")
def preview_version(document_id: uuid.UUID, version_no: int, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = _load_doc(db, user, document_id)
    v = next((x for x in doc.versions if x.version_no == version_no), None)
    if v is None:
        raise NotFound("Version not found")
    return _stream(db, user, doc, v, request, False)


@router.post("/documents/{document_id}/replace")
def replace_document(
    document_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    reason: str = Form("Replacement uploaded by applicant"),
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    doc = _load_doc(db, user, document_id, write=True)
    app = doc.application
    if ApplicationStatus(app.status) not in STUDENT_EDITABLE:
        raise Conflict("Documents can only be replaced while the application is a draft or has been returned for corrections")
    data, ing = _read_and_validate(file)
    new_no = max(v.version_no for v in doc.versions) + 1
    _store_version(db, doc, new_no, data, ing, file.filename, user, reason=reason[:500])
    doc.current_version_no = new_no
    doc.status = "UPLOADED"
    doc.detected_type = None
    doc.classification_confidence = None
    doc.verified_type = None
    record_audit(db, actor=user, action="document.replace", entity_type="document", entity_id=doc.id,
                 details={"new_version": new_no, "sha256": ing.sha256, "reason": reason[:500]}, request=request)
    db.commit()
    db.refresh(doc)
    return serialize_document(doc, detail=True)


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: uuid.UUID, request: Request, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """Retention policy: before first submission the file is erased; after submission the record and
    previous versions are retained for audit and the document is only hidden (soft delete)."""
    doc = _load_doc(db, user, document_id, write=True)
    app = doc.application
    if ApplicationStatus(app.status) not in STUDENT_EDITABLE:
        raise Conflict("Documents cannot be deleted after submission unless the application is returned for corrections")
    if app.submission_count == 0:
        storage = get_storage()
        for v in doc.versions:
            storage.delete(v.storage_key)
        db.delete(doc)
        mode = "erased"
    else:
        doc.status = "DELETED"
        doc.deleted_at = datetime.now(timezone.utc)
        mode = "soft_deleted"
    record_audit(db, actor=user, action="document.delete", entity_type="document", entity_id=document_id, details={"mode": mode}, request=request)
    db.commit()
    return Response(status_code=204)


@router.post("/documents/{document_id}/reprocess")
def reprocess_document(document_id: uuid.UUID, request: Request, user: User = Depends(require_staff), db: Session = Depends(get_db)):
    doc = _load_doc(db, user, document_id, write=user.role_name == RoleName.LOAN_MANAGER)
    app = doc.application
    if app.status == "PROCESSING":
        recover_stale_run(db, app)  # raises Conflict if the run is still live
        db.refresh(app)
    if app.status in ("DRAFT", "PROCESSING", "SANCTIONED", "REJECTED", "WITHDRAWN", "INCOMPLETE"):
        raise Conflict(f"Cannot reprocess while the application is {app.status}")
    record_audit(db, actor=user, action="document.reprocess", entity_type="document", entity_id=doc.id, request=request)
    db.commit()
    report = enqueue_quality_check(db, app.id, triggered_by=user, reason="document_reprocess", force_document_ids=[str(doc.id)])
    return {"report_id": str(report.id), "status": report.status}
