"""Render matched short-generation results or the earlier position-bias control."""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.font_manager as fonts
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

ROOT = Path(__file__).resolve().parents[2] / "docs/eval/v3"
COLORS = dict(qwen="#4B6385", deep="#A85412", v3="#007466")
NAMES = dict(qwen="Qwen3-4B", deep="DeepTutor Chat", v3="MathTutor 工具 + Qwen")
DOMAINS = {
    "overall": "全部学科", "high_school": "高中数学", "calculus": "微积分",
    "linear_algebra": "线性代数", "statistics": "统计学",
}
MUTED = "#415A69"
PAPER = "#FAFCFD"


def _rate(row, expected):
    if row["n"] != expected or not 0 <= row["correct"] <= expected:
        raise ValueError(f"Expected a complete {expected}-question score, got {row}")
    return row["correct"] / expected


def draw(result, reason, flexible, *, one_token=False):
    available = {f.name for f in fonts.fontManager.ttflist}
    font = next((f for f in ["PingFang SC", "Heiti TC", "Heiti SC", "Noto Sans CJK SC", "Microsoft YaHei",
                             "Source Han Sans SC", "WenQuanYi Zen Hei"] if f in available), None)
    if not font:
        raise RuntimeError("Install a Chinese font such as Noto Sans CJK SC")
    plt.rcParams.update({"font.family": [font], "text.color": "#122A39",
                         "axes.unicode_minus": False, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.spines.left": False,
                         "axes.spines.bottom": False})
    fig = plt.figure(figsize=(14, 8.2), facecolor=PAPER)
    fig.text(.05, .932, "MathTutor Bench   /   V3", size=14, color=COLORS["v3"], weight=600)
    title = "单 token 限选下的选项偏差" if one_token else "同一底模下，四选一数学题的正确率"
    fig.text(.05, .854, title, size=27, weight=600)
    subtitle = "Qwen3-4B  ·  关闭思考模式  ·  每题最多调用一次模型"
    if not one_token:
        subtitle += "  ·  短推理生成上限 192 tokens"
    fig.text(.05, .795, subtitle + "  ·  无效答案计错", size=13, color=MUTED)
    fig.text(.05, .705, "按题族留出的全部测试题", size=17, weight=600)
    mode = "单 token 限选 A–D" if one_token else "短推理后作答"
    fig.text(.05, .664, f"1,152 题  ·  每科 288 题  ·  {mode}", size=12, color=MUTED)
    fig.text(.645, .705, "三组系统的同题对照", size=17, weight=600)
    fig.text(.645, .664, "96 题  ·  短推理生成上限 192 tokens", size=12, color=MUTED)

    ax = fig.add_axes([.138, .214, .421, .395], facecolor="none")
    ax.set_xlim(0, 1)
    ax.set_ylim(-.6, 4.68)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#DCE5EB", linewidth=.8)
    ax.set_xticks([0, .25, .5, .75, 1])
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.tick_params(length=0, colors="#445D6B", labelsize=11, pad=9)
    ax.set_yticks([4, 3, 2, 1, 0], list(DOMAINS.values()), size=13, color="#132D3F")
    for index, key in enumerate(DOMAINS):
        for arm, off in [("qwen", .17), ("v3", -.17)]:
            y = 4 - index + off
            x = _rate(result["test"][key]["arms"][arm], 1152 if key == "overall" else 288)
            ax.barh(y, x, height=.286, color=COLORS[arm], zorder=3)
            # Keep very high values clear of the central divider, even at 100%.
            inside = x > .875
            ax.text(x + (-.016 if inside else .016), y, f"{x:.2%}",
                    ha="right" if inside else "left", va="center", size=10.5, weight=600,
                    color="white" if inside else COLORS[arm], zorder=4,
                    bbox=None if inside else dict(facecolor=PAPER, edgecolor="none", pad=.6))
    if one_token:
        ax.axvline(.25, lw=1, ls="--", color="#8393A3")
    fig.add_artist(plt.Line2D([.601, .601], [.155, .726], transform=fig.transFigure, color="#CBDCE3"))

    for i, arm in enumerate(["qwen", "deep", "v3"]):
        row = flexible["arms"][arm]
        strict = reason["arms"][arm]
        value = _rate(row, 96)
        _rate(strict, 96)
        y = .566 - .142 * i
        fig.text(.645, y, NAMES[arm], size=15, color=COLORS[arm], weight=600)
        fig.text(.952, y, f"{value:.2%}", size=17, ha="right", color=COLORS[arm], weight=600)
        plot = fig.add_axes([.645, y - .047, .307, .023])
        plot.set_xlim(0, 1)
        plot.barh(0, 1, color="#E5ECF1")
        plot.barh(0, value, color=COLORS[arm])
        plot.axis("off")
        fig.text(.645, y - .076,
                 f"末尾答案 {row['correct']}/{row['n']}     严格分行 {strict['correct']}/{strict['n']}",
                 size=11, color=MUTED)
    for arm, x in [("qwen", .139), ("v3", .291)]:
        fig.add_artist(plt.Rectangle((x, .126), .013, .015, transform=fig.transFigure, color=COLORS[arm]))
        label = "MathTutor V3" if one_token and arm == "v3" else NAMES[arm]
        fig.text(x + .02, .127, label, size=12, color=COLORS[arm])

    note = ("左侧 Qwen3-4B 全部选择 A。右侧按明确的末尾答案计分，并列出严格分行结果。" if one_token
            else "两侧均按明确的末尾答案计分。右侧 96 题是左侧测试集的子集，另列严格要求答案单独成行时的得分。")
    fig.text(.05, .065, note, size=11, color=MUTED)
    fig.text(.05, .029, "数学工具未命中时复用同题 Qwen3-4B 输出。DeepTutor Chat 关闭外部工具。"
             "合成题覆盖 12 个题族，选项正确率无法衡量教学效果。", size=11, color=MUTED)
    path = ROOT / ("position_bias.png" if one_token else "comparison.png")
    fig.savefig(path, dpi=175)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--one-token", action="store_true", help="Render the original position-bias control")
    args = parser.parse_args()

    def read(name):
        return json.loads((ROOT / name).read_text(encoding="utf8"))

    draw(read("bank_scores.json" if args.one_token else "full_reason_scores.json"),
         read("reason_scores.json"), read("format_scores.json"), one_token=args.one_token)


if __name__ == "__main__":
    main()
