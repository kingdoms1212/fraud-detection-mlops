"""Query, validate, branch and train from an immutable retraining request."""

from datetime import datetime, timedelta, timezone
import logging
import os
from pathlib import Path

from airflow.sdk import dag, get_current_context, task

from pipelines.retraining.failures import notify_final_failure, notify_run_failure, run_with_retry_policy

LOGGER = logging.getLogger(__name__)
# pipelines.retraining.dag_steps loads pandas and scikit-learn, so each task imports it when it runs.
# The scheduler parses this file repeatedly and must stay light.


def minutes(name, default):
    """Read a positive time limit in minutes from the environment."""
    value = int(os.getenv(name, default))
    if value < 1:
        raise ValueError(f'{name} must be a positive number of minutes')
    return timedelta(minutes=value)


# Time limits (feedback 12-21 item 8). One stuck run must not hold the queue (max_active_runs=1).
# Training took about 8 minutes on the full 58,731-row evaluation snapshot (two-candidate run, 12-16).
QUERY_TIMEOUT = minutes('FRAUDOPS_QUERY_TIMEOUT_MINUTES', 10)
CHECK_TIMEOUT = minutes('FRAUDOPS_CHECK_TIMEOUT_MINUTES', 15)
TRAIN_TIMEOUT = minutes('FRAUDOPS_TRAIN_TIMEOUT_MINUTES', 60)
RESULT_TIMEOUT = minutes('FRAUDOPS_RESULT_TIMEOUT_MINUTES', 5)
RETRY = {'retries': 1, 'retry_delay': timedelta(minutes=1)}
# Longest path when every attempt runs to its limit: fetch, check and train twice each with a retry
# delay, then finalize = 2*10+1 + 2*15+1 + 2*60+1 + 5 = 178 minutes. The run limit stays above it so a
# stuck task fails (and alerts) at task level first; dagrun_timeout is only the safety net.
RUN_TIMEOUT = minutes('FRAUDOPS_RUN_TIMEOUT_MINUTES', 180)


@dag(
    dag_id='fraudops_retraining',
    start_date=datetime(2026, 12, 11, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=RUN_TIMEOUT,
    # Called for a task only after its last retry fails; the alert never changes the failed state.
    default_args={'on_failure_callback': notify_final_failure},
    # A run stopped by dagrun_timeout skips its running task, so only the DAG callback reports it.
    on_failure_callback=notify_run_failure,
    tags=['fraudops', 'retraining'],
)
def fraudops_retraining():
    @task(**RETRY, execution_timeout=QUERY_TIMEOUT)
    def fetch_transactions():
        return run_with_retry_policy('fetch_transactions', _fetch_transactions)

    def _fetch_transactions():
        from pipelines.retraining.dag_steps import run_policy, service_phase, validate_conf

        dag_run = get_current_context()['dag_run']
        conf = dag_run.conf or {}
        validate_conf(conf)
        if 'service_request' in conf:
            return service_phase(dag_run, 'fetch')
        snapshot = Path(os.environ['FRAUDOPS_RETRAIN_SNAPSHOT'])
        # Fix the score policy when the run starts (request item 1); later tasks read the same file.
        policy = run_policy(dag_run)
        LOGGER.info('dag_run_id=%s phase=fetch snapshot=%s score_policy=%s source=%s',
                    dag_run.run_id, snapshot, policy['policy_version'], policy['source'])
        return {'snapshot_path': str(snapshot), 'score_policy': policy}

    @task(**RETRY, execution_timeout=CHECK_TIMEOUT)
    def check_data():
        return run_with_retry_policy('check_data', _check_data)

    def _check_data():
        from pipelines.retraining.dag_steps import service_phase, snapshot_check

        dag_run = get_current_context()['dag_run']
        conf = dag_run.conf or {}
        if 'service_request' in conf:
            result = service_phase(dag_run, 'assess')
            return {'should_train': result['state'] == 'running', 'response': result}
        result = snapshot_check(conf)
        LOGGER.info('dag_run_id=%s phase=check counts=%s reason=%s',
                    dag_run.run_id, result['counts'], result['reason'])
        return result

    @task.branch
    def choose_training_path(check):
        target = 'train_candidate' if check['should_train'] else 'skip_training'
        LOGGER.info('dag_run_id=%s selected_task=%s', get_current_context()['dag_run'].run_id, target)
        return target

    @task(**RETRY, execution_timeout=TRAIN_TIMEOUT)
    def train_candidate(check):
        return run_with_retry_policy('train_candidate', _train_candidate, check)

    def _train_candidate(check):
        from pipelines.retraining.dag_steps import execute_snapshot_request, service_phase

        dag_run = get_current_context()['dag_run']
        if 'service_request' in (dag_run.conf or {}):
            return service_phase(dag_run, 'execute')
        return execute_snapshot_request(dag_run, check.get('input_sha256'))

    @task(execution_timeout=CHECK_TIMEOUT)
    def skip_training(check):
        from pipelines.retraining.dag_steps import execute_snapshot_request

        dag_run = get_current_context()['dag_run']
        if 'service_request' in (dag_run.conf or {}):
            return check['response']
        # The existing runner writes the same skip result without fitting a model.
        return execute_snapshot_request(dag_run, check.get('input_sha256'))

    @task(trigger_rule='none_failed_min_one_success', execution_timeout=RESULT_TIMEOUT)
    def finalize_result():
        context = get_current_context()
        results = context['ti'].xcom_pull(task_ids=['train_candidate', 'skip_training'])
        result = next((item for item in results if item is not None), None)
        if result is None:
            raise ValueError('No training or skip result was produced')
        LOGGER.info('dag_run_id=%s final_result=%s', context['dag_run'].run_id, result)
        return result

    fetched = fetch_transactions()
    checked = check_data()
    fetched >> checked
    choice = choose_training_path(checked)
    trained = train_candidate(checked)
    skipped = skip_training(checked)
    choice >> [trained, skipped]
    [trained, skipped] >> finalize_result()


retraining_dag = fraudops_retraining()
