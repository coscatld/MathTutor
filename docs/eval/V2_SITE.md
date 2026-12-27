# 双语官网开发版验收

本轮修改覆盖首页、产品功能、下载页、数学实验室和开发者评测说明。本地构建导出成功。未部署正式 Pages，未替换 Release 文件。

## 三条交互路径

| 位置 | 操作 | 观察结果 |
| --- | --- | --- |
| `/zh/demo/#calculus` | 点击图形移动切线，拖动 a 穿过零 | 函数、导函数和切线同步变化。负参数没有驻点，零参数在原点有驻点但不变号，正参数有两个极值点 |
| `/zh/demo/#solid` | 点选 AC₁ 和底面，拖动旋转，再把高度从 2 改为 3 | 旋转保持正弦值 1/√3，变高后更新为 3/√17。窄屏可用同名按钮 |
| `/zh/demo/#equation` | 在第一题分行提交 2x=10、x=2，再订正首行并切换例题标签 | 标明首错与末行单独成立，订正后显示订正通过，切回时保留草稿 |

将 zh 换成 en 可体验英文版。网页仅提供固定例题，计算在浏览器中完成。练习状态限当前页面，不调用模型，不写入学习档案。开发者说明分别呈现 844 条原始高考题干和 100 道去重关键词候选的路由结果。

## 验收范围

在 macOS、Node 24.24.0、Chrome 159.0.8154.108 环境验证。使用 Python Playwright 与本机 Chrome 访问本地静态导出目录。在中英文的 1366、375、320 像素宽度下，分别检查切线和参数、投影和变高、方程订正、功能入口、下载详情和开发者说明。6 组浏览器测试通过。未用真人测量交互效率。

从仓库根目录运行以下命令。最后一项需要额外安装 Python Playwright 和 Chrome。

```sh
npm --prefix site ci
npm --prefix site run typecheck
node --test site/scripts/practice.test.mjs
npm --prefix site run build
npm --prefix site run verify:export
python site/scripts/demo-smoke.py
```

数学测试 6 项通过，导出验证扫描 326 份文本文件。构建有 Fumadocs 搜索高亮伪元素的 CSS 警告，Node 提示重新解析 TypeScript 模块。上述警告没有阻止构建或检查。

## 已发布下载项

核对了 [GitHub Release](https://github.com/coscatld/MathTutor/releases/tag/desktop-20261125) 和 [SHA256SUMS.txt](https://github.com/coscatld/MathTutor/releases/download/desktop-20261125/SHA256SUMS.txt)。两份摘要与 GitHub API 元数据一致。浏览器复核两个语言页面的下载目标、字节数和校验值。这里没有重新下载和散列完整安装包。

| 平台 | 文件 | 字节 | SHA-256 |
| --- | --- | ---: | --- |
| macOS arm64 | MathTutor-mac-arm64.dmg | 186,497,194 | `7dd9220defe18f059a2e22cdcb536293ce3bb7a2e3a6024ecf11a4796ac8d726` |
| Windows x64 | MathTutor-windows-x64.exe | 143,189,532 | `b54bf0b7e32f5d757c36fb0f5bb2a8a97df6415800d6962a35b046722ca9475e` |
