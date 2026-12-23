"""학습 한 번이 어떤 코드·라이브러리·데이터로 나왔는지 남긴다. MLflow 태그와 서빙 묶음 meta.json 이 같은 값을 쓴다."""

import json
import os
import platform
import subprocess
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

LIBRARIES = ('pandas', 'numpy', 'scikit-learn', 'lightgbm', 'xgboost-cpu', 'torch', 'mlflow')


def code_version():
    """이미지에서는 빌드할 때 넣은 값, 저장소에서는 git 커밋. 커밋하지 않은 수정이 있으면 -dirty 를 붙인다."""
    if os.getenv('FRAUDOPS_CODE_VERSION'):
        return os.environ['FRAUDOPS_CODE_VERSION']
    try:
        return subprocess.run(['git', 'describe', '--always', '--dirty', '--abbrev=40', '--exclude=*'],
                              cwd=Path(__file__).parent, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return 'unknown'


def library_versions():
    found = {}
    for name in LIBRARIES:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            continue
    return found


def run_versions(data):
    """data: 학습에 쓴 파일 이름별 SHA-256."""
    return {'code': code_version(), 'python': platform.python_version(), 'libraries': library_versions(),
            'data_sha256': dict(data)}


def mlflow_tags(versions):
    return {'fraudops.code_version': versions['code'], 'fraudops.python': versions['python'],
            'fraudops.libraries': json.dumps(versions['libraries'], sort_keys=True),
            'fraudops.data_sha256': json.dumps(versions['data_sha256'], sort_keys=True)}
