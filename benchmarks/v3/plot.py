"""Render numerical results directly from the committed aggregate file."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fonts
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

ROOT = Path(__file__).resolve().parents[2] / "docs/eval/v3"
COLORS = dict(qwen="#526887", deep="#B55B14", v3="#00796C")
NAMES = dict(qwen="Qwen3-4B", deep="DeepTutor Chat", v3="MathTutor V3")
DOMAINS = {"overall":"全部学科", "high_school":"高中数学", "calculus":"微积分",
           "linear_algebra":"线性代数", "statistics":"统计学"}


def draw(result):
    available = {f.name for f in fonts.fontManager.ttflist}
    font = next((f for f in ["PingFang SC", "Heiti TC", "Heiti SC", "Noto Sans CJK SC", "Microsoft YaHei",
                             "Source Han Sans SC", "WenQuanYi Zen Hei"] if f in available), None)
    if not font:
        raise RuntimeError("Install a Chinese font such as Noto Sans CJK SC")
    plt.rcParams.update({"font.family":[font, "DejaVu Sans"], "text.color":"#122A39",
                         "axes.unicode_minus":False, "axes.spines.top":False, "axes.spines.right":False,
                         "axes.spines.left":False, "axes.spines.bottom":False})
    fig = plt.figure(figsize=(14, 8.2), facecolor="#FAFCFD")
    fig.text(.05, .932, "MathTutor Bench   /   V3", size=14, color="#00796C", weight="bold")
    fig.text(.05,.854,"同一底模下，四选一数学题的答对比例",size=27,weight="bold")
    fig.text(.05,.795,"Qwen3-4B  ·  关闭思考模式  ·  每题最多调用一次模型  ·  限选 A–D  ·  失败计错", size=13, color="#415A69")
    fig.text(.05,.705,"按题族留出的全部测试题",size=17,weight="bold")
    fig.text(.05,.664,"共 1,152 题，每个学科 288 题",size=12,color="#415A69")
    fig.text(.645,.705,"三组共同作答的子集",size=17,weight="bold")
    fig.text(.645,.664,"共 96 题，每个学科 24 题",size=12,color="#415A69")
    ax = fig.add_axes([.138,.214,.421,.395],facecolor="none")
    ax.set_xlim(0,1)
    ax.set_ylim(-.6,4.68)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#DCE5EB", linewidth=.8)
    ax.set_xticks([0,.25,.5,.75,1])
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.tick_params(length=0,colors="#445D6B",labelsize=11,pad=9)
    ax.set_yticks([4,3,2,1,0], list(DOMAINS))
    ax.set_yticklabels(list(DOMAINS.values()),size=13,color="#132D3F")
    for index, key in enumerate(DOMAINS):
        for arm, off in [("qwen",.165),("v3",-.165)]:
            score = result["test"][key]["arms"][arm]
            y = 4-index+off
            x = score["correct"]/score["n"]
            ax.barh(y,x,height=.264,color=COLORS[arm],zorder=3)
            ax.text(x+.016,y,f"{x:.1%}",va="center",size=11,weight="bold",color=COLORS[arm])
    ax.axvline(.25,lw=1,ls="--",color="#8393A3")
    fig.add_artist(plt.Line2D([.601,.601],[.155,.726],transform=fig.transFigure,color="#CBDCE3"))
    for i,arm in enumerate(["qwen","deep","v3"]):
        row = result["paired"]["overall"]["arms"][arm]
        value = row["correct"]/row["n"]
        y = .566 - .142*i
        fig.text(.645,y,NAMES[arm],size=15,color=COLORS[arm],weight="bold")
        fig.text(.952,y,f"{value:.1%}",size=17,ha="right",color=COLORS[arm],weight="bold")
        plot = fig.add_axes([.645,y-.047,.307,.023])
        plot.set_xlim(0,1)
        plot.barh(0,1,color="#E5ECF1")
        plot.barh(0,value,color=COLORS[arm])
        plot.axis("off")
        fig.text(.645,y-.076,f"{row['correct']} / {row['n']} 题",size=11,color="#415A69")
    for arm,x in [("qwen",.139),("v3",.306)]:
        fig.add_artist(plt.Rectangle((x,.126),.013,.015,transform=fig.transFigure,color=COLORS[arm]))
        fig.text(x+.02,.127,NAMES[arm],size=12,color=COLORS[arm])
    fig.text(.05,.063,"MathTutor 可用本地精确计算。DeepTutor 使用官方聊天流程，未接入外部工具。两组均未使用题库检索。",size=11,color="#425B69")
    fig.text(.05,.028,"合成测试集包含 12 个题族。该指标只衡量选项命中，不能用于推断教学效果或完整推理能力。",size=11,color="#425B69")
    fig.savefig(ROOT/"comparison.png",dpi=175)
    plt.close(fig)


if __name__ == "__main__":
    draw(json.loads((ROOT/"bank_scores.json").read_text(encoding="utf8")))
