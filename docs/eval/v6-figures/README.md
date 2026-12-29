# MathTutor Harness V6 · 论文图表

[中文主图 PDF](harness-zh.pdf) · [英文主图 PDF](harness-en.pdf) · [配套图 PDF](detail-zh.pdf) · [English diagnostics](detail-en.pdf) · [复绘程序](plot.py)

**图 1**

*固定 Qwen3-4B 底模时六项数学任务的正确率变化*

![六项任务的正确率哑铃图，灰点为原生快答，空心点为 V5，箭头指向 V6。MMLU 持平。](harness-zh.png)

*注。* 186 道留出题对应 222 份输入，每份输入分别运行原生快答、上轮本地 Harness V5 和新版 V6。灰点纵向错开以免遮挡。右栏按原始计数计算 V6 减 V5，单位为百分点。各任务样本量和评分口径不同，不汇总总分。完整区间见图 2。

| 任务 | 原生快答 | V5 | V6 | 差值（百分点） |
| --- | ---: | ---: | ---: | ---: |
| C-Eval | 20/30 | 19/30 | 24/30 | +16.7 |
| MMLU | 21/30 | 25/30 | 25/30 | 0.0 |
| MATH-500 | 17/30 | 11/30 | 16/30 | +16.7 |
| GSM8K | 22/30 | 19/30 | 24/30 | +16.7 |
| 学生步骤诊断 | 20/72 | 32/72 | 39/72 | +9.7 |
| 学生纠错终值 | 9/30 | 22/30 | 23/30 | +3.3 |

**图 2**

*配对差值的不确定性、学生步骤诊断、工具覆盖与推理开销*

![六项任务的配对差值和置信区间，以及学生解答诊断、工具直答和推理预算。](detail-zh.png)

*注。* A 中改对和改错按输入计，误差线为按原题配对重采样 10,000 次得到的逐项 95% 百分位置信区间，固定种子 6104，未做多重比较校正。每次抽样保留同一题的两份解答。六项中仅 MATH-500 的区间严格高于零，且该项 V6 仍少于原生快答 1 题。结果只反映本批题的抽样波动。

- **B　学生步骤诊断。** 先独立求解，再核算可解析的算式并按证据分级复核。36 份错解中首错定位从 3 份提升到 13 份，36 份正解判对从 29 份降到 26 份，同题两份均判对从 1 对增至 11 对。另有 30 道纠错题仅核对最后的数值。以上指标无法直接衡量学生学习效果。
- **C　数学工具。** 另测 991 道未与主样本重叠的 MMLU 数学题。直答从 9 道增至 20 道，正确从 8 道增至 19 道，覆盖率为 0.91% 和 2.02%。图 1 的 60 道选择题均未由工具直接作答。
- **D、E　推理预算。** 222 份输入的输入 token 减少 66.2%，输出 token 增加 0.3%。步骤诊断消耗的输出从 72 增至 15,254 token，其他任务合计从 61,290 降至 46,285。平均延迟由 7.07 秒变为 7.11 秒。计入各阶段补答和截断，按输入而非调用计均值。运行环境为 RTX 4060 Laptop GPU，llama.cpp CUDA 八路混合并发，延迟不代表单用户响应时间。

## 数据与适用范围

本图使用 MathTutor V6 本地抽样复测的主对照，属于对研究版本的评估。三组同用 Qwen3-4B Q4_K_M，temperature 0.6、top_p 0.95、top_k 20。未作答和无法评分计错。公开基准取数学子集，教学任务取自 MathTutorBench 使用的 StepVerify。主对照不含普通核查、精简提示两组附加实验。单独的精简提示在 GSM8K 上答对了 26/30。这里的抽样成绩不能替代官方完整榜单。

- [paired.csv](paired.csv) 给出图中 222 份输入的配对数据。`problem` 是去标识化题号，`solution` 区分正解和错解，`*_ok` 为 0 或 1，`*_in`、`*_out`、`*_ms` 分别是该份输入的总输入和输出 token 及墙钟毫秒。
- [tools.csv](tools.csv) 按两版工具的作答状态交叉计数。`hit`、`miss`、`skip` 分别表示答对、答错、未直答。两版均答错 1 题。数据可复算图中统计，不含题目、模型回复、内部推理或原始答案。
- 本轮正式记录的 SHA-256 为 `4b42cd6167a47bd2698df007bd630752da7bf6c335849f839fadd58e1468cea8`，独立工具记录为 `65344e3c29d53861a16d641783a49e5e319c193062bea51e31f711d56575616c`。

## 复绘与插图

| 版本 | 图 1　正确率 | 图 2　统计与成本 |
| --- | --- | --- |
| 中文 | [PDF](harness-zh.pdf) · [SVG](harness-zh.svg) · [PNG](harness-zh.png) | [PDF](detail-zh.pdf) · [SVG](detail-zh.svg) · [PNG](detail-zh.png) |
| English | [PDF](harness-en.pdf) · [SVG](harness-en.svg) · [PNG](harness-en.png) | [PDF](detail-en.pdf) · [SVG](detail-en.svg) · [PNG](detail-en.png) |

在本目录运行以下命令。复绘只需两个 CSV 和 Python 科学绘图库。中文需要微软雅黑、思源黑体或 Noto Sans CJK SC。仅绘制英文可加 `--lang en`。

```shell
python -m pip install matplotlib==3.10.8 numpy==2.4.4
python plot.py --out figures
```

两图均按 175 mm 双栏通栏排版，最小字号为 8.1 pt。PDF 嵌入字体，SVG 将文字转为路径，PNG 为 600 dpi。推荐在结果部分先引用图 1，再用图 2 说明不确定性和成本。[中文插图代码](figure-zh.tex)和[英文插图代码](figure-en.tex)使用 `graphicx`、`caption`。在本目录用 XeLaTeX 编译 [example.tex](example.tex) 可预览中英文样张。正文可通过 `图~\ref{fig:mathtutor-v6-harness-zh}` 和 `图~\ref{fig:mathtutor-v6-detail-zh}` 引用。
