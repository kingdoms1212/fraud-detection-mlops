from typing import Annotated

from fastapi import APIRouter, Header, Request

from backend.core.errors import Unavailable
from backend.core.security import KEY_PATTERN
from backend.features.model_rollout import service


def build_router(database, admin, admin_sessions, *, enabled: bool) -> APIRouter:
    router = APIRouter(prefix="/admin/models/transitions")

    @router.get("", dependencies=[admin])
    def admin_model_transitions():
        if not enabled:
            return {"enabled": False, "items": []}
        with database.engine.connect() as db:
            return {"enabled": True, "items": service.history(db)}

    @router.post("", status_code=202)
    def admin_request_model_transition(request: Request, payload: service.TransitionRequest,
                                       idempotency_key: Annotated[str, Header(pattern=KEY_PATTERN)]):
        if not enabled:
            raise Unavailable("Model transitions are disabled")
        actor = admin_sessions.require_session(request)["username"]
        return service.submit(database.engine, idempotency_key, actor, payload)

    return router
