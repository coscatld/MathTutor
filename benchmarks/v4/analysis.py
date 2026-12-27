"""Render the Chinese results from audited aggregates, without model access."""
import argparse
from pathlib import Path

from benchmarks.v4.data import PUBLIC
from benchmarks.v4.evidence import read, verify

DOMAINS = {"high_school": "高中数学", "calculus": "微积分",
           "linear_algebra": "线性代数", "statistics": "统计学"}
ARMS = {"fast": "A 关闭思考", "think": "B 全量思考", "adaptive": "C 自适应"}
MODES = {"tool": "精确工具", "fast": "快答", "think": "思考"}
BEGIN, END = "<!-- mathtutor-v4:start -->", "<!-- mathtutor-v4:end -->"


def interval(bounds):
    return f"[{bounds[0]:.2f}, {bounds[1]:.2f}]"


def overview(scores, calibration):
    arms = scores["arms"]
    fast, think, live = (arms[key] for key in ARMS)
    pair = scores["paired"]["adaptive_minus_think"]
    ratio = live["output_tokens"] / think["output_tokens"]
    speed = live["items_per_second"] / think["items_per_second"]
    return (
        f"数学工具能唯一确定选项时直接作答。否则，题干特征预测的正确率净增益达到 "
        f"**{calibration['policy']['threshold']:.2f}** 时开启思考，低于该值时快答。"
        f"测试中工具覆盖 {live['tool_rate']:.2%}，开启思考的题目占 {live['cot_rate']:.2%}。\n\n"
        f"同一批 {scores['n']:,} 道留出题上，关闭思考、全量思考和自适应的正确率依次为 "
        f"{fast['accuracy']:.2%}、{think['accuracy']:.2%} 和 **{live['accuracy']:.2%}**。"
        f"自适应相对全量思考的正确率变化为 {pair['delta_pp']:+.2f} 个百分点"
        f"（配对 95% 区间 {interval(pair['ci95_pp'])}），"
        f"每题平均输出为全量思考的 {ratio:.2%}，实测吞吐量为其 {speed:.2f} 倍。"
    )


def metric_table(scores):
    lines = ["| 范围 | 组别 | 答对 / 总题数 | 正确率 | 95% 区间（%） | 每题输入 | 每题输出 | 截断率 | 思考率 | 工具率 |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    timing = ["| 范围 | 组别 | 平均秒 | P50 秒 | P95 秒 | 题/分钟 | 输出 token/秒 |",
              "|---|---|---:|---:|---:|---:|---:|"]
    for domain, group in [("总体", scores["arms"])] + [
            (label, scores["by_domain"][k]) for k, label in DOMAINS.items()]:
        for arm, label in ARMS.items():
            m = group[arm]
            lines.append(f"| {domain} | {label} | {m['correct']}/{m['n']} | {m['accuracy']:.2%} | "
                         f"{interval(m['accuracy_ci95_pct'])} | {m['mean_input_tokens']:.1f} | "
                         f"{m['mean_output_tokens']:.1f} | {m['truncation_rate']:.2%} | "
                         f"{m['cot_rate']:.2%} | {m['tool_rate']:.2%} |")
            prefix = "" if domain == "总体" else "shared_"
            timing.append(f"| {domain} | {label} | {m['mean_latency_ms']/1000:.3f} | "
                          f"{m['p50_latency_ms']/1000:.3f} | {m['p95_latency_ms']/1000:.3f} | "
                          f"{60*m[prefix+'items_per_second']:.2f} | "
                          f"{m[prefix+'output_tokens_per_second']:.1f} |")
    return "\n".join(lines), "\n".join(timing)


def render(scores, cal, dev, test):
    policy, sel, nested = cal["policy"], cal["selected"], cal["nested"]
    accuracy, timing = metric_table(scores)
    env = test["environment"]
    pairs = scores["paired"]
    rows = [
        "# MathTutor Bench V4 · 自适应思考实验",
        overview(scores, cal),
        "![三组独立作答对比](v4/comparison.png)",
        "## 开发集如何确定触发界限",
        f"开发集 {cal['n']:,} 题，{cal['families']} 个题族，每题分别快答和思考一次。"
        f"工具未覆盖的 {policy['fit_n']:,} 题用于最终拟合。目标为思考答对标记减去快答答对标记。"
        "按题族分六折，外层留出整折，内层只在其余五折选择阈值。"
        f"嵌套外折答对 {nested['correct']:,} 题（{nested['accuracy']:.2%}）。",
        f"最终扫描 {len(cal['sweep'])} 个阈值，{sum(p['feasible'] for p in cal['sweep'])} 个满足双重预算。"
        f"全量思考平均输出 {cal['references']['think']['mean_output_tokens']:.2f} 个 token，"
        f"预算为每题 {cal['calibration_token_cap']/cal['n']:.2f} 个。"
        f"选定阈值 {policy['threshold']:.2f} 时，折外平均 {sel['mean_output_tokens']:.2f} 个，"
        f"全开发集重拟合后平均 {cal['refit']['mean_output_tokens']:.2f} 个。"
        "先按折外答对数排序，同分优先输出较少的方案，仍相同时选择较高阈值。"
        "50% 预算只用于开发集，测试用量独立统计。",
        "分数为截距加上八项题干特征与其系数的乘积之和，限制在 [−1, 1]。"
        f"截距为 {policy['intercept']:.10f}。特征定义见[路由实现](../../src/mathtutor/application/adaptive_reasoning.py)。",
        "| 特征 | 系数 |\n|---|---:|\n" + "\n".join(
            f"| {name} | {weight:.10f} |" for name, weight in zip(
                policy["features"], policy["weights"], strict=True)),
        "![开发集阈值和预算](v4/calibration.png)",
        "## 独立测试结果",
        f"12 个未参与拟合的题族共 {scores['n']:,} 题。三组共 {test['n_predictions']:,} 次独立作答。"
        "输入只包括题干、选项和统一要求。所有未给出有效选项、思考未结束或达到长度上限的回答均计错。"
        "思考率与工具率均以该行的全部题目为分母。",
        accuracy,
        "### 时间与吞吐量",
        timing,
        "每题延迟从批次进入路由开始，到该题确定选项或终止为止，含批内等待。"
        "P50 取中位数，P95 用最近秩。每组的吞吐量使用所有批次的总墙钟时间，每批只计一次。"
        "四科混合提交，分科吞吐量表示各科对同一组总吞吐量的贡献，不能据此推断单科运行速度。",
        "### 配对差异和不确定性",
        "全体及分科正确率、组间正确率差异按整题族有放回抽样 10,000 次，随机种子为 0。"
        "各科仅有 3 个题族，分科区间容易受题族选择影响。区间未覆盖单题多次采样波动。",
    ]
    contrasts = ["| 对比 | 多答对 | 少答对 | 正确率差（百分点） | 95% 区间（百分点） |",
                 "|---|---:|---:|---:|---:|"]
    for key, label in [("think_minus_fast", "B − A"), ("adaptive_minus_fast", "C − A"),
                       ("adaptive_minus_think", "C − B")]:
        p = pairs[key]
        contrasts.append(f"| {label} | {p['wins']} | {p['losses']} | {p['delta_pp']:+.2f} | "
                         f"{interval(p['ci95_pp'])} |")
    rows.append("\n".join(contrasts))
    rows.append("## 工具和路由分别贡献了什么")
    rows.append("按 C 组实际选择的路线划分相同的题目，三个系统在每个子集上直接比较。")
    routes = ["| C 组路线 | 题数 | A 正确率 | B 正确率 | C 正确率 |", "|---|---:|---:|---:|---:|"]
    for route, arms in scores["by_route"].items():
        routes.append(f"| {MODES[route]} | {arms['adaptive']['n']} | " +
                      " | ".join(f"{arms[arm]['accuracy']:.2%}" for arm in ARMS) + " |")
    rows.append("\n".join(routes))
    offline = scores["offline"]
    rows.append(
        "另作离线拆分，保留工具题答案，其余题使用 A 或 B 已测选项。"
        f"工具加快答正确率 {offline['tool_fast']['accuracy']:.2%}，"
        f"工具加思考 {offline['tool_think']['accuracy']:.2%}，"
        f"工具加冻结路由 {offline['tool_adaptive']['accuracy']:.2%}。"
        f"冻结路由相对工具加快答变化 {pairs['tool_adaptive_minus_tool_fast']['delta_pp']:+.2f} 个百分点。"
        "这些组合只解释答题和用量差异，不估计延迟。C 组的所有模型回答均来自新的推理请求。")
    rows.extend(["## 运行环境与复核",
                 f"{env['device']}，后端 {env['backend']}。每批 {test['environment'].get('slots', 16)} 题，"
                 f"开发集与测试集的显存采样峰值分别为 {dev['peak_memory_bytes']/2**20:.0f} 和 "
                 f"{test['peak_memory_bytes']/2**20:.0f} MiB。"
                 + (f"使用官方 Qwen3-4B-GGUF Q4_K_M，llama.cpp {env['build']}，驱动 {env['driver']}。"
                    "显存数据包含系统和其他进程的占用。" if env["backend"] == "cuda" else "使用 Qwen3-4B FP16。")
                 + "三组温度均为 0.6，top_p 为 0.95，top_k 为 20。快答上限 512，思考上限 2,048。"
                   "输出用量包含思考，排除终止符。工具题模型用量为 0。",
                 "该题库是中文四选一合成题，结论限于这组任务和运行条件，无法直接说明真实学生的学习收益。",
                 "[复现步骤](../../benchmarks/v4/README.md) · [冻结记录](v4/freeze.json) · "
                 "[校准明细](v4/calibration.json) · [独立测试记录](v4/test_predictions.jsonl) · "
                 "[完整指标](v4/test_scores.json)"])
    return "\n\n".join(rows) + "\n"


def update_readme(source, summary):
    section = (BEGIN + "\n## MathTutor Bench V4 · 自适应思考\n\n" + summary +
               "\n\n[完整分析](docs/eval/V4.md) · [阈值曲线](docs/eval/v4/calibration.png) · "
               "[复现步骤](benchmarks/v4/README.md)\n\n"
               "![自适应思考与原生模型对照](docs/eval/v4/comparison.png)\n" + END)
    if BEGIN in source and END in source:
        return source.split(BEGIN, 1)[0] + section + source.split(END, 1)[1]
    marker = "## MathTutor Bench V3"
    if marker not in source or BEGIN in source or END in source:
        raise ValueError("README headings changed")
    return source.replace(marker, section + "\n\n" + marker, 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--update-readme", action="store_true")
    args = parser.parse_args()
    verify()
    scores, cal, dev, test = (read(PUBLIC / f"{name}.json") for name in
                              ("test_scores", "calibration", "dev_manifest", "test_manifest"))
    for name in ("comparison.png", "calibration.png"):
        if not (PUBLIC / name).is_file():
            raise ValueError(f"Missing {name}")
    (PUBLIC.parent / "V4.md").write_text(render(scores, cal, dev, test), encoding="utf8", newline="\n")
    if args.update_readme:
        path = Path("README.md")
        text = update_readme(path.read_text(encoding="utf8"), overview(scores, cal))
        path.write_text(text, encoding="utf8", newline="\n")


if __name__ == "__main__":
    main()
