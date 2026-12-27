"""Render the held-out comparison and, when available, development sweep."""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.font_manager as fonts
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter


OUT = Path(__file__).resolve().parents[2] / "docs/eval/v4"
PAPER, INK, MUTED, TRACK = "#FCFDFE", "#132C3D", "#485F70", "#E6EDF2"
SLATE, OCHRE, GREEN = "#476387", "#A65315", "#007568"
STRATEGIES = {
    "fast": ("原生 Qwen", "关闭思考", SLATE),
    "think": ("全量 CoT", "全部开启思考", OCHRE),
    "adaptive": ("自适应 CoT", "含精确数学工具", GREEN),
}


def _figure(section, title, subtitle):
    available = {f.name for f in fonts.fontManager.ttflist}
    font = next((name for name in ("PingFang SC", "Noto Sans CJK SC", "Microsoft YaHei",
                                  "Source Han Sans SC", "Heiti SC", "Heiti TC", "WenQuanYi Zen Hei")
                 if name in available), None)
    if not font:
        raise RuntimeError("Install a Chinese font such as Noto Sans CJK SC")
    plt.rcParams.update({"font.family": [font], "text.color": INK, "axes.unicode_minus": False})
    fig = plt.figure(figsize=(15, 9.4), facecolor=PAPER)
    fig.text(.046, .932, "MathTutor Bench    /    V4", color=GREEN, fontsize=15, weight=600)
    fig.text(.954, .932, section, ha="right", color=MUTED, fontsize=13)
    fig.text(.046, .852, title, fontsize=28, weight=600)
    fig.text(.046, .797, subtitle, color=MUTED, fontsize=13)
    return fig


def _rule(fig, y):
    fig.add_artist(Line2D([.046, .954], [y, y], transform=fig.transFigure, color="#CDD9E1", lw=1))


def _bar(fig, x, y, width, height, color, alpha=1):
    fig.add_artist(Rectangle((x, y), width, height, color=color, linewidth=0, alpha=alpha,
                             transform=fig.transFigure))


def comparison(scores):
    n, arms = scores["n"], scores["arms"]
    if n <= 0 or any(arms[k]["n"] != n or not 0 <= arms[k]["correct"] <= n for k in STRATEGIES):
        raise ValueError("A complete three-way comparison is required")
    routes = arms["adaptive"]["mode_counts"]
    if sum(routes.values()) != n:
        raise ValueError("Inconsistent adaptive routing counts")
    sizes = {size for arm in arms.values() for size in arm["batch_sizes"]}
    wave = f"每批 {next(iter(sizes))} 题" if len(sizes) == 1 else "分批运行"
    fig = _figure("留出测试集   /   三组独立运行", "Qwen3-4B 在三种推理策略下的表现",
                  f"{n:,} 道中文数学选择题   ·   {scores['families']} 个题族   ·   {wave}   ·   "
                  "三组使用相同题目，截断或无法识别的回答均计错")
    a, b, c, width = .235, .477, .743, .204
    for x, title in [(.046, "推理策略"), (a, "正确率"), (b, "每题平均用量（tokens）"), (c, "平均完成时间（秒）")]:
        fig.text(x, .717, title, size=15, weight=600)
    _rule(fig, .695)
    token_max = max(1, *(arm["mean_total_tokens"] for arm in arms.values()))
    time_max = max(.001, *(max(arm["mean_latency_ms"], arm["p95_latency_ms"]) for arm in arms.values()))
    for i, (key, (label, info, color)) in enumerate(STRATEGIES.items()):
        arm = arms[key]
        y = .623 - .16 * i
        fig.text(.046, y, label, size=19, color=color, weight=600)
        fig.text(.046, y-.037, info, size=12, color=MUTED)
        fig.text(.046, y-.071, f"{60 * arm['items_per_second']:,.2f} 题 / 分钟", size=12, color=MUTED)
        fig.text(a, y, f"{arm['correct']/n:.2%}", size=20, color=color, weight=600)
        fig.text(b, y, f"{arm['mean_total_tokens']:,.1f}", size=20, color=color, weight=600)
        fig.text(c, y, f"{arm['mean_latency_ms']/1000:,.2f}", size=20, color=color, weight=600)
        for x in (a, b, c):
            _bar(fig, x, y-.036, width, .015, TRACK)
        _bar(fig, a, y-.036, width * arm["correct"]/n, .015, color)
        fig.text(a, y-.071, f"答对 {arm['correct']:,} 题   ·   截断 {arm['capped']:,} 题", size=12, color=MUTED)
        split = width * arm["mean_input_tokens"] / token_max
        _bar(fig, b, y-.036, split, .015, color, alpha=.45)
        _bar(fig, b+split, y-.036, width * arm["mean_output_tokens"] / token_max, .015, color)
        fig.text(b, y-.071, f"输入 {arm['mean_input_tokens']:,.1f}   ·   输出 {arm['mean_output_tokens']:,.1f}",
                 size=12, color=MUTED)
        _bar(fig, c, y-.036, width * arm["mean_latency_ms"] / time_max, .015, color)
        marker = c + width * arm["p95_latency_ms"] / time_max
        _bar(fig, marker-.001, y-.042, .002, .027, INK)
        fig.text(c, y-.071, f"P95  {arm['p95_latency_ms']/1000:,.2f} 秒", size=12, color=MUTED)
    _rule(fig, .19)
    fig.text(.046, .132, "自适应组", size=15, weight=600)
    x = .235
    for name, label, color in [("tool", "工具直接求解", GREEN), ("fast", "关闭思考", SLATE),
                               ("think", "开启思考", OCHRE)]:
        _bar(fig, x, .134, .012, .018, color)
        fig.text(x+.019, .133, f"{label}  {routes[name]:,} 题", size=13, color=INK)
        x += .242
    fig.text(.046, .077, "单题耗时从批次启动计至该题选项可用，包含批内等待。竖线标示第 95 百分位耗时，吞吐量按各批次总耗时计算。",
             size=11.5, color=MUTED)
    fig.text(.046, .039, "工具直接答题时，输入和输出均为 0 tokens。平均用量包含所有题目和思考过程消耗。",
             size=11.5, color=MUTED)
    return fig


def calibration(report):
    rows = sorted(report["sweep"], key=lambda r: r["threshold"])
    threshold = report["policy"]["threshold"]
    chosen, = [r for r in rows if r["threshold"] == threshold]
    n = chosen["n"]
    budget = report["calibration_token_cap"] / n
    if not chosen["feasible"] or any(r["n"] != n for r in rows):
        raise ValueError("Inconsistent development threshold sweep")
    fig = _figure("开发集   /   按题族交叉验证", "什么时候值得开启思考模式？",
                  f"{n:,} 道开发题   ·   比较 {len(rows)} 个阈值   ·   "
                  "工具未能直接求解时，预测的正确率增益达到阈值才开启思考")
    xs = [r["threshold"] for r in rows]
    accuracy = [r["correct"] / n for r in rows]
    held_out = [r["output_tokens"] / n for r in rows]
    refit = [r["refit_output_tokens"] / n for r in rows]
    acc = fig.add_axes([.095, .472, .556, .202], facecolor="none")
    cost = fig.add_axes([.095, .154, .556, .202], facecolor="none", sharex=acc)
    for ax in (acc, cost):
        ax.spines[:].set_visible(False)
        ax.set_xlim(xs[0]-.02, xs[-1]+.02)
        ax.tick_params(length=0, colors=MUTED, labelsize=11, pad=8)
        ax.grid(axis="y", color=TRACK, lw=.9)
        ax.fill_between(xs, 0, 1, where=[r["feasible"] for r in rows], step="mid",
                        transform=ax.get_xaxis_transform(), color="#E3F3EE", zorder=0)
        ax.axvline(threshold, color=GREEN, linewidth=1.6, linestyle="--")
    acc.tick_params(labelbottom=False)
    acc.yaxis.set_major_formatter(PercentFormatter(1, decimals=1))
    acc.plot(xs, accuracy, color=SLATE, lw=2.4)
    acc.plot(threshold, chosen["correct"]/n, "o", color=GREEN, ms=9, markeredgecolor=PAPER)
    cost.plot(xs, held_out, color=SLATE, lw=2.5, label="折外")
    cost.plot(xs, refit, color=OCHRE, lw=1.6, ls="--", label="重拟合")
    cost.axhline(budget, color=INK, linestyle=":", lw=1.6, label="预算上限")
    cost.plot(threshold, chosen["output_tokens"]/n, "o", color=GREEN, ms=9, markeredgecolor=PAPER)
    cost.set_ylim(bottom=0)
    cost.legend(loc="lower right", bbox_to_anchor=(1.02, 1.03), frameon=False, ncol=3, fontsize=11.5)
    cost.set_xlabel("开启思考的最低增益分数", labelpad=12, size=12, color=MUTED)
    fig.text(.046, .713, "折外正确率", color=INK, size=15, weight=600)
    fig.text(.046, .393, "平均输出 tokens / 题", color=INK, size=15, weight=600)
    fig.text(.709, .713, "选定阈值", size=15, weight=600)
    fig.text(.709, .626, f"{threshold:.2f}", size=34, color=GREEN, weight=600)
    fig.text(.709, .574, f"折外正确率   {chosen['correct']/n:.2%}", size=14, weight=600)
    fig.text(.709, .515, "开发集每题平均输出", size=13, color=MUTED)
    for i, (label, value) in enumerate([("折外", chosen["output_tokens"]/n),
                                         ("重拟合", chosen["refit_output_tokens"]/n),
                                         ("预算上限", budget)]):
        y = .463 - .052 * i
        fig.text(.709, y, label, size=13, color=INK)
        fig.text(.943, y, f"{value:,.1f} tokens", ha="right", size=13, color=INK)
    fig.text(.709, .287, "浅绿色区域满足开发集预算", size=13, color=GREEN, weight=600)
    fig.text(.709, .236, "折外和重拟合的平均输出均须", size=12.5, color=MUTED)
    fig.text(.709, .193, "不超过全量 CoT 的 50%。", size=12.5, color=MUTED)
    fig.text(.709, .144, "测试集实际用量另行测量。", size=12.5, color=MUTED)
    fig.text(.046, .026, "在满足预算的阈值中，先选折外答对题数最多的一项。若答对数相同，优先选折外用量较低的一项，再选较高阈值。",
             size=11.5, color=MUTED)
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT, help="Directory containing the JSON reports")
    parser.add_argument("--calibration-only", action="store_true", help="Plot the development run before testing")
    args = parser.parse_args()
    charts = []
    if not args.calibration_only:
        charts.append(("test_scores.json", "comparison.png", comparison))
    if args.calibration_only or (args.out / "calibration.json").exists():
        charts.append(("calibration.json", "calibration.png", calibration))
    for source, dest, chart in charts:
        fig = chart(json.loads((args.out / source).read_text(encoding="utf8")))
        fig.savefig(args.out / dest, dpi=175)
        plt.close(fig)


if __name__ == "__main__":
    main()
