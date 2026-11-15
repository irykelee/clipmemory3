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

四套 HTML 原型**全部内联 CSS/JS、无 CDN、无远程字体、无 `fetch`** ⇒ 直接用浏览器打开即可，完全离线可用：

| 原型 | 文件 | 对应文档 | 定位 |
|---|---|---|---|
| 第一代（3 个方向） | `docs/design/clipmemory-v3-design.html` | — | 历史候选，**已废弃** |
| Local Slot | `docs/design/clipmemory-v3-slot.html` | [`v3-style-a-local-slot.md`](docs/design/v3-style-a-local-slot.md) | 跨平台中性候选 |
| Continuum | `docs/design/clipmemory-v3-native.html` | [`v3-style-b-continuum.md`](docs/design/v3-style-b-continuum.md) | 跨平台系统化候选 |
| 设计 Skill 链路看板 | `spark-output/dashboard.html` | — | 工具视图，非工程阶段 |

预览图在 `docs/design/*-preview/`，竞品参考图在 `docs/design/v3-research/`。

## 目录结构

```text
core/                        Rust 平台无关核心（类型 + ClipboardPort trait；无任何 OS 依赖）
design/                      共享设计令牌与 UI 验收基线（design-tokens.md 骨架已立，值待 G1-7 定稿）
  tests/architecture.rs        机器守卫：core 无依赖 / platform 不重定义 core 类型
platform/
  common/                      arboard 剪贴板层（三平台共享）
  macos/ windows/ linux/       三平台适配器（平台标识 + 未验证能力清单）
tools/
  stage0-probe/                能力探针（默认只读；输出仅元数据与长度）
.github/workflows/stage0.yml    CI：lint / MSRV / Wayland 编译性 / 三平台探针
docs/
  design/                    总纲、设计候选文档、原型、预览图、支持矩阵、logo
  PROJECT_REVIEW_*.md      项目审查报告（冻结快照）
spark-output/
  dashboard.html           设计 Skill 链路看板（工具视图）
  bench/                   竞品研究产物
  context/                 看板状态注入数据
fixtures/                  跨语言黄金样本（阶段 1 产出，尚未建立）
apps/                      UI 壳（阶段 1 选型后建立，尚未建立）
```

## 阶段 0 怎么跑

```bash
# 只读探测（不改动剪贴板）—— 本机交互验证用这个
cargo run --bin stage0-probe

# 写回往返（会短暂写入哨兵值，随后恢复原内容）
cargo run --bin stage0-probe -- --write-back

# 本地门禁（与 CI 的 lint job 同口径）
cargo fmt --all --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace --locked
```

**工具链**：`rust-toolchain.toml` 钉死 1.100.0；MSRV = 1.85（edition 2024 的最低要求）。
CI 另跑 `wayland-feature-check` job —— 它**只验证 Wayland 后端能编译**，
**不验证**它在真实 Wayland 桌面上可用 ⇒ 该 job 绿 ≠ G0-5 通过。

## 当前缺口（不要误以为已经做完）

- **G0-5 未满足**：Linux Wayland **未在真实桌面验证**。`arboard` 的 Wayland 后端默认不编译、
  且初始化失败会**静默回退 X11** ⇒ 「Linux 探针通过」**不能**读作「Wayland 通过」。
  在真实 Wayland 桌面实测完成前，不得对外宣称「3.0 支持 Linux Wayland」。
- **G0-1 未完成**：macOS 现有 10 项冒烟（热键、焦点、菜单栏、更新、权限、IME、辅助功能、
  锁屏唤醒、多显示器、深色模式）尚未逐项留截图/日志。
  逐项清单、判定标准与证据落盘位置见
  [`stage0-macos-smoke-checklist.md`](docs/design/stage0-macos-smoke-checklist.md)。
- **G0-2 部分完成**：三平台**文本**捕获与写回往返已由 CI 实测通过（见支持矩阵 §2.1）；
  但 CI runner 剪贴板为空 ⇒ **图片路径未真正跑到**，且「原始表示差异清单」尚未产出。
- **G0-3 / G0-4 未完成**：三平台热键 / 焦点恢复 / 回贴，以及 Keychain / DPAPI / Secret Service
  的锁定、解锁、不可用、权限撤销四条路径，均未验证。
- **G0-6 部分完成**：已有硬件/OS/构建配置/原始输出（见支持矩阵 §1.1），
  但 10K 语料搜索与启动/内存/CPU 基线尚未采集。
- **视觉方向未拍板**：Local Slot 与 Continuum 并存待评审（样稿见上表）。
  门 G1-7 要求「唯一视觉方向定稿」后才可进入生产 UI 开发。
- **原型截图已过期**：并排样稿引用的预览图取自**应用锁语义修正之前** ⇒
  锁定态一律需在 G1-6 重拍。

## 改动约定

1. **先读总纲再动手**：总纲 §7 的门与 §13 的拍板时点是排期依据；§12 的 R1–R11 是风险登记。
2. **验收必须能指向原始证据**：总纲 §14 规定了每份报告必须包含 `git commit / dirty 状态`、OS 与硬件、构建 profile 与工具链版本、语料 hash、原始输出与失败日志。**「任务退出码为 0」不能替代数据对账、人工 UI 验收或真机能力验证。**
3. **原型里的「通过 N 项检查」目前不可复现**（无脚本、无结果文件）⇒ 不要把它当证据引用，除非同时落盘脚本与结果。
4. **应用锁相关改动一律以 `docs/design/ui-lock-contract.md` 为准**，不要在单个原型里另立语义。
5. **类型只定义一次**：`Capture` / `PortError` / `ContentKind` / `ProbeReport` / `ClipboardPort`
   全部住在 `core`；`platform/*` 不得另起同义定义。违反会被 `core/tests/architecture.rs` 报红。
6. **守卫必须验过它有牙齿**：新增/修改机器守卫时，用**变异验证**（注入违规 ⇒ 必须变红）证明有效，
   不要只看它绿。
7. **CI 绿不等于能力具备**：CI 只能覆盖可自动化部分；「未验证」列由真实桌面实测补齐。
   探针的「未验证」清单是**能力缺口清单**，不是待办装饰。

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

