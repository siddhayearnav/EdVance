import re
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.audit.service import record_audit
from app.auth.password_reset import claim_token, send_reset_link, void_reset_links
from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_session, get_current_user
from app.core.errors import BadRequest, Conflict, TooManyRequests, Unauthorized
from app.core.security import create_session_token, hash_password, verify_password
from app.mail.sender import delivers_in_request, run_with_fixed_duration
from app.mail.service import queue_email
from app.models import AuditLog, LoanManager, Role, Student, User, UserSession
from app.models.enums import RoleName

router = APIRouter(prefix="/auth", tags=["auth"])


def validate_password_strength(v: str) -> str:
    if len(v) < 8:
        raise ValueError("Password must be at least 8 characters")
    if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
        raise ValueError("Password must contain letters and numbers")
    if len(v.encode("utf-8")) > 72:  # bcrypt's limit
        raise ValueError("Password must be at most 72 characters")
    return v


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    phone: str | None = Field(default=None, pattern=r"^\+?[0-9 \-]{7,20}$")

    _pw = field_validator("password")(validate_password_strength)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        return " ".join(v.split())


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    role: str
    is_active: bool
    student_id: uuid.UUID | None = None
    manager_id: uuid.UUID | None = None
    can_record_decisions: bool = False


def serialize_user(db: Session, user: User) -> UserOut:
    out = UserOut(id=user.id, email=user.email, full_name=user.full_name, phone=user.phone, role=user.role_name, is_active=user.is_active)
    if user.role_name == RoleName.STUDENT:
        s = db.scalar(select(Student).where(Student.user_id == user.id))
        out.student_id = s.id if s else None
    elif user.role_name == RoleName.LOAN_MANAGER:
        m = db.scalar(select(LoanManager).where(LoanManager.user_id == user.id))
        if m:
            out.manager_id, out.can_record_decisions = m.id, m.can_record_decisions
    return out


def _start_session(db: Session, user: User, request: Request, response: Response) -> None:
    settings = get_settings()
    session = UserSession(
        user_id=user.id,
        created_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc),
        user_agent=(request.headers.get("user-agent") or "")[:255],
        ip_address=request.client.host if request.client else None,
    )
    db.add(session)
    db.flush()
    token, expires = create_session_token(user.id, session.id, user.role_name)
    session.expires_at = expires
    user.last_login_at = datetime.now(timezone.utc)
    response.set_cookie(
        settings.session_cookie_name,
        token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    settings, ip = get_settings(), _client_ip(request)
    password_hash = hash_password(body.password)  # slow, so before taking the locks
    _serialise_attempts(db, email, ip)
    since = datetime.now(timezone.utc) - timedelta(minutes=settings.login_failure_window_minutes)
    if ip and db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "auth.register", AuditLog.created_at >= since, AuditLog.ip_address == ip)) >= settings.register_max_per_ip:
        raise TooManyRequests(f"Too many accounts were created from this connection. Please wait {settings.login_failure_window_minutes} minutes and try again.")
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise Conflict("An account with this email already exists")
    role = db.scalar(select(Role).where(Role.name == RoleName.STUDENT.value))
    user = User(email=email, password_hash=password_hash, full_name=body.full_name, phone=body.phone, role_id=role.id)
    db.add(user)
    db.flush()
    db.add(Student(user_id=user.id))
    db.flush()
    db.refresh(user)
    _start_session(db, user, request, response)
    record_audit(db, actor=user, action="auth.register", entity_type="user", entity_id=user.id, request=request)
    db.commit()
    return serialize_user(db, user)


# Compared against when the email is unknown, so a missing account costs the same bcrypt time
# as a wrong password and response timing does not reveal which emails are registered.
_DUMMY_HASH = hash_password(uuid.uuid4().hex)


def _serialise_attempts(db: Session, *keys: str | None) -> None:
    """Hold a lock per key until the next commit, so that requests sent at the same moment are counted one by one."""
    for key in keys:
        if key:
            db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 7261003))"), {"k": key})


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _check_login_throttle(db: Session, email: str, request: Request) -> None:
    """Refuse sign-in after too many recent failures for this email or from this client IP.

    Failures are counted from the audit log, so the limit holds across every API process."""
    settings = get_settings()
    since = datetime.now(timezone.utc) - timedelta(minutes=settings.login_failure_window_minutes)
    recent = select(func.count()).select_from(AuditLog).where(AuditLog.action == "auth.login_failed", AuditLog.created_at >= since)
    by_email_stmt = recent.where(AuditLog.details["email"].astext == email)
    # Failures from before a password reset no longer count against the account
    last_reset = db.scalar(select(func.max(AuditLog.created_at)).where(AuditLog.action == "auth.password_reset", AuditLog.details["email"].astext == email, AuditLog.created_at >= since))
    if last_reset:
        by_email_stmt = by_email_stmt.where(AuditLog.created_at > last_reset)
    by_email = db.scalar(by_email_stmt)
    ip = request.client.host if request.client else None
    by_ip = db.scalar(recent.where(AuditLog.ip_address == ip)) if ip else 0
    if by_email >= settings.login_max_failures_per_email or by_ip >= settings.login_max_failures_per_ip:
        raise TooManyRequests(
            f"Too many failed sign-in attempts. Please wait {settings.login_failure_window_minutes} minutes and try again.",
            details={"retry_after_minutes": settings.login_failure_window_minutes},
        )


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    _serialise_attempts(db, email, _client_ip(request))
    _check_login_throttle(db, email, request)
    # Count the attempt as failed before the slow password check, and take it back if the password is right.
    # Otherwise many guesses sent together would all be checked before the first failure was counted.
    attempt = record_audit(db, actor=None, action="auth.login_failed", entity_type="user", details={"email": email}, request=request)
    db.commit()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    password_ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not password_ok:
        raise Unauthorized("Incorrect email or password")
    db.delete(attempt)
    if not user.is_active:
        db.commit()
        raise Unauthorized("This account has been deactivated")
    _start_session(db, user, request, response)
    record_audit(db, actor=user, action="auth.login", entity_type="user", entity_id=user.id, request=request)
    db.commit()
    return serialize_user(db, user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, ctx=Depends(get_current_session), db: Session = Depends(get_db)):
    user, session = ctx
    session = db.merge(session)
    session.revoked_at = datetime.now(timezone.utc)
    record_audit(db, actor=user, action="auth.logout", entity_type="user", entity_id=user.id, request=request)
    db.commit()
    response.delete_cookie(get_settings().session_cookie_name, path="/")
    response.status_code = 204
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return serialize_user(db, user)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(max_length=128)
    _pw = field_validator("new_password")(validate_password_strength)


@router.post("/change-password", status_code=204)
def change_password(body: ChangePasswordIn, request: Request, ctx=Depends(get_current_session), db: Session = Depends(get_db)):
    user, current = ctx
    if not verify_password(body.current_password, user.password_hash):
        raise Unauthorized("Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    void_reset_links(db, user.id)
    # revoke all other sessions
    for s in db.scalars(select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None), UserSession.id != current.id)):
        s.revoked_at = datetime.now(timezone.utc)
    record_audit(db, actor=user, action="auth.password_changed", entity_type="user", entity_id=user.id, request=request)
    db.commit()
    return Response(status_code=204)


class ForgotPasswordIn(BaseModel):
    email: EmailStr


# How long a reset request takes on a serverless host, where the email is sent before the response:
# long enough for a normal SMTP delivery, and the same whether or not the account exists
RESET_REQUEST_SECONDS = 5


@router.post("/forgot-password", status_code=202)
async def forgot_password(body: ForgotPasswordIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Email a reset link to a student. The answer is the same whether or not the account exists."""
    email = await run_in_threadpool(_accept_reset_request, body, request, db)
    if delivers_in_request():
        await run_with_fixed_duration(send_reset_link, email, seconds=RESET_REQUEST_SECONDS)
    else:
        background.add_task(send_reset_link, email)
    return {"message": "If a student account uses this email, a reset link is on its way."}


def _accept_reset_request(body: ForgotPasswordIn, request: Request, db: Session) -> str:
    settings = get_settings()
    email = body.email.lower()
    _serialise_attempts(db, email, _client_ip(request))
    since = datetime.now(timezone.utc) - timedelta(minutes=settings.login_failure_window_minutes)
    recent = select(func.count()).select_from(AuditLog).where(AuditLog.action == "auth.password_reset_requested", AuditLog.created_at >= since)
    by_email = db.scalar(recent.where(AuditLog.details["email"].astext == email))
    ip = request.client.host if request.client else None
    by_ip = db.scalar(recent.where(AuditLog.ip_address == ip)) if ip else 0
    if by_email >= settings.password_reset_max_per_email or by_ip >= settings.password_reset_max_per_ip:
        raise TooManyRequests(
            f"Too many password reset requests. Please wait {settings.login_failure_window_minutes} minutes and try again.",
            details={"retry_after_minutes": settings.login_failure_window_minutes},
        )
    record_audit(db, actor=None, action="auth.password_reset_requested", entity_type="user", details={"email": email}, request=request)
    db.commit()
    return email


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=1, max_length=200)
    new_password: str = Field(max_length=128)
    _pw = field_validator("new_password")(validate_password_strength)


@router.post("/reset-password", status_code=204)
def reset_password(body: ResetPasswordIn, request: Request, db: Session = Depends(get_db)):
    user = claim_token(db, body.token)
    if user is None:
        raise BadRequest("This reset link has expired or was already used. Please request a new one.")
    user.password_hash = hash_password(body.new_password)
    void_reset_links(db, user.id)
    for s in db.scalars(select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))):
        s.revoked_at = datetime.now(timezone.utc)
    queue_email(db, user, "Your password was changed",
                ["Your EDVANCE password was just changed and you were signed out on every device.",
                 "If this was not you, reset your password again now and contact support."],
                action=("Reset password", "/forgot-password"))
    record_audit(db, actor=user, action="auth.password_reset", entity_type="user", entity_id=user.id, details={"email": user.email.lower()}, request=request)
    db.commit()
    return Response(status_code=204)
