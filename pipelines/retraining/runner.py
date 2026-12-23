"""Train and compare one candidate run from a fixed snapshot, then publish its result once."""

import argparse
import json
import logging
from pathlib import Path
from tempfile import TemporaryDirectory

from fraud_core import config
from pipelines.retraining.candidates import fit_candidate_group, fit_team_candidate
from pipelines.retraining.evaluation import compare_reference
from pipelines.retraining.policy import policy_arguments, policy_from_arguments, resolve_policy
from pipelines.retraining.snapshot import is_team_gold, prepare_inputs, sha256, snapshot_paths
from pipelines.versions import run_versions

LOGGER = logging.getLogger(__name__)


def run_candidate(snapshot, output, as_of_day, *, min_new_labels=None, min_new_fraud=None,
                  candidate_model=None, score_policy=None):
    """Train and compare one run. score_policy is the policy fixed when the run started; a direct
    call without one reads it now (database, or the default points without a database)."""
    score_policy = score_policy or resolve_policy()
    output = Path(output)
    snapshot = Path(snapshot)
    team_gold = is_team_gold(snapshot)
    kind = candidate_model or ('lightgbm' if team_gold else 'legacy_pytorch')
    if kind == 'both' and not team_gold:
        raise ValueError('Two-candidate comparison requires a team Gold snapshot')
    if team_gold and not (min_new_labels is None and min_new_fraud is None):
        raise ValueError('Use team configuration for Gold retraining minimums')
    min_new_labels = config.RETRAIN_MIN_NEW_LABELS if min_new_labels is None else min_new_labels
    min_new_fraud = config.RETRAIN_MIN_NEW_FRAUD if min_new_fraud is None else min_new_fraud
    # The existing min_new_fraud keyword supplies the training-set fraud threshold.
    summary, inputs = prepare_inputs(snapshot, as_of_day, min_new_labels, min_new_fraud)
    summary['candidate_model'] = kind
    summary['score_policy'] = score_policy
    summary['versions'] = run_versions(summary['input_sha256'])
    report = output / 'result.json'
    if output.exists():
        existing = json.loads(report.read_text(encoding='utf-8'))
        if any(existing.get(key) != summary[key] for key in (
            'as_of_day', 'input_sha256', 'min_new_labels', 'min_train_fraud', 'candidate_model', 'score_policy'
        )):
            raise ValueError('Existing run has different inputs; use a new output path')
        return existing

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='candidate-', dir=output.parent) as staging:
        bundle = Path(staging)
        if inputs is not None:
            if team_gold:
                if kind == 'both':
                    summary.update(fit_candidate_group(snapshot, inputs, bundle, as_of_day, summary, score_policy))
                else:
                    summary.update(fit_team_candidate(snapshot, inputs, bundle, as_of_day, kind, score_policy))
            else:
                if kind != 'legacy_pytorch':
                    raise ValueError('Select a team Gold snapshot to use a team candidate algorithm')
                from pipelines.retraining.educational import fit_candidate

                summary['metrics'] = fit_candidate(inputs, bundle, score_policy)
                summary['comparison'] = compare_reference(snapshot, inputs[1], summary['metrics'],
                                                          inputs[3] is not None, as_of_day, score_policy)
            summary['status'] = 'candidate_ready'
        current_files, _ = snapshot_paths(snapshot)
        if current_files.keys() != summary['input_sha256'].keys() or any(
            sha256(snapshot / name) != digest for name, digest in summary['input_sha256'].items()
        ):
            raise ValueError('The input snapshot changed during the candidate run')
        (bundle / 'result.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
        bundle.rename(output)
    LOGGER.info('status=%s as_of_day=%s score_policy=%s counts=%s audit=%s comparison_status=%s',
                summary['status'], as_of_day, score_policy['policy_version'], summary['counts'],
                {split: {k: v for k, v in audit.items() if k != 'feature_null_counts'}
                 for split, audit in summary['audit'].items()},
                summary.get('comparison', {}).get('status'))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--as-of-day', type=int, required=True)
    parser.add_argument('--candidate-model', choices=('lightgbm', 'xgboost', 'pytorch_mlp', 'both'))
    policy_arguments(parser)
    args = parser.parse_args()
    print(json.dumps(run_candidate(args.snapshot, args.output, args.as_of_day,
                                   candidate_model=args.candidate_model,
                                   score_policy=policy_from_arguments(args)), indent=2))


if __name__ == '__main__':
    main()
