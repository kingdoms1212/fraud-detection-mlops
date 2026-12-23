"""관리자가 승인한 재학습 결과를 MLflow 후보(challenger)로 등록한다. 운영 모델(champion)은 바꾸지 않는다.

학습이 끝난 뒤 사람이 결과를 보고 승인하므로 학습 DAG 와 나눈다. 비교한 뒤 상황이 바뀌었으면
등록하지 않고 이유를 돌려준다. 다시 비교해야 하는 경우라 재시도해도 결과가 같다.
"""

import hashlib
import json
import os
from pathlib import Path

from fraud_core.config import CANDIDATE_MODELS, REGISTERED_MODEL_NAME
from pipelines.retraining.policy import current_policy, policy_change
from pipelines.retraining.registry import register_challenger
from pipelines.retraining.status import write_status

FIELDS = {'request_id', 'candidate', 'approved_by', 'reason'}


def validate_registration(conf):
    if not isinstance(conf, dict) or set(conf) != FIELDS:
        raise ValueError(f'registration requires exactly {sorted(FIELDS)}')
    if any(not isinstance(conf[name], str) or not conf[name].strip() for name in FIELDS):
        raise ValueError('registration fields must be nonempty strings')
    if conf['candidate'] not in CANDIDATE_MODELS:
        raise ValueError(f'candidate must be one of {sorted(CANDIDATE_MODELS)}')
    return conf


def champion_version(client):
    return str(client.get_model_version_by_alias(REGISTERED_MODEL_NAME, 'champion').version)


def register_approved_request(conf, output_root, *, run_id, policy_reader=None):
    import mlflow

    conf = validate_registration(conf)
    directory = Path(output_root) / 'service-requests' / hashlib.sha256(conf['request_id'].encode()).hexdigest()[:24]
    status = json.loads((directory / 'status.json').read_text(encoding='utf-8'))
    comparison = status.get('comparison') or {}
    if status.get('state') != 'completed' or not comparison.get('approved'):
        raise ValueError('Only a completed comparison that passed the approval checks can be registered')
    if comparison.get('selected') != conf['candidate']:
        raise ValueError('Only the recommended candidate can be registered')

    context = status['comparison_context']
    policy_now = current_policy(context['score_policy'], reader=policy_reader)
    change = policy_change(context['score_policy'], policy_now)
    if change is not None:
        return {'state': 'blocked', 'reason': 'score_policy_changed', **change}
    mlflow.set_tracking_uri(os.environ['MLFLOW_TRACKING_URI'])
    client = mlflow.MlflowClient()
    champion = champion_version(client)
    if champion != str(comparison['reference_version']):
        return {'state': 'blocked', 'reason': 'champion_changed', 'champion_version': champion,
                'compared_champion_version': str(comparison['reference_version'])}

    registered = register_challenger(
        directory / 'snapshot', Path(status['result_path']).parent / conf['candidate'],
        Path(os.environ['FRAUDOPS_MODEL_ARTIFACTS']), policy_now=policy_now)
    version = registered['model_version']
    for name, value in (('retraining_request', conf['request_id']), ('approved_by', conf['approved_by']),
                        ('approval_reason', conf['reason'])):
        client.set_model_version_tag(REGISTERED_MODEL_NAME, version, name, value)
    result = {'state': 'registered', 'model_version': version, 'mlflow_run_id': registered['mlflow_run_id'],
              'candidate': conf['candidate'], 'approved_by': conf['approved_by'], 'dag_run_id': run_id}
    write_status(directory / 'registration.json', result)
    return result
