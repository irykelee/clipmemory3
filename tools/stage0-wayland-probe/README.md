# stage0-wayland-probe —— Wayland data-control **独立**能力探针

> **一句话**：这个探针**只**证明「Wayland data-control 可用」，
> **永远不能**证明「`arboard` 走了 Wayland」。

---

## 1. 为什么需要它（问题的准确表述）

`arboard` 3.7.0 的 Linux 后端：

```rust
// arboard-3.7.0/src/platform/linux/mod.rs:124
pub(crate) enum Clipboard { X11(..), WlDataControl(..) }
```

- 后端枚举是 `pub(crate)`，`lib.rs` **没有任何公开的后端查询 API**
  ⇒ **从外面观测不到 `arboard` 实际用了哪个后端**；
- `Clipboard::new()` 在 Wayland 初始化失败时 **静默回退 X11**（只记一条 `log::warn!`）；
- 那条 `log::warn!` **只在 `wayland-data-control` feature 启用时才有**
  —— 默认 feature 是 `image-data`，**不含**它 ⇒ 默认情况下 arboard
  **连尝试 Wayland 都不尝试，直接走 X11，连 warn 都没有**。

⇒ 于是「Linux 探针通过」这句话**可能**意味着两件完全不同的事：
「arboard 走了 Wayland」与「arboard 走了 X11」。**探针分不出来。**

⇒ 所以必须把两件事**拆成两个可独立测的探针**：

| 探针 | 测什么 | 能证明什么 |
|---|---|---|
| `stage0-probe`（arboard 版） | arboard 的剪贴板读写链路 | 「arboard 的链路可用」——**但不知道它走了哪个后端** |
| `stage0-wayland-probe`（本探针） | Wayland data-control 协议本身 | 「Wayland data-control 可用」——**与 arboard 无关** |

**两个都通过，仍然不能推出「arboard 走了 Wayland」。**
唯一能推出的条件见 §4。

---

## 2. 用法

```bash
# 只读探测（**不改动用户剪贴板**）—— 默认路径
cargo run --features platform-common/wayland-data-control --bin stage0-wayland-probe

# 写回往返（⚠️ 会短暂改动剪贴板，随后按 MIME 类型逐个恢复）
cargo run --features platform-common/wayland-data-control --bin stage0-wayland-probe -- --write-back
```

⚠️ **必须带 `--features platform-common/wayland-data-control`** ——
否则 `wl-clipboard-rs` 根本不在依赖树里。

⚠️ **`--write-back` 会改动剪贴板** —— 跑之前告知用户。
备份是**类型感知**的（按当前提供的每个 MIME 类型各存一份原始字节），
恢复时逐类型写回 ⇒ 不会把图片 / HTML / 文件列表压成纯文本。

---

## 3. 输出

单行 JSON（多行美化），**只含元数据与长度，不含剪贴板内容**。

```json
{
  "probe": "wayland-data-control-independent",
  "wayland_display": "wayland-0",
  "x11_display": null,
  "session_type": "wayland",
  "x11_fallback_reachable": false,
  "data_control_available": true,
  "missing_protocol": null,
  "available_mime_types": ["text/plain;charset=utf-8", "text/html"],
  "representations": [
    { "kind": "text", "present": true, "len": 42, "item_count": null, "error": null }
  ],
  "roundtrip_ok": null,
  "restore_ok": null,
  "arboard_backend": "UNOBSERVABLE",
  "arboard_backend_note": "…（恒定不变的那段说明）…",
  "verdict": "data-control-usable-and-x11-fallback-unreachable",
  "error": null
}
```

`representations` 用的是 `core::RepresentationProbe` —— 与 `stage0-probe` **同一个类型**
⇒ 两个探针的清单**可以直接逐行对照**。

### `verdict` 的取值

| 取值 | 含义 |
|---|---|
| `no-wayland-session` | `WAYLAND_DISPLAY` 未设置 |
| `data-control-unsupported` | 合成器不支持 `ext-data-control-v1` / `wlr-data-control-v1` |
| `data-control-usable-but-arboard-backend-unprovable` | data-control 可用，**但 XWayland 开着** ⇒ 本会话证明不了 arboard 后端 |
| `data-control-usable-and-x11-fallback-unreachable` | data-control 可用，**且 XWayland 关着** ⇒ **这是唯一能证明 arboard 后端的会话类型** |
| `probe-error` | 探测过程中出错（看 `error` 字段） |

### ⚠️ 为什么 `arboard_backend` 是个**常量**

它是 `"UNOBSERVABLE"`，**没有第二条路径可以把它写成别的值**。

⇒ 「探针跑通了 ⇒ arboard 走了 Wayland」这个误读，
**在数据层就被堵死**（而不是靠文档里的一句提醒）。
⇒ 配套的单元测试 `arboard_backend_is_hardcoded_unobservable` 守着这条不变式。

---

## 4. 唯一可靠的取证途径（判据必须能证伪）

| `x11_fallback_reachable` | 环境 | 结论 |
|---|---|---|
| `true` | `DISPLAY` 存在 ⇒ **XWayland 开着** ⇒ arboard 的 X11 回退**物理上可达** | ⛔ **不得**声称「已验证 arboard 用了 Wayland」⇒ 如实记「**无法证明**」 |
| `false` | `DISPLAY` 不存在 ⇒ **XWayland 关着** ⇒ X11 回退**物理上不可能成功** | ✅ 在此会话上跑 `stage0-probe`（arboard 版）**成功即证明**走了 Wayland |

⇒ 换句话说：**关掉 XWayland，会把「回退」这条退路变成物理上不可达**，
探针的成功才具备证明力。

⚠️ 这不是「Wayland 不可用」—— 两者不可混。
本探针测的是「data-control 可用」，与 arboard 的后端选择是**两件事**。

---

## 5. 现状（**务必连着读**）

| 项 | 状态 |
|---|---|
| 编译（Linux，`x86_64-unknown-linux-gnu`） | ✅ **实测通过**（`cargo clippy --target x86_64-unknown-linux-gnu --features platform-common/wayland-data-control -- -D warnings`） |
| 编译（macOS / Windows） | ✅ 通过（此平台上退化为「如实报『不是 Wayland 会话』」） |
| CI 里的运行 | ✅ 每个 commit 都在 Linux runner 上跑 ⇒ 断言它**如实报「不是 Wayland 会话」**（不许在没有合成器时给正面结论） |
| **对着真实 Wayland 合成器跑** | ⛔ **从未跑过** —— 本仓没有 Wayland 环境 ⇒ G0-5 的 Wayland 半边**仍未实测** |

⚠️ 最后一行是**最重要的一行**：
本探针的**逻辑**（连接、协议握手、MIME 枚举、四种表示探测、往返）**还没在真实合成器上跑过一次**。
⇒ 需要一个真实 Wayland 会话（GNOME / KDE / sway / wlroots）才能把 G0-5 推进到「已实测」。

---

## 6. 相关文件

| 文件 | 作用 |
|---|---|
| [`docs/design/stage0-support-matrix.md`](../../docs/design/stage0-support-matrix.md) §2.3 ② / §3 ② / §5 | G0-5 的台账与口径 |
| [`docs/design/stage0-raw-representation-matrix.md`](../../docs/design/stage0-raw-representation-matrix.md) §1.4 | Wayland 的原生表示格式 |
| `platform/common/src/lib.rs` 的 `detect_display_server` | arboard 版探针的 `display_server` 字段（**环境变量推断**，≠ 实际后端） |
