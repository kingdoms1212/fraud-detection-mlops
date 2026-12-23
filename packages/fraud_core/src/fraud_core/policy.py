"""점수 구간 규칙. 결정권은 백엔드 정책에 있고, 여기서는 같은 경계로 구간 이름을 붙인다."""
import numpy as np

from fraud_core.config import POLICY_BANDS


def policy_points(bands: dict | None = None) -> dict:
    """구간 이름별 시작 점수(0~100 정수). bands 를 안 주면 config 의 초기값(51/71/81)을 쓴다."""
    bands = POLICY_BANDS if bands is None else bands
    if list(bands) != list(POLICY_BANDS):
        raise ValueError(f"구간은 {list(POLICY_BANDS)} 순서로 모두 있어야 함: {list(bands)}")
    points = {n: round(v * 100) for n, v in bands.items()}
    if any(abs(v * 100 - points[n]) > 1e-6 for n, v in bands.items()):
        raise ValueError(f"구간 시작 점수는 1점 단위여야 함: {bands}")
    edges = list(points.values())
    if edges[0] != 0 or edges[-1] > 100 or any(a >= b for a, b in zip(edges, edges[1:])):
        raise ValueError(f"구간 시작 점수는 0에서 시작해 100 이하로 커져야 함: {points}")
    return points


def score_band(p, bands: dict | None = None) -> np.ndarray:
    """서버와 같은 방식으로 구간 이름을 붙인다 (원점수 >= 시작 점수 / 100).

    점수에 100 을 곱해 비교하면 0.55 * 100 = 55.00000000000001 이라 55점대가 아래 구간으로 밀린다.
    """
    points = policy_points(bands)
    edges = [v / 100 for v in points.values()]
    idx = np.searchsorted(edges, np.asarray(p, dtype=float), side="right") - 1
    return np.array(list(points), dtype=object)[np.clip(idx, 0, len(edges) - 1)]
