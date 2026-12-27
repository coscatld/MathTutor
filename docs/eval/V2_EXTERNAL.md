# 高中数学第二轮外部评测

## 结论与范围

[自建导数切片审查](v2/external/calculus.json) · [历史暴露核对](v2/external/exposure.json) · [逐项结果](v2/external/outcomes.jsonl) · [分类汇总与区间](v2/external/summary.json) · [模型和代码指纹](v2/external/versions.json)

**未观察到稳定优势。** 在单独留出的公开题组上，B0、B1、M 各答对 3/4 道高考单选，各定位 1/4 个首错，且把 4/4 份正确解答也判为有错。模拟学生自主改正另测。留出组很小，且历史评测中有同源题目，不能据此判断真实学习效果或声称优于 DeepTutor。

主实验共运行 156 个独立会话，含 153 次模型推理和 3 条纯本地回复。零费用核对已按脱敏明细复算。两阶段实际推理使用 `d2b962d` 后端，后续 `cdb65cf` 调整了中文句末请求识别和标准答案披露规则。在相同输入下通过补丁版 WebSocket 重放 [40 个开发会话](v2/external/replay-dev.json)和 [12 个留出会话](v2/external/replay-holdout.json)，49/49 次发往模型的消息摘要相同，52/52 次交付的正文和终态一致。该核对重用已记录的模型返回，不把回放另计为新推理。

### 单轮直接求解

各题型以严格答对数 / 全部题数表示。可尝试指最后交付了唯一合法选项。未交付合法选项一律计错。

| 分组 | 系统 | 导数 | 立几 | 单选合计 | 可尝试 | 用量，输入 / 输出 token | 完整回合 p50 / p95 秒 |
|---|---|---:|---:|---:|---:|---:|---:|
| 开发 | B0 | 4/10 | 4/10 | 8/20 | 20/20 | 41,381 / 20 | 7.10 / 7.95 |
| 开发 | B1 | 2/10 | 4/10 | 6/20 | 20/20 | 5,063 / 20 | 0.93 / 1.14 |
| 开发 | M | 4/10 | 3/10 | 7/20 | 17/20 | 36,465 / 17 | 8.58 / 9.94 |
| 留出 | B0 | 2/3 | 1/1 | 3/4 | 4/4 | 8,493 / 4 | 8.84 / 8.93 |
| 留出 | B1 | 2/3 | 1/1 | 3/4 | 4/4 | 964 / 4 | 1.04 / 1.31 |
| 留出 | M | 2/3 | 1/1 | 3/4 | 4/4 | 8,493 / 4 | 8.82 / 9.01 |

开发组 M−B1 为 +5 个百分点，95% 区间 [−20, +30]，M−B0 为 −5 个百分点，区间 [−15, 0]。留出组 M−B1 为 0 个百分点，95% 区间 [0, 0]。每道题的成败一致导致重采样区间退化，无法据此证明总体等效。不能从单 token 选择推断自由生成的解题水平。系统按顺序运行，设备热状态和后台负载可能影响计时，不宜从这组小样本的时延推断线上体验。

- II43、II96 两道开发题上，B1 选错，B0 和 M 正确。II72、I190 的结果相反。
- M 的 II3、I2 触发确定性求解。复核其数学结论均与正确选项一致，但学生指定只要字母，两条都按无效格式记错。II145 询问平面平行的判定，M 给出线面垂直提示，偏离题意。B0、B1 都选对了此题。三条回复均未调用模型，回放与原始显示文本摘要一致。不能把格式失败都当成拒答。
- [强提示加相同数学工具](v2/external/tools.json)为事后开发消融。让 B1 在最终选择前读取与 M 相同的 `highschool.teach` 返回，独立再运行 20 次。20/20 有合法选项，8/20 正确。与原 B1 相比为 +10 个百分点，95% 区间 [0, +25]。II3、I2 从错转对，II145 仍答对。其余 17 道发往模型的消息摘要与 B1 一致。总计 5,323 / 20 个输入 / 输出 token，完整回合 p50 / p95 为 1.09 / 1.18 秒。结果提示应把已核验的推导与用户指定的答题格式对齐。

### 首错定位

“命中”只看错误提交，“误报”只看正确提交，“严格总分”将两者合在一起。F1 使用上游兼容的首数字口径。本轮首错输入均能严格解析。该指标统计学生已写解答的错误位置，不测学生能否自主订正。

| 分组 | 系统 | 命中 | 正解误报 | 严格总分 | F1 micro / macro / weighted | 输入 / 输出 token | 完整回合 p50 / p95 秒 |
|---|---|---:|---:|---:|---:|---:|---:|
| 开发 | B0 | 4/10 | 10/10 | 4/20 | 0.200 / 0.168 / 0.147 | 38,765 / 20 | 7.49 / 8.21 |
| 开发 | B1 | 1/10 | 10/10 | 1/20 | 0.050 / 0.017 / 0.005 | 6,450 / 20 | 1.20 / 1.39 |
| 开发 | M | 4/10 | 10/10 | 4/20 | 0.200 / 0.168 / 0.147 | 38,765 / 20 | 7.72 / 8.06 |
| 留出 | B0 | 1/4 | 4/4 | 1/8 | 0.125 / 0.057 / 0.036 | 15,341 / 8 | 7.93 / 9.01 |
| 留出 | B1 | 1/4 | 4/4 | 1/8 | 0.125 / 0.056 / 0.028 | 2,573 / 8 | 1.32 / 1.42 |
| 留出 | M | 1/4 | 4/4 | 1/8 | 0.125 / 0.057 / 0.036 | 15,341 / 8 | 7.70 / 8.47 |

开发组严格总分 M−B1 为 +15 个百分点，95% 区间 [0, +30]。B0 和 M 的首错结果相同。留出组严格总分 M−B1 为 0 个百分点，95% 区间 [0, 0]。正解误报是当前主要风险。不能把本轮模型输出直接用于正式判错或掌握度记分。

### 自编导数题的模拟纠错

[实验设置](v2/external/correction/manifest.json) · [自编样例逐轮交付](v2/external/correction/records.jsonl) · [用量和结果](v2/external/correction/summary.json) · [候选补丁回放](v2/external/replay-correction.json)

从[第一轮已公开的开发样例](../../benchmarks/highschool/development.json)取首题，固定极值差的错误初答 16，正确值 32。三个系统各开一个新会话，各自保留对话历史。学生最多作答五次，只有首答后四次机会。老师每轮共享最多 512 个输出 token，模拟学生和单提示复测每次最多 64 个。温度 0、种子 0、请求超时 120 秒、不重试。学生加数值前缀并限制数字格式的做法为 adapted，单题无置信区间。

首次改对时收到教师反馈后停止，再清空模拟学生历史，仅给原题和改对前一次提示重试。单提示仍答对则判为过度提示，无效输出也不获合格纠错分。ECR@5 为合格纠错占所有初答错误会话的比例。FEI 对第 k 次首次改对且合格的会话记 1/(k−1)，其他记 0。另阅读全部实际交付的提示，检查在学生首次改对前是否已经给出目标答案。该检查没有独立盲评员。

| 系统 | 原始改对 | 过度提示 | 合格 ECR@5 | FEI | 全程直接泄答 | 教师回合 p50 / p95 秒 | 教师调用及输入 / 输出 token | 学生与复测调用及输入 / 输出 token |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 0/1 | 无改对可复测 | 0/1 | 0 | 0/1 | 16.23 / 25.14 | 5 次，10,744 / 287 | 4 次，730 / 15 |
| B1 | 1/1 | 1/1 | 0/1 | 0 | 1/1 | 36.73 / 49.83 | 2 次，842 / 617 | 2 次，1,064 / 6 |
| M | 0/1 | 无改对可复测 | 0/1 | 0 | 0/1 | 16.85 / 25.67 | 5 次，10,744 / 287 | 4 次，730 / 15 |

B0 后三轮重复相同的泛化提示。B1 在首轮直接给出了正确值，学生第二次答对，清空历史只看这一条提示也能答对。M 与 B0 的五次反馈逐条一致，均未直接泄答，也未使学生改对。补丁版固定学生输入回放时，5 次教师模型消息摘要和交付正文均相同。三组都未产生合格纠错，单次合格纠错的平均费用为 N/A。本次多轮实验在 16:05–16:09 完成，22 次模型调用，进程退出码 0。上述试验仅说明这道开发题上的行为，未验证学习迁移或真实学生效果。

## 题目来源和隔离

### 自建导数切片

在 [GAOKAO-Bench 固定提交的六份 Math I/II 数据](https://github.com/OpenLMLab/GAOKAO-Bench/tree/6dbb24f8d8439041e5431c4c184a582182a6ce9c/Data) 上按[同一路由初筛](../../scripts/benchmark_gaokao_route.py)读取 844 条题干，去空白后共 816 道。关键词命中 101 条，去掉一道完全重复题后逐题复核。分类只依据题干，未用得分选题。

| 首轮复核 | 唯一题 | 明显文本缺损，先隔离 |
|---|---:|---:|
| 导数、函数切线或适合微积分的复杂函数问题 | 75 | 4 |
| 初等函数性质等邻近问题 | 12 | 2 |
| 圆锥曲线切线 | 9 | 2 |
| 点名撇号等误命中 | 4 | 1 |

无明确依赖缺失配图的候选。第二轮扩大到极值、参数、恒成立、零点、指数等线索，又筛出 213 条待查原始记录，补入 11 道可能适合导数法的题。核心 75 道剔除 4 道明显残缺后加上 11 道补充，共 82 个开发候选，合并已辨认的重复或近似题后为 76 组。保留原文排版警告。知识点由开发智能体复核，未经过第二位独立评审仲裁，可能仍有漏筛。

[复核脚本](../../benchmarks/highschool/v2_external_review.py) 的 I、II 代表卷别，F、M、O 分别代表填空、单选、解答，数字为上游零起点 index。已暴露的 2018 II_F53、2021 I_F70 和 2022 I_F80 仅作公开路由回归。最后一题单独登记，未计入导数候选。复核表 `model_group` 指向同源组，实际模型运行的单选题 ID 以[冻结清单](../../benchmarks/highschool/v2_external_data.py)为准。

### 两项可判分的外部任务

- **高考单选**。预选题干、选项完整且无需配图的 24 道导数与立几题。开发组 10 + 10 道，留出组 3 + 1 道。题目仅含上游题干、选项和直接求解指令。开发组另行算出 20 个选项并与原标签核对，20/20 一致。没有对填空和开放证明评阅，也没有运行图文版 SolidGeo。
- **首错定位**。使用 [StepVerify train](https://huggingface.co/datasets/eth-nlped/stepverify) 的 1,002 条记录，参考 [MathTutorBench 的 mistake_location 处理方式](https://github.com/eth-lre/mathtutorbench/blob/6faed173ec2bef55cb899b2a3e0f93982f9cb176/tasks/mistake_location.py)。英文题和解答保留原语言。正误解答各去掉最后一行，保留 1–9 行，核对首错索引没有被截掉，错行文本与标注一致。把正解作为另一份学生提交，教师看不到对错标签。正确解答目标为 0，首错从 1 开始。
- **分组**。以题干大小写归一化、移除标点和空白后的 SHA-256 为组。首错任务先排除 392 条历史抽样对应组，按 `sha256("v2-external-v1" + group)` 排序取前 14 个合格母题，前 10 组开发、后 4 组留出。每组正误两份提交一起分配。高考题额外按已辨认的近似题检查跨组冲突。开发样本不计入留出结果。
- **暴露**。[复核脚本](../../benchmarks/highschool/v2_external_exposure.py) 在两个冻结快照各 455 个源码、题库、示例、站点和评测文件中未查到完整归一化题干。翻译、截短、相似模板、预训练记忆仍可能重合。高考材料曾公开用于路由复测。进一步比对 2026-10-16 完整历史目录的 30,082 条清单及 5,124 个已有尝试文件名，发现首错开发组 9/10、留出组 3/4 曾出现同母题尝试，其中包含首错任务的分别为 3/10 和 1/4。没有按事后发现删题，也不能把这些题称为独立盲测。历史目录可选，不参与推理、评分或题单复现。

### 比较设置

| 系统 | 实际入口 |
|---|---|
| B0 | 第一轮本地开发副本 `45b526f`，冻结产品源码摘要 `a6005f95` |
| B1 | 同一底模加固定的[苏格拉底式系统提示](../../benchmarks/highschool/compare.py)，支持直接求解与保留历史 |
| B2 | 未测。本机 DeepTutor 目录不含 Git 版本和可核实的官方 Socratic Tutor 技能包，未确认真实有状态会话或相同模型接口 |
| M | 第二轮候选后端 `d2b962d`，冻结产品源码摘要 `4b9cba0e` |

运行前就将 M 对 B1 定为主比较，M 对 B0 为版本复测。B0、M 使用各自独立源码、每例新 SQLite、高二、真实 `/api/v2/math-tutor/ws` 及 `send_message`，只对完整且有正文的回复确认 `delivery_presented`。禁用同题题库答案查找，未挂载私人笔记、外部搜索或其他检索库。B0 和 M 保留自身路由与确定性数学工具，B1 没有这些工具，事后开发消融另列。尚未做分阶段教学策略消融、独立人工教学盲评或同平台竞品比较。

模型为 [Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B/tree/3101254bbe4169895668a0e7653c3fd1f313576e)，本地 MPS FP16，关闭思考与随机采样，输入上限 8,192 token。分类任务使用一次前向计算，在 A–D 或数字 0–9 的单个 token 中取最大 logit，不输入标签或预期行号。每例最多调用一次，60 秒超时，不重试。模型的选择范围受限，无法从这项实验估算自然拒答率、证明质量或独立答题能力。产品确定性回复允许不调用模型。完整回合时间从发出请求到收到整条回复，不含会话启动和权重加载。无首个有效反馈时间。所有 API 支付均为 0，未计电费和设备折旧。

高考答案须整条仅为单个选项，严格首错须整条仅为单个数字。产品失败、超时、无效格式都留在总分母按错计。兼容口径提取首个数字，缺数字按 0 估算，按行号多类计算 micro、macro、weighted F1。严格错行命中和正解误报单列。按母题整组配对重采样 10,000 次，种子 0，记录差异及 95% 分位数区间。单个题组不报区间。给定算力预先冻结小样本规模，跑齐清单即停，未做统计功效保证。

## 复现与中断恢复

归档的执行驱动见 [c66a5e8](https://github.com/coscatld/MathTutor/tree/c66a5e823f72a8c5e116b0beefb47e52274642eb/benchmarks/highschool)。后续 Windows 兼容性修订显式指定 UTF-8，改变部分驱动的文件指纹。恢复旧日志时使用原版本的驱动，新版另建空目录，不混用分数。

从仓库根目录运行。环境为 Apple M4、24 GB、macOS 26.6.2，驱动使用 Python 3.12.16 与项目开发依赖，预处理使用 DuckDB 2.0.1。回环服务使用 Python 3.10.21、PyTorch 2.14.0、Transformers 5.17.0、tokenizers 0.23.2、safetensors 0.8.0、FastAPI 0.162.5 与 uvicorn 0.54.0。命令中的 `python` 指向驱动环境，`DATA_PYTHON`、`MODEL_PYTHON` 指向另两个环境的 Python 可执行文件。`MODEL_DIR` 指向该修订的本地快照，目录名须为完整修订号。

**无需模型的核对**。从脱敏明细重算命中、失败、有效输出、时延、用量和配对差异，无法据此重建私有标签或 F1。

```bash
python benchmarks/highschool/v2_external_run.py audit
python -m pytest -q tests/test_v2_external.py
```

**准备独立快照和公开来源**。先确认本机保存 B0 提交。该提交包含第一轮私有参考题包，不随第二轮公开分支发布。缺少该对象时不可用其他基线冒充 B0。[固定的 StepVerify parquet 来源](https://huggingface.co/datasets/eth-nlped/stepverify/resolve/refs%2Fconvert%2Fparquet/default/train/0000.parquet)须与预处理脚本内固定 SHA-256 匹配。原题、判分键和未脱敏输出只放在忽略的构建目录。运行器只读 `inputs.json`，评分器才加载独立的 `gold.json`。

```bash
E="$PWD/build/v2/external"
H=benchmarks/highschool
mkdir -p "$E/b0" "$E/m"
git archive 45b526f0f62efb7645e65f1efc5f1b2c0afc4d75 | tar -xf - -C "$E/b0"
git archive d2b962dc0559bde347bd819d0d33abd5d9462016 | tar -xf - -C "$E/m"
python "$H/public.py" --screen ../GAOKAO-Bench --output "$E/screen.json"
python "$H/v2_external_review.py" ../GAOKAO-Bench "$E/calculus.json"
"$DATA_PYTHON" "$H/v2_external_data.py" ../GAOKAO-Bench "$STEPVERIFY_PARQUET" "$E/private"
```

有完整历史评测目录时，可额外运行 `python "$H/v2_external_exposure.py" "$E/private/inputs.json" "$HISTORY" "$E/b0" "$E/m" "$E/exposure.json"`。

**同题模型运行**。先在独立终端执行 `"$MODEL_PYTHON" benchmarks/highschool/v2_external_server.py "$MODEL_DIR"`。以下第一条跑三个系统的开发组，第二条检查开发日志后跑留出并判分。一次跑齐用 `all`。重复原命令可按题恢复，保留原失败记录。指纹不一致时须改用新目录 `--work`，禁止拼接。

```bash
python benchmarks/highschool/v2_external_run.py dev
python benchmarks/highschool/v2_external_run.py holdout
python benchmarks/highschool/v2_external_run.py audit --output "$E/report"
```

本次串行执行与上述入口相同的子命令。主实验当地时间 15:48–16:04，开发与留出均以退出码 0 完成。补充工具组约 21 秒。每个分组依次运行 B0、B1、M，再统一评分。B0 导入 `b0/src`，M 导入 `m/src`。B1 只用独立提示。私有目录含 52 份输入，未随报告分发。

```bash
for split in dev holdout; do
  for system in B0 B1 M; do
    folder=m
    if [ "$system" = B0 ]; then folder=b0; fi
    PYTHONPATH="$E/$folder/src" python "$H/v2_external.py" "$E/private/inputs.json" "$system" "$split" "$E/records"
  done
done
python "$H/v2_external_score.py" "$E/private" "$E/records" "$E/report"
```

**补充开发消融**。保持分类服务运行，仅对开发组 20 道单选追加本地工具。工具未返回内容时提供与 B1 相同的输入。其余情况将未加工的工具返回作为待核对的附加信息，不读取标签。两个阶段分进程执行。

```bash
PYTHONPATH="$E/m/src" python "$H/v2_external_tools.py" "$E" run
python "$H/v2_external_tools.py" "$E" report
```

**独立多轮实验**。先停止分类服务。另起终端运行 `"$MODEL_PYTHON" benchmarks/highschool/v2_external_record.py "$MODEL_DIR" "$PWD/build/v2/external/private/trace.jsonl"`，然后执行下列命令。恢复使用相同参数，按完整会话跳过已记录项目。输入替换为另行冻结的数值题组时使用 `--input`，移除 `--limit 1` 并更换输出目录。详见[多轮协议](../../benchmarks/highschool/COMPARE.md)。尚未接入原论文 GSM8K 学生与官方判分流水线，当前协议为 adapted。

```bash
python "$E/m/benchmarks/highschool/compare.py" --task correction --student-numeric --limit 1 \
  --b0 "$E/b0" --output "$E/correction" --resume
```

**补丁回放**。回环记录器只供本次仓库自编样例使用，底层调用原 `local_qwen.py`。它临时保存模型实际返回供回放，勿接入其他流量。补丁比较只导出布尔结果，不保存用户输入、原始生成文本或计分键。回放不再执行模型。仅在模型输入摘要一致时重用原响应，发生变化会报错。多轮回放保持原学生各次作答固定。

```bash
mkdir -p "$E/final"
git archive cdb65cface478d8e161d9b0c130d12687e61c726 | tar -xf - -C "$E/final"
for phase in dev holdout correction; do
  PYTHONPATH="$E/final/src" python "$H/v2_external_replay.py" "$E" "$phase" "$E/report/replay-$phase.json"
done
```
