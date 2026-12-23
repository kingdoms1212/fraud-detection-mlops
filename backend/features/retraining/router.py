from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi import Path as PathParameter

from backend.core.errors import Invalid
from backend.core.security import KEY_PATTERN
from backend.features.retraining.schemas import RegistrationRequest, RetrainingRequest
from backend.features.transactions import repository as transactions


def build_router(database, airflow, admin, session_admin) -> APIRouter:
    router = APIRouter(prefix="/admin", dependencies=[admin])

    def validate_selection(ids):
        with database.engine.connect() as db:
            reviews = transactions.review_details(db, ids)
        if any(not transactions.is_confirmed(reviews.get(tx_id)) for tx_id in ids):
            raise Invalid("Select only confirmed transactions")

    @router.post("/retraining/requests", status_code=202)
    def request_retraining(payload: RetrainingRequest, idempotency_key: Annotated[str, Header(pattern=KEY_PATTERN)]):
        return airflow.submit(idempotency_key, payload, validate_selection)

    @router.get("/retraining/requests")
    def retraining_requests():
        return airflow.list_runs()

    @router.get("/retraining/requests/{key}")
    def retraining_request(key: Annotated[str, PathParameter(pattern=KEY_PATTERN)]):
        return airflow.get_run(key)

    @router.post("/retraining/requests/{key}/registration", status_code=202)
    def register_candidate(key: Annotated[str, PathParameter(pattern=KEY_PATTERN)], payload: RegistrationRequest,
                           actor: Annotated[dict[str, str], Depends(session_admin)]):
        return airflow.register(key, actor["username"], payload.reason)

    @router.get("/monitoring/drift")
    def admin_drift_report():
        return airflow.get_drift_report()

    return router
