"""Pin every backend response before and after structural changes.

Run with UPDATE_API_CONTRACT=1 to accept an intended API change, then review the JSON diff.
Random challenge IDs and request IDs are replaced; the clock is fixed.
"""
import json
import os
import re
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert, update
from sqlalchemy.pool import StaticPool

from backend.features.admin_auth.sessions import AdminSessions
from backend.features.payments.auth.email_otp import EmailOTP
from backend.main import create_app
from backend.features.scoring.scorer import Score
from backend.core.database import Database
from backend.core.tables import fraud_labels, schema, score_policies

GOLDEN = Path(__file__).with_name("api_contract.json")
HEX_ID = re.compile(r"\b[0-9a-f]{32}\b")
PG = {"X-API-Key": "contract-pg"}
ADMIN = {"X-API-Key": "contract-admin"}
TOKEN = "t" * 40
KEY = "0123456789abcdef" * 2


class AmountScorer:
    """Score by amount: 0-100 is the risk score, above 100 is a held payment."""

    def score(self, amount, features, *, currency="USD"):
        if currency != "USD":
            return Score(None, "1", "MODEL_CURRENCY_UNSUPPORTED")
        if amount > 100:
            return Score(None, "1", "MODEL_BUSY")
        return Score(amount / Decimal(100), "1", "SCORED", ("NEW_CATEGORY:id_31=new",) if features else ())


class Recorder:
    def __init__(self, client):
        self.client = client
        self.steps = []

    def __call__(self, method, path, **kwargs):
        response = self.client.request(method, path, **kwargs)
        body = response.json() if response.content else None
        self.steps.append({"request": f"{method} {HEX_ID.sub('<id>', path)}", "status": response.status_code,
                           "body": json.loads(HEX_ID.sub("<id>", json.dumps(body, ensure_ascii=False)))})
        return body


def make_client(monkeypatch, method, *, sessions=None):
    for name, value in {"FRAUDOPS_PG_KEY": PG["X-API-Key"], "FRAUDOPS_ADMIN_KEY": ADMIN["X-API-Key"],
                        "FRAUDOPS_PASS_DEMO_KEY": "contract-pass", "FRAUDOPS_AUTH_METHOD": method,
                        "FRAUDOPS_EMAIL_DEMO_TOKEN": TOKEN, "FRAUDOPS_EMAIL_DEMO_ADDRESS": "checkout@example.test",
                        "FRAUDOPS_PASSKEY_DEMO_TOKEN": TOKEN,
                        "FRAUDOPS_PASSKEY_ORIGIN": "http://localhost:5173"}.items():
        monkeypatch.setenv(name, value)
    for name in ("FRAUDOPS_AIRFLOW_URL", "FRAUDOPS_AIRFLOW_USERNAME", "FRAUDOPS_AIRFLOW_PASSWORD",
                 "FRAUDOPS_MODEL_ROLLOUT_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    now = [datetime(2026, 12, 23, 3)]
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    schema.create_all(engine)
    with engine.begin() as db:  # the seed row uses the wall clock
        db.execute(update(score_policies).values(created_at=now[0]))
    app = create_app(database=Database(engine, clock=lambda: now[0]), scorer=AmountScorer(), admin_sessions=sessions)
    return TestClient(app, base_url="http://localhost:5173"), now, engine


def pay(call, key, amount, **extra):
    return call("POST", "/transactions", headers={**PG, **extra.pop("headers", {}), "Idempotency-Key": key},
                json={"amount": amount, "currency": "USD", **extra})


def pass_mock(monkeypatch):
    client, now, engine = make_client(monkeypatch, "PASS_MOCK")
    with client:
        call = Recorder(client)
        call("GET", "/health")
        call("GET", "/health/ready")
        call("POST", "/transactions", json={"amount": 1, "currency": "USD"})
        for amount in (10, 51, 71, 80.99, 81, 101):
            pay(call, f"pay-{amount}", amount)
        pay(call, "pay-10", 10)
        pay(call, "pay-10", 11)
        pay(call, "pay-currency", 10, currency="KRW")
        pay(call, "pay-label", 10, features={"isFraud": 1})
        pay(call, "pay-review", 40, features={"id_31": "new"})
        call("GET", "/transactions/1", headers=PG)
        call("GET", "/transactions/999", headers=PG)
        passes = {"X-API-Key": "contract-pass"}
        for transaction_id, result in ((3, "verified"), (4, "failed")):
            shown = call("GET", f"/transactions/{transaction_id}", headers=PG)
            # The recorder hides the ID from the golden file, not from the caller.
            challenge = shown["authentication"]["challenge_id"]
            call("POST", f"/demo/pass/{transaction_id}/{challenge}", headers=passes, json={"result": result})
        call("POST", "/demo/pass/3/unknown", headers=passes, json={"result": "verified"})
        late = pay(call, "pay-late", 75)["transaction_id"]
        now[0] += timedelta(minutes=4)
        call("GET", f"/transactions/{late}", headers=PG)
        call("POST", f"/transactions/{late}/pass/retry", headers=PG)
        now[0] += timedelta(minutes=4)
        call("GET", f"/transactions/{late}", headers=PG)
        for path in ("email/send", "email/retry", "passkey/options", "passkey/retry"):
            call("POST", f"/transactions/{late}/{path}", headers=PG)
        call("POST", "/passkeys/register/options")
        with engine.begin() as db:
            db.execute(insert(fraud_labels).values(transaction_id=5, is_fraud=1, labeled_at=now[0]))
        call("GET", "/admin/transactions")
        call("GET", "/admin/transactions?limit=3", headers=ADMIN)
        call("GET", "/admin/transactions?limit=100", headers=ADMIN)
        call("GET", "/admin/transactions?limit=2&before_id=5", headers=ADMIN)
        call("GET", "/admin/transactions?review_only=true", headers=ADMIN)
        call("GET", "/admin/transactions/5?include_review=true", headers=ADMIN)
        call("GET", "/admin/transactions/999", headers=ADMIN)
        call("GET", "/admin/alerts", headers=ADMIN)
        alert = call("GET", "/admin/alerts?unread_only=false&limit=1", headers=ADMIN)["items"][0]
        call("POST", f"/admin/alerts/{alert['alert_id']}/read", headers=ADMIN)
        call("POST", f"/admin/alerts/{alert['alert_id']}/read", headers=ADMIN)
        call("POST", "/admin/alerts/999/read", headers=ADMIN)
        call("GET", "/admin/dashboard", headers=ADMIN)
        call("GET", "/admin/dashboard?day=2026-12-01", headers=ADMIN)
        call("GET", "/admin/policy", headers=ADMIN)
        call("GET", "/admin/models/current", headers=ADMIN)
        call("GET", "/admin/models/transitions", headers=ADMIN)
        for path in ("retraining/requests", f"retraining/requests/{KEY}", "monitoring/drift"):
            call("GET", f"/admin/{path}", headers=ADMIN)
        call("POST", "/admin/retraining/requests", headers={**ADMIN, "Idempotency-Key": KEY},
             json={"selected_transaction_ids": [5], "reason": "contract"})
        return call.steps


def email_otp(monkeypatch):
    client, now, _ = make_client(monkeypatch, "EMAIL_OTP")
    account = {"Authorization": f"Bearer {TOKEN}"}
    codes = []
    with client, patch.object(EmailOTP, "_deliver", lambda self, transaction_id, code: codes.append(code)):
        call = Recorder(client)
        pay(call, "no-account", 75)
        for key in ("verify", "fail", "expire"):
            pay(call, key, 75, headers=account)
        headers = {**PG, **account}
        call("POST", "/transactions/1/pass/retry", headers=PG)

        def check(transaction_id, code):
            shown = client.get(f"/transactions/{transaction_id}", headers=headers).json()
            return call("POST", f"/transactions/{transaction_id}/email/verify", headers=headers,
                        json={"challenge_id": shown["authentication"]["challenge_id"], "code": code})

        check(1, "000000")
        call("POST", "/transactions/1/email/send", headers=headers)
        call("POST", "/transactions/1/email/send", headers=headers)
        call("POST", "/transactions/1/email/retry", headers=headers)
        wrong = f"{(int(codes[0]) + 1) % 1_000_000:06d}"
        check(1, wrong)
        check(1, codes[0])
        call("POST", "/transactions/2/email/send", headers=headers)
        wrong = f"{(int(codes[1]) + 1) % 1_000_000:06d}"
        for _ in range(5):
            check(2, wrong)
        call("POST", "/transactions/3/email/send", headers=headers)
        now[0] += timedelta(minutes=3)
        call("POST", "/transactions/3/email/retry", headers=headers)
        now[0] += timedelta(minutes=3)
        call("GET", "/transactions/3", headers=headers)
        call("GET", "/admin/alerts", headers=ADMIN)
        call("GET", "/admin/transactions", headers=ADMIN)
        call("GET", "/admin/dashboard", headers=ADMIN)
        return call.steps


def passkey(monkeypatch):
    client, _, _ = make_client(monkeypatch, "PASSKEY")
    account = {"Authorization": f"Bearer {TOKEN}"}
    with client:
        call = Recorder(client)
        call("POST", "/passkeys/register/options")
        call("POST", "/passkeys/register/verify", headers=account, json={"request_id": KEY, "credential": {}})
        shown = pay(call, "passkey", 75, headers=account)
        headers = {**PG, **account}
        call("POST", "/transactions/1/passkey/options", headers=headers)
        call("POST", "/transactions/1/passkey/retry", headers=headers)
        call("POST", "/transactions/1/passkey/verify", headers=headers, json={"challenge_id": KEY, "credential": {}})
        call("POST", "/transactions/1/passkey/verify", headers=headers,
             json={"challenge_id": shown["authentication"]["challenge_id"], "credential": {}})
        call("GET", "/transactions/1", headers=PG)
        return call.steps


def admin_session(monkeypatch):
    sessions = AdminSessions("contract", "contract-password", origins={"http://localhost:5173"}, secure_cookie=False)
    client, _, _ = make_client(monkeypatch, "PASS_MOCK", sessions=sessions)
    with client:
        call = Recorder(client)
        call("GET", "/admin/me")
        call("GET", "/admin/dashboard", headers=ADMIN)
        call("POST", "/admin/login", json={"username": "contract", "password": "wrong"})
        call("POST", "/admin/login", json={"username": "contract", "password": "contract-password"})
        call("GET", "/admin/me")
        call("GET", "/admin/policy")
        change = {"expected_id": 1, "signal": 50, "auth": 70, "block": 80, "reason": "contract"}
        for body in ({**change, "auth": 90}, change, change, {**change, "reason": "other"}):
            call("POST", "/admin/policy", headers={"Idempotency-Key": KEY}, json=body)
        call("POST", "/admin/policy", headers={"Idempotency-Key": "f" * 32}, json=change)
        pay(call, "policy", 80)
        call("GET", "/admin/policy")
        call("POST", "/admin/models/transitions", headers={"Idempotency-Key": KEY},
             json={"action": "promote", "expected_version": "1", "target_version": "2", "reason": "contract"})
        call("POST", "/admin/logout")
        call("GET", "/admin/me")
        return call.steps


def routes(monkeypatch):
    client, _, _ = make_client(monkeypatch, "PASS_MOCK")
    document = client.app.openapi()
    for operations in document["paths"].values():
        for operation in operations.values():
            for name in ("operationId", "summary", "tags"):
                operation.pop(name, None)
    return {"paths": document["paths"], "schemas": document["components"]["schemas"]}


@pytest.mark.parametrize("scenario", [routes, pass_mock, email_otp, passkey, admin_session],
                         ids=lambda scenario: scenario.__name__)
def test_api_contract(scenario, monkeypatch):
    actual = json.loads(json.dumps(scenario(monkeypatch)))
    golden = json.loads(GOLDEN.read_text(encoding="utf-8")) if GOLDEN.exists() else {}
    if os.getenv("UPDATE_API_CONTRACT") == "1":
        golden[scenario.__name__] = actual
        GOLDEN.write_text(json.dumps(golden, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    assert actual == golden[scenario.__name__]
