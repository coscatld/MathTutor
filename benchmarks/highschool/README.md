# 高中工作台评测

从仓库根目录激活 Python 3.11–3.13 虚拟环境，安装 `python -m pip install -e ".[dev]"`。结果和预算在[评测卡](../../docs/eval/HIGHSCHOOL.md)。所有命令默认在本地写入 `build/`，请为每次独立试验使用新的输出目录。

## V2 零费用复现

首次准备使用完整 Git 历史、Python 3.12 和[固定的六份高考数据](../../docs/eval/GAOKAO_ROUTE.md)。在根目录运行，所有推理都在本机完成，无需下载模型。

```sh
python benchmarks/highschool/v2_regression.py ../GAOKAO-Bench
```

输出在 `build/reports-v2`，工作目录为 `build/regression-v2`。运行每个版本时先从 Git 导出独立目录，确认导入来源后执行同一组驱动。中断后用原命令续跑。更改评测驱动或数据后请传入新的 `--work` 和 `--output`。传入 `--evidence "$HOME/Downloads/MathTutor-Bench-Evidence.zip"` 可另行核对本地证据清单与 PR #6 的复跑结果。

公开复现使用 `773e7d2` 作为第一轮工作台代理，默认不含私有 32 题。持有原始本地提交时加 `--b0 45b526f` 可与[本轮报告](../../docs/eval/V2.md)完全对齐。两版应用代码仅有本地题包装载差异。复现后按[同底模实验与恢复步骤](../../docs/eval/V2_EXTERNAL.md)运行开发集、留出集和模拟纠错。同底模试验需要另行准备已授权的本机模型和数据。

## V2 浏览器验收

在中文开发界面和隔离数据目录下执行。需要已安装的 Chrome、Python Playwright 和本机文字识别。这个测试会完成首次引导、创建合成对话、识别浏览器生成的公式截图并发送核对过的文字。请勿使用个人学习库。

```sh
MATHTUTOR_DATA_ROOT="$PWD/build/browser-sandbox" python -m mathtutor
# 在另一个终端启动前端
npm --prefix web run dev
# 在已安装 Playwright 的环境执行
python benchmarks/highschool/v2_browser.py http://127.0.0.1:3000
```

覆盖公式占位跳转、输入法组合期间回车、局部转写、变更选区后重新确认、直接展示切线方程与移动切点。实际运行使用 3198 端口，并将后端 MATHTUTOR_ALLOWED_ORIGINS 设为对应的本机地址。

## 第一轮离线复现

```sh
python scripts/check_highschool.py --baseline
```

需要本地 Git 中有基线 `648c2ff7485daf7dead28cecf21af71e2c9d8710`。脚本在系统临时目录创建基线并自动清理，候选用工作区代码。省略 `--baseline` 只检查候选。两组各跑 42 道已见题、5 道反例、120 个不等号变体、34 条逐行案例、合成诊断、固定多轮和原题库审计。候选还检查专题快照与新增测试。

输出在 `build/eval/school/`。首先看 `offline.json`，再对照 `b0.jsonl` 和 `candidate.jsonl`。记录按 `mode,id` 或 `anchor,claim` 配对。原题见 [seen.json](seen.json)，反例和话术匹配式见 [offline.py](offline.py)。每题使用独立会话，后续提示、解答、检查分别从题面重新开始。计时包含本机测试客户端和同步送达，不含真实浏览器绘制或模型计算。该流程没有远程评分或真实学生。

- 仅检查新增题库可运行 `python scripts/audit_highschool.py`。题面和数值变化须复核后再更新快照。
- 前端在 `npm --prefix web ci` 和 `npm --prefix web test` 后运行 `node web/scripts/audit-bank-graphs.mjs`。这个命令统计解析器能生成的场景，不能保证复原所有已知条件。
- 全量检查须另装桌面依赖 `npm --prefix desktop ci`，再运行 `python scripts/check.py`。

## 同题多系统

按[本机配对协议](COMPARE.md)准备 B0 和本地 Qwen 服务。以下第一条只测试协议，第二条跑开发题，最后一条是隔离后题单的入口。没有审定题单时不要把开发题当成正式测试。续跑需原路径、原参数和完全相同的指纹，追加 `--resume`。

```sh
python benchmarks/highschool/compare.py --simulate --limit 1 --output build/eval/dry
python benchmarks/highschool/compare.py --task solution --output build/eval/solution
python benchmarks/highschool/compare.py --task correction --input /path/to/held-out.json --output build/eval/held-out
```

正式执行前应按母题、翻译及图形同构分组，排除题库、演示和检索库中已见的内容，锁定模型、学生生成模式、评分器和停止条件。固定错误初答的每题每系统最多 5 次教师回复、4 次模拟重答、1 次单提示复测，输出上限分别为 512、64、64 token。若有 100 题、3 个系统，最多生成 864,000 个输出 token，另计输入和失败调用。这里的教师上限按每回合合并，实际产品可能多次调用。脚本只允许回环 HTTP 地址。本机自托管模型的 API 支付为 0，未计算设备消耗。

## 公开基准适配

以下可选筛选命令从 [GAOKAO-Bench](https://github.com/OpenLMLab/GAOKAO-Bench/tree/6dbb24f8d8439041e5431c4c184a582182a6ce9c) 获取固定版本的六个数学文件。首次需要网络，输出只有题干哈希和从零开始的文件内行号，筛选只读题面。人工复核相关性、漏题、缺图和题干完整性后才可冻结测试集。

```sh
python benchmarks/highschool/public.py --screen build/gaokao --output build/gaokao.json
python benchmarks/highschool/public.py --task steps --labels /path/to/labels.json --predictions /path/to/predictions.json --output build/steps.json
```

标签为 JSON 数组，每项至少含字符串 `id`、同源组 `group`、分区 `split` 和 `target`。预测单独保存为 ID 到字符串的 JSON 对象。仅评 `test` 分区，同组跨分区会终止。图像任务还需提供对应原图的 `image_sha256`，调用方负责核对原图内容。导入器不向模型提供答案，也不下载受限数据。

| --task | 数据及附加字段 | 当前输出 |
| --- | --- | --- |
| steps | [MathTutorBench](https://github.com/eth-lre/mathtutorbench) 的首错行任务，target 为整数，0 表示全对 | 兼容提取首个数字、无数字回落 0 的多分类 F1。另报仅接受整行数字的首错命中、正确解误报和无法解析数 |
| gaokao | format | 封闭题严格匹配，open 仅计待审，证明须按预设命题和理由盲审 |
| solid | [SolidGeo](https://solidgeo.github.io/) 的 language、level、category、difficulty | 分组文本匹配与缺失数 |
| scratch | [ScratchMath](https://github.com/ai-for-edu/ScratchMath) 的 error_type、reference_access | 按错因与参考解可见性分组匹配 |
| unimer | [UniMER](https://huggingface.co/datasets/wanderkid/UniMER_Dataset) 的 subset | 只去空白比较公式，未实现 CDM |

这些是本地筛选与评分适配器，尚未完成官方全量运行、盲评或跨系统视觉评测。[多轮纠错](https://github.com/KUNLP/LLM-MATH-TUTOR-EVAL) 采用改编协议，详见上文。正式种子与分组需随题单冻结。
