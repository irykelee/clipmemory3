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
| 写回验证方式 | **哨兵值往返**：写入已知字符串 → 读回比对 → 恢复原内容（**四种原生表示分别备份**，恢复结果由 `restore_ok` 字段暴露） | `platform/common/src/lib.rs` |
| ⚠️ **恢复的能力边界** | `arboard` 的写回是**独占式**的 ⇒ **多表示并存时只能恢复一组**，其余**必然被丢弃**。⇒ 探针现在会**如实报失败**（`restore_ok = false` + `error` 列出丢了哪几种），**不再**把「恢复了一组」说成「恢复了原剪贴板」 | `platform/common/src/lib.rs` 的 `restore_original` / `dropped_representations` / `RestoreSink`（写回抽象 ⇒ 关键分支**可单测**，不碰真实剪贴板） |
| 性能语料 | 固定种子**确定性生成**；入库的是**契约**（`manifest.json` + `files.sha256`），语料本体可重建、不入库 | `Scripts/stage0-corpus.py` · [`../../fixtures/perf-10k/`](../../fixtures/perf-10k/) |
| 性能采集口径 | 硬件/OS/构建 profile/工具链/语料 hash/条目数/图片总量/原始命令输出全部落进机器可读 JSON；测不到的指标进 `not_measured` 并写明原因 | `Scripts/stage0-bench.py` |
| 原始表示枚举 | 探针**连做四次** `get()`，逐项报告四种原生表示（`text` / `html` / `image` / `file_list`），**固定顺序**；只报长度与条目数，**不含内容** | `platform/common/src/lib.rs` · `core::RepresentationProbe` |
| 原始表示差异清单 | 逐平台的原生格式 / 读法 / 写法 / 共存与独占语义，**实测与源码依据分列** | [`stage0-raw-representation-matrix.md`](stage0-raw-representation-matrix.md) |

> **为什么用哨兵值而不是「写回刚捕获的内容」**：后者在剪贴板为空时必然失败
> （无内容可写回），且无法区分「写回能力不可用」与「恰好没内容」⇒ CI 里剪贴板恒为空，
> 写回路径将**永远得不到真正验证**。哨兵值把「写-读链路」与「剪贴板原有状态」解耦。
>
> ⚠️ **备份必须类型感知**：只备份文本时，图片剪贴板会被 `clear()` **永久销毁**
> （2026-11-15 实测复现并已修）。⇒ 现在**四种原生表示分别备份**，恢复失败**响亮报错**
> （`restore_ok: false` + `error` 字段），不允许静默吞掉。
>
> ⚠️⚠️ **但「恢复」在多表示并存时做不到完整**（2026-11-16 独立核验实测复现）：
> `arboard` 的 `set_*` 每次都**独占**剪贴板 ⇒ 原剪贴板**同时**带文本与图片时，
> 恢复只能写回一组，**另一种被永久丢弃**（macOS 实测：文本 + TIFF 并存 ⇒ 图片被销毁）。
> ⇒ 现在探针**不再**把它报成成功：`restore_ok` 置 `false`，
> `error` 明写「原剪贴板同时存在 N 种原生表示……其余（X）已被丢弃、无法恢复」。
> ⇒ ⚠️ 这是 `arboard` 的**语义限制**，不是探针的 bug —— 但**用户内容被吃掉必须响亮**。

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

| 平台 | `display_server` | `clipboard_readable` | `write_back_ok` | `roundtrip_ok` | `image_roundtrip_ok` | `restore_ok` | `error` |
|---|---|---|---|---|---|---|---|
| Linux | `x11` | ✅ true | ✅ true | ✅ true | ⏳ 待本轮 CI | ✅ true | `null` |
| macOS | `aqua` | ✅ true | ✅ true | ✅ true | ✅ true（本机实测） | ✅ true | `null` |
| Windows | `Windows 桌面合成器` | ✅ true | ✅ true | ✅ true | ⏳ 待本轮 CI | ✅ true | `null` |

⚠️ **上表的 `image_roundtrip_ok` 列是 2026-11-16 那一轮 CI 的数据** ——
那一轮的探针**还没有图片往返路径**（`enum Payload` 只有 `Text`）
⇒ 该列在本轮之前**不存在**，不是「测过且通过」。
本轮补上后，CI 的 `probe` job 已把 `image_roundtrip_ok` **升级为硬断言**
（必须为 `true`，否则 job 直接红）⇒ 见下方「本轮新增的机器断言」。

**本轮新增的机器断言**（CI `probe` job 的校验脚本，2026-11-16 起）：

| 断言 | 拦住什么退化 |
|---|---|
| `image_roundtrip_ok is True` | 图片写回路径坏掉（**与文本往返是两条独立证据** —— 文本绿不代表图片绿） |
| `representations` 恰好 **4** 项 | 某种原生表示漏测 |
| `representations` 的 `kind` 顺序固定为 `text/html/image/file_list` | 顺序漂移 ⇒ 跨平台逐行对照失效 |
| 每项的键集合**恰好**是 `{kind, present, len, item_count, error}` | 任何内容字段混进报告（隐私硬约束） |

⇒ 这四条断言**已做变异验证**：改 `image_roundtrip_ok` / 减一项 / 换顺序 / 改名 /
塞 `text` 字段 / 塞 `content` 字段 / 把 `len` 变字符串 / 把 `present` 变字符串
⇒ **8 项变异全部报红**。

三平台均实测：**剪贴板可读 → 写入哨兵 → 读回内容一致 → 恢复原状**。

⚠️ **这三条不等于 G0-2 通过**，理由：
1. CI runner 的剪贴板为空 ⇒ **「用户真实内容」的捕获路径未真正跑到**；
   ⚠️ **口径说明**：`content_kind` 在空剪贴板下**依平台而异** ——
   Windows / Linux runner 的 `get_text()` 返回 `Err` ⇒ `content_kind = "empty"`；
   本机 macOS 上若剪贴板曾被写入过**空字符串**，`get_text()` 返回 `Ok("")`
   ⇒ `content_kind = "text"` 且 `text_len = 0`。
   两者都表示「没有内容」，但**字段值不同** ⇒ 读 CI JSON 时不要据此推断差异。
2. `text_len` 均为 0 ⇒ 文本捕获的是「空」这一状态，非真实文本样本；
3. G0-2 还要求「**原始表示差异有清单**」（富文本 / HTML / 文件列表如何表示）
   ⇒ ✅ **本轮已产出**：[`stage0-raw-representation-matrix.md`](stage0-raw-representation-matrix.md)
   （含逐平台原生格式 / 读法 / 写法 / 共存与独占语义，**实测与源码依据分列**）。

**⇒ 本轮（2026-11-16 续）G0-2 的进展**：
① `enum Payload` 已加 `Image` 变体并实现图片写回往返 ⇒ `image_roundtrip_ok` 字段上线，
   且在 CI 里是**硬断言**；
② `core::ContentKind` 已扩为 **四种原生表示 + 空**（`Text` / `Html` / `Image` / `FileList` / `Empty`），
   探针**连做四次 `get()`** 逐项枚举四种表示（固定顺序）⇒ 机器可读；
③ 「原始表示差异清单」已产出（见上）。
⚠️ **仍缺**：**用户真实内容**（真实富文本 / 真实文件列表 / 真实大图）的三平台实测样本
⇒ G0-2 仍判「部分完成」，但**两个代码缺口已闭合**（不再有「探针结构上产不出清单」的问题）。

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

**✅ 本轮已闭合（2026-11-16 续）**：
① `Payload` 现有 `Text` / `Html` / `Image` / `FileList` 四个变体；
② `write_back()` 四个分支齐全；
③ 探针写回模式新增**图片哨兵往返**（2×2 不透明 RGBA → 捕获 → 写回 → 读回**逐字节**比对），
   字段 `image_roundtrip_ok`，并在 CI 里是**硬断言**；
④ 备份/恢复从「文本 + 图片」扩到**四种原生表示全部备份**
⇒ 单一表示的剪贴板（纯文本 / 纯图片 / 纯文件列表 / 纯 HTML）**都能完整恢复**。
⚠️ **但多表示并存时恢复不了完整** —— `arboard` 的 `set_*` 是**独占式**的
（详见 §0「恢复的能力边界」）⇒ 探针会**如实报失败**并列出丢了哪几种，
**不再**把「恢复了一组」说成「恢复了原剪贴板」。

⚠️ **顺带查实的一条硬事实（本轮新增）**：`arboard` 的四种 `set_*` 在三个平台上都是
**独占式**的（macOS 显式 `clear()`；Windows `empty()`；X11/Wayland 换 selection owner），
**唯一例外**是 `set_html(html, alt)` 能一次写两种表示
⇒ 总纲 §4.2 规则 5 的「保留原始表示」在多表示共存时**不能靠多次 `set_*` 拼接**
（详见差异清单 §3）。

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

**✅ 本轮已补上「独立探针」（2026-11-16 续）**：新增
[`../../tools/stage0-wayland-probe/`](../../tools/stage0-wayland-probe/)
—— **直接**用 `wl-clipboard-rs`（**已在依赖树里**的那个 0.9.3，不是新依赖）
握手 Wayland data-control，**完全不经过 arboard**。

| 探针 | 测什么 | 能证明什么 |
|---|---|---|
| `stage0-probe`（arboard 版） | arboard 的剪贴板读写链路 | 「arboard 链路可用」——**但不知道它走了哪个后端** |
| `stage0-wayland-probe`（新增） | Wayland data-control 协议本身 | 「Wayland data-control 可用」——**与 arboard 无关** |

⇒ **两个都通过，仍然不能推出「arboard 走了 Wayland」。**

⚠️ **口径已写死在数据层**（不是靠文档里的一句提醒）：

- 独立探针的 JSON 里，`arboard_backend` 字段**恒为** `"UNOBSERVABLE"`
  —— **没有第二条路径可以把它写成别的值**；
- `verdict` 是**枚举**，取值里直接写着「无法证明」/「回退不可达」；
- `x11_fallback_reachable` 是**可判定的事实**（`DISPLAY` 在不在）：
  | 值 | 环境 | 结论 |
  |---|---|---|
  | `true` | XWayland 开着 ⇒ 回退**必然可达** | ⛔ **不得**声称「已验证 arboard 用了 Wayland」⇒ 如实记「无法证明」 |
  | `false` | XWayland 关着 ⇒ 回退**物理上不可能成功** | ✅ 此时跑 `stage0-probe` **成功即证明**走了 Wayland ⇒ **唯一可靠途径** |
- 配套单元测试 `arboard_backend_is_hardcoded_unobservable` 守着这条不变式；
- CI 里**每个 commit** 都在 Linux runner 上跑独立探针，
  断言它**如实报「不是 Wayland 会话」**并以退出码 1 结束
  ⇒ **不许在没有合成器时给出正面结论**（这正是要防的那类假绿）。

⚠️ **本探针的状态（务必连着读）**：
编译（Linux `x86_64-unknown-linux-gnu` 交叉检查 ✅ / macOS ✅ / CI Linux ✅）**全部实测通过**；
但 **对着真实 Wayland 合成器跑从未做过**（本仓没有 Wayland 环境）
⇒ **G0-5 的 Wayland 半边仍未实测**，本探针把「差哪一步」变成了**一条可执行的命令**，
而不是一段散文。

**③ 「原始表示差异清单」当前探针产不出来。**

- `core::ContentKind` 只有 `Text / Image / Empty` ⇒ 报告不了 HTML 与文件列表。
- 而 `arboard` 的 `Clipboard::get()` 提供 `text() / image() / html() / file_list()` 四种
  ⇒ **清单能测，只是探针没做**。
- ⇒ 要产出 G0-2 要的清单（富文本 / HTML / 文件列表如何表示），
  需扩 `ContentKind` 并在探针里枚举四种原生表示。

**✅ 本轮已闭合（2026-11-16 续）**：
- `core::ContentKind` 扩为 `Text / Html / Image / FileList / Empty`；
- 探针**连做四次** `get()`，逐项枚举四种表示（`core::RepresentationProbe`，**固定顺序**）
  ⇒ JSON 的 `representations` 字段是机器可读的清单来源；
- 差异清单已落盘：[`stage0-raw-representation-matrix.md`](stage0-raw-representation-matrix.md)。

⚠️ **一个被纠正的旧说法**：「`Clipboard::get()` 只能取一种表示」——
**不对**。`get()` 返回的是**构建器**，`text()/html()/image()/file_list()` 各自
`consume self` 只是**Rust 所有权**限制（同一个 `Get` 不能调两个方法），
**每次 `get()` 都是独立的一次平台读取** ⇒ **四种表示可以同时存在、可以全部读到**。
平台证据：macOS 的 `NSPasteboard` 四种类型是并存的独立 type
（`arboard-3.7.0/src/platform/osx.rs:215-278`），读一种**不会**清掉另一种。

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
- ✅ **本轮已补齐其余 30 个**（授权范围内）：按 `ax` / `window` / `clipboard` / `ime` / `color`
  五类分目录入库到 [`../../Scripts/stage0/`](../../Scripts/stage0/)，
  每个文件补 **用途 / 用法 / 依赖 / 副作用** 四段头，删掉调试残留，
  并**逐个验证能编译**（26 个 Swift helper 全部实测编译通过，
  由 [`../../Scripts/stage0/build.sh`](../../Scripts/stage0/build.sh) 机器化；
  Python / Bash 过语法检查）。索引与副作用分级见
  [`../../Scripts/stage0/README.md`](../../Scripts/stage0/README.md)。
  ⚠️ **数量口径订正**：本节原先的清单列了 30 个源码文件（**漏了 `keys.applescript`**）
  ⇒ 「其余 29 个」这个数是按那份清单算的；**实际是 31 个源码文件 ⇒ 本轮新增 30 个**。

**⑤ 未验证项：TextEdit 未命名文档的 `name` 是否唯一**（2026-11-16 第五轮核验 H1）

- `ime_strict.sh` 的判据按**文档名**回读（`every document whose name is targetName`）
  —— 因为 `documents` 列表按**窗口层级序**、按索引读会读错那份。
- 但 **`name` 会不会重名，本机无法只读验证**：
  `sdef /System/Applications/TextEdit.app` 显示 `name` 是 `pnam`（`NSDocument` 的文件名属性），
  而未命名文档的标题由 **AppKit** 生成（TextEdit.app 包内**不含** `未命名` 显示串）
  ⇒ 「新文档名是否唯一」**不是本仓能断言的事实**。
- ⇒ 失效模式：**同名**时按名字回读会命中**多份** ⇒ 可能读到**旧**文档 ⇒ **假绿**。
- ✅ **本轮的处置**：判据里**显式断言「命中数必须恰好为 1」**，否则**响亮失败**
  （报「不可判定」），**不猜**；stub 里新增**同名碰撞模型**（`STUB_DUP_NAME`）
  与**层级漂移**模型，让这种失效模式**可被自测覆盖**。
- ⇒ **该前提本身仍登记为未验证**（需要一次真实桌面走查确认 TextEdit 是否会重名）。

**⚠️⚠️ 本轮顺带查实的一件重要事实（原先没人知道）**：

> 2026-11-16 那一轮，`imlist` / `imsrc` / `imsrc2` / `pxdiff` / `winshot`
> **这 5 个 helper 只有 `.swift` 源码、没有任何可执行文件**
> ⇒ **它们当时就没编译成功过**。
> ⇒ 本条对台账的含义：**「helper 没入库」只是表层缺口**；
>   更深的问题是「一部分取证结论可能根本没跑过这些工具」。
> ⇒ **本轮已全部修好**（Swift 6 API 变化 + `CGWindowListCreateImage` 被标记 unavailable
>   ⇒ 改用 `screencapture -l<窗口号>`），并**实测编译通过**。
> ⇒ ⚠️ **推论**：G0-1 的逐项结论里，**凡是用到这 5 个工具的项，
>   都要回头确认「那条结论到底跑没跑过」** —— 见 §5「下一步」的对应行。
> ⇒ **元教训**：helper「写了」≠「能跑」⇒ **编译必须当场验**，
>   现在由 `build.sh` 机器化（失败会列出行号，不会静默跳过）。

> ⚠️⚠️ **第二轮独立核验又抓出两条「假绿」**（2026-11-16，同样是本轮修复）：
> ① **`ime_test.sh` / `ime_strict.sh` 的退出码一直在说谎** —— `cmd | grep … | head`
>    这种写法取的是管道**最后一个**命令的退出码（`head`）⇒ **恒为 0**
>    ⇒ 编译失败 / 二进制缺失 / helper 失败，脚本**全都报「成功」**。
>    核验实测：三种故障注入下退出码**全是 0**，且最后一步零输出。
>    ⇒ 已抽出 [`../../Scripts/stage0/check.sh`](../../Scripts/stage0/check.sh)
>      （`run_checked` / `run_checked_contains` / `check_contains`）统一管退出码，
>      并给两个脚本补了**真实判据**（剪贴板 / AX 文本里必须出现「你好」）。
> ② **11 个 Swift helper 仍有强制解包**（`CommandLine.arguments[1]` / `Int32(…)!` /
>    `try! Data(contentsOf:)`）⇒ 参数缺失或文件缺失 ⇒ **Swift trap（exit 133）**，
>    而 stdout 是块缓冲 ⇒ **崩了连提示都吐不出来** ⇒ 调用方只看到「零输出 + 133」。
>    ⇒ 已全部改为「优雅报错 + 退出码 2 / 1 + 用法提示到 stderr」（**每一个都在
>      `test-exit-codes.py` 的「无参数 ⇒ 退出 2」用例里被守护**；守护清单以脚本为准
>      ⇒ 不手抄条数 —— 原先这里写着「11 个 / 已实测 9 个」两个互相不自洽的手写数字
>      （第九轮核验实测为 13 个）⇒ 已订正）。
> ⇒ **元教训（升级版）**：helper「编译通过」≠「退出码可信」
>   ⇒ **失败路径必须当场验**（注入故障 ⇒ 退出码必须非 0），不能只验成功路径。

### 2.4 「恢复语义」的跨平台证据 + 「退出码不许说谎」（2026-11-16 第三轮核验后新增）

#### ① 恢复语义：为什么必须有这条证据

`restore_original` 的**生产适配器**（`RestoreSink for ArboardClipboard` ——
「哪一组表示 ↔ 哪个 arboard 调用」的映射）**无法单元测试**：
任何单测都要动**真实剪贴板** ⇒ 会破坏开发者正在用的剪贴板。
⇒ 独立核验实测：把 `put_html` 改成 `put_text`、把 `put_empty` 改成「写空串」、
把 `put_file_list` 改成 `put_text` —— **单元测试全部依然全绿**。

⇒ 解法：把判据放到**探针的写回模式**里（CI runner 的剪贴板是**一次性**的），
用**已知内容**写回 → **读回比对**：

| 检查项 | 拦住什么 |
|---|---|
| `text_exact` | 纯文本写回后读回必须**逐字节相等** |
| `image_exact` | 图片写回后读回必须**像素级逐字节相等** |
| `html_group_exact` | HTML 组写回后 HTML 与其**纯文本替代**都在（HTML 用**子串**判据 —— macOS 会包一层完整 HTML 文档、Windows 写成 CF_HTML blob ⇒ **不可能逐字节相等**） |
| `file_list_exact` | 文件列表写回后读回**条目数与文件名**一致（只比**文件名**：各平台路径规范化不同） |
| `empty_really_empty` | 「原本就是空的」写回后四种表示必须**都读不到**（真清空，不是写了个空串） |
| `multi_reports_failure` | 多表示并存**必须报失败**（独占语义 ⇒ 不可能完整恢复） |
| `drop_named_image` | 报出的错误必须**点名**被丢弃的表示 |

⚠️ 这七项**只在本机 macOS 实测通过**（2026-11-16）；
CI 的 `probe` job 已把它**升级为硬断言** ⇒ **三平台的实测结果待下一次 CI run 落地**。

⚠️ **第五轮核验后补的两条护栏**（原先这七项**判据自身零守护**）：
· **判据**已搬进 core 的**纯函数** [`evaluate_restore_semantics`](../../core/src/lib.rs)
  （含固定的名字与顺序）⇒ 判据被弱化（去掉 `alt` 精确比对、把「空」弱化成只看文本、
  整体改成恒 `true`）⇒ **单元测试必红**。
· **接线**（写完该读什么、读回来该比什么）改由**假剪贴板**单测
  （`platform/common` 的 `restore_semantics_tests`）⇒
  「该写 HTML 却写成纯文本」「图片没写回去」「没真清空」三种接线错误**都会变红**。

⚠️⚠️ **`empty_really_empty` 依赖一个未验证的前提**（第五轮核验 F6）：
「会话里**没有剪贴板管理器**」。
· 依据（2026-11-16 第六轮核验**按 arboard 3.7.0 源码订正**；
  核对方式：直接读 `~/.cargo/registry/src/*/arboard-3.7.0/src/platform/linux/x11.rs`）：
  `clear()` 走 `set_selection_owner(NONE, …)`（`x11.rs:233/238`）**释放 owner**；
  而**无 owner** 时 X server 会**立即**回 `SelectionNotify(property = None)`
  ⇒ arboard **立即**返回 `Err(ContentNotAvailable)`（`x11.rs:507-509`）
  ⇒ **不需要等超时**。
  ⚠️ **原描述有误已订正**：先前写的是「无 owner 时读取要等 4 秒超时才返回 Err」
  ⇒ 与源码不符。`LONG_TIMEOUT_DUR = 4000ms`（`x11.rs:101`）的**真实用途**是
  「owner **在**、但迟迟不产出 `SelectionNotify`」（大图片等慢场景，见该常量上方注释）
  ⇒ 它**不是**「没有 owner」时的等待时长。
· ⇒ 在 X11 下若**有**剪贴板管理器接管，`clear()` 后读回**可能仍非空**
  ⇒ `empty_really_empty` 会**假阴**。
· ⇒ 该前提在 CI 的 Xvfb 环境成立（无管理器），在**真实桌面未必成立** ⇒ **未验证**。

⚠️ **判据必须是「读回来对不对」，不是「调用返回了 Ok」** ——
后者**分不出**「该写 HTML 却调了 `set_text`」这类映射错误。

#### ② 「退出码不许说谎」：机器化

`Scripts/stage0/` 下的 helper 曾**三次**栽在同一个坑上：**失败也报成功**：

1. `cmd | grep … | head` 取的是管道**最后一个**命令的退出码（`head`）⇒ **恒为 0**
   ⇒ `ime_test.sh` / `ime_strict.sh` 编译失败 / 二进制缺失 / helper 失败时**全都报「成功」**。
2. 强制解包（`NSImage(contentsOfFile:)!` 等）⇒ 参数缺失 / 文件缺失时 **Swift trap（exit 133）**，
   而 stdout 是块缓冲 ⇒ 崩了连提示都吐不出来 ⇒ 调用方只看到「零输出 + 133」。
3. `restore.swift` 的 `CFPreferencesAppSynchronize` 失败时只 `print` ⇒ **退出码仍是 0**
   —— 而它写的是**用户真实的 2.x 偏好域**。

⇒ **机器化**：[`../../Scripts/stage0/test-exit-codes.py`](../../Scripts/stage0/test-exit-codes.py)
用 **stub**（替换 `osascript` / `pbpaste` / `pgrep` / `swiftc` / `sleep` / `screencapture`）逐个注入故障，
断言**退出码非 0 且 stderr 有原因** ⇒ **项数以脚本输出为准**（脚本会自报「共 N 项检查」）
（本机全绿；CI 只跑 `--shell-only`）。
⚠️ **这里刻意不写死条数**：项数随新增用例变化 ⇒ 手写副本必然腐烂
（第九轮核验 Low-6 就因为补了 3 个守护用例 ⇒ 文档里的「50」当场过期）。
⚠️ **绝不发合成按键、绝不动真实剪贴板** —— 全部外部依赖都是 stub。

⇒ **已做变异验证**（退出码自测变异套件：**10 条故障注入 + 1 条独立性断言** 全部报红，
每条都能指出**是哪几条检查**红了 —— 只断言「变红」太弱，别的检查变红也会被算成通过）：

⚠️ **runner 已入库** ⇒ 结论可从仓库复现：
[`../../Scripts/stage0/mutation-suite.py`](../../Scripts/stage0/mutation-suite.py)
（`python3 Scripts/stage0/mutation-suite.py --shell-only`）
⚠️ **「红了 N 条」是**去重后**的条数**：自测输出里同一条失败会出现**两次**
（逐条检查的即时打印 + 末尾清单）⇒ 不去重会把条数**算成两倍**
（本表先前就照抄了未去重的数字 ⇒ 数字是错的，已订正）。

| # | 变异 | 红集条数 | 变红的检查（节选） |
|---|---|---|---|
| ① | `check.sh` 恒成功（退出码检查被架空） | 4 | 「编译失败 ⇒ 退出非 0」「osascript 失败 ⇒ 退出非 0」 |
| ② | `ime_strict.sh` 不新建文档 | 3 | 「happy path ⇒ 退出 0」 |
| ③a | `ime_test.sh` **只吞编译**这一步的退出码 | 1 | 「编译失败 ⇒ stderr 指明是**编译**那一步」 |
| ③b | `ime_test.sh` 吞掉**剪贴板判据**这一步的退出码 | 2 | 「IME 没提交 ⇒ 退出非 0」「⌘C 没生效且剪贴板有残留」 |
| ④ | `ime_strict.sh` 的判据改回**读最旧**那份 | 2 | 「旧文档含「你好」且按键没落地 ⇒ 退出非 0」 |
| ⑤ | 判据改成读 `document 1` | 3 | 「判据读最旧那份 / 读索引 ⇒ 会被本用例抓住」「同名 + 层级漂移 + 按键没落地」 |
| ⑥ | 删掉 `ime_test.sh` 在 ⌘C 之前的**剪贴板清空** | 1 | 「⌘C 没生效且剪贴板有残留 ⇒ 退出非 0」 |
| ⑦ | `ime_strict.sh` 去掉 `count of matches is 1` 的断言（**同名时会读到旧文档**） | 2 | 「新旧文档同名 ⇒ 不可判定」「同名 + 层级漂移 + 按键没落地」 |
| ⑧ | `ime_strict.sh` 去掉「置前后台**复核**」⇒ 复核失败也照发按键 | 1 | 「中途前台漂移但置前成功 ⇒ 正常发键（5 个字母键 + 1 个空格）」 |
| ⑨ | **stub 退回旧缺陷**（认不出 `(count of documents)` + 未知表达式静默落回 1） | 3 | 「stub: `document (count of documents)` ⇒ 返回**最后一份**」「stub: 「读最旧」与「读最前」必须给出**不同**结果」「stub: **未知**索引表达式 ⇒ **硬失败**」 |

⚠️ **⑨ 这条是第七轮核验补上的**：核验实测 —— stub 退回旧缺陷时，
自测**单跑 0 红**、且 ④ 的红集与 ⑤ **完全相同**
⇒ 「④⑤ 独立性」被**静默摧毁**而无人报警 ⇒ M-2 的修复**零覆盖**。
⇒ 现在给 stub 本身加了 4 条行为用例（最旧 / 最前 / 两者必须不同 / 未知表达式硬失败）
⇒ stub 一退化就报红（实测：⑨ 红了 **3** 条 —— 最旧/最前/未知表达式硬失败各一条；
   第八轮核验 F8 订正：原先 M9 只注入了「认不出 `(count of documents)`」一半，
   描述与实际注入对不上 ⇒ 现已把「未知表达式静默落回 1」也一并恢复 ⇒ 红集 2 → 3）。

⚠️ **④⑤ 的独立性是本轮才成立的**（第六轮核验 M-2）：
· 原先 ④⑤ 指向**同一条**变异，且 stub **认不出** `document (count of documents)`
  ⇒ 两者都落到「读最前那份」⇒ **红集完全相同** ⇒ 「7 项逐条对应」是**假的**。
· ⇒ 现在 stub **显式支持** `(count of documents)`（= 最后一份 = 最旧那份），
  且**未知表达式硬失败**（不许静默落回索引 1 —— 静默落回 = stub 替被测代码做决定）。
· ⇒ 变异套件**额外断言 ④⑤ 的红集不同** ⇒ 两者确实独立（实测：④ 独有 1 条、⑤ 独有 2 条）。

⚠️ **③ 拆成 ③a / ③b 是因为「单步吞编译」原本抓不住**（第六轮核验 M-3）：
· 只吞**编译**一步时，脚本会继续跑到 AX 读取那一步才失败 ⇒ **退出码照样非 0**
  ⇒ 只断言「退出非 0」的检查**照样绿** ⇒ 该变异 0 红。
· ⇒ 本轮补了专用断言「stderr 必须点名是**编译**那一步（不许被后续步骤顶替）」
  ⇒ ③a 现在能被**单步**变异抓住。

⚠️ **架构守卫的「真绕过」判定依据**（2026-11-16 第六轮核验后补证）：
判定「某写法是真绕过」必须先证明 **Cargo 自己认它**
⇒ 判据：把该写法放进 `core/Cargo.toml`（**根级**）⇒ `cargo tree -p core --offline`
⇒ **rc=0 且 core 真的挂上了那个依赖**。
⚠️ **点号键必须落在根级**（TOML 的点号键属于它所在的那张表；
写在 `[package]` 之后会变成 `package.dependencies.x` ⇒ 那**不是**绕过口）。
实测结果：表头形式 / 表头尾注释 / 引号键 / **根级点号键** / **根级内联表** /
根级 dev-、target- 点号键 / BOM ⇒ **Cargo 全都认得** ⇒ 全是真绕过面
⇒ 新守卫（真 TOML 解析器）对这 8 种**全部报红**。
⚠️ 两种写法 **Cargo 不认** ⇒ 不构成绕过口：
`dependencies = ["arboard"]`（数组形式）⇒ Cargo 报 `invalid type: sequence, expected a map`；
**BOM 反而被 Cargo 忽略**（带 BOM 的 manifest ⇒ `cargo tree` rc=0）
⇒ 守卫因此**必须自己剥 BOM**，否则会在合法 manifest 上**假红**。

⚠️ **机器看守系列的记号与上面的「变异表」脱钩**（⑨⑩…⑯ ⇒ **G1…G8**）
⇒ 免得「§2.4 ⑨」既指变异表的第 9 条、又指机器看守的第 9 条（第九轮核验 Low-7）。

⚠️ **第五轮核验另补的两条机器看守**（原先**零守护**，不是变异项而是新增用例）：
G1 `imsrc` / `im` **找不到输入源时必须退出 2** ⇒
   实测原先 `imsrc` 只 `print` 就继续往下走、最后**退出 0**
   ⇒ 「没找到」与「切换成功」在退出码上**无法区分** ⇒ 假绿
   （已修 + 加了自测用例 `imsrc 找不到输入源 ⇒ 退出 2（不是 0）`）。
G2 **提交组合的空格键**原先**没有前台校验**（5 个字母键有、决定性的那一击没有）
   ⇒ 已纳入与其它键同一条「校验 → 置前 → **复核** → 才发」的路径
   （复核不过就**不发按键**，宁可判「不可判定」也不能误投到用户正在用的 App）。

⚠️ **第六轮核验另补的五条机器看守**（原先**零守护**或**假绿**）：
G3 `winshot` 必须验**产物存在且非空** ⇒
   `screencapture` 在**目标路径不可写**时**自己退出 0**（只把
   「cannot write file to intended destination」打到 stderr）
   ⇒ 只看 `terminationStatus` ⇒ 打印「已截图」而 **PNG 根本不存在** ⇒ 假绿。
G4 `pbtool restore` 的**退出码 4** 必须有自测守护 ⇒
   manifest 含**结构不合法**的条目 ⇒ 必须退出 4 且**失败清单走 stderr**
   ⇒ 且失败时 stdout 里**不许**出现「restore ok」（那句话在失败时是假的）。
   ⚠️ 自测用**私有 pasteboard**（`pbtool restore <目录> <名称>`）⇒ 完全不碰用户剪贴板。
G5 `ime_test.sh` 的判据必须**绑定到被判那一步**的输出 ⇒
   原先判据读**全局** `$RUN_OUT` ⇒ 会被后续任何一步覆盖 ⇒ 判据与被测步骤**脱钩**。
   ⇒ 现在读完 AX 文本立刻存进 `AX_TEXT`，判据只用它。
G6 「置前后台复核失败 ⇒ **一个键都没发**」这条分支原先**结构性不可达**
   （stub 的 `frontmost` 恒返回 `TextEdit`）⇒
   现在 stub 有**前台 App 模型**（可被 `activate` 改写）+ **按键发送计数**
   ⇒ 新增两条用例：置前后台都不是 TextEdit ⇒ 退出非 0 且**按键数 = 0**；
   中途前台漂移但置前成功 ⇒ 正常发键（5 个字母键 + 1 个空格）。
G7 **stdout 只放成功结果**（全目录统一）⇒
   ⚠️ **这条口径原先是假的**（2026-11-16 第七轮核验实测）：只改了 `pbtool` /
   `imsrc` / `im` / `winshot` 四处，却写成「全目录统一」
   ⇒ 实测另有 **11 处违反**（`axrows` / `axfocus` 失败信息走 stdout；
   `axrows2` / `axdump` / `axfront` / `cgwin` / `winlist` / `restore` **静默失败**
   —— 非 0 退出但零原因；`build.sh` 把编译错误打到 stdout）。
   ⇒ 现在**逐个改掉**（失败信息一律走 stderr；静默失败补原因；
   `winlist` 的「无窗口」改走 stderr 且退出码 **2**，与 `winshot` 一致）。
   ⚠️⚠️ **这条口径**曾经**两次**是假的**（2026-11-16 第八轮核验再测）：
   改完 11 处之后**仍有 5 处违反** ⇒
   · `cgall` 的 nil-list 分支与 `cgwin` **完全同款**却**漏改**（典型的同模式漏改）；
   · `axfocus` 的「一个文本区都没找到」仍走 stdout；
   · `axfields` / `raise` / `cgwin` 是**零输出 + 退出码 0**的**静默失败**
     ⇒ 调用方分不清「没找到」与「命令坏了」。
   ⇒ 现在**再逐个改掉**（失败信息一律走 stderr；静默失败补原因**并给非 0 退出码**；
   `winlist` / `cgwin` 的「无窗口」走 stderr 且退出码 **2**，与 `winshot` 一致；
   `axfocus`「一个都没找到」⇒ stderr + 退出码 2）。
   ⚠️⚠️ **第九轮核验再测：又抓到 3 处同模式漏改** ⇒
   · `lockscreen-helper.sh check` 的 **exit 2 / 3** 判定文本走 stdout
     （而同一脚本 exit 1 的原因走 stderr ⇒ 脚本内部自身不一致）
     ⇒ `check | grep "判定"` 在不可判定时**照样命中** ⇒ 假绿风险；
   · `im.swift` 的「当前键盘输入源」在**参数分支之前**打印 ⇒ 切换失败时 stdout 仍有残留
     （姊妹 helper `imsrc` 已改 ⇒ 同模式漏改）；
   · `cap_test.py` 把 `set_clip()` 的返回值**丢弃** ⇒ `pbcopy` 失败也继续跑、退出码 0
     ⇒ 分不清「App 没捕获」与「根本没写上剪贴板」⇒ **判据不可证伪**。
   ⇒ 现在**再逐个改掉**（失败路径的**全部**输出（含 banner）走 stderr；
   `im.swift` 的那行移到参数分支**之后**；`cap_test.py` 写入失败即 stderr + 退出码 1）。
   ⇒ 口径随实现同步：**第九轮核验逐个实测了每个有失败路径的 helper 的三元组**
   （退出码 / stdout / stderr）⇒ 失败路径都**只写 stderr 且退出码非 0**。
   ⚠️ **一个明确开例外的已知坑**：`color/syscolor.swift` 与 `color/syscolor2.swift`
   在**无 GUI 上下文**时 `NSApp.effectiveAppearance` 隐式解包 ⇒ **Swift trap（exit 133）**
   ⇒ 零输出 + 无 stderr（这**不是**本口径能覆盖的形态 —— trap 来不及写任何东西）。
   ⇒ 这两个文件**已被 `syscolor3` 取代**（`Scripts/stage0/README.md` 有登记）
   ⇒ **不要再用**它们；此处开例外是为了不让上面那句绝对命题再变假。

G8 **架构守卫的变异验证套件已入库** ⇒
   ⚠️ 「架构守卫有牙齿」此前**只存在于提交说明里**，仓库里**没有任何可复跑的产物**
   ⇒ 审阅者无法复核 ⇒ 该结论退化成「相信我」（2026-11-16 第八轮核验 F1）。
   ⇒ 现在套件入库：[`../../Scripts/architecture-mutation-suite.py`](../../Scripts/architecture-mutation-suite.py)
   —— **架构守卫变异套件：**14 条变异**（规则类 9 / 负向类 3 / 守卫削弱类 2），
   每条要么**必须报红**、要么**必须保持绿**、要么**必须抓不到已知违规**
   ⇒ 「守卫恒绿（`repo_root()` 算错 / 扫描器坏了 / 集合算空）」这类失效形态会被当场抓住。
   ⚠️ 文档里的条数是**手写副本** ⇒ 套件自己会校验它（数字腐烂 ⇒ 套件报红）。

⚠️ **判据的「新鲜度」**（第三轮核验抓到的残留假绿）：
`ime_strict.sh` 原先直接读 `document 1` ⇒ 若 TextEdit 里已有一份含「你好」的旧文档，
则「按键根本没落地」也会被判成通过 ⇒ 现在**先新建文档**、只读**新文档**；
`ime_test.sh` 则在 ⌘C **之前先清空剪贴板** ⇒ ⌘C 没生效时判据必然失败。

---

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
   ⇒ **本轮已产出该清单**：[`stage0-raw-representation-matrix.md`](stage0-raw-representation-matrix.md)。
   ⚠️ **本轮追加查实的一条**：macOS 的图片往返**逐字节无损**（含 alpha = 0 / 128 的样本，
   2×2 与 64×64 皆然）⇒ 差异清单 §4 里 macOS 那行的「像素是否可逆」是**实测**，不是推断。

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
   （写入哨兵**图片**与哨兵**文本**后恢复原内容）。在用户机器上跑写回模式前应先告知。
   ⚠️ **本轮起写回模式的备份/恢复覆盖四种原生表示**（此前只覆盖文本 + 图片）
   ⇒ HTML / 文件列表剪贴板不再会被探针销毁。

5. **（本轮新增）`arboard` 的写回是「独占式」的** —— 一次 `set_*` 会清空剪贴板，
   **唯一例外**是 `set_html(html, alt)`（一次写 HTML + 纯文本两种表示）。
   ⇒ 「保留原始表示」**不能**靠多次 `set_*` 拼接；
   ⇒ 且 Windows 上 `set_html(html, None)` 会多写一个**空纯文本**（另两个平台不会）。
   ⇒ 详见差异清单 §3。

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
| G0-2 | ◐ 部分完成（**本轮闭合两个代码缺口**） | ✅ **已闭合 ①**：图片写回路径（`Payload::Image` + 四分支 `write_back` + 图片哨兵往返 + CI 硬断言 `image_roundtrip_ok`）—— 详见 §2.3 ① 的「本轮已闭合」块<br>✅ **已闭合 ②**：原始表示差异清单 —— [`stage0-raw-representation-matrix.md`](stage0-raw-representation-matrix.md)（逐平台原生格式 / 读法 / 写法 / 共存与独占语义，**实测与源码依据分列**）；探针**连做四次 `get()`** 枚举四种原生表示（固定顺序），JSON 的 `representations` 字段是机器可读来源 —— 详见 §2.3 ③ 的「本轮已闭合」块<br>⏳ **仍缺**：**用户真实内容**的三平台实测样本（真实富文本 / 真实文件列表 / 真实大图 / 真实多表示并存）⇒ 现有 CI 证据是**哨兵**（合成内容） | 真实样本采集：Windows / Linux 实机 + 本机各准备 4 类内容各一份（纯文本 / 富文本 / 图片 / 文件列表），跑**只读**探针取 `representations` 原始输出；⚠️ 富文本与文件列表**需人工准备**（探针不写回） |
| G0-3 | ⛔ 未完成 | 三平台热键 / 焦点恢复 / 回贴；copy-only 降级可见性 | 本机 + Windows/Linux 实机。⚠️ 「先前焦点恢复 + 回贴」是 **3.0 新增需求**（2.x 全仓无回贴、无 `CGEvent`）⇒ 阶段 1 建议单独立项 |
| G0-4 | ⛔ 未完成 | 密钥库锁定/解锁/不可用/权限撤销四条路径 | 阶段 1 起，随各平台密钥层实现 |
| G0-5 | ⚠️ **未满足** | **真实 Wayland 桌面**单独矩阵（CI 的 Wayland job 只证明可编译） | 需 Wayland 实机 / VM。⚠️ **实测前先补判据**：探针的 `display_server` 是**环境变量推断**，不是 arboard 实际后端（§2.3 ②）⇒ 须在**关闭 XWayland** 的会话上测（回退不可达 ⇒ 成功即证明）；开着 XWayland 则只能记「无法证明用了 Wayland」 |
| G0-6 | ◐ 部分完成 | ✅ **已落**：10K 性能语料（固定种子、确定性生成、`corpus_sha256` **机器可校验**，五项变异验证全报红，含**内容口径交叉校验**）+ 一次性能基线（硬件/OS/profile/工具链/语料 hash/原始输出俱全，见 §1.1 与 [`stage0-perf/2026-11-16/`](stage0-perf/2026-11-16/)）；⏳ **仍缺 —— 全部是「应用级」基线**：**常驻内存**、**空闲 CPU**（§11 要求「10 分钟空闲记录」）、冷启动到可查询、10K 插入、单条保存 P95、搜索 P95、列表滚动帧时间、安装包体积（**core 尚无 storage/search 链路 ⇒ 当前无可测对象**；本轮测到的 RSS / 空闲 CPU 是**采集器**的，不是 3.0 应用的 ⇒ **不得**拿来填 §11 那两栏） | core 最小可运行链路落地后重采（属阶段 1，**等用户授权**）。语料侧随时可重采：`python3 Scripts/stage0-bench.py measure` |
| G0-6 | ⏳ **CI 门禁的平台强制**（附带） | `corpus-verify` **还没被设成 required check** —— ⚠️ **不是权限问题**（本 token 对该仓 `permissions.admin = true`），是 **GitHub 套餐限制**：私有仓的 **branch protection** 与 **rulesets** 都要 GitHub Pro / Team（或把仓设为 public）⇒ `gh api .../branches/main/protection` 与 `.../rulesets` 均返回 403 ⇒ **本机无法自行设置** | 需要用户：① 升级套餐，或 ② 接受「靠流程不靠平台强制」，或 ③ 把 `corpus-verify` 的判据挪进**每个** job（成本最高但不需要升级） |
| — | ✅ **证据可复现性缺口（跨门）已闭合** | ~~G0-1 的人工测试 helper 全部在 `/tmp/g18-smoke/` ⇒ 一个都没入库~~ ⇒ **本轮已全部入库**（`Scripts/stage0/`，按 `ax`/`window`/`clipboard`/`ime`/`color` 分目录，含 `README.md` 索引 + `build.sh`），**26 个 Swift helper 实测编译通过**；另有 `check.sh`（shell helper 的退出码闸门） | ⚠️ **新增待办**：5 个 helper（`imlist`/`imsrc`/`imsrc2`/`pxdiff`/`winshot`）**当初就没编译成功过** ⇒ 需**回头确认**用到了它们的 G0-1 结论是否真的跑过（§2.3 ④）<br>⚠️ **另一条新增待办**：`restore_ok` 的语义本轮**收紧**（多表示并存时报失败）⇒ 若有历史证据依赖「`restore_ok: true`」，需回看当时是不是多表示并存 |

> ⚠️ **G0-5 当前状态：未满足。** 在真实 Wayland 桌面验证完成前，
> 不得在任何文档或对外材料中宣称「3.0 支持 Linux Wayland」。
> 且实测时必须按 §2.3 ② 的判据取证 —— **探针报 `"display_server": "wayland"` 本身不算证据**。

> ⚠️ **G0-1 过门口径（2026-11-16 用户拍板）**：「PASS **或** 已登记迁移约束」⇒ 可结案，
> **SKIPPED 不再一票否决**。第 **9** 项（多显示器）已登记为迁移约束，
> 第 **8** 项（锁屏唤醒）补做完成后 G0-1 即可结案 ⇒ **在此之前状态仍是「未满足」**。
> （口径已定 ≠ 已过门 —— 这两件事在台账上必须分开记。）
