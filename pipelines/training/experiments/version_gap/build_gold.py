"""한 라이브러리 환경에서 원본 → Gold 를 만들어 저장한다. 환경마다 한 번씩 실행해 결과를 비교한다.

python build_gold.py <원본 폴더> <출력 폴더>
"""
import json
import platform
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from fraud_core.preprocessing.features import FeatureBuilder, add_uid
from fraud_core.preprocessing.silver import build

SPLITS = {"train": (1, 145), "select": (146, 161), "test": (162, 182)}


def main(raw: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    silver = build(pd.read_csv(raw / "train_transaction.csv.gz", low_memory=False),
                   pd.read_csv(raw / "train_identity.csv", low_memory=False))
    parts = {name: silver[silver.day.between(*days)] for name, days in SPLITS.items()}
    builder = FeatureBuilder().fit(parts["train"])
    info = {"python": platform.python_version(), "pandas": pd.__version__, "numpy": np.__version__,
            "features": len(builder.feature_names), "customers": len(builder.uid_stats), "splits": {}}
    for name, rows in parts.items():
        gold = builder.transform(rows)
        no_key = rows.addr1.isna() | rows.D1.isna()
        info["splits"][name] = {
            "rows": len(rows), "fraud": int(rows.isFraud.sum()), "addr1_or_D1_missing": int(no_key.sum()),
            "uid_missing": int(add_uid(rows).isna().sum()),
            "uid_features_missing": int(gold.uid_count.isna().sum()),
            "uid_features_missing_among_no_key": int(gold.uid_count.isna()[no_key].sum())}
        gold.assign(isFraud=rows.isFraud, TransactionID=rows.TransactionID, day=rows.day).to_parquet(
            out / f"{name}.parquet", index=False)
    (out / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(info, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
