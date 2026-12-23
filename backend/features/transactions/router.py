from typing import Annotated, Literal

from fastapi import APIRouter, Query

from backend.core.database import iso
from backend.features.payments.schemas import serialize_payment
from backend.features.transactions import repository


def serialize_review(row):
    confirmed = repository.is_confirmed(row)
    return {
        "review_reasons": row.reasons if row is not None else [],
        "review_model_version": row.review_model_version if row is not None else None,
        "review_detected_at": iso(row.detected_at) if row is not None else None,
        "label_status": "confirmed" if confirmed else "pending",
        "is_fraud": bool(row.is_fraud) if confirmed else None,
        "labeled_at": iso(row.labeled_at) if confirmed else None,
    }


def build_router(database, payments, flow, admin) -> APIRouter:
    router = APIRouter(prefix="/admin/transactions", dependencies=[admin])

    @router.get("")
    def list_transactions(
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        before_id: int | None = None,
        review_only: bool = False,
        mistake: Literal["missed_fraud", "blocked_normal"] | None = None,
    ):
        with_review = review_only or mistake is not None
        with database.engine.connect() as db:
            ids = repository.list_ids(db, limit, before_id, review_only=review_only, mistake=mistake)
            reviews = repository.review_details(db, ids) if with_review else {}
        snapshots = flow.get_many(ids)
        return {
            "items": [
                {**serialize_payment(tx_id, snapshots[tx_id], show_challenge=False),
                 **(serialize_review(reviews.get(tx_id)) if with_review else {})}
                for tx_id in ids
            ],
            "next_before_id": ids[-1] if len(ids) == limit else None,
        }

    @router.get("/{transaction_id}")
    def admin_transaction(transaction_id: int, include_review: bool = False):
        payload = serialize_payment(transaction_id, flow.get(transaction_id, as_admin=True), show_challenge=False)
        if not include_review:
            return payload
        with database.engine.connect() as db:
            review = repository.review_details(db, [transaction_id]).get(transaction_id)
        return {**payload, **serialize_review(review)}

    @router.post("/{transaction_id}/rejudge")
    def rejudge_held_transaction(transaction_id: int):
        return serialize_payment(transaction_id, payments.rejudge(transaction_id, by_admin=True), show_challenge=False)

    return router
