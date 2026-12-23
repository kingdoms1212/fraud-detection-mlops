"""python -m pipelines.training.experiments.drift_cause.plot <result.json> <그림 폴더> [한글 글꼴 .ttf]"""
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt

from pipelines.training.experiments.chart_style import BLUE, MUTED, ORANGE, style


def weekly(result, out):
    rows = result["weekly"]
    x = [f"{r['start']}일~" for r in rows]
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(10, 7), sharex=True, height_ratios=(3, 2))
    top.plot(x, [r["recall_71"] * 100 for r in rows], color=BLUE, lw=2, marker="o", ms=8)
    for i in (0, len(rows) - 1):
        top.annotate(f"{rows[i]['recall_71']:.0%}", (i, rows[i]["recall_71"] * 100), (0, 10), textcoords="offset points", ha="center")
    top.set(ylim=(0, 65), ylabel="재현율 (%)", title="사기 재현율은 떨어졌는데 (71점 이상, v1)")
    bottom.plot(x, [r["psi_score"] for r in rows], color=BLUE, lw=2, marker="o", ms=8, label="위험 점수")
    bottom.plot(x, [r["psi_amount"] for r in rows], color=ORANGE, lw=2, marker="s", ms=8, label="거래 금액")
    bottom.axhline(.10, color=MUTED, lw=1.2, ls="--")
    bottom.text(len(x) - 1, .104, "변화 감지 기준 0.10", ha="right", color=MUTED)
    bottom.set(ylim=(0, .12), ylabel="PSI", title="감시 중인 점수·금액 분포는 거의 그대로")
    bottom.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, .85), ncols=2)
    bottom.set_xlabel("거래일 (7일씩)")
    fig.tight_layout()
    fig.savefig(out / "drift-weekly.png", dpi=130)


def groups(result, out):
    names = [("상품", "W"), ("상품", "C"), ("신원 정보", "없음"), ("신원 정보", "있음"),
             ("고객 이력", "학습 때 본 고객"), ("고객 이력", "처음 보는 고객")]
    found = [next(g for g in result["decomposition"][s]["groups"] if g["value"] == v) for s, v in names]
    fig, ax = plt.subplots(figsize=(10, 5))
    for i, g in enumerate(found):
        for shift, key, color in ((-.2, "recall_before", BLUE), (.2, "recall_after", ORANGE)):
            ax.bar(i + shift, g[key] * 100, .37, color=color, label={"recall_before": "102~130일", "recall_after": "162~182일"}[key] if i == 0 else None)
            ax.text(i + shift, g[key] * 100 + 1.2, f"{g[key]:.0%}", ha="center")
    ax.set_xticks(range(len(names)), [f"{s}\n{v}" for s, v in names])
    ax.set(ylim=(0, 85), ylabel="사기 재현율 (%)", title="거의 모든 거래 묶음에서 함께 떨어졌다 (71점 이상, v1)")
    ax.legend(frameon=False, loc="upper right", ncols=2)
    fig.tight_layout()
    fig.savefig(out / "drift-groups.png", dpi=130)


if __name__ == "__main__":
    style(sys.argv[3] if len(sys.argv) > 3 else None)
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    weekly(data, Path(sys.argv[2]))
    groups(data, Path(sys.argv[2]))
