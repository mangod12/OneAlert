"""
Authentication router for user registration, login, and JWT token management.
Handles user authentication, password hashing, and JWT token creation/validation.
"""

import csv
import io
import logging
import secrets
import time
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, ConfigDict, HttpUrl, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import settings
from backend.database.db import get_async_db
from backend.middleware.rate_limiter import limiter
from backend.models.api_token import TOKEN_PREFIX, ApiToken, hash_api_token
from backend.models.audit_log import AuditLog
from backend.models.user import (
    AutomationPreferences,
    AutomationPreferencesUpdate,
    NotificationPreferences,
    NotificationPreferencesUpdate,
    PasswordChange,
    ProfileUpdate,
    Token,
    User,
    UserCreate,
    UserResponse,
)
from backend.services.auth_service import create_access_token, get_password_hash, verify_password, verify_token_claims
from backend.services.github_auth_service import github_auth_service
from backend.services.outbound_url import validate_public_https_url
from backend.services.totp_guard import verify_totp_once

logger = logging.getLogger(__name__)

router = APIRouter()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)
GITHUB_STATE_TTL_SECONDS = 600
_pending_github_states: dict[str, float] = {}


def _store_github_state(state: str) -> None:
    """Store a short-lived OAuth state server-side for CSRF validation."""
    now = time.time()
    expired = [key for key, expires_at in _pending_github_states.items() if expires_at <= now]
    for key in expired:
        _pending_github_states.pop(key, None)
    _pending_github_states[state] = now + GITHUB_STATE_TTL_SECONDS


def _consume_github_state(state: str) -> bool:
    """Consume a pending OAuth state value exactly once."""
    expires_at = _pending_github_states.pop(state, None)
    return expires_at is not None and expires_at > time.time()


async def get_current_user(
    request: Request,
    token: str | None = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_async_db)
) -> User:
    """Get current authenticated user from JWT token or httpOnly cookie."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # Fallback to cookie if no Bearer token
    if not token:
        token = request.cookies.get("access_token")
    if not token:
        raise credentials_exception

    # Personal API tokens authenticate as their owner
    if token.startswith(TOKEN_PREFIX):
        candidates = await db.execute(
            select(ApiToken).where(ApiToken.prefix == token[:12])
        )
        api_token = next(
            (
                row
                for row in candidates.scalars().all()
                if row.token_hash == hash_api_token(token, row.salt)
            ),
            None,
        )
        now = datetime.now(UTC).replace(tzinfo=None)  # naive UTC, matching stored timestamps
        if (
            api_token is None
            or api_token.revoked_at is not None
            or (api_token.expires_at is not None and api_token.expires_at <= now)
        ):
            raise credentials_exception
        result = await db.execute(select(User).where(User.id == api_token.user_id))
        user = result.scalar_one_or_none()
        if user is None:
            raise credentials_exception
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Inactive user",
            )
        if api_token.read_only and request.method not in ("GET", "HEAD", "OPTIONS"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This API token is read-only",
            )
        api_token.last_used_at = now
        await db.commit()
        return user

    # Verify token and get email
    claims = verify_token_claims(token)
    if claims is None:
        raise credentials_exception
    email, token_session_version = claims

    # Get user from database
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    if user is None:
        raise credentials_exception

    # A password change bumps session_version, which ends every older session.
    if token_session_version != (user.session_version or 0):
        raise credentials_exception

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user",
        )

    return user


async def get_active_user(current_user: User = Depends(get_current_user)) -> User:
    """Get current active user."""
    if not current_user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("3/minute")
async def register_user(
    request: Request,
    user_data: UserCreate,
    db: AsyncSession = Depends(get_async_db)
):
    """Register a new user."""
    # Check if user already exists
    result = await db.execute(select(User).where(User.email == user_data.email))
    existing_user = result.scalar_one_or_none()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )

    # Create new user
    hashed_password = get_password_hash(user_data.password)
    db_user = User(
        email=user_data.email,
        hashed_password=hashed_password,
        full_name=user_data.full_name,
        company=user_data.company,
        is_active=True,
        is_verified=False  # Email verification would be implemented here
    )

    db.add(db_user)
    await db.commit()
    await db.refresh(db_user)

    return db_user


# Valid hash of a random value; only used to equalize login timing for unknown emails.
_TIMING_DUMMY_HASH = get_password_hash(secrets.token_urlsafe(24))

MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 10


def _is_locked(user: User, now: datetime) -> bool:
    """True while the account is inside a failed-login lockout window."""
    locked_until = user.locked_until
    if locked_until is None:
        return False
    if locked_until.tzinfo is None:
        locked_until = locked_until.replace(tzinfo=UTC)
    return locked_until > now


def _record_failed_login(user: User, now: datetime) -> None:
    """Count a failed password or MFA attempt and lock the account after repeated failures."""
    user.failed_login_count = (user.failed_login_count or 0) + 1
    if user.failed_login_count >= MAX_FAILED_LOGINS:
        user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
        user.failed_login_count = 0


@router.post("/login", response_model=Token)
@limiter.limit("5/minute")
async def login_user(
    request: Request,
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_async_db)
):
    """Authenticate user and return JWT token."""
    # Get user by email
    result = await db.execute(select(User).where(User.email == form_data.username))
    user = result.scalar_one_or_none()

    # Locked accounts get the same answer as a wrong password, and no hash check.
    now_utc = datetime.now(UTC)
    if user is not None and _is_locked(user, now_utc):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Verify user and password
    if user is None:
        # Spend the same hashing time as a real check so response timing does
        # not reveal which emails have accounts.
        verify_password(form_data.password, _TIMING_DUMMY_HASH)
    if not user or not verify_password(form_data.password, user.hashed_password):
        if user is not None:
            _record_failed_login(user, now_utc)
            await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user"
        )

    # Check MFA if enabled
    if user.mfa_enabled and user.mfa_secret:
        mfa_code = form_data.scopes[0] if form_data.scopes else None
        if not mfa_code:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="MFA code required",
            )
        if not verify_totp_once(user.id, user.mfa_secret, mfa_code, valid_window=1):
            _record_failed_login(user, now_utc)
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid MFA code",
            )

    if user.failed_login_count or user.locked_until:
        user.failed_login_count = 0
        user.locked_until = None
        await db.commit()

    # Create access token
    access_token_expires = timedelta(minutes=settings.access_token_expire_minutes)
    access_token = create_access_token(
        data={"sub": user.email, "sv": user.session_version or 0}, expires_delta=access_token_expires
    )

    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=settings.environment == "production",
        samesite="lax",
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )

    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/logout")
async def logout_user(response: Response):
    """Expire the browser session cookie; safe to call even when logged out."""
    response.delete_cookie(
        key="access_token",
        path="/",
        secure=settings.environment == "production",
        httponly=True,
        samesite="lax",
    )
    return {"success": True}


@router.get("/me", response_model=UserResponse)
async def read_current_user(current_user: User = Depends(get_active_user)):
    """Get current user profile."""
    return current_user


@router.patch("/me", response_model=UserResponse)
async def update_current_user(
    update: ProfileUpdate,
    current_user: User = Depends(get_active_user),
    db: AsyncSession = Depends(get_async_db),
):
    """Update the current user's display name and company."""
    if update.full_name is not None:
        current_user.full_name = update.full_name.strip() or None
    if update.company is not None:
        current_user.company = update.company.strip() or None
    db.add(current_user)
    await db.commit()
    await db.refresh(current_user)
    return current_user


@router.get("/me/notification-preferences", response_model=NotificationPreferences)
async def read_notification_preferences(current_user: User = Depends(get_active_user)):
    """Get the current user's email notification preferences."""
    return current_user


@router.patch("/me/notification-preferences", response_model=NotificationPreferences)
async def update_notification_preferences(
    update: NotificationPreferencesUpdate,
    current_user: User = Depends(get_active_user),
    db: AsyncSession = Depends(get_async_db),
):
    """Update the current user's email notification preferences."""
    if update.email_notifications_enabled is not None:
        current_user.email_notifications_enabled = update.email_notifications_enabled
    if update.notify_min_severity is not None:
        current_user.notify_min_severity = update.notify_min_severity
    if update.muted_kinds is not None:
        current_user.muted_kinds = update.muted_kinds
    if "quiet_hours_start" in update.model_fields_set and "quiet_hours_end" in update.model_fields_set:
        # Both present: either a new window or an explicit null pair to clear it.
        current_user.quiet_hours_start = update.quiet_hours_start
        current_user.quiet_hours_end = update.quiet_hours_end
    if update.digest_enabled is not None:
        current_user.digest_enabled = update.digest_enabled
    if update.digest_hour_utc is not None:
        current_user.digest_hour_utc = update.digest_hour_utc
    db.add(current_user)
    await db.commit()
    await db.refresh(current_user)
    return current_user


@router.get("/me/automation-preferences", response_model=AutomationPreferences)
async def read_automation_preferences(current_user: User = Depends(get_active_user)):
    """Get the current user's response automation preferences."""
    return current_user


@router.patch("/me/automation-preferences", response_model=AutomationPreferences)
async def update_automation_preferences(
    update: AutomationPreferencesUpdate,
    current_user: User = Depends(get_active_user),
    db: AsyncSession = Depends(get_async_db),
):
    """Update the current user's response automation preferences."""
    if update.auto_escalate_incidents is not None:
        current_user.auto_escalate_incidents = update.auto_escalate_incidents
    if update.auto_escalate_min_alerts is not None:
        current_user.auto_escalate_min_alerts = update.auto_escalate_min_alerts
    if update.auto_escalate_min_severity is not None:
        current_user.auto_escalate_min_severity = update.auto_escalate_min_severity
    for field in ("sla_due_dates_enabled", "auto_assign_new_alerts",
                  "sla_days_critical", "sla_days_high",
                  "sla_days_medium", "sla_days_low", "sla_days_info"):
        value = getattr(update, field)
        if value is not None:
            setattr(current_user, field, value)
    db.add(current_user)
    await db.commit()
    await db.refresh(current_user)
    return current_user


@router.post("/me/change-password", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("5/minute")
async def change_password(
    request: Request,
    response: Response,
    payload: PasswordChange,
    current_user: User = Depends(get_active_user),
    db: AsyncSession = Depends(get_async_db),
):
    """Change the current user's password after verifying the current one."""
    if current_user.hashed_password is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This account signs in with GitHub and has no password to change",
        )
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must differ from the current password",
        )
    current_user.hashed_password = get_password_hash(payload.new_password)
    # Ends every other session: older tokens carry the previous session_version.
    current_user.session_version = (current_user.session_version or 0) + 1
    db.add(current_user)
    db.add(
        AuditLog(
            user_id=current_user.id,
            action="password_changed",
            target_type="user",
            target_id=current_user.id,
        )
    )
    await db.commit()

    # Keep this browser signed in: re-issue its cookie at the new session version.
    if request.cookies.get("access_token"):
        response.set_cookie(
            key="access_token",
            value=create_access_token(
                data={"sub": current_user.email, "sv": current_user.session_version},
                expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
            ),
            httponly=True,
            secure=settings.environment == "production",
            samesite="lax",
            max_age=settings.access_token_expire_minutes * 60,
            path="/",
        )


@router.post("/verify-token")
async def verify_user_token(current_user: User = Depends(get_active_user)):
    """Verify if the current token is valid."""
    return {"valid": True, "user_id": current_user.id, "email": current_user.email}


@router.get("/providers")
async def auth_providers():
    """Which sign-in methods this deployment offers, so the login screen shows only usable ones."""
    return {"github": github_auth_service.is_configured}


@router.get("/github/login")
async def github_login():
    """Get GitHub OAuth authorization URL."""
    try:
        oauth_state = secrets.token_urlsafe(32)
        _store_github_state(oauth_state)
        auth_url = github_auth_service.get_authorization_url(oauth_state)
        return {"auth_url": auth_url}
    except ValueError as e:
        # A deployment without OAuth credentials is not a server fault.
        logger.warning("GitHub OAuth is not configured: %s", e)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub sign-in is not available on this deployment",
        ) from e
    except Exception as e:
        logger.error("Failed to generate GitHub auth URL: %s", type(e).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GitHub sign-in could not be started",
        ) from e


@router.get("/github/callback")
async def github_callback(code: str, state: str | None = None):
    """Handle GitHub OAuth callback and authenticate user."""
    from fastapi.responses import RedirectResponse
    try:
        if not state:
            raise HTTPException(status_code=400, detail="State parameter missing from GitHub callback")
        if not _consume_github_state(state):
            raise HTTPException(status_code=400, detail="Invalid state")
        # Complete GitHub OAuth flow with CSRF protection
        result = await github_auth_service.authenticate_user(code, state, state)
        if not result:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="GitHub authentication failed"
            )
        # Set token as httpOnly cookie instead of URL fragment
        access_token = result.get("access_token")
        if access_token:
            response = RedirectResponse(url="/app/", status_code=302)
            response.set_cookie(
                key="access_token",
                value=access_token,
                httponly=True,
                secure=True,
                samesite="lax",
                max_age=settings.access_token_expire_minutes * 60,
                path="/",
            )
            return response
        return RedirectResponse(url="/app/?github_error=1")
    except HTTPException:
        raise
    except Exception as e:
        logger.error("GitHub callback failed: %s", type(e).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GitHub sign-in could not be completed",
        ) from e


class WebhookIntegrationsUpdate(BaseModel):
    """Write-only notification endpoints; credentials are never serialized back."""

    slack_webhook_url: HttpUrl | None = None
    webhook_url: HttpUrl | None = None
    model_config = ConfigDict(extra="forbid")

    @field_validator("slack_webhook_url", "webhook_url")
    @classmethod
    def require_https(cls, value: HttpUrl | None) -> HttpUrl | None:
        if value is not None:
            validate_public_https_url(str(value))
        return value


@router.patch("/me/integrations", response_model=UserResponse)
async def update_my_integrations(
    payload: WebhookIntegrationsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db)
):
    """Update Slack/Webhook integration URLs for the current user."""
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(current_user, field, str(value) if value is not None else None)
    db.add(current_user)
    await db.commit()
    await db.refresh(current_user)
    return current_user


@router.post("/me/mfa/setup")
async def setup_mfa(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_async_db)):
    """Start MFA setup: store a pending secret and return its provisioning URI.

    MFA stays disabled until the first code verifies via /me/mfa/verify, so a
    user who abandons setup is never locked out of password sign-in.
    """
    import pyotp
    if current_user.mfa_enabled and current_user.mfa_secret:
        # Never hand the live TOTP secret back to a session: a stolen session
        # or API token would otherwise defeat MFA at sign-in and at disable.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="MFA is already enabled. Disable it with a current code before setting it up again.",
        )
    secret = pyotp.random_base32()
    current_user.mfa_secret = secret
    db.add(current_user)
    await db.commit()
    await db.refresh(current_user)
    totp = pyotp.TOTP(secret)
    return {
        "mfa_enabled": False,
        "provisioning_uri": totp.provisioning_uri(
            name=current_user.email, issuer_name="OneAlert"
        ),
    }


class MFAVerifyRequest(BaseModel):
    """Request body for MFA verification."""
    code: str


@router.post("/me/mfa/verify", response_model=bool)
async def verify_mfa(
    body: MFAVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
):
    """Verify a TOTP code; enables MFA on the first successful verification."""
    if not current_user.mfa_secret:
        return False
    if not verify_totp_once(current_user.id, current_user.mfa_secret, body.code):
        return False
    if not current_user.mfa_enabled:
        current_user.mfa_enabled = True
        db.add(current_user)
        await db.commit()
    return True


@router.post("/me/mfa/disable", response_model=bool)
async def disable_mfa(
    body: MFAVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
):
    """Disable MFA after confirming a current TOTP code. Clears the stored secret."""
    if not current_user.mfa_enabled or not current_user.mfa_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MFA is not enabled for this account",
        )
    if not verify_totp_once(current_user.id, current_user.mfa_secret, body.code):
        return False
    current_user.mfa_enabled = False
    current_user.mfa_secret = None
    db.add(current_user)
    db.add(
        AuditLog(
            user_id=current_user.id,
            action="mfa_disabled",
            target_type="user",
            target_id=current_user.id,
        )
    )
    await db.commit()
    return True


def _apply_audit_filters(scope, user, from_date, to_date):
    """Apply optional user-email and timestamp-range filters to an audit-log scope."""
    if user:
        escaped = user.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        matching_ids = select(User.id).where(User.email.ilike(f"%{escaped}%", escape="\\"))
        scope = scope & AuditLog.user_id.in_(matching_ids)
    if from_date:
        scope = scope & (AuditLog.timestamp >= from_date)
    if to_date:
        scope = scope & (AuditLog.timestamp <= to_date)
    return scope


@router.get("/audit-logs")
async def get_audit_logs(
    action: str | None = Query(None, max_length=100),
    user: str | None = Query(None, max_length=255),
    from_date: datetime | None = Query(None),
    to_date: datetime | None = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
):
    """Admin: Get audit logs scoped to the admin's organization, with action/user/date filtering and pagination."""
    if not current_user.role or current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")

    # Scope audit logs to admin's org members (or just their own if no org)
    if current_user.org_id:
        org_user_ids = (await db.execute(
            select(User.id).where(User.org_id == current_user.org_id)
        )).scalars().all()
        scope = AuditLog.user_id.in_(org_user_ids)
    else:
        scope = AuditLog.user_id == current_user.id
    if action:
        escaped = action.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        scope = scope & (AuditLog.action.ilike(f"%{escaped}%", escape="\\"))
    scope = _apply_audit_filters(scope, user, from_date, to_date)

    total = (await db.execute(
        select(func.count()).select_from(AuditLog).where(scope)
    )).scalar_one()
    result = await db.execute(
        select(AuditLog)
        .where(scope)
        .order_by(AuditLog.timestamp.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    logs = result.scalars().all()
    return {
        "total": total,
        "logs": [
            {
                "id": log.id,
                "user_id": log.user_id,
                "action": log.action,
                "target_type": log.target_type,
                "target_id": log.target_id,
                "detail": log.detail,
                "timestamp": log.timestamp.isoformat() if log.timestamp else None
            }
            for log in logs
        ],
    }


AUDIT_EXPORT_LIMIT = 5000


@router.get("/audit-logs/export")
async def export_audit_logs(
    action: str | None = Query(None, max_length=100),
    user: str | None = Query(None, max_length=255),
    from_date: datetime | None = Query(None),
    to_date: datetime | None = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
):
    """Admin: export org audit logs as CSV (same scoping/filter as the list, max 5000 rows)."""
    if not current_user.role or current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")

    if current_user.org_id:
        org_user_ids = (await db.execute(
            select(User.id).where(User.org_id == current_user.org_id)
        )).scalars().all()
        scope = AuditLog.user_id.in_(org_user_ids)
    else:
        scope = AuditLog.user_id == current_user.id
    if action:
        escaped = action.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        scope = scope & (AuditLog.action.ilike(f"%{escaped}%", escape="\\"))
    scope = _apply_audit_filters(scope, user, from_date, to_date)

    result = await db.execute(
        select(AuditLog, User.email)
        .join(User, AuditLog.user_id == User.id)
        .where(scope)
        .order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())
        .limit(AUDIT_EXPORT_LIMIT + 1)
    )
    rows = result.all()
    if len(rows) > AUDIT_EXPORT_LIMIT:
        raise HTTPException(status_code=422, detail=(
            f'The audit export exceeds {AUDIT_EXPORT_LIMIT} matching entries. '
            'Narrow the action, user or date filters. No partial CSV was created.'))

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "timestamp", "user_email", "action", "target_type", "target_id", "detail"])
    def spreadsheet_text(value):
        # Quoting alone does not prevent spreadsheet formula interpretation.
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    for log, email in rows:
        writer.writerow([spreadsheet_text(value) for value in [
            log.id,
            log.timestamp.isoformat() if log.timestamp else "",
            email,
            log.action,
            log.target_type or "",
            log.target_id if log.target_id is not None else "",
            log.detail or "",
        ]])
    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=audit-logs.csv"},
    )
