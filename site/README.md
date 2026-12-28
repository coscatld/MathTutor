# MathTutor 官网与 Docs

独立静态站点，部署目标：https://coscatld.github.io/MathTutor/

与 `web/` 教学应用隔离：本目录有自己的 `package.json`、依赖和构建产物。访问官网不需要 Python 或 API Key。

知识探索的中英文使用说明位于 `content/docs/user/knowledge-exploration*.mdx`。中英文数学实验室位于 `/zh/demo/` 和 `/en/demo/`。可用 `#calculus` 拖动切线、`#solid` 旋转图形并显示正投影、`#equation` 切换三道一次方程。题目固定，浏览器本地计算，不保存学习记录。v1.0.0 源码和 desktop-20261125 历史安装包分别标注。首页图表在导出时读取仓库中的 `docs/eval/v4/test_scores.json`，需从完整仓库构建。

```bash
npm ci
npm run typecheck
node --test scripts/practice.test.mjs
npm run dev      # http://127.0.0.1:3000/MathTutor/zh/
npm run build    # 输出 site/out/
npm run verify:export
```

配置说明见 [DEPLOYMENT.md](DEPLOYMENT.md)。当前发布地址：https://coscatld.github.io/MathTutor/

可选浏览器验收需要 Python Playwright 和本机 Chrome。构建后在 `site/` 执行 `python scripts/demo-smoke.py`。脚本只在回环地址临时提供导出文件，逐项检查中英文、三种屏宽、减少动态效果、波形调节、分科图表、拖动、点选、逐行订正与草稿保留。

更新桌面安装包时，用[对应标签的 Release 元数据](https://api.github.com/repos/coscatld/MathTutor/releases/tags/desktop-20261125) 核对版本、文件名、平台、字节和 SHA-256，再和该版本的 `SHA256SUMS.txt` 交叉核对。同步修改 `lib/releases.ts` 后重跑 `npm run verify:export`。候选包测量结果单独记录。
