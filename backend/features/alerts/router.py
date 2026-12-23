from typing import Annotated

from fastapi import APIRouter, Query

from backend.core.database import iso
from backend.features.alerts import repository


def serialize_alert(alert):
    return {
        **alert,
        "risk_score": float(alert.risk_score * 100) if alert.risk_score is not None else None,
        "created_at": iso(alert.created_at),
        "read_at": iso(alert.read_at),
    }


def build_router(database, admin) -> APIRouter:
    router = APIRouter(prefix="/admin/alerts", dependencies=[admin])

    @router.get("")
    def admin_alerts(
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        before_id: int | None = None,
        unread_only: bool = True,
    ):
        alerts = repository.list_alerts(database, limit, before_id, unread_only)
        return {
            "items": [serialize_alert(alert) for alert in alerts],
            "next_before_id": alerts[-1].alert_id if len(alerts) == limit else None,
        }

    @router.post("/{alert_id}/read")
    def read_admin_alert(alert_id: int):
        return serialize_alert(repository.read_alert(database, alert_id))

    return router
