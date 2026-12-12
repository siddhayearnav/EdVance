"""Application lifecycle state machine. All status changes go through `transition()`."""
from sqlalchemy.orm import Session

from app.core.errors import Conflict
from app.models import Application, ApplicationStatusHistory, User
from app.models.enums import ApplicationStatus as S

ALLOWED_TRANSITIONS: dict[S, set[S]] = {
    S.DRAFT: {S.SUBMITTED, S.WITHDRAWN},
    S.SUBMITTED: {S.PROCESSING, S.MANUAL_REVIEW, S.WITHDRAWN},
    S.PROCESSING: {S.INCOMPLETE, S.MANUAL_REVIEW, S.QC_CLEARED},
    S.INCOMPLETE: {S.SUBMITTED, S.WITHDRAWN},
    S.MANUAL_REVIEW: {S.QC_CLEARED, S.INCOMPLETE, S.SUBMITTED, S.REJECTED, S.WITHDRAWN},
    S.QC_CLEARED: {S.ELIGIBILITY_ASSESSED, S.SUBMITTED, S.INCOMPLETE, S.MANUAL_REVIEW, S.WITHDRAWN},
    S.ELIGIBILITY_ASSESSED: {S.ELIGIBILITY_ASSESSED, S.SANCTIONED, S.REJECTED, S.SUBMITTED, S.INCOMPLETE, S.MANUAL_REVIEW, S.WITHDRAWN},
    S.SANCTIONED: set(),
    S.REJECTED: set(),
    S.WITHDRAWN: set(),
}

STUDENT_EDITABLE = {S.DRAFT, S.INCOMPLETE}
TERMINAL = {S.SANCTIONED, S.REJECTED, S.WITHDRAWN}
# A student may withdraw at any point before a decision, except while a QC run is in flight
STUDENT_WITHDRAWABLE = {S.DRAFT, S.SUBMITTED, S.INCOMPLETE, S.MANUAL_REVIEW, S.QC_CLEARED, S.ELIGIBILITY_ASSESSED}


def can_transition(current: str, target: str) -> bool:
    return S(target) in ALLOWED_TRANSITIONS.get(S(current), set())


def transition(db: Session, app: Application, target: S, *, actor: User | None, reason: str | None = None) -> None:
    current = S(app.status)
    if target not in ALLOWED_TRANSITIONS[current]:
        raise Conflict(f"Cannot move application from {current.value} to {target.value}")
    db.add(ApplicationStatusHistory(application_id=app.id, from_status=current.value, to_status=target.value, changed_by=actor.id if actor else None, reason=reason))
    app.status = target.value
