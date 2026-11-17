# 原始表示差异清单（G0-2）

> **本文件回答的问题**：同一个剪贴板内容，在三个平台上**原生长什么样**？
> 四种表示（纯文本 / HTML / 图片 / 文件列表）各自的**原生格式**、
> `arboard` 的**读取与写回**分别落到什么、哪些能共存、哪些能被完整还原。
>
> **唯一机器可读来源**：探针 JSON 的 `representations` 字段
> （`core::RepresentationProbe`，固定四项、固定顺序：`text` / `html` / `image` / `file_list`）。
> **本文件的每个结论都能指到**：① 探针 JSON（实测）② `arboard` 3.7.0 源码行号（源码依据）。
>
> ⚠️ **口径纪律**：
> 1. **「实测」与「源码依据」分列** —— 源码读得出「会怎么表示」，但**不等于**「本机跑过」。
> 2. **「未验证」≠「不支持」**（总纲 §14）。
> 3. 本清单**不含任何剪贴板内容** —— 只有格式名、长度、条目数。

---

## 0. 一句话结论（先读这个）

> **四种表示在三个平台上的原生格式各不相同；`arboard` 把它们统一成
> 「纯文本 / HTML 字符串 / RGBA8 像素 / 路径列表」四种内部形态。**
>
> ⇒ **像素级保真可得，字节级保真不可得**（图片除外，见 §4），
> ⇒ **多表示共存时，`arboard` 的写回是「独占式」的**：一次 `set_*` 会清空剪贴板，
> **只有 `set_html(html, alt)` 一次能写回两种表示**。
> ⇒ 3.0 若要「原始表示完整保真」，**不能只靠 `arboard`**（阶段 1 决策项，见 §6）。

---

## 1. 四种原生表示 × 平台的对照表

**读**列 = `arboard` 从平台原生格式**读出**时做了什么；
**写**列 = `arboard` 写回时**落到**平台的什么原生格式。

### 1.1 macOS（NSPasteboard）

| 表示 | 平台原生类型 | 读（`arboard`） | 写（`arboard`） |
|---|---|---|---|
| 纯文本 | `NSPasteboardTypeString`（`public.utf8-plain-text`） | `get().text()` → UTF-8 `String` | `set().text()` → 写 `NSPasteboardTypeString` |
| HTML | `NSPasteboardTypeHTML`（`public.html`） | `get().html()` → UTF-8 `String` | `set().html(html, alt)` → 写 `NSPasteboardTypeHTML` **+** `NSPasteboardTypeString`(=alt) |
| 图片 | `NSPasteboardTypeTIFF`（`public.tiff`） | `get().image()` → **解码 TIFF → RGBA8** | `set().image()` → RGBA8 → `NSImage` → **TIFF** |
| 文件列表 | `public.file-url`（`NSURL`） | `get().file_list()` → `Vec<PathBuf>` | `set().file_list()` → `public.file-url` |

**源码依据**：`arboard-3.7.0/src/platform/osx.rs:215-278`（读）、`:291-392`（写）。

### 1.2 Windows（Win32 剪贴板）

| 表示 | 平台原生格式 | 读（`arboard`） | 写（`arboard`） |
|---|---|---|---|
| 纯文本 | `CF_UNICODETEXT` | `get().text()` → UTF-8 `String`（宽字符转 UTF-8） | `set().text()` → `CF_UNICODETEXT` |
| HTML | 注册格式 `"HTML Format"` | `get().html()` → UTF-8 `String` | `set().html(html, alt)` → 写 `"HTML Format"` **+** `CF_UNICODETEXT`(=alt) |
| 图片 | 注册格式 `"PNG"` **+** `CF_DIBV5` | `get().image()` → **优先读 `"PNG"`**，否则读 `CF_DIBV5` → RGBA8 | `set().image()` → **写 `"PNG"` + `CF_DIBV5`**（PNG 先写，兼容性更好） |
| 文件列表 | `CF_HDROP` | `get().file_list()` → `Vec<PathBuf>` | `set().file_list()` → `CF_HDROP` |

**源码依据**：`arboard-3.7.0/src/platform/windows.rs:585-654`（读）、`:674-780`（写）、
`:132-168`（`add_png_file`，注册 `"PNG"` 格式，**不是**文件拖放 ⇒ 写图后剪贴板里**不会**多出文件列表）。

### 1.3 Linux / X11（atoms）

| 表示 | 平台原生 target | 读（`arboard`） | 写（`arboard`） |
|---|---|---|---|
| 纯文本 | `UTF8_STRING`；回退顺序 `text/plain;charset=utf-8` → `text/plain;charset=UTF-8` → `STRING`（**ISO Latin-1**）→ `TEXT`（编码未知）→ `text/plain` | `get().text()` → UTF-8 `String`（命中 `STRING` 时按 Latin-1 解码） | `set().text()` → `UTF8_STRING` |
| HTML | `text/html` | `get().html()` → UTF-8 `String` | `set().html(html, alt)` → 写 `text/html` **+** `UTF8_STRING`(=alt) |
| 图片 | `image/png` | `get().image()` → **解码 PNG → RGBA8** | `set().image()` → RGBA8 → **编码 PNG** |
| 文件列表 | `text/uri-list` | `get().file_list()` → `Vec<PathBuf>` | `set().file_list()` → `text/uri-list` |

**源码依据**：`arboard-3.7.0/src/platform/linux/x11.rs:60-100`（atoms 定义）、
`:971-988`（`get_text` 的 target 顺序）、`:990-1100`（写）。

⚠️ **X11 特有差异**：文本 target 有 **6 个回退档**，其中 `STRING` 是 **ISO Latin-1**
⇒ 一个只提供 Latin-1 的应用，其文本在 X11 上会被按 Latin-1 解码（**不丢字，但非 UTF-8 语义**）。
另两个平台没有这层回退。

### 1.4 Linux / Wayland（data-control）

| 表示 | 平台原生 MIME | 读（`arboard`） | 写（`arboard`） |
|---|---|---|---|
| 纯文本 | `text/plain;charset=utf-8` | `get().text()` → UTF-8 `String` | `set().text()` |
| HTML | `text/html` | `get().html()` → UTF-8 `String` | `set().html(html, alt)` → `text/html` **+** 纯文本(=alt) |
| 图片 | `image/png` | `get().image()` → **解码 PNG → RGBA8** | `set().image()` → **编码 PNG** |
| 文件列表 | `text/uri-list` | `get().file_list()` → `Vec<PathBuf>` | `set().file_list()` |

**源码依据**：`arboard-3.7.0/src/platform/linux/wayland.rs:122-260`。
⚠️ **本节是源码依据，不是实测** —— 见 §5 的口径声明。

---

## 2. 「读一次只能拿一种」是**用法**限制，不是平台事实

`arboard` 的 `Clipboard::get()` 返回的是**构建器**，不是「最佳表示」的快照：

- `Get::text()` / `Get::html()` / `Get::image()` / `Get::file_list()` 各自 `consume self`
  ⇒ **同一个 `Get` 只能取一种**（这是 Rust 所有权限制）；
- 但**每次 `get()` 都是独立的一次平台读取** ⇒ **可以连着取四种**。

⇒ 探针的实现是**连做四次 `get()`**，四种表示**同时存在**时会被**全部**读到。

**平台证据**（macOS）：`NSPasteboard` 的四种类型是**并存**的独立 type
（`osx.rs:215-278` 各自 `dataForType:` / `readObjectsForClasses:`），
读其中一种**不会**清掉另一种。

⇒ **四种表示可以同时存在于同一份剪贴板内容上**（从网页复制一段富文本 ⇒ 纯文本 + HTML 同时在）。

---

## 3. 写回是**独占式**的 —— 唯一例外是 `set_html`

| 平台 | `set_text` / `set_image` / `set_file_list` 的行为 | 源码依据 |
|---|---|---|
| macOS | **显式 `self.clipboard.clear()` 后再写** ⇒ 只剩一种表示 | `osx.rs:292`（text）、`:347`（image）、`:364`（file_list） |
| Windows | `set_image` 显式 `clipboard_win::raw::empty()`；`set_text`/`set_html` 经 `set_string`（内部先清空） | `windows.rs:716-726, 677` |
| X11 / Wayland | `set_*` 写一组 target 并**接管 selection owner** ⇒ 旧 owner 的表示全部消失 | `linux/x11.rs:1005, 1043`；`linux/wayland.rs:145, 185` |

**唯一能一次写两种表示的调用**：`set_html(html, alt_text)`
⇒ macOS 写 `NSPasteboardTypeHTML` + `NSPasteboardTypeString`；
Windows 写 `"HTML Format"` + `CF_UNICODETEXT`；
X11/Wayland 写 `text/html` + `UTF8_STRING`/纯文本。

⚠️ **Windows 的小差异**：`set_html(html, None)` 在 Windows 上仍会写一个**空字符串**
（`windows.rs:691-696`：`None` ⇒ `String::new()`）⇒ 「只有 HTML 没有纯文本」这一情形，
在 Windows 上写回后会多出一个空的纯文本表示；另两个平台不会。

⇒ **产品含义**：3.0 想「原样回贴一份富文本」，**必须**走 `set_html(html, alt)`，
不能用「先写 HTML 再写文本」两次调用（第二次会把第一次清掉）。

---

## 4. 图片：像素级可逆，字节级不可逆

`arboard` 三个平台后端**都把图片解码成 RGBA8 再返回**
（`osx.rs:241`、`windows.rs:213`、`linux/x11.rs:1055`、`linux/wayland.rs:201`），
写回时按平台**重新编码**。

| 平台 | 原生编码 | 读出形态 | 写回编码 | 像素是否逐字节可逆 |
|---|---|---|---|---|
| macOS | TIFF | RGBA8 | TIFF | ✅ **实测可逆**（见 §5） |
| Windows | `"PNG"` + `CF_DIBV5` | RGBA8 | `"PNG"` + `CF_DIBV5` | ✅ 无损编码（PNG/DIB 均无损） |
| X11 | `image/png` | RGBA8 | `image/png` | ✅ 无损编码 |
| Wayland | `image/png` | RGBA8 | `image/png` | ✅ 无损编码 |

⇒ **原始表示（TIFF 字节 / DIBV5 字节）与 `arboard` 往返后的字节不同**，
但**像素相同** ⇒ 3.0 若要「同一张图跨平台搬运且字节级一致」，需自建编解码路径或改用平台原生 API。

---

## 5. 实测证据（本机 macOS）

> **采集环境**：macOS 27.2.1 (26B131) / arm64 (Apple M4) / 24 GiB /
> rustc 1.100.0 / `arboard` 3.7.0 / 探针 `tools/stage0-probe`。
> ⚠️ **只读模式**不改动剪贴板；**写回模式**会短暂写入哨兵（图片 + 文本）后恢复原状。

### 5.1 四种表示的枚举（探针只读模式原始输出节选）

```json
"representations": [
  { "kind": "text", "present": true, "len": 0, "item_count": null, "error": null },
  { "kind": "html", "present": false, "len": 0, "item_count": null, "error": "The clipboard contents were not available in the requested format or the clipboard is empty." },
  { "kind": "image", "present": false, "len": 0, "item_count": null, "error": "The clipboard contents were not available in the requested format or the clipboard is empty." },
  { "kind": "file_list", "present": false, "len": 0, "item_count": null, "error": "The clipboard contents were not available in the requested format or the clipboard is empty." }
]
```

⚠️ **「present = false」不区分「平台没有这种表示」与「有但读失败」** ——
`arboard` 对两者可能返回同一个错误码 ⇒ **区分它们就是猜测**。
⇒ 报告里**必须**带着 `error` 一起读。

### 5.2 写回往返（探针写回模式原始输出节选）

```json
"write_back_ok": true,
"roundtrip_ok": true,
"image_roundtrip_ok": true,
"restore_ok": true,
"error": null
```

- `roundtrip_ok` = **文本**哨兵往返（写入 → 捕获 → 写回 → 读回逐字节相等）；
- `image_roundtrip_ok` = **图片**哨兵往返（2×2 不透明 RGBA → 捕获 → 写回 → 读回**逐字节**相等）；
- `restore_ok` = 原内容已恢复（本次原内容是空字符串，写回前后 `pbpaste` 均为 0 字节 ⇒ 一致）。

### 5.3 图片往返的无损性（额外实测，macOS）

| 样本 | 写入字节 | 读回字节 | 逐字节一致 |
|---|---|---|---|
| 2×2 全不透明（红/绿/蓝/白） | 16 | 16 | ✅ |
| 2×2 **alpha = 128** | 16 | 16 | ✅ |
| 2×2 **alpha = 0**（全透明） | 16 | 16 | ✅ |
| 64×64 全不透明渐变 | 16 384 | 16 384 | ✅ |

⇒ **macOS 的 TIFF 往返不损失 alpha，也不改写像素值**
⇒ 探针的图片哨兵判据（逐字节相等）是**可证伪**的，而不是「差不多就算过」。

⚠️ **本节只覆盖 macOS**。Windows / X11 / Wayland 的同一判据由 CI 的 `probe` job 断言
（`image_roundtrip_ok` 必须为 `true`，否则 job 直接红）。

---

## 6. 对 3.0 的产品影响（阶段 1 必读）

| # | 结论 | 依据 | 阶段 1 要做什么 |
|---|---|---|---|
| 1 | **四种表示必须分别存储**，不能只留一种 | 总纲 §4.2 规则 5 | 存储模型按「表示」建表或按 JSON blob 存**全部**表示 |
| 2 | **回贴富文本必须用 `set_html(html, alt)` 一次写完** | §3 | 写入层提供「成对写回」API，不要拆成两次 `set_*` |
| 3 | **图片只能像素级保真**，字节级保真需自建编解码 | §4 | 若产品需要字节级保真 ⇒ 走平台原生 API（阶段 1 评估） |
| 4 | **X11 文本有 6 档 target 回退**，含 Latin-1 | §1.3 | 内部模型统一 UTF-8；落库前记录「原始 target」以便回放 |
| 5 | **探针的 `present=false` 不等于「平台不支持」** | §5.1 | 台账里区分「实测无」与「未验证」 |
| 6 | **Windows 的 `set_html(html, None)` 会多写一个空纯文本** | §3 | 已知差异，写进差异矩阵即可，不必修 |

---

## 7. 本清单的证据边界（务必一起读）

| 项 | 状态 | 说明 |
|---|---|---|
| macOS 四种表示的**读** | ✅ **实测** | 本机探针只读模式，§5.1 |
| macOS 文本 / 图片**写回往返** | ✅ **实测** | 本机探针写回模式，§5.2 |
| macOS 图片**无损性**（含 alpha） | ✅ **实测** | §5.3 |
| Windows 四种表示 | ⏳ **源码依据** + CI 待实测 | §1.2；CI `probe` job 会断言 `image_roundtrip_ok` |
| Linux / X11 四种表示 | ⏳ **源码依据** + CI 待实测 | §1.3；同上 |
| Linux / Wayland 四种表示 | ⏳ **源码依据**，**无任何实测** | §1.4；⚠️ **G0-5 未满足**，且 `arboard` 的 Wayland 后端默认不编译、初始化失败会静默回退 X11 ⇒ **不得**把本节读作「Wayland 支持」 |
| 「四种表示可同时存在」的**跨平台实测** | ⛔ **未做** | §2 是源码依据（macOS 的 NSPasteboard 类型并存机制） |
