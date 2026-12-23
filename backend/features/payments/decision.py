"""위험 점수와 현재 정책으로 결제 처리를 정한다. DB·HTTP 를 쓰지 않는다."""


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
