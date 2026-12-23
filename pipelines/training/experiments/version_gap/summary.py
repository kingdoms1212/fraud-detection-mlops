"""python summary.py <Gold 폴더> <결과 폴더> : 저장된 점수를 표로 모은다. 같은 건수를 잡을 때의 재현율도 함께 본다."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd



def main(gold: Path, out: Path, flagged: int) -> pd.DataFrame:
    fraud = pd.read_parquet(gold / "test.parquet", columns=["isFraud"]).isFraud.to_numpy() == 1
    rows = []
    for path in sorted(out.glob("*.json")):
        run = json.loads(path.read_text(encoding="utf-8"))
        score = np.load(path.with_suffix(".npz"))["test"]
        top = np.argsort(-score, kind="stable")[:flagged]
        rows.append({**{k: run[k] for k in ("name", "seed", "select_ap", "test_ap", "missed_fraud", "blocked_normal",
                                            "auth_requests", "seconds")},
                     "missed_at_same_volume": int(fraud.sum() - fraud[top].sum())})
    return pd.DataFrame(rows).set_index("name")


if __name__ == "__main__":
    print(main(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])).round(4).to_string())
