# ClipMemory 3.0 — 工作规约（AGENTS.md）

> 本文件是 **3.0 仓库**的工作规约，**每次会话注入**。
>
> ⚠️ **2026-11-16 建立。此前本仓没有 `AGENTS.md` / `CLAUDE.md`** ⇒ 会话注入的是 **2.x 的**
> `/Users/iryke/Projects/ClipMemory/CLAUDE.md`（Swift / SwiftUI、CryptoService、Sparkle 发版、
> Cask 打包、7 语种 README……）⇒ **极易误判「正在改 2.x」**。
> ⇒ **动手前先确认仓库归属**：`pwd` + `git remote -v`。

---

## 0. 仓库身份与边界（先读这条）

| | **3.0（本仓）** | 2.x（另一个仓） |
|---|---|---|
| 路径 | `/Users/iryke/Projects/ClipMemory3` | `/Users/iryke/Projects/ClipMemory` |
| 远端 | `irykelee/clipmemory3`（私有） | `irykelee/clipmemory` |
| 技术栈 | Rust workspace（`core` + `platform/*` + `tools/*`） | Swift / SwiftUI / XcodeGen / SwiftLint |
| 阶段 | 重置中，**阶段 0** | 2.10.0 生产版 |

- **2.x 是只读的**：可以读、可以从源码构建来取证，但**不改它**。
  G0-1 冒烟就是把 2.x 构建成 2.10.0 当**被测对象**，证据落在**本仓**
  `docs/design/stage0-smoke/2026-11-16/`。
- 本仓与 2.x **无共享代码、无子模块、无交叉构建**。3.0 是 **v3 独立建库**（总纲 §6.2）。

## 1. 唯一决策来源

`docs/design/v3.0-reset-plan.md` 是 3.0 的**总纲**：
§1 决策摘要 · §4 核心规则 · §5 UI 选型 · §6 存储与迁移 · §7 阶段与门表 ·
§8 UI 与设计语言约束 · §12 风险登记 · §13 未决事项 · §14 命令与证据要求。
**冲突时以总纲为准**；本仓其它文档是总纲的展开，**不是平级来源**。

设计侧的三个单一来源（**不得另起第二份**）：

| 内容 | 唯一来源 |
|---|---|
| 令牌**值** | `design/tokens.css` |
| 键盘 / 交互契约 | `design/interaction.md` |
| 角色定义 + 取值出处 + 定稿结论 + 遗留项 | `design/design-tokens.md` |

**视觉语言 = A · Local Slot；信息架构 = B · Continuum**（用户 2026-11-15 拍板的混合方向）
⇒ 不得混用两套；**材质层（玻璃 / 投影）整层删除**；状态色由**平台原生语义色**承担。
构成表、淘汰理由、不再维护声明、遗留项 LEG-1…7 ⇒ `design/design-tokens.md` §7。

## 2. 阶段与门（总纲 §7）

阶段 0 → 1 → 2 → 3 → 4 → 5。**每阶段必须独立可演示、可回滚。**

当前状态（2026-11-16）：

| 门 | 状态 |
|---|---|
| G0-1 | ⚠️ **未满足** —— 2 PASS / 5 部分 / 1 N/A（2 焦点恢复）/ 2 SKIPPED（8 锁屏、9 多显示器）。**过门口径（2026-11-16 用户拍板）**：「PASS **或** 已登记迁移约束」⇒ 可结案，**SKIPPED 不再一票否决** ⇒ 第 **9** 项（多显示器，本机单屏 ⇒ 硬件不具备）**已登记为迁移约束**（🟡 低；兜底 = 阶段 3 的 **G3-2** 重验），第 **8** 项**待补做** ⇒ **口径已定 ≠ 已过门**，状态仍是「未满足」 |
| G0-2 | ◐ 部分完成（**2026-11-16 续：两个代码缺口已闭合** —— ✅ 图片写回路径已补齐（`Payload` 四变体 + `write_back` 四分支 + 探针图片哨兵往返 `image_roundtrip_ok`，CI 硬断言）；✅ 「原始表示差异清单」已产出（[`stage0-raw-representation-matrix.md`](docs/design/stage0-raw-representation-matrix.md)），探针连做四次 `get()` 枚举四种原生表示。⏳ 仍缺**用户真实内容**的三平台样本 ⇒ 状态仍「部分完成」） |
| G0-3 | ⛔ 未完成 |
| G0-4 | ⛔ 未完成 |
| G0-5 | ⚠️ 未满足（Wayland 需真实桌面实测；⚠️ 探针的 `display_server` 是**环境变量推断** ≠ arboard 实际后端 ⇒ 报 "wayland" 不算证据） |
| G0-6 | ◐ 部分完成（**10K 语料契约已落**（固定种子确定性生成、`corpus_sha256` 机器可校验）+ **一次性能基线已采**；仍缺**应用级**基线 —— 冷启动/10K 插入/保存 P95/搜索 P95/滚动帧时间/安装包体积，**core 尚无 storage/search 链路** ⇒ 无可测对象） |
| G1-6 | ◐ 部分完成（深浅色重拍未做） |
| **G1-7** | 🟢 **已定稿**（2026-11-16，令牌值已落盘） |
| **G1-8** | 🟢 **已定稿**（主窗口形态：双形态 + 手动切换 + 零预留） |

⇒ **G1-7 / G1-8 未定稿不得进入阶段 3 的生产垂直切片**（现已满足）。

## 3. 核心规则（总纲 §4.2，不可协商）

1. `core` 不 import 任何 UI 工具包，也不直接调用 Keychain / DPAPI / Secret Service / 系统剪贴板。
2. UI 只通过 command/query 获取不可变快照，不直接执行 SQL，不持有数据库锁。
3. 所有写操作进入**单写者串行命令流**；读取使用一致快照；锁定、退出、窗口关闭必须取消或排空相应任务。
4. 剪贴板回调只产生事件，**不在 OS 回调线程中**解密、搜索或写库。
5. 剪贴板条目保留原始表示与元数据；跨平台内部模型不得把富文本、HTML、图片或文件静默压成纯文本。
6. `unsafe` 目标为 0；确需使用时必须有隔离契约、审计记录和针对性测试。
7. 异步运行时、SQLite 绑定和具体 crate 在原型阶段确定并**锁定版本**，不以「最新」替代适配性验证。

**机器强制**（两台，缺一不可）：
· `Scripts/lint-core-dependencies.py` —— **core 无任何依赖** ＋ **每个 platform crate
  都声明了 core 依赖**
  （用标准库 `tomllib` 这个**真正的 TOML 解析器** ⇒ 根级点号键 / 根级内联表 /
  BOM 这些「手写行扫描的真绕过口」在结构上不存在；脚本**自带自测**，
  检测逻辑失灵时它拒绝给出结论）⇒ 违反即该脚本退出非 0（CI 的 `lint` job 会红）。
· `core/tests/architecture.rs` —— 平台层不重定义 core 类型 / 平台层的源码**真的用了**
  core 的类型
  ⇒ 违反即 `cargo test` 变红。core 的**受保护类型名集合是从 `core/src` 推导**的
  （不是手抄清单 ⇒ core 新增类型自动受保护），并用「**平台层 import 的名字
  必须在推导集合里**」做交叉验证 ⇒ 扫描器失灵会当场暴露。
· ⚠️ **两台守卫都有「牙齿」是**机器可复核**的**：
  `python3 Scripts/architecture-mutation-suite.py`（**架构守卫变异套件：**14 条变异**）
  ⇒ 注入违规必须报红 / 注入了不该算违规的东西必须保持绿 / 改坏守卫自己必须抓不到已知违规。
  ⇒ 「守卫恒绿」这种失效形态**当场**暴露 ⇒ 结论不靠「相信我」。

## 4. 构建与检查

```bash
cargo fmt --all --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace --locked
cargo +1.85 build --workspace --locked          # MSRV（edition 2024 的最低要求）

# 设计侧守卫
python3 Scripts/lint-main-window-layout.py                 # 版式守卫（G1-8，**已冻结**）
python3 Scripts/lint-main-window-layout-mutation-suite.py   # 129 项变异验证（断言命中预期规则号）
python3 Scripts/measure-token-contrast.py                  # 令牌 WCAG 2.2 实测 + 文档 ↔ tokens.css 同步
actionlint .github/workflows/design-guard.yml .github/workflows/stage0.yml

# 架构守卫（core 无依赖；真正的 TOML 解析器 + 自带自测）
python3 Scripts/lint-core-dependencies.py
python3 Scripts/architecture-mutation-suite.py     # 架构守卫变异套件：**14 条变异**（CI 也跑）

# 阶段 0 helper 的「退出码不许说谎」自测（全部走 stub，绝不动用户剪贴板）
python3 Scripts/stage0/test-exit-codes.py --shell-only   # CI 跑这个（不依赖 Xcode）
python3 Scripts/stage0/test-exit-codes.py                # 本机全量（需要 swiftc）
python3 Scripts/stage0/mutation-suite.py --shell-only     # 变异验证（退出码自测变异套件：**10 条故障注入 + 1 条独立性断言**）

# 性能语料契约（G0-6）：确定性重建 + 与入库 hash 逐文件比对
python3 Scripts/stage0-corpus.py verify \
  --manifest fixtures/perf-10k/manifest.json \
  --files fixtures/perf-10k/files.sha256
# 重新采集性能基线（会改写剪贴板？不会 —— 只跑探针的只读模式）
python3 Scripts/stage0-bench.py measure --out docs/design/stage0-perf/<日期>/<平台>-<profile>.json

# 阶段 0 人工测试 helper（Swift 源码，必须先编译；**二进制不入库**）
bash Scripts/stage0/build.sh            # → ${TMPDIR:-/tmp}/clipmemory3-helpers
# ⚠️ helper 的副作用分级见 Scripts/stage0/README.md —— 🔴 档会改剪贴板 / 发合成按键

# Wayland **独立**探针（独立于 arboard；只报「data-control 可用」，
# ⚠️ 永远不能证明「arboard 走了 Wayland」）
cargo run --features platform-common/wayland-data-control --bin stage0-wayland-probe
```

CI：`.github/workflows/stage0.yml`（`lint` / `msrv` / `corpus-verify` / `wayland-feature-check` / `probe` 三平台）
＋ `.github/workflows/design-guard.yml`（job `main-window-layout` 版式守卫 ＋ job `token-contrast` 令牌守卫）。

> ⚠️ **性能语料是契约，不是临时产物**：入库的只有 `fixtures/perf-10k/manifest.json`
> ＋ `files.sha256`；语料本体由固定种子重建（自带 SplitMix64 + 自写 stored-deflate PNG
> ⇒ **跨平台、跨 zlib 实现字节确定**）。
> ⇒ **改了生成器就必须重新 `generate` 并把 manifest + files.sha256 一起更新**
> —— 只改一份 ⇒ `corpus-verify` 立即报红（这是故意的）。

> ⚠️ **版式守卫已冻结**（`docs/design/v3-main-window-form.md` §6）：不再做对抗加固、不扩充变异套件。
> 发现新的绕过口 ⇒ **只记录**到该文件 §3.1c，**不改代码**；
> **不得**再以「守卫有洞」为由推迟产品侧工作。

## 5. 冻结清单（改动即报红）

`Scripts/frozen-design-candidates.json` 用 sha256 锚定三份原型 HTML：

- `docs/design/clipmemory-v3-slot.html`（A · Local Slot）
- `docs/design/clipmemory-v3-native.html`（B · Continuum）
- `docs/design/clipmemory-v3-design.html`（第一代）

它们是**历史候选快照**，内容**不再修改**（**含不改写成引用 `tokens.css`**）。
理由见 `design/design-tokens.md` §7.3 —— 改写会销毁它们作为历史证据的价值，
也会让「G1-8 判定了它们哪些版式」这条结论失去可核对的对象。
⇒ **要改令牌就改 `design/tokens.css`**，不要动原型。

## 6. 证据纪律（总纲 §14）

每份报告必须含：`git commit / dirty 状态`、OS 与硬件、构建 profile 与工具链版本、语料 hash、原始输出与失败日志。

**「退出码 0」不等于通过。** 具体地：

- 「没测到」≠「没有」—— 判据必须**能证伪**：至少两种解释要能被区分开；
- 「CI 绿」≠「能力具备」—— 看中间产物 / 依赖树 / 实际行为，不看退出码；
- 断言要**限定范围**：「我测过了」必须限定到「我测的那条路径」；
- **手写数字当契约必然腐烂** —— 凡是把真值抄进文档当可读副本，必须**同一轮**写出机器同步检查，
  并做**变异验证**（改了它必须报红；没验证过的同步检查等于没有）；
- **规范文档的主张 ≠ 原型 / 代码的实现** —— 引用方向文档前要去实现里反证，
  且不得把「规范性主张」升格成「事实断言」。

## 7. 协作方式

- **任何事做完必须有独立核验**：主 agent 自己做 ⇒ 必须 spawn **独立子 agent** 严格核查；
  核验期间**不提交 / 不推送**，且**核验对象不得中途改动**。
- 核验要**能证伪**：只断言「变红」太弱（别的规则变红也会被算成通过）⇒ 断言**命中预期的规则号**。
- 技术选型**不要问用户**：自己判断并执行，只交付**可度量结果**（准确率 / 速度 / 对比度 / 退出码）。
- 纯审美 / 方向性决策**必须给样稿由用户拍板**。
- 破坏性操作走 `/Users/iryke/.minimax/bin/mavis-trash`（`rm -rf` 被全局 deny）；
  `bash` 里 `awk` / `sed` / `sed -E` 被 deny ⇒ 用 Python。
- 推送：远端是 ghfast.top 镜像 ⇒ 遇 ref 广播陈旧用
  `gh api -X PATCH repos/irykelee/clipmemory3/git/refs/heads/main -f sha=<新sha> -F force=false`；
  `gh` 命令带 `-R irykelee/clipmemory3`。

## 8. 已知坑

1. **规约与工作仓不同源** —— 本文件建立前，会话注入的是 2.x 的 CLAUDE.md ⇒ 会误判在改 2.x。
   **动手前先 `pwd` + `git remote -v`。**
2. **2.x 的发版规约对 3.0 不适用** —— 3.0 没有 `project.yml` / `Casks/` /
   `docs/RELEASE_PUSH_CHECKLIST.md` / `pre_push_verify.sh` ⇒ 2.x 那套 A–E 发版清单在此**查实不适用**，
   写进 commit message 说明理由，**不要静默跳过**。
3. **`arboard` 的 Wayland 后端默认不编译，且初始化失败时静默回退 X11**
   ⇒ 「Linux 探针通过」**不能**读作「Wayland 通过」。CI 的 `wayland-feature-check` job 专门防这个假绿
   （断言依赖树里真的出现 wl-clipboard-rs）。
   ⚠️ **回退有两种情形**：① `wayland-data-control` feature **启用**时，Wayland 初始化失败
   ⇒ arboard 记一条 `log::warn!` 后**静默回退 X11**；② 该 feature **未启用**时
   （arboard 的默认 feature 是 `image-data`，**不含**它）⇒ arboard **连尝试 Wayland 都不尝试、
   直接走 X11，连 warn 都没有**。⇒ 两种情形下探针都可能报 `"wayland"` 而实际用的是 X11。
4. **测 macOS 系统语义色**要避开 `NSApp`（无 GUI 上下文时为 nil ⇒ Swift trap），
   且 `NSColor(named:)` 对系统色返回 nil ⇒ 用**静态属性** + `NSAppearance.performAsCurrentDrawingAppearance`。
5. **探针报的 `display_server` 是「环境变量推断」，不是 arboard 的实际后端** ——
   `detect_display_server()` 只看 `WAYLAND_DISPLAY` 在不在；而 arboard 在 Wayland 初始化失败时
   **静默回退 X11**（**该 `log::warn!` 只在 `wayland-data-control` feature 启用时才有；
   未启用时 arboard 连尝试都不尝试 ⇒ 连 warn 都没有** —— 见第 3 条），
   且它的后端枚举是 `pub(crate)`、**无公开查询 API**
   ⇒ **从外面观测不到实际用了哪个后端**。⇒ 探针报 `"wayland"` **不构成**「已用 Wayland」的证据。
   **真实 Wayland 桌面实测的判据必须能证伪**：在**关闭 XWayland** 的会话上跑 ⇒ `DISPLAY` 不存在
   ⇒ X11 回退**物理上不可能成功** ⇒ 探针成功即证明走了 Wayland；
   开着 XWayland（回退路径必然可达）⇒ 如实记「**无法证明用了 Wayland**」，列为**未验证**。
   ⇒ 这是**观测手段的洞**，**不是**「Wayland 不可用」—— 两者不可混。
   详见 `docs/design/stage0-support-matrix.md` §2.3 ②。

## 9. 相关文件

| 文件 | 作用 |
|---|---|
| `docs/design/v3.0-reset-plan.md` | **总纲**（唯一决策来源） |
| `design/design-tokens.md` | 令牌角色 + 取值出处 + §7 定稿结论 + 遗留项 |
| `design/tokens.css` | 令牌值单一来源 |
| `design/interaction.md` | 键盘 / 交互契约 |
| `docs/design/v3-main-window-form.md` | 主窗口形态定稿（G1-8）+ **守卫冻结条款** §6 |
| `docs/design/stage0-macos-smoke-checklist.md` | G0-1 十项冒烟清单与判定 |
| `docs/design/stage0-support-matrix.md` | 三平台支持矩阵、未验证项与风险 |
| `docs/design/stage0-pre-stage1-cleanup.md` | 阶段 0 收尾清单（含状态对齐与断链检查口径） |
| `docs/design/stage0-smoke/2026-11-16/` | G0-1 原始证据（10 log + 1 txt + 6 PNG） |
| `docs/design/stage0-perf/2026-11-16/` | G0-6 性能基线原始报告（硬件/OS/profile/工具链/语料 hash/原始输出） |
| `docs/design/stage0-perf-2x-baseline-plan.md` | G0-6 的口径与 2.x 基线的**隔离方案**（⏳ **待用户拍板**） |
| `docs/design/stage0-raw-representation-matrix.md` | **原始表示差异清单**（G0-2）—— 四种表示 × 平台的原生格式/读法/写法/独占语义 |
| `docs/design/stage1-entry-plan.md` | **阶段 1 入口方案**（阶段 0 收尾清单 + 可并行的起步动作） |
| `Scripts/stage0/` | G0-1 的人工测试 helper（按 `ax`/`window`/`clipboard`/`ime`/`color` 分目录 + `build.sh` + `README.md`） |
| `tools/stage0-wayland-probe/` | Wayland data-control **独立**探针（`README.md` 写死了「arboard 实际后端 = 不可观测」的判据） |
| `docs/design/ui-lock-contract.md` | 应用锁语义契约（锁定态可见性，与令牌正交） |
| `Scripts/frozen-design-candidates.json` | 冻结候选清单（sha256 锚定） |
| `Scripts/measure-token-contrast.py` | 令牌守卫（WCAG 实测 + 文档同步） |
| `Scripts/lint-main-window-layout.py` | 版式守卫（**已冻结**） |
| `Scripts/stage0-corpus.py` | 性能语料生成器 / 校验器（`verify` = 机器可校验的 hash 契约） |
| `Scripts/stage0-bench.py` | 性能基线采集器（采集口径 + 原始输出 + `not_measured`） |
| `Scripts/stage0/lockscreen-helper.sh` | G0-1 第 8 项人工测试 helper（判据 A，退出码可机读） |
| `fixtures/perf-10k/` | 10K 性能语料的**契约**（`manifest.json` + `files.sha256`；语料本体不入库） |
