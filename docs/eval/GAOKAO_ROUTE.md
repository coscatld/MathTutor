# 高考数学题干的离线路由诊断

从新会话输入原始题干时，哪些问题进入数学路径，哪些会触发核验边界提示？此项只调用意图识别、边界判断及有限题型回执函数，不经过完整对话，也不生成答案。不能据此推出产品最终拒答率、答题准确率或教学效果。

## 数据与复跑

使用 [OpenLMLab/GAOKAO-Bench 的固定版本](https://github.com/OpenLMLab/GAOKAO-Bench/tree/6dbb24f8d8439041e5431c4c184a582182a6ce9c/Data) 中 2010–2022 数学 I、II 的选择、填空和解答题共六个文件。原题干保留题号、LaTeX 及图像引用，不另附图片。复跑时从 MathTutor 根目录执行，数据保存在仓库外。

```sh
python -m pip install -e ".[dev]"
git clone https://github.com/OpenLMLab/GAOKAO-Bench.git ../GAOKAO-Bench
git -C ../GAOKAO-Bench checkout --detach 6dbb24f8d8439041e5431c4c184a582182a6ce9c
python scripts/benchmark_gaokao_route.py ../GAOKAO-Bench
```

[脚本](../../scripts/benchmark_gaokao_route.py) 对六组题号、年份、题干分别校验 SHA-256。输出 `build/gaokao-route.json`，含数据版本、各卷汇总、逐题 ID、意图和边界分支。出现异常会保留该行并返回非零状态。实验不需要模型密钥，报告不包含原题和答案。

## 历史观察结果

后续开发版的三方配对复测见 [V2 评测卡](V2.md) 与[逐条分流](v2/routes.jsonl)。

[648c2ff](https://github.com/coscatld/MathTutor/tree/648c2ff7485daf7dead28cecf21af71e2c9d8710) 的应用代码得到以下结果。每组互相独立展示，行与行之间有重叠。

| 样本 | 总数 | 数学路径 | 其中范围提示 | 其中解析提示 | 普通对话 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原始题干 | 844 | 815 | 518 | 297 | 29 |
| 去空白后完全去重 | 816 | 787 | 495 | 292 | 29 |
| 导数关键词命中 | 101 | 100 | 65 | 35 | 1 |
| 导数关键词命中且去重 | 100 | 99 | 64 | 35 | 1 |

去重键仅删除空白，路由接收原文。关键词匹配导数、切线、单调、极值及部分导数记号，候选包含非导数题，尚未人工筛选。部分题干需要图片，边界提示可能合理。不能通过一律放行或把所有输入都改判数学题提高本项表现。

建议优先回归 2018 数学 II 填空题 index 53 的对数函数切线、2021 数学 I 填空题 index 70 的分式函数切线、2022 数学 I 填空题 index 80 的正方体共面概率。比较版本时按文件和 index 对齐，人工复核路由变化、必要澄清与实际首轮帮助，另用普通聊天负例检查误触发。
