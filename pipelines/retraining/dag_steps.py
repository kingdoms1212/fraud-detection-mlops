"""What each fraudops_retraining task does. The DAG file only holds order, retries and time limits."""

import hashlib
import json
import logging
import os
from pathlib import Path

from fraud_core import config
from pipelines.retraining.admin_request import normalize_request, run_admin_request, selected_transactions
from pipelines.retraining.policy import current_policy, fix_run_policy, normalize_policy, policy_change
from pipelines.retraining.registry import register_challenger
from pipelines.retraining.runner import run_candidate
from pipelines.retraining.service_request import run_service_request
from pipelines.retraining.snapshot import prepare_inputs, sha256, snapshot_paths

LOGGER = logging.getLogger(__name__)


def validate_conf(conf):
    if 'service_request' in conf and 'admin_request' in conf:
        raise ValueError('Choose service_request or admin_request')
    register = conf.get('register_challenger', False)
    if type(register) is not bool:
        raise ValueError('register_challenger must be a boolean')
    if conf.get('candidate_model') == 'both' and (register or 'admin_request' in conf):
        raise ValueError('Use two-candidate mode for comparison without automatic registration')
    if 'service_request' in conf:
        if register:
            raise ValueError('Service requests return comparison results for backend review')
        if 'score_policy' in conf:
            raise ValueError('Service requests read the score policy from the database')
    elif type(conf.get('as_of_day')) is not int or conf['as_of_day'] < 0:
        raise ValueError('Trigger config requires a nonnegative integer as_of_day')
    if 'score_policy' in conf:
        normalize_policy(conf['score_policy'], 'input')


def run_key(dag_run):
    return hashlib.sha256(dag_run.run_id.encode()).hexdigest()[:24]


def run_policy(dag_run):
    """The score policy of a snapshot run: read at its first task, then read back from the same file."""
    conf = dag_run.conf or {}
    path = Path(os.environ['FRAUDOPS_RETRAIN_OUTPUT']) / 'run-policies' / f'{run_key(dag_run)}.json'
    return fix_run_policy(path, conf.get('score_policy'))


def service_phase(dag_run, phase):
    conf = dag_run.conf or {}
    result = run_service_request(
        conf['service_request'], Path(os.environ['FRAUDOPS_RETRAIN_OUTPUT']),
        run_id=dag_run.run_id, candidate_model=conf.get('candidate_model'), phase=phase,
    )
    LOGGER.info('dag_run_id=%s phase=%s state=%s counts=%s reason=%s',
                dag_run.run_id, phase, result['state'], result.get('counts'), result.get('reason'))
    return result


def snapshot_check(conf):
    snapshot = Path(os.environ['FRAUDOPS_RETRAIN_SNAPSHOT'])
    if 'admin_request' in conf:
        selection = selected_transactions(snapshot, normalize_request(conf['admin_request']), conf['as_of_day'])
        if not selection['included_count']:
            return {'should_train': False, 'counts': {}, 'reason': 'no_eligible_selected_transactions'}
    summary, _ = prepare_inputs(snapshot, conf['as_of_day'], config.RETRAIN_MIN_NEW_LABELS,
                                config.RETRAIN_MIN_NEW_FRAUD)
    return {'should_train': summary['status'] == 'ready', 'counts': summary['counts'],
            'reason': summary['status'], 'input_sha256': summary['input_sha256']}


def execute_snapshot_request(dag_run, expected_inputs=None):
    """Keep existing snapshot outputs, registration and retry identities."""
    conf = dag_run.conf or {}
    as_of_day = conf['as_of_day']
    snapshot = Path(os.environ['FRAUDOPS_RETRAIN_SNAPSHOT'])
    if expected_inputs is not None:
        files, _ = snapshot_paths(snapshot)
        if {name: sha256(path) for name, path in files.items()} != expected_inputs:
            raise ValueError('Prepared snapshot changed between validation and execution')
    output = Path(os.environ['FRAUDOPS_RETRAIN_OUTPUT']) / run_key(dag_run)
    policy = run_policy(dag_run)
    LOGGER.info('dag_run_id=%s as_of_day=%s snapshot=%s output=%s score_policy=%s',
                dag_run.run_id, as_of_day, snapshot, output, policy['policy_version'])
    if 'admin_request' in conf:
        admin_status = run_admin_request(
            snapshot, Path(os.environ['FRAUDOPS_RETRAIN_OUTPUT']), conf['admin_request'],
            as_of_day, run_id=dag_run.run_id, candidate_model=conf.get('candidate_model'), score_policy=policy,
        )
        if 'result_path' not in admin_status:
            return admin_status
        output = Path(admin_status['result_path']).parent
        result = json.loads((output / 'result.json').read_text(encoding='utf-8'))
    else:
        result = run_candidate(snapshot, output, as_of_day, candidate_model=conf.get('candidate_model'),
                               score_policy=policy)
    registration = None
    if conf.get('register_challenger', False) and result.get('comparison', {}).get('approved'):
        # Request item 5: a comparison made at other points is not approval evidence for the current policy.
        policy_now = current_policy(policy)
        change = policy_change(result.get('score_policy'), policy_now)
        if change is not None:
            registration = {'status': 'blocked_policy_changed', **change}
            LOGGER.warning('dag_run_id=%s registration blocked: compared at %s, current policy %s; '
                           'trigger a new run to compare again', dag_run.run_id,
                           change['compared_policy_version'], change['current_policy_version'])
        else:
            registered = register_challenger(snapshot, output, Path(os.environ['FRAUDOPS_MODEL_ARTIFACTS']),
                                             policy_now=policy_now)
            temporary = output / '.registry.json.tmp'
            temporary.write_text(json.dumps(registered, indent=2), encoding='utf-8')
            temporary.replace(output / 'registry.json')
            LOGGER.info('Registered challenger version=%s mlflow_run_id=%s',
                        registered['model_version'], registered['mlflow_run_id'])
            registration = {'status': 'registered', 'model_version': registered['model_version'],
                            'mlflow_run_id': registered['mlflow_run_id']}
    response = {'status': result['status'], 'result_path': str(output / 'result.json'),
                'counts': result['counts'], 'score_policy': result.get('score_policy', policy)}
    if registration is not None:
        response['registration'] = registration
    if conf.get('candidate_model') == 'both' and 'comparison' in result:
        response['comparison'] = result['comparison']
    if 'admin_request' in conf:
        response.update(request_id=admin_status['request_id'], status_path=admin_status['status_path'],
                        state=admin_status['state'], selection=admin_status['selection'])
    return response
