"""String enumerations used across models, schemas and the AI engine."""
from enum import StrEnum


class RoleName(StrEnum):
    STUDENT = "student"
    LOAN_MANAGER = "loan_manager"
    ADMIN = "admin"


class ApplicationStatus(StrEnum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"            # queued for QC
    PROCESSING = "PROCESSING"          # QC pipeline running
    INCOMPLETE = "INCOMPLETE"          # returned to student
    MANUAL_REVIEW = "MANUAL_REVIEW"    # in loan manager review queue
    QC_CLEARED = "QC_CLEARED"          # QC PASS or manually resolved
    ELIGIBILITY_ASSESSED = "ELIGIBILITY_ASSESSED"
    SANCTIONED = "SANCTIONED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class QCStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    PASS = "PASS"
    REVIEW = "REVIEW"
    INCOMPLETE = "INCOMPLETE"


class DocumentType(StrEnum):
    IDENTITY_PROOF = "identity_proof"
    PAN_CARD = "pan_card"
    AADHAAR = "aadhaar"
    PASSPORT = "passport"
    MARKSHEET = "marksheet"
    TRANSCRIPT = "transcript"
    ADMISSION_LETTER = "admission_letter"
    FEE_STRUCTURE = "fee_structure"
    INCOME_CERTIFICATE = "income_certificate"
    SALARY_SLIP = "salary_slip"
    BANK_STATEMENT = "bank_statement"
    SUPPORTING_CERTIFICATE = "supporting_certificate"
    UNKNOWN = "unknown"


DOCUMENT_TYPE_LABELS: dict[str, str] = {
    "identity_proof": "Identity proof",
    "pan_card": "PAN card",
    "aadhaar": "Aadhaar document",
    "passport": "Passport",
    "marksheet": "Academic marksheet",
    "transcript": "Transcript",
    "admission_letter": "Admission letter",
    "fee_structure": "Fee structure",
    "income_certificate": "Income certificate",
    "salary_slip": "Salary slip",
    "bank_statement": "Bank statement",
    "supporting_certificate": "Supporting certificate",
    "unknown": "Unclassified",
}


class DocumentStatus(StrEnum):
    UPLOADED = "UPLOADED"
    PROCESSING = "PROCESSING"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    VERIFIED = "VERIFIED"
    REPLACEMENT_REQUESTED = "REPLACEMENT_REQUESTED"
    DELETED = "DELETED"


class ExtractionStatus(StrEnum):
    EXTRACTED = "extracted"
    LOW_CONFIDENCE = "low_confidence"
    NOT_FOUND = "not_found"
    CONFIRMED = "confirmed"
    CORRECTED = "corrected"


class Severity(StrEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class CheckStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    WARN = "warn"
    UNRESOLVED = "unresolved"


class RequirementLevel(StrEnum):
    MANDATORY = "mandatory"
    OPTIONAL = "optional"
    CONDITIONAL = "conditional"


class LendingDecision(StrEnum):
    SANCTIONED = "SANCTIONED"
    REJECTED = "REJECTED"
