//! 架构守卫（总纲 §4.2 规则 1 的**类型侧** / G4-6）：core 是**唯一事实源**。
//!
//! 这条规则原先只写在散文里 ⇒ 靠人记。本次把它变成机器判据：
//! 任何往 `platform/*` 里塞一个与 core 同名的类型、或让平台层不依赖 core 的改动，
//! 都必须先改这条守卫并说明理由。
//!
//! ⚠️ **本文件只管「类型」这一半；「依赖」那一半在 Python 守卫里**：
//!   · `Scripts/lint-core-dependencies.py` ⇒ **core 不得依赖任何 OS / UI / 剪贴板 crate**
//!     （用真正的 TOML 解析器 `tomllib`，不是行扫描 —— 行扫描漏过根级点号键与内联表，
//!     2026-11-16 第六轮独立核验实测那是**真绕过**）；
//!     同时它还断言**每个 platform crate 都声明了 core 依赖**（同样用 `tomllib` 解析，
//!     ⇒ 不受 manifest 写法影响 ⇒ 零假红 —— 第八轮核验 F3）。
//!   · 本文件 ⇒ 平台层不重定义 core 类型 / 平台层的源码**真的用了** core 的类型
//!     （⚠️ 第八轮核验 F3：原先这里是**字面子串匹配** `core = { workspace = true }`
//!      ⇒ Cargo 同样接受 `core.workspace = true` 等价写法 ⇒ 合法 manifest **假红**）。
//!
//! ⚠️ 为什么依赖守卫不放进本文件：解析器要读 `core/Cargo.toml`，
//!   而 **core 不得有任何依赖** ⇒ 解析器不能进 core 的 `[dependencies]`；
//!   放进 `[dev-dependencies]` 虽合法，但会让「core 无依赖」从**字面为真**
//!   退化成「core 无运行时依赖」⇒ 宁可把守卫放在 core 之外。

use std::collections::BTreeSet;
use std::path::{Path, PathBuf};

fn repo_root() -> PathBuf {
    // ⚠️ `CARGO_MANIFEST_DIR` 已经指向 **`core/`** ⇒ **退一级**就是 workspace 根。
    //   （退两级会退到 `<repo>/..` ⇒ 扫的是**仓库外面**的目录 ⇒
    //     平台层目录根本没进视野 ⇒ 守卫恒绿 ⇒ **整台守卫是空的**。
    //     2026-11-16 第六轮核验后的变异套件实测抓到了这个错。）
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("core/ 必须在 workspace 根下")
        .to_path_buf()
}

/// 一切能「定义一个类型」的关键字。
const TYPE_DEFINITION_KEYWORDS: [&str; 5] = ["struct", "enum", "trait", "type", "union"];

/// 一个类型定义。
#[derive(Debug, Clone, PartialEq, Eq)]
struct TypeDef {
    /// 行号（1-based）。
    line: usize,
    /// `struct` / `enum` / `trait` / `type` / `union`。
    keyword: &'static str,
    /// 类型名。
    name: String,
    /// 是否**完全公开**（裸 `pub`）。
    ///
    /// ⚠️ `pub(crate)` / `pub(super)` / `pub(in …)` **不算**完全公开
    ///   ⇒ 它们不占用公开导出面 ⇒ 不进 core 的「受保护名字」集合。
    public: bool,
}

/// 把源码里的**注释与字符串字面量**替换成空格（**保留换行** ⇒ 行号不变）。
///
/// ⚠️ 为什么必须遮蔽：
///   ① 注释里写 `// pub struct Capture` 不是定义；
///   ② 字符串里写 `"struct Capture"`（比如测试夹具）也不是定义。
///   ⇒ 不遮蔽 ⇒ 误报（守卫永远红 ⇒ 等于没有守卫）。
fn mask_comments_and_strings(text: &str) -> String {
    let bytes = text.as_bytes();
    let mut out = bytes.to_vec();
    let n = bytes.len();
    let mut i = 0usize;
    while i < n {
        let c = bytes[i];
        match c {
            b'/' if i + 1 < n && bytes[i + 1] == b'/' => {
                while i < n && bytes[i] != b'\n' {
                    out[i] = b' ';
                    i += 1;
                }
            }
            b'/' if i + 1 < n && bytes[i + 1] == b'*' => {
                // 块注释（Rust 里**可嵌套**）
                // ⚠️ 开启的 `/*` 要**先消费掉**并把 depth 置 1 ——
                //   否则它会被下面的「嵌套开启」判定再算一次 ⇒ depth = 2
                //   ⇒ 闭合只减到 1 ⇒ **注释一直吃到文件尾**（真实踩过：
                //   这会让文件后半段全部被遮蔽）。
                out[i] = b' ';
                out[i + 1] = b' ';
                i += 2;
                let mut depth = 1usize;
                while i < n && depth > 0 {
                    if bytes[i] == b'\n' {
                        i += 1;
                        continue;
                    }
                    if i + 1 < n && bytes[i] == b'/' && bytes[i + 1] == b'*' {
                        out[i] = b' ';
                        out[i + 1] = b' ';
                        depth += 1;
                        i += 2;
                        continue;
                    }
                    if i + 1 < n && bytes[i] == b'*' && bytes[i + 1] == b'/' {
                        out[i] = b' ';
                        out[i + 1] = b' ';
                        depth -= 1;
                        i += 2;
                        continue;
                    }
                    out[i] = b' ';
                    i += 1;
                }
            }
            b'"' => {
                out[i] = b' ';
                i += 1;
                while i < n {
                    if bytes[i] == b'\\' && i + 1 < n {
                        out[i] = b' ';
                        out[i + 1] = b' ';
                        i += 2;
                        continue;
                    }
                    if bytes[i] == b'"' {
                        out[i] = b' ';
                        i += 1;
                        break;
                    }
                    if bytes[i] != b'\n' {
                        out[i] = b' ';
                    }
                    i += 1;
                }
            }
            b'r' if i + 1 < n && (bytes[i + 1] == b'"' || bytes[i + 1] == b'#') => {
                // raw string：`r"..."` / `r#"..."#`
                let mut j = i + 1;
                let mut hashes = 0usize;
                while j < n && bytes[j] == b'#' {
                    hashes += 1;
                    j += 1;
                }
                if j < n && bytes[j] == b'"' {
                    j += 1;
                    loop {
                        if j >= n {
                            break;
                        }
                        if bytes[j] == b'"' {
                            let mut k = j + 1;
                            let mut h = 0usize;
                            while k < n && h < hashes && bytes[k] == b'#' {
                                h += 1;
                                k += 1;
                            }
                            if h == hashes {
                                j = k;
                                break;
                            }
                        }
                        if bytes[j] != b'\n' {
                            out[j] = b' ';
                        }
                        j += 1;
                    }
                    for k in out.iter_mut().take(j).skip(i) {
                        if *k != b'\n' {
                            *k = b' ';
                        }
                    }
                    i = j;
                } else {
                    i += 1;
                }
            }
            b'\'' => {
                // 字符字面量 `'x'` / `'\n'`；否则是**生命周期** `'a`（跳过引号即可）
                if i + 1 < n && bytes[i + 1] == b'\\' {
                    i += 2;
                    while i < n && bytes[i] != b'\'' {
                        if bytes[i] != b'\n' {
                            out[i] = b' ';
                        }
                        i += 1;
                    }
                    if i < n {
                        out[i] = b' ';
                        i += 1;
                    }
                } else if i + 2 < n && bytes[i + 2] == b'\'' {
                    out[i] = b' ';
                    out[i + 1] = b' ';
                    out[i + 2] = b' ';
                    i += 3;
                } else {
                    out[i] = b' ';
                    i += 1;
                }
            }
            _ => i += 1,
        }
    }
    // 反斜杠转义字符串（`b"..."`）的前缀 b 已在上面按普通字节处理，
    // 字符串本体仍会被上面的 `b'"'` 分支遮蔽 ⇒ 足够。
    String::from_utf8(out).unwrap_or_else(|_| text.to_string())
}

/// 判断一个类型定义是不是**完全公开**（裸 `pub`）。
///
/// ⚠️ `pub(crate)` / `pub(super)` / `pub(in …)` 的**前一个 token 是 `)`** ⇒ 不算。
fn definition_is_public(masked: &str, keyword_start: usize) -> bool {
    let bytes = masked.as_bytes();
    let mut i = keyword_start;
    while i > 0 && matches!(bytes[i - 1], b' ' | b'\t' | b'\r' | b'\n') {
        i -= 1;
    }
    let end = i;
    while i > 0 && (bytes[i - 1].is_ascii_alphanumeric() || bytes[i - 1] == b'_') {
        i -= 1;
    }
    &masked[i..end] == "pub"
}

/// 在**已遮蔽**的源码里找出**全部**类型定义。
///
/// ⚠️ 匹配的是「关键字后面（跳过任意空白）紧跟名字」——
///   ⇒ `pub struct Capture`、`pub struct\nCapture`、`pub struct /* c */ Capture`
///   全部命中（第五轮核验发现：按行匹配的写法会漏掉跨行与带注释的两种）。
///
/// ⚠️ **按名字匹配，不按「kind + 名字」**（第五轮独立核验发现，Medium）：
///   forbidden 列表若写死「kind + 名字」⇒ **任何 kind 变化都逃逸**：
///     · `pub enum Capture`        ⇒ 逃逸
///     · `pub trait Capture`       ⇒ 逃逸
///     · `pub struct ContentKind`  ⇒ 逃逸
///     · `pub type Capture = u32`  ⇒ **别名** ⇒ 逃逸
///   ⇒ 而「core 是唯一事实源」这条规则关心的是**名字**：
///   平台层再定义一个叫 `Capture` 的东西（不论 struct/enum/trait/别名）
///   都会让「同名两份」成立（别名还会**占用公开导出面**）。
fn find_type_definitions(masked: &str) -> Vec<TypeDef> {
    let bytes = masked.as_bytes();
    let n = bytes.len();
    let mut hits = Vec::new();
    let mut i = 0usize;
    while i < n {
        let c = bytes[i];
        if !(c.is_ascii_alphabetic() || c == b'_') {
            i += 1;
            continue;
        }
        let start = i;
        while i < n && (bytes[i].is_ascii_alphanumeric() || bytes[i] == b'_') {
            i += 1;
        }
        let word = &masked[start..i];
        let Some(kw) = TYPE_DEFINITION_KEYWORDS.iter().find(|k| **k == word) else {
            continue;
        };
        // 关键字后跳过空白（**含换行**）⇒ 跨行定义也能命中
        let mut j = i;
        while j < n && matches!(bytes[j], b' ' | b'\t' | b'\r' | b'\n') {
            j += 1;
        }
        if j >= n || !(bytes[j].is_ascii_alphabetic() || bytes[j] == b'_') {
            continue;
        }
        let nstart = j;
        while j < n && (bytes[j].is_ascii_alphanumeric() || bytes[j] == b'_') {
            j += 1;
        }
        let name = masked[nstart..j].to_string();
        let line = masked[..start].bytes().filter(|b| *b == b'\n').count() + 1;
        hits.push(TypeDef {
            line,
            keyword: kw,
            name,
            public: definition_is_public(masked, start),
        });
    }
    hits
}

/// 递归收集目录下**所有** `.rs` 文件。
///
/// ⚠️ **必须递归**（2026-11-16 第五轮独立核验发现，High）：
///   原实现只扫 `platform/<p>/src` 的**一层** ⇒ 平台层一旦新增子模块目录
///   （Rust 常规做法 `src/foo/mod.rs`），该目录下的类型定义就**完全脱离守卫视野**
///   ⇒ 实测：把 `pub struct Capture` 放进 `platform/macos/src/inner/mod.rs`
///   ⇒ build / clippy / fmt **三道门全绿** + 守卫放行 ⇒ **真绕过**。
fn collect_rs_files(dir: &Path, out: &mut Vec<PathBuf>) {
    let Ok(entries) = std::fs::read_dir(dir) else {
        return;
    };
    for entry in entries.flatten() {
        let path = entry.path();
        if path.is_dir() {
            collect_rs_files(&path, out);
        } else if path.extension().and_then(|e| e.to_str()) == Some("rs") {
            out.push(path);
        }
    }
}

/// core **公开**的类型名集合 —— **从 core 的源码里推导**，不是手抄的清单。
///
/// ⚠️ **为什么必须推导，不能手抄**（2026-11-16 第六轮独立核验发现，Medium）：
///   原先是一份手写的 `const CORE_TYPE_NAMES: [&str; 7]` ⇒
///   core 新增类型时**没人记得加进清单** ⇒ 平台层就可以定义同名类型而守卫全绿。
///   实测：core 当时已有 **10** 个公开类型，手写清单只列了 **7** 个
///   ⇒ `ImageFingerprint` / `EmptyReadBack` / `RestoreSemanticsInputs`
///   **三个是漏的** ⇒ 平台层定义它们**不会**被守卫抓住。
///   ⇒ 这正是本仓反复栽的「手抄副本必然腐烂」⇒ 现在从源头推导。
fn core_type_names() -> BTreeSet<String> {
    let mut names = BTreeSet::new();
    let src_dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("src");
    let mut files = Vec::new();
    collect_rs_files(&src_dir, &mut files);
    for path in files {
        let Ok(text) = std::fs::read_to_string(&path) else {
            continue;
        };
        let masked = mask_comments_and_strings(&text);
        for def in find_type_definitions(&masked) {
            if def.public {
                names.insert(def.name);
            }
        }
    }
    names
}

/// 一切能「定义一个**公开条目**」的关键字（类型 + 函数 + 常量 + 模块）。
///
/// ⚠️ 为什么类型之外还要这些：交叉验证时，平台层 `use core::evaluate_restore_semantics`
///   导入的是**函数** ⇒ 它不在「类型集合」里 ⇒ 若只拿类型集合去对，
///   就会把**函数**误报成「扫描器失灵」⇒ 守卫永远红 ⇒ 等于没有守卫。
const PUBLIC_ITEM_KEYWORDS: [&str; 9] = [
    "struct", "enum", "trait", "type", "union", "fn", "const", "static", "mod",
];

/// 出现在 `pub` 与定义关键字之间的**修饰符**（第九轮核验 Low-4）。
///
/// ⚠️ `const` **不在**这个列表里 —— 它既可能是修饰符（`const fn`），
///   也可能是定义关键字（`const K = 1`）⇒ 只能**看下一个 token** 才能区分。
const PUBLIC_ITEM_MODIFIERS: [&str; 4] = ["async", "unsafe", "extern", "default"];

/// core **公开条目**的名字集合（类型 + 函数 + 常量 + 静态量 + 模块）。
///
/// ⚠️ 这是**推导链的第二条独立输出** —— 用它做交叉验证：
///   「平台层 import 的每个 core 名字，都必须在这个集合里」⇒
///   若扫描器失灵（漏掉真实存在的公开条目），平台层的 import 会立刻暴露。
fn core_public_item_names() -> BTreeSet<String> {
    let mut names = BTreeSet::new();
    let src_dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("src");
    let mut files = Vec::new();
    collect_rs_files(&src_dir, &mut files);
    for path in files {
        let Ok(text) = std::fs::read_to_string(&path) else {
            continue;
        };
        let masked = mask_comments_and_strings(&text);
        for def in find_type_definitions(&masked) {
            if def.public {
                names.insert(def.name);
            }
        }
        names.extend(find_public_item_names(&masked));
    }
    names
}

/// 在**已遮蔽**的源码里找出**全部公开条目**的名字（函数 / 常量 / 静态量 / 模块 …）。
///
/// ⚠️ 认的形态：`pub` + **可选修饰符** + 定义关键字 + 名字：
///   `pub fn f` / `pub const C` / `pub static S` / `pub mod m` ⇒ 命中；
///   `pub async fn f` / `pub unsafe fn f` / `pub const fn f` / `pub extern "C" fn f` ⇒ **也命中**
///   （第九轮核验 Low-4：原先只认「`pub` 后紧跟关键字」⇒ 这些形态整个漏掉，
///    且 `pub const fn k` 还会把字面量 `"fn"` 收成名字）；
///   `pub(crate) fn f` / `pub use x::Y` ⇒ **不**命中（不占用公开导出面 / 不是定义）。
///
/// ⚠️ **本函数是文本扫描** ⇒ `impl` 块里的 `pub fn` 方法**也会**被收进来
///   ⇒ 集合是**真实导出面的超集**（对交叉验证无害：宁可多收，不可漏收）。
fn find_public_item_names(masked: &str) -> BTreeSet<String> {
    let bytes = masked.as_bytes();
    let n = bytes.len();
    let mut names = BTreeSet::new();
    let mut i = 0usize;
    while i < n {
        // 找 `pub` token
        if !(bytes[i].is_ascii_alphabetic() || bytes[i] == b'_') {
            i += 1;
            continue;
        }
        let start = i;
        while i < n && (bytes[i].is_ascii_alphanumeric() || bytes[i] == b'_') {
            i += 1;
        }
        let word = &masked[start..i];
        if word != "pub" {
            continue;
        }
        // `pub` 后面跳过空白 ⇒ 找定义关键字（可能夹着修饰符）
        let mut j = i;
        while j < n && matches!(bytes[j], b' ' | b'\t' | b'\r' | b'\n') {
            j += 1;
        }
        let mut kw = "";
        loop {
            let ks = j;
            let mut ke = ks;
            while ke < n && (bytes[ke].is_ascii_alphanumeric() || bytes[ke] == b'_') {
                ke += 1;
            }
            if ke == ks {
                break; // 没有标识符了
            }
            let token = &masked[ks..ke];
            if PUBLIC_ITEM_MODIFIERS.contains(&token) {
                // 修饰符 ⇒ 跳到下一个 token 继续找关键字
                let mut next = ke;
                while next < n && matches!(bytes[next], b' ' | b'\t' | b'\r' | b'\n') {
                    next += 1;
                }
                j = next;
                continue;
            }
            if token == "const" {
                // ⚠️ `const` 既是修饰符（`const fn`）也是定义关键字（`const K = 1`）
                //   ⇒ 只能**看下一个 token** 才能区分。
                let mut peek = ke;
                while peek < n && matches!(bytes[peek], b' ' | b'\t' | b'\r' | b'\n') {
                    peek += 1;
                }
                let ps = peek;
                while peek < n && (bytes[peek].is_ascii_alphanumeric() || bytes[peek] == b'_') {
                    peek += 1;
                }
                if &masked[ps..peek] != "fn" {
                    // 是 `const` 条目本身 ⇒ 名字就在 `const` 后面
                    kw = token;
                    j = ke;
                    break;
                }
                // `const fn` ⇒ `const` 是修饰符 ⇒ 继续
                let mut next = ke;
                while next < n && matches!(bytes[next], b' ' | b'\t' | b'\r' | b'\n') {
                    next += 1;
                }
                j = next;
                continue;
            }
            kw = token;
            j = ke;
            break;
        }
        if !PUBLIC_ITEM_KEYWORDS.contains(&kw) {
            continue;
        }
        // 关键字后跳过空白 ⇒ 找名字
        let mut k = j;
        while k < n && matches!(bytes[k], b' ' | b'\t' | b'\r' | b'\n') {
            k += 1;
        }
        let nstart = k;
        while k < n && (bytes[k].is_ascii_alphanumeric() || bytes[k] == b'_') {
            k += 1;
        }
        if k > nstart {
            names.insert(masked[nstart..k].to_string());
        }
        i = k;
    }
    names
}

/// 从**平台层源码**里解析出 `use core::…` 导入的**根条目名**。
///
/// ⚠️ 为什么用平台层的 import 做**交叉验证**（第八轮核验 F2 的修法）：
///   推导集合（`core_type_names`）与平台层的 import 是**两个独立来源** ⇒
///   两者对不上 ⇒ 说明**推导链坏了**（扫描器漏掉了真实存在的公开条目）
///   ⇒ 这比「手抄一份登记名单」强：登记名单只是**第二个会腐烂的真值**，
///   而 import 是**事实**。
///
/// ⚠️ 形态覆盖：
///   · `use core::Capture;`                ⇒ `Capture`
///   · `use core::{A, B, c};`               ⇒ `A` / `B` / `c`
///   · `use core::{A, B as C};`             ⇒ `A`（`as` 后的别名不是 core 的根条目）
///   · `use ::core::A;`                    ⇒ `A`
///   · `use core::foo::Bar;`               ⇒ `foo`（根条目是模块 `foo`）
fn core_use_names(masked: &str) -> BTreeSet<String> {
    let bytes = masked.as_bytes();
    let n = bytes.len();
    let mut names = BTreeSet::new();
    let mut i = 0usize;
    while i < n {
        // 找 `use` token
        if !(bytes[i].is_ascii_alphabetic() || bytes[i] == b'_') {
            i += 1;
            continue;
        }
        let start = i;
        while i < n && (bytes[i].is_ascii_alphanumeric() || bytes[i] == b'_') {
            i += 1;
        }
        if &masked[start..i] != "use" {
            continue;
        }
        // `use` 后跳过空白 ⇒ 期望 `::core::` 或 `core::`
        let mut j = i;
        while j < n && matches!(bytes[j], b' ' | b'\t' | b'\r' | b'\n') {
            j += 1;
        }
        if j + 1 < n && bytes[j] == b':' && bytes[j + 1] == b':' {
            j += 2;
        }
        let cstart = j;
        while j < n && (bytes[j].is_ascii_alphanumeric() || bytes[j] == b'_') {
            j += 1;
        }
        if &masked[cstart..j] != "core" {
            continue;
        }
        if j + 1 >= n || bytes[j] != b':' || bytes[j + 1] != b':' {
            continue;
        }
        j += 2;
        while j < n && matches!(bytes[j], b' ' | b'\t' | b'\r' | b'\n') {
            j += 1;
        }
        if j < n && bytes[j] == b'{' {
            // 花括号列表
            let mut k = j + 1;
            // ⚠️ `X as Y` ⇒ 只收 `X`（`Y` 是**本地别名**，不是 core 的根条目）
            //   ⇒ 第九轮核验 Low-3：原先连 `Y` 也收进集合 ⇒ 平台层一旦写
            //   `use core::{X as Y}` ⇒ 交叉验证会报「推导集合里找不到 Y」⇒ **假红**
            //   （守卫永远红 ⇒ 等于失效 —— 正是本文件自己反复警告的形态）。
            let mut skip_next = false;
            while k < n && bytes[k] != b'}' {
                if bytes[k].is_ascii_alphabetic() || bytes[k] == b'_' {
                    let ns = k;
                    while k < n && (bytes[k].is_ascii_alphanumeric() || bytes[k] == b'_') {
                        k += 1;
                    }
                    let name = &masked[ns..k];
                    if name == "as" {
                        skip_next = true;
                        continue;
                    }
                    if skip_next {
                        skip_next = false;
                        continue;
                    }
                    if name != "self" {
                        names.insert(name.to_string());
                    }
                    continue;
                }
                k += 1;
            }
            i = k.min(n);
        } else {
            let ns = j;
            while j < n && (bytes[j].is_ascii_alphanumeric() || bytes[j] == b'_') {
                j += 1;
            }
            if j > ns {
                // 只取**根条目**：`core::foo::Bar` ⇒ `foo`
                let first = &masked[ns..j];
                let root = first.split("::").next().unwrap_or(first);
                if root != "self" {
                    names.insert(root.to_string());
                }
            }
        }
    }
    names
}

#[test]
fn core_type_name_set_is_derived_and_cross_checked() {
    //! 守住「core 的受保护名字集合 = core 源码里的公开条目」这条推导链。
    //!
    //! ⚠️ **为什么不再有「登记名单」**（2026-11-16 第八轮独立核验 F2 的修法）：
    //!   原先这里有一份**手抄**的 `expected` 名单（10 个名字），断言是
    //!   `expected ⊆ derived`，而**注释声称**「core 新增了公开类型而没登记 ⇒ 变红」。
    //!   ⇒ **不成立**：`⊆` 永远成立 ⇒ 那份名单既不提供保护、又是**第二个会腐烂的真值**
    //!   （腐烂方向是「少写」⇒ 少写的那部分**根本不受保护** ⇒ 与第六轮修的病根同源）。
    //!   ⇒ 现在**删掉手抄名单**，改用**独立来源**交叉验证：
    //!     平台层 `use core::X` 里出现的每个 X，**必须**能在 core/src 的推导集合里找到。
    //!   ⇒ 收益：
    //!     · **零手抄副本** ⇒ 没有会腐烂的登记名单；
    //!     · core 新增公开类型**自动**受保护（不需要登记）；
    //!     · 扫描器若失灵（漏掉真实存在的公开条目）⇒ 平台层的 import 立刻暴露 ⇒ 变红。

    let names = core_type_names();

    assert!(
        !names.is_empty(),
        "从 core/src 推导出的公开类型集合为空 ⇒ 守卫失灵（不能给出「通过」结论）"
    );

    // ⚠️ **私有类型不进集合** —— `pub(crate)` 不占用公开导出面。
    assert!(
        !names.contains("BrokenCase"),
        "core 测试模块里的私有类型别名不该进受保护集合"
    );

    // ── 交叉验证：平台层 import 的每个 core 名字都必须在推导集合里 ──
    let all_items = core_public_item_names();
    let root = repo_root();
    let mut imported: BTreeSet<String> = BTreeSet::new();
    for platform in ["common", "macos", "windows", "linux"] {
        let dir = root.join("platform").join(platform).join("src");
        let mut files = Vec::new();
        collect_rs_files(&dir, &mut files);
        for path in files {
            let Ok(text) = std::fs::read_to_string(&path) else {
                continue;
            };
            let masked = mask_comments_and_strings(&text);
            for name in core_use_names(&masked) {
                imported.insert(format!("{platform}:{name}"));
            }
        }
    }

    assert!(
        !imported.is_empty(),
        "平台层一处 `use core::` 都没解析到 ⇒ 推导链或扫描器失灵（不能给出「通过」结论）"
    );

    let mut missing: Vec<String> = Vec::new();
    for entry in &imported {
        let name = entry.split_once(':').map(|(_, n)| n).unwrap_or(entry);
        if !all_items.contains(name) {
            missing.push(entry.clone());
        }
    }
    assert!(
        missing.is_empty(),
        "平台层 import 了 core 的条目，但 core/src 的推导集合里找不到：\n{}\n\
         ⇒ 扫描器漏掉了真实存在的公开条目（推导链坏了）—— 不能给出「通过」结论。",
        missing.join("\n")
    );
}

#[test]
fn masking_and_type_scanning_are_faithful() {
    //! 这条测试守住**两个判据零件自己** ——
    //!   `mask_comments_and_strings`（遮蔽注释与字符串）与
    //!   `find_type_definitions`（按名字 + 关键字匹配）。
    //!
    //! ⚠️ 为什么要单独守：
    //!   守卫漏报 ⇒ 平台层可以重定义 core 类型（第五轮核验 F1–F4，含**真绕过**）；
    //!   守卫误报 ⇒ 守卫永远红 ⇒ 久了没人看它 ⇒ 同样等于失效。

    // ── 遮蔽：注释与字符串里的「定义」不算定义 ──
    let masked = mask_comments_and_strings(
        "// pub struct Capture\n\
         /* pub enum Capture */\n\
         let s = \"pub struct Capture\";\n\
         let r = r#\"pub trait Capture\"#;\n\
         let c = '\\'';\n\
         struct Real;",
    );
    assert!(
        !masked.contains("Capture"),
        "注释/字符串里的 `Capture` 必须被遮蔽，否则守卫会误报：\n{masked}"
    );
    assert!(masked.contains("Real"), "真实代码不该被遮蔽");

    // ── 匹配：按名字 + 关键字，跨行 / 带注释 / 各种可见性 / 各种 kind ──
    // ⚠️ 这里用**与 core 无关**的名字（`Zzz`）⇒
    //   测的是**扫描器本身**能不能找到定义，而不是「core 恰好有个叫 Zzz 的类型」。
    for src in [
        "pub struct Zzz { x: u8 }",
        "struct Zzz { x: u8 }",
        "pub(crate) struct Zzz { x: u8 }",
        "pub(super) struct Zzz { x: u8 }",
        "pub(in crate::core) struct Zzz { x: u8 }",
        "pub\tstruct Zzz { x: u8 }",
        "pub struct\nZzz { x: u8 }",
        "pub struct /* 中间注释 */ Zzz { x: u8 }",
        "#[derive(Debug)]\npub struct Zzz { x: u8 }",
        "pub enum Zzz { A }",
        "pub trait Zzz { fn f(&self); }",
        "pub type Zzz = u32;",
        "pub union Zzz { a: u8 }",
    ] {
        let masked = mask_comments_and_strings(src);
        let defs = find_type_definitions(&masked);
        assert!(
            defs.iter().any(|d| d.name == "Zzz"),
            "`{src}` 必须被判为「一个类型定义」"
        );
    }

    // ── 可见性：裸 `pub` 才算「完全公开」 ──
    let visibility_cases = [
        ("pub struct Zzz { x: u8 }", true),
        ("struct Zzz { x: u8 }", false),
        ("pub(crate) struct Zzz { x: u8 }", false),
        ("pub(super) struct Zzz { x: u8 }", false),
        ("pub(in crate::core) struct Zzz { x: u8 }", false),
    ];
    for (src, expect_public) in visibility_cases {
        let masked = mask_comments_and_strings(src);
        let defs = find_type_definitions(&masked);
        let def = defs
            .iter()
            .find(|d| d.name == "Zzz")
            .unwrap_or_else(|| panic!("`{src}` 必须被判为定义"));
        assert_eq!(
            def.public, expect_public,
            "`{src}` 的「完全公开」判定不对（裸 pub 之外的一律不算）"
        );
    }

    // ── 反向对照：不是定义的写法**不能**被当成定义 ──
    for src in [
        "pub struct CaptureBuffer { x: u8 }",
        "pub struct CaptureState { x: u8 }",
        "pub struct Capture2 { x: u8 }",
        "pub struct Capture_ { x: u8 }",
        "pub enum ContentKindExtra { A }",
        "pub struct Publish { x: u8 }",
        // ⚠️ 导入 / 使用**不是定义**
        "use core::Capture;",
        "fn f(c: Capture) -> Capture { c }",
        "impl Capture { fn g(&self) {} }",
        "struct Wrapper { inner: Capture }",
        "fn h<T: Capture>(t: T) {}",
        "let x = Capture::new();",
    ] {
        let masked = mask_comments_and_strings(src);
        let defs = find_type_definitions(&masked);
        let core_names = core_type_names();
        let hit = defs.iter().find(|d| core_names.contains(&d.name));
        assert!(
            hit.is_none(),
            "`{src}` 不是 core 类型的**定义** ⇒ 不能误报（误报会让守卫永远红）：{defs:?}"
        );
    }
}

#[test]
fn platform_layers_do_not_redefine_core_types() {
    //! 「core 是唯一事实源」必须机器可判，否则「三平台同构」只是口头约定。
    //!
    //! 判据：`platform/*/src/**`（**递归**）里不得出现 core **公开类型名**
    //! 的**定义**（`use core::…` 的导入、类型注解、trait 实现都**不算**定义）。
    //!
    //! ⚠️ 「core 公开类型名」是**从 core/src 推导**的，不是手抄清单（见
    //!   [`core_type_names`]）⇒ core 新增类型**自动**受保护。

    let root = repo_root();
    let core_names = core_type_names();
    assert!(
        !core_names.is_empty(),
        "推导出的 core 公开类型集合为空 ⇒ 守卫失灵（不能给出「通过」结论）"
    );
    let mut violations: Vec<String> = Vec::new();

    for platform in ["common", "macos", "windows", "linux"] {
        let dir = root.join("platform").join(platform).join("src");
        let mut files = Vec::new();
        collect_rs_files(&dir, &mut files);
        for path in files {
            let Ok(text) = std::fs::read_to_string(&path) else {
                continue;
            };
            let masked = mask_comments_and_strings(&text);
            for def in find_type_definitions(&masked) {
                if core_names.contains(&def.name) {
                    violations.push(format!(
                        "{}:{} 定义了 {} {} —— 类型必须来自 core",
                        path.display(),
                        def.line,
                        def.keyword,
                        def.name
                    ));
                }
            }
        }
    }

    assert!(
        violations.is_empty(),
        "platform 层重新定义了 core 的类型：\n{}\n\
         ⇒ core 会退化成死代码，平台差异将无法被编译器发现。",
        violations.join("\n")
    );
}

#[test]
fn platform_layers_actually_use_core_types() {
    //! 每个平台适配器都必须**真的用到** core —— 否则它与 core 无关，
    //! 「三平台同构」无从谈起（这条守卫抓的是「忘了用」而非「用错了类型」）。
    //!
    //! ⚠️ **为什么改成「源码侧」判据**（2026-11-16 第八轮独立核验 F3 的修法）：
    //!   原先这条断言是**字面子串匹配** `text.contains("core = { workspace = true }")`
    //!   ⇒ Cargo 同样接受 `core.workspace = true` / `core = { workspace=true }`
    //!   / `core = { path = … }` 等**等价写法** ⇒ 守卫会**假红**
    //!   （报「平台层没有依赖 core」而它明明依赖了）。
    //!   ⚠️ 守卫误报 ⇒ 守卫永远红 ⇒ 久了没人看它 ⇒ 同样等于失效
    //!   （本文件自己的注释就写着这条）。
    //! ⇒ 现在判据是**源码侧**：平台层的 src 必须真的 `use core::…`
    //!   ⇒ 与 manifest 的**写法无关** ⇒ 零假红，且直接回答「core 被真正使用了吗」。
    //!
    //! ⚠️ **manifest 侧的权威判定在 Python 守卫**里
    //!   （[`Scripts/lint-core-dependencies.py`](../../Scripts/lint-core-dependencies.py)）——
    //!   那里用**真正的 TOML 解析器** `tomllib` 判断「每个 platform crate 是否声明了 core 依赖」
    //!   ⇒ 两层互补：Python 管**声明**，本测试管**使用**。

    let root = repo_root();
    let mut missing: Vec<String> = Vec::new();

    for platform in ["common", "macos", "windows", "linux"] {
        let dir = root.join("platform").join(platform).join("src");
        let mut files = Vec::new();
        collect_rs_files(&dir, &mut files);
        let mut uses_core = false;
        for path in &files {
            let Ok(text) = std::fs::read_to_string(path) else {
                continue;
            };
            let masked = mask_comments_and_strings(&text);
            if !core_use_names(&masked).is_empty() {
                uses_core = true;
                break;
            }
        }
        if !uses_core {
            missing.push(format!("platform/{}", platform));
        }
    }

    assert!(
        missing.is_empty(),
        "以下 platform crate 的源码里一处 `use core::` 都没有：{:?} —— core 必须被真正使用，而不是空转。",
        missing
    );
}
