"""Password change revokes older sessions; repeated failures lock the account."""
import os

os.environ.setdefault("TESTING", "1")

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from backend.routers.auth import (
    LOCKOUT_MINUTES,
    MAX_FAILED_LOGINS,
    _is_locked,
    _record_failed_login,
)
from backend.services.auth_service import create_access_token, verify_token_claims


def test_token_carries_session_version_and_old_tokens_count_as_zero():
    assert verify_token_claims(create_access_token({"sub": "a@example.com", "sv": 3})) == ("a@example.com", 3)
    assert verify_token_claims(create_access_token({"sub": "a@example.com"})) == ("a@example.com", 0)
    assert verify_token_claims(create_access_token({"sub": "a@example.com", "sv": "3"})) is None
    assert verify_token_claims("not-a-token") is None


def test_lock_after_repeated_failures_and_expiry():
    now = datetime(2026, 12, 8, 3, 0, tzinfo=UTC)
    user = SimpleNamespace(failed_login_count=0, locked_until=None)
    for _ in range(MAX_FAILED_LOGINS - 1):
        _record_failed_login(user, now)
        assert not _is_locked(user, now)
    _record_failed_login(user, now)
    assert _is_locked(user, now)
    assert user.failed_login_count == 0
    assert not _is_locked(user, now + timedelta(minutes=LOCKOUT_MINUTES, seconds=1))


def test_naive_locked_until_from_sqlite_is_treated_as_utc():
    now = datetime(2026, 12, 8, 3, 0, tzinfo=UTC)
    naive = datetime(2026, 12, 8, 3, 5, tzinfo=UTC).replace(tzinfo=None)
    user = SimpleNamespace(failed_login_count=0, locked_until=naive)
    assert _is_locked(user, now)
