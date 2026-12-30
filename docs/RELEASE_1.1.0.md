# 数迹 MathTutor v1.1.0

[桌面下载](https://coscatld.github.io/MathTutor/zh/download/) · [在线体验](https://coscatld.github.io/MathTutor/zh/demo/) · [最新评测](https://coscatld.github.io/MathTutor/zh/#benchmark) · [English](https://coscatld.github.io/MathTutor/en/download/)

## 下载与安装

| 系统 | 安装包 | 说明 |
| --- | --- | --- |
| Windows 10/11 · x64 | [下载 EXE](https://github.com/coscatld/MathTutor/releases/download/v1.1.0/MathTutor-1.1.0-win-x64.exe) | NSIS 安装程序，未签名 |
| macOS · Apple Silicon | [下载 DMG](https://github.com/coscatld/MathTutor/releases/download/v1.1.0/MathTutor-1.1.0-mac-arm64.dmg) | 应用使用本地 ad-hoc 签名，未经 Apple 公证，Gatekeeper 默认拒绝打开 |

安装前请核对 [SHA-256](https://github.com/coscatld/MathTutor/releases/download/v1.1.0/SHA256SUMS.txt)。本次 Mac 启动验证在测试机单独信任该应用后通过。若设备要求受信任的发行者，请使用在线体验。升级前请在应用里创建并验证备份，再退出应用。详见[安装与升级指南](https://coscatld.github.io/MathTutor/zh/docs/user/installation/)。安装包不含 Qwen 模型权重。离线练习可直接使用，模型对话需要另行配置。

### 安装包实测

Windows 通过启动、数据迁移和 4 项故障处理检查。首次界面验收遇到页面刷新和未清理的测试草稿。调整测试步骤后，按 SHA-256 核对并复测同一个 EXE。35 个用例中有 17 项自动通过、18 项需独立复核、0 项自动失败。待复核项包括解题步骤、提示质量、证据记录和恢复提示。

macOS 应用和只读 DMG 分别通过 17/17 项启动检查。复制到可写目录并启动后，应用的本地签名仍然有效。

[核验摘要](https://github.com/coscatld/MathTutor/releases/download/v1.1.0/release-verification.json) · [Windows 复验](https://github.com/coscatld/MathTutor/actions/runs/52790634241) · [macOS 验证](https://github.com/coscatld/MathTutor/actions/runs/52782070403)

## 辅导与复习

- **说出判断，也说说理由。** 在数学讨论中，系统会区分只给结论、给出理由和暂时拿不准等情况。可以要求提示、完整解答，或保留原题稍后继续。
- **单独记录学习证据。** 收到完整解答后，相关讨论可以留下已看过解答的记录。辅导回复本身不计为独立掌握。部分路径仍会漏记，建议通过新题复测。
- **根据时间安排练习。** 对支持的技能，系统结合 DKT、历史独立作答和时间间隔调整练习难度。主动诊断采用更严格的错误归因条件，仍在离线验证，日常选题不使用这项诊断。
- **在官网看实测表现。** 中英文首页的图表可切换对话引导、证据登记与主动诊断。点选指标可查看样本量和差值区间。

## 最新评测

两版使用相同的 Qwen3-4B Q4_K_M 和采样配置。对话覆盖八个领域的 24 个新题族，每版分别运行 144 个独立会话。

| 指标 | 优化前 | 优化后 |
| --- | ---: | ---: |
| 两轮教学动作合格 | 56/144（38.89%） | 66/144（45.83%） |
| 同一意图的三种表述均合格 | 9/48（18.75%） | 17/48（35.42%） |
| 请求解答后正确回答且登记 | 4/24（16.67%） | 11/24（45.83%） |
| 压力场景误报率 ↓ | 159/1,440（11.04%） | 18/1,440（1.25%） |
| 稳定规则识别率 | 947/960（98.65%） | 931/960（96.98%） |

两轮合格率相差 +6.94 个百分点，配对 95% 置信区间为 −4.86 至 +18.75。学生暂不表态或离题时改善最多，追问不充分理由、承接充分理由两项合格率各下降 41.67 个百分点。模拟诊断平均追问由 0.83 次增至 1.30 次。对话由 AI 在隐藏版本后复核一次。这些结果无法确定真实学生的学习增益。

[分析报告、数据与图表](https://github.com/coscatld/MathTutor/tree/v1.1.0/docs/eval/phase3) · [Hugging Face](https://huggingface.co/datasets/coscatld/mathtutor) · [构建源码](https://github.com/coscatld/MathTutor/commit/c59f67e83acdc596a09b2216d50cb36678b6b8e1)

## English

This version tracks help and answer exposure separately from independent attempts and uses DKT with practice history to adapt difficulty for supported skills. Results improved for hesitation and digressions but declined when learners gave reasons. The overall change in two-turn success remains uncertain. See the [interactive evaluation](https://coscatld.github.io/MathTutor/en/#benchmark).

The Windows x64 EXE is unsigned. The Apple Silicon app is ad-hoc signed and has no Apple notarization. Gatekeeper rejected the application under its default policy. The launch test passed after explicit trust on the test computer. Check the SHA-256 sums and verify a backup before upgrading. Windows UI checks recorded 17 automatic passes and 18 cases pending independent review. The installers contain no Qwen weights. See the [installation guide](https://coscatld.github.io/MathTutor/en/docs/user/installation/).
