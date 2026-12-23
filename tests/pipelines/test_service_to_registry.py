"""서비스 거래와 확정 라벨 → 재학습 → 두 후보 비교 → 관리자 승인 → 후보 등록이 이어지는지 확인한다.

합성 거래와 임시 SQLite Registry 를 쓴다. 모델 성능을 말하는 시험이 아니다.
"""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import mlflow
from lightgbm import LGBMClassifier
import numpy as np
import pandas as pd
from xgboost import XGBClassifier

from fraud_core.config import REGISTERED_MODEL_NAME
from fraud_core.preprocessing.features import FeatureBuilder
from fraud_core.preprocessing.silver import build
from fraud_core.serving.predictor import FraudPredictor
from pipelines.retraining.policy import default_policy
from pipelines.retraining.registration import register_approved_request
from pipelines.retraining.service_request import run_service_request

SETTINGS = {'train_start': '2026-12-01T00:00:00Z', 'train_end': '2026-12-04T00:00:00Z',
            'calibration_end': '2026-12-05T00:00:00Z', 'evaluation_end': '2026-12-06T00:00:00Z',
            'new_after': '2026-12-01T00:00:00Z', 'label_sources': ['review']}
REQUEST = {'request_id': 'drift-1', 'selected_transaction_ids': [], 'drift_run_id': 'weekly-1',
           'reason': 'score drift', 'as_of_time': '2026-12-08T00:00:00Z'}
APPROVAL = {'request_id': 'drift-1', 'approved_by': 'tester', 'reason': 'comparison reviewed'}


def small_model(kind, *_):
    if kind == 'lightgbm':
        return LGBMClassifier(n_estimators=20, learning_rate=.5, min_child_samples=1, verbosity=-1, n_jobs=1)
    return XGBClassifier(n_estimators=20, learning_rate=.5, max_depth=3, n_jobs=1, tree_method='hist')


def service_rows():
    rows = []
    for day in range(1, 6):
        for i in range(40):
            fraud, number = i % 2, len(rows) + 1
            created = pd.Timestamp(f'2026-12-0{day}T01:00:00Z') + pd.Timedelta(minutes=i)
            features = {'TransactionDT': day * 86400 + i * 60, 'ProductCD': 'W', 'card1': 1, 'card2': 1, 'addr1': 1,
                        'D1': 0.0, 'DeviceType': 'desktop'}
            rows.append({'transaction_id': number, 'source_dataset': 'service', 'source_transaction_id': number,
                         'amount': 200.0 if fraud else 10.0, 'model_features': json.dumps(features),
                         'created_at': created.isoformat(), 'is_fraud': fraud, 'label_source': 'review',
                         'labeled_at': (created + pd.Timedelta(days=1)).isoformat()})
    return pd.DataFrame(rows)


class ServiceToRegistryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.artifacts = self.root / 'artifacts'
        self.first_model()
        environment = patch.dict(os.environ, {
            'MLFLOW_TRACKING_URI': mlflow.get_tracking_uri(), 'FRAUDOPS_MODEL_ARTIFACTS': str(self.artifacts),
            'FRAUDOPS_INPUT_SCHEMA': str(self.artifacts / '1' / 'input_schema.json'),
            'FRAUDOPS_REFERENCE_VERSION': 'champion', 'FRAUDOPS_MIN_EVALUATION_FRAUD': '10'})
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop('FRAUDOPS_DB_HOST', None)
        for target in (patch('fraud_core.config.RETRAIN_MIN_NEW_LABELS', 20),
                       patch('fraud_core.config.RETRAIN_MIN_NEW_FRAUD', 10),
                       patch('pipelines.retraining.candidates.make_model', small_model)):
            target.start()
            self.addCleanup(target.stop)

    def first_model(self):
        """운영 중인 1번 모델. 라벨을 뒤집어 학습시켜 새 후보가 비교를 통과하게 한다."""
        raw = pd.DataFrame({'TransactionID': np.arange(1, 81), 'TransactionDT': 86400, 'ProductCD': 'W',
                            'TransactionAmt': np.tile([10., 200.], 40), 'card1': 1, 'card2': 1, 'addr1': 1, 'D1': 0.,
                            'isFraud': np.tile([0, 1], 40)})
        silver = build(raw, pd.DataFrame({'TransactionID': [1], 'DeviceType': ['desktop']}))
        builder = FeatureBuilder().fit(silver)
        model = small_model('lightgbm').fit(builder.transform(silver), 1 - silver.isFraud)
        mlflow.set_tracking_uri('sqlite:///' + str(self.root / 'tracking.db'))
        for name in ('first', 'fraudops-retraining'):
            mlflow.create_experiment(name, artifact_location=(self.root / 'mlruns').as_uri())
        mlflow.set_experiment('first')
        with mlflow.start_run():
            mlflow.lightgbm.log_model(model, name='model', registered_model_name=REGISTERED_MODEL_NAME)
        self.client = mlflow.MlflowClient()
        self.client.set_registered_model_alias(REGISTERED_MODEL_NAME, 'champion', '1')
        bundle = self.artifacts / '1'
        bundle.mkdir(parents=True)
        pd.to_pickle(builder, bundle / 'feature_builder.pkl')
        schema = {name: str(dtype) for name, dtype in silver.dtypes.items() if name not in ('isFraud', 'label_status')}
        (bundle / 'input_schema.json').write_text(json.dumps(schema))
        (bundle / 'feature_list.json').write_text(json.dumps(builder.feature_names))
        (bundle / 'meta.json').write_text(json.dumps({'model_name': REGISTERED_MODEL_NAME, 'algorithm': 'lightgbm',
                                                      'model_version': '1'}))
        sample = json.loads(silver.head(1).to_json(orient='records'))[0]
        score = float(model.predict_proba(builder.transform(silver.head(1)))[0, 1])
        (bundle / 'samples.json').write_text(json.dumps([{'input': sample, 'expected_score': score}]))

    def retrain(self):
        return run_service_request(REQUEST, self.root / 'output', run_id='train', candidate_model='both',
                                   settings=SETTINGS, row_loader=lambda *_: service_rows())

    def register(self, candidate, **changes):
        return register_approved_request({**APPROVAL, 'candidate': candidate}, self.root / 'output', run_id='register',
                                         **changes)

    def test_confirmed_service_labels_end_as_a_challenger_after_approval(self):
        status = self.retrain()
        self.assertEqual(status['state'], 'completed')
        selected = status['comparison']['selected']
        self.assertIsNotNone(selected)
        self.assertEqual(len(self.client.search_model_versions("name = 'fraud-model'")), 1)  # 승인 전에는 등록 없음

        other = next(kind for kind in ('lightgbm', 'xgboost') if kind != selected)
        with self.assertRaisesRegex(ValueError, 'recommended'):
            self.register(other)
        changed = {**default_policy(), 'policy_version': 'v2', 'auth': 72}
        self.assertEqual(self.register(selected, policy_reader=lambda: changed)['reason'], 'score_policy_changed')

        result = self.register(selected)
        self.assertEqual((result['state'], result['model_version']), ('registered', '2'))
        self.assertEqual(self.register(selected)['model_version'], '2')  # 다시 실행해도 새 버전을 만들지 않는다
        self.assertEqual(str(self.client.get_model_version_by_alias('fraud-model', 'champion').version), '1')
        challenger = self.client.get_model_version_by_alias('fraud-model', 'challenger')
        self.assertEqual((str(challenger.version), challenger.tags['approved_by']), ('2', 'tester'))
        self.assertLess(FraudPredictor.load('2', str(self.artifacts)).self_check()['max_abs_diff'], 1e-6)
        tags = self.client.get_run(challenger.run_id).data.tags
        versions = json.loads((self.artifacts / '2' / 'meta.json').read_text(encoding='utf-8'))['versions']
        self.assertEqual(tags['fraudops.code_version'], versions['code'])
        self.assertEqual(json.loads(tags['fraudops.data_sha256']), versions['data_sha256'])
        self.assertIn('train.parquet', versions['data_sha256'])

        candidate = status['comparison']['candidates'][selected]
        for segments in (candidate['segments'], status['comparison']['reference_segments']):
            products = [row for row in segments if row['segment'] == '상품']
            self.assertEqual(sum(row['rows'] for row in products), status['comparison']['evaluation_rows'])
        missed = candidate['case_changes']['missed_fraud']
        self.assertEqual(missed['before'] - missed['fixed'] + missed['new'], missed['after'])

        self.client.set_registered_model_alias('fraud-model', 'champion', '2')
        blocked = self.register(selected)
        self.assertEqual((blocked['state'], blocked['reason']), ('blocked', 'champion_changed'))


if __name__ == '__main__':
    unittest.main()
