# V2 桌面安装包实测

[历史 Release 及 SHA-256 核对](V2_SITE.md)中，macOS arm64 为 186,497,194 B，Windows x64 为 143,189,532 B。以下差值只用同机重建的同平台包。每位用户下载其中一个平台的安装包。所有测量均未发布。

## macOS arm64

在同一台 24 GiB Mac、macOS 26.6.2（25G83）上运行。Node 24.24.0、npm 10.9.7、Electron 43.4.1、electron-builder 26.15.3、Next 16.4.6。各组共用同一份已复制并通过异地重定位检查的 CPython 3.11.17 arm64。各组通过 git archive 抽取各自的提交，使用独立构建目录，按锁文件复用本机依赖。每组重新生成一个 DMG。四组分发包中的 app.asar 与 Python 可执行文件分别按 SHA-256 核对一致。全部使用 ad-hoc 一致性签名，均未公证。正式发布仍要求开发者身份及相应签名、公证。

- **P0** 用 `648c2ff` 保留旧版打包规则。原版已有部分裁剪。
- **P1** 用 `12a79eb`。核对 P0→P1 后，Python 产品源码、Electron 入口、运行时、前后端依赖锁文件均相同，Web 差异限于上传接口生成的类型和 OpenAPI 注释。P0、P1、P1R 共用同一份 Next 生产输出，排除重新编译的波动。
- **P1R** 继续用同一产品，叠加 `e4d3367` 的 V2 提取及过滤规则。单独测这一步，防止把新增功能与打包调整混为一谈。
- **P2** 用 `cdb65cf` 的产品和依赖。对照 `f471f92` 的 git diff，只有两个 Python 模块改变，故沿用同一份新前端构建。P2 与 P1R 的打包配置哈希一致。后续 `36587cb` 仅调整桌面验收脚本，未更改随包交付的应用文件。

### 下载量与安装体积

| 组别 | DMG（B） | MB | 应用逻辑字节 | 普通文件数 | du（KiB） | 打包（s） |
|---|---:|---:|---:|---:|---:|---:|
| [P0](v2-packaging/P0.json) | 186,501,869 | 186.501869 | 490,661,979 | 7,044 | 496,392 | 60.03 |
| [P1](v2-packaging/P1.json) | 158,663,897 | 158.663897 | 437,303,124 | 6,301 | 453,236 | 111.62 |
| [P1R](v2-packaging/P1R.json) | 153,744,974 | 153.744974 | 421,328,066 | 5,652 | 427,752 | 191.14 |
| [P2](v2-packaging/P2.json) | 154,148,970 | 154.148970 | 422,576,738 | 5,675 | 436,688 | 312.89 |

[对照结果](v2-packaging/comparisons.json)按（旧包字节 − 新包字节）÷ 旧包字节计算，1 MB = 1,000,000 B。每行详情中附完整安装包 SHA-256、打包配置哈希、分组最大文件及原始测量值。应用逻辑字节不跟随符号链接，硬链接按设备和 inode 去重。du -ks 的分配量受 APFS 影响。P1R 只统计已签名的解包目录，其他组从只读 DMG 用 ditto 复制到独立测试目录下的 Applications。打包时长为 npm 打包全程，包含组装、签名、压缩、块图及只读镜像签名检查，未单独计纯压缩时长。测量时还在并行构建和运行本地模型，曾观测到约 9.6 GiB 的交换空间占用，单次构建耗时不可用于推断压缩算法速度。

P0→P1 减少 27,837,972 B（14.9264%）。P0→P2 减少 32,352,899 B（17.3472%）。P1→P1R 减少 4,918,923 B（3.1002%）。P1R→P2 增加 403,996 B（0.2628%）。

### 逻辑大小分组

| 资源（B） | P0 | P1 | P1R | P2 |
|---|---:|---:|---:|---:|
| Electron 核心 | 238,744,559 | 238,665,309 | 238,665,309 | 238,665,309 |
| Electron 本地化 | 48,655,444 | 2,251,699 | 2,251,699 | 2,251,699 |
| Next 静态代码 | 2,248,259 | 2,248,259 | 2,248,259 | 3,325,412 |
| Next 服务端及依赖 | 30,426,366 | 30,425,306 | 21,113,449 | 21,170,082 |
| Python 运行时 | 82,609,698 | 75,932,130 | 69,492,151 | 69,492,151 |
| 原生扩展 | 79,673,568 | 79,673,568 | 79,673,568 | 79,673,568 |
| 产品 Python | 3,159,819 | 3,159,819 | 3,159,819 | 3,218,844 |
| 题库与模型 | 1,474,889 | 1,474,889 | 1,474,889 | 1,521,437 |
| 媒体及字体 | 1,215,585 | 1,215,585 | 1,215,585 | 1,215,585 |
| 其他 | 2,453,792 | 2,256,560 | 2,033,338 | 2,042,651 |

- P0→P1 最大变化是 Electron 本地化文件。保留中英文，另移除构建测试等。核对实包发现 P0 有 20 个 source map，P1 以后为零。
- P1→P1R 中，Next 依赖减少 9,311,857 B。构建时先加载 trace 中目标平台的原生 Sharp 插件，进行 PNG 编解码，成功才省去冗余的 WASM 回退。失败时保留回退。独立用包内 Electron 复测原生插件。Python 运行时减少 6,439,979 B，来自 pip 工具及模块、开发头文件和遗留命令入口。保留运行时标准库、dist-info、原生扩展、现有练习与学生模型。包中仍有四个 NumPy / Tcl 静态库，未泛删所有 .a。许可证和第三方声明对照源码逐字节核对。
- [新功能资源归因](v2-packaging/attribution.json)按客户端 JS 文件中可辨识的标记统计。MathLive 主块 817,497 B，另有 1,810 B 的接入代码块，含 OrthographicCamera 的两个块合计 153,515 B，包含共享代码。MathLive 的 20 份字体和已有资源按 SHA-256 重合。对比 P1R，Next 静态内容总计增加 1,077,153 B。按需加载只改变运行时请求时机，这些字节仍计入安装包。
- 本机 OCR 适配器 3,313 B，另有混在业务代码中的交互和 API 逻辑。未打包模型权重，也没有首次隐式下载或模型缓存。macOS 优先使用已有 Swift 工具链及 Vision，其他情形可使用预装的 Tesseract 和中英文语言包。缺前置条件时可按原图手工录入。

### 启动、交互与离线边界

| 组别 | 后端首次 / p50 / p95 | 前端首次 / p50 / p95 | WS 可作答首次 / p50 / p95 |
|---|---:|---:|---:|
| P0 | 5329 / 6703 / 7792 | 5377 / 6765 / 7884 | 10909 / 15981 / 19749 |
| P1 | 3756 / 3756 / 4402 | 3786 / 3786 / 4442 | 22940 / 8624 / 22940 |
| P2 | 7077 / 7077 / 7109 | 7148 / 7137 / 7148 | 16590 / 13731 / 16590 |

单位为毫秒。P0、P1、P2 各 3 个新进程、独立空用户目录。每格第一个数为第一次测量，p95 按最近秩取三次中的最大值。未重启系统或清空 OS 缓存。后端和前端就绪采用产品报告。可作答时间从进程创建到第一次捕获题目 WebSocket 回包 awaiting_attempt，包含此前的自动化步骤，不能用作屏幕首帧或现场学生点击延迟。三次样本且系统负载不恒定，不能断言速度提升。

| 组别 | 包内契约 | 只读镜像直接启动 | 安装副本完整步骤 | 真实 GUI |
|---|---|---|---|---|
| P0 | 68/68 | 17/17 | 3 × 17/17 | A01 needs_review、L01 passed |
| P1 | 68/68 | 17/17 | 3 × 17/17 | A01 needs_review、L01 passed |
| P2 | 68/68 | 17/17 | 3 × 17/17 | A01 needs_review、L01 passed |

- 安装副本完整步骤包括本地 HTTP、WebSocket、输入 2x+3=7、答错重试后答对、关联练习、备份和校验恢复、重启及解题记录持久化。此探针使用回环模拟提供方，未调用收费模型。真实 GUI 使用未配置模型的模板路径，L01 覆盖中英文切换及 1280/960 宽度。A01 真实输入 3/4+1/8，返回 7/8。未配置模型时模板只列出 7/8=7/8，缺少通分步骤。保留自动化报告的 needs_review 判定，数值匹配不代表推导充分。
- 另用包内 Python 创建临时 024 旧库并升级至 028，核对哨兵值、升级前备份、完整性检查。以临时数据验证 SQLCipher 4.19 加密写入及重新打开，pypdf 单页生成及读取。这些检查未使用用户旧库。
- P0 只读镜像首次使用常规 PATH，在系统钥匙串的备份步骤超时。后续完整烟测将 PATH 限制至空目录，模拟找不到宿主工具，避免向用户登录钥匙串写入测试凭据。未验收系统钥匙串。P1 首次从只读挂载直接启动长时间没有输出，终止该测试进程后重挂，模型负载下出现本地后端 60 秒未就绪。P1 卸载镜像后再次挂载复测通过。P2 从只读卷挂载到直接冒烟结束约 183 秒，大部分时间花在系统装载阶段，后台模型释放后才完成。表中列最终结果，先前失败保留在分组 JSON。未更改主机网络设置，没有验证物理断网、重连再断网或完整的真实学生使用流程。
- 所有 DMG 经 hdiutil 验证和只读挂载签名检查，ad-hoc 构建 Gatekeeper 判定为 FAIL。不能作为正式可分发包。

## Windows x64

[PR #7 的 Checks](https://github.com/coscatld/MathTutor/pull/7/checks) 中，选择对应提交的 **Native installer measurements**。在 Windows 原生作业完成后，查看该次运行的 `measurements-windows-latest` 归档。测试使用同一台 Windows x64 runner、Node 24、固定 SHA-256 的 Python 3.12.10 x64 嵌入式解释器，以无签名 NSIS 包进行对照。CI 中 P1R 从 P0 提取同一产品并应用候选版的打包规则。每个 P2 的源提交以该次运行的构建记录为准。

| 预期证据 | 检查内容 |
|---|---|
| `P0`、`P1`、`P1R`、`P2` 的 `*-build.json` 和 `*-download.json` | 构建提交、配置及锁文件哈希、构建时长、EXE 字节数、十进制 MB、SHA-256 |
| 各组的 `*-inventory.json` 和 `*-timings.json` | 解包目录大小、分项及最大文件，3 次独立用户目录的完整冒烟及就绪时间 |
| `P0-P1.json`、`P0-P1R.json`、`P0-P2.json` | 同一次 Windows 构建的安装包下载量变化 |
| `P2-installed.json` | 中文路径 NSIS 安装、真实 GUI 首启与重启、异常库恢复及拒绝不兼容数据库、卸载检查 |

### 首轮有异常的构建

[中间提交 e32bd03 的实际 Windows 原生运行](https://github.com/coscatld/MathTutor/actions/runs/52078206044)生成了四个 EXE。[下载与解包明细](v2-packaging/windows-initial.json)来自 SHA-256 校验后的原始归档。P0、P1、P1R、P2 分别为 143,322,929、133,796,098、133,796,114、134,116,152 B。P1R 较 P1 多 16 B，额外裁剪在 Windows 上未带来下载收益。P2 解包文件为 468,144,799 B，P0 为 520,621,448 B。解包目录不含 NSIS 卸载程序，不能当作安装后实测。P2 当时尚未包含最后的中文请求补丁。

四组完整冒烟均在 clean-shutdown 失败，外层回收临时目录报 WinError 32，计时报告无效。原测试重启第一次后端时只终止根进程，重启后才跟踪后代，无法确认旧子树是否退出。修订在 Windows 上对测试自己启动的每棵服务树使用系统 taskkill /T，重启前、终止时都等待全部跟踪进程退出，并对移除临时目录做有界重试。原有各项业务断言及清理断言保持不变。

Windows 后续同机对照为四组使用相同的 runSmokeFull 测量函数，仅将此测试函数回移到三个历史快照。脚本逐字比较函数前后的内容并拒绝其他差异，保存 main.js 的哈希。另对四组安装、计入卸载程序的普通文件字节及卸载作独立验证。最终数据以 [PR #7](https://github.com/coscatld/MathTutor/pull/7) 中对应提交的原生构建记录为准，缺测与失败项不计通过。macOS 数据仍来自上述 cdb65cf 产品快照，未因 Windows 测试函数调整而重新打包。


## 复跑

在对应平台的临时原生 runner 上准备经过校验的运行时。仓库 .github/workflows/package-measurement.yml 单独负责测量，本次基分支的 PR 只运行 Windows 任务，手动双端入口还要求固定的 macOS 运行时下载地址和 SHA-256。无需发布权限、证书或模型令牌。工作流只归档 JSON。将以下示例中的路径替换成一次性构建目录及其输出。

```sh
npm --prefix desktop run test:contracts
python desktop/scripts/measure-native.py .runtime/probe build/measurements
node desktop/scripts/compare-package-size.cjs P0.dmg P1.dmg
node desktop/scripts/compare-package-size.cjs P0.dmg P2.dmg
node desktop/scripts/compare-package-size.cjs P0.exe P1.exe
node desktop/scripts/compare-package-size.cjs P0.exe P2.exe
```

在 macOS 复制后使用同样的隔离口径重测。正式分发的 Gatekeeper 验证仍需独立执行。

```sh
APP="$TEST_DIR/Applications/MathTutor.app"
R="$APP/Contents/Resources"
codesign --verify --deep --strict "$APP"
MATHTUTOR_PACKAGE_APP="$APP" npm --prefix desktop run test:contracts
python desktop/scripts/measure-bundle.py "$APP" --launches 3 --isolated-path
"$R/python-runtime/bin/python" -I -B desktop/scripts/probe-installed-runtime.py "$R/python-app"
NODE_PATH="$R/web/vendor_modules" ELECTRON_RUN_AS_NODE=1 "$APP/Contents/MacOS/MathTutor" \
  "$PWD/desktop/scripts/native-image-codec.cjs" "$R/web/vendor_modules"
```
