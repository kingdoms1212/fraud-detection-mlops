"""Compare models on identical, chronologically held-out transactions."""

import argparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, confusion_matrix

from fraud_core import evaluation as core
from fraud_core.policy import score_band
from pipelines.retraining.contract import reference_algorithm
from pipelines.retraining.policy import default_policy, policy_arguments, policy_bands, policy_from_arguments
from pipelines.retraining.snapshot import load_labels, sha256


def checked_scores(values):
    scores = np.asarray(values, dtype=np.float64)
    if scores.ndim != 1 or not (np.isfinite(scores) & (scores >= 0) & (scores <= 1)).all():
        raise ValueError('Risk scores must be finite numbers between zero and one')
    return scores


def align_scores(transaction_ids, scores):
    """Return scores in evaluation order after checking identity and coverage."""
    if transaction_ids.isna().any() or transaction_ids.duplicated().any():
        raise ValueError('Evaluation transaction IDs must be present and unique')
    indexed = scores.set_index('TransactionID', verify_integrity=True)
    if set(indexed.index) != set(transaction_ids):
        raise ValueError('Scores must cover exactly the same evaluation transaction IDs')
    return checked_scores(indexed.loc[transaction_ids, 'risk_score'])


def pick_threshold(labels, scores):
    """The shared threshold rule (highest precision with recall >= 0.70) after checking the score range."""
    return core.pick_threshold(labels, checked_scores(scores))


def evaluate(labels, scores, threshold, score_policy=None):
    policy = score_policy or default_policy()
    labels = np.asarray(labels)
    scores = checked_scores(scores)
    threshold = float(checked_scores([threshold])[0])
    tn, fp, fn, tp = map(int, confusion_matrix(labels, scores >= threshold, labels=[0, 1]).ravel())
    # Raw score >= points / 100, the comparison fraud_core.policy.score_band uses.
    auth, block = policy['auth'] / 100, policy['block'] / 100
    masks = {'below_auth': scores < auth, 'auth_to_below_block': (scores >= auth) & (scores < block),
             'block_or_above': scores >= block}
    bands = {name: {'normal': int((mask & (labels == 0)).sum()), 'fraud': int((mask & (labels == 1)).sum())}
             for name, mask in masks.items()}
    # policy_bands keeps the earlier names, with the same counts, until the screen reads score_bands
    # (request item 4). Its counts follow the run's policy, not the numbers in the names.
    legacy = dict(zip(('below_71', 'pass_71_to_below_81', 'block_81_or_above'), bands.values()))
    return {'pr_auc': float(average_precision_score(labels, scores)), 'threshold': threshold,
            'precision': tp / max(1, tp + fp), 'recall': tp / (tp + fn), 'f1': 2 * tp / (2 * tp + fp + fn),
            'fpr': fp / (fp + tn), 'tn': tn, 'fp': fp, 'fn': fn, 'tp': tp, 'policy_bands': legacy,
            'score_bands': bands, 'score_policy': policy}


def compare_reference(snapshot, validation, candidate, independent_threshold, as_of_day, score_policy=None):
    score_path = snapshot / 'reference_scores.csv'
    meta_path = snapshot / 'reference.json'
    if not score_path.exists() and not meta_path.exists():
        return {'status': 'not_evaluated', 'reason': 'reference_scores_missing'}
    if not independent_threshold:
        raise ValueError('Reference comparison requires a separate calibration.csv')
    meta = json.loads(meta_path.read_text(encoding='utf-8-sig'))
    if meta['validation_sha256'] != sha256(snapshot / 'validation.csv') or meta['as_of_day'] != as_of_day:
        raise ValueError('Reference was scored on a different validation snapshot')
    kind = meta['kind']
    version = str(meta['model_version'])
    algorithm = reference_algorithm(meta, allow_offline=True)
    scores = pd.read_csv(score_path, dtype={'TransactionID': 'string'})
    reference = evaluate(validation.isFraud, align_scores(validation.TransactionID, scores), meta['threshold'],
                         score_policy)
    checks = {
        'ap_gain_at_least_0_005': candidate['pr_auc'] - reference['pr_auc'] >= 0.005,
        'recall_at_least_0_70': candidate['recall'] >= 0.70,
        'precision_drop_at_most_0_02': reference['precision'] - candidate['precision'] <= 0.02,
    }
    if kind == 'offline_baseline':
        status = 'offline_comparison_only'
    elif all(checks.values()):
        status = 'serving_review_required'
    else:
        status = 'rejected_metrics'
    return {'status': status, 'source': kind, 'reference_version': version,
            'reference_algorithm': algorithm, 'reference_metrics': reference, 'checks': checks,
            'score_policy': reference['score_policy']}


def compare_policy(labels, reference, candidate, score_policy=None):
    policy = score_policy or default_policy()
    starts = policy_bands(policy)
    y = labels.isFraud.to_numpy()
    amounts = None
    if 'TransactionAmt' in labels:
        try:
            amounts = [Decimal(str(value)) for value in labels.TransactionAmt]
        except InvalidOperation as error:
            raise ValueError('Evaluation amounts must be finite nonnegative numbers') from error
        if any(not value.is_finite() or value < 0 for value in amounts):
            raise ValueError('Evaluation amounts must be finite nonnegative numbers')

    def summarize(scores):
        risk = align_scores(labels.TransactionID, scores)
        metrics = core.policy_metrics(y, risk, starts, policy['policy_version'])
        bands = score_band(risk, starts)
        missed = (y == 1) & (bands != 'step_up_auth') & (bands != 'block')
        matrices = {}
        for name, hit in (('at_auth', (bands == 'step_up_auth') | (bands == 'block')),
                          ('at_block', bands == 'block')):
            matrices[name] = {'tn': int(((y == 0) & ~hit).sum()),
                              'fp': int(((y == 0) & hit).sum()),
                              'fn': int(((y == 1) & ~hit).sum()),
                              'tp': int(((y == 1) & hit).sum())}
        missed_amount = (str(sum((amount for amount, selected in zip(amounts, missed) if selected), Decimal('0')))
                         if amounts is not None else None)
        return {
            'metrics': metrics,
            'fraud_below_auth': int(missed.sum()),
            'fraud_below_auth_amount': missed_amount,
            'amount_status': 'available' if amounts is not None else 'missing_evaluation_amount',
            'confusion_matrices': {**matrices,
                                   # Earlier names, same values, until the screen reads at_auth/at_block.
                                   'at_71': matrices['at_auth'], 'at_81': matrices['at_block']},
            'normal_blocked': int(((y == 0) & (bands == 'block')).sum()),
            'pass_requests': int((bands == 'step_up_auth').sum()),
            # Earlier names (request item 4). Counted at the run's auth point, whatever the name says.
            'fraud_below_71': int(missed.sum()),
            'fraud_below_71_amount': missed_amount,
        }

    return {'evaluation_rows': len(labels), 'evaluation_fraud': int((y == 1).sum()),
            'amount_column': 'TransactionAmt', 'amount_unit': 'source_transaction_amount',
            'score_policy': policy, 'reference': summarize(reference), 'candidate': summarize(candidate)}


def main():
    parser = argparse.ArgumentParser(description='Summarize two score CSVs using the team payment policy.')
    parser.add_argument('validation', type=Path)
    parser.add_argument('reference_scores', type=Path)
    parser.add_argument('candidate_scores', type=Path)
    parser.add_argument('--as-of-day', type=int, required=True)
    policy_arguments(parser)
    args = parser.parse_args()
    policy = policy_from_arguments(args)
    labels = load_labels(args.validation, args.as_of_day)
    if labels.isFraud.nunique() != 2:
        raise ValueError('Evaluation requires confirmed labels from both classes')
    reference = pd.read_csv(args.reference_scores, dtype={'TransactionID': 'string'})
    candidate = pd.read_csv(args.candidate_scores, dtype={'TransactionID': 'string'})
    result = compare_policy(labels, reference, candidate, policy)
    print(json.dumps({**result, 'as_of_day': args.as_of_day,
                      'validation_sha256': sha256(args.validation)}, indent=2))


if __name__ == '__main__':
    main()
