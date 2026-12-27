# MathTutor V3 与 DeepTutor Chat 的同底模对照

本轮估计的是固定 Qwen3-4B、固定题目和单次调用预算下，各系统在题目上返回正确答案的比例。系统生成的上下文不同，实际输入 token 数随之变化。这个结果只能支持对所测配置的比较，不能推断完整 Deep Solve、个性化教学或真实学生的学习效果。

## DeepTutor 论文测了什么

2026 年 7 月的论文 v3 将个性化教学和公开解题分开。前者在五个学科建立 30 个知识库、90 个学生画像和 270 个任务，以模拟学生驱动多轮交互。[论文第 4、5 节](https://arxiv.org/html/2604.26962v3#S4)

| 公开解题任务 | 论文评测范围 |
| --- | --- |
| HLE | 500 道，含图文 |
| GPQA-Diamond | 198 道四选一 |
| LiveBench | Reasoning 类别 |
| GAIA | 验证集 1–3 级 |
| AA-LCR | 100 道长上下文题 |

论文的公开解题实验关闭知识库与个性化记忆，保留求解、代码和推理工具，GAIA 另开搜索。模型预算为 16,384 tokens，先抽取答案再用模型判定。本轮本地实验没有复现这套工具和判分预算，因此不与论文的 Pass@1 横向排名。[附录 D.4，表 6、7](https://arxiv.org/html/2604.26962v3#A4.SS4)

## 实际运行路径

- 上游固定在 [HKUDS/DeepTutor 的 37d9d984](https://github.com/HKUDS/DeepTutor/tree/37d9d984683e014a17c01751baf391dbe2933eec)。启动时校验完整提交号与工作树，隔离 Python、工作目录、HOME 和 DEEPTUTOR_HOME。
- [适配器](../../benchmarks/v3/deeptutor_adapter.py)直接运行上游 [AgenticChatPipeline](https://github.com/HKUDS/DeepTutor/blob/37d9d984683e014a17c01751baf391dbe2933eec/deeptutor/agents/chat/agentic_pipeline.py) 及其 [AgentLoop](https://github.com/HKUDS/DeepTutor/blob/37d9d984683e014a17c01751baf391dbe2933eec/deeptutor/agents/loop/agent_loop.py)。保留官方系统指令、运行日期、工作区、输出语言和回复处理。向上游登记已看过首次安装引导，避免第一题额外带上安装提示。
- 每题创建新会话，工具注册表为空，关闭联网、代码执行、检索和记忆。没有启用 Socratic Tutor 或 [Deep Solve](https://github.com/HKUDS/DeepTutor/blob/37d9d984683e014a17c01751baf391dbe2933eec/deeptutor/capabilities/solve/capability.py) 的计划、分步完成和重规划。适配器只覆盖上游最低 256 tokens 的输出预算和 OpenAI 客户端，禁止第二次请求。
- 本地 [Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B/tree/3101254bbe4169895668a0e7653c3fd1f313576e) 对所有系统关闭思考，温度为 0。选择题用中文环境，在 A、B、C、D 中贪心选一个 token。这个指标衡量强制选项的决策能力。题目没有附带答案、解析或评分标签。系统提示和实际请求取 SHA-256 摘要，避免在公开报告中复刻上游提示。
- 官方提示包含运行日期，同一天、同语言的重复请求可核对前缀摘要。跨日重跑时此前缀可能变化。首次加载及前缀缓存影响耗时，不据此宣称端到端加速。

## 192 tokens 批量补测

单个 token 的受限决策与允许推理后作答的评测分开统计。后者通过 [deep_batch.py](../../benchmarks/v3/deep_batch.py) 两次运行官方聊天流程。每道题只有一次实际模型推理。采集和回放都只连接临时本地中继，不调用模型服务。

1. `messages = collect(prompts, 192)` 为每题建立独立会话，按顺序返回完整 OpenAI messages 列表。中继只发占位回复，随后丢弃。原始消息仅留在本地。
2. 调用方将每条 messages 按原顺序交给同一 MLX 模型，每题生成一条至多 192 tokens 的答复，保留原始生成长度和结束原因。
3. `texts = replay(prompts, messages, outputs, 192)` 重新建立独立会话，逐条比较完整消息。校验通过后，中继只返回对应的首轮模型文本，由官方流程处理最终输出。消息不一致会终止评测，空白回复返回空字符串并记录一次请求、零次重试。原始截断状态由调用方保留。

两次运行仅在隔离子进程中将官方提示所用日期固定为实测日 2026-12-27。时间格式与文案由上游生成，跨午夜回放仍使用同一天。工具、记忆和多轮历史均关闭。可用 `python -m pytest -q tests/test_v3_deep_batch.py` 核对传输、历史隔离、空白回答与消息差异检测。

## LiveBench 空间推理

从 [LiveBench 官方 reasoning 测试集](https://huggingface.co/datasets/livebench/reasoning/tree/6fc6498a5dfba553f69f4413feabade1f1a2d384) 的 200 题中筛出 50 道 spatial，按 question_id 的 UTF-8 字节计算 SHA-256，升序取前 10 道。题目均为单轮英文开放题。样本摘要为 `c376897612056957cf107a63bb9e6f8ae432b947ca2d483cd626fb65a42c90e0`。各系统收到相同的原始用户输入，顺序逐题轮换。

每题至多一次本地推理，自由生成上限为 128 tokens，截断不续写。DeepTutor 通过本地中继收到一次结束信号，防止官方流程在截断后自动续答。原始结束原因保留在评分记录。MathTutor V3 走产品 WebSocket，禁用题库查表。只在全部 30 条预测落盘并确认匹配后读取答案。

评分直接调用固定版本的 [LiveBench v1 入口](https://github.com/LiveBench/LiveBench/blob/964ac1607a7f0a21505fdb385bba76880cd279ab/livebench/judges/v1/common.py) 和 [spatial 规则](https://github.com/LiveBench/LiveBench/blob/964ac1607a7f0a21505fdb385bba76880cd279ab/livebench/judges/v1/reasoning/spatial/utils.py)。截断、接口失败或判分异常均计零分，保留在分母中。公开文件只保留摘要、状态、调用用量和得分。此小样本主要检查系统能否在统一预算内给出可判分答案，不纳入中文单选总分。

### 初次对照结果

| 系统 | 答对 / 总题 | 模型调用次数 | 触达 128 tokens 上限 | 未调用模型 |
| --- | ---: | ---: | ---: | ---: |
| Qwen3-4B | 0 / 10 | 10 | 10 | 0 |
| DeepTutor Chat | 1 / 10 | 10 | 9 | 0 |
| MathTutor V3 | 0 / 10 | 2 | 2 | 8 |

30 条中有 21 条被截断，8 条在推理前由产品直接回复，余下 1 条完整模型输出得分。这 10 道题主要暴露了生成预算和英语题路由限制。两者同时制约结果，无法据此区分系统的几何推理能力。无 API 或判分错误。[初测脱敏记录](v3/livebench_spatial.json)

### 同题诊断

修改英文方位和变换题的识别规则后，MathTutor V3 在相同 10 题上仍为 **0/10**。8 题未调用模型，另外 2 题均截断。10 条回复的 SHA-256 与初测逐条相同。此次修改没有改善这个样本，英语几何题的识别范围和短预算下的答案交付仍需独立测试。[同题诊断记录](v3/livebench_spatial_recheck.json)

## 复现

初测使用产品提交 [4b03ee6](https://github.com/coscatld/MathTutor/commit/4b03ee6c6777a7cf8e5696b0133840f161a5084d) 的 src，第二次使用 [c4f2dad](https://github.com/coscatld/MathTutor/commit/c4f2dade84440f7027df3d84c8ccd2aa14ece768) 的 src。两者均已通过逐文件摘要核对。复现时保留评测脚本，并在新的临时工作区中单独切换产品版本，避免覆盖日常开发目录。

在仓库根目录使用包含 MathTutor 测试依赖的 Python 环境和本地 Qwen3-4B 服务。DeepTutor 独立环境使用 CPython 3.12，主要依赖包括 openai 3.76.1、httpx 0.29.0、pydantic 2.14.4、mcp 1.30.0 和 tiktoken 0.14.0。下面的命令用于干净环境。

```bash
# 从已安装 MathTutor 依赖的根目录创建独立复现位置
REPLAY=$(mktemp -d)
git archive c4f2dade84440f7027df3d84c8ccd2aa14ece768 | tar -x -C "$REPLAY"
mv "$REPLAY/src" "$REPLAY/src-recheck"
git archive 4b03ee6c6777a7cf8e5696b0133840f161a5084d src | tar -x -C "$REPLAY"
ln -s "$PWD/.venv" "$REPLAY/.venv"
cd "$REPLAY"
D=build/v3/deeptutor
mkdir -p "$D"
git init -q "$D/upstream"
git -C "$D/upstream" fetch --depth=1 https://github.com/HKUDS/DeepTutor.git 37d9d984683e014a17c01751baf391dbe2933eec
git -C "$D/upstream" checkout --detach FETCH_HEAD
uv venv --python 3.12 "$D/.venv"
uv pip install --python "$D/.venv/bin/python" -r "$D/upstream/requirements/core.txt" \
  openai==3.76.1 httpx==0.29.0 pydantic==2.14.4 mcp==1.30.0 tiktoken==0.14.0
uv pip install --python .venv/bin/python duckdb==2.0.1
export PYTHONPATH=src
.venv/bin/python -m benchmarks.v3.livebench_spatial prepare
.venv/bin/python -m pytest -q tests/test_v3_deeptutor_adapter.py tests/test_v3_livebench_spatial.py
```

测试使用本机模拟服务。单选正式评测由 [run.py](../../benchmarks/v3/run.py) 的 deep 分支执行。空间推理另用 [livebench_spatial.py](../../benchmarks/v3/livebench_spatial.py)，在上一步完成准备后启动服务并分开运行预测与评分。下载步骤核对数据和评分源码的 SHA-256。脚本拒绝覆盖已有预测，复跑请使用新的干净目录。

```bash
# 在另一终端按主评测流程启动 benchmarks.v3.serve，使用 127.0.0.1:18767
.venv/bin/python -m benchmarks.v3.livebench_spatial run
.venv/bin/python -m benchmarks.v3.livebench_spatial score
```

## 同题诊断的复现条件

首次运行的产品版本在部分英文问题上直接结束会话，没有调用模型。排查路由后，使用 [独立复测脚本](../../benchmarks/v3/livebench_recheck.py) 复查原来的 10 道题。此阶段只运行 MathTutor V3，同题结果用于诊断路由与输出预算，不能替换初次成绩或充当新增独立样本。

复现时先用初测产品版本完成原始预测和评分，保留它的 manifest、报告和输入文件。切换至调整后的产品版本后，以下命令校验题目、模型、推理预算和评测程序的一致性，再写入独立报告。重新选择题目或调整输出预算都会导致校验失败。

```bash
# 仅在上述临时复现目录中切换产品版本
test "$PWD" = "$REPLAY" && test -d src-recheck || exit 1
mv src src-initial
mv src-recheck src
PYTHONPATH=src .venv/bin/python -m benchmarks.v3.livebench_recheck run
PYTHONPATH=src .venv/bin/python -m benchmarks.v3.livebench_recheck score
```
