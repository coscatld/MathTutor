# 第四轮自适应推理实验

[评测方案](protocol.json) · [题库生成器](../v3/bank/) · [产品路由](../../src/mathtutor/application/adaptive_reasoning.py) · [结果报告](../../docs/eval/V4.md)

评测对象是要求返回一个字母的中文数学四选一。所有程序从仓库根目录执行。私有工作文件放在 `build/v4`，公开记录放在 `docs/eval/v4`。使用 Python 3.12。仓库记录中只保留选项、路由、题标识、耗时、截断和用量等核验所需字段。模型生成的推理文本只在内存中用于识别最终选项，不保存原文。

## 直接核对已发布分数

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e '.[dev]'
.venv/bin/python -m benchmarks.v4.evidence verify
.venv/bin/python -m benchmarks.v4.report --check
.venv/bin/python -m pytest -q tests/test_v4_*.py
```

复核程序不调用模型。它按已发布的 SHA-256 重新生成两份题单，逐题核对开发输入、六折结果、模型系数、阈值及正式测试的决策、工具结果和分数。它能验证报告与已发布选项记录的一致性。要独立检验推理结果需另跑下方实验。Windows 可使用虚拟环境的 `Scripts/python.exe`。

## 从头运行

使用单独的干净工作目录，保留仓库版本中的脚本与 [V3 题库清单](../../docs/eval/v3/bank.json)。在**新建的实验目录**内，把已有 `docs/eval/v4` 移至另一个位置，避免和旧记录混用。不得在已存在的测试结果上选择或重调阈值。若只想核对现有结果，使用上一节。

### 1. Windows CUDA 实验

本轮采用 [Qwen3-4B-GGUF 官方快照](https://huggingface.co/Qwen/Qwen3-4B-GGUF/tree/bc640142c66e1fdd12af0bd68f40445458f3869b) 的 `Qwen3-4B-Q4_K_M.gguf`。下载到 `build/v4/local/`，程序启动时按 [protocol.json](protocol.json) 校验完整 SHA-256。将 [llama.cpp b13733](https://github.com/ggml-org/llama.cpp/releases/tag/b13733) 的 Windows CUDA 12.4 x64 版解压到 `build/v4/llama/`，确保 `llama-server.exe` 与配套 DLL 在该目录中。本机已安装 CUDA 12.6，能提供所需的 CUDA 12 运行库。

在仓库根目录用 PowerShell 运行以下命令。首次部署前确认显卡、驱动与中文字体可用。测速与正式推理共用同一个虚拟环境。

```powershell
nvidia-smi
py -3.12 -m venv build\v4\env
$python = ".\build\v4\env\Scripts\python.exe"
& $python -m pip install -e ".[dev]" -r benchmarks/v4/requirements-cuda.txt
& $python -m benchmarks.v4.data dev
& $python -u -m benchmarks.v4.pilot --widths 16 8 --n 32
& $python -u -m benchmarks.v4.pipeline
```

`pipeline` 顺序执行开发集两组、完整性检查、校准、复算、冻结、测试集三组、复核、绘图和中文报告生成。最后更新根目录 README。可加 `--regression` 在末尾执行全仓检查，需先安装 Node 及在 `web`、`desktop` 分别执行 `npm ci`。不推送 Git，不发布安装包或网站。

**断点恢复**　查看 `build/v4/status.json` 和终端输出。若进程已退出，重新运行相同的 `pipeline` 命令即可。已完成批次按清单、题号、种子、模式和用量复核，跳过已完成批次。已有冻结文件时只复算并比对校准结果。进程持有系统文件锁，Windows 上仅运行期间申请防止空闲睡眠。连接中断时最多恢复两次，每次从缺失的批次继续。已返回的空白、截断和无效选项全部计错，不重抽。

**测速记录**　同一组 32 道盲化开发题在两档并发下分别快答与思考。测速使用独立种子，只保留[各批汇总](../../docs/eval/v4/pilot.json)。正式开发集从第一题重新生成。设备为 RTX 4060 Laptop GPU，独立显存 8,188 MiB，驱动 566.24。NVML 每 100 毫秒及批次边界采样一次，峰值包含桌面和其他进程。

| 并发 | 快答输出 token/秒 | 思考输出 token/秒 | 两组总用时 | 整卡峰值 MiB | 余量 MiB |
|---:|---:|---:|---:|---:|---:|
| 16 | 172.64 | 108.32 | 249.39 秒 | 6,912 | 1,276 |
| 8 | 158.85 | 105.36 | 255.29 秒 | 5,312 | 2,876 |

正式运行选择 8 路，样本用时增加约 2.4%，显存余量增加约 1,600 MiB。按两组测速墙钟时间外推开发集和测试集 A/B，再把 C 组用时从零到另一轮全量思考分别估算，约需 10.2 至 12.7 小时。这是排期估计，实际用时随输出长度、批次尾部等待及设备负载变化。

服务仅监听本机回环地址，禁用提示缓存和上下文滑动。37 层全部放入 CUDA0，每路上下文 2,560 tokens，KV 缓存为 Q8_0。模型权重始终为 Q4_K_M。预热时核对两种官方聊天模板，调用原生 `/completion` 获取生成 token ID 和终止原因，排除 EOG。采样器依次使用 top-k、top-p 和温度，关闭额外的 min-p 过滤。每组每题独立设种，组别和批内位置都参与种子计算。精确工具只在自适应组启用。

### 可选的 Apple Silicon MLX 路径

MLX 仍可在独立目录中从头运行。它使用自己的 FP16 权重和批大小，清单会阻止与 CUDA 记录混用。以下是手动分步流程。

使用 Apple Silicon 和 [Qwen3-4B 指定版本](https://huggingface.co/Qwen/Qwen3-4B/tree/3101254bbe4169895668a0e7653c3fd1f313576e) 的完整权重，默认读取 Hugging Face 本地缓存。自定义快照位置时，在两次 run 命令末尾加 `--model /path/to/3101254bbe4169895668a0e7653c3fd1f313576e`。运行时显式转换为 FP16。

```sh
uv venv --python 3.12 build/v4/llm
uv pip install --python build/v4/llm/bin/python -r benchmarks/v3/requirements-mlx.txt
export PYTHONPATH="$PWD/src"
export HF_HUB_OFFLINE=1
export MPLCONFIGDIR="$PWD/build/v4/mpl"
.venv/bin/python -m benchmarks.v4.data dev
build/v4/llm/bin/python -u -m benchmarks.v4.run dev --backend mlx
```

每轮保存一个原子写入的检查点。一个进程持有推理锁。中断后先确认没有在跑的同名任务，再执行相同的 run 命令。输入、运行环境、模型配置与源码摘要须一致。进程恢复时已完成的批次只复核，不重复抽样。设备、库版本、调度和浮点误差会影响重复运行的结果。脚本在真正的计时之前执行短预热。

### 2. 仅用开发集确定界限

```sh
.venv/bin/python -m benchmarks.v4.evidence dev
.venv/bin/python -m benchmarks.v4.data pairs
.venv/bin/python -m benchmarks.v4.calibrate build/v4/dev_pairs.jsonl
.venv/bin/python -m benchmarks.v4.evidence freeze
```

3,456 题均分别执行快速模式和思考模式，包括本地能精确解决的题。模型输入只含题干、四个选项和相同要求。生成记录齐全后才合入答案和题族信息。两种模式使用相同温度 0.6、top-p 0.95、top-k 20。快速模式关闭 thinking，最多生成 512 tokens。思考模式开启 thinking，最多生成 2,048 tokens。要求末尾给出明确的 A、B、C 或 D。无效、空白、未完成思考或截断均计错，无额外重试。

[校准程序](calibrate.py)对工具未覆盖题拟合带正则项的线性回归。每题目标是思考模式的正确标记减快速模式的正确标记。输入只用题干内数值个数、最长数字位数、运算符、关系符、括号嵌套、变量种类、文字量和分句数。模型不接收选项内容作为路由特征，也不接收参考答案、难度、题族、学科、学生画像或历史得分。线性预测限幅至 [−1,1]，表示估计的正确率净变化。

36 个开发题族按带固定前缀的散列排序，按序号模 6 分组。同一题族不能跨折。每轮用 5 折拟合并在其中做内层交叉验证，随后评估未参与拟合和界限选择的第 6 折。报告中 `nested` 是这六轮外折评估。最终在所有开发题的折外预测上选择阈值，再使用所有未命中工具的开发题拟合部署系数。

候选阈值从 −1.00 到 1.01，间隔 0.01。折外估计和在开发集上重拟合的平均生成量都须不超过裸模型全量思考的 50%。候选中先最大化折外正确题数，同分优先生成量较低者，再优先较高阈值。该预算只约束开发阶段。冻结文件记录模型、打分脚本、生成协议、开发结果与测试题面摘要。

### 3. 运行独立测试和制图

```sh
.venv/bin/python -m benchmarks.v4.data test
build/v4/llm/bin/python -u -m benchmarks.v4.run test --backend mlx
.venv/bin/python -m benchmarks.v4.evidence test
.venv/bin/python -m benchmarks.v4.report
.venv/bin/python -m benchmarks.v4.evidence verify
build/v4/llm/bin/python -m benchmarks.v4.plot
.venv/bin/python -m benchmarks.v4.analysis --update-readme
```

测试集保留 12 个完整题族共 1,152 题，每组各答一次。原生快速组和全量思考组关闭数学工具，自适应组先核验数学工具的唯一选项，未命中时按冻结阈值切换模式。自适应组实际调用模型生成自己的答案，未复用基线回答。另做三个离线对照，分别把数学工具与快答、思考、同一阈值的基线记录组合，分析工具、门槛及采样差异。离线组合不推算延迟。

开发与测试使用相同批大小，CUDA 每批 8 题，MLX 每批 16 题。整批结束后接收下一批。各组用相同题序，并按批轮换运行顺序。每题延迟从批次进入路由和编码前开始，到该题取得最终选项或终止为止，含批内等待。工具题记录真实本地用时，模型输入与输出均为零。吞吐量按各组的批次总墙钟时间计算，包含本地回环通信，不含权重加载、预热和界面。输出 tokens 包括内部思考，不计终止标记。

分学科吞吐量按各科题数或输出量除以所在组总墙钟时间计算，反映混合批次中各科的贡献。整体及各科正确率区间和组间配对差异按题族自助抽样 10,000 次，种子为 0。每科只有三个测试题族，解读区间时应考虑题族样本量。
