"""python -m pipelines.training.experiments.tuning.plot <summary.csv> <그림 폴더> [한글 글꼴 .ttf]

설정마다 선택 구간(146~161일) PR-AUC 를 그린다. 테스트 구간은 고르는 데 쓰지 않으므로 그리지 않는다.
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import MaxNLocator

from pipelines.training.experiments.chart_style import BLUE, MUTED, ORANGE, style

PANELS = {
    "MLP (층 구조·드롭아웃·사기 가중)": {
        "mlp_256_128": "256-128 (기존)", "mlp_128_64": "128-64", "mlp_512_256": "512-256",
        "mlp_512_256_128": "512-256-128", "mlp_256_128_drop4": "256-128, 드롭아웃 0.4",
        "mlp_256_128_pw1": "256-128, 사기 가중 없음", "mlp_512_256_128_pw1": "512-256-128, 사기 가중 없음"},
    "LightGBM (기존 설정에서 한두 가지만 변경)": {
        "gap_lgbm_p3_lib47": "잎 255·최소 200 (기존)", "wide_l511_m200": "잎 511", "wide_l255_m400": "최소 400",
        "wide_l511_m400": "잎 511·최소 400", "wide_l1023_m400": "잎 1023·최소 400", "wide_l255_c3": "피처 30%씩",
        "wide_l255_lam10": "L2 규제 10", "wide_l255_lr3": "학습률 0.03·나무 1300"},
}


def main(rows: pd.DataFrame, out: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for ax, (title, names) in zip(axes, PANELS.items(), strict=True):
        values = rows.select_ap.reindex(list(names))
        base, best = values.iloc[0], values.idxmax()
        for i, (name, value) in enumerate(values.items()):
            ax.plot(value, i, "o", ms=11, color=ORANGE if name == best else BLUE)
            ax.annotate(f"{value:.3f}", (value, i), (0, 9), textcoords="offset points", ha="center", fontsize=11,
                        bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
        ax.axvline(base, color=MUTED, lw=1.2, ls="--")
        ax.set_yticks(range(len(names)), names.values())
        ax.set_ylim(len(names) - .4, -.8)
        margin = (values.max() - values.min()) * .15
        ax.set_xlim(values.min() - margin, values.max() + margin)
        ax.xaxis.set_major_locator(MaxNLocator(4))
        ax.set(title=title, xlabel="선택 구간 PR-AUC (좌우 축 범위가 다름)")
    fig.text(.01, .01, "146~161일, 시드 42. 점선은 기존 설정, 주황은 가장 높은 설정", color=MUTED, fontsize=11)
    fig.tight_layout(rect=(0, .04, 1, 1))
    fig.savefig(out / "tuning.png", dpi=130)


if __name__ == "__main__":
    style(sys.argv[3] if len(sys.argv) > 3 else None)
    main(pd.read_csv(sys.argv[1], index_col="name"), Path(sys.argv[2]))
