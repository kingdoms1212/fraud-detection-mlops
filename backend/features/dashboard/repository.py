from sqlalchemy import func, select

from backend.core.tables import alert_reads, decisions, fraud_labels, predictions
from backend.features.alerts.repository import TRANSACTION_ALERT

HIGH_RISK_BLOCK = (decisions.c.response_status == "BLOCKED") & (decisions.c.reason == "HIGH_RISK")


def daily_totals(database, start_utc, end_utc):
    decisions_today = (decisions.c.decided_at >= start_utc) & (decisions.c.decided_at < end_utc)
    risk_count = select(func.count(predictions.c.transaction_id.distinct())).select_from(
        decisions.join(predictions)
    ).where(decisions_today, decisions.c.reason.in_(
        ("RISK_SIGNAL", "PASS_REQUIRED", "PASSKEY_REQUIRED", "EMAIL_OTP_REQUIRED", "HIGH_RISK"),
    ))
    confirmed_count = select(func.count(fraud_labels.c.labeled_at)).where(
        fraud_labels.c.is_fraud == 1, fraud_labels.c.labeled_at >= start_utc,
        fraud_labels.c.labeled_at < end_utc,
    )
    blocked_count = select(func.count(predictions.c.transaction_id.distinct())).select_from(
        decisions.join(predictions)
    ).where(decisions_today, HIGH_RISK_BLOCK)
    unread_count = select(func.count()).select_from(decisions.outerjoin(alert_reads)).where(
        TRANSACTION_ALERT, alert_reads.c.read_at.is_(None),
    )
    query = select(
        risk_count.scalar_subquery().label("risk_detected_count"),
        confirmed_count.scalar_subquery().label("confirmed_fraud_count"),
        blocked_count.scalar_subquery().label("high_risk_blocked_count"),
        unread_count.scalar_subquery().label("unread_alert_count"),
    )
    latest_decisions = select(func.max(decisions.c.decision_id).label("decision_id")).select_from(
        decisions.join(predictions)
    ).where(decisions_today).group_by(predictions.c.transaction_id).subquery()
    status_query = select(decisions.c.response_status, func.count()).select_from(
        decisions.join(latest_decisions, decisions.c.decision_id == latest_decisions.c.decision_id)
    ).group_by(decisions.c.response_status)
    with database.engine.connect() as db:
        totals = dict(db.execute(query).mappings().one())
        status_counts = {status: count for status, count in db.execute(status_query)}
    totals["decision_counts"] = {
        "PROCEED": status_counts.get("PROCEED", 0),
        "AUTH_REQUIRED": status_counts.get("AUTH_REQUIRED", 0) + status_counts.get("AUTH_RETRY_AVAILABLE", 0),
        "BLOCKED": status_counts.get("BLOCKED", 0),
        "HELD": status_counts.get("HELD", 0),
    }
    return totals
