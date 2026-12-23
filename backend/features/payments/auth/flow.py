"""인증 방식(PASS 모의·이메일·패스키)이 함께 쓰는 상태 전환. 모두 거래 행을 잠근 트랜잭션 안에서 실행한다."""

from secrets import token_bytes

from sqlalchemy import update

from backend.core.tables import email_payment_codes
from backend.features.payments import auth_state, repository


class PaymentAuthFlow:
    def __init__(self, database):
        self.database = database

    @property
    def clock(self):
        return self.database.clock

    def _expire(self, db, snapshot, now):
        prediction, decision, attempts, _ = snapshot
        change = auth_state.expiry(decision.response_status, attempts, now)
        if change is None:
            return
        latest = attempts[-1]
        method = snapshot.authentication_method
        if change.close_challenge:
            repository.close_challenge(db, latest.challenge_id, "EXPIRED", now)
        if change.changed:
            if change.status == "BLOCKED" and method == "EMAIL_OTP":
                db.execute(update(email_payment_codes).where(email_payment_codes.c.challenge_id == latest.challenge_id)
                           .values(code_digest=None))
            repository.add_decision(db, prediction.prediction_id, change.status,
                                    auth_state.reason_for(method, "EXPIRED"), decision.policy_version, now)

    def lock_current(self, db, transaction_id, account_id=None, *, as_admin=False):
        """거래를 잠그고 만료를 반영한 최신 상태."""
        snapshot = repository.lock(db, transaction_id, account_id, as_admin=as_admin)
        self._expire(db, snapshot, self.clock())
        return repository.snapshot(db, transaction_id)

    def get(self, transaction_id, account_id=None, *, as_admin=False):
        with self.database.engine.begin() as db:
            return self.lock_current(db, transaction_id, account_id, as_admin=as_admin)

    def get_many(self, transaction_ids):
        """관리자 목록용. 잠그지 않고 한 번에 읽고, 만료를 반영해야 하는 거래만 하나씩 잠가 갱신한다."""
        with self.database.engine.connect() as db:
            current = repository.snapshots(db, transaction_ids)
        now = self.clock()
        for transaction_id, snapshot in current.items():
            change = auth_state.expiry(snapshot.decision.response_status, snapshot.attempts, now)
            if change is not None and (change.close_challenge or change.changed):
                current[transaction_id] = self.get(transaction_id, as_admin=True)
        return current

    def retry(self, transaction_id, account_id=None):
        with self.database.engine.begin() as db:
            return self.start_retry(db, transaction_id, self.lock_current(db, transaction_id, account_id))

    def start_retry(self, db, transaction_id, snapshot):
        if snapshot.decision.response_status != "AUTH_RETRY_AVAILABLE":
            return snapshot
        now = self.clock()
        expires_at = auth_state.retry_expires_at(snapshot.attempts, now)
        if expires_at is None:
            self._expire(db, snapshot, now)
            return repository.snapshot(db, transaction_id)
        method = snapshot.authentication_method
        prediction_id = snapshot.prediction.prediction_id
        repository.add_challenge(db, prediction_id, 2, expires_at)
        if method == "PASSKEY":
            repository.set_passkey_challenge(db, transaction_id, token_bytes(32))
        repository.add_decision(db, prediction_id, "AUTH_REQUIRED", auth_state.reason_for(method, "RETRY"),
                                snapshot.decision.policy_version, now)
        return repository.snapshot(db, transaction_id)

    def resolve(self, db, transaction_id, snapshot, result):
        """인증 결과(VERIFIED·FAILED·UNAVAILABLE)를 반영한다. 확인하는 사이 만료됐으면 만료가 우선한다."""
        now = self.clock()
        latest = snapshot.attempts[-1]
        if latest.expires_at <= now:
            self._expire(db, snapshot, now)
        else:
            repository.close_challenge(db, latest.challenge_id, result, now)
            repository.add_decision(db, snapshot.prediction.prediction_id, auth_state.OUTCOMES[result],
                                    auth_state.reason_for(snapshot.authentication_method, result),
                                    snapshot.decision.policy_version, now)
        return repository.snapshot(db, transaction_id)
