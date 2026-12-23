from fastapi import APIRouter
from sqlalchemy import select

from backend.core.tables import (
    alert_reads, challenges, email_payment_codes, fraud_labels, passkey_credentials, passkey_registrations,
    passkey_transactions, transaction_review_signals,
)


def build_router(database, auth_method, require_policy) -> APIRouter:
    router = APIRouter(prefix="/health")

    @router.get("")
    def health():
        return {"status": "ok"}

    @router.get("/ready")
    def ready():
        # 필요한 테이블을 실제로 읽어 본다. 마이그레이션이 빠졌으면 503
        with database.engine.connect() as db:
            require_policy(db)
            db.execute(select(challenges.c.challenge_id).limit(1))
            db.execute(select(alert_reads.c.alert_id).limit(1))
            db.execute(select(fraud_labels.c.transaction_id, fraud_labels.c.is_fraud, fraud_labels.c.labeled_at).limit(1))
            db.execute(select(transaction_review_signals.c.transaction_id).limit(1))
            db.execute(select(passkey_transactions.c.transaction_id).limit(1))
            if auth_method == "PASSKEY":
                db.execute(select(passkey_credentials.c.credential_hash).limit(1))
                db.execute(select(passkey_registrations.c.request_id).limit(1))
            if auth_method == "EMAIL_OTP":
                db.execute(select(email_payment_codes.c.challenge_id).limit(1))
        return {"database": "ready"}

    return router
