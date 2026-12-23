"""앱 조립. 업무 규칙은 features/ 에 있고 여기서는 연결만 한다."""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request

from backend.core import health
from backend.core.database import Database, mysql_engine
from backend.core.errors import Unauthorized, install_error_handlers
from backend.core.security import require_key
from backend.core.settings import Settings
from backend.features.admin_auth import router as admin_auth
from backend.features.alerts import router as alerts
from backend.features.dashboard import router as dashboard
from backend.features.model_rollout import router as model_rollout
from backend.features.payments import router as payments
from backend.features.payments.auth.email_otp import EmailOTP
from backend.features.payments.auth.flow import PaymentAuthFlow
from backend.features.payments.auth.passkey import Passkeys
from backend.features.payments.service import PaymentService
from backend.features.policy import router as policy
from backend.features.policy.service import require_current_policy
from backend.features.retraining import router as retraining
from backend.features.retraining.airflow import AirflowRetraining
from backend.features.scoring import router as scoring
from backend.features.scoring.scorer import DemoScorer, MLflowScorer
from backend.features.transactions import router as transactions


def build_scorer(settings):
    if settings.demo_scorer:
        return DemoScorer()
    return MLflowScorer(settings.mlflow_tracking_uri, settings.model_artifacts, timeout=settings.model_timeout,
                        max_waiting=settings.model_max_waiting)


def create_app(*, database=None, scorer=None, admin_sessions=None, airflow=None):
    settings = Settings.from_env()
    database = database if database is not None else Database(mysql_engine())
    airflow = airflow if airflow is not None else AirflowRetraining()
    scorer = scorer if scorer is not None else build_scorer(settings)
    flow = PaymentAuthFlow(database)
    payment_service = PaymentService(database, scorer, flow)
    passkeys = Passkeys.from_env(flow) if settings.auth_method == "PASSKEY" else None
    email_otp = EmailOTP(flow) if settings.auth_method == "EMAIL_OTP" else None

    @asynccontextmanager
    async def lifespan(_):
        yield
        if hasattr(scorer, "close"):
            scorer.close()
        database.engine.dispose()

    app = FastAPI(title="fraud-detection-mlops backend", lifespan=lifespan)
    install_error_handlers(app)

    if admin_sessions is None:
        admin = Depends(require_key("FRAUDOPS_ADMIN_KEY"))
    else:
        admin = Depends(admin_sessions.require_session)
        app.include_router(admin_auth.build_router(admin_sessions))

        @app.middleware("http")
        async def prevent_admin_caching(request: Request, call_next):
            response = await call_next(request)
            if request.url.path.startswith("/admin/"):
                response.headers["Cache-Control"] = "no-store"
            return response

    def session_admin(request: Request):
        if admin_sessions is None:
            raise Unauthorized("Admin session required")
        return admin_sessions.require_session(request)

    for router in (
        health.build_router(database, settings.auth_method, require_current_policy),
        payments.build_router(payment_service, flow, email_otp=email_otp, passkeys=passkeys),
        policy.build_router(database, session_admin),
        retraining.build_router(database, airflow, admin, session_admin),
        scoring.build_router(scorer, admin),
        model_rollout.build_router(database, admin, admin_sessions,
                                   enabled=settings.model_rollout_enabled and admin_sessions is not None),
        transactions.build_router(database, payment_service, flow, admin),
        alerts.build_router(database, admin),
        dashboard.build_router(database, admin),
    ):
        app.include_router(router)
    return app


app = create_app()
