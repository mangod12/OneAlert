"""Login must do a password hash check even when the email is unknown."""
import pytest
from fastapi import Response
from starlette.requests import Request


@pytest.mark.asyncio
async def test_unknown_email_still_runs_password_verification(monkeypatch):
    from fastapi import HTTPException
    from fastapi.security import OAuth2PasswordRequestForm

    from backend.routers import auth

    calls = []
    monkeypatch.setattr(auth, "verify_password", lambda plain, hashed: calls.append(hashed) or False)

    class _Result:
        def scalar_one_or_none(self):
            return None

    class _DB:
        async def execute(self, *_a, **_k):
            return _Result()

    form = OAuth2PasswordRequestForm(username="nobody@example.com", password="Whatever-123456", scope="")
    request = Request({"type": "http", "method": "POST", "headers": [], "client": ("1.1.1.1", 1), "path": "/"})
    with pytest.raises(HTTPException) as exc:
        await auth.login_user.__wrapped__(request=request, response=Response(), form_data=form, db=_DB())
    assert exc.value.status_code == 401
    assert calls, "unknown email skipped the password hash check"
