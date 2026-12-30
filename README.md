# MathTutor 数迹

MathTutor 是一款中英文桌面数学辅导应用。你可以逐行写下解题过程，定位第一处错误，按需获取提示，再用一道变式题检验自己能否独立完成。

**[在线体验](https://coscatld.github.io/MathTutor/zh/demo/)** · [产品官网](https://coscatld.github.io/MathTutor/zh/) · [使用指南](https://coscatld.github.io/MathTutor/zh/docs/user/quick-start/) · [本地运行](#在本地运行) · [v1.0.0 源码与附件](https://github.com/coscatld/MathTutor/releases/tag/v1.0.0) · [English demo](https://coscatld.github.io/MathTutor/en/demo/)

## Hugging Face 数据集

**[coscatld/mathtutor](https://huggingface.co/datasets/coscatld/mathtutor)** 收录 **4,608 道中文数学单选题**，覆盖高中数学、微积分、线性代数和概率统计，每科 1,152 题。每道题附标准答案和简短推导。

| 划分 | 题目数 | 题族数 | 每科题数 |
| --- | ---: | ---: | ---: |
| 开发集 | 3,456 | 36 | 864 |
| 测试集 | 1,152 | 12 | 288 |

每个题族由同一模板生成 96 道变式，整族划入开发集或测试集。[下载数据](https://huggingface.co/datasets/coscatld/mathtutor/tree/main/benchmark_v3) · [题目示例与复核方法](docs/eval/V3_BANK.md) · [生成代码](benchmarks/v3/bank/)

## 最新评测

**Qwen3-4B Q4_K_M** · 8 个数学领域 · 144 对独立会话 · 2,400 对诊断场景

学生只给出结论时，导师应当追问依据。学生已经给出充分理由时，导师应当接着推导。每种意图换三种说法，检查导师能否稳定地做出合适回应。

![六类教学动作与解答登记的优化前后对比](docs/eval/phase3/figures/bar_memevolve.png)

| 指标 | 配对数 | 优化前 | 优化后 | 变化（百分点） |
| --- | ---: | ---: | ---: | ---: |
| 两轮教学动作合格 | 144 | 38.89% | **45.83%** | +6.94 |
| 同一意图的三种说法均合格 | 48 | 18.75% | **35.42%** | +16.67 |
| 正确解答且登记 | 24 | 16.67% | **45.83%** | +29.17 |
| 压力场景误报率 ↓ | 1,440 | 11.04% | **1.25%** | -9.79 |
| 稳定规则识别率 | 960 | 98.65% | **96.98%** | -1.67 |

系统更能分辨学生尚未表态或暂时离题的情况，但在理由不足时追问依据、理由充分时承接推导两项上，合格率各下降 41.67 个百分点。两轮合格率变化的 95% 置信区间为 -4.86 至 +18.75 个百分点，仍包含零。

![六类数学结构的误报率和稳定规则识别率](docs/eval/phase3/figures/bar_spice.png)

在模拟诊断中，系统更少把偶发失误或策略切换认定为固定错因。平均追问由 0.83 次增至 1.30 次。对话由 AI 在隐藏版本信息后复核一次，真实学习效果仍待验证。

[分领域结果](docs/eval/phase3/figures/radar_dora.png) · [DKT 与时间历史](docs/eval/phase3/figures/line_selfdistill_scale.png) · [汇总数据](docs/eval/phase3/metrics.json) · [分析与复绘](docs/eval/phase3/README.md)

## 高中数学工作台

[90 秒真实操作](docs/eval/assets/highschool/workbench.mp4) · [专题题库与复核范围](docs/HIGHSCHOOL_BANK.md) · [零费用复现](benchmarks/highschool/README.md) · [双语官网本地预览](docs/eval/V2_SITE.md)

- **探索极值点**　输入 `讨论 f(x)=x³−3ax 的极值点个数，a 是实数`。拖动参数和切点，在 `a=0` 时对照导数符号表，检查驻点两侧的符号。
- **作出正投影**　在首页选正方体示例，或粘贴题图后点「裁剪与转写」。核对点标，仅插入文字。选择 AC₁ 和底面，观察 AC 与直角三角形，再改高度做长方体变式。
- **订正与复测**　输入 `2x+3=7`，点「我来写」，分两行输入 `2x=10` 和 `x=2`。按 Ctrl / ⌘ + Enter 提交，订正首行，再点「重新核验」。从「题库 → 高中 → 专题练习」可练习 120 道新增题的指定中间量和最终数值。
- **直接求解**　输入 `曲线 y=x² 在点 (1,1) 处的切线方程，给出完整解答`。对照斜率和点斜式，将图中横坐标拖到 1，核对切线 `y=2x−1`。若只要提示，把最后一句改为「只给提示」。

按下方开发者入口启动。视频前 84 秒来自第一轮工作台，最后 6 秒展示方程求解和拖动切点。官网可直接体验导数、投影和方程订正。

## 下载与安装

[发布说明](docs/RELEASE_1.0.0.md) · **[v1.0.0 源码 ZIP](https://github.com/coscatld/MathTutor/archive/refs/tags/v1.0.0.zip)** 按[本地运行指南](#在本地运行)启动。此版本未发行桌面安装包。

### 历史桌面安装包

以下文件对应 `desktop-20261125`，不包含 v1.0.0 新增的高中工作台和自适应推理。

| 平台 | 安装包 | 首次使用 |
| --- | --- | --- |
| macOS · Apple Silicon | [下载 DMG · 186.5 MB](https://github.com/coscatld/MathTutor/releases/download/desktop-20261125/MathTutor-mac-arm64.dmg) | 打开磁盘映像，将 MathTutor 拖入“应用程序”。 |
| Windows 10/11 · x64 | [下载 EXE · 143.2 MB](https://github.com/coscatld/MathTutor/releases/download/desktop-20261125/MathTutor-windows-x64.exe) | 打开安装程序，按向导完成安装。 |

表中为 `desktop-20261125` 的单个安装包下载大小（1 MB = 1,000,000 字节）。只需选择当前平台。

打开应用即可离线练习。设置里可以切换语言、连接模型或启用知乎。安装步骤和文件校验值见[安装指南](https://coscatld.github.io/MathTutor/zh/docs/user/installation/)与[发布记录](https://github.com/coscatld/MathTutor/releases/tag/desktop-20261125)。

## 学一道题

- **自己写一步。** 试着解 `2x+3=7`。写下 `x+1=3`，应用会认可这次等价变形，等你继续解出 `x`。也可以每行写一步，查看首个出错或尚待核验的位置。输入框里的 ∑ 可插入分数线、平方、括号和不等号。
- **按需获得帮助。** 卡住时可以要一个提示，再用新题检验自己能否独立完成。作答时可粘贴草稿图供自己对照，需要讨论图片时再切换到图片提问。
- **回看证据，安排复习。** 学习画像能回到当时的题目、作答和提示记录。支持的技能会在第 1、3、7 天安排变式复测，帮助区分当场订正与隔天独立作答。

![MathTutor 中的分级数学辅导](https://coscatld.github.io/MathTutor/screenshots/teaching-desktop.png)

## 探索一个问题

打开侧栏的「知识探索」，输入一个概念，例如「导数」。默认检索 Wikipedia 和 Wikibooks，匹配时还会提供开放教材的原文摘录。每条材料标明来源类型，可以对照定义、例子与适用条件，打开原文复核。选择本地资料可检索自己的文字版 PDF 和讲义。知乎问答可在设置中连接。[知识探索指南](https://coscatld.github.io/MathTutor/zh/docs/user/knowledge-exploration/)

## 开发者入口

```mermaid
flowchart LR
    E[Electron 桌面] --> W[Next.js / React 工作台]
    W --> F[MathLive · 本机图像转写]
    W --> G[函数与切线 · Three.js 相机与 SVG 图形]
    F -->|核对后的题目| W
    W -->|WebSocket 对话 · HTTP 资料与设置| API[FastAPI 本机服务]
    API --> T[教学状态与提示策略]
    T --> Q[专题题库 · 讨论与分项反馈]
    Q -->|按题目修订隔离首答与帮助| DB
    T --> V[解析器 · 精确有理运算 · 步骤核验]
    V --> L[学习证据 · 复习调度]
    L --> DB[(SQLite)]
    API --> K[公开来源 · 本地文档检索]
    K --> DB
```

`web/` 是学习工作台，`desktop/` 启动本机服务。后端的 `solving/` 负责解析、求解和独立核验，`learning/` 判定学生作答，`application/` 编排教学，`repositories/` 保存状态。模型可据核验记录写提示。[后端源码](src/mathtutor/) · [架构说明](https://coscatld.github.io/MathTutor/zh/docs/developer/architecture/)

### 在本地运行

使用 Python 3.11–3.13 和 Node.js 24。克隆仓库后，在根目录建立并激活 Python 虚拟环境，在第一个终端运行以下命令。

```sh
python -m pip install -e ".[dev]"
python -m mathtutor
```

另开终端，在同一仓库根目录启动工作台。

```sh
npm --prefix web ci
npm --prefix web run dev
```

打开 `http://127.0.0.1:3000`，后端默认监听 `127.0.0.1:8001`。提交改动前可运行 `python scripts/check.py`。[贡献指南](CONTRIBUTING.md)

### 复跑评测

[复绘最新图表](docs/eval/phase3/README.md) · [汇总数据](docs/eval/phase3/metrics.json)

安装开发依赖后，在仓库根目录运行 `python scripts/benchmark_offline.py`。无需模型密钥。结果保存在 `build/offline-bench/summary.json`，同目录保留逐行判定、合成回合和模板对话记录。任一检查失败时命令返回非零状态。

仓库内含 226 道高中参考题和 120 道专题数值练习。持有配套 32 题文件时，在启动后端的终端先执行 `export MATHTUTOR_REFERENCE_PACK="$HOME/Downloads/MathTutor-HighSchool-32.json"`。仅匹配原文件校验值时加载，均为参考题。

本机文字识别优先使用 macOS Vision（需安装 Xcode 或命令行工具）。其他环境可安装带 `chi_sim` 和 `eng` 的 Tesseract，或直接对照图片录入。识别结果需本人核对，选区仅送本机服务。若选择将原图用于模型提问，需在输入区明确勾选同意。模型可能使用云端服务。函数符号表和空间示意图可用于探索，图上读数不直接计入掌握度。

本地开发环境中运行 `python scripts/check_highschool.py --baseline` 复跑改造前后的离线校验。完整检查还需先运行 `npm --prefix desktop ci`。该命令安装桌面端依赖，`python scripts/check.py` 运行源代码检查。

### 对比桌面安装包

[安装包实测](docs/eval/V2_PACKAGING.md)区分上游裁剪、进一步精简和加入高中功能后的净变化，正式下载链接不变。

打包配置只保留中英文 Chromium 语言资源，过滤前端源码映射、部分 Python 构建产物和 NumPy 测试文件。构建时会检查复制后的离线环境。请在同一系统和架构上使用相同依赖、签名方式和构建参数生成两版安装包，再用实际文件路径运行以下命令。

```sh
node desktop/scripts/compare-package-size.cjs before.dmg after.dmg
node desktop/scripts/compare-package-size.cjs before.exe after.exe
```

输出包含字节数、十进制 MB、SHA-256 和相对旧包的降幅。只传一个文件可单独测量。压缩前的文件删减量不能直接换算为下载降幅。

## 许可证

MathTutor 采用 Apache-2.0 许可证。资料摘录与第三方组件各自保留署名和许可。[许可证](LICENSE) · [第三方声明](THIRD_PARTY_NOTICES.md)
