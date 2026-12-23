from fastapi import APIRouter

from backend.features.scoring.scorer import MLflowScorer


def build_router(scorer, admin) -> APIRouter:
    router = APIRouter(dependencies=[admin])

    @router.get("/admin/models/current")
    def admin_current_model():
        if isinstance(scorer, MLflowScorer):
            return scorer.model_info()
        return {"model_name": "fraud-model", "registry_version": None, "challenger_version": None, "serving": None}

    return router
