import hashlib
import logging
from dataclasses import replace
from decimal import ROUND_DOWN, Decimal
from secrets import token_bytes
from typing import NamedTuple

from sqlalchemy.exc import IntegrityError

from backend.core.errors import Conflict
from backend.features.payments import auth_state, repository
from backend.features.payments.decision import CUSTOMER_AUTH_NEEDED, can_rejudge, choose_action
from backend.features.policy.service import policy_version, require_current_policy
from backend.features.scoring.scorer import Score

LOGGER = logging.getLogger(__name__)


class Judgement(NamedTuple):
    score: Score
    status: str
    reason: str
    policy_version: str


class PaymentService:
    def __init__(self, database, scorer, flow):
        self.database = database
        self.scorer = scorer
        self.flow = flow

    def submit(self, payment, idempotency_key, account_id, request_id):
        scope = idempotency_key if account_id is None else f"{account_id}\0{idempotency_key}"
        key = hashlib.sha256(scope.encode()).hexdigest()
        payload = (payment.amount, payment.currency, payment.features)
        with self.database.engine.connect() as db:
            transaction_id = repository.find(db, key, payload)
        if transaction_id is None:
            transaction_id = self._decide_new(key, payload, account_id, request_id)
        return transaction_id, self.flow.get(transaction_id, account_id)

    def rejudge(self, transaction_id, account_id=None, *, by_admin=False):
        """점수를 못 내 보류된 결제를 다시 판정한다. 이전 예측·판정은 지우지 않고 새 기록을 뒤에 붙인다."""
        before = self.flow.get(transaction_id, account_id, as_admin=by_admin)
        if before.decision.response_status != "HELD":
            return before
        if not can_rejudge(before.decision.reason, by_admin=by_admin):
            raise Conflict("This held payment cannot be scored again")
        owner = before.passkey.account_id if before.passkey is not None else None
        with self.database.engine.connect() as db:
            payload = repository.payload(db, transaction_id)
        judgement = self._judge(payload, owner)
        if judgement.score.value is None:
            LOGGER.warning("rejudge_held transaction_id=%s reason=%s", transaction_id, judgement.reason)
            return before
        if by_admin and judgement.status == "AUTH_REQUIRED":
            judgement = judgement._replace(status="HELD", reason=CUSTOMER_AUTH_NEEDED)
        with self.database.engine.begin() as db:
            current = self.flow.lock_current(db, transaction_id, account_id, as_admin=by_admin)
            if current.decision.decision_id != before.decision.decision_id:
                return current  # 점수를 내는 사이 다른 요청이 먼저 판정했다
            self._record(db, transaction_id, judgement)
            if judgement.status == "AUTH_REQUIRED" and auth_state.method_for(owner) == "PASSKEY":
                repository.set_passkey_challenge(db, transaction_id, token_bytes(32))
            return repository.snapshot(db, transaction_id)

    def _judge(self, payload, account_id):
        amount, currency, features = payload
        with self.database.engine.connect() as db:
            policy = require_current_policy(db)
        # 점수 계산 동안 DB 연결과 트랜잭션을 잡고 있지 않는다
        score = self.scorer.score(amount, features, currency=currency)
        if score.value is not None:
            score = replace(score, value=score.value.quantize(Decimal("0.000000001"), rounding=ROUND_DOWN))
        status, reason = choose_action(score, policy)
        if status == "AUTH_REQUIRED":
            reason = auth_state.reason_for(auth_state.method_for(account_id), "REQUIRED")
        return Judgement(score, status, reason, policy_version(policy))

    def _decide_new(self, key, payload, account_id, request_id):
        judgement = self._judge(payload, account_id)
        transaction_id = self._save(key, payload, judgement, account_id)
        if judgement.status == "HELD":
            LOGGER.warning("prediction_held request_id=%s transaction_id=%s reason=%s version=%s policy=%s",
                           request_id, transaction_id, judgement.reason, judgement.score.version,
                           judgement.policy_version)
        return transaction_id

    def _record(self, db, transaction_id, judgement):
        now = self.database.clock()
        prediction_id = repository.add_prediction(db, transaction_id, judgement.score, now)
        repository.add_decision(db, prediction_id, judgement.status, judgement.reason, judgement.policy_version, now)
        if judgement.status == "AUTH_REQUIRED":
            repository.add_challenge(db, prediction_id, 1, now + auth_state.CHALLENGE_LIFETIME)

    def _save(self, key, payload, judgement, account_id):
        try:
            with self.database.engine.begin() as db:
                transaction_id = repository.add_transaction(db, key, payload)
                if account_id is not None:
                    use_passkey = judgement.status == "AUTH_REQUIRED" and auth_state.method_for(account_id) == "PASSKEY"
                    repository.add_owner(db, transaction_id, account_id, token_bytes(32) if use_passkey else None)
                self._record(db, transaction_id, judgement)
                return transaction_id
        except IntegrityError:
            # 같은 Idempotency-Key 의 다른 요청이 먼저 저장된 경우
            with self.database.engine.connect() as db:
                existing = repository.find(db, key, payload)
            if existing is None:
                raise
            return existing
