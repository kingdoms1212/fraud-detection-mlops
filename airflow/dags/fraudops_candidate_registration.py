"""Register the candidate an administrator approved after reading the comparison of a retraining request.

The backend starts this DAG (POST /admin/retraining/requests/{key}/registration) and reads finalize_result.
"""

from datetime import datetime, timedelta, timezone
import logging
import os
from pathlib import Path

from airflow.sdk import dag, get_current_context, task

from pipelines.retraining.failures import notify_final_failure, run_with_retry_policy

LOGGER = logging.getLogger(__name__)


@dag(
    dag_id='fraudops_candidate_registration',
    start_date=datetime(2026, 12, 23, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=timedelta(minutes=40),
    default_args={'on_failure_callback': notify_final_failure},
    tags=['fraudops', 'retraining'],
)
def fraudops_candidate_registration():
    @task(retries=1, retry_delay=timedelta(minutes=1), execution_timeout=timedelta(minutes=15))
    def register_candidate():
        from pipelines.retraining.registration import register_approved_request

        dag_run = get_current_context()['dag_run']
        return run_with_retry_policy(
            'register_candidate', register_approved_request, dag_run.conf or {},
            Path(os.environ['FRAUDOPS_RETRAIN_OUTPUT']), run_id=dag_run.run_id)

    @task(execution_timeout=timedelta(minutes=5))
    def finalize_result(result):
        LOGGER.info('dag_run_id=%s registration=%s', get_current_context()['dag_run'].run_id, result)
        return result

    finalize_result(register_candidate())


registration_dag = fraudops_candidate_registration()
