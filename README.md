# ClipMemory 3.0

> 跨平台重置项目（macOS / Windows / Linux）。**当前阶段：阶段 0（事实基线与三平台能力验证）进行中。**
>
> 本仓库已有**最小工程骨架**（Rust workspace + CI + 能力探针）与设计文档。产品功能尚未实现。

## 唯一事实源

| 事实 | 位置 |
|---|---|
| **技术总纲**（阶段划分、验收门、风险登记、未决事项） | [`docs/design/v3.0-reset-plan.md`](docs/design/v3.0-reset-plan.md) — ID-V3-0001 |
| 应用锁语义契约（锁定态可见性单一事实源） | [`docs/design/ui-lock-contract.md`](docs/design/ui-lock-contract.md) |
| **阶段 0 支持矩阵**（G0-5 / G0-6 的唯一事实源；实测与计划严格分列） | [`docs/design/stage0-support-matrix.md`](docs/design/stage0-support-matrix.md) |
| 视觉方向并排样稿（G1-7 的输入） | [`docs/design/v3-compare/index.html`](docs/design/v3-compare/index.html) |
| **共享 design-tokens**（统一语义角色 + 三套原型变量映射 + 键盘契约收敛点） | [`design/design-tokens.md`](design/design-tokens.md) |
| **令牌值单一来源**（light + dark 全套角色，G1-7 已落盘） | [`design/tokens.css`](design/tokens.css) |
| **键盘 / 交互契约**（两个 UI 候选共用，G1-7 已定稿） | [`design/interaction.md`](design/interaction.md) |
| **主窗口形态定稿**（G1-8 / ID-V3-0011：双形态 + 手动切换 + 零预留，含实测与遗留项） | [`docs/design/v3-main-window-form.md`](docs/design/v3-main-window-form.md) |
| 主窗口形态样稿（自带运行时量测读数） | [`docs/design/v3-main-window-preview/index.html`](docs/design/v3-main-window-preview/index.html) |
| 主窗口版式守卫（G1-8-R1 / R1b / R2 / R3 / R4 / R5 / R6 **七条**静态判据，CI workflow `design-guard.yml` 的 job `main-window-layout`） | [`Scripts/lint-main-window-layout.py`](Scripts/lint-main-window-layout.py) |
| 阶段 1 前的仓库整理清单（9 项体检，带状态） | [`docs/design/stage0-pre-stage1-cleanup.md`](docs/design/stage0-pre-stage1-cleanup.md) |
| 项目审查报告（2026-11-13 冻结快照） | [`docs/PROJECT_REVIEW_2026-11-13.md`](docs/PROJECT_REVIEW_2026-11-13.md) |
| 2.x 生产仓（历史资产、缺陷知识、加密格式） | 仓库 `irykelee/clipmemory`（见下方「与 2.x 仓的关系」） |

**冲突时以总纲为准。** 设计候选文档（`v3-style-*.md`）与原型是总纲的**下游**，不是并列事实源；两者不一致时，先修下游。

## 与 2.x 仓的关系

本仓（`ClipMemory3`）与 2.x 生产仓（`ClipMemory`）是**两个独立的 git 仓库**：

| | 仓库 | remote |
|---|---|---|
| 3.0 设计 + 阶段 0 | 本仓 | `irykelee/clipmemory3`（PRIVATE） |
| 2.x 生产代码 | `../ClipMemory` | `irykelee/clipmemory` |

⚠️ **目录上是嵌套关系**（`ClipMemory3` 在 `ClipMemory` 目录之下），但**不是 submodule**
（无 `.gitmodules`），两者历史完全独立。

⇒ **推论**：任何位于 `ClipMemory/` 之下、且自身带 `.git` 的目录，
都不会被 2.x 仓库跟踪 —— 这正是 3.0 的代码**必须**在本仓独立入库、
且必须绑定**自己**的 remote 的原因。不要指望 2.x 仓能带上 3.0 的任何文件。

## 如何打开原型

这些 HTML **全部内联 CSS/JS、无 CDN、无远程字体、无 `fetch`** ⇒ 直接用浏览器打开即可，完全离线可用：

| 原型 / 样稿 | 文件 | 对应文档 | 定位 |
|---|---|---|---|
| 第一代（3 个方向） | `docs/design/clipmemory-v3-design.html` | — | 历史候选，**已废弃**（冻结） |
| Local Slot | `docs/design/clipmemory-v3-slot.html` | [`v3-style-a-local-slot.md`](docs/design/v3-style-a-local-slot.md) | **视觉语言**已被采纳；其主窗口版式已被 G1-8 淘汰（冻结） |
| Continuum | `docs/design/clipmemory-v3-native.html` | [`v3-style-b-continuum.md`](docs/design/v3-style-b-continuum.md) | **信息架构**已被采纳；其主窗口版式已被 G1-8 淘汰（冻结） |
| 主窗口形态样稿（G1-8） | `docs/design/v3-main-window-preview/index.html` | [`v3-main-window-form.md`](docs/design/v3-main-window-form.md) | **定稿形态**：Local Slot 视觉 + Continuum 架构 + 零预留 |
| 并排样稿（G1-6/G1-7 输入） | `docs/design/v3-compare/index.html` | — | 方向对比 |
| 设计 Skill 链路看板 | `spark-output/dashboard.html` | — | 工具视图，非工程阶段 |

⚠️ 「冻结」= 三个历史候选原型被 `Scripts/frozen-design-candidates.json` 用 **sha256 锚定**：
守卫照常扫描并打印它们的违规（不静默跳过），但**改动它们会让 CI 变红** ——
逼出一次显式的重新评估，而不是让已淘汰的东西悄悄回流。

预览图在 `docs/design/*-preview/`，竞品参考图在 `docs/design/v3-research/`。

## 目录结构

```text
AGENTS.md                      本仓工作规约（每次会话注入）：仓库边界 / 总纲为准 / 核心规则 / 证据纪律
core/                        Rust 平台无关核心（**零依赖**；条目模型 / 存储 / 搜索 / 加密 trait）
  src/{domain,codec,storage,search,crypto}.rs
                               最小可运行链路（阶段 1 B 线第 1 步；见 docs/design/stage1-core-minimal-chain.md）
  src/search/fold_table.rs    规范化折叠表（4123 条，**从 2.x 实测导出**，非手抄）
  tests/architecture.rs        机器守卫：platform 不重定义 core 类型 / platform 依赖 core
core-crypto/                 AES-256-GCM 实现（aes-gcm）；**住在 core 之外** ⇒ core 保持零依赖
design/                      共享设计令牌与 UI 验收基线（G1-7 已落盘：tokens.css 单一来源 + interaction.md 键盘契约）
platform/
  common/                      arboard 剪贴板层（三平台共享）
  macos/ windows/ linux/       三平台适配器（平台标识 + 未验证能力清单）
tools/
  stage0-probe/                能力探针（默认只读；输出仅元数据与长度）
  stage0-wayland-probe/        Wayland data-control **独立**探针（不依赖 arboard 的后端判定）
  stage1-core-harness/         端到端最小链路 harness（capture→加密→落盘→搜索→取回 + P95 预算判据）
.github/workflows/stage0.yml    CI：阶段 0 能力验证（job 清单见该文件本身；AGENTS.md 有机器对账过的副本）
.github/workflows/design-guard.yml  CI：主窗口版式守卫（G1-8-R1 / R1b / R2 / R3 / R4 / R5 / R6 七条静态判据）＋ 令牌守卫
.github/actions/corpus-verify/action.yml  CI 复合 action：性能语料契约判据的**单一真源**（每个 CI job 都接它）
Scripts/
  lint-main-window-layout.py     主窗口版式守卫（纯标准库；本地与 CI 同一条命令）
  lint-main-window-layout-mutation-suite.py
                                  守卫的变异验证（132 项 = 1 基线 + 94 违规注入 + 30 假阳性断言 + 7 套件自检）  # cm3-count:layout-mutation-items=132  # cm3-count:layout-base-count=1  # cm3-count:layout-inject-count=94  # cm3-count:layout-fp-count=30  # cm3-count:layout-self-count=7
  check-layout-suite-execution.py  版式套件的**运行时见证**（**CI 走这条**；直接跑套件**不经见证** ⇒ 不计入「CI 已验证」）
  check-count-contracts.py         条数契约守卫（发现式：文档里的条数 ↔ 代码真值）
  check-count-contracts-self-test.py  条数契约守卫的**自测**入口（**自己执行**断言清单 ⇒ 不采信守卫自报）
  check-count-contracts-mutation-runner.py  条数契约守卫的**变异套件**入口（**自装观察器** ⇒「真跑了几条」不由被审实现自报）
  count-contracts-mutations.py     条数契约守卫的**变异套件实现**（**自包含 ⇒ 不 import 守卫本体** ⇒ 守卫被换成假实现时骗不过它）
  check-stage0-perf-evidence.py  G0-6 证据 ↔ 文档数字同步（**从文档解析数字**再与 JSON 比对）
  check-stage0-doc-contracts.py  文档里的可重算数字 ↔ 实测值（依赖链包数 / 测试条数 / 明文标记数）
  check-stage0-plaintext-scan.py **独立实现**的明文扫描（Python；与 harness 的 Rust 实现不同源）
  check-harness-scan-gate.py     扫描门守卫变异套件（3 条变异，含反向对照）  # cm3-count:scan-gate-mutations=3
  check-count-contracts.py       文档里的**条数** ↔ 代码真值（**发现式**：扫标记 ⇒ 新增副本不再失明）
  stage0-corpus.py               10K 性能语料的确定性生成与校验
  check-ci-corpus-gate.py         CI 语料门禁守卫（每个 job 都带语料判据 ＋ 聚合门禁覆盖全部上游 ＋ 文档 job 清单 ↔ workflow 对账）
  frozen-design-candidates.json  冻结的历史候选清单（sha256 锚定 + 淘汰理由）
docs/
  design/                    总纲、设计候选文档、原型、预览图、支持矩阵、logo
  PROJECT_REVIEW_*.md      项目审查报告（冻结快照）
spark-output/
  dashboard.html           设计 Skill 链路看板（工具视图）
  bench/                   竞品研究产物
  context/                 看板状态注入数据
fixtures/
  perf-10k/                 10K 性能语料的**契约**（manifest + 逐文件 sha256；本体不入库，可确定性重建）
  fold-table.sha256        折叠表整表 sha256（钉死，防止表被悄悄改坏）
  fold-golden-vectors.json 38 条 2.x 实测黄金向量（可按文档里的 Swift 探针重测）
apps/                      UI 壳（阶段 1 选型后建立，尚未建立）
```

## 阶段 0 怎么跑

```bash
# 只读探测（不改动剪贴板）—— 本机交互验证用这个
cargo run --bin stage0-probe

# 写回往返（会短暂写入哨兵值，随后恢复原内容）
cargo run --bin stage0-probe -- --write-back

# 本地门禁（与 CI 的 lint job 同口径）
# ⚠️ **产物指到仓库外** ⇒ 门禁跑完仓内不留 target/（本仓约定；target/ 已 gitignore
#   ⇒ git status 看不见它 ⇒ 别拿 git 判「仓内干净」）
CARGO_TARGET_DIR=/tmp/cm3-main-target cargo fmt --all --check
CARGO_TARGET_DIR=/tmp/cm3-main-target cargo clippy --workspace --all-targets -- -D warnings
CARGO_TARGET_DIR=/tmp/cm3-main-target cargo test --workspace --locked

# 性能语料契约校验（确定性重建 + 与入库 hash 逐文件比对；CI job `corpus-verify`）
python3 Scripts/stage0-corpus.py verify \
  --manifest fixtures/perf-10k/manifest.json \
  --files fixtures/perf-10k/files.sha256

# G0-6 证据 ↔ 文档数字同步（CI job `perf-evidence`）
python3 Scripts/check-stage0-perf-evidence.py
python3 Scripts/check-stage0-perf-evidence.py --self-test
python3 Scripts/check-stage0-perf-evidence.py --mutation-suite

# 明文扫描的两条判据（**不同源**）+ 扫描门守卫（CI job `stage1-harness-budget`）
python3 Scripts/check-stage0-plaintext-scan.py --self-test
python3 Scripts/check-harness-scan-gate.py

# 文档里的**条数** ↔ 代码真值（**发现式**守卫；CI job `doc-contracts`）
python3 Scripts/check-count-contracts.py
python3 Scripts/check-count-contracts-self-test.py
python3 Scripts/check-count-contracts-mutation-runner.py
```

**工具链**：`rust-toolchain.toml` 钉死 1.100.0；MSRV = 1.85（edition 2024 的最低要求）。
CI 另跑 `wayland-feature-check` job —— 它**只验证 Wayland 后端能编译**，
**不验证**它在真实 Wayland 桌面上可用 ⇒ 该 job 绿 ≠ G0-5 通过。

## 当前缺口（不要误以为已经做完）

- **G0-5 未满足**：Linux Wayland **未在真实桌面验证**。`arboard` 的 Wayland 后端默认不编译、
  且初始化失败会**静默回退 X11**（feature 未启用时它**连尝试都不尝试**）
  ⇒ 「Linux 探针通过」**不能**读作「Wayland 通过」。
  ⚠️ **探针的 `display_server` 字段是「环境变量推断」，不是 arboard 的实际后端**
  （`arboard` 后端枚举是 `pub(crate)`，无公开查询 API）⇒ **探针报 `"wayland"` 本身不算证据**；
  实测须在**关闭 XWayland** 的会话上进行（回退不可达 ⇒ 成功即证明），否则只能记「无法证明用了 Wayland」。
  在真实 Wayland 桌面实测完成前，不得对外宣称「3.0 支持 Linux Wayland」。
- **G0-1 未满足**（2026-11-16 已逐项执行）：10 项冒烟（热键、焦点、菜单栏、更新、权限、IME、
  辅助功能、锁屏唤醒、多显示器、深色模式）已逐项取证，证据在
  [`docs/design/stage0-smoke/2026-11-16/`](docs/design/stage0-smoke/2026-11-16/)；
  判定 **2 项完整 PASS（IME、深色模式）/ 5 项部分 / 1 项 N/A（2.x 无「回贴」能力）/ 2 项 SKIPPED**。
  **过门口径（2026-11-16 用户拍板）**：「PASS **或** 已登记迁移约束」⇒ 可结案，**SKIPPED 不再一票否决**
  ⇒ 第 **9** 项（多显示器；本机单屏 ⇒ **硬件不具备**，不是「没测」）**已登记为迁移约束**
  （风险 🟡 低；**兜底 = 阶段 3 的 G3-2 重验**，且 3.0 窗口定位要重写、2.x 无运行时基线可依赖），
  第 **8** 项（锁屏唤醒）**待补做** ⇒ **口径已定 ≠ 已过门**，状态仍为「未满足」。
  逐项清单、判定标准与证据落盘位置见
  [`stage0-macos-smoke-checklist.md`](docs/design/stage0-macos-smoke-checklist.md)。
- **G0-2 部分完成**（**2026-11-16 续：两个代码缺口已闭合**）：
  - ✅ **图片写回路径已补齐** —— `Payload` 现有 `Text` / `Html` / `Image` / `FileList` 四个变体，
    `write_back()` 四个分支齐全；探针写回模式新增**图片哨兵往返**
    （2×2 不透明 RGBA → 捕获 → 写回 → 读回**逐字节**比对），字段 `image_roundtrip_ok`，
    在 CI 里是**硬断言**（不绿就报红）。本机 macOS 实测 `image_roundtrip_ok: true`。
  - ✅ **「原始表示差异清单」已产出** ——
    [`stage0-raw-representation-matrix.md`](docs/design/stage0-raw-representation-matrix.md)
    （逐平台的原生格式 / 读法 / 写法 / 共存与独占语义，**实测与源码依据分列**）。
    探针**连做四次 `get()`** 逐项枚举四种原生表示（`ContentKind` 已扩为
    `Text` / `Html` / `Image` / `FileList` / `Empty`），JSON 的 `representations` 字段
    是机器可读来源。
  - ⏳ **仍缺**：**用户真实内容**的三平台实测样本（现有 CI 证据是合成哨兵）
    ⇒ 状态仍是「部分完成」。详见支持矩阵 §2.3 ①②③。
- **G0-3 / G0-4 未完成**：三平台热键 / 焦点恢复 / 回贴，以及 Keychain / DPAPI / Secret Service
  的锁定、解锁、不可用、权限撤销四条路径，均未验证。
- **G0-6 部分完成**：硬件/OS/构建配置/原始输出已具备（见支持矩阵 §1.1）；
  **10K 性能语料已落** —— 固定种子确定性生成、`corpus_sha256` **机器可校验**
  （`Scripts/stage0-corpus.py verify`，多项变异验证全报红，含**内容口径交叉校验**），
  契约在 [`fixtures/perf-10k/`](fixtures/perf-10k/)；
  **一次性能基线已采**（见 [`docs/design/stage0-perf/2026-11-16/`](docs/design/stage0-perf/2026-11-16/)）；
  **参考硬件信息 + 2.x 安装包体积已采**（2026-11-17，只读采集，见
  [`docs/design/stage0-perf/2026-11-17/`](docs/design/stage0-perf/2026-11-17/)）。
  ⚠️ **仍缺应用级基线**：**常驻内存**、**空闲 CPU**、冷启动到可查询、列表滚动帧时间、
  3.0 安装包体积 —— **3.0 还没有应用 / UI 候选**。
  ⚠️ **2026-11-17 更新**：阶段 1 B 线第 1 步已落地 core 最小可运行链路 ⇒
  **3.0 侧已有链路级实测数**（10K 插入 / 单条保存 P95 / 搜索 P95，见
  [`docs/design/stage1-core-minimal-chain.md`](docs/design/stage1-core-minimal-chain.md)）
  ⇒ 但**链路级 ≠ 应用级** ⇒ **不得**填进总纲 §11 的「3.0 目标」栏（那属 G2-4 / G2-5）；
  **2.x 侧**那 5 项按用户 2026-11-20 拍板**降级为「参考基线」⇒ 不再采集**。
  ⚠️ 已采到的 RSS / 空闲 CPU 是**采集器**的，不是 3.0 应用的 ⇒ **不得**拿来填总纲 §11 那两栏。
- **视觉方向与令牌均已定稿**（2026-11-16 落盘）：用户选定**混合方向** ——
  **Local Slot 的视觉语言 + Continuum 的信息架构**；主窗口形态另由 **G1-8** 定稿为
  「双形态 + 手动切换 + 零预留」（见 [`v3-main-window-form.md`](docs/design/v3-main-window-form.md)）。
  令牌值已落到单一来源 [`design/tokens.css`](design/tokens.css)（light + dark 全套角色），
  键盘契约见 [`design/interaction.md`](design/interaction.md)，
  定稿结论 / 淘汰理由 / 被弃用部分不再维护声明 / 遗留项见
  [`design/design-tokens.md`](design/design-tokens.md) §7
  ⇒ 总纲 §7 G1-7 的「未定稿不得进入阶段 3 的生产垂直切片」这一条款的**前置条件已满足**
  （G1-7 行已改 🟢；**条款本身仍在总纲里**，未被删除）。
  ⚠️ 遗留项共 7 条：**LEG-1 已关闭**（用户 2026-11-16 拍板「强调底色上的文字保持墨字」——
  实测 4.71/7.01 达标，冻结样稿的白字 3.47/2.61 不达标，样稿不追改）；
  **LEG-2…LEG-7 待处理**，其中 LEG-2（success / warning 在浅色纸面上仅 2.04–2.22:1）
  要求阶段 1 用「色块 + 文字/图标」承载状态，**不得裸用色点**。
  令牌可访问性实测守卫 `Scripts/measure-token-contrast.py`（CI job `token-contrast`）。
- **主窗口形态已定稿，但仍有已知遗留**（G1-8 §4）：侧栏 chrome 地板约 588px，
  稀疏态内容区仍会看到纵向空白（属「窗口空白」，可折叠/拖窄消，不是版式预留）；
  侧栏紧凑化 / 检查器默认折叠需单独立项。
  键盘契约里的「形态切换」快捷键已定稿为 `⌘1` / `⌘2`
  （见 [`design/interaction.md`](design/interaction.md) §2.4）。
- **原型截图已过期**：并排样稿引用的预览图取自**应用锁语义修正之前** ⇒
  锁定态一律需在 G1-6 重拍。

## 改动约定

1. **先读总纲再动手**：总纲 §7 的门与 §13 的拍板时点是排期依据；§12 的 R1–R11 是**风险登记**。
   ⚠️ **编号消歧**：风险登记的 `R1…R11` 与 G1-8 的版式判据 `G1-8-R1` / `G1-8-R1b` / `G1-8-R2` … `G1-8-R6` / `G1-8-W1` / `G1-8-W2` / `G1-8-W3` **是两套不同的东西** ——
   后者在 [`docs/design/v3-main-window-form.md`](docs/design/v3-main-window-form.md) §3.1，引用时必须带 `G1-8-` 前缀。
2. **验收必须能指向原始证据**：总纲 §14 规定了每份报告必须包含 `git commit / dirty 状态`、OS 与硬件、构建 profile 与工具链版本、语料 hash、原始输出与失败日志。**「任务退出码为 0」不能替代数据对账、人工 UI 验收或真机能力验证。**
3. **原型里的「通过 N 项检查」目前不可复现**（无脚本、无结果文件）⇒ 不要把它当证据引用，除非同时落盘脚本与结果。
4. **应用锁相关改动一律以 `docs/design/ui-lock-contract.md` 为准**，不要在单个原型里另立语义。
5. **类型只定义一次**：`Capture` / `PortError` / `ContentKind` / `ProbeReport` / `ClipboardPort`
   全部住在 `core`；`platform/*` 不得另起同义定义。违反会被 `core/tests/architecture.rs` 报红。
   ⚠️ 受保护的类型名集合是**从 `core/src` 推导**的，不是手抄清单 ⇒ core 新增类型自动受保护。
6. **core 不得有任何依赖**：违反会被 `Scripts/lint-core-dependencies.py` 报红
   （真正的 TOML 解析器 ⇒ 手写行扫描的绕过口在结构上不存在）。
7. **守卫必须验过它有牙齿**：新增/修改机器守卫时，用**变异验证**（注入违规 ⇒ 必须变红）证明有效，
   不要只看它绿。
   ⇒ **架构侧**：`python3 Scripts/architecture-mutation-suite.py`
   —— **架构守卫变异套件：**14 条变异**（规则类 / 负向类 / 守卫削弱类），<!--cm3-count:arch-mutations=14-->
   每条要么必须报红、要么必须保持绿、要么必须抓不到已知违规
   ⇒ 「守卫恒绿（`repo_root()` 算错 / 扫描器坏了）」这类失效形态会被当场抓住。
8. **CI 绿不等于能力具备**：CI 只能覆盖可自动化部分；「未验证」列由真实桌面实测补齐。
   探针的「未验证」清单是**能力缺口清单**，不是待办装饰。
9. **设计侧也有机器守卫**：`python3 Scripts/lint-main-window-layout.py`
   强制 G1-8 的 R1 / R1b / R2 / R3 / R4 / R5 / R6（条目栅格用 `auto-fit`、条目容器不预留 `min-height`、
   主窗口提供列表/画廊两态手动切换、**渲染条目网格的文件必须显式声明自己是主窗口形态文件**、
   内联版式属性若元素没有语义类名则守卫判不了角色须报红、样式不得由 JS 运行时注入）。
   改 CSS 前先跑一遍；守卫扫**全仓**的 HTML / CSS；
   判定范围（哪些选择器算「条目网格 / 条目容器」）写在脚本顶部常量里 —— **新增网格时顺手把名字加进去**。

## 边界

- 本项目**不自动删除 v2 数据**；v2 只读导入，任何删除只能由用户在迁移成功后显式执行（总纲 §6.2 / G5-8）。
- 3.0 开发期内 2.x 只接受安全、数据完整性与严重回归修复。
- **剪贴板内容永不进入日志与 CI artifact**：探针输出只含元数据与长度，
  CI 有一道独立的「未泄露内容」校验（检测到内容字段即失败）。
- ⚠️ **探针的 `--write-back` 模式会短暂改动你的剪贴板**（写入哨兵值后恢复原内容）。
  - **默认是只读模式**（`cargo run --bin stage0-probe`）⇒ 不改动剪贴板，**本机交互验证用这个**。
  - 写回模式已实测可**字节级还原**文本与图片（sha256 比对一致），
    还原结果由探针输出的 `restore_ok` 字段暴露；`restore_ok: false` 即表示**没能还原**。
  - ⚠️ 若剪贴板内容是本探针不支持的类型（HTML / 文件列表等），
    探针会**明确报「无法自动恢复」**而不是静默清空 —— 遇到该报错请手动补回原内容。
  - ⚠️⚠️ **多表示并存时恢复不了完整**（2026-11-16 独立核验实测）：`arboard` 的写回是
    **独占式**的（每次写都清空剪贴板）⇒ 原剪贴板**同时**带多种表示时，
    只能恢复其中一组，其余**必然被丢弃**。⇒ 探针现在会**如实报失败**
    （`restore_ok: false` + `error` 明写丢了哪几种），**不会**把「恢复了一组」
    说成「恢复了原剪贴板」⇒ 遇到该报错请手动补回其余表示。

