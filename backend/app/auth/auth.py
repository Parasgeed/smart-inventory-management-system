"""JWT creation/verification and opaque token utilities."""

from datetime import datetime, timedelta, timezone
import hashlib
import logging
import os
import re
import secrets
import unicodedata
import uuid
from typing import Any, Dict, Optional

from dotenv import load_dotenv
from jose import JWTError, jwt

load_dotenv()

logger = logging.getLogger(__name__)

ENV: str = os.getenv("ENV", "production").strip().lower()
ALLOWED_ALGORITHMS = frozenset({"HS256"})

ALGORITHM: str = os.getenv("ALGORITHM", "HS256").strip().upper()
if ALGORITHM not in ALLOWED_ALGORITHMS:
    raise RuntimeError(
        f"Unsupported JWT ALGORITHM '{ALGORITHM}'. Allowed: {sorted(ALLOWED_ALGORITHMS)}"
    )

SECRET_KEY: Optional[str] = os.getenv("JWT_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY environment variable must be set.")
if len(SECRET_KEY) < 32:
    if ENV == "production":
        raise RuntimeError(
            "JWT_SECRET_KEY must be at least 32 characters long in production."
        )
    logger.warning(
        "JWT_SECRET_KEY is shorter than 32 characters; use a strong secret in production."
    )


def _parse_positive_int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"Environment variable {name} must be an integer.") from exc
    if value < 1:
        raise RuntimeError(f"Environment variable {name} must be >= 1.")
    return value


def _parse_clamped_int_env(name: str, default: int, min_val: int, max_val: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"Environment variable {name} must be an integer.") from exc
    return max(min_val, min(max_val, value))


ACCESS_TOKEN_EXPIRE_MINUTES: int = _parse_positive_int_env(
    "ACCESS_TOKEN_EXPIRE_MINUTES", 15
)
REFRESH_TOKEN_EXPIRE_DAYS: int = _parse_positive_int_env(
    "REFRESH_TOKEN_EXPIRE_DAYS", 30
)

# Reserved demo workspace identifiers (read-only sandbox account)
DEMO_ORG_SLUG: str = "novamart-demo"
DEMO_USER_EMAIL: str = "demo.novamart@example.com"
DEMO_USER_USERNAME: str = "demo_novamart"
DEMO_RESTRICTED_MESSAGE: str = "Create a free account to use this feature."
DEMO_TOKEN_EXPIRE_MINUTES: int = _parse_clamped_int_env(
    "DEMO_TOKEN_EXPIRE_MINUTES", 30, 1, 60
)


def is_demo_enabled() -> bool:
    """Return True only when DEMO_ENABLED is explicitly set to 'true' (fail-closed)."""
    return os.getenv("DEMO_ENABLED", "false").strip().lower() == "true"


def create_access_token(
    data: Dict[str, Any],
    expires_delta: Optional[timedelta] = None,
    issued_at: Optional[datetime] = None,
    is_demo: bool = False,
) -> str:
    """Create a signed short-lived access JWT with standard claims."""
    now = issued_at or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    expire = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    to_encode: Dict[str, Any] = data.copy()
    to_encode.update(
        {
            "type": "access",
            "jti": uuid.uuid4().hex,
            "iat": int(now.timestamp()),
            "exp": expire,
        }
    )
    if is_demo:
        to_encode["is_demo"] = True

    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def verify_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and validate an access JWT against strict claim and algorithm rules."""
    if not token or not isinstance(token, str):
        return None
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=list(ALLOWED_ALGORITHMS),
            options={"require_exp": True, "verify_exp": True},
        )
    except JWTError:
        return None

    if payload.get("type") != "access":
        return None

    user_id = payload.get("user_id")
    if not isinstance(user_id, int) or isinstance(user_id, bool):
        return None

    jti = payload.get("jti")
    if not isinstance(jti, str) or not jti:
        return None

    if "exp" not in payload:
        return None

    return payload


def generate_opaque_token() -> str:
    """Generate a cryptographically strong URL-safe opaque token."""
    return secrets.token_urlsafe(32)


def hash_opaque_token(raw_token: str) -> str:
    """Hash an opaque token with SHA-256 for safe database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def slugify_org_name(name: str, max_length: int = 80) -> str:
    """Convert an organization display name into a lowercase URL-safe slug."""
    normalized = (
        unicodedata.normalize("NFKD", name or "")
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )
    slug = re.sub(r"[^a-z0-9]+", "-", normalized).strip("-")
    if not slug:
        slug = "workspace"
    return slug[:max_length].rstrip("-") or "workspace"
