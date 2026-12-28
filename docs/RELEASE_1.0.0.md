# 数迹 MathTutor v1.0.0

2026 年 12 月 28 日 · [体验数学实验室](https://coscatld.github.io/MathTutor/zh/demo/) · [交互评测图](https://coscatld.github.io/MathTutor/zh/#benchmark) · [English](https://coscatld.github.io/MathTutor/en/)

现在可以直接在官网订正一道方程、拖动切线、旋转长方体，或调节首页的正弦波。例题在浏览器里运行，无需登录或连接模型。

## 从一步推导开始

解 `2x + 3 = 7` 时，最后写出 `x = 2` 可以通过代回检查。如果上一行写成 `2x = 10`，仍要从这一行订正。数迹会指出哪一步改变了原方程的解。桌面工作台还支持编辑公式、对照题图确认本地转写，以及在高中数学的 120 道专题练习中核验指定中间量和最终数值。

## 四选一问题何时开启思考

先由精确数学工具尝试确定唯一选项。工具无法确定时，根据题干估算开启思考的正确率增益。预测值达到 **0.21** 时开启思考，其余情况快答。策略来自 3,456 道开发题的六折题族隔离校准，测试前冻结。应用中的模型路径需要支持对应思考控制的服务。

在自建 MathTutor Bench 的 1,152 道留出题上，三组分别独立作答。模型为 Qwen3-4B Q4_K_M，硬件为 RTX 4060 Laptop GPU。

| 方式 | 答对 | 正确率 | 平均输出 token | 平均延迟 |
| --- | ---: | ---: | ---: | ---: |
| 原生快答 | 554 | 48.09% | 72.03 | 2.12 秒 |
| 原生全量思考 | 926 | 80.38% | 863.54 | 25.61 秒 |
| MathTutor 自适应 | 886 | 76.91% | 480.03 | 15.60 秒 |

自适应比全量思考平均少输出 **44.41%** 的 token，平均延迟降低 **39.08%**，少答对 **40 题**。正确率差的配对 95% 置信区间为 −14.50 至 +3.30 个百分点，无法据此判定两种方式等效。线性方程组是最明显的短板。50% 的输出预算仅用于开发集。以上结果衡量单选作答，学生的学习效果需另行验证。

[分析报告](https://github.com/coscatld/MathTutor/blob/v1.0.0/docs/eval/V4.md) · [脱敏证据](https://github.com/coscatld/MathTutor/tree/v1.0.0/docs/eval/v4) · [CUDA 与 MLX 复现说明](https://github.com/coscatld/MathTutor/tree/v1.0.0/benchmarks/v4)

## 获取与复核

- **[下载 v1.0.0 源码](https://github.com/coscatld/MathTutor/archive/refs/tags/v1.0.0.zip)**，按[环境指南](https://coscatld.github.io/MathTutor/zh/docs/developer/development-setup/)启动。沿用已有数据前请先创建和验证备份。
- 在安装开发依赖的仓库根目录执行 `python -m benchmarks.v4.evidence verify` 和 `python -m benchmarks.v4.report --check`，无需模型密钥即可复核记录与分数。
- 此版本发布源码和评测材料，未附带模型权重或新版安装包。[旧版 Windows 和 macOS 安装包](https://github.com/coscatld/MathTutor/releases/tag/desktop-20261125)仍对应 `desktop-20261125`，不包含本次新增功能。

**English** · This source release includes interactive high school math, adaptive routing for four-choice questions and a bilingual website. On 1,152 held-out MathTutor questions, adaptive routing used 44.41% fewer output tokens than full thinking, with accuracy of 76.91% versus 80.38%. [Run from source](https://coscatld.github.io/MathTutor/en/docs/developer/development-setup/). Desktop installers remain on their earlier release.
