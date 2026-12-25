"""Shared pytest setup for backend tests."""

import os

# Ensure safe deterministic test environment before importing app modules.
os.environ.setdefault("ENV", "test")
os.environ.setdefault("ALLOW_DEV_AUTH_LINKS", "true")
os.environ.setdefault("AUTO_INIT_DB", "false")
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-jwt-secret-key-for-automated-qa-suite-min-32-chars",
)

import pytest  # noqa: E402
from app.auth.rate_limit import reset_rate_limits  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_rate_limits_between_tests():
    """Reset in-memory sliding-window rate limits around every test."""
    reset_rate_limits()
    yield
    reset_rate_limits()
