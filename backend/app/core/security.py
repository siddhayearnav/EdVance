"""Password hashing and session tokens.

Sessions are JWTs carried in an httpOnly, SameSite=Lax cookie. Each token references a
server-side `user_sessions` row so that logout (and admin deactivation) revokes it immediately.
"""
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import get_settings

ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_session_token(user_id: uuid.UUID, session_id: uuid.UUID, role: str) -> tuple[str, datetime]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": str(user_id), "sid": str(session_id), "role": role, "iat": now, "exp": expires, "iss": "edvance"}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM), expires


def decode_session_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM], issuer="edvance")
