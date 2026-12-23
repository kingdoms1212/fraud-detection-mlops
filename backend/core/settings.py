"""환경 변수를 앱을 만들 때 한 번 읽는다."""

import os
from dataclasses import dataclass
from pathlib import Path

AUTH_METHODS = ("PASS_MOCK", "EMAIL_OTP", "PASSKEY")


@dataclass(frozen=True)
class Settings:
    auth_method: str
    demo_scorer: bool
    mlflow_tracking_uri: str
    model_artifacts: Path
    model_timeout: float
    model_max_waiting: int
    model_rollout_enabled: bool

    @classmethod
    def from_env(cls):
        method = os.getenv("FRAUDOPS_AUTH_METHOD", "PASS_MOCK")
        if method not in AUTH_METHODS:
            raise ValueError("FRAUDOPS_AUTH_METHOD must be PASS_MOCK, EMAIL_OTP or PASSKEY")
        return cls(
            auth_method=method,
            demo_scorer=os.getenv("FRAUDOPS_DEMO_SCORER") == "1",
            mlflow_tracking_uri=os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"),
            model_artifacts=Path(os.getenv("FRAUDOPS_MODEL_ARTIFACTS", "pipelines/training/artifacts/models")),
            model_timeout=float(os.getenv("FRAUDOPS_MODEL_TIMEOUT_SECONDS", "3")),
            model_max_waiting=int(os.getenv("FRAUDOPS_MODEL_MAX_WAITING", "20")),
            model_rollout_enabled=os.getenv("FRAUDOPS_MODEL_ROLLOUT_ENABLED") == "1",
        )
