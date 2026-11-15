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
| 写回验证方式 | **哨兵值往返**：写入已知字符串 → 读回比对 → 恢复原内容 | `platform/common/src/lib.rs` |

> **为什么用哨兵值而不是「写回刚捕获的内容」**：后者在剪贴板为空时必然失败
> （无内容可写回），且无法区分「写回能力不可用」与「恰好没内容」⇒ CI 里剪贴板恒为空，
> 写回路径将**永远得不到真正验证**。哨兵值把「写-读链路」与「剪贴板原有状态」解耦。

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
| 不污染用户剪贴板 | ✅ 已验证 | 预置 34 字节原文 → 跑探针 → 原文一字不差 | 探针结束后恢复原状 |
| MSRV 1.85 编译 | ✅ 通过 | `cargo +1.85 build --workspace --locked` → exit 0（13.79s） | edition 2024 的最低版本 |
| MSRV 1.85 测试 | ✅ 通过 | `cargo +1.85 test --workspace --locked` → 5 passed / 0 failed | |
| 依赖链 MSRV | ✅ 全部合规 | 66 个依赖逐个读 `rust-version`，**无 > 1.85** | |
| Wayland feature 可编译 | ✅ 解析正确 | Linux target 依赖树中 `wl-clipboard-rs` 计数 **2**（未启用时为 **0**） | ⚠️ 只证明**可编译**，不证明 Wayland 桌面上可用 |

### 1.1 构建配置与工具链（原始事实）

| 项 | 值 |
|---|---|
| 工具链（开发/CI） | rustc 1.100.0 / cargo 1.100.0 —— `rust-toolchain.toml` 钉死 |
| MSRV | 1.85 —— 根 `Cargo.toml` 的 `rust-version`；CI 用显式 `cargo +1.85` |
| edition | 2024（要求 Rust ≥ 1.85 ⇒ MSRV 由 edition 决定，非随手设定） |
| release profile | `lto = true`、`codegen-units = 1`、`strip = true`（根 `Cargo.toml`） |
| 实测构建配置 | `dev`（未优化）；本节探针数据来自 dev 构建 |
| 依赖锁定 | `Cargo.lock` 入库；CI 全部命令带 `--locked` |


**探针原始输出（只读模式）**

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

> **来源**：CI run `43712938972`（commit `d36a929`），6 个 job 全绿
> （lint / MSRV / Wayland 编译性 / probe×3）。
> 探针 JSON 作为 artifact 上传（`stage0-probe-<label>`）。

| 平台 | `display_server` | `clipboard_readable` | `write_back_ok` | `roundtrip_ok` | `error` |
|---|---|---|---|---|---|
| Linux | `x11` | ✅ true | ✅ true | ✅ true | `null` |
| macOS | `aqua` | ✅ true | ✅ true | ✅ true | `null` |
| Windows | `Windows 桌面合成器` | ✅ true | ✅ true | ✅ true | `null` |

三平台均实测：**剪贴板可读 → 写入哨兵 → 读回内容一致 → 恢复原状**。

⚠️ **这三条不等于 G0-2 通过**，理由：
1. `content_kind` 均为 `empty`（CI runner 剪贴板为空）⇒ **图片路径未真正跑到**；
2. `text_len` 均为 0 ⇒ 文本捕获的是「空」这一状态，非真实文本样本；
3. G0-2 还要求「**原始表示差异有清单**」（富文本 / HTML / 文件列表如何表示）
   ⇒ 该清单尚未产出。
⇒ **G0-2 当前状态：部分完成。**

## 3. 已知简化与限制（**必须随结果一起读**）

1. **图片写回不是原样回写。**
   `arboard` 的 `get_image()` 返回**编码后的 PNG/TIFF**，不是 RGBA 原始像素。
   ⇒ 阶段 0 只验证**文本**往返；图片写回标记为未验证。
   ⇒ 对产品的影响：阶段 1 需要自建图片编解码路径，或改用平台原生 API 取原始像素。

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
| G0-1 | ⛔ 未完成 | macOS 现有 10 项冒烟逐项留截图/日志 | 本机交互验证 |
| G0-2 | ◐ 部分完成 | 三平台**文本**捕获/写回已由 CI 实测（见 §2.1）；仍需：① **图片**路径的真实样本（CI 剪贴板为空 ⇒ `content_kind` 全是 `empty`）② **原始表示差异清单**（富文本 / HTML / 文件列表如何表示） | 补图片样本 + 补差异清单 |
| G0-3 | ⛔ 未完成 | 三平台热键 / 焦点恢复 / 回贴；copy-only 降级可见性 | 本机 + Windows/Linux 实机 |
| G0-4 | ⛔ 未完成 | 密钥库锁定/解锁/不可用/权限撤销四条路径 | 阶段 1 起，随各平台密钥层实现 |
| G0-5 | ⛔ **未满足** | **真实 Wayland 桌面**单独矩阵（CI 的 Wayland job 只证明可编译） | 需 Wayland 实机 / VM |
| G0-6 | ◐ 部分完成 | 启动/内存/CPU/10K 语料性能基线（硬件/OS/构建配置/原始输出已具备，见 §1.1） | 待补 10K 语料与资源基线 |

> ⚠️ **G0-5 当前状态：未满足。** 在真实 Wayland 桌面验证完成前，
> 不得在任何文档或对外材料中宣称「3.0 支持 Linux Wayland」。
