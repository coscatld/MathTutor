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


def draw(result, reason, flexible):
    available = {f.name for f in fonts.fontManager.ttflist}
    font = next((f for f in ["PingFang SC", "Heiti TC", "Heiti SC", "Noto Sans CJK SC", "Microsoft YaHei",
                             "Source Han Sans SC", "WenQuanYi Zen Hei"] if f in available), None)
    if not font:
        raise RuntimeError("Install a Chinese font such as Noto Sans CJK SC")
    plt.rcParams.update({"font.family":[font, "DejaVu Sans"], "text.color":"#122A39",
                         "axes.unicode_minus":False, "axes.spines.top":False, "axes.spines.right":False,
                         "axes.spines.left":False, "axes.spines.bottom":False})
    fig = plt.figure(figsize=(14, 8.2), facecolor="#FAFCFD")
    fig.text(.05, .932, "MathTutor Bench   /   V3", size=14, color="#00796C", weight=600)
    fig.text(.05,.854,"同一底模下，四选一数学题的答对比例",size=27,weight=600)
    fig.text(.05,.795,"Qwen3-4B  ·  关闭思考模式  ·  每题最多调用一次模型  ·  无效或超时计错", size=13, color="#415A69")
    fig.text(.05,.705,"按题族留出的全部测试题",size=17,weight=600)
    fig.text(.05,.664,"1,152 题，单 token 限选 A–D，每科 288 题",size=12,color="#415A69")
    fig.text(.645,.705,"独立推理后作答",size=17,weight=600)
    fig.text(.645,.664,"同一组 96 题，生成上限 192 tokens",size=12,color="#415A69")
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
            ax.text(x+.016,y,f"{x:.2%}",va="center",size=11,weight=600,color=COLORS[arm])
    ax.axvline(.25,lw=1,ls="--",color="#8393A3")
    fig.add_artist(plt.Line2D([.601,.601],[.155,.726],transform=fig.transFigure,color="#CBDCE3"))
    for i,arm in enumerate(["qwen","deep","v3"]):
        row = flexible["arms"][arm]
        strict = reason["arms"][arm]
        value = row["correct"]/row["n"]
        y = .566 - .142*i
        fig.text(.645,y,("MathTutor 工具 + Qwen" if arm=="v3" else NAMES[arm]),size=15,color=COLORS[arm],weight=600)
        fig.text(.952,y,f"{value:.2%}",size=17,ha="right",color=COLORS[arm],weight=600)
        plot = fig.add_axes([.645,y-.047,.307,.023])
        plot.set_xlim(0,1)
        plot.barh(0,1,color="#E5ECF1")
        plot.barh(0,value,color=COLORS[arm])
        plot.axis("off")
        fig.text(.645,y-.076,f"末尾答案 {row['correct']}/{row['n']}     严格分行 {strict['correct']}/{strict['n']}",size=11,color="#415A69")
    for arm,x in [("qwen",.139),("v3",.306)]:
        fig.add_artist(plt.Rectangle((x,.126),.013,.015,transform=fig.transFigure,color=COLORS[arm]))
        fig.text(x+.02,.127,NAMES[arm],size=12,color=COLORS[arm])
    fig.text(.05,.063,"左图中 Qwen 全选 A。右图按明确的末尾答案计分。数学工具未命中时复用同题 Qwen 输出，DeepTutor Chat 禁用外部工具。",size=11,color="#425B69")
    fig.text(.05,.028,"合成测试集包含 12 个题族。该指标只衡量选项命中，不能用于推断教学效果或完整推理能力。",size=11,color="#425B69")
    fig.savefig(ROOT/"comparison.png",dpi=175)
    plt.close(fig)


if __name__ == "__main__":
    draw(json.loads((ROOT/"bank_scores.json").read_text(encoding="utf8")),
         json.loads((ROOT/"reason_scores.json").read_text(encoding="utf8")),
         json.loads((ROOT/"format_scores.json").read_text(encoding="utf8")))
