"""One-time use for TOTP codes.

A TOTP code stays valid for its whole time window, so an observed code (shoulder
surfing, a proxy log, a phishing relay) could be replayed for sign-in or to
disable MFA. Remember accepted codes per user until they can no longer verify.
State is per process, which still blocks the replay against the same instance.
"""

import threading
import time

import pyotp

_USED_TTL_SECONDS = 120
_used: dict[tuple[int, str], float] = {}
_lock = threading.Lock()


def verify_totp_once(user_id: int, secret: str, code: str, valid_window: int = 0) -> bool:
    """Return True only for a valid code that this user has not already spent."""
    if not isinstance(code, str) or not pyotp.TOTP(secret).verify(code, valid_window=valid_window):
        return False
    now = time.monotonic()
    key = (user_id, code)
    with _lock:
        for stale in [k for k, expires in _used.items() if expires <= now]:
            del _used[stale]
        if key in _used:
            return False
        _used[key] = now + _USED_TTL_SECONDS
    return True
