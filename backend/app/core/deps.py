"""FastAPI dependencies: current user, role checks, and object-level access control."""
import uuid
from datetime import datetime, timezone

import jwt
from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import Forbidden, NotFound, Unauthorized
from app.core.security import decode_session_token
from app.models import Application, ApplicationAssignment, LoanManager, Student, User, UserSession
from app.models.enums import RoleName


def _extract_token(request: Request) -> str | None:
    token = request.cookies.get(get_settings().session_cookie_name)
    if token:
        return token
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


def get_current_session(request: Request, db: Session = Depends(get_db)) -> tuple[User, UserSession]:
    token = _extract_token(request)
    if not token:
        raise Unauthorized("Not authenticated")
    try:
        payload = decode_session_token(token)
    except jwt.PyJWTError:
        raise Unauthorized("Invalid or expired session")
    session = db.get(UserSession, uuid.UUID(payload["sid"]))
    now = datetime.now(timezone.utc)
    if session is None or session.revoked_at is not None or session.expires_at < now:
        raise Unauthorized("Session has ended. Please sign in again.")
    user = db.get(User, uuid.UUID(payload["sub"]))
    if user is None or not user.is_active or user.id != session.user_id:
        raise Unauthorized("Account is not active")
    request.state.user = user
    return user, session


def get_current_user(ctx: tuple[User, UserSession] = Depends(get_current_session)) -> User:
    return ctx[0]


def require_roles(*roles: RoleName):
    allowed = {r.value for r in roles}

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role_name not in allowed:
            raise Forbidden("You do not have permission to perform this action")
        return user

    return checker


require_student = require_roles(RoleName.STUDENT)
require_manager = require_roles(RoleName.LOAN_MANAGER)
require_staff = require_roles(RoleName.LOAN_MANAGER, RoleName.ADMIN)
require_admin = require_roles(RoleName.ADMIN)


def get_student_profile(db: Session, user: User) -> Student:
    student = db.scalar(select(Student).where(Student.user_id == user.id))
    if student is None:
        raise NotFound("Student profile not found")
    return student


def get_manager_profile(db: Session, user: User) -> LoanManager:
    mgr = db.scalar(select(LoanManager).where(LoanManager.user_id == user.id))
    if mgr is None:
        raise Forbidden("Loan manager profile not configured")
    return mgr


def manager_is_assigned(db: Session, manager: LoanManager, application_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(ApplicationAssignment.id).where(
                ApplicationAssignment.application_id == application_id,
                ApplicationAssignment.manager_id == manager.id,
                ApplicationAssignment.is_active.is_(True),
            )
        )
        is not None
    )


def load_application_for_user(db: Session, user: User, application_id: uuid.UUID, *, write: bool = False) -> Application:
    """Object-level authorisation for applications.

    - Students may only access their own applications.
    - Loan managers may read any submitted application (queue triage) but may only
      perform write actions on applications assigned to them.
    - Administrators may read everything; write actions are limited to administrative endpoints.

    With `write`, the row is locked until the transaction ends. Every change to an application starts
    here, so two requests can never both act on the same status (submit and edit, or two decisions).
    """
    app = db.get(Application, application_id, with_for_update=True, populate_existing=True) if write else db.get(Application, application_id)
    if app is None:
        raise NotFound("Application not found")
    role = user.role_name
    if role == RoleName.STUDENT.value:
        student = get_student_profile(db, user)
        if app.student_id != student.id:
            # 404 rather than 403 so ids of other students' applications are not confirmed
            raise NotFound("Application not found")
    elif role == RoleName.LOAN_MANAGER.value:
        if app.status == "DRAFT":
            raise NotFound("Application not found")
        if write:
            mgr = get_manager_profile(db, user)
            if not manager_is_assigned(db, mgr, app.id):
                raise Forbidden("This application is not assigned to you. Assign it to yourself first.")
    elif role == RoleName.ADMIN.value:
        if write:
            raise Forbidden("Administrators cannot modify application content")
    return app
