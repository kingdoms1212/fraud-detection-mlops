from datetime import UTC, date, datetime, time, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Query

from backend.features.dashboard.repository import daily_totals

KST = timezone(timedelta(hours=9), name="KST")


def build_router(database, admin) -> APIRouter:
    router = APIRouter(dependencies=[admin])

    @router.get("/admin/dashboard")
    def admin_dashboard(day: Annotated[date | None, Query(gt=date.min, lt=date.max)] = None):
        if day is None:
            day = database.clock().replace(tzinfo=UTC).astimezone(KST).date()
        start_utc = datetime.combine(day, time.min, KST).astimezone(UTC).replace(tzinfo=None)
        return {
            "date": day.isoformat(),
            "timezone": "Asia/Seoul",
            **daily_totals(database, start_utc, start_utc + timedelta(days=1)),
        }

    return router
