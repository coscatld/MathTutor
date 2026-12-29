"""Draw publication figures from anonymized paired observations. No model required."""
from collections import defaultdict
from pathlib import Path
import argparse
import csv
import os

os.environ.setdefault("SOURCE_DATE_EPOCH", "1798502400")
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import Rectangle
import numpy as np

HERE = Path(__file__).resolve().parent
TASKS = ("C-Eval", "MMLU", "MATH-500", "GSM8K", "StepVerify", "Correction")
ARMS = ("raw", "v5", "v6")
INK, GREY, GRID, HAIR = "#142E41", "#425969", "#DDE4E6", "#ACC0C8"
RAW, OLD, NEW = "#677784", "#CC3311", "#0077BB"
V5_TEXT, V6_TEXT = "#A52A0E", "#005B8F"
WIDTH, HEIGHT = 516, 537
PAPER_INCHES = 175 / 25.4
mpl.rcParams.update({"font.family": "sans-serif", "font.size": 9, "axes.titlesize": 11,
                     "axes.labelsize": 10, "xtick.labelsize": 8, "ytick.labelsize": 8,
                     "legend.fontsize": 8, "figure.dpi": 300, "savefig.dpi": 600,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "hatch.linewidth": .55, "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "path",
                     "svg.hashsalt": "mathtutor-v6-paper", "pdf.compression": 9,
                     "axes.unicode_minus": True})


def read(name):
    with (HERE / name).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def summarize():
    data = read("paired.csv")
    groups = {int(r["problem"]) for r in data}
    assert len(data) == 222 and len(groups) == 186
    tasks, discordant = [], []
    for name in TASKS:
        rows = [r for r in data if r["task"] == name]
        n = len(rows)
        assert n == (72 if name == "StepVerify" else 30)
        count = [sum(int(r[a + "_ok"]) for r in rows) for a in ARMS]
        # Cluster the two independent decisions for each student's problem.
        discordant.append(tuple(sum(int(r["v6_ok"])-int(r["v5_ok"]) == v for r in rows) for v in (1, -1)))
        gain = defaultdict(int)
        for r in rows:
            gain[int(r["problem"])] += int(r["v6_ok"]) - int(r["v5_ok"])
        values = np.array([gain[i] for i in sorted(gain)])
        assert len(values) == (36 if n == 72 else 30)
        draws = np.random.default_rng(6104).integers(len(values), size=(10_000, len(values)))
        ci = np.percentile(values[draws].sum(axis=1) * (100/n), [2.5, 97.5])
        tasks.append((n, [100*c/n for c in count], 100*(count[2]-count[1])/n, ci))

    cases = [r for r in data if r["task"] == "StepVerify"]
    checks, costs = [], []
    for a in ARMS[1:]:
        by_case = {s: {int(r["problem"]): int(r[a + "_ok"]) for r in cases if r["solution"] == s}
                   for s in ("incorrect", "correct")}
        bad, good = by_case.values()
        assert bad.keys() == good.keys() and len(bad) == 36
        checks.append([100*v/36 for v in (sum(bad.values()), sum(good.values()),
                      sum(bad[j] * good[j] for j in good))])
        costs.append(dict(tokens=[sum(int(r[a+"_"+k]) for r in data) for k in ("in", "out")],
                          review=sum(int(r[a+"_out"]) for r in cases),
                          seconds=sum(float(r[a+"_ms"]) for r in data) / len(data) / 1000))

    extra = read("tools.csv")
    assert sum(int(r["problems"]) for r in extra) == 991
    tools = [(sum(int(r["problems"]) for r in extra if r[a] != "skip"),
              sum(int(r["problems"]) for r in extra if r[a] == "hit")) for a in ARMS[1:]]
    return tasks, checks, tools, costs, discordant


def family(zh):
    if not zh:
        return "DejaVu Sans"
    for name in ("Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC", "PingFang SC"):
        try:
            fm.findfont(fm.FontProperties(family=name), fallback_to_default=False)
            return name
        except ValueError:
            continue
    raise RuntimeError("A CJK font is required for the Chinese figure.")


def delta(x):
    return (f"{x:+.1f}" if abs(x) >= .05 else "0.0").replace("-", "−")


def draw(zh, directory, detail=False, preview=False):
    tasks, checks, tools, costs, discordant = summarize()
    cjk = family(zh)
    unit = PAPER_INCHES / WIDTH
    y0, y1 = (49, HEIGHT) if detail else (0, 307)
    lang = ("detail-" if detail else "harness-") + ("zh" if zh else "en")
    fig = plt.figure(figsize=(PAPER_INCHES, (y1-y0)*unit), facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, WIDTH), ylim=(y1, y0))
    ax.axis("off")
    tr = lambda cn, en: cn if zh else en

    def text(x, y, s, size=8.1, color=INK, bold=False, align="left"):
        face = cjk if any(ord(c) > 0x3000 for c in str(s)) else "DejaVu Sans"
        return ax.text(x, y, str(s), fontfamily=face, fontsize=size, color=color,
                       fontweight="bold" if bold else "normal",
                       va="center", ha=align, zorder=6)

    def line(x, y, xx, yy, color=GRID, width=.42, z=0, ls="-"):
        ax.plot((x, xx), (y, yy), color=color, lw=width, linestyle=ls,
                solid_capstyle="butt", zorder=z)

    def rect(x, y, w, h, color):
        # Hatched and solid bars remain distinct in monochrome.
        ax.add_patch(Rectangle((x, y), w, h, fc=color, ec="none", zorder=2))
        if color == OLD:
            ax.add_patch(Rectangle((x, y), w, h, fc="none", hatch="////",
                                   ec="white", lw=0, zorder=2.1))

    def mark(x, y, color, shape="o"):
        ax.plot(x, y, marker=shape, ms=5.4, color=color, markeredgecolor="white",
                markeredgewidth=.55, linestyle="none", zorder=4)

    def heading(x, y, letter, title):
        text(x, y, letter, 11, INK, True)
        text(x+15, y, title, 10.0, INK, True)

    def scale(fn, y0, y1, ticks):
        for value in ticks:
            x = fn(value)
            line(x, y0, x, y1, HAIR if value == 0 else GRID, .5)
            text(x, y1+8, str(value).replace("-", "−"), 8.1, GREY, align="center")
        line(fn(ticks[0]), y1, fn(ticks[-1]), y1, HAIR, .5)

    labels = (*TASKS[:4], tr("学生步骤诊断", "Step diagnosis"), tr("学生纠错终值", "Final answer"))

    if not detail:
        # Figure 1. Horizontal position alone encodes accuracy. The base model
        # is displaced vertically so its dot never obscures a harness endpoint.
        def base(x, y):
            ax.plot(x, y, "o", ms=4.8, mfc="#CFD6DC", mec=RAW, mew=.65, zorder=4)

        def endpoint(x, y, arm):
            ax.plot(x, y, "o", ms=5.5, mfc="white" if arm == 0 else NEW,
                    mec=OLD if arm == 0 else NEW, mew=1.25 if arm == 0 else .55, zorder=5)

        def equal(x, y):
            ax.plot(x, y, "o", ms=7.1, mfc="white", mec=OLD, mew=1.1, zorder=5)
            ax.plot(x, y, "o", ms=3.5, mfc=NEW, mec="none", zorder=6)

        def arrow(x, xx, y):
            direction = 1 if xx > x else -1
            right = xx - 3.6*direction
            neck = right - min(4.4, abs(xx-x)*.28)*direction
            line(x, y, neck+.15*direction, y, NEW, 1.15, 2)
            ax.fill([neck, right, neck], [y-2.45, y, y+2.45], fc=NEW, ec="none", zorder=3)
            endpoint(x, y, 0)
            endpoint(xx, y, 1)

        text(8, 13, "Qwen3-4B   ·   Q4_K_M", 9.6, INK, True)
        base(176, 13)
        text(184, 13, tr("原生模型", "Base model"), 8.6, GREY)
        endpoint(276, 13, 0)
        text(284, 13, tr("优化前 V5", "Harness V5"), 8.6, V5_TEXT)
        endpoint(359, 13, 1)
        text(367, 13, tr("优化后 V6", "Harness V6"), 8.6, V6_TEXT, True)
        equal(457, 13)
        text(465, 13, tr("持平", "Tie"), 8.6)
        line(8, 27, 508, 27, HAIR, .55)
        text(8, 41, tr("评测任务", "Task"), 8.6, INK, True)
        text(249, 41, tr("正确率（%）", "Accuracy (%)"), 8.6, INK, True, "center")
        text(467, 41, tr("变化（百分点）", "V6 − V5 (pp)"), 8.6, INK, True, "center")
        score = lambda v: 87 + v*3.24
        scale(score, 53, 269, range(0, 101, 20))
        line(424, 33, 424, 269, GRID, .55)
        for i, (n, (raw, v5, v6), change, _) in enumerate(tasks):
            middle = 71+36*i
            y = middle-5.7
            if i:
                line(8, middle-18, 508, middle-18, GRID, .38)
            text(8, middle-5.4, labels[i], 8.3, INK, True)
            text(8, middle+6.5, f"n = {n}", 8.1, GREY)
            base(score(raw), middle+6.3)
            text(score(raw)+5.2, middle+6.3, f"{raw:.1f}", 8.1, GREY)
            if v5 == v6:
                equal(score(v6), y)
                text(score(v6)+6.2, y, f"{v6:.1f}", 8.8, V6_TEXT, True)
            else:
                arrow(score(v5), score(v6), y)
                flip = 1 if v6 > v5 else -1
                text(score(v5)-5.3*flip, y, f"{v5:.1f}", 8.5, V5_TEXT,
                     False, "right" if flip == 1 else "left")
                text(score(v6)+5.3*flip, y, f"{v6:.1f}", 8.8, V6_TEXT, True,
                     "left" if flip == 1 else "right")
            text(467, middle, delta(change), 10, V6_TEXT if change else GREY, True, "center")
        text(8, 296, tr("灰点为原生模型。箭头由 V5 指向 V6，重合的两端以同心圆表示。",
                        "Grey dots mark the base model. Arrows run from V5 to V6. Concentric circles indicate a tie."),
             8.1, GREY)
        return export(fig, directory, lang, preview)

    # Figure 2A. Cluster-paired confidence intervals and discordant outcomes.
    heading(8, 62, "A", tr("同题正确率变化与 95% 置信区间", "Paired accuracy differences and 95% intervals"))
    text(8, 84, tr("评测任务", "Task"), 8.3, INK, True)
    text(129, 84, tr("改对 / 改错", "Wins / losses"), 8.1, GREY, False, "center")
    text(280, 84, tr("V6 − V5（百分点）", "V6 − V5 (percentage points)"), 8.4, INK, True, "center")
    text(449, 84, tr("差值 [95% 区间]", "Estimate [95% CI]"), 8.1, GREY, False, "center")
    eff = lambda v: 250+3.05*v
    scale(eff, 96, 264, range(-20, 41, 10))
    line(eff(0), 96, eff(0), 264, GREY, .83, 1, (0, (2.5, 2)))
    for i, (n, scores, change, (lo, hi)) in enumerate(tasks):
        y = 110+i*28
        if i:
            line(8, y-14, 508, y-14, GRID, .4)
        text(8, y, labels[i], 8.3, INK, True)
        win, loss = discordant[i]
        text(129, y, f"{win} / {loss}", 8.5, align="center")
        line(eff(lo), y, eff(hi), y, NEW, 1.15, 3)
        for v in (lo, hi):
            line(eff(v), y-2.6, eff(v), y+2.6, NEW, .95, 3)
        mark(eff(change), y, NEW)
        text(423, y, delta(change), 8.6, INK, True, "right")
        bounds = f"[{lo:.1f}, {hi:.1f}]".replace("-", "−")
        text(506, y, bounds, 8.2, GREY, False, "right")

    # B. Show correct and incorrect traces separately, then their intersection.
    line(8, 288, 508, 288, HAIR, .6)
    heading(8, 304, "B", tr("学生步骤诊断（36 对）", "Step diagnosis (36 pairs)"))
    for x, l, color, shape in [(201, "V5", OLD, "s"), (238, "V6", NEW, "o")]:
        mark(x-10, 321, color, shape)
        text(x+2, 321, l, 8.1, INK, True, "center")
    text(9, 321, tr("判定正确率（%）", "Accuracy (%)"), 8.1, GREY)
    rate = lambda v: 82+v*.85
    scale(rate, 331, 391, (0, 50, 100))
    for i, lab in enumerate([tr("首错定位", "First error"), tr("正解判对", "Valid solution"),
                             tr("同题两份均判对", "Both correct")]):
        y = 341+i*20
        old, new = (c[i] for c in checks)
        text(9, y, lab, 8.1)
        line(rate(old), y, rate(new), y, GREY, 1, 2)
        mark(rate(old), y, OLD, "s")
        mark(rate(new), y, NEW)
        text(203, y, f"{old:.1f}", 8.1, V5_TEXT, False, "center")
        text(240, y, f"{new:.1f}", 8.1, V6_TEXT, True, "center")

    # C. This sample is separate from the 30 MMLU questions in Figure 1.
    heading(271, 304, "C", tr("工具直答覆盖率（%）", "Direct tool coverage (%)"))
    text(272, 321, tr("独立 MMLU 数学题，n = 991", "Separate MMLU sample, n = 991"), 8.1, GREY)
    text(476, 321, tr("答对 / 作答", "Hits / attempts"), 8.1, GREY, False, "center")
    coverage = lambda v: 298+v*53
    scale(coverage, 331, 391, (0, .5, 1, 1.5, 2, 2.5))
    for i, (a, (answered, correct)) in enumerate(zip(("V5", "V6"), tools)):
        y = 346+i*30
        value = 100*answered/991
        text(272, y, a, 8.1, INK, True)
        rect(coverage(0), y-5, coverage(value)-coverage(0), 10, (OLD, NEW)[i])
        text(coverage(value)+3, y, f"{value:.2f}", 8.1, INK, True)
        text(477, y, f"{correct} / {answered}", 8.1, INK, True, "center")

    # E and F. Absolute totals and the allocation of the generation budget.
    line(8, 412, 508, 412, HAIR, .6)
    heading(8, 428, "D", tr("推理用量（222 份输入）", "Token use (222 inputs)"))
    heading(271, 428, "E", tr("输出分配与延迟", "Output allocation and latency"))
    text(9, 445, tr("Token 总量", "Total tokens"), 8.1, GREY)
    text(235, 445, tr("变化率", "Change"), 8.1, GREY, False, "center")
    total = lambda v: 66+v*106/220000
    for i, (label, y) in enumerate(zip((tr("输入", "Input"), tr("输出", "Output")), (465, 500))):
        text(9, y, label, 8.1, INK, True)
        values = [cost["tokens"][i] for cost in costs]
        for j, value in enumerate(values):
            yy = y+(j-.5)*11
            text(60, yy, ("V5", "V6")[j], 8.1, GREY, align="right")
            rect(total(0), yy-3.8, total(value)-total(0), 7.6, (OLD, NEW)[j])
            text(total(value)+3, yy, f"{value:,}", 8.1)
        text(235, y, delta((values[1]/values[0]-1)*100)+"%", 8.1, INK, True, "center")
    line(9, 482.5, 255, 482.5, GRID)
    text(9, 523, tr("计入各阶段的补答与截断。", "Retries and truncated outputs included."), 8.1, GREY)
    text(272, 445, tr("步骤诊断占全部输出的比例", "Step diagnosis as a share of output"), 8.1, GREY)
    for i, c in enumerate(costs):
        y = 463 + i*21
        text(272, y, ("V5", "V6")[i], 8.1, INK, True)
        part, all_out = c["review"], c["tokens"][1]
        fraction = part/all_out
        rect(298, y-4.7, 89, 9.4, "#E4EBED")
        rect(298, y-4.7, fraction*89, 9.4, (OLD, NEW)[i])
        text(430, y, f"{fraction*100:.2f}%", 8.1, INK, True, "right")
        text(507, y, f"{part:,} / {all_out:,}", 8.1, INK, False, "right")
    line(272, 499, 507, 499, GRID)
    text(272, 515, tr("每条平均延迟", "Mean latency"), 8.1, INK, True)
    for c, x, a, color in zip(costs, (360, 448), ("V5", "V6"), (V5_TEXT, V6_TEXT)):
        text(x, 515, f'{a}   {c["seconds"]:.2f} s', 8.1, color, True)
    for start, end in ((299, 400), (423, 526)):
        line(263, start, 263, end, GRID, .6)

    export(fig, directory, lang, preview)


def export(fig, directory, stem, preview):
    directory.mkdir(parents=True, exist_ok=True)
    if preview:
        fig.savefig(directory / (stem + ".png"), dpi=180)
    else:
        for ext in ("pdf", "svg", "png"):
            fig.savefig(directory / f"{stem}.{ext}", dpi=600)
        # Matplotlib pads multi-line SVG paths with trailing spaces.
        svg = directory / f"{stem}.svg"
        lines = svg.read_text("utf8").splitlines()
        svg.write_text("\n".join(line.rstrip() for line in lines) + "\n", encoding="utf8", newline="\n")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=HERE)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--lang", choices=("zh", "en", "both"), default="both")
    args = parser.parse_args()
    for chinese in (True, False):
        if args.lang in ("both", "zh" if chinese else "en"):
            for second in (False, True):
                draw(chinese, args.out, second, args.preview)
