# 재학습 실행 환경: 라이브러리만 담는다. 코드는 airflow-runtime.Dockerfile 이 올린다.
FROM apache/airflow:slim-3.1.8-python3.12

USER root
RUN apt-get update \
    && apt-get install --no-install-recommends --yes libgomp1 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*
USER airflow

ENV OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
COPY --chown=airflow:root requirements/ /tmp/requirements/
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu -r /tmp/requirements/torch.txt
RUN pip install --no-cache-dir -r /tmp/requirements/airflow.txt \
    && pip check
