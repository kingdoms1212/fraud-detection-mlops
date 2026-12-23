"""결제 인증 상태 규칙을 DB 없이 확인한다."""

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from backend.features.payments import auth_state

START = datetime(2026, 12, 23, 9, 0)
MINUTE = timedelta(minutes=1)


def attempt(expires_at, status="PENDING"):
    return SimpleNamespace(expires_at=expires_at, status=status)


FIRST = attempt(START + 3 * MINUTE)
SECOND = attempt(START + 6 * MINUTE)


@pytest.mark.parametrize(("status", "attempts", "minutes", "expected"), [
    ("AUTH_REQUIRED", [FIRST], 2.9, None),
    ("AUTH_REQUIRED", [FIRST], 3, (True, "AUTH_RETRY_AVAILABLE", True)),
    ("AUTH_RETRY_AVAILABLE", [attempt(FIRST.expires_at, "EXPIRED")], 5, (False, "AUTH_RETRY_AVAILABLE", False)),
    ("AUTH_RETRY_AVAILABLE", [attempt(FIRST.expires_at, "EXPIRED")], 6, (False, "BLOCKED", True)),
    ("AUTH_REQUIRED", [FIRST], 6, (True, "BLOCKED", True)),
    ("AUTH_REQUIRED", [attempt(FIRST.expires_at, "EXPIRED"), SECOND], 6, (True, "BLOCKED", True)),
    ("PROCEED", [FIRST], 10, None),
    ("HELD", [], 10, None),
])
def test_expiry(status, attempts, minutes, expected):
    assert auth_state.expiry(status, attempts, START + minutes * MINUTE) == expected


@pytest.mark.parametrize(("minutes", "expected"), [(3, 6), (4, 6), (5.5, 6), (6, None)])
def test_retry_never_outlives_the_retry_window(minutes, expected):
    result = auth_state.retry_expires_at([FIRST], START + minutes * MINUTE)
    assert result == (None if expected is None else START + expected * MINUTE)


def test_method_and_reason_names():
    assert auth_state.reason_for(auth_state.method_for(None), "REQUIRED") == "PASS_REQUIRED"
    assert auth_state.reason_for(auth_state.method_for("fraudops-email-demo"), "RETRY") == "EMAIL_OTP_RETRY"
    assert auth_state.reason_for(auth_state.method_for("fraudops-demo"), "EXPIRED") == "PASSKEY_EXPIRED"
