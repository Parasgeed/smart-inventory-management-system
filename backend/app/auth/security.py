"""Password hashing and constant-time verification helpers using bcrypt."""

from passlib.context import CryptContext

MAX_PASSWORD_BYTES = 72

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
)

# Pre-computed dummy hash for constant-time verification on unknown accounts.
DUMMY_PASSWORD_HASH: str = pwd_context.hash(
    "__dummy-timing-equalizer-never-a-real-password__"
)


def hash_password(password: str) -> str:
    """Hash a password with bcrypt after enforcing the 72 UTF-8 byte ceiling."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must be a non-empty string.")
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError(
            f"Password must not exceed {MAX_PASSWORD_BYTES} UTF-8 bytes."
        )
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Safely verify a plaintext password against a stored bcrypt hash."""
    if not plain_password or not hashed_password:
        return False
    if len(plain_password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        return False
    try:
        return bool(pwd_context.verify(plain_password, hashed_password))
    except (ValueError, TypeError):
        return False


def verify_password_dummy(plain_password: str) -> bool:
    """Run constant-time bcrypt verification against a dummy hash; always returns False."""
    candidate = plain_password or "invalid-password"
    if len(candidate.encode("utf-8")) > MAX_PASSWORD_BYTES:
        candidate = candidate.encode("utf-8")[:MAX_PASSWORD_BYTES].decode(
            "utf-8", errors="ignore"
        )
    verify_password(candidate, DUMMY_PASSWORD_HASH)
    return False
