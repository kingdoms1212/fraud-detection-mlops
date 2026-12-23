"""모의 PASS 인증. 외부 인증 결과를 시연 키로 전달받는다."""

from backend.features.payments.repository import missing_payment


class PassMock:
    def __init__(self, flow):
        self.flow = flow

    def complete(self, transaction_id, challenge_id, outcome):
        with self.flow.database.engine.begin() as db:
            snapshot = self.flow.lock_current(db, transaction_id)
            if not snapshot.attempts or snapshot.attempts[-1].challenge_id != challenge_id:
                raise missing_payment()
            if snapshot.attempts[-1].status != "PENDING" or snapshot.decision.response_status != "AUTH_REQUIRED":
                return snapshot
            return self.flow.resolve(db, transaction_id, snapshot, outcome.upper())
