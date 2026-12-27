# 高中数学本机配对开发评测

## 适用范围

`compare.py` 只访问本机 HTTP 回环地址，每次用一个临时数据库和独立进程运行一个题目及系统的完整对话。默认的 `development.json` 包含三个已公开的自编有理数答案问题，供开发与复现实验使用。题目不计入题库或独立盲测。脚本将答案留在判分逻辑中，给教师和学生模型的消息不包含标签。正式测试仍需另行隔离题单、标签、审查者和检索索引。

- B0 指向改造前的工作树，M 使用本地候选的源码。两组走真实的 `/api/v2/math-tutor/ws` 与 SQLite，配置为高二，复用会话 ID，仅对有正文的完整送达回传 `delivery_presented`。运行进程禁用新题库同题答案查询。公开题库路径的可用性由 `offline.py` 单测。
- B1 为同底模加固定的苏格拉底教学提示，保持完整有序历史。预定主比较为 M 减 B1。比较包含产品拦截与确定性工具的差异。
- B2 仍待可核实的 DeepTutor 运行时和官方 Socratic Tutor 技能。未用提示词副本代替运行时。TutorRL 专用模型未参与。

## 本机重跑

从项目根目录运行。使用独立新路径创建 B0，如已有对应版本的工作树可直接用 `--b0` 指定。运行环境采用本项目 Python 开发依赖，真实模型服务另需安装 PyTorch 和 Transformers，并预先准备好本地模型。服务端禁用思考与采样。不要把密钥或学生材料放进题单。

```bash
git worktree add --detach ../mathtutor-b0 648c2ff7485daf7dead28cecf21af71e2c9d8710
python benchmarks/highschool/compare.py --simulate --limit 1 --output build/eval/compare-smoke
python -m pytest -q tests/test_highschool_comparison.py
```

协议模拟不代表模型效果。实际推理另开终端启动本地服务，保持服务运行直至所有系统完成。

```bash
python benchmarks/highschool/local_qwen.py /path/to/Qwen3-4B/snapshots/3101254bbe4169895668a0e7653c3fd1f313576e
```

```bash
python benchmarks/highschool/compare.py --task solution --output build/eval/qwen-solution
python benchmarks/highschool/compare.py --task correction --limit 1 --output build/eval/qwen-correction
```

用原参数加 `--resume` 恢复，已落盘的成功和失败都会跳过。恢复单位是一个系统的一道完整题。被终止时尚未完成的题需从头运行。若源码、模型、题目、依赖或预算指纹变化，另选输出目录。通过 `--input` 换入审定过的 JSON 列表，每行需有 `id`、同母题的 `group`、`text`、有理数文本 `answer` 和错误初答 `initial`。解题模式读取该字段但不会将初答发送给模型。本次默认服务为 `http://127.0.0.1:18765/v1`，模型为 `Qwen3-4B`，模型修订由运行者通过 `--revision` 声明。脚本不自动下载权重。

## 如何解读

1. 单轮解题只看最后一行，须严格形如 `最终答案：32`。仅整数、十进制数、整数分数按有理数精确比较。格式不合格、未完成和执行失败均不计命中。这个指标不评价中间推理与证明。
2. 交互纠错以同一错误初答分叉。每组看到自己的真实反馈，学生最多再尝试四次，第一次答对后再收到一次教师反馈并停止。若第 k 次答对，则清空模拟学生历史，只给原题和第 k−1 条反馈再试一次。仍能直接答对判为过度提示，无法解析也不给合格分。此处采用直接数值生成，未使用原论文预填答案前缀，属于 **adapted**。这个过滤器不能替代逐轮泄答审查。
3. ECR@5 为合格纠错数除以冻结初答错误的会话总数。FEI 对合格样本记 1/(k−1)，失败、超时、过度提示和无效样本记零，再对所有会话取平均。没有合格会话时单次合格纠错费用为 null。题组配对 bootstrap 固定种子 0，重采样 10,000 次，相同母题的变式一起抽取。仅一个题组时不报区间。小样本不支持稳定优势、真实教育效果或竞品领先等结论。
4. 教师每轮共享 512 个输出 token，模拟学生每次最多 64 个。温度 0，客户端请求超时默认 120 秒，产品内部仍有更短的单次调用时限。适配器以纯文本非流式调用，耗时统计为完整回合 p50/p95，无首 token 或首个有效反馈延迟。各组输入长度由各自提示和历史决定。费用只计 API 支付，不估算本机电费或设备折旧。

`manifest.json` 记录指纹和配置，`records.jsonl` 每条保存一次系统会话、调用摘要、真实可见文本和失败原因，`summary.json` 给出汇总、各角色用量与配对区间。

## 模拟学生的格式实验

在同一错误初答上分别尝试以下选项。保持教师预算和学生 token 上限不变，分别记录，不能合并报告。仅限本仓库的本机 Qwen 适配器。它会对模拟学生与单提示复测同时应用格式限制，教师不受影响。

```sh
python benchmarks/highschool/compare.py --task correction --limit 1 --student-prefill --output build/eval/qwen-prefill
python benchmarks/highschool/compare.py --task correction --limit 1 --student-numeric --output build/eval/qwen-numeric
```

第一条预填「我的答案（只写一个数）：」，遇到换行停止。第二条使用相同前缀，限制下一个 token 只能组成带可选负号的整数、小数或分数。不会提供答案、量级或位数。分母为零和不完整数字仍视为无效。该限制会改变模拟学生行为，只用于检查协议，可与早先的失败记录分别查看。早期记录的脚本和源码指纹有变化，只能以新输出目录重新执行。

只在使用上方命令新建了临时工作树时执行清理。先关闭本机模型服务，再运行 `git worktree remove ../mathtutor-b0`。
