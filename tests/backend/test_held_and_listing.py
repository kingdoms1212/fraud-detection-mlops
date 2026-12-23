"""동시 결제 대기, 보류 재판정, 거래 목록 조회."""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, insert, select
from sqlalchemy.pool import StaticPool

from backend.core.database import Database
from backend.core.tables import fraud_labels, predictions, schema
from backend.features.scoring.scorer import MLflowScorer, Score
from backend.main import create_app

PG = {"X-API-Key": "pg"}
ADMIN = {"X-API-Key": "admin"}


class Scorer:
    result = Score(Decimal("0.1"), "1", "SCORED")

    def score(self, amount, features, *, currency="USD"):
        return self.result


@pytest.fixture
def shop(monkeypatch):
    monkeypatch.setenv("FRAUDOPS_PG_KEY", "pg")
    monkeypatch.setenv("FRAUDOPS_ADMIN_KEY", "admin")
    monkeypatch.setenv("FRAUDOPS_AUTH_METHOD", "PASS_MOCK")
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    schema.create_all(engine)
    now = [datetime(2026, 12, 23, 9)]
    scorer = Scorer()
    with TestClient(create_app(database=Database(engine, lambda: now[0]), scorer=scorer)) as client:
        client.engine, client.scorer, client.now = engine, scorer, now
        yield client


def pay(client, key, score=None, failure=None):
    client.scorer.result = Score(None if failure else Decimal(score), "1", failure or "SCORED")
    return client.post("/transactions", headers={**PG, "Idempotency-Key": key},
                       json={"amount": "10", "currency": "USD"}).json()


def score_with(client, value):
    client.scorer.result = Score(Decimal(value), "1", "SCORED")


def waiting_scorer(max_waiting, timeout=3):
    scorer = MLflowScorer("unused", "unused", timeout, max_waiting=max_waiting, pinned_version="1")
    gate, order = threading.Event(), []

    def predict(amount, features):
        gate.wait(5)
        order.append(int(amount))
        return Score(Decimal("0.1"), "1", "SCORED")

    scorer._predict = predict
    return scorer, gate, order


def test_simultaneous_payments_wait_and_only_overflow_is_held():
    scorer, gate, order = waiting_scorer(max_waiting=2)
    with ThreadPoolExecutor(5) as pool:
        waiting = [pool.submit(scorer.score, Decimal(i), {}) for i in range(5)]
        busy = 0
        while busy < 2:
            busy = sum(f.done() and f.result().reason == "MODEL_BUSY" for f in waiting)
        gate.set()
        reasons = sorted(f.result().reason for f in waiting)
    assert reasons == ["MODEL_BUSY"] * 2 + ["SCORED"] * 3
    assert scorer.score(Decimal(9), {}).reason == "SCORED"
    scorer.close()


def test_payment_that_timed_out_in_the_queue_is_not_scored_later():
    scorer, gate, order = waiting_scorer(max_waiting=1, timeout=0.05)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(scorer.score, Decimal(1), {})
        second = pool.submit(scorer.score, Decimal(2), {})
        assert {first.result().reason, second.result().reason} == {"PREDICTION_TIMEOUT"}
    gate.set()
    scorer.worker.shutdown(wait=True)
    assert len(order) == 1


def test_customer_can_retry_a_held_payment(shop):
    held = pay(shop, "a", failure="MODEL_BUSY")
    assert held["status"] == "HELD"
    url = f"/transactions/{held['transaction_id']}/rejudge"
    assert shop.post(url, headers=PG).json()["status"] == "HELD"  # 여전히 점수를 못 내면 그대로
    with shop.engine.connect() as db:
        assert db.scalar(select(func.count()).select_from(predictions)) == 1
    score_with(shop, "0.75")
    again = shop.post(url, headers=PG).json()
    assert (again["status"], again["risk_score"]) == ("AUTH_REQUIRED", 75.0)
    assert again["authentication"]["challenge_id"]
    assert shop.post(url, headers=PG).json() == again  # 두 번 눌러도 새 판정을 만들지 않는다
    with shop.engine.connect() as db:
        assert db.scalar(select(func.count()).select_from(predictions)) == 2


def test_admin_rejudge_leaves_authentication_to_the_customer(shop):
    held = pay(shop, "a", failure="PREDICTION_TIMEOUT")
    admin_url = f"/admin/transactions/{held['transaction_id']}/rejudge"
    score_with(shop, "0.75")
    result = shop.post(admin_url, headers=ADMIN).json()
    assert (result["status"], result["reason"], result["authentication"]) == ("HELD", "CUSTOMER_AUTH_NEEDED", None)
    assert shop.post(admin_url, headers=ADMIN).status_code == 409
    customer = shop.post(f"/transactions/{held['transaction_id']}/rejudge", headers=PG).json()
    assert customer["status"] == "AUTH_REQUIRED"


@pytest.mark.parametrize(("score", "status"), [("0.1", "PROCEED"), ("0.9", "BLOCKED")])
def test_admin_rejudge_finishes_clear_cases(shop, score, status):
    held = pay(shop, "a", failure="MODEL_BUSY")
    score_with(shop, score)
    url = f"/admin/transactions/{held['transaction_id']}/rejudge"
    assert shop.post(url, headers=ADMIN).json()["status"] == status


def test_unsupported_currency_cannot_be_rejudged(shop):
    held = pay(shop, "a", failure="MODEL_CURRENCY_UNSUPPORTED")
    assert shop.post(f"/transactions/{held['transaction_id']}/rejudge", headers=PG).status_code == 409


def test_list_uses_the_same_number_of_queries_for_any_page_size(shop):
    for i in range(30):
        pay(shop, f"k{i}", ["0.1", "0.75", "0.9"][i % 3])
    counts = []
    listener = lambda *_: counts.append(1)  # noqa: E731
    event.listen(shop.engine, "before_cursor_execute", listener)
    try:
        used = []
        for limit in (1, 10, 30):
            counts.clear()
            assert len(shop.get(f"/admin/transactions?limit={limit}", headers=ADMIN).json()["items"]) == limit
            used.append(len(counts))
    finally:
        event.remove(shop.engine, "before_cursor_execute", listener)
    assert used == [5, 5, 5]


def test_list_still_applies_expired_authentication(shop):
    tx = pay(shop, "a", "0.75")["transaction_id"]
    shop.now[0] += timedelta(minutes=3)
    listed = shop.get("/admin/transactions", headers=ADMIN).json()["items"][0]
    assert listed["status"] == "AUTH_RETRY_AVAILABLE"
    assert listed == shop.get(f"/admin/transactions/{tx}", headers=ADMIN).json()


def test_confirmed_mistakes_can_be_listed_for_retraining(shop):
    paid = {name: pay(shop, name, value)["transaction_id"] for name, value in
            (("missed", "0.1"), ("normal", "0.1"), ("wrong_block", "0.9"), ("caught", "0.9"), ("unlabelled", "0.1"))}
    labels = {"missed": 1, "normal": 0, "wrong_block": 0, "caught": 1}
    with shop.engine.begin() as db:
        db.execute(insert(fraud_labels), [
            {"transaction_id": paid[name], "is_fraud": value, "labeled_at": shop.now[0]} for name, value in labels.items()])

    def listed(kind):
        response = shop.get(f"/admin/transactions?mistake={kind}", headers=ADMIN)
        return [(item["transaction_id"], item["is_fraud"]) for item in response.json()["items"]]

    assert listed("missed_fraud") == [(paid["missed"], True)]
    assert listed("blocked_normal") == [(paid["wrong_block"], False)]
    assert shop.get("/admin/transactions?mistake=other", headers=ADMIN).status_code == 422


def test_rejudged_payment_is_a_mistake_only_by_its_last_decision(shop):
    held = pay(shop, "held", failure="MODEL_BUSY")["transaction_id"]
    with shop.engine.begin() as db:
        db.execute(insert(fraud_labels).values(transaction_id=held, is_fraud=1, labeled_at=shop.now[0]))
    path = "/admin/transactions?mistake=missed_fraud"
    assert shop.get(path, headers=ADMIN).json()["items"] == []
    score_with(shop, "0.1")
    assert shop.post(f"/admin/transactions/{held}/rejudge", headers=ADMIN).json()["status"] == "PROCEED"
    assert [item["transaction_id"] for item in shop.get(path, headers=ADMIN).json()["items"]] == [held]
