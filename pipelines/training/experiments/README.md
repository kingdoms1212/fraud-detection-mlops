# 실험 코드

결과와 해석은 [재학습 추가 실험](../../../docs/evaluation/04-experiments/README.md)과 [재학습 모델 근거](../../../docs/evaluation/02-retrain-model-evidence.md)에 있습니다. 저장소 루트에서 `PYTHONPATH=packages/fraud_core/src:.`로 실행합니다.

| 폴더 | 내용 | 실행 순서 |
| --- | --- | --- |
| `data_profile` | 데이터 특성 | `profile.py` |
| `retrain_evidence` | 12-14 모델 비교 | [README](retrain_evidence/README.md) |
| `version_gap` | pandas·LightGBM 버전에 따른 차이 | `build_gold.py` → `fit.py` → `summary.py` → `plot.py` |
| `drift_cause` | 운영 모델의 재현율 하락 원인 | `run.py` → `plot.py` |
| `tuning` | MLP 구조와 LightGBM 설정 비교 | `version_gap/fit.py --params` → `plot.py` |

원본 데이터와 학습한 모델은 저장소에 넣지 않습니다.
