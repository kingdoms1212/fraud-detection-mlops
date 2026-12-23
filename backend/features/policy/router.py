from typing import Annotated

from fastapi import APIRouter, Depends, Header

from backend.core.security import KEY_PATTERN
from backend.features.policy.service import PolicyChange, change_policy, policy_history


def build_router(database, policy_admin) -> APIRouter:
    router = APIRouter(prefix="/admin/policy")

    @router.get("", dependencies=[Depends(policy_admin)])
    def admin_score_policy():
        return policy_history(database.engine)

    @router.post("")
    def admin_change_policy(
        payload: PolicyChange,
        idempotency_key: Annotated[str, Header(pattern=KEY_PATTERN)],
        actor: Annotated[dict[str, str], Depends(policy_admin)],
    ):
        return change_policy(database, idempotency_key, actor["username"], payload)

    return router
