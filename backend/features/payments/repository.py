"""결제 테이블 읽기·쓰기. 트랜잭션 범위와 상태 규칙은 service·auth 쪽이 정한다."""

from typing import NamedTuple
from uuid import uuid4

from sqlalchemy import insert, select, update
from sqlalchemy.engine.row import RowMapping

from backend.core.errors import Conflict, NotFound
from backend.core.tables import (
    challenges, decisions, passkey_transactions, predictions, transaction_review_signals, transactions,
)
from backend.features.payments.auth_state import method_for


class PaymentSnapshot(NamedTuple):
    prediction: RowMapping
    decision: RowMapping
    attempts: list[RowMapping]
    passkey: RowMapping | None

    @property
    def authentication_method(self):
        return method_for(self.passkey.account_id if self.passkey is not None else None)


def missing_payment():
    return NotFound("Transaction or challenge not found")


def snapshots(db, transaction_ids):
    """거래별 최신 판정 상태. 거래 수와 상관없이 쿼리 4개로 읽는다."""
    if not transaction_ids:
        return {}
    rows = db.execute(select(predictions).where(predictions.c.transaction_id.in_(transaction_ids))
                      .order_by(predictions.c.prediction_id)).mappings()
    latest = {row.transaction_id: row for row in rows}  # 재판정하면 예측이 여러 개라 마지막 것을 쓴다
    prediction_ids = [row.prediction_id for row in latest.values()]
    rows = db.execute(select(decisions).where(decisions.c.prediction_id.in_(prediction_ids))
                      .order_by(decisions.c.decision_id)).mappings()
    decision = {row.prediction_id: row for row in rows}
    attempts = {prediction_id: [] for prediction_id in prediction_ids}
    for row in db.execute(select(challenges).where(challenges.c.prediction_id.in_(prediction_ids))
                          .order_by(challenges.c.attempt)).mappings():
        attempts[row.prediction_id].append(row)
    owners = {row.transaction_id: row for row in db.execute(
        select(passkey_transactions).where(passkey_transactions.c.transaction_id.in_(transaction_ids))
    ).mappings()}
    return {
        transaction_id: PaymentSnapshot(prediction, decision[prediction.prediction_id],
                                        attempts[prediction.prediction_id], owners.get(transaction_id))
        for transaction_id, prediction in latest.items()
    }


def snapshot(db, transaction_id):
    current = snapshots(db, [transaction_id]).get(transaction_id)
    if current is None:
        raise missing_payment()
    return current


def lock(db, transaction_id, account_id=None, *, as_admin=False):
    """거래 행을 잠그고 현재 상태를 읽는다. 다른 계정의 거래는 없는 거래와 같게 응답한다."""
    row = db.execute(
        select(transactions.c.transaction_id)
        .where(transactions.c.transaction_id == transaction_id).with_for_update()
    ).one_or_none()
    if row is None:
        raise missing_payment()
    current = snapshot(db, transaction_id)
    owner = current.passkey.account_id if current.passkey is not None else None
    if not as_admin and owner != account_id:
        raise missing_payment()
    return current


def find(db, key, payload):
    row = db.execute(select(transactions).where(transactions.c.idempotency_key == key)).mappings().one_or_none()
    if row is None:
        return None
    if (row.amount, row.currency, row.model_features) != payload:
        raise Conflict("Idempotency key already used for another request")
    return row.transaction_id


def payload(db, transaction_id):
    row = db.execute(select(transactions).where(transactions.c.transaction_id == transaction_id)).mappings().one()
    return row.amount, row.currency, row.model_features


def has_review_signal(db, transaction_id):
    return db.execute(select(transaction_review_signals.c.transaction_id)
                      .where(transaction_review_signals.c.transaction_id == transaction_id)).first() is not None


def add_transaction(db, key, payload):
    amount, currency, features = payload
    return db.execute(insert(transactions).values(
        idempotency_key=key, amount=amount, currency=currency, model_features=features,
    )).inserted_primary_key[0]


def add_prediction(db, transaction_id, score, now):
    prediction_id = db.execute(insert(predictions).values(
        transaction_id=transaction_id, risk_score=score.value, model_version=score.version,
        prediction_status=score.reason,
    )).inserted_primary_key[0]
    if score.review_reasons and not has_review_signal(db, transaction_id):
        db.execute(insert(transaction_review_signals).values(
            transaction_id=transaction_id, model_version=score.version,
            reasons=list(score.review_reasons), detected_at=now,
        ))
    return prediction_id


def add_decision(db, prediction_id, status, reason, policy_version, now):
    db.execute(insert(decisions).values(
        prediction_id=prediction_id, response_status=status, reason=reason, policy_version=policy_version,
        decided_at=now,
    ))


def add_owner(db, transaction_id, account_id, challenge):
    # The existing ownership table also scopes demo email checkouts.
    db.execute(insert(passkey_transactions).values(
        transaction_id=transaction_id, account_id=account_id, challenge=challenge,
    ))


def set_passkey_challenge(db, transaction_id, challenge):
    db.execute(update(passkey_transactions).where(passkey_transactions.c.transaction_id == transaction_id)
               .values(challenge=challenge))


def add_challenge(db, prediction_id, attempt, expires_at):
    db.execute(insert(challenges).values(
        challenge_id=uuid4().hex, prediction_id=prediction_id, attempt=attempt,
        status="PENDING", expires_at=expires_at,
    ))


def close_challenge(db, challenge_id, status, now):
    db.execute(update(challenges).where(challenges.c.challenge_id == challenge_id)
               .values(status=status, resolved_at=now))
