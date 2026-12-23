"""Retraining bundles carry the same SHA-256 manifest as the initial training bundle.

Follow-up to the initial-training exception handling (04c5a5f, 1586f00): FraudPredictor.load now
checks manifest.json before unpickling, and ScoreError reaches the retraining retry policy.
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pipelines.retraining import failures
from pipelines.retraining.registry import write_bundle_manifest

BUNDLE_FILES = {'feature_builder.pkl': 'builder', 'feature_list.json': '["C1"]', 'input_schema.json': '{}',
                'meta.json': '{"model_version": "2"}', 'samples.json': '[]'}


def make_bundle(root):
    package = Path(root) / '2'
    package.mkdir()
    for name, text in BUNDLE_FILES.items():
        (package / name).write_text(text, encoding='utf-8')
    return package


def raise_error(error):
    raise error


class BundleManifestTests(unittest.TestCase):
    def test_manifest_covers_every_bundle_file_and_passes_the_serving_check(self):
        from fraud_core.serving.predictor import MANIFEST, verify_bundle

        with TemporaryDirectory() as root:
            package = make_bundle(root)
            hashes = write_bundle_manifest(package)
            self.assertEqual(sorted(hashes), sorted(BUNDLE_FILES))
            self.assertEqual(json.loads((package / MANIFEST).read_text(encoding='utf-8')), hashes)
            with self.assertNoLogs('fraud_core.serving.predictor', level='WARNING'):
                verify_bundle(package)

    def test_swapped_file_stops_before_loading_and_is_not_retried(self):
        from airflow.exceptions import AirflowFailException
        from fraud_core.serving.predictor import ScoreError, verify_bundle

        with TemporaryDirectory() as root:
            package = make_bundle(root)
            write_bundle_manifest(package)
            (package / 'feature_builder.pkl').write_text('swapped', encoding='utf-8')
            with self.assertRaises(ScoreError) as raised:
                verify_bundle(package)
        self.assertEqual(failures.classify_error(raised.exception), 'input_validation')
        with self.assertRaises(AirflowFailException):
            failures.run_with_retry_policy('register_challenger', raise_error, raised.exception)


class ScoringErrorRetryTests(unittest.TestCase):
    """ScoreError is a contract failure; MemoryError and OSError pass through so the task retry applies."""

    def test_transient_scoring_errors_keep_the_task_retry(self):
        for error, code in ((MemoryError(), 'unexpected'), (OSError('disk busy'), 'connection')):
            with self.subTest(error=type(error).__name__):
                self.assertEqual(failures.classify_error(error), code)
                with self.assertRaises(type(error)):
                    failures.run_with_retry_policy('train_or_reuse', raise_error, error)


if __name__ == '__main__':
    unittest.main()
