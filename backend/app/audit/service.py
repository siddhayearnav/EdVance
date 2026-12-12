from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog, User


def _jsonable(v: Any) -> Any:
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    return str(v)


def record_audit(
    db: Session,
    *,
    actor: User | None,
    action: str,
    entity_type: str,
    entity_id: Any = None,
    details: dict | None = None,
    request: Request | None = None,
) -> AuditLog:
    # Never read X-Forwarded-For here: clients can set it to anything. request.client is the peer
    # address as resolved by uvicorn --proxy-headers, which honours forwarded headers only from the
    # proxies listed in FORWARDED_ALLOW_IPS (see docker-compose.yml).
    ip = request.client.host if request is not None and request.client is not None else None
    log = AuditLog(
        actor_id=actor.id if actor else None,
        actor_role=actor.role_name if actor else "system",
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        details=_jsonable(details or {}),
        ip_address=ip,
    )
    db.add(log)
    return log
