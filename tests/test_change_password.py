"""Tests for the change-password endpoint."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import sessionmaker

from backend.database.db import Base, get_async_db, get_db
from backend.main import app
from backend.models.audit_log import AuditLog
from backend.models.user import User
from backend.services.auth_service import create_access_token

SQLALCHEMY_DATABASE_URL = "sqlite:///./test_change_password.db"
_engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
_TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_engine)

ASYNC_SQLALCHEMY_DATABASE_URL = "sqlite+aiosqlite:///./test_change_password.db"
_async_engine_test = create_async_engine(
    ASYNC_SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
_AsyncTestingSessionLocal = async_sessionmaker(
    bind=_async_engine_test, class_=AsyncSession, expire_on_commit=False
)


def _override_get_db():
    try:
        db = _TestingSessionLocal()
        yield db
    finally:
        db.close()


async def _override_get_async_db():
    async with _AsyncTestingSessionLocal() as session:
        yield session


@pytest.fixture
def client():
    """Create a test client with fresh database tables."""
    Base.metadata.create_all(bind=_engine)
    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_async_db] = _override_get_async_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=_engine)


def _register_and_login(client: TestClient, email: str, password: str = "securepass123"):
    reg = client.post("/api/v1/auth/register", json={
        "email": email, "password": password, "full_name": "Analyst",
    })
    assert reg.status_code in (200, 201), f"Registration failed: {reg.text}"
    login = client.post("/api/v1/auth/login", data={
        "username": email, "password": password,
    })
    assert login.status_code == 200, f"Login failed: {login.text}"
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


class TestChangePassword:
    def test_change_password_success(self, client):
        headers = _register_and_login(client, "change@example.com")
        resp = client.post(
            "/api/v1/auth/me/change-password",
            json={"current_password": "securepass123", "new_password": "newpass4567"},
            headers=headers,
        )
        assert resp.status_code == 204, resp.text

        old_login = client.post("/api/v1/auth/login", data={
            "username": "change@example.com", "password": "securepass123",
        })
        assert old_login.status_code == 401
        new_login = client.post("/api/v1/auth/login", data={
            "username": "change@example.com", "password": "newpass4567",
        })
        assert new_login.status_code == 200

        with _TestingSessionLocal() as db:
            entries = db.scalars(
                select(AuditLog).where(AuditLog.action == "password_changed")
            ).all()
            assert len(entries) == 1
            assert entries[0].target_type == "user"

    def test_password_change_revokes_older_sessions(self, client):
        old_headers = _register_and_login(client, "revoke@example.com")
        assert client.get("/api/v1/auth/me", headers=old_headers).status_code == 200
        resp = client.post(
            "/api/v1/auth/me/change-password",
            json={"current_password": "securepass123", "new_password": "newpass4567"},
            headers=old_headers,
        )
        assert resp.status_code == 204, resp.text
        assert client.get("/api/v1/auth/me", headers=old_headers).status_code == 401
        fresh = client.post("/api/v1/auth/login", data={
            "username": "revoke@example.com", "password": "newpass4567",
        })
        new_headers = {"Authorization": f"Bearer {fresh.json()['access_token']}"}
        assert client.get("/api/v1/auth/me", headers=new_headers).status_code == 200

    def test_repeated_failed_logins_lock_the_account(self, client):
        _register_and_login(client, "lockme@example.com")
        for _ in range(5):
            bad = client.post("/api/v1/auth/login", data={
                "username": "lockme@example.com", "password": "wrong-password-1",
            })
            assert bad.status_code == 401
        locked = client.post("/api/v1/auth/login", data={
            "username": "lockme@example.com", "password": "securepass123",
        })
        assert locked.status_code == 401
        assert locked.json()["error"]["message"] == "Incorrect email or password"

    def test_wrong_current_password_rejected(self, client):
        headers = _register_and_login(client, "wrong@example.com")
        resp = client.post(
            "/api/v1/auth/me/change-password",
            json={"current_password": "not-the-password", "new_password": "newpass4567"},
            headers=headers,
        )
        assert resp.status_code == 400, resp.text
        assert "incorrect" in resp.json()["error"]["message"].lower()

    def test_same_password_rejected(self, client):
        headers = _register_and_login(client, "same@example.com")
        resp = client.post(
            "/api/v1/auth/me/change-password",
            json={"current_password": "securepass123", "new_password": "securepass123"},
            headers=headers,
        )
        assert resp.status_code == 400, resp.text
        assert "differ" in resp.json()["error"]["message"].lower()

    def test_short_new_password_rejected(self, client):
        headers = _register_and_login(client, "short@example.com")
        resp = client.post(
            "/api/v1/auth/me/change-password",
            json={"current_password": "securepass123", "new_password": "short"},
            headers=headers,
        )
        assert resp.status_code == 422, resp.text

    def test_oauth_only_account_has_no_password_to_change(self, client):
        with _TestingSessionLocal() as db:
            user = User(email="oauth@example.com", hashed_password=None, is_active=True)
            db.add(user)
            db.commit()
        token = create_access_token({"sub": "oauth@example.com"})
        resp = client.post(
            "/api/v1/auth/me/change-password",
            json={"current_password": "whatever123", "new_password": "newpass4567"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 400, resp.text
        assert "no password" in resp.json()["error"]["message"].lower()

    def test_requires_authentication(self, client):
        resp = client.post(
            "/api/v1/auth/me/change-password",
            json={"current_password": "securepass123", "new_password": "newpass4567"},
        )
        assert resp.status_code == 401, resp.text


def _bad_login(client, email, password="wrong-password-1"):
    return client.post("/api/v1/auth/login", data={"username": email, "password": password})


class TestLockoutAndSessionEdgeCases:
    def test_successful_login_resets_the_failure_counter(self, client):
        _register_and_login(client, "reset@example.com")
        for _ in range(4):
            assert _bad_login(client, "reset@example.com").status_code == 401
        ok = client.post("/api/v1/auth/login", data={
            "username": "reset@example.com", "password": "securepass123",
        })
        assert ok.status_code == 200
        # Four more failures would lock the account if the earlier four still counted.
        for _ in range(4):
            assert _bad_login(client, "reset@example.com").status_code == 401
        again = client.post("/api/v1/auth/login", data={
            "username": "reset@example.com", "password": "securepass123",
        })
        assert again.status_code == 200

    def test_unknown_email_gets_the_same_answer_as_a_wrong_password(self, client):
        _register_and_login(client, "known@example.com")
        wrong = _bad_login(client, "known@example.com")
        unknown = _bad_login(client, "nobody@example.com")
        assert wrong.status_code == unknown.status_code == 401
        assert wrong.json()["error"] == unknown.json()["error"]
        for _ in range(8):
            assert _bad_login(client, "nobody@example.com").status_code == 401
        with _TestingSessionLocal() as db:
            assert db.scalar(select(User).where(User.email == "nobody@example.com")) is None

    def test_lock_ends_when_the_lock_time_passes(self, client):
        from datetime import UTC, datetime, timedelta

        _register_and_login(client, "expire@example.com")
        for _ in range(5):
            _bad_login(client, "expire@example.com")
        good = {"username": "expire@example.com", "password": "securepass123"}
        assert client.post("/api/v1/auth/login", data=good).status_code == 401
        with _TestingSessionLocal() as db:
            user = db.scalar(select(User).where(User.email == "expire@example.com"))
            assert user.locked_until is not None
            user.locked_until = datetime.now(UTC) - timedelta(seconds=1)
            db.commit()
        assert client.post("/api/v1/auth/login", data=good).status_code == 200

    def test_locking_one_account_does_not_lock_another(self, client):
        _register_and_login(client, "victim@example.com")
        _register_and_login(client, "bystander@example.com")
        for _ in range(5):
            _bad_login(client, "victim@example.com")
        ok = client.post("/api/v1/auth/login", data={
            "username": "bystander@example.com", "password": "securepass123",
        })
        assert ok.status_code == 200

    def test_failed_password_change_keeps_the_session(self, client):
        headers = _register_and_login(client, "keep@example.com")
        bad = client.post(
            "/api/v1/auth/me/change-password",
            json={"current_password": "not-the-password", "new_password": "newpass4567"},
            headers=headers,
        )
        assert bad.status_code == 400
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 200

    def test_token_with_a_future_session_version_is_rejected(self, client):
        _register_and_login(client, "future@example.com")
        forged = create_access_token({"sub": "future@example.com", "sv": 99})
        resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"})
        assert resp.status_code == 401

    def test_two_password_changes_revoke_every_earlier_session(self, client):
        first = _register_and_login(client, "twice@example.com")
        client.post("/api/v1/auth/me/change-password",
                    json={"current_password": "securepass123", "new_password": "newpass4567"}, headers=first)
        second = client.post("/api/v1/auth/login", data={
            "username": "twice@example.com", "password": "newpass4567",
        })
        second_headers = {"Authorization": f"Bearer {second.json()['access_token']}"}
        resp = client.post("/api/v1/auth/me/change-password",
                           json={"current_password": "newpass4567", "new_password": "thirdpass789"},
                           headers=second_headers)
        assert resp.status_code == 204
        assert client.get("/api/v1/auth/me", headers=first).status_code == 401
        assert client.get("/api/v1/auth/me", headers=second_headers).status_code == 401
