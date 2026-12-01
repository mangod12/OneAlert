"""A TOTP code can be spent once per user."""
import pyotp

from backend.services.totp_guard import verify_totp_once


def test_code_cannot_be_replayed():
    secret = pyotp.random_base32()
    code = pyotp.TOTP(secret).now()
    assert verify_totp_once(9001, secret, code) is True
    assert verify_totp_once(9001, secret, code) is False


def test_other_user_and_bad_code_are_independent():
    secret = pyotp.random_base32()
    code = pyotp.TOTP(secret).now()
    assert verify_totp_once(9002, secret, "000000") is False
    assert verify_totp_once(9002, secret, code) is True
    assert verify_totp_once(9003, secret, code) is True
