# syntax=docker/dockerfile:1
# fraud-detection-mlops 최초 학습 이미지 (pipelines/training)
# 빌드:  docker build -f deploy/docker/training.Dockerfile -t fraudops-training:local .  (저장소 루트)
# 실행:  README.md "Docker 로 재현" 참고. 원본 데이터는 이미지에 넣지 않고 /data/raw 로 마운트한다.
FROM python:3.13-slim

WORKDIR /app
COPY requirements/ ./requirements/
# (사내 프록시 인증서가 필요한 환경만 --secret id=pipcert,src=<ca.crt> 로 전달. 없으면 무시)
RUN --mount=type=secret,id=pipcert,required=false \
    if [ -f /run/secrets/pipcert ]; then export PIP_CERT=/run/secrets/pipcert; fi; \
    pip install --no-cache-dir -r requirements/training.txt koreanize-matplotlib==0.1.1

ENV LD_LIBRARY_PATH=/opt/omp
# LightGBM 은 OpenMP(libgomp.so.1) 가 필요하다. apt 대신 scikit-learn 휠에 포함된 libgomp 를 연결한다.
# 한글 그래프: koreanize-matplotlib 에 포함된 나눔고딕을 matplotlib 폰트 폴더로 복사한다.
RUN set -e; SP=$(python -c "import site;print(site.getsitepackages()[0])"); \
    mkdir -p /opt/omp && cp "$(ls $SP/scikit_learn.libs/libgomp*.so* | head -1)" /opt/omp/libgomp.so.1; \
    cp $SP/koreanize_matplotlib/fonts/*.ttf $SP/matplotlib/mpl-data/fonts/ttf/; \
    python -c "import lightgbm; from matplotlib import font_manager as f; print('lightgbm', lightgbm.__version__, 'Nanum', any('Nanum' in x.name for x in f.fontManager.ttflist))"

# PyTorch MLP 후보까지 재현하려면: --build-arg WITH_TORCH=1 (CPU 휠, download.pytorch.org 접속 필요)
ARG WITH_TORCH=0
RUN --mount=type=secret,id=pipcert,required=false \
    if [ -f /run/secrets/pipcert ]; then export PIP_CERT=/run/secrets/pipcert; fi; \
    if [ "$WITH_TORCH" = "1" ]; then \
      pip install --no-cache-dir -r requirements/torch.txt --index-url https://download.pytorch.org/whl/cpu; fi

COPY packages/fraud_core ./packages/fraud_core
RUN pip install --no-cache-dir --no-deps ./packages/fraud_core
COPY pipelines ./pipelines

ENV PYTHONUNBUFFERED=1 \
    MPLCONFIGDIR=/tmp/mpl \
    RAW_DIR=/data/raw \
    MLFLOW_TRACKING_URI=sqlite:////app/pipelines/training/mlflow/mlflow.db

# 학습 기록에 남길 코드 버전: --build-arg CODE_VERSION=$(git rev-parse HEAD)
ARG CODE_VERSION=unknown
ENV FRAUDOPS_CODE_VERSION=${CODE_VERSION}

# 산출물: data(메달리온), artifacts(서빙 묶음·그림), mlflow(로컬 추적 DB). 마운트해서 밖으로 꺼낸다.
VOLUME ["/app/pipelines/training/data", "/app/pipelines/training/artifacts", "/app/pipelines/training/mlflow"]
CMD ["python", "-m", "pipelines.training.run_all"]
