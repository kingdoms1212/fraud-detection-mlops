"""최초 학습이 쓰는 데이터·산출물 경로와 MLflow 위치."""
import os
from pathlib import Path

# 데이터·산출물 폴더. 다른 곳(예: 개편 전 ml/)에 이미 만들어 둔 것을 쓰려면 FRAUDOPS_TRAINING_HOME 으로 지정한다
ROOT = Path(os.getenv("FRAUDOPS_TRAINING_HOME", Path(__file__).resolve().parent)).resolve()
RAW_DIR = Path(os.getenv("RAW_DIR", ROOT / "data" / "raw"))      # Kaggle CSV 위치
BRONZE_DIR = ROOT / "data" / "bronze"
SILVER_DIR = ROOT / "data" / "silver"
GOLD_DIR = ROOT / "data" / "gold"
ARTIFACT_DIR = ROOT / "artifacts"

MLFLOW_TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{ROOT / 'mlflow' / 'mlflow.db'}")
# 로컬(sqlite) 추적일 때 모델 파일 위치. MLflow 서버를 쓰면 서버 설정을 따른다 (None).
MLFLOW_ARTIFACT_LOCATION = os.getenv("MLFLOW_ARTIFACT_LOCATION") or (
    (ROOT / "mlflow" / "artifacts").as_uri() if MLFLOW_TRACKING_URI.startswith("sqlite") else None)
EXPERIMENT_NAME = "fraudops-initial-training"
