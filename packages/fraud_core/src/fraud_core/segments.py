"""금액대·상품·결측별 세부 평가. 전체 지표가 좋아도 특정 거래 묶음에서 나빠지는지 본다. 승인 판정에는 쓰지 않는다."""
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from fraud_core.policy import score_band

AMOUNT_EDGES = (50, 100, 300)  # 원본 금액 단위. 학습 구간의 중앙값은 약 69
AMOUNT_NAMES = ("50 미만", "50~100 미만", "100~300 미만", "300 이상")


def segment_values(rows: pd.DataFrame, product_names: dict | None = None) -> dict[str, np.ndarray]:
    """기준별 거래의 묶음 이름. Silver 와 Gold 모두 받으며, Gold 의 상품 번호는 product_names 로 되돌린다."""
    values = {}
    if "TransactionAmt" in rows:
        index = np.searchsorted(AMOUNT_EDGES, rows["TransactionAmt"].to_numpy(dtype=float), side="right")
        values["금액"] = np.array(AMOUNT_NAMES, dtype=object)[index]
    if "ProductCD" in rows:
        product = rows["ProductCD"] if product_names is None else rows["ProductCD"].map(product_names)
        values["상품"] = product.astype(object).where(product.notna(), "처음 보는 값").to_numpy()
    if "has_identity" in rows:
        values["신원 정보"] = np.where(rows["has_identity"].to_numpy() == 1, "있음", "없음").astype(object)
    if "addr1" in rows:
        values["카드 주소"] = np.where(rows["addr1"].notna(), "있음", "없음").astype(object)
    return values


def segment_metrics(y, p, values: dict[str, np.ndarray], bands: dict | None = None) -> list[dict]:
    """묶음별 건수와 정책 결과. 한쪽 정답만 있는 묶음은 pr_auc 를 None 으로 둔다."""
    fraud, p = np.asarray(y).astype(int) == 1, np.asarray(p, dtype=float)
    band = score_band(p, bands)
    auth, block = band == "step_up_auth", band == "block"
    result = []
    for segment, names in values.items():
        for name in sorted(set(names), key=lambda n: AMOUNT_NAMES.index(n) if segment == "금액" else str(n)):
            hit = names == name
            n_fraud = int((hit & fraud).sum())
            missed = int((hit & fraud & ~auth & ~block).sum())
            result.append({
                "segment": segment, "value": str(name), "rows": int(hit.sum()), "fraud": n_fraud,
                "missed_fraud": missed, "blocked_normal": int((hit & ~fraud & block).sum()),
                "auth_requests": int((hit & auth).sum()),
                "recall_at_auth": (n_fraud - missed) / n_fraud if n_fraud else None,
                "pr_auc": float(average_precision_score(fraud[hit], p[hit])) if 0 < n_fraud < hit.sum() else None})
    return result


def case_changes(y, before, after, bands: dict | None = None) -> dict:
    """같은 거래에서 이전 모델의 오판이 새 모델에서 고쳐졌는지(fixed), 새로 생겼는지(new) 센다."""
    fraud = np.asarray(y).astype(int) == 1
    old, new = score_band(before, bands), score_band(after, bands)

    def count(old_wrong, new_wrong):
        return {"before": int(old_wrong.sum()), "fixed": int((old_wrong & ~new_wrong).sum()),
                "new": int((new_wrong & ~old_wrong).sum()), "after": int(new_wrong.sum())}

    caught = ("step_up_auth", "block")
    return {"missed_fraud": count(fraud & ~np.isin(old, caught), fraud & ~np.isin(new, caught)),
            "blocked_normal": count(~fraud & (old == "block"), ~fraud & (new == "block"))}
