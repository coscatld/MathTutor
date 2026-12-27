# MathTutor Bench V3 复现

[数据集](https://huggingface.co/datasets/coscatld/mathtutor/tree/bcaebc448135fcc215603628a297e00820e7dca5/benchmark_v3) · [题族、生成与复核](../../docs/eval/V3_BANK.md) · [教学变更](../../docs/eval/V3_PEDAGOGY.md) · [DeepTutor 与 LiveBench](../../docs/eval/V3_DEEPTUTOR.md) · [结果](../../docs/eval/V3.md)

从仓库根目录执行。运行时文件只写入 `build/v3`。不要将下载的外部题干、作答原文、缓存、令牌或第三方源码放进公开提交。离线生成与评分使用 Python 3.12。模型服务使用独立的 Apple Silicon 环境。Windows 或 Linux 可独立检查题集和结果标记。

## 产品版本与材料

| 阶段 | 产品版本 | 用途 |
|---|---|---|
| 第二轮 | `d9ae539` | 高考、首错与多轮对照 |
| 第三轮初始 | `4b03ee6` | LiveBench 初评 |
| 第三轮分类 | `c4f2dad` | 1,152 道单选、外部组、LiveBench 初次修复、多轮原 18 题 |
| 中间量核对 | `d3afb77` | 调试组与新 18 题 |
| 多边形分面 | `e9d847c` | 最终产品与精确几何工具覆盖 |

下面使用最新评测脚本。复现第 1–4 节的分类与多轮初试时，先在仓库根目录创建一次性目录，保留最新脚本并提取指定产品。后续切换只在这个空白复现目录内完成。若只复算已发布的分数，直接从原仓库运行 `python -m benchmarks.v3.verify`。

```sh
ORIGINAL="$PWD"
RUN="$(mktemp -d)"
git archive HEAD benchmarks scripts docs/eval pyproject.toml README.md | tar -xf - -C "$RUN"
git archive c4f2dad src | tar -xf - -C "$RUN"
cd "$RUN"
export PYTHONPATH="$RUN/src"
```

使用此目录时，第 2 节首次 git archive 命令写成 `git -C "$ORIGINAL" archive d9ae539 src | tar -xf - -C "$E/v2"`。第 6 节两次 followup 使用独立目录中的后续产品，原仓库根目录执行如下命令即可提取。设置 PYTHONPATH 后从临时运行目录执行 followup。

```sh
mkdir "$RUN/coach"
git -C "$ORIGINAL" archive d3afb77 src | tar -xf - -C "$RUN/coach"
export PYTHONPATH="$RUN/coach/src"
```

第 6 节 polygons 使用最终版本，切回 `PYTHONPATH="$ORIGINAL/src"`。LiveBench 的两个历史快照和下载方法单独见 [V3_DEEPTUTOR](../../docs/eval/V3_DEEPTUTOR.md)。运行 `python -m benchmarks.v3.consistency` 需要在有 Git 历史的原仓库内，事先完成数据准备和 bank solver，再核对最终产品相对 `c4f2dad` 的分类路径。

## 1. 生成和复核

```sh
python -m pip install -e '.[dev]' duckdb==2.0.1
python -m benchmarks.v3.bank
python -m benchmarks.v3.bank --check
python -m benchmarks.v3.freeze bank
python -m unittest benchmarks.v3.bank.test_bank
python -m pytest -q tests/test_v3_*.py
```

也可以将上方 Hugging Face 固定版本中的 dev.jsonl 和 test.jsonl 放入 `build/v3/hf/benchmark_v3` 并从第二条 bank 命令开始。生成器依赖、校验细节见[题库说明](../../docs/eval/V3_BANK.md)。生成后按文件逐字节比对 SHA-256。请先确认与提交中的清单完全相同，再开始模型推理。

## 2. 冻结外部样本

```sh
E="$PWD/build/v3"
mkdir -p "$E/v2"
git archive d9ae539683e72ada5a698a717cfa1a23a2d00ba9 src | tar -xf - -C "$E/v2"
git init -q "$E/gaokao"
git -C "$E/gaokao" fetch --filter=blob:none --depth=1 https://github.com/OpenLMLab/GAOKAO-Bench.git 6dbb24f8d8439041e5431c4c184a582182a6ce9c
git -C "$E/gaokao" checkout FETCH_HEAD -- 'Data/Objective_Questions/2010-2022_Math_*'
curl -fL 'https://huggingface.co/datasets/eth-nlped/stepverify/resolve/refs%2Fconvert%2Fparquet/default/train/0000.parquet' -o "$E/steps.parquet"
python -m benchmarks.v3.freeze external
python -m benchmarks.v3.controls
```

[冻结器](freeze.py)固定试卷提交、Parquet 文件摘要和抽样种子。旧 20 道高考开发题仅用于回归。扩样排除 V2 的 24 题、题干归一化重复、已知缺损、常见需图表表达和不完整四选项，按哈希取 96 题。该规则不能保证所有 OCR 公式均准确。StepVerify 排除 V2 已取的 14 个母题，按题干哈希取 64 个新组。保留一正一误，去掉最后的答案行，要求正误行数相等、均为 1–9 行且标注的首错在截断后仍存在。历史公开实验、模型训练和其他题库仍可能有重合。另取 90 组本地产生的符号题做回归，非外部测试。

## 3. 启动同底模服务

在另一终端使用固定的 [Qwen3-4B 快照](https://huggingface.co/Qwen/Qwen3-4B/tree/3101254bbe4169895668a0e7653c3fd1f313576e)，下载目录最后一级是该提交号。模型在本次实验前已缓存。Debian 等系统若只想绘图，可仅安装 matplotlib 与中文字体。

```sh
python3.12 -m venv build/v3/llm
build/v3/llm/bin/python -m pip install -r benchmarks/v3/requirements-mlx.txt
HF_HUB_OFFLINE=1 build/v3/llm/bin/python benchmarks/v3/serve.py \
  ~/.cache/huggingface/hub/models--Qwen--Qwen3-4B/snapshots/3101254bbe4169895668a0e7653c3fd1f313576e
```

`serve.py` 仅绑定回环地址。FP16，关闭思考，不采样。分类只比较允许的单个 token 的 logit，选择题为 A–D，首错为 0–9。只对完全相同的长 token 前缀复用 KV 缓存。正式产品的自然对话不会强制这种解码。比较输入和评测协议见 [protocol.json](protocol.json)。单选的直接提示、学生重试和首错检查是三个不同任务。

## 4. 本地推理和配对验证

先按 [DeepTutor 安装方法](../../docs/eval/V3_DEEPTUTOR.md) 拉取指定提交并完成隔离安装。下列命令使用 V3 的产品源码，首轮 LiveBench 使用另行固定的早期版本。不同工作进程可以并行。对性能敏感时建议依次运行。本轮没有把并行环境下的耗时用于速度对比。

```sh
python -m benchmarks.v3.run bank qwen
python -m benchmarks.v3.run bank solver
python -m benchmarks.v3.replay bank
python -m benchmarks.v3.run paired deep
python -m benchmarks.v3.run external qwen
PYTHONPATH="$PWD/build/v3/v2/src" python -m benchmarks.v3.run external v2
python -m benchmarks.v3.replay external
python -m benchmarks.v3.run steps v3
python -m benchmarks.v3.run controls v3
PYTHONPATH="$PWD/build/v3/v2/src" python -m benchmarks.v3.dialogues v2
python -m benchmarks.v3.dialogues v3
python -m benchmarks.v3.score
```

- 推理不读 *.keys。原始输入只有 ID、分组、任务、正文，只有正文进入模型。每道 V2/V3 题经独立 SQLite、真实 WebSocket 请求与交付确认，关闭题库同题检索。
- `replay` 以独立 Qwen 的**实际输出**回放 V3 单选分支。如果 V3 调用了模型，所有消息的 SHA-256 必须与相同 ID 的独立 Qwen 完全一致。命中数学工具时不调用模型。评分另行要求每条回放结果等于独立数学求解器的唯一判定或同一输入的 Qwen 输出。回放不计算为新推理次数。可以在基线运行中添加 `--follow` 逐条核对。
- DeepTutor Chat 在每个留出题族按哈希抽 8 题，共 96 题。不对其余 1,056 道推测成绩。官方 AgenticChatPipeline 的上下文较长，模型、次数上限、输出预算相同，系统输入和工具权限有差异。
- [多轮协议](dialogues.py)沿用 [V2 交互循环](../highschool/compare.py)。三类各六道数值变式。给定相同的首次错误，教师回复最多 128 tokens，学生仅受有理数语法约束，至多 64 tokens。最多五次作答。改对时给新上下文的同一学生原题和最后一次提示，若它也答对或输出无效，原会话不计合格纠错。FEI 为合格会话的 1/(首次答对轮次−1) 对全体取均值。这是自动代理指标，不代表排除了所有泄答，不能用来估计真人学习效果。
- 记录状态、消息摘要、样本与程序指纹。一个样本失败就留在总分母，恢复仅跳过已经落盘的 ID。跨硬件、运行时间、动态系统消息和浮点运算可能影响结果。复测前使用新的空输出目录，避免混用历史运行。

## 5. 扩大独立推理预算

单 token 实验完成后发现裸模型反复选择同一字母，因此另设短推理诊断。保持原先 96 题和顺序，移除只要字母的限制，要求简短计算和单行结论。三个条件的生成上限都为 192 tokens，贪心解码，不限制字符集。无输出、超过上限、末行多选或无法识别均算错。展示原生 Qwen、官方 DeepTutor Chat 和数学工具加 Qwen 三组。第三组是工具消融，唯一数值匹配时直接输出选项，否则使用原生 Qwen 的同题作答。这一组没有额外做 WebSocket 会话。不得据此声称产品可自动生成全部题目的推导。

先关闭原回环服务释放内存，再用隔离解释器批量生成。采集阶段只保存官方流程构造的消息，丢弃传输占位回复。生成阶段对相同前缀复用只读 KV。回放时逐项核对上游送出的全部消息，将真正的模型返回交还官方流程。计分程序读回输出后才打开答案。

```sh
python -m benchmarks.v3.reason collect
HF_HUB_OFFLINE=1 build/v3/llm/bin/python -m benchmarks.v3.reason generate \
  ~/.cache/huggingface/hub/models--Qwen--Qwen3-4B/snapshots/3101254bbe4169895668a0e7653c3fd1f313576e
python -m benchmarks.v3.reason replay
python -m benchmarks.v3.reason score
python -m benchmarks.v3.format_audit
HF_HUB_OFFLINE=1 build/v3/llm/bin/python -m benchmarks.v3.full_reason \
  ~/.cache/huggingface/hub/models--Qwen--Qwen3-4B/snapshots/3101254bbe4169895668a0e7653c3fd1f313576e
python -m benchmarks.v3.full_score
build/v3/llm/bin/python -m benchmarks.v3.plot
```

评分时另附一项格式敏感性分析。若唯一明确的“答案：字母”紧跟上一句而未换行，format_audit 仍提取该字母。截断、含糊或多选仍按错计。图中两侧都按末尾明确答案计分，右侧另列严格分行分数。若要生成单 token 诊断图，可加 `--one-token`。

在最初 96 题上观察到格式差异后，固定这两套计分规则，再用相同底模、提示、解码与 192 tokens 上限补做另 1,056 题。生成步骤不读取答案和数学工具结果。原 96 题的输入摘要逐条一致时才复用已有输出。前一批每次最多同时生成 16 个序列，追加批为 48 个，批次与硬件可影响浮点计算。全量两组各 1,152 题，DeepTutor Chat 只参与子集。运行 `full_score` 时单独核对数学工具结果来自相同题干与选项的限选试验。工具未命中则沿用同题原生模型作答，没有再次生成。

## 6. 诊断与离线复算

```sh
python -m benchmarks.v3.followup development
python -m benchmarks.v3.followup fresh
python -m benchmarks.v3.polygons
python -m benchmarks.v3.verify
```

前两条需要先启动本地模型服务。多轮初试见产品快照 `c4f2dad`。后两组分别复用原 18 题和另外 18 道变式，不合并。多边形工具直接调用已校验的 LiveBench 评分程序，需先完成其 prepare 阶段。该工具单测独立于三个系统的模型比较。最后一条命令仅依赖仓库随附的脱敏逐项明细，核对正确数、配对区间、误报和模拟纠错指标，无需模型或外部题源。
