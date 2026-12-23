"""재학습 결과의 후보 등록 승인과 드리프트 근거 재학습 요청."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from backend.core.database import Database
from backend.features.admin_auth.sessions import AdminSessions
from backend.features.retraining import airflow as module
from backend.features.scoring.scorer import DemoScorer
from backend.main import create_app

KEY = "b" * 32
REQUESTS = "/admin/retraining/requests"
REGISTER = f"{REQUESTS}/{KEY}/registration"
WINDOWS = {"baseline": {"start": "2026-12-01T00:00:00Z", "end": "2026-12-08T00:00:00Z", "rows": 5000},
           "current": {"start": "2026-12-15T00:00:00Z", "end": "2026-12-22T00:00:00Z", "rows": 5000}}


class FakeAirflow:
    """Airflow REST API 중 백엔드가 쓰는 부분만 흉내 낸다."""

    def __init__(self):
        self.runs, self.values, self.cleared, self.paused = {}, {}, [], set()

    def add(self, dag, run_id, state, value=None, conf=None):
        path = f"/api/v2/dags/{dag}/dagRuns/{run_id}"
        self.runs[path] = {"dag_run_id": run_id, "state": state, "conf": conf or {}}
        self.values[path] = value

    def __call__(self, path, *, token=None, body=None, allowed_status=()):
        if path.endswith("/clear"):
            self.cleared.append(path.removesuffix("/clear"))
            self.runs[self.cleared[-1]]["state"] = "queued"
            return {}
        if path.endswith("/xcomEntries/return_value"):
            return {"value": self.values[path.split("/taskInstances/")[0]]}
        if path.endswith("/dagRuns"):
            self.runs[f"{path}/{body['dag_run_id']}"] = {**body, "state": "queued"}
            return self.runs[f"{path}/{body['dag_run_id']}"]
        if "/dagRuns?" in path:
            prefix = path.split("?")[0] + "/"
            return {"dag_runs": [run for key, run in self.runs.items() if key.startswith(prefix)]}
        if "/dagRuns/" in path:
            return self.runs.get(path)
        return {"is_paused": path.rsplit("/", 1)[1] in self.paused}


@pytest.fixture
def admin(monkeypatch):
    fake = FakeAirflow()
    airflow = module.AirflowRetraining()
    monkeypatch.setattr(airflow, "_token", lambda: "token")
    monkeypatch.setattr(airflow, "_request", fake)
    sessions = AdminSessions("tester", "fixture-password", origins={"http://testserver"}, secure_cookie=False)
    app = create_app(database=Database(create_engine("sqlite://")), scorer=DemoScorer(), admin_sessions=sessions,
                     airflow=airflow)
    with TestClient(app) as client:
        client.post("/admin/login", json={"username": "tester", "password": "fixture-password"})
        yield client, fake


def finished_request(fake, approved=True):
    comparison = {"selected": "lightgbm" if approved else None, "approved": approved}
    fake.add("fraudops_retraining", f"fraudops-review-{KEY}", "success",
             {"state": "completed", "comparison": comparison},
             {"service_request": {"request_id": f"fraudops-review-{KEY}"}})


def test_admin_approval_starts_registration_once_and_reports_the_new_version(admin):
    client, fake = admin
    finished_request(fake)
    assert client.get(f"{REQUESTS}/{KEY}").json()["registration"] == {"state": "not_requested"}
    first = client.post(REGISTER, json={"reason": " 비교 결과 확인 "})
    assert first.status_code == 202
    assert first.json() == {"state": "queued", "approved_by": "tester", "reason": "비교 결과 확인"}
    assert client.post(REGISTER, json={"reason": "again"}).json() == first.json()
    path = f"{module.REGISTRATION_RUNS_PATH}/fraudops-register-{KEY}"
    assert fake.runs[path]["conf"] == {"request_id": f"fraudops-review-{KEY}", "candidate": "lightgbm",
                                       "approved_by": "tester", "reason": "비교 결과 확인"}
    fake.runs[path]["state"] = "success"
    fake.values[path] = {"state": "registered", "model_version": "2", "mlflow_run_id": "hidden"}
    done = client.get(f"{REQUESTS}/{KEY}").json()["registration"]
    assert done["result"] == {"state": "registered", "reason": None, "model_version": "2"}


def test_failed_registration_can_be_started_again(admin):
    client, fake = admin
    finished_request(fake)
    fake.add("fraudops_candidate_registration", f"fraudops-register-{KEY}", "failed")
    assert client.post(REGISTER, json={"reason": "retry"}).json()["state"] == "queued"
    assert len(fake.cleared) == 1


def test_rejected_or_unfinished_results_cannot_be_registered(admin):
    client, fake = admin
    assert client.post(REGISTER, json={"reason": "x"}).status_code == 404
    finished_request(fake, approved=False)
    assert "registration" not in client.get(f"{REQUESTS}/{KEY}").json()
    assert client.post(REGISTER, json={"reason": "x"}).status_code == 409


def drift(fake, run_id, level):
    fake.add("fraudops_drift_monitor", run_id, "success", {
        "schema_version": 1, "model_version": "1", **WINDOWS, "recall_trend": [],
        "distribution": [{"field": "risk_score", "method": "psi", "value": 0.3, "threshold": 0.1,
                          "state": "drifted", "level": level}]})


def test_drift_report_above_the_action_level_can_start_retraining(admin):
    client, fake = admin
    headers = {"Idempotency-Key": KEY}
    body = {"drift_run_id": "weekly-1", "reason": "점수 분포 변화"}
    drift(fake, "weekly-1", "caution")
    assert client.post(REQUESTS, json=body, headers=headers).status_code == 422
    drift(fake, "weekly-1", "action")
    assert client.get("/admin/monitoring/drift").json()["action_fields"] == ["risk_score"]
    assert client.post(REQUESTS, json={**body, "drift_run_id": "old"}, headers=headers).status_code == 409
    accepted = client.post(REQUESTS, json=body, headers=headers)
    assert (accepted.status_code, accepted.json()["source"]) == (202, "drift")
    assert client.post(REQUESTS, json=body, headers=headers).json() == accepted.json()
    assert client.post(REQUESTS, json={**body, "selected_transaction_ids": [1]}, headers=headers).status_code == 422
    assert client.post(REQUESTS, json={"reason": "no source"}, headers=headers).status_code == 422
