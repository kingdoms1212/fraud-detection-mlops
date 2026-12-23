"""결제 인증의 다음 상태 규칙. 시각과 현재 상태만 받아 결과를 돌려주고, 저장·행 잠금은 호출하는 쪽이 한다.

    AUTH_REQUIRED ─ 인증 성공 → PROCEED
                  ├ 인증 실패 → BLOCKED
                  ├ 인증 서비스 장애(모의 PASS) → HELD
                  └ 3분 만료 → AUTH_RETRY_AVAILABLE ─ 3분 안에 재시도 → AUTH_REQUIRED(2차)
                                                    └ 지나면 → BLOCKED
"""

from datetime import timedelta
from typing import NamedTuple

EMAIL_DEMO_ACCOUNT = "fraudops-email-demo"
CHALLENGE_LIFETIME = timedelta(minutes=3)
RETRY_WINDOW = timedelta(minutes=3)
REASON_PREFIX = {"PASS_MOCK": "PASS", "PASSKEY": "PASSKEY", "EMAIL_OTP": "EMAIL_OTP"}
OUTCOMES = {"VERIFIED": "PROCEED", "FAILED": "BLOCKED", "UNAVAILABLE": "HELD"}


class Expiry(NamedTuple):
    close_challenge: bool
    status: str
    changed: bool


def method_for(account_id):
    if account_id is None:
        return "PASS_MOCK"
    return "EMAIL_OTP" if account_id == EMAIL_DEMO_ACCOUNT else "PASSKEY"


def reason_for(method, event):
    return f"{REASON_PREFIX[method]}_{event}"


def expiry(status, attempts, now) -> Expiry | None:
    """만료로 바뀔 상태. 바뀔 것이 없으면 None."""
    if not attempts or status not in {"AUTH_REQUIRED", "AUTH_RETRY_AVAILABLE"}:
        return None
    latest = attempts[-1]
    if latest.expires_at > now:
        return None
    can_retry = len(attempts) == 1 and now < attempts[0].expires_at + RETRY_WINDOW
    next_status = "AUTH_RETRY_AVAILABLE" if can_retry else "BLOCKED"
    return Expiry(latest.status == "PENDING", next_status, next_status != status)


def retry_expires_at(attempts, now):
    """2차 인증의 만료 시각. 재시도 가능 시간이 지났으면 None."""
    expires_at = min(now + CHALLENGE_LIFETIME, attempts[0].expires_at + RETRY_WINDOW)
    return expires_at if expires_at > now else None
