"""Silver: Bronze parquet 를 읽어 공용 정제 규칙(fraud_core)으로 병합·정리한 결과를 저장."""
import pandas as pd

from fraud_core.preprocessing.silver import build
from pipelines.training.paths import BRONZE_DIR, SILVER_DIR


def run() -> pd.DataFrame:
    SILVER_DIR.mkdir(parents=True, exist_ok=True)
    tx = pd.read_parquet(BRONZE_DIR / "train_transaction.parquet")
    ident = pd.read_parquet(BRONZE_DIR / "train_identity.parquet")
    df = build(tx, ident)
    df.to_parquet(SILVER_DIR / "train.parquet", index=False)
    print(f"[silver] {df.shape}, fraud={df['isFraud'].mean():.4f}, has_identity={df['has_identity'].mean():.3f}")
    return df


if __name__ == "__main__":
    run()
