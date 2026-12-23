"""폴더 사이 의존 방향을 지키는지 확인한다."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# 기능 → 불러 써도 되는 다른 기능
FEATURE_USES = {
    "payments": {"policy", "scoring"},
    "transactions": {"payments"},
    "dashboard": {"alerts"},
    "retraining": {"transactions"},
}


def imports(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            yield node.module
            yield from (f"{node.module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)


def modules(folder):
    return [(path, set(imports(path))) for path in (ROOT / folder).rglob("*.py")]


def test_shared_rules_do_not_depend_on_frameworks():
    banned = ("fastapi", "sqlalchemy", "airflow", "pymysql", "backend", "pipelines")
    for path, names in modules("packages/fraud_core/src"):
        assert not [name for name in names if name.split(".")[0] in banned], path


def test_backend_core_does_not_import_features():
    for path, names in modules("backend/core"):
        assert not [name for name in names if name.startswith("backend.features")], path


def test_features_only_use_allowed_features():
    base = ROOT / "backend" / "features"
    for path, names in modules("backend/features"):
        feature = path.relative_to(base).parts[0]
        used = {name.split(".")[2] for name in names if name.startswith("backend.features.") and name.count(".") >= 2}
        assert used - {feature} <= FEATURE_USES.get(feature, set()), path


def test_pipelines_do_not_import_the_api():
    for path, names in modules("pipelines"):
        assert not [name for name in names if name.startswith(("backend", "fastapi"))], path


def test_dag_files_only_load_light_modules_when_parsed():
    for path in (ROOT / "airflow" / "dags").glob("*.py"):
        top = {alias for node in ast.parse(path.read_text(encoding="utf-8")).body
               if isinstance(node, (ast.Import, ast.ImportFrom))
               for alias in ([node.module] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names])}
        assert not top & {"pandas", "numpy", "sklearn", "mlflow", "pipelines.retraining.dag_steps"}, path
