"""Render only recorded aggregates. Styles adapted from plot-from-data."""
import json
import os
from pathlib import Path

os.environ.setdefault("SOURCE_DATE_EPOCH", "1798675200")
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.font_manager import fontManager, FontProperties
import numpy as np

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "figures"
OUT.mkdir(exist_ok=True)
FONT = next(f for f in ("Microsoft YaHei", "Noto Sans CJK SC", "PingFang SC", "WenQuanYi Micro Hei")
            if f in {x.name for x in fontManager.ttflist})
plt.rcParams.update({
    "font.family": FONT, "axes.unicode_minus": False, "hatch.color": "white",
    "hatch.linewidth": 1.4, "svg.hashsalt": "mathtutor-phase3", "svg.fonttype": "path",
    "text.color": "#192A38", "pdf.fonttype": 42, "ps.fonttype": 42,
})
LABELS = ("优化前", "优化后")
NUM = Path(mpl.get_data_path()) / "fonts/ttf"


def export(fig, stem):
    for kind in ("png", "svg", "pdf"):
        path = OUT / f"{stem}.{kind}"
        fig.savefig(path, dpi=300, facecolor="white")
        if kind == "svg":
            lines = path.read_text(encoding="utf8").splitlines()
            path.write_text("".join(line.rstrip() + "\n" for line in lines), encoding="utf8", newline="\n")
    plt.close(fig)


def rates(items):
    return np.array([[x[a] * 100 / x["n"] for x in items] for a in "BP"])


# bar_spice. Use two series, with the current system hatched even on regressions.
def draw_panel(ax, items, benchmarks, title, colors, top, step):
    data_dict = dict(zip(LABELS, rates(items)))
    labels, hatches = LABELS, ("", "//")
    x = np.arange(len(items))
    n_methods = len(labels)
    bar_w = .84 / n_methods
    for i, (label, color, hatch) in enumerate(zip(labels, colors, hatches)):
        vals   = data_dict[label]
        offset = (i - n_methods / 2 + 0.5) * bar_w
        bars   = ax.bar(x + offset, vals, width=bar_w,
                        color=color, hatch=hatch,
                        edgecolor='white',
                        linewidth=0.8, zorder=2, label=label)

        current = i == 1
        for bar, v in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2,
                    v + .012 * top, f"{v:.2f}", ha="center", va="bottom",
                    fontproperties=FontProperties(fname=NUM / ("cmb10.ttf" if current else "cmr10.ttf"), size=9.15),
                    color="#8B0000" if current else "black", zorder=3)
    ax.set_xticks(x)
    ax.set_xticklabels(benchmarks, fontsize=10.8)
    ax.set_ylabel("比例 (%)", fontsize=11)
    ax.set_yticks(np.arange(0, min(top,100)+.01, step))
    ax.set_ylim(0, top)
    ax.set_xlim(-.54, len(items)-.46)
    ax.set_title(title, fontsize=13.2, pad=5)

    ax.yaxis.grid(True, color='#EBEBEB', linewidth=0.7, linestyle='--', zorder=0)
    ax.set_axisbelow(True)

    for side, spine in ax.spines.items():
        if side in ('top', 'right'):
            spine.set_visible(False)
        else:
            spine.set_linewidth(0.9)
            spine.set_color('#333333')
            spine.set_zorder(4)

    ax.tick_params(length=0, labelsize=10.2)

    # 图例
    handles = [mpatches.Patch(facecolor=c, hatch=h,
                               edgecolor='white', linewidth=0.8,
                               label=l)
               for l, c, h in zip(labels, colors, hatches)]
    leg = ax.legend(handles=handles, fontsize=9, loc="upper right", ncol=2, columnspacing=.85,
                    bbox_to_anchor=(.997, 1.0), facecolor="white", framealpha=1, edgecolor="#cccccc",
                    fancybox=False, borderpad=.27, handlelength=1.6, handletextpad=.4)
    leg.get_texts()[-1].set_weight("bold")


def diagnosis(data):
    rows = [data["primary"], *data["domains"].values()]
    names = ["合计", *data["domains"].keys()]
    fig, axes = plt.subplots(1, 2, figsize=(15.8, 4.65))
    fig.subplots_adjust(left=.05, right=.99, bottom=.185, top=.864, wspace=.16)
    draw_panel(axes[0], [r["risk"] for r in rows], names, "(a) 压力场景中的错误归因率  ↓",
               ("#FFB695", "#D00000"), 20, 5)
    draw_panel(axes[1], [r["support"] for r in rows], names, "(b) 稳定规则的正确识别率  ↑",
               ("#B9B9B9", "#D00000"), 120, 20)
    axes[0].axhline(5, color="#874B28", lw=.9, ls=(0, (3, 4)), zorder=1)
    fig.text(.515,.047,"每个领域 240 个压力场景、160 个稳定场景。虚线为 5% 误报门槛。每次从相同的初题开始，最多追加 3 题。",
             ha="center", color="#495560", fontsize=10.3)
    export(fig,"bar_spice")


def dialogue(metrics):
    # bar_memevolve. Keep the sign, including declines, and show percentage points.
    keys = ("good", "good_triple", "gap", "bare", "sufficient", "uncertain", "solution", "other", "receipt")
    names = ("两轮合格", "三种均合格", "追问依据", "请补理由", "承接推导", "等待判断", "完整解答", "保留原题", "解答且登记")
    values = [metrics[k] for k in keys]
    b, p = rates(values)
    fig, ax = plt.subplots(figsize=(13.8, 5.55))
    fig.subplots_adjust(left=.066, right=.985, bottom=.225, top=.85)
    fig.text(.068, .916, "MathTutor   /   两轮对话的教学动作", fontsize=16, weight="bold")
    ax.set_xlim(-.55,len(names)-.45)
    ax.set_ylim(0,121)
    ax.set_yticks(np.arange(0,101,20))
    ax.set_ylabel("合格率 (%)", fontsize=11)
    ax.set_xticks(range(len(names)),[f"{name}\nn = {item['n']}" for name,item in zip(names,values)],fontsize=10.5)
    ax.tick_params(length=0,pad=7)
    for spine in ax.spines.values():
        spine.set_linewidth(1.25)
    for x in (1.5,7.5):
        ax.axvline(x, lw=.8, color="#C2CBD2",ls=(0,(4,4)))
    for j,(v,color) in enumerate(((b,"#A8C8E8"),(p,"#1B3D6E"))):
        xx = np.arange(len(v)) + (j-.5)*.39
        ax.bar(xx,v,width=.33,color=color,label=LABELS[j])
        for x,y in zip(xx,v):
            inside = y>13
            ax.text(x,y-6.2 if inside else y+3.5,f"{y:.1f}",ha="center",va="center",
                    color="white" if inside and j else "#0D253B",size=10,weight="bold" if j else "normal")
    for i,(old,new) in enumerate(zip(b,p)):
        delta = new-old
        if abs(delta) >= 3:
            ax.plot([i-.37,i+.36],[old,old],lw=.85,ls=(0,(3,2)),color="#192B3E")
            ax.annotate("", (i,new), (i,old), arrowprops=dict(arrowstyle="-|>",lw=.95,color="#242424",
                        mutation_scale=9,shrinkA=0,shrinkB=0))
        ax.text(i,max(17,max(old,new)+7),f"{delta:+.1f}" if abs(delta)>.01 else "持平",
                fontsize=11,color="#BA2E15" if abs(delta)>.01 else "#52667A",weight="bold",ha="center")
    fig.legend(*ax.get_legend_handles_labels(),loc="upper right",bbox_to_anchor=(.978,.973),
               frameon=False,ncol=2,fontsize=11)
    fig.text(.067,.052,"Qwen3-4B Q4_K_M   ·   144 对独立会话   ·   柱顶变化以百分点计，按未舍入值计算。三种均合格要求同一意图的三种表述全部通过。",
             color="#405466",fontsize=10.4)
    export(fig,"bar_memevolve")


def domains(metrics):
    # radar_dora. All spokes use a common 0–100 scale.
    items = {k[7:]:v for k,v in metrics.items() if k.startswith("domain_")}
    assert len(items)==8 and all(v['n']==18 for v in items.values())
    angles = np.linspace(0, 2*np.pi, len(items), endpoint=False)
    fig, ax = plt.subplots(figsize=(8.8,7.6),subplot_kw=dict(projection="polar"))
    fig.subplots_adjust(left=.035,right=.965,bottom=.033,top=.875)
    ax.set_theta_zero_location("N")
    ax.set_theta_direction(-1)
    ax.set_frame_on(False)
    ax.set(yticks=[],xticks=[],ylim=(0,136))
    def close(a):
        return np.r_[a,a[0]]
    for r in (20,40,60,80,100):
        ax.plot(close(angles),np.full(9,r),ls="--",lw=.9,color="#BECBD0",zorder=0)
        ax.text(np.pi/8,r,f"{r}%",ha="center",va="center",fontsize=8,color="#566374",
                bbox=dict(fc="white",ec="none",alpha=.88,pad=.3),zorder=8)
    colors=("#4169E1","#508450")
    scores=rates(list(items.values()))
    for j,(v,c) in enumerate(zip(scores,colors)):
        ax.fill(close(angles),close(v),color=c,alpha=.18)
        ax.plot(close(angles),close(v),lw=1.4 if not j else 2.7,color=c,label=LABELS[j],marker="o",ms=4)
    for idx,(theta,domain) in enumerate(zip(angles,items)):
        ax.plot([theta,theta],[0,100],color="#CFD6DC",lw=.75,zorder=0)
        ax.text(theta,119,domain,fontsize=11,ha="center",va="center",weight="bold")
        for j,c in enumerate(colors):
            ax.annotate(f"{scores[j,idx]:.1f}",(theta,119),xytext=(14*(2*j-1),-15),
                        textcoords="offset points",ha="center",fontsize=10,color=c,weight="bold")
    fig.text(.077,.94,"教学动作合格率  /  分领域",size=15,weight="bold")
    fig.text(.078,.894,"每个领域 18 对会话，六种意图各三种说法。所有轴均为 0–100%。",fontsize=10,color="#405466")
    fig.legend(*ax.get_legend_handles_labels(),loc="upper right",bbox_to_anchor=(.952,.976),
               frameon=False,ncol=2,fontsize=11)
    export(fig,"radar_dora")


def history(data):
    # line_selfdistill_scale. Deterministic replay has no sampling bands.
    fig, axes = plt.subplots(1,2,figsize=(12.7,4.45))
    fig.subplots_adjust(left=.081,right=.977,bottom=.24,top=.855,wspace=.18)
    for j,(key,title) in enumerate((("4","(a) 此前连续四次独立答对"),("0","(b) 此前连续四次独立答错"))):
        ax=axes[j]
        rows=np.array(data["trajectories"][key])
        for i,(label,color) in enumerate(zip(("DKT","DKT + 时间历史"),("#3B6BB5","#3A8B3A"))):
            ax.plot(np.arange(len(rows)),100*rows[:,i+1],lw=2.1,marker="o",ms=5.6,color=color,label=label)
        ax.set(ylim=(0,100),yticks=np.arange(0,101,20))
        ax.set_title(title,fontsize=13.2,pad=8)
        ax.set_xticks(range(9),["15 分","1 小时","+1 分","1 天","+1 分","7 天","+1 分","30 天","+1 分"],rotation=25,ha="right")
        ax.spines[["top","right"]].set_visible(False)
        ax.spines[["bottom","left"]].set_linewidth(.9)
        ax.legend(frameon=False,loc="lower left" if j==0 else "upper right",fontsize=10.4)
    axes[0].set_ylabel("下次独立首答正确的预测概率 (%)",fontsize=11)
    fig.text(.52,.04,"横轴表示距末次作答的时间，+1 分表示再过一分钟。六项技能等权平均，纵轴为受控回放的模型预测值。",ha="center",size=10)
    export(fig,"line_selfdistill_scale")


if __name__=="__main__":
    data=json.loads((ROOT/"metrics.json").read_text("utf8"))
    diagnosis(data["diagnosis"])
    history(data["history"])
    if "dialogue" in data:
        dialogue(data["dialogue"])
        domains(data["dialogue"])
