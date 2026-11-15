# ClipMemory 3.0

> 跨平台重置项目（macOS / Windows / Linux）。**当前阶段：设计与规划，阶段 0 未启动。**
>
> 本仓库目前**没有产品代码**。它保存的是 3.0 的技术总纲、设计候选原型、竞品研究与一份项目审查报告。

## 唯一事实源

| 事实 | 位置 |
|---|---|
| **技术总纲**（阶段划分、验收门、风险登记、未决事项） | [`docs/design/v3.0-reset-plan.md`](docs/design/v3.0-reset-plan.md) — ID-V3-0001 |
| 应用锁语义契约（锁定态可见性单一事实源） | [`docs/design/ui-lock-contract.md`](docs/design/ui-lock-contract.md) |
| 项目审查报告（2026-11-13 冻结快照） | [`docs/PROJECT_REVIEW_2026-11-13.md`](docs/PROJECT_REVIEW_2026-11-13.md) |
| 2.x 生产仓（历史资产、缺陷知识、加密格式） | `../ClipMemory` |

**冲突时以总纲为准。** 设计候选文档（`v3-style-*.md`）与原型是总纲的**下游**，不是并列事实源；两者不一致时，先修下游。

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
docs/
  design/                  总纲、设计候选文档、原型、预览图、logo
  PROJECT_REVIEW_*.md      项目审查报告（冻结快照）
spark-output/
  dashboard.html           设计 Skill 链路看板（工具视图）
  bench/                   竞品研究产物
  context/                 看板状态注入数据
fixtures/                  跨语言黄金样本（阶段 1 产出，尚未建立）
core/ platform/ apps/      Rust 目录骨架（阶段 2 产出，尚未建立）
```

## 当前缺口（不要误以为已经做完）

- **未绑定远端**：本仓已有独立 git 历史，但**尚未绑定 remote** ⇒ 其他机器 / CI 仍取不到；家目录仓库因嵌套 `.git` 也永远不会跟踪它。**在绑定远端前，审查 P0-2.1「其他机器/CI 取不到」这一半尚未闭合。**
- **阶段 0 产出为零**：没有 OS adapter 原型、没有 X11/Wayland 支持矩阵、没有性能基线、没有参考硬件清单。总纲 G0-1…G0-6 **全部未开始**。
- **视觉方向未拍板**：Local Slot 与 Continuum 并存待评审，第一代 3 方向已废弃但未清理。门 G1-7 要求「唯一视觉方向定稿」后才可进入生产 UI 开发。
- **无工程基建**：尚无 `Cargo.toml` / `rust-toolchain.toml` / lockfile / CI / lint 配置 ⇒ 选型尚未变成可执行配置。

## 改动约定

1. **先读总纲再动手**：总纲 §7 的门与 §13 的拍板时点是排期依据；§12 的 R1–R11 是风险登记。
2. **验收必须能指向原始证据**：总纲 §14 规定了每份报告必须包含 `git commit / dirty 状态`、OS 与硬件、构建 profile 与工具链版本、语料 hash、原始输出与失败日志。**「任务退出码为 0」不能替代数据对账、人工 UI 验收或真机能力验证。**
3. **原型里的「通过 N 项检查」目前不可复现**（无脚本、无结果文件）⇒ 不要把它当证据引用，除非同时落盘脚本与结果。
4. **应用锁相关改动一律以 `docs/design/ui-lock-contract.md` 为准**，不要在单个原型里另立语义。

## 边界

- 本项目**不自动删除 v2 数据**；v2 只读导入，任何删除只能由用户在迁移成功后显式执行（总纲 §6.2 / G5-8）。
- 3.0 开发期内 2.x 只接受安全、数据完整性与严重回归修复。
