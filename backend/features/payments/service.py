import hashlib
import logging
from dataclasses import replace
from decimal import ROUND_DOWN, Decimal
from secrets import token_bytes

from sqlalchemy.exc import IntegrityError

from backend.features.payments import auth_state, repository
from backend.features.payments.decision import choose_action
from backend.features.policy.service import policy_version, require_current_policy

LOGGER = logging.getLogger(__name__)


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

    def _decide_new(self, key, payload, account_id, request_id):
        amount, currency, features = payload
        with self.database.engine.connect() as db:
            policy = require_current_policy(db)
        version = policy_version(policy)
        # 점수 계산 동안 DB 연결과 트랜잭션을 잡고 있지 않는다
        score = self.scorer.score(amount, features, currency=currency)
        if score.value is not None:
            score = replace(score, value=score.value.quantize(Decimal("0.000000001"), rounding=ROUND_DOWN))
        status, reason = choose_action(score, policy)
        if status == "AUTH_REQUIRED":
            reason = auth_state.reason_for(auth_state.method_for(account_id), "REQUIRED")
        transaction_id = self._save(key, payload, score, status, reason, version, account_id)
        if status == "HELD":
            LOGGER.warning("prediction_held request_id=%s transaction_id=%s reason=%s version=%s policy=%s",
                           request_id, transaction_id, reason, score.version, version)
        return transaction_id

    def _save(self, key, payload, score, status, reason, policy_version, account_id):
        now = self.database.clock()
        try:
            with self.database.engine.begin() as db:
                transaction_id = repository.add_transaction(db, key, payload)
                prediction_id = repository.add_prediction(db, transaction_id, score, now)
                repository.add_decision(db, prediction_id, status, reason, policy_version, now)
                needs_auth = status == "AUTH_REQUIRED"
                if account_id is not None:
                    use_passkey = needs_auth and auth_state.method_for(account_id) == "PASSKEY"
                    repository.add_owner(db, transaction_id, account_id, token_bytes(32) if use_passkey else None)
                if needs_auth:
                    repository.add_challenge(db, prediction_id, 1, now + auth_state.CHALLENGE_LIFETIME)
                return transaction_id
        except IntegrityError:
            # 같은 Idempotency-Key 의 다른 요청이 먼저 저장된 경우
            with self.database.engine.connect() as db:
                existing = repository.find(db, key, payload)
            if existing is None:
                raise
            return existing
