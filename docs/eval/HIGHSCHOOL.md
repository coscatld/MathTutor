# 高中数学工作台第一轮评测归档

本文的 M 对应第二轮的本地 B0。后续的接题改进、导数候选复核、PR 与实测数据见 [V2 评测卡](V2.md)。第一轮公开代理为 `773e7d2`，需要外部题包时参照 [README](../../README.md) 加载。

[90 秒实机录屏（含 V2 结尾）](assets/highschool/workbench.mp4) · [题库与复核](../HIGHSCHOOL_BANK.md) · [复现入口](../../benchmarks/highschool/README.md) · [本地模型协议](../../benchmarks/highschool/COMPARE.md)

**结论**　两组已见题的接题与符号处理问题得到修复。交互纠错仅做了开发调试。没有独立盲测、真人迁移成绩、竞品优势或提速结论。

## 离线回归

B0 为 `648c2ff7485daf7dead28cecf21af71e2c9d8710`。M 为本地开发版。使用相同 [42 道原题](../../benchmarks/highschool/seen.json)，包括 16 道导数和 26 道立体几何及空间向量。运行 `python scripts/check_highschool.py --baseline`。见[汇总](highschool/offline.json)、[B0 分项](highschool/b0.jsonl)和[M 分项](highschool/candidate.jsonl)。

| 指标 | B0 | M |
| --- | ---: | ---: |
| 函数级路由触发范围或解析提示 | 31/42 | 0/42 |
| 离线 WebSocket 首轮出现预定义的四类边界或不可用话术 | 33/42 | 0/42 |
| 追问提示未完整交付 | 19/42 | 0/42 |
| 追问整解未完整交付 | 19/42 | 0/42 |
| 追问整解出现固定话术 | 22/42 | 0/42 |
| 不等式方向核验符合预期，含正确与反向陈述 | 72/120 | 120/120 |
| 逐行推导开发例匹配，含首错位置和诊断 | 34/34 | 34/34 |
| 固定多轮场景通过，各按对应版本规则 | 16/16 | 16/16 |
| 多轮算式已核验正确 / 提取到的检查项 | 30/45 | 35/50 |
| 原课程数学审计 | 162/162 | 162/162 |

- 四类话术由[脚本](../../benchmarks/highschool/offline.py)匹配。未命中也可能只是泛泛而谈。例如正三棱柱的面数和棱数一题，原版邀请继续描述，M 提醒分开数底面、侧面及棱。未做首轮有效帮助盲评。M 的 42 条完整解答均取自已见题的参考解。检查分支未提供实际推导，42 条均要求补充步骤。另测 5 个缺图、缺高、退化、定义域和垂直判定问题，M 给出相应澄清或反例。
- 两个多轮情景更新了协议。`answer-gate` 改测只要提示时不泄答，`composite-answer-and-request` 改测提交错误同时索答时先指出错误再交付解法。两版算式分母不同。种子 0 的有符号减法合成诊断仍为主动 200/200、随机 165/200、固定 43/200。
- 本机并行运行了构建和模型任务。离线首轮完整响应 P95 为 25.39 → 40.23 毫秒，仅作该次运行记录。没有计量首个有效反馈延迟。

## 本机 Qwen3-4B 文本实验

模型修订 `3101254bbe4169895668a0e7653c3fd1f313576e`，温度 0，教师每轮最多 512 个输出 token，模拟学生每次 64 个。B0 和 M 通过产品 WebSocket 与隔离 SQLite 运行，关闭同题答案查询。B1 为同底模加固定苏格拉底提示，主比较为 M 对 B1。开发题与评分器公开，组间输入长度和确定性工具有差异。三组本地 API 支付均为 0，未计电费。

### 直接解题

[3 道自编题](../../benchmarks/highschool/development.json) · [版本和预算](highschool/qwen-solution/manifest.json) · [逐条输出](highschool/qwen-solution/records.jsonl) · [用量与区间](highschool/qwen-solution/summary.json)

| 系统 | 严格末行命中 | 教师调用次数 | 输入 / 输出 token | 完整回合 P50 / P95 秒 |
| --- | ---: | ---: | ---: | ---: |
| B0 原版 | 2/3 | 2 | 3657 / 515 | 33.26 / 36.80 |
| B1 强提示 | 2/3 | 3 | 571 / 1260 | 44.67 / 46.70 |
| M 开发快照 `3e6067e2` | 3/3 | 3 | 6026 / 944 | 38.55 / 51.63 |
| B2 DeepTutor | 未运行 | — | — | — |

B0 的极值题在进入模型前被拦截。B1 斜率题给出正确数值 22，但在末行前加了 Markdown 标题。M 的长方体题数值 26 正确，却把 C₁ 误说成 CA₁ 的对角线端点。C₁ 应是 C 沿竖直棱上移 24 的点。配对重采样 10,000 次，严格格式下 M−B1 为 +33.3 个百分点，95% 区间为 [0, 100] 个百分点。按数值人工核对，B1 和 M 各 3/3。样本不足以判断稳定优势或推理质量。

### 模拟纠错

固定同一道极值差问题，初答 16，目标 32。每次都从同一初答分叉，最多五次作答。单提示复测为改编协议。三个格式实验独立记录，不能合并样本。

- [原协议记录](highschool/qwen-correction/records.jsonl)与[汇总](highschool/qwen-correction/summary.json)中，三个学生都耗尽 64 token，有效会话 0。B1 教师直接给了 32，M 教师假定学生已经求导。此后已加强针对无依据表述的提示过滤。直接解题与本轮记录都来自最终修复前的开发快照。
- [预填前缀记录](highschool/qwen-prefill/records.jsonl)中 B0 和 M 没有产生非空答案，B1 返回带加粗标记的数字，三组仍无有效会话。M 的提示已不再假定学生求过导。预填实验启动后 A2 订正文案有微调，启动指纹与最终源码不同。前两轮失败均按协议记零，不能用来比较纠错能力。

**限制数字格式的实验**　[版本](highschool/qwen-numeric/manifest.json) · [逐轮文本与调用](highschool/qwen-numeric/records.jsonl) · [汇总](highschool/qwen-numeric/summary.json)。只在模拟学生和单提示复测时约束可生成的字符，不提供答案。各系统有效 n=1，均无合格纠错，ECR@5 为 0/1，FEI 为 0，每次合格纠错费用无定义。只有一个题组，不报告区间。

| 组别 | 学生重答序列 | 单提示复测 | 教师输入 / 输出 token | 学生输入 / 输出 token，含复测 | 完整教师回合 P50 / P95 秒 |
| --- | --- | --- | ---: | ---: | ---: |
| B0 | −16、16、16、16 | 未触发 | 10229 / 421 | 1354 / 13 | 17.33 / 20.69 |
| B1 | 32 | 32，过度提示 | 842 / 617 | 1064 / 6 | 32.56 / 45.18 |
| M，`03525dcd` | 16、−16、−16、16 | 未触发 | 10876 / 232 | 796 / 14 | 12.75 / 18.93 |

M 第二轮又出现“你已经正确求导”的无证据判断。已用该句补充过滤和规则回归，改为请学生给出导数和方程。修复后没有重跑模型实验，未开展真人实验。基于句式的过滤仍可能遗漏其他表述，反复提示检查符号也未能帮助该模拟学生改对。

## 适用范围与复核

[GAOKAO 筛选清单](highschool/gaokao.json)从 844 条数学题中按题干关键词筛出 101 条，去重后 100 个候选，相关性和缺图仍待审核。其他公开任务见[导入与评分口径](../../benchmarks/highschool/README.md)。未连接到带可验证官方技能和固定版本的 DeepTutor 实例，也未运行 TutorRL、公开榜单全量评测、付费评审或真人实验。

macOS 26.6.2、Chrome 159、Python 3.12.16、Node 22.22.2。录屏使用合成题图和独立数据目录。已验证 Vision 截图转写、点选旋转与变高、导数符号变化、MathLive 插入、逐行订正与历史恢复。阻断 Three.js 资源时可退回 SVG。真实手写识别、Windows 和安装包未验收。图上测量不计分，开放证明仍需审阅。没有修改旧数据库结构或远程仓库。回退可在无未保存编辑时切回本地 `main` 的基线代码，使用独立的数据目录。

### 本地验收记录

| 命令 | 结果 |
| --- | --- |
| `python scripts/check.py` | API 契约一致，Python 4,685 通过、22 跳过，前端 381 通过，Next.js 生产构建通过。桌面契约 59 通过、2 项成品检查跳过，未配置发行打包环境 |
| `python scripts/check_highschool.py --baseline` | 专项复跑 80 项和 120 个子测试通过，包含补充的订正回执和评测回归。与全量检查有重叠 |
| `python scripts/build_question_bank_catalog.py` | 连续生成两次，原目录及课程数据无差异 |
| 模拟纠错后的最后一轮提示修复 | 217 项和 120 个子测试通过，包括提示、原位订正、路由、输出契约和多轮回归，未再次运行全套构建 |
| 可选组件复跑 | 在临时目录引入 PyMuPDF 2.1、Torch 2.13.0 和 sqlite-vec 动态库，重跑原来有跳过项的 6 个文件，137 项全部通过，覆盖先前跳过的 22 项 |

可选测试文件为 `tests/` 下的 `test_document_pipeline.py`、`test_document_workers.py`、`test_knowledge_tracking_v2.py`、`test_pdf_classification.py`、`test_pdf_reparse_upgrade.py` 和 `test_sqlite_vec_adapter.py`。测试专用组件没有加入产品运行时。

## 可用于简历的项目证据

**AI Agent 工程**

- 基于 FastAPI、WebSocket 和 React 开发高中数学辅导工作台，实现题图转写、可编辑数学公式、立体投影与导数符号表联动。[演示](assets/highschool/workbench.mp4)
- 实现逐行订正与帮助回执跟踪，为[24 个题族的 120 道练习](../HIGHSCHOOL_BANK.md)提供精确中间量和最终数值核验，区分独立首答、受助订正与延迟复测。[复核命令](../../benchmarks/highschool/README.md)

**AI Infra 工程**

- 建立函数级与 WebSocket 双层离线回归，在 [42 道已见高中题](highschool/offline.json)上将范围或解析提示触发量从 31 道降至 0 道，保留独立判分边界。[复跑命令](../../benchmarks/highschool/README.md)
- 实现本机多系统配对评测，记录提示与代码指纹、教师及模拟学生用量、失败会话和题组重采样区间，支持中断续跑。[实测记录](highschool/qwen-solution/summary.json) · [重跑协议](../../benchmarks/highschool/COMPARE.md)
