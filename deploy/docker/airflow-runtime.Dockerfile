ARG AIRFLOW_BASE=fraudops-airflow-base:local
FROM ${AIRFLOW_BASE}

# DAG 는 pipelines(재학습·드리프트)와 backend.smtp_mail(실패 알림)을 import 한다
ENV PYTHONPATH=/opt/fraudops/shared
COPY --chown=airflow:root packages/fraud_core /tmp/fraud_core
RUN pip install --no-cache-dir --no-deps /tmp/fraud_core
COPY --chown=airflow:root backend/__init__.py backend/smtp_mail.py /opt/fraudops/shared/backend/
COPY --chown=airflow:root pipelines/ /opt/fraudops/shared/pipelines/
COPY --chown=airflow:root airflow/dags/ /opt/fraudops/dags/
# 재학습 결과에 남길 코드 버전: --build-arg CODE_VERSION=$(git rev-parse HEAD)
ARG CODE_VERSION=unknown
ENV FRAUDOPS_CODE_VERSION=${CODE_VERSION}
