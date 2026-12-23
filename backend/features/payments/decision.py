"""위험 점수와 현재 정책으로 결제 처리를 정한다. DB·HTTP 를 쓰지 않는다."""


# 점수를 못 낸 일시적인 이유. 통화 미지원처럼 다시 해도 같은 결과인 것은 뺀다
TEMPORARY_FAILURES = frozenset({
    "MODEL_BUSY", "PREDICTION_TIMEOUT", "MODEL_UNAVAILABLE", "MODEL_LOAD_FAILED", "PREDICTION_FAILED",
    "INVALID_MODEL_SCORE",
})
# 관리자가 다시 판정해 추가 인증 구간이 나온 거래. 인증은 고객이 직접 다시 시도할 때 시작한다
CUSTOMER_AUTH_NEEDED = "CUSTOMER_AUTH_NEEDED"


def can_rejudge(reason, *, by_admin):
    return reason in TEMPORARY_FAILURES or (reason == CUSTOMER_AUTH_NEEDED and not by_admin)


def choose_action(score, policy):
    if score.value is None:
        return "HELD", score.reason
    points = score.value * 100
    if points >= policy.block:
        return "BLOCKED", "HIGH_RISK"
    if points >= policy.auth:
        return "AUTH_REQUIRED", "PASS_REQUIRED"
    if points >= policy.signal:
        return "PROCEED", "RISK_SIGNAL"
    return "PROCEED", "LOW_RISK"
