FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    FRAUDOPS_DB_HOST=host.docker.internal \
    MLFLOW_TRACKING_URI=http://host.docker.internal:5000

WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements/ml.txt requirements/backend.txt requirements/
RUN python -m pip install --no-cache-dir -r requirements/backend.txt
COPY packages/fraud_core packages/fraud_core
RUN python -m pip install --no-cache-dir --no-deps ./packages/fraud_core
COPY backend backend

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).close()"]
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
