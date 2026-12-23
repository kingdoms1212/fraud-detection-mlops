"""python -m pipelines.training.experiments.version_gap.plot <summary.csv> <그림 폴더> [한글 글꼴 .ttf]"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from pipelines.training.experiments.chart_style import BLUE, ORANGE, style

MODELS = {"gap_lgbm": "LightGBM", "gap_xgb": "XGBoost"}


def main(rows: pd.DataFrame, out: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 5), sharey=True)
    panels = (("missed_fraud", "점수 기준 71점을 그대로 쓰면"), ("missed_at_same_volume", "같은 건수(1,132건)를 골라내면"))
    for ax, (column, title) in zip(axes, panels, strict=True):
        for i, (prefix, _) in enumerate(MODELS.items()):
            for shift, version, color in ((-.2, "p2", BLUE), (.2, "p3", ORANGE)):
                values = rows[rows.name.str.startswith(f"{prefix}_{version}") & ~rows.name.str.contains("lib46")][column]
                mean = values.mean()
                ax.bar(i + shift, mean, .37, color=color, label=f"pandas {version[1]}" if i == 0 else None)
                ax.plot([i + shift] * 2, [values.min(), values.max()], color="#191919", lw=1.5)
                ax.text(i + shift, values.max() + 20, f"{mean:,.0f}", ha="center")
        ax.set_xticks(range(len(MODELS)), MODELS.values())
        ax.set(title=title, ylim=(0, 1600))
    axes[0].set_ylabel("놓친 사기 (건, 전체 2,209건)")
    axes[1].legend(frameon=False, loc="upper right", ncols=2)
    fig.text(.01, .01, "162~182일 58,731건, 시드 42·11·101 평균. 세로선은 시드별 최소~최대", color="#666666", fontsize=11)
    fig.tight_layout(rect=(0, .04, 1, 1))
    fig.savefig(out / "version-gap.png", dpi=130)


if __name__ == "__main__":
    style(sys.argv[3] if len(sys.argv) > 3 else None)
    main(pd.read_csv(sys.argv[1]), Path(sys.argv[2]))
