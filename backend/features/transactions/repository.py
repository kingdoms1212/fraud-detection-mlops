"""관리자용 거래 목록과 검토 정보 조회."""

from sqlalchemy import select

from backend.core.tables import fraud_labels, predictions, transaction_review_signals, transactions


def list_ids(db, limit, before_id, *, review_only=False):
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
