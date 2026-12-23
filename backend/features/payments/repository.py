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


def snapshot(db, transaction_id):
    prediction = db.execute(
        select(predictions).where(predictions.c.transaction_id == transaction_id)
        .order_by(predictions.c.prediction_id.desc()).limit(1)
    ).mappings().one_or_none()
    if prediction is None:
        raise missing_payment()
    decision = db.execute(
        select(decisions).where(decisions.c.prediction_id == prediction.prediction_id)
        .order_by(decisions.c.decision_id.desc()).limit(1)
    ).mappings().one()
    attempts = db.execute(
        select(challenges).where(challenges.c.prediction_id == prediction.prediction_id)
        .order_by(challenges.c.attempt)
    ).mappings().all()
    owner = db.execute(
        select(passkey_transactions).where(passkey_transactions.c.transaction_id == transaction_id)
    ).mappings().one_or_none()
    return PaymentSnapshot(prediction, decision, attempts, owner)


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
    if score.review_reasons:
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
