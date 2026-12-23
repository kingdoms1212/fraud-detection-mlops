"""관리자용 거래 목록과 검토 정보 조회."""

from sqlalchemy import select

from backend.core.tables import decisions, fraud_labels, predictions, transaction_review_signals, transactions

# 오판 종류 → (확정 라벨, 최종 판정)
MISTAKES = {"missed_fraud": (1, "PROCEED"), "blocked_normal": (0, "BLOCKED")}


def has_mistake(kind):
    """확정 라벨과 최종 판정이 어긋난 거래. 재판정하면 판정이 여러 개라 뒤에 다른 판정이 없는 것만 본다."""
    is_fraud, status = MISTAKES[kind]
    later, later_prediction = decisions.alias("later"), predictions.alias("later_prediction")
    has_later = select(later.c.decision_id).select_from(
        later.join(later_prediction, later.c.prediction_id == later_prediction.c.prediction_id)
    ).where(later_prediction.c.transaction_id == predictions.c.transaction_id,
            later.c.decision_id > decisions.c.decision_id).correlate(predictions, decisions).exists()
    return transactions.c.transaction_id.in_(
        select(predictions.c.transaction_id).select_from(decisions.join(predictions).join(
            fraud_labels, fraud_labels.c.transaction_id == predictions.c.transaction_id))
        .where(decisions.c.response_status == status, fraud_labels.c.is_fraud == is_fraud,
               fraud_labels.c.labeled_at.is_not(None), ~has_later)
    )


def list_ids(db, limit, before_id, *, review_only=False, mistake=None):
    query = select(transactions.c.transaction_id).where(
        select(predictions.c.prediction_id)
        .where(predictions.c.transaction_id == transactions.c.transaction_id).exists()
    )
    if before_id is not None:
        query = query.where(transactions.c.transaction_id < before_id)
    if review_only:
        query = query.where(
            select(transaction_review_signals.c.transaction_id)
            .where(transaction_review_signals.c.transaction_id == transactions.c.transaction_id).exists()
        )
    if mistake is not None:
        query = query.where(has_mistake(mistake))
    return db.execute(query.order_by(transactions.c.transaction_id.desc()).limit(limit)).scalars().all()


def review_details(db, transaction_ids):
    if not transaction_ids:
        return {}
    query = select(
        transactions.c.transaction_id, transaction_review_signals.c.reasons,
        transaction_review_signals.c.model_version.label("review_model_version"),
        transaction_review_signals.c.detected_at, fraud_labels.c.is_fraud, fraud_labels.c.labeled_at,
    ).select_from(
        transactions.outerjoin(transaction_review_signals).outerjoin(fraud_labels)
    ).where(transactions.c.transaction_id.in_(transaction_ids))
    return {row.transaction_id: row for row in db.execute(query).mappings()}


def is_confirmed(row):
    return row is not None and row.is_fraud in (0, 1) and row.labeled_at is not None
