from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from backend.core.errors import NotFound
from backend.core.tables import alert_reads, decisions, predictions

TRANSACTION_ALERT = (decisions.c.response_status == "BLOCKED") & decisions.c.reason.in_(
    ("HIGH_RISK", "EMAIL_OTP_FAILED", "EMAIL_OTP_EXPIRED"),
)


def alert_query():
    return (
        select(
            decisions.c.decision_id.label("alert_id"), predictions.c.transaction_id,
            predictions.c.risk_score, decisions.c.reason, decisions.c.response_status.label("status"),
            decisions.c.decided_at.label("created_at"), alert_reads.c.read_at,
        )
        .select_from(decisions.join(predictions).outerjoin(alert_reads))
        .where(TRANSACTION_ALERT)
    )


def list_alerts(database, limit, before_id, unread_only):
    query = alert_query()
    if unread_only:
        query = query.where(alert_reads.c.read_at.is_(None))
    if before_id is not None:
        query = query.where(decisions.c.decision_id < before_id)
    with database.engine.connect() as db:
        return db.execute(query.order_by(decisions.c.decision_id.desc()).limit(limit)).mappings().all()


def read_alert(database, alert_id):
    query = alert_query().where(decisions.c.decision_id == alert_id)
    try:
        with database.engine.begin() as db:
            alert = db.execute(query).mappings().one_or_none()
            if alert is None:
                raise NotFound("Alert not found")
            if alert.read_at is not None:
                return alert
            db.execute(insert(alert_reads).values(alert_id=alert_id, read_at=database.clock()))
            return db.execute(query).mappings().one()
    except IntegrityError:
        # Another request may have marked this alert as read after our SELECT.
        with database.engine.connect() as db:
            alert = db.execute(query).mappings().one_or_none()
        if alert is None or alert.read_at is None:
            raise
        return alert
