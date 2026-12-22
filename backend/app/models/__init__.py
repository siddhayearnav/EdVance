"""Import every model so SQLAlchemy metadata (and Alembic autogenerate) sees them."""
from app.models.users import LoanManager, PasswordResetToken, Role, Student, User, UserSession  # noqa: F401
from app.models.catalog import Course, Institution, LoanProduct, LoanRequirement, ValidationRule  # noqa: F401
from app.models.applications import AcademicRecord, Application, CoApplicant, FinancialDetails  # noqa: F401
from app.models.documents import Document, DocumentVerificationResult, DocumentVersion, ExtractedDocumentData  # noqa: F401
from app.models.qc import EligibilityAssessment, QualityCheckReport, RiskFlag, ValidationResult  # noqa: F401
from app.models.mail import EmailOutbox  # noqa: F401
from app.models.workflow import (  # noqa: F401
    ApplicationAssignment,
    ApplicationStatusHistory,
    AuditLog,
    Disbursement,
    LoanSanction,
    Notification,
)
