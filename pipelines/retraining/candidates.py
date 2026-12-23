"""Fit the operating candidates (LightGBM, XGBoost) and compare them with the serving model."""

import json
import shutil

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from fraud_core.candidates import make_candidate
from fraud_core.config import (APPROVE_MAX_BLOCK_RATE_CHANGE, APPROVE_MAX_PRECISION_DROP, APPROVE_MAX_RECALL_DROP,
                               APPROVE_MIN_PR_AUC_GAIN, CANDIDATE_MODELS)
from fraud_core.evaluation import approve, metrics, pick_threshold, policy_metrics, select_candidate
from fraud_core.segments import case_changes, segment_metrics, segment_values
from fraud_core.serving.predictor import load_feature_builder
from pipelines.retraining.contract import reference_algorithm
from pipelines.retraining.evaluation import align_scores, checked_scores, compare_policy
from pipelines.retraining.policy import default_policy, policy_bands
from pipelines.retraining.snapshot import sha256, snapshot_paths


def make_model(kind, pos_weight):
    if kind in ('lightgbm', 'xgboost'):
        return make_candidate(kind, pos_weight)
    if kind == 'pytorch_mlp':
        from pipelines.training.torch_model import TorchMLPClassifier

        return TorchMLPClassifier(pos_weight=pos_weight)
    raise ValueError(f'Unknown team candidate algorithm: {kind}')


def compare_details(builder, validation, reference, risk, score_policy):
    """Where the candidate gets better or worse: by transaction segment and by the reference model's mistakes."""
    products = {code: name for name, code in builder.cat_maps.get('ProductCD', {}).items()}
    values = segment_values(validation, products)
    bands = policy_bands(score_policy)
    before = align_scores(validation.TransactionID, reference)
    return {'segments': {'reference': segment_metrics(validation.isFraud, before, values, bands),
                         'candidate': segment_metrics(validation.isFraud, risk, values, bands)},
            'case_changes': case_changes(validation.isFraud, before, risk, bands)}


def fit_team_candidate(snapshot, data, bundle, as_of_day, kind, score_policy=None):
    train, validation, names, calibration = data
    score_policy = score_policy or default_policy()
    if calibration is None:
        raise ValueError('Team candidates require a separate cutoff-selection split')
    if not (snapshot / 'feature_builder.pkl').is_file():
        raise ValueError('Team candidates require their fitted FeatureBuilder')
    pos_weight = float(train.isFraud.eq(0).sum() / train.isFraud.eq(1).sum())
    model = make_model(kind, pos_weight)
    model.fit(train[names], train.isFraud.to_numpy(dtype=int))
    y_val = validation.isFraud.to_numpy(dtype=int)
    risk = checked_scores(model.predict_proba(validation[names])[:, 1])
    policy = policy_metrics(y_val, risk, policy_bands(score_policy), score_policy['policy_version'])
    selection_scores = checked_scores(model.predict_proba(calibration[names])[:, 1])
    threshold = pick_threshold(calibration.isFraud, selection_scores)
    candidate = pd.DataFrame({'TransactionID': validation.TransactionID, 'risk_score': risk})
    candidate.to_csv(bundle / 'candidate_scores.csv', index=False)
    joblib.dump(model, bundle / 'candidate_model.joblib')
    recovered = joblib.load(bundle / 'candidate_model.joblib')
    np.testing.assert_allclose(recovered.predict_proba(validation[names])[:, 1], risk, rtol=0, atol=1e-7)
    for name in ('feature_builder.pkl', 'feature_list.json'):
        shutil.copyfile(snapshot / name, bundle / name)

    # XGBoost uses a NaN missing-value sentinel; retain it as text in strict JSON.
    params = model.get_params() if hasattr(model, 'get_params') else {}
    params = {name: str(value) if isinstance(value, float) and not np.isfinite(value) else value
              for name, value in params.items()}
    report = {'selection_ap': float(average_precision_score(calibration.isFraud, selection_scores)),
              'params': params,
              'metrics': {**metrics(y_val, risk, threshold), 'threshold_source': 'calibration',
                          'round_trip_verified': True}, 'policy_metrics': policy,
              'comparison': {'status': 'not_evaluated', 'reason': 'reference_scores_missing'}}
    reference_meta = snapshot / 'reference.json'
    reference_scores = snapshot / 'reference_scores.csv'
    if reference_meta.exists() or reference_scores.exists():
        _, ext = snapshot_paths(snapshot)
        meta = json.loads(reference_meta.read_text(encoding='utf-8-sig'))
        version = str(meta['model_version'])
        algorithm = reference_algorithm(meta)
        if meta['validation_sha256'] != sha256(snapshot / f'validation.{ext}') or meta['as_of_day'] != as_of_day:
            raise ValueError('Reference was scored on a different evaluation snapshot')
        reference = pd.read_csv(reference_scores, dtype={'TransactionID': 'string'})
        report['comparison'] = compare_policy(validation, reference, candidate, score_policy)
        report['comparison'].update(compare_details(load_feature_builder(snapshot / 'feature_builder.pkl'),
                                                    validation, reference, risk, score_policy))
        accepted, reason = approve(policy, report['comparison']['reference']['metrics'])
        report['comparison'].update({'status': 'serving_review_required' if accepted else 'rejected_metrics',
                                     'approved': accepted, 'reason': reason, 'reference_version': version,
                                     'source': meta['kind'], 'reference_algorithm': algorithm})
    return report


def fit_candidate_group(snapshot, data, bundle, as_of_day, summary, score_policy=None):
    if not all((snapshot / name).is_file() for name in ('reference.json', 'reference_scores.csv')):
        raise ValueError('Two-candidate comparison requires fixed reference scores and metadata')
    reports = {}
    for kind in CANDIDATE_MODELS:
        directory = bundle / kind
        directory.mkdir()
        report = fit_team_candidate(snapshot, data, directory, as_of_day, kind, score_policy)
        reports[kind] = report
    reference = reports[CANDIDATE_MODELS[0]]['comparison']['reference']
    selection = select_candidate(
        {kind: {'selection_ap': report['selection_ap'], 'policy': report['policy_metrics']}
         for kind, report in reports.items()}, reference['metrics'])
    selection['approval_limits'] = {
        'minimum_ap_gain': APPROVE_MIN_PR_AUC_GAIN,
        'maximum_recall_drop_at_auth_and_block': APPROVE_MAX_RECALL_DROP,
        'maximum_precision_drop_at_block': APPROVE_MAX_PRECISION_DROP,
        'maximum_relative_block_rate_change': APPROVE_MAX_BLOCK_RATE_CHANGE,
        # Earlier names, same limits, until the screen reads the role names (request item 4).
        'maximum_recall_drop_at_71_and_81': APPROVE_MAX_RECALL_DROP,
        'maximum_precision_drop_at_81': APPROVE_MAX_PRECISION_DROP,
    }
    for kind, report in reports.items():
        selection['candidates'][kind]['policy_counts'] = {
            key: value for key, value in report['comparison']['candidate'].items() if key != 'metrics'}
        selection['candidates'][kind]['segments'] = report['comparison']['segments']['candidate']
        selection['candidates'][kind]['case_changes'] = report['comparison']['case_changes']
        selection['candidates'][kind]['result_path'] = f'{kind}/result.json'
    for kind, report in reports.items():
        candidate_result = {**summary, **report, 'candidate_model': kind, 'status': 'candidate_ready',
                            'selection': selection}
        (bundle / kind / 'result.json').write_text(
            json.dumps(candidate_result, ensure_ascii=False, indent=2), encoding='utf-8')
    comparison = reports[CANDIDATE_MODELS[0]]['comparison']
    return {'comparison': {**selection, 'approved': selection['selected'] is not None,
            'status': 'serving_review_required' if selection['selected'] else 'rejected_metrics',
            'evaluation_rows': comparison['evaluation_rows'],
            'evaluation_fraud': comparison['evaluation_fraud'],
            'amount_column': comparison['amount_column'], 'amount_unit': comparison['amount_unit'],
            'reference_version': comparison['reference_version'],
            'reference_algorithm': comparison['reference_algorithm'],
            'score_policy': comparison['score_policy'], 'reference': reference,
            'reference_segments': comparison['segments']['reference']}}
