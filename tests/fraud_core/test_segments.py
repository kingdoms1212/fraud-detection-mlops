import numpy as np
import pandas as pd

from fraud_core.preprocessing.features import add_uid
from fraud_core.segments import case_changes, segment_metrics, segment_values

ROWS = pd.DataFrame({"TransactionAmt": [49.9, 50.0, 299.0, 300.0], "ProductCD": [0, 1, -1, 0],
                     "has_identity": [1, 0, 0, 1], "addr1": [1.0, np.nan, 2.0, 3.0]})


def test_gold_rows_are_grouped_by_amount_product_and_missing_values():
    values = segment_values(ROWS, {0: "W", 1: "C"})
    assert list(values["금액"]) == ["50 미만", "50~100 미만", "100~300 미만", "300 이상"]
    assert list(values["상품"]) == ["W", "C", "처음 보는 값", "W"]
    assert list(values["신원 정보"]) == ["있음", "없음", "없음", "있음"]
    assert list(values["카드 주소"]) == ["있음", "없음", "있음", "있음"]


def test_each_segment_adds_up_to_the_whole():
    y, p = [1, 1, 0, 0], [0.10, 0.75, 0.90, 0.20]
    result = segment_metrics(y, p, segment_values(ROWS, {0: "W", 1: "C"}))
    for segment in {row["segment"] for row in result}:
        rows = [row for row in result if row["segment"] == segment]
        assert [sum(row[k] for row in rows) for k in ("rows", "fraud", "missed_fraud", "blocked_normal", "auth_requests")] \
            == [4, 2, 1, 1, 1]
    product = {row["value"]: row for row in result if row["segment"] == "상품"}
    assert product["W"]["recall_at_auth"] == 0.0 and product["W"]["pr_auc"] == 0.5
    assert product["C"]["pr_auc"] is None and product["처음 보는 값"]["recall_at_auth"] is None


def test_case_changes_separate_fixed_and_new_mistakes():
    changes = case_changes([1, 1, 1, 0, 0], [0.1, 0.2, 0.9, 0.9, 0.1], [0.9, 0.2, 0.3, 0.1, 0.85])
    assert changes["missed_fraud"] == {"before": 2, "fixed": 1, "new": 1, "after": 2}
    assert changes["blocked_normal"] == {"before": 1, "fixed": 1, "new": 1, "after": 1}


def test_customer_is_not_guessed_when_a_key_is_missing():
    rows = pd.DataFrame({"card1": [1, 1, 1], "addr1": [10.0, np.nan, 10.0], "D1": [0.0, 0.0, np.nan], "day": [5, 5, 5]})
    assert add_uid(rows).isna().tolist() == [False, True, True]
