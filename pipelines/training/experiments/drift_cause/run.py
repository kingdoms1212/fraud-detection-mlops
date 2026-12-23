"""운영 모델 v1 의 재현율이 왜 떨어졌는지 원본 데이터로 나눠 본다.

python run.py <원본 폴더> <v1 묶음 폴더> <모델 폴더> <출력 폴더>

1. 주별 재현율(71·81점)과 입력·점수 PSI (기준: 검증 구간 102~130일)
2. 사기 재현율 하락을 '구성 변화'와 '묶음 안 성능 변화'로 분해
3. 확인 실험: 검증 구간에서 고객 이력 피처만 지웠을 때 재현율이 얼마나 떨어지는지
"""
import json
import sys
from pathlib import Path

import mlflow.lightgbm
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from fraud_core.preprocessing.silver import build
from fraud_core.segments import segment_values
from fraud_core.serving.predictor import load_feature_builder

BASE, LAST = (102, 130), (162, 182)


def psi(base, current, bins=10):
    """기준 구간 10분위 PSI. 결측은 따로 한 칸. 빈 칸은 0.5건을 더한다 (운영 드리프트 감지와 같은 방식)."""
    base, current = np.asarray(base, dtype=float), np.asarray(current, dtype=float)
    edges = np.unique(np.nanquantile(base, np.linspace(0, 1, bins + 1)[1:-1])) if np.isfinite(base).any() else []

    def share(values):
        index = np.where(np.isnan(values), len(edges) + 1, np.searchsorted(edges, values, side="right"))
        count = np.bincount(index, minlength=len(edges) + 2) + 0.5
        return count / count.sum()

    a, b = share(base), share(current)
    return float(((b - a) * np.log(b / a)).sum())


def decompose(group_a, hit_a, group_b, hit_b):
    """재현율 변화 = 구성 변화(묶음 비중) + 묶음 안 변화. 두 구간 평균으로 가중해 합이 정확히 맞는다."""
    mix = within = 0.0
    rows = []
    for name in sorted(set(group_a) | set(group_b)):
        a, b = group_a == name, group_b == name
        wa, wb = a.mean(), b.mean()
        ra = hit_a[a].mean() if a.any() else hit_b[b].mean()
        rb = hit_b[b].mean() if b.any() else ra
        mix += (wb - wa) * (ra + rb) / 2
        within += (rb - ra) * (wa + wb) / 2
        rows.append({"value": str(name), "share_before": wa, "share_after": wb, "recall_before": ra, "recall_after": rb})
    return {"mix": mix, "within": within, "groups": rows}


def main(raw, bundle, model_dir, out):
    out.mkdir(parents=True, exist_ok=True)
    silver = build(pd.read_csv(raw / "train_transaction.csv.gz", low_memory=False),
                   pd.read_csv(raw / "train_identity.csv", low_memory=False))
    silver = silver[silver.day.ge(BASE[0])].copy()
    builder = load_feature_builder(bundle / "feature_builder.pkl")
    model = mlflow.lightgbm.load_model(str(model_dir))
    gold = builder.transform(silver)
    y, day = silver.isFraud.to_numpy() == 1, silver.day.to_numpy()
    score = model.predict_proba(gold)[:, 1]
    base, last = (day >= BASE[0]) & (day <= BASE[1]), (day >= LAST[0]) & (day <= LAST[1])

    weekly = []
    for start in range(BASE[0], LAST[1] + 1, 7):
        hit = (day >= start) & (day < start + 7)
        if hit.sum() < 1000 or (day[hit].max() - start) < 5:
            continue
        weekly.append({"start": start, "rows": int(hit.sum()), "fraud": int((hit & y).sum()),
                       "recall_71": float((score[hit & y] >= .71).mean()), "recall_81": float((score[hit & y] >= .81).mean()),
                       "pr_auc": float(average_precision_score(y[hit], score[hit])),
                       "psi_score": psi(score[base], score[hit]),
                       "psi_amount": psi(silver.TransactionAmt[base], silver.TransactionAmt[hit]),
                       "known_customer": float(gold.uid_count[hit].notna().mean()),
                       "known_customer_fraud": float(gold.uid_count[hit & y].notna().mean())})

    gain = pd.Series(model.booster_.feature_importance("gain"), index=builder.feature_names)
    gain /= gain.sum()
    features = pd.DataFrame({"gain": gain, "psi": {c: psi(gold[c][base], gold[c][last]) for c in gold}})
    features["psi_fraud"] = {c: psi(gold[c][base & y], gold[c][last & y]) for c in gold}
    features.sort_values("gain", ascending=False).to_csv(out / "features.csv", float_format="%.5f")

    values = segment_values(silver)
    values["고객 이력"] = np.where(gold.uid_count.notna(), "학습 때 본 고객", "처음 보는 고객").astype(object)
    parts = {name: decompose(v[base & y], score[base & y] >= .71, v[last & y], score[last & y] >= .71)
             for name, v in values.items()}

    uid_columns = [c for c in gold if c.startswith("uid_") or c == "amt_to_uid_mean"]
    blind = gold.copy()
    blind[uid_columns] = np.nan
    masked = model.predict_proba(blind)[:, 1]

    def summary(mask, p):
        return {"rows": int(mask.sum()), "fraud": int((mask & y).sum()), "recall_71": float((p[mask & y] >= .71).mean()),
                "recall_81": float((p[mask & y] >= .81).mean()), "pr_auc": float(average_precision_score(y[mask], p[mask]))}

    known = gold.uid_count.notna().to_numpy()
    result = {"base_days": BASE, "last_days": LAST, "weekly": weekly,
              "base": summary(base, score), "last": summary(last, score), "decomposition": parts,
              "history_removed": {"base": summary(base, masked), "last": summary(last, masked)},
              "history_gain_share": float(gain[uid_columns].sum()),
              "by_history": {f"{n}/{k}": summary(m & (known == v), score)
                             for n, m in (("base", base), ("last", last)) for k, v in (("known", True), ("new", False))}}
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "decomposition"}, ensure_ascii=False, indent=1, default=float))
    for name, part in parts.items():
        print(name, round(part["mix"], 4), round(part["within"], 4),
              [(g["value"], *(round(g[k], 3) for k in list(g)[1:])) for g in part["groups"]])
    print(features.sort_values("gain", ascending=False).head(25).round(4).to_string())
    print("사기 거래에서 많이 변한 중요 피처\n", features[features.gain > .003].sort_values("psi_fraud", ascending=False).head(15).round(4).to_string())


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:5]))
