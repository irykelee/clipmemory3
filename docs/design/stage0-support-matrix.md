# 阶段 0 支持矩阵（G0-5 / G0-6）

> **本文件的唯一事实源地位**：阶段 0 的「哪个平台能做到什么」以此为准。
> 总纲 §7 的 G0-5 / G0-6 两道门引用本文件。
>
> ⚠️ **读写纪律**：
> 1. **「实测」与「计划」严格分列**，不得把计划项写进实测列。
> 2. 每条实测项必须能指到**原始输出**（探针 JSON / CI artifact / 本机命令）。
> 3. 数字是**实测当次的快照**，不是承诺；环境一变就重测并更新本文件。
> 4. **「未验证」不是「不支持」** —— 未验证表示证据不足，不得据此宣称能力具备或缺失。

## 0. 采集口径

| 项 | 值 | 来源 |
|---|---|---|
| 探针实现 | `tools/stage0-probe`（默认**只读**，不改动用户剪贴板） | 本仓 |
| 剪贴板层 | `arboard` 3.7.0（Linux 侧默认仅 X11） | `Cargo.lock` |
| 探针输出 | 仅元数据与长度，**不含剪贴板内容** | `core::ProbeReport::to_json` |
| 写回验证方式 | **哨兵值往返**：写入已知字符串 → 读回比对 → 恢复原内容（**文本与图片分别备份**，恢复结果由 `restore_ok` 字段暴露） | `platform/common/src/lib.rs` |
| 性能语料 | 固定种子**确定性生成**；入库的是**契约**（`manifest.json` + `files.sha256`），语料本体可重建、不入库 | `Scripts/stage0-corpus.py` · [`../../fixtures/perf-10k/`](../../fixtures/perf-10k/) |
| 性能采集口径 | 硬件/OS/构建 profile/工具链/语料 hash/条目数/图片总量/原始命令输出全部落进机器可读 JSON；测不到的指标进 `not_measured` 并写明原因 | `Scripts/stage0-bench.py` |

> **为什么用哨兵值而不是「写回刚捕获的内容」**：后者在剪贴板为空时必然失败
> （无内容可写回），且无法区分「写回能力不可用」与「恰好没内容」⇒ CI 里剪贴板恒为空，
> 写回路径将**永远得不到真正验证**。哨兵值把「写-读链路」与「剪贴板原有状态」解耦。
>
> ⚠️ **备份必须类型感知**：只备份文本时，图片剪贴板会被 `clear()` **永久销毁**
> （2026-11-15 实测复现并已修）。⇒ 现在文本与图片分别备份，恢复失败**响亮报错**
> （`restore_ok: false` + `error` 字段），不允许静默吞掉。

## 1. 实测结果（本机 macOS）

> **采集环境（原始事实）**
>
> | 项 | 值 |
> |---|---|
> | OS | macOS 27.2.1 (Build 26B131) |
> | 架构 | arm64（Apple M4，10 核） |
> | 内存 | 24 GiB |
> | 工具链 | rustc 1.100.0 / cargo 1.100.0（`rust-toolchain.toml` 钉死） |
> | 构建配置 | `dev`（未优化）；release profile 见根 `Cargo.toml` |
> | 依赖 | `arboard` 3.7.0（`Cargo.lock` 钉死） |
> | 采集时间 | 2026-11-13 |

| 能力 | 结果 | 原始数据 | 备注 |
|---|---|---|---|
| 剪贴板可读（初始化） | ✅ 可读 | `clipboard_readable: true`，`init_us ≈ 1685–3568` | 探针只读模式 |
| 文本捕获 | ✅ 成功 | `content_kind: "text"` 时 `text_len` = 字节数 | 捕获当时剪贴板为空 ⇒ 长度为 0 |
| 图片捕获（读取） | ✅ 接口可用 | `image_len` 字段存在 | ⚠️ 见「已知简化」 |
| 文本写回 + 读回 | ✅ 一致 | `write_back_ok: true`、`roundtrip_ok: true` | 哨兵值往返 |
| 不污染用户剪贴板（文本） | ✅ 已验证 | 预置 34 字节原文 → 跑探针 → 原文一字不差 | 探针结束后恢复原状 |
| 不污染用户剪贴板（图片） | ✅ 已验证 | 5196×2968 PNG（7533687 字节）→ 跑探针 → **sha256 字节级完全一致** | `restore_ok: true`；⚠️ 2026-11-15 曾因备份只覆盖文本而**销毁用户图片**，已修 |
| MSRV 1.85 编译 | ✅ 通过 | `cargo +1.85 build --workspace --locked` → exit 0（13.79s） | edition 2024 的最低版本 |
| MSRV 1.85 测试 | ✅ 通过 | `cargo +1.85 test --workspace --locked` → 5 passed / 0 failed | |
| 依赖链 MSRV | ✅ 全部合规 | 解析包共 **66** 个（含 6 个本仓 crate）⇒ 外部依赖 **60** 个；其中 **44** 个声明了 `rust-version`，**均 ≤ 1.85**；另 **16** 个未声明 ⇒ 由 MSRV job 实跑兜底 | 外部依赖 60 = 66 − 6 |
| Wayland feature 可编译 | ✅ 解析正确 | Linux target 依赖树中 `wl-clipboard-rs` 计数 **2**（未启用时为 **0**） | ⚠️ 只证明**可编译**，不证明 Wayland 桌面上可用 |
| 10K 性能语料（确定性生成） | ✅ 可重建 | `corpus_sha256 = 9a584c4b563b91c33c67a2a43c5e43cd9a384fd36f70af5e6e6e4b745924a313`；**10 000** 条（文本 **9 000** / 图片 **1 000**）；文本字节 **1 996 599**、图片字节 **30 975 380**；长文本条目 **20**、重复条目 **200** | 契约在 [`../../fixtures/perf-10k/`](../../fixtures/perf-10k/)；语料本体由固定种子重建，**不入库**。⚠️ 这两个统计项**从语料内容反算**，不是分支计数 |
| 语料 hash 可机器校验 | ✅ 校验通过 | `python3 Scripts/stage0-corpus.py verify` → **PASS**（1 001 个文件逐个比对 ＋ 内容口径交叉校验） | 已做**五项变异验证**：改内容 hash / 改统计项 / 改 `corpus_sha256` / 删文件条目 / **谎报内容统计项** ⇒ **五项全部报红** |
| 语料加载耗时 | ✅ 27.62 ms | 读 `entries.jsonl`（10 000 行 JSON 解析）+ 遍历 1 000 个图片文件 | release profile；见 [`stage0-perf/2026-11-16/macos-release.json`](stage0-perf/2026-11-16/macos-release.json) |
| 采集器常驻内存（RSS） | ✅ 40 271 872 字节 | 采集器进程把 10K 语料读进内存后的 RSS | ⚠️ **这是采集器（Python）的内存，不是 3.0 应用的常驻内存**（应用尚不存在）⇒ **不得**拿它填 §11「常驻内存」那一栏 |
| 采集器空闲 CPU（10 秒窗） | ✅ 0.0009 % | CPU 时间增量 ÷ 墙钟增量 | ⚠️ **同上一行：这是采集器的空闲 CPU，不是 3.0 应用的**（应用尚不存在，且 §11 要求的是「10 分钟空闲记录」）⇒ **不得**拿它填 §11「空闲 CPU」那一栏。⚠️ 口径上不用 `ps -o %cpu=`（那是「启动至今的平均值」，会被历史负载污染） |
| 剪贴板层 init / capture（release） | ✅ 1 941 / 7 503 µs | 探针只读模式 | ⚠️ **只是剪贴板层**；「冷启动到可查询」需要 core 的搜索链路 ⇒ 尚未采集 |

### 1.1 构建配置与工具链（原始事实）

| 项 | 值 |
|---|---|
| 工具链（开发/CI） | rustc 1.100.0 / cargo 1.100.0 —— `rust-toolchain.toml` 钉死 |
| MSRV | 1.85 —— 根 `Cargo.toml` 的 `rust-version`；CI 用显式 `cargo +1.85` |
| edition | 2024（要求 Rust ≥ 1.85 ⇒ MSRV 由 edition 决定，非随手设定） |
| release profile | `lto = true`、`codegen-units = 1`、`strip = true`（根 `Cargo.toml`） |
| 实测构建配置 | `dev`（未优化）；本节探针数据来自 dev 构建 |
| 依赖锁定 | `Cargo.lock` 入库；CI 全部命令带 `--locked` |
| 性能语料 | 固定种子 `clipmemory3-perf-10k-v1`；生成器 `Scripts/stage0-corpus.py`（自带 SplitMix64 + 自写 stored-deflate PNG ⇒ **跨平台、跨 zlib 实现字节确定**；已实测跨 Python 3.12 / 3.13 / 3.14 生成结果一致）；契约 hash `9a584c4b…a313` |
| 性能采集工具 | `Scripts/stage0-bench.py`；Python **3.14.10**（macOS arm64） |
| 性能基线采集时间 | **2026-11-16**，macOS 27.2.1（Apple M4 / 10 核 / 24 GiB），release profile；原始报告 [`stage0-perf/2026-11-16/macos-release.json`](stage0-perf/2026-11-16/macos-release.json) |


**探针原始输出（只读模式）**

> ⚠️ **口径**：本机 macOS 的 `get_text()` 对「空字符串」返回 `Ok("")` ⇒
> `content_kind = "text"`、`text_len = 0`；若剪贴板**从未被写入过任何内容**，
> 则返回 `Err` ⇒ `content_kind = "empty"`。
> 下方这份 JSON 记录的是**剪贴板从未被写入过**时的状态。

```json
{
  "platform": "macos",
  "display_server": "aqua",
  "clipboard_readable": true,
  "content_kind": "empty",
  "text_len": 0,
  "image_len": 0,
  "init_us": 3568,
  "capture_us": 9066,
  "write_back_attempted": false,
  "write_back_ok": null,
  "roundtrip_ok": null,
  "error": null,
  "unverified": ["全局热键（Carbon → SwiftUI 菜单命令）", "先前焦点恢复", "自动回贴（写回 + 模拟 ⌘V）", "Keychain 生物识别 ACL"]
}
```

**探针原始输出（写回模式）**

```json
{
  "platform": "macos",
  "display_server": "aqua",
  "clipboard_readable": true,
  "content_kind": "empty",
  "text_len": 0,
  "image_len": 0,
  "init_us": 2761,
  "capture_us": 6083,
  "write_back_attempted": true,
  "write_back_ok": true,
  "roundtrip_ok": true,
  "error": null,
  "unverified": ["全局热键（Carbon → SwiftUI 菜单命令）", "先前焦点恢复", "自动回贴（写回 + 模拟 ⌘V）", "Keychain 生物识别 ACL"]
}
```

## 2. 三平台矩阵（证据状态）

> **「证据状态」是本表的关键列**，禁止把「未验证」写成「支持」或「不支持」。

| 能力 | macOS | Windows | Linux (X11) | Linux (Wayland) |
|---|---|---|---|---|
| 剪贴板读取 | ✅ 实测（本机） | ✅ 实测（CI） | ✅ 实测（CI） | ⛔ 未覆盖 |
| 文本写回往返 | ✅ 实测（本机） | ✅ 实测（CI） | ✅ 实测（CI） | ⛔ 未覆盖 |
| 图片读取 | ✅ 接口可用 | ⏳ 接口可用，未取到图片样本 | ⏳ 同左 | ⛔ 未覆盖 |
| 图片原样写回 | ⚠️ 已知简化（见下） | ⚠️ 同左 | ⚠️ 同左 | ⛔ 未覆盖 |
| 全局热键 | ⛔ 未验证 | ⛔ 未验证 | ⛔ 未验证 | ⛔ 未验证 |
| 先前焦点恢复 | ⛔ 未验证 | ⛔ 未验证 | ⛔ 未验证 | ⛔ 未验证 |
| 自动回贴（模拟按键） | ⛔ 未验证 | ⛔ 未验证 | ⛔ 未验证 | ⛔ 未验证 |
| 系统密钥库（Keychain/DPAPI/Secret Service） | ⛔ 未验证 | ⛔ 未验证 | ⛔ 未验证 | ⛔ 未验证 |
| 生物识别 ACL | ⛔ 未验证 | ⛔ 未验证 | ⛔ 未验证 | ⛔ 未验证 |
| 焦点恢复 / 多显示器 | ⛔ 未验证 | ⛔ 未验证 | ⛔ 未验证 | ⛔ 未验证 |
| 10K 语料搜索性能 | ⛔ 未开始 | ⛔ 未开始 | ⛔ 未开始 | ⛔ 未开始 |

图例：✅ 已实测 ／ ⏳ 有 CI 覆盖、结果待回收 ／ ⛔ 未覆盖 ／ ⚠️ 有已知限制

### 2.1 三平台 CI 探针实测（G0-2 的硬证据）

> **来源**：CI run `43713742819`（commit `3ae5e5f`），6 个 job 全绿
> （lint / MSRV / Wayland 编译性 / probe×3）。
> 探针 JSON 作为 artifact 上传（`stage0-probe-<label>`）。
> ⚠️ 该 run 的 CI 校验脚本带**硬断言**（`clipboard_readable` / `write_back_ok` /
> `roundtrip_ok` / `restore_ok` 均为 `true`，`error is None`）
> ⇒ 探针能力若退化，CI **会当场报红**，而不是上传一份没人看的 artifact。

| 平台 | `display_server` | `clipboard_readable` | `write_back_ok` | `roundtrip_ok` | `restore_ok` | `error` |
|---|---|---|---|---|---|---|
| Linux | `x11` | ✅ true | ✅ true | ✅ true | ✅ true | `null` |
| macOS | `aqua` | ✅ true | ✅ true | ✅ true | ✅ true | `null` |
| Windows | `Windows 桌面合成器` | ✅ true | ✅ true | ✅ true | ✅ true | `null` |

三平台均实测：**剪贴板可读 → 写入哨兵 → 读回内容一致 → 恢复原状**。

⚠️ **这三条不等于 G0-2 通过**，理由：
1. CI runner 的剪贴板为空 ⇒ **图片路径未真正跑到**；
   ⚠️ **口径说明**：`content_kind` 在空剪贴板下**依平台而异** ——
   Windows / Linux runner 的 `get_text()` 返回 `Err` ⇒ `content_kind = "empty"`；
   本机 macOS 上若剪贴板曾被写入过**空字符串**，`get_text()` 返回 `Ok("")`
   ⇒ `content_kind = "text"` 且 `text_len = 0`。
   两者都表示「没有内容」，但**字段值不同** ⇒ 读 CI JSON 时不要据此推断差异。
2. `text_len` 均为 0 ⇒ 文本捕获的是「空」这一状态，非真实文本样本；
3. G0-2 还要求「**原始表示差异有清单**」（富文本 / HTML / 文件列表如何表示）
   ⇒ 该清单尚未产出。
⇒ **G0-2 当前状态：部分完成。**

### 2.2 G0-1（macOS 2.x 现状冒烟）的未验证项、原因与风险（2026-11-16）

> 明细与逐步证据见 [`stage0-macos-smoke-checklist.md`](stage0-macos-smoke-checklist.md)
> 与 [`stage0-smoke/2026-11-16/`](stage0-smoke/2026-11-16/)。
> 判定：**2 项完整 PASS（6 IME、10 深色模式）/ 5 项部分 / 1 项 N/A（2 无回贴）/ 2 项 SKIPPED（8、9）** ⇒ G0-1 仍「未满足」（**第 8 项待补做**；第 9 项已按 §2.3 口径登记为迁移约束，不构成阻塞）。

**⇒ 对阶段 1 选型最关键的一条（本轮实测得出）**

- **2.x 没有「回贴」能力**：全仓无回贴实现、全仓无 `CGEvent`（从不向别的 App 模拟按键），
  条目行的动作是 `onCopyWithFeedback`（选中即复制，用户自己按 ⌘V）。
  ⇒ 总纲 §7 的 **G0-3**「三平台均验证全局热键、**先前焦点恢复、回贴**」里，
  「先前焦点恢复 + 回贴」**不是从 2.x 继承，而是 3.0 的新增需求** ——
  而它恰好是跨三平台**难度最高**的一条（Windows 需模拟 ⌘V；Linux/Wayland 各不相同）。
  ⇒ 建议在阶段 1 **单独立项**（定义回贴语义 / 焦点恢复契约 / 失败降级），不要混进「三平台能力验证」。
- **入口分工（与清单描述不同）**：⌘⇧V ⇒ **主窗口**；**点状态栏图标** ⇒ **QuickBar**。
  ⇒ 3.0 定义「一键唤起」时按实际分工设计，不要照抄清单原文。
- **角标语义**：状态栏红色角标 = **超保留期待清理数**（本机 91；侧栏回收站 101 是总数）。
  ≥20 即不自动删 ⇒ 点击图标会先弹删除确认（ID-CRASH-0035）⇒ 3.0 必须保留这个可见交互。

| 项 | 未验证的子项 | 原因 | 风险（对 3.0 的影响） |
|---|---|---|---|
| 1 全局热键 | 真实键位冲突时的**提示**；冲突只有日志 | 需另一 App 占住 ⌘⇧V | ⚠️ **中**：3.0 换框架后热键注册与冲突提示都要重做；2.x 的冲突提示**缺「用户可见」** ⇒ 这条要在 3.0 补上 |
| 2 先前焦点恢复 | —— | **N/A**：2.x 无回贴 | ⚠️ **高**：见上 ⇒ 3.0 的新增需求，不是继承 |
| 3 菜单栏 | 拖拽行为 | 无自动判据 | 🟡 **低**：状态栏项已实证；2.x 本来就没有右键菜单 |
| 4 自动更新 | 下载段 / 安装段 | 破坏性，本次明确不执行 | 🟡 **低**：检查段已实证；3.0 大概率改用 Tauri updater ⇒ 等于要重测 |
| 5 权限 | 撤销授权后的表现 | 需人工撤销 | ⚠️ **中**：3.0 换框架后权限模型与降级可见性都要重设计 |
| 6 IME | —— | 已全部实测 | ✅ **低**：组合态端到端实测通过 ⇒ 捕获链路在 2.x 是可靠的；3.0 换剪贴板实现后要重测 |
| 7 辅助功能 | VoiceOver 实际朗读；焦点顺序 | AX 树能读标签，但朗读要人听 | ⚠️ **中**：2.x 的 AX 标签**实测齐全**（是真实投入）⇒ 3.0 换框架后这层**要重建**，不能假设白捡 |
| 8 锁屏唤醒 | 全部 | 锁屏会打断使用者会话 | ⚠️ **中**：3.0 换密钥层后锁屏/唤醒的密钥与热键重注册必须重测 |
| 9 多显示器 | 全部 | 本机只有一块屏 | 🟡 **低**：3.0 窗口定位要重写；2.x 也没留下运行时基线 |
| 10 深色模式 | —— | 已全部实测 | ✅ **低**：跟随系统 + 独立开关 + 分色基线齐备 |

### 2.3 复核发现与证据可复现性缺口（2026-11-16）

> 本节三条发现均由**独立回源复核**（读本仓源码 / 读 `arboard` 3.7.0 源码）得出，**不是照抄结论**。

**① G0-2 的图片路径是「代码缺口」，不是硬件缺口。**

- 证据：本机**只读**跑探针（**未改动剪贴板**）→ `content_kind: "image"`、`image_len: 24620544`
  ⇒ **macOS 图片捕获本地实测可用**。
  ⚠️ 这是**采集当次的快照**（2026-11-16 12:49，取决于当时剪贴板里正好有一张图）
  ⇒ **换个时点重跑可能得到不同的 kind/长度**（剪贴板内容变了就是不同的值）。
  **可复现的断言是结构性的**：`capture()` 在 `get_image()` 成功时置 `ContentKind::Image`
  并填 `image_len`（`platform/common/src/lib.rs` 的 `capture()`）⇒ 该分支**存在且可达**；
  而**不可复现**的是那对具体数字 —— 谁都不能保证自己剪贴板里当时有那张图。
- 但 `platform/common/src/lib.rs` 的 `enum Payload` **只有 `Text(String)` 一个变体**
  ⇒ `ClipboardPort::write_back()` **没有图片写回分支**。
- ⇒ §5 原写的「补图片样本」**低估了工作量**：需要 ① 给 `Payload` 加 `Image` 变体
  ② 实现图片写回往返 ③ 让探针在**图片**剪贴板上跑写回往返。
- ⇒ 那套**类型感知的备份/恢复**逻辑（`run_probe` 里按原类型写回）**可直接复用**，不需重写。

**② G0-5 的探针存在「静默回退 X11」的假绿风险 —— 实测前必须先补判据。**

- 探针的 `display_server` 由 `detect_display_server()` 得出，而它**只看 `WAYLAND_DISPLAY`
  环境变量是否存在**（`platform/common/src/lib.rs`）。
- 而 `arboard` 3.7.0 `src/platform/linux/mod.rs` 的 `Clipboard::new()`：
  `WAYLAND_DISPLAY` 存在但 Wayland data-control 初始化失败 ⇒ **静默回退 X11**（只记一条 `log::warn!`）。
  ⚠️ **这条 warn 只在 `wayland-data-control` feature 启用时才有** ——
  该 feature **不是 arboard 的默认 feature**（默认是 `image-data`）；
  未启用时 arboard **连尝试 Wayland 都不尝试、直接走 X11，连 warn 都没有**
  ⇒ **两种情形下探针的报告值都可能与实际后端背离**。
- 且 `arboard` 的后端枚举是 `pub(crate)`，`lib.rs` **无任何公开的后端查询 API**
  ⇒ **探针报 `"display_server": "wayland"` 时，无法证明 arboard 真的用了 Wayland**。
- CI 的 `wayland-feature-check` job **只断言 feature 被编入依赖树**
  （它自己的注释就写着「只验证 Wayland 后端能编译」），**不保证运行时被启用**
  ⇒ 两个 job 叠加也证明不了运行时后端。
- ⇒ **判据必须能证伪**：在**关闭 XWayland** 的 Wayland 会话上跑 ⇒ `DISPLAY` 不存在
  ⇒ X11 回退**物理上不可能成功** ⇒ 探针成功即证明走了 Wayland。
- ⚠️ 若测试环境开着 XWayland（`DISPLAY` 存在 ⇒ 回退路径**必然可达**）
  ⇒ **不得**声称「已验证该后端」，应如实记「无法证明用了 Wayland」。
- ⚠️ 本条说的是**观测手段有洞**，**不是**「Wayland 不可用」—— 两者不可混。

**③ 「原始表示差异清单」当前探针产不出来。**

- `core::ContentKind` 只有 `Text / Image / Empty` ⇒ 报告不了 HTML 与文件列表。
- 而 `arboard` 的 `Clipboard::get()` 提供 `text() / image() / html() / file_list()` 四种
  ⇒ **清单能测，只是探针没做**。
- ⇒ 要产出 G0-2 要的清单（富文本 / HTML / 文件列表如何表示），
  需扩 `ContentKind` 并在探针里枚举四种原生表示。

**④ 证据可复现性缺口：G0-1 的人工测试 helper 全部在 `/tmp`，不入库。**

- 2026-11-16 那一轮 G0-1 的全部人工测试工具都写在 `/tmp/g18-smoke/`
  （**80 个文件 = 30 个源码/脚本 + 50 个编译产物与输出**），**一个都没入库**
  ⇒ 下一轮无法复现，也无法复核它们各自到底做了什么。
- 涉及的源码：`pbtool` / `pbtypes`（剪贴板类型探测）、`axdump` / `axfields` / `axfocus` /
  `axfront` / `axprobe` / `axrows` / `axrows2` / `axwin` / `axtest` / `axprompt`（AX 树与焦点）、
  `winlist` / `winshot`（窗口枚举与截图）、`cgall` / `cgwin` / `raise`（窗口与 CGEvent）、
  `im` / `imlist` / `imsrc` / `imsrc2`（输入法）、`ime_test.sh` / `ime_strict.sh`（IME 组合态端到端）、
  `syscolor` / `syscolor2` / `syscolor3`（系统语义色）、`cap_test.py` / `restore.swift` /
  `pxdiff.swift`（截图像素比对与剪贴板还原）、`lockscreen-helper.sh`（第 8 项）。
- ✅ **本轮已修一处**：`lockscreen-helper.sh` 入库到
  [`../../Scripts/stage0/lockscreen-helper.sh`](../../Scripts/stage0/lockscreen-helper.sh)
  （第 8 项要补做 ⇒ 必须可复现）；标记目录从硬编码 `/tmp/g18-smoke`
  改为 `${TMPDIR:-/tmp}/clipmemory3-g18`（可用 `CLIPMEMORY_G18_DIR` 覆盖）；
  `check` 模式补了**可机读的退出码**：`0` = 标记仍在 ⇒ 本项**可判定**；
  `2` = 剪贴板为空 ⇒ **不可判定**；`3` = 被其它内容覆盖 ⇒ **不可判定**；`1` = 用法错误。
- ⛔ **其余 helper 仍未入库**（存量缺口，待授权补齐；见 §5「下一步」）。

## 3. 已知简化与限制（**必须随结果一起读**）

1. **图片往返已可用，但**字节级**不保证与剪贴板原生表示一致。**
   ⚠️ **此处原描述有误，已于 2026-11-15 订正**：先前写的是「`arboard` 的 `get_image()`
   返回编码后的 PNG/TIFF，不是 RGBA ⇒ 图片无法原样写回」—— **这是错的**。
   实测与源码核对：`arboard` 三个平台后端都把图片**解码成原始 RGBA8** 再返回
   （`arboard-3.7.0/src/platform/osx.rs:241`、`windows.rs:213`、
   `linux/x11.rs:1055`、`linux/wayland.rs:201`，均为 `into_rgba8()`）。
   实测佐证：一张 5196×2968 的 PNG 放进剪贴板，探针报 `image_len = 61686912`
   = 5196 × 2968 × 4 ⇒ 正是 RGBA 原始像素长度（PNG 文件本身仅 7533687 字节）。
   ⇒ `set_image` 是公开 API ⇒ **图片往返完全可行**，探针已在跑（见 §1 的 `restore_ok`）。

   ⇒ **真正的差异是原生表示三平台不同**（macOS TIFF / Linux PNG / Windows DIBV5）：
   `arboard` 读出统一为 RGBA8、写回按平台重新编码
   ⇒ **像素级**一致，但**字节级**与原生表示不一致。
   ⇒ 对产品的影响：G0-2 的「原始表示差异清单」应记录**各平台原生表示与编码**，
   而不是「图片写回不可行」。若 3.0 需要字节级保真（如同一张图跨平台搬运），
   阶段 1 需自建编解码路径或改用平台原生 API。

2. **Linux Wayland 不在 CI 覆盖范围（G0-5 未满足）。**
   - `arboard` 3.7.0 的 Linux 后端**默认只编译 X11**；Wayland 需显式启用
     `wayland-data-control` feature。
   - 该 feature 初始化失败时，arboard **静默回退到 X11**
     （源码：`arboard-3.7.0/src/platform/linux/mod.rs`）。
     ⇒ 「Linux 探针通过」**不能**读作「Wayland 通过」。
   - CI 中的 `wayland-feature-check` job **只验证 Wayland 后端能编译**，
     **不验证它在真实 Wayland 桌面上可用** ⇒ 该 job 绿 ≠ G0-5 通过。
   - ⇒ **G0-5 的 Wayland 半边必须在真实 Wayland 桌面（如 GNOME/KDE Wayland 会话）
     另行实测**，且需分别记录桌面环境与窗口系统，不得写「Linux 已支持」的笼统结论。
   - ⚠️ **探针的 `display_server` 字段是「环境变量推断」，不是 arboard 的实际后端**
     （详见 §2.3 ②）⇒ **探针报 `"wayland"` 本身不构成 Wayland 已用的证据**；
     真实桌面实测时必须按 §2.3 ② 的判据（关掉 XWayland 让回退不可达）取证。

3. **CI 无法验证的项**：焦点恢复、模拟按键回贴、生物识别 ACL、桌面集成、
   锁屏唤醒、多显示器、深色模式 ⇒ 需真实桌面实测补齐。

4. **探针只读模式才是本机交互验证的默认路径**；写回模式会短暂改动剪贴板
   （写入哨兵后恢复原内容）。在用户机器上跑写回模式前应先告知。

## 4. 复现方式

```bash
# 只读探测（不改动剪贴板）—— 本机交互验证用这个
cargo run --bin stage0-probe

# 写回往返（会短暂写入哨兵值，随后恢复原内容）
cargo run --bin stage0-probe -- --write-back

# CI：矩阵探针（三平台）+ Wayland feature 编译性 + lint + MSRV
#   见 .github/workflows/stage0.yml
#   探针 JSON 作为 artifact 上传（stage0-probe-<label>）
```

## 5. 下一步（对应 G0-1…G0-6 未完成项）

| 门 | 状态 | 待补 | 责任路径 |
|---|---|---|---|
| G0-1 | ⚠️ **未满足**（2026-11-16 已执行：2 项完整 PASS / 5 项部分 / 1 项 N/A / 2 项 SKIPPED） | **过门口径已定死（2026-11-16 用户拍板）**：「PASS **或** 已登记迁移约束」⇒ 可结案，**SKIPPED 不再一票否决**。⇒ 第 **9** 项（多显示器）**登记为迁移约束**（本机单屏 ⇒ 硬件不具备，非「没测」；风险 🟡 低；兜底：阶段 3 的 **G3-2 会重验多显示器**，且 3.0 窗口定位要重写、2.x 无运行时基线可依赖）⇒ 剩余只有第 **8** 项（锁屏唤醒）待补做 | 第 8 项：helper 已入库 [`../../Scripts/stage0/lockscreen-helper.sh`](../../Scripts/stage0/lockscreen-helper.sh)（**判据 A**：先判剪贴板有没有保住标记，才谈 App 丢没丢复制）；证据 `stage0-smoke/2026-11-16/`；未验证项与风险见 §2.2，**过门口径与第 9 项登记见本节 G0-1 行与文末「G0-1 过门口径」块、清单 §2.1**；helper 缺口见 §2.3 ④ |
| G0-2 | ◐ 部分完成 | 三平台**文本**捕获/写回已由 CI 实测（见 §2.1）；仍需：① **图片路径的真实样本** —— ⚠️ **这是代码缺口，不是硬件缺口**（`enum Payload` 只有 `Text` ⇒ 无图片写回分支；macOS 图片捕获本地已实测可用 ⇒ 详见 §2.3 ①）② **原始表示差异清单**（富文本 / HTML / 文件列表如何表示）—— ⚠️ **当前探针结构上产不出**（`ContentKind` 只有 Text/Image/Empty；`arboard` 已提供 `html()`/`file_list()` ⇒ 能测，只是没做；详见 §2.3 ③） | ① 给 `Payload` 加 `Image` 变体并实现图片写回往返（类型感知的备份/恢复可复用）；② 扩 `ContentKind` 并在探针里枚举四种原生表示 |
| G0-3 | ⛔ 未完成 | 三平台热键 / 焦点恢复 / 回贴；copy-only 降级可见性 | 本机 + Windows/Linux 实机。⚠️ 「先前焦点恢复 + 回贴」是 **3.0 新增需求**（2.x 全仓无回贴、无 `CGEvent`）⇒ 阶段 1 建议单独立项 |
| G0-4 | ⛔ 未完成 | 密钥库锁定/解锁/不可用/权限撤销四条路径 | 阶段 1 起，随各平台密钥层实现 |
| G0-5 | ⛔ **未满足** | **真实 Wayland 桌面**单独矩阵（CI 的 Wayland job 只证明可编译） | 需 Wayland 实机 / VM。⚠️ **实测前先补判据**：探针的 `display_server` 是**环境变量推断**，不是 arboard 实际后端（§2.3 ②）⇒ 须在**关闭 XWayland** 的会话上测（回退不可达 ⇒ 成功即证明）；开着 XWayland 则只能记「无法证明用了 Wayland」 |
| G0-6 | ◐ 部分完成 | ✅ **已落**：10K 性能语料（固定种子、确定性生成、`corpus_sha256` **机器可校验**，五项变异验证全报红，含**内容口径交叉校验**）+ 一次性能基线（硬件/OS/profile/工具链/语料 hash/原始输出俱全，见 §1.1 与 [`stage0-perf/2026-11-16/`](stage0-perf/2026-11-16/)）；⏳ **仍缺 —— 全部是「应用级」基线**：**常驻内存**、**空闲 CPU**（§11 要求「10 分钟空闲记录」）、冷启动到可查询、10K 插入、单条保存 P95、搜索 P95、列表滚动帧时间、安装包体积（**core 尚无 storage/search 链路 ⇒ 当前无可测对象**；本轮测到的 RSS / 空闲 CPU 是**采集器**的，不是 3.0 应用的 ⇒ **不得**拿来填 §11 那两栏） | core 最小可运行链路落地后重采（属阶段 1，**等用户授权**）。语料侧随时可重采：`python3 Scripts/stage0-bench.py measure` |
| — | ⚠️ **证据可复现性缺口（跨门）** | G0-1 的人工测试 helper **全部在 `/tmp/g18-smoke/`**（80 个文件）⇒ **一个都没入库**，下一轮无法复现 | 本轮已入库 1 个（`lockscreen-helper.sh`）；**其余 29 个源码脚本待授权补齐**（§2.3 ④） |

> ⚠️ **G0-5 当前状态：未满足。** 在真实 Wayland 桌面验证完成前，
> 不得在任何文档或对外材料中宣称「3.0 支持 Linux Wayland」。
> 且实测时必须按 §2.3 ② 的判据取证 —— **探针报 `"display_server": "wayland"` 本身不算证据**。

> ⚠️ **G0-1 过门口径（2026-11-16 用户拍板）**：「PASS **或** 已登记迁移约束」⇒ 可结案，
> **SKIPPED 不再一票否决**。第 **9** 项（多显示器）已登记为迁移约束，
> 第 **8** 项（锁屏唤醒）补做完成后 G0-1 即可结案 ⇒ **在此之前状态仍是「未满足」**。
> （口径已定 ≠ 已过门 —— 这两件事在台账上必须分开记。）
