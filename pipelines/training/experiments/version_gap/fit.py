"""저장된 Gold 로 후보 하나를 학습하고 선택·테스트 구간 결과와 점수를 남긴다.

python fit.py <Gold 폴더> <결과 폴더> <이름> <lightgbm|xgboost|mlp> [--seed 42] [--params '{"num_leaves": 511}']
설정은 fraud_core.config.CANDIDATE_PARAMS 이고, --params 로 준 값만 바꾼다. 테스트 구간은 설정 선택에 쓰지 않는다.
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from fraud_core.candidates import make_candidate
from fraud_core.evaluation import policy_metrics
from fraud_core.policy import score_band


def make(kind, pos_weight, seed, params):
    if kind == "mlp":
        from pipelines.training.torch_model import TorchMLPClassifier

        return TorchMLPClassifier(**{"pos_weight": pos_weight, "seed": seed, **params})
    return make_candidate(kind, pos_weight, seed).set_params(**params)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gold", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("name")
    parser.add_argument("kind", choices=("lightgbm", "xgboost", "mlp"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--params", type=json.loads, default={})
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    data = {name: pd.read_parquet(args.gold / f"{name}.parquet") for name in ("train", "select", "test")}
    names = [c for c in data["train"].columns if c not in ("isFraud", "TransactionID", "day")]
    y = {name: frame.isFraud.to_numpy(dtype=int) for name, frame in data.items()}
    started = time.time()
    model = make(args.kind, float((y["train"] == 0).sum() / (y["train"] == 1).sum()), args.seed, args.params)
    model.fit(data["train"][names], y["train"])
    seconds = time.time() - started
    score = {name: model.predict_proba(data[name][names])[:, 1] for name in ("select", "test")}
    band, fraud = score_band(score["test"]), y["test"] == 1
    auth, block = band == "step_up_auth", band == "block"
    result = {"name": args.name, "kind": args.kind, "seed": args.seed, "params": args.params, "gold": args.gold.name,
              "libraries": {"pandas": pd.__version__, "model": __import__(
                  {"mlp": "torch"}.get(args.kind, args.kind)).__version__},
              "seconds": round(seconds), "select_ap": float(average_precision_score(y["select"], score["select"])),
              "test_ap": float(average_precision_score(y["test"], score["test"])),
              "missed_fraud": int((fraud & ~auth & ~block).sum()), "blocked_normal": int((~fraud & block).sum()),
              "auth_requests": int(auth.sum()), "policy": policy_metrics(y["test"], score["test"]),
              "select_policy": policy_metrics(y["select"], score["select"])}
    (args.out / f"{args.name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    np.savez_compressed(args.out / f"{args.name}.npz", **{k: v.astype("float32") for k, v in score.items()})
    print({k: v for k, v in result.items() if "policy" not in k}, flush=True)


if __name__ == "__main__":
    main()
