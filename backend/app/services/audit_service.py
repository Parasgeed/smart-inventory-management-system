"""Structured, secret-safe authentication and security audit logging service."""

import json
import logging
from typing import Any, Dict, Optional, Tuple

from fastapi import Request
from sqlalchemy.orm import Session

from app.auth.rate_limit import get_client_ip
from app.models.audit_log_model import AuditLog

logger = logging.getLogger(__name__)

_SENSITIVE_SUBSTRINGS = (
    "password",
    "token",
    "secret",
    "authorization",
    "api_key",
    "apikey",
    "hash",
    "credential",
)


def _redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in value.items():
            key_lower = str(k).lower()
            if any(s in key_lower for s in _SENSITIVE_SUBSTRINGS):
                cleaned[str(k)] = "[REDACTED]"
            else:
                cleaned[str(k)] = _redact_value(v)
        return cleaned
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    return value


def _serialize_metadata(metadata: Optional[Dict[str, Any]]) -> Optional[str]:
    if not metadata:
        return None
    try:
        redacted = _redact_value(metadata)
        return json.dumps(redacted, default=str)[:4000]
    except Exception as exc:
        logger.warning("Failed to serialize audit log metadata: %s", type(exc).__name__)
        return None


def get_request_meta(request: Optional[Request]) -> Tuple[Optional[str], Optional[str]]:
    """Safely extract client IP address and User-Agent from a FastAPI Request."""
    if request is None:
        return None, None
    ip_address = get_client_ip(request)[:64]
    user_agent_raw = request.headers.get("user-agent")
    user_agent = user_agent_raw[:512] if user_agent_raw else None
    return ip_address, user_agent


def log_auth_event(
    db: Session,
    event_type: str,
    organization_id: Optional[int] = None,
    actor_user_id: Optional[int] = None,
    target_type: Optional[str] = None,
    target_id: Optional[Any] = None,
    request: Optional[Request] = None,
    metadata: Optional[Dict[str, Any]] = None,
    commit: bool = False,
) -> AuditLog:
    """Record an audit log entry inside the current DB session (secret-safe)."""
    ip_address, user_agent = get_request_meta(request)

    entry = AuditLog(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        event_type=str(event_type)[:100],
        target_type=str(target_type)[:100] if target_type is not None else None,
        target_id=str(target_id)[:100] if target_id is not None else None,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata_json=_serialize_metadata(metadata),
    )
    db.add(entry)
    if commit:
        db.commit()
    return entry
