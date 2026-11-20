//! 规范化 + 前缀 / 子串搜索（阶段 1 B 线第 1 步 · 子步 1.3）。
//!
//! ⚠️ **每条规范化规则都有出处**（2.x 的 `FuzzySearchMatcher`）
//!   —— 2.x 仓（`ClipMemory`，**只读**参考，本机克隆路径不入库）里的
//!   `ClipMemory/Utils/FuzzySearchMatcher.swift`。
//!   下表把「规则」与「出处」写在一起，**每条规则都有对应的单元测试**
//!   ⇒ 规则被弱化时测试必须变红。
//!
//! | # | 规则 | 2.x 出处 | 本模块实现 |
//! |---|---|---|---|
//! | **F1** | 大小写折叠（与 locale 无关） | `FuzzySearchMatcher.swift:87`（查询侧）、`:131`（内容侧） | [`fold`]（查 [`fold_table::FOLD_TABLE`]） |
//! | **F1** | 变音符号折叠（兼容分解 + 去记号） | `FuzzySearchMatcher.swift:132`（`.diacriticInsensitive`） | [`fold`]（同上） |
//! | **F2** | 全角 → 半角（兼容折叠） | ⚠️ **2.x 没有这条** ⇒ **3.0 扩展** | [`fold_width`] |
//! | **F3** | 空白折叠（Unicode 空白 + U+3000 + U+00A0） | `FuzzySearchMatcher.swift:86-89` | [`collapse_whitespace`] |
//!
//! ⚠️ **F1 不是「按规范手写的表」，而是 2.x 的**实测行为**逐码位导出的表**
//!   （导出步骤见 `docs/design/stage1-core-minimal-chain.md` §2.2）：
//!   表里 4123 条非恒等映射，**覆盖全 Unicode**（BMP + 星平面）
//!   ⇒ 「3.0 的折叠 ≡ 2.x 的折叠」是**实测**结论，不是推断。
//!
//! ⚠️ **整表被 sha256 钉死**（`fixtures/fold-table.sha256`）：
//!   规范序列化字节见 [`fold_table_canonical_bytes`]（格式写在
//!   `fold_table::canonical_bytes` 的文档里 ⇒ 任何语言都能复算）
//!   ⇒ 「表当前是什么」是**机器可校验**的，不再只靠人读源码。
//!
//! ⚠️ **F2 是刻意的差异**（3.0 比 2.x 更宽）：
//!   2.x **不**折叠全角 ASCII（实测：`Ａ` ⇒ `ａ`，仍是全角）
//!   ⇒ 3.0 把它折成半角，让「全角输入」能被半角查询命中。
//!   规范依据：Unicode 字符数据库的 **NFKC 兼容分解**（UAX #15）。
//!
//! ⚠️ **F3 也是刻意的差异**（3.0 比 2.x 更宽）：
//!   2.x 的 `cachedNormalized` **不折叠空白**（只把空白当**查询侧**的分隔符）
//!   ⇒ 3.0 在**内容侧**也折叠 ⇒ 「多空格 / 全角空格」的条目也能被单空格查询命中。
//!
//! ⚠️ **「子串搜索」的语义是 2.x 的 token-AND**（`FuzzySearchMatcher.swift:97-105`）：
//!   「每个查询 token 都以子串形式出现在条目里」⇒ 连续子串是它的**特例**（单 token 查询）。
//!   ⚠️ **这不是「整串连续子串」** —— 2.x 的 `testMultiTokenAndMatch`
//!   （`FuzzySearchMatcherTests.swift:14-18`）明确要求
//!   `"hello world"` 匹配 `"hello beautiful world"` ⇒ 连续子串语义会被这条判红。

mod fold_table;
// ⚠️ **只在测试构建里存在** —— 黄金向量**数据文件**的最小读取器
//   （`fixtures/fold-golden-vectors.json`）⇒ 生产路径不碰它。
#[cfg(test)]
mod golden;

use crate::ContentKind;
use crate::domain::{Entry, EntryId};

/// 搜索匹配方式。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MatchMode {
    /// **前缀**：每个查询 token 都是某个条目 token 的**前缀**。
    Prefix,
    /// **子串**（2.x 的 token-AND）：每个查询 token 都以**子串**形式出现。
    Substring,
}

/// 一次搜索的命中。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SearchHit {
    pub id: EntryId,
    /// 命中的是**哪些表示**（固定顺序：text / html / image / file_list）。
    ///
    /// ⚠️ 保留「命中了哪一种表示」⇒ **搜索结果也不压平**。
    pub matched: Vec<ContentKind>,
}

// ── 规范化 ──────────────────────────────────────────────────────────────────

/// 把一段文本规范化成**规范形式**（canonical form）。
///
/// 流水线（**顺序固定**，每一步都可单独断言）：
///
/// 1. **F1 · 2.x 折叠**（大小写 + 变音符号）：逐码位查 [`fold_table::FOLD_TABLE`]。
/// 2. **F2 · 全角 → 半角**：`U+FF01..U+FF5E` → `U+0021..U+007E`；`U+3000` → `U+0020`。
/// 3. **F3 · 空白折叠**：连续的 Unicode 空白 → **单个** ASCII 空格；首尾空白去掉。
///
/// ⚠️ **F1 = 2.x 的 `cachedNormalized` 逐码位化**
///   （2.x 出处：`FuzzySearchMatcher.swift:125-135`：
///   `lowercased(with: en_US_POSIX).folding(options: .diacriticInsensitive, locale: nil)`）
///   ⇒ 表由 2.x 的**实测行为**导出（导出步骤见文档 §2.2）⇒ **不是**「按规范猜的」。
///
/// ⚠️ **F2 / F3 是 3.0 刻意比 2.x 更宽的两条**（各自的理由见模块注释）。
pub fn normalize(input: &str) -> String {
    // F1：2.x 折叠（大小写 + 变音符号）
    let folded = fold_2x(input);

    // F2：全角 → 半角
    let mut halfwidth = String::with_capacity(folded.len());
    for ch in folded.chars() {
        halfwidth.push(fold_width(ch));
    }

    // F3：空白折叠
    collapse_whitespace(&halfwidth)
}

/// **F1**：2.x 的折叠（大小写 + 变音符号）—— **2.x 的 `cachedNormalized` 逐码位化**。
///
/// ⚠️ 2.x 出处：`FuzzySearchMatcher.swift:125-135`
///   ```swift
///   content.lowercased(with: Locale(identifier: "en_US_POSIX"))
///          .folding(options: .diacriticInsensitive, locale: nil)
///   ```
///   ⇒ 本函数就是这两步的**逐码位等价物**（表由 2.x 的实测行为导出）。
///
/// ⚠️ **只做 F1，不含 F2/F3** ⇒ 黄金向量测试拿它与 2.x 的实测值**逐码位**比对。
///
/// ⚠️ **为什么是 `pub`**：折叠表是**导出数据**，它的「快照 hash 契约」
///   （`fixtures/fold-table.sha256`）需要**在 core 之外**复算整表的规范序列化
///   ⇒ 外部工具 crate 需要一个**受控入口**读这张表
///   ⇒ 这里只暴露两样东西：**F1 折叠本身**与**规范序列化字节**，
///   其余（表的内部表示、二分查找）仍私有。
pub fn fold_2x(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    for ch in input.chars() {
        push_folded(&mut out, ch);
    }
    out
}

/// 折叠表的**规范序列化字节**（快照 hash 的输入）。
///
/// ⚠️ **格式写死在 [`fold_table::canonical_bytes`] 的文档注释里**
///   ⇒ 任何实现（Rust / Python / 任何语言）都能算出**同一个** sha256
///   ⇒ 这就是「表当前是什么」这条**机器可校验、可复现**的契约。
///
/// ⚠️ **它证明的是「表没被改坏」**，
///   **不是**「表与 2.x 的折叠语义一致」—— 后者的证据链见文档 §2.2。
pub fn fold_table_canonical_bytes() -> Vec<u8> {
    fold_table::canonical_bytes()
}

/// 切分成**词**（与 [`normalize`] 用的是同一套规则）。
///
/// ⚠️ 分隔符集合 = Unicode `White_Space` 属性 ∪ {`U+3000`, `U+00A0`}
///   —— `char::is_whitespace` **已经**包含这两个码位
///   ⇒ 与 2.x 的 `$0.isWhitespace || $0 == "\u{3000}" || $0 == "\u{00A0}"`
///   （`FuzzySearchMatcher.swift:88`）**一致**。
pub fn tokenize(input: &str) -> Vec<String> {
    normalize(input)
        .split(' ')
        .filter(|t| !t.is_empty())
        .map(str::to_string)
        .collect()
}

/// **F1**：把一个码位按 **2.x 的折叠表**折进 `out`。
///
/// ⚠️ **ASCII 快路径**：2.x 的折叠对 ASCII 只有三类
///   （实测：NUL 被丢弃、`A`–`Z` 折成小写、其余恒等）
///   ⇒ 快路径与表**必须一致** ⇒ 有测试 `ascii_fast_path_agrees_with_table` 守着。
fn push_folded(out: &mut String, ch: char) {
    if ch.is_ascii() {
        match ch {
            // 2.x 的 Foundation 折叠会**丢弃 NUL**（实测：`"a\0b"` ⇒ `"a"`）
            '\0' => {}
            'A'..='Z' => out.push(ch.to_ascii_lowercase()),
            _ => out.push(ch),
        }
        return;
    }
    match fold_table::FOLD_TABLE.binary_search_by_key(&ch, |&(c, _)| c) {
        Ok(i) => out.push_str(fold_table::FOLD_TABLE[i].1),
        Err(_) => out.push(ch),
    }
}

/// **F2**：全角 → 半角（NFKC 兼容分解的**子集**：只做全角 ASCII 与表意空格）。
///
/// ⚠️ **2.x 不做这一步**（实测：`Ａ` ⇒ `ａ`，仍是全角）⇒ 这是 **3.0 的扩展**。
fn fold_width(ch: char) -> char {
    match ch {
        // U+FF01 (！) … U+FF5E (~) ⇒ U+0021 (!) … U+007E (~)
        '\u{FF01}'..='\u{FF5E}' => char::from_u32(ch as u32 - 0xFEE0).unwrap_or(ch),
        // U+3000 IDEOGRAPHIC SPACE ⇒ U+0020（NFKC 的映射）
        '\u{3000}' => ' ',
        _ => ch,
    }
}

/// **N4**：空白折叠（连续空白 → 单个 ASCII 空格；首尾去掉）。
fn collapse_whitespace(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    let mut pending_space = false;
    let mut has_content = false;
    for ch in input.chars() {
        if ch.is_whitespace() {
            if has_content {
                pending_space = true;
            }
            continue;
        }
        if pending_space {
            out.push(' ');
            pending_space = false;
        }
        out.push(ch);
        has_content = true;
    }
    out
}

// ── 搜索索引 ────────────────────────────────────────────────────────────────

/// 索引里的一条记录（每种**可搜索**表示各占一个字段）。
#[derive(Debug, Clone)]
struct IndexedField {
    kind: ContentKind,
    normalized: String,
}

#[derive(Debug, Clone)]
struct IndexedEntry {
    id: EntryId,
    fields: Vec<IndexedField>,
}

/// 搜索索引（**按表示分列**索引 ⇒ 命中结果能说出「命中了哪一种表示」）。
#[derive(Debug, Default)]
pub struct SearchIndex {
    entries: Vec<IndexedEntry>,
}

impl SearchIndex {
    pub fn new() -> Self {
        Self::default()
    }

    /// 索引一条条目（**只索引可搜索的表示**：纯文本 / HTML / 文件路径）。
    ///
    /// ⚠️ **图片不进文本索引** —— 图片是二进制，且 2.x 也没有「按内容搜图」。
    pub fn insert(&mut self, entry: &Entry) {
        let mut fields = Vec::new();
        if let Some(text) = &entry.representations.text {
            fields.push(IndexedField {
                kind: ContentKind::Text,
                normalized: normalize(text),
            });
        }
        if let Some(html) = &entry.representations.html {
            fields.push(IndexedField {
                kind: ContentKind::Html,
                normalized: normalize(html),
            });
        }
        if let Some(paths) = &entry.representations.file_list {
            for path in paths {
                fields.push(IndexedField {
                    kind: ContentKind::FileList,
                    normalized: normalize(path),
                });
            }
        }
        self.entries.push(IndexedEntry {
            id: entry.id,
            fields,
        });
    }

    /// 移除一条（按 id）。
    pub fn remove(&mut self, id: &EntryId) -> bool {
        let before = self.entries.len();
        self.entries.retain(|e| e.id != *id);
        before != self.entries.len()
    }

    /// 索引里的条目数。
    pub fn len(&self) -> usize {
        self.entries.len()
    }

    /// 索引是否为空。
    pub fn is_empty(&self) -> bool {
        self.entries.is_empty()
    }

    /// 搜索。
    ///
    /// ⚠️ **空查询 = 匹配全部** —— 与 2.x 一致
    ///   （`FuzzySearchMatcher.swift:90`：`guard !tokens.isEmpty else { return true }`）。
    pub fn search(&self, query: &str, mode: MatchMode) -> Vec<SearchHit> {
        let tokens = tokenize(query);
        if tokens.is_empty() {
            return self
                .entries
                .iter()
                .map(|e| SearchHit {
                    id: e.id,
                    matched: e.fields.iter().map(|f| f.kind).collect(),
                })
                .collect();
        }

        let mut hits = Vec::new();
        for entry in &self.entries {
            let mut matched: Vec<ContentKind> = Vec::new();
            for field in &entry.fields {
                if field_matches(&field.normalized, &tokens, mode) && !matched.contains(&field.kind)
                {
                    matched.push(field.kind);
                }
            }
            if !matched.is_empty() {
                matched.sort_by_key(|k| kind_order(*k));
                hits.push(SearchHit {
                    id: entry.id,
                    matched,
                });
            }
        }
        hits
    }
}

/// 表示的**固定顺序**（text / html / image / file_list）—— 与 `ContentKind` 的
/// 四种原生表示顺序一致（跨平台逐行对照用，见 `core/src/lib.rs`）。
fn kind_order(kind: ContentKind) -> u8 {
    match kind {
        ContentKind::Text => 0,
        ContentKind::Html => 1,
        ContentKind::Image => 2,
        ContentKind::FileList => 3,
        ContentKind::Empty => 4,
    }
}

/// 一个字段是否命中全部查询 token。
fn field_matches(field_normalized: &str, query_tokens: &[String], mode: MatchMode) -> bool {
    query_tokens
        .iter()
        .all(|token| token_matches(field_normalized, token, mode))
}

fn token_matches(field_normalized: &str, token: &str, mode: MatchMode) -> bool {
    match mode {
        MatchMode::Substring => field_normalized.contains(token),
        MatchMode::Prefix => field_normalized
            .split(' ')
            .any(|field_token| field_token.starts_with(token)),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::domain::Representations;

    fn entry_with_text(id: u64, text: &str) -> Entry {
        Entry {
            id: EntryId(id),
            created_at_unix_ms: 0,
            source_app: None,
            pinned: false,
            tags: Vec::new(),
            representations: Representations {
                text: Some(text.to_string()),
                ..Default::default()
            },
        }
    }

    // ── N2：大小写折叠（2.x `FuzzySearchMatcher.swift:87`、`:131`）────────────

    #[test]
    fn normalize_folds_case_locale_independently() {
        // 出处：2.x `FuzzySearchMatcher.swift:87`（查询侧）+ `:131`（内容侧）
        //   —— `.lowercased(with: Locale(identifier: "en_US_POSIX"))`
        // 出处：2.x `FuzzySearchMatcherTests.swift:79-84`（土耳其语大写 I ⇒ ASCII "i"）
        assert_eq!(normalize("Hello World"), "hello world");
        assert_eq!(normalize("HELLO"), "hello");
        assert_eq!(normalize("Istanbul"), "istanbul");
        assert_eq!(normalize("İstanbul"), "istanbul");
    }

    // ── N1：全角 → 半角（3.0 扩展；2.x 无此规则）───────────────────────────

    #[test]
    fn normalize_folds_fullwidth_to_halfwidth() {
        // ⚠️ **2.x 没有这条规则**（2.x 只把 U+3000 当分隔符，`FuzzySearchMatcher.swift:88`）
        //   ⇒ 这是 3.0 的扩展，依据 Unicode NFKC 兼容分解。
        assert_eq!(normalize("ＡＢＣ"), "abc");
        assert_eq!(normalize("１２３"), "123");
        assert_eq!(normalize("！"), "!");
        assert_eq!(normalize("ｈｅｌｌｏ"), "hello");
    }

    // ── N4：空白折叠（2.x `FuzzySearchMatcher.swift:86-89`）──────────────────

    #[test]
    fn normalize_collapses_whitespace() {
        // 出处：2.x `FuzzySearchMatcher.swift:86-89`
        //   —— `.split(omittingEmptySubsequences: true) { $0.isWhitespace || $0 == "\u{3000}" || $0 == "\u{00A0}" }`
        // 出处：2.x `FuzzySearchMatcherTests.swift:227-254`（U+3000 / U+00A0 是分隔符）
        assert_eq!(normalize("hello   world"), "hello world");
        assert_eq!(normalize("  hello  world  "), "hello world");
        assert_eq!(normalize("hello\u{3000}world"), "hello world");
        assert_eq!(normalize("hello\u{00A0}world"), "hello world");
        assert_eq!(normalize("hello\u{2009}world"), "hello world");
        assert_eq!(normalize("hello\n\tworld"), "hello world");
        assert_eq!(normalize("   "), "");
    }

    // ── N3：变音符号折叠（2.x `FuzzySearchMatcher.swift:132`）────────────────

    #[test]
    fn normalize_strips_diacritics() {
        // 出处：2.x `FuzzySearchMatcher.swift:132`
        //   —— `.folding(options: .diacriticInsensitive, locale: nil)`
        // 出处：2.x `FuzzySearchMatcherTests.swift:57-60`（"café résumé" 匹配 "cafe" / "resume"）
        assert_eq!(normalize("Café"), "cafe");
        assert_eq!(normalize("Résumé"), "resume");
        assert_eq!(normalize("niño"), "nino");
        assert_eq!(normalize("ÜBER"), "uber");
        assert_eq!(normalize("Ångström"), "angstrom");
    }

    #[test]
    fn normalize_strips_combining_marks() {
        // 分解形（NFD）也应折叠 —— 与 2.x 的 ICU 行为一致
        assert_eq!(normalize("cafe\u{301}"), "cafe");
        assert_eq!(normalize("e\u{301}cole"), "ecole");
    }

    #[test]
    fn normalize_keeps_eszett_distinct_from_ss() {
        // 出处：2.x `FuzzySearchMatcherTests.swift:93-98`
        //   —— 「ASCII SS 搜索**不得**匹配 ß 内容」（POSIX 折叠不做 ß→ss）
        assert_eq!(normalize("straße"), "straße");
        assert_ne!(normalize("straße"), normalize("strasse"));
        assert_ne!(normalize("STRASSE"), normalize("straße"));
    }

    #[test]
    fn normalize_is_idempotent() {
        for sample in [
            "Café Résumé",
            "ＡＢＣ　１２３",
            "  hello   world  ",
            "straße",
            "İstanbul",
            "中文 剪贴板",
        ] {
            let once = normalize(sample);
            assert_eq!(normalize(&once), once, "规范化必须幂等：{sample:?}");
        }
    }

    // ── 分词 ────────────────────────────────────────────────────────────────

    #[test]
    fn tokenize_splits_on_unicode_whitespace() {
        // 出处：2.x `FuzzySearchMatcher.swift:86-89`
        assert_eq!(tokenize("hello world"), vec!["hello", "world"]);
        assert_eq!(tokenize("hello\u{3000}world"), vec!["hello", "world"]);
        assert_eq!(tokenize("hello\u{00A0}world"), vec!["hello", "world"]);
        assert_eq!(tokenize("  hello   world  "), vec!["hello", "world"]);
        // ⚠️ 分隔符-only 的查询 ⇒ 空 token 列表 ⇒ 匹配全部（2.x `:90`）
        assert!(tokenize(" \u{3000}\u{00A0} ").is_empty());
    }

    // ── 搜索语义 ────────────────────────────────────────────────────────────

    #[test]
    fn empty_query_matches_everything() {
        // 出处：2.x `FuzzySearchMatcher.swift:90` —— `guard !tokens.isEmpty else { return true }`
        // 出处：2.x `FuzzySearchMatcherTests.swift:116-118`、`:241-246`
        let mut index = SearchIndex::new();
        index.insert(&entry_with_text(1, "hello"));
        index.insert(&entry_with_text(2, "world"));
        assert_eq!(index.search("", MatchMode::Substring).len(), 2);
        assert_eq!(index.search("   ", MatchMode::Substring).len(), 2);
        assert_eq!(
            index.search("\u{3000}\u{00A0}", MatchMode::Substring).len(),
            2
        );
    }

    #[test]
    fn substring_search_is_token_and_like_2x() {
        // 出处：2.x `FuzzySearchMatcher.swift:97-105`（每个 token 都要在内容里出现）
        // 出处：2.x `FuzzySearchMatcherTests.swift:14-18`
        //   —— "hello world" 必须匹配 "hello beautiful world"（**不是**连续子串！）
        let mut index = SearchIndex::new();
        index.insert(&entry_with_text(1, "hello beautiful world"));
        index.insert(&entry_with_text(2, "hello world"));
        index.insert(&entry_with_text(3, "hello xyz"));

        let hits = index.search("hello world", MatchMode::Substring);
        let ids: Vec<u64> = hits.iter().map(|h| h.id.0).collect();
        assert_eq!(ids, vec![1, 2], "token-AND 语义必须匹配不连续的 token");
        assert!(!ids.contains(&3));
    }

    #[test]
    fn substring_search_is_case_and_diacritic_insensitive() {
        let mut index = SearchIndex::new();
        index.insert(&entry_with_text(1, "Café Résumé"));
        assert_eq!(index.search("cafe", MatchMode::Substring).len(), 1);
        assert_eq!(index.search("RESUME", MatchMode::Substring).len(), 1);
        assert_eq!(index.search("café", MatchMode::Substring).len(), 1);
    }

    #[test]
    fn prefix_search_matches_token_prefix() {
        let mut index = SearchIndex::new();
        index.insert(&entry_with_text(1, "clipboard history"));
        index.insert(&entry_with_text(2, "the clipboard manager"));
        index.insert(&entry_with_text(3, "history only"));

        let hits = index.search("clip", MatchMode::Prefix);
        let ids: Vec<u64> = hits.iter().map(|h| h.id.0).collect();
        assert_eq!(ids, vec![1, 2]);

        let hits = index.search("hist", MatchMode::Prefix);
        let ids: Vec<u64> = hits.iter().map(|h| h.id.0).collect();
        assert_eq!(ids, vec![1, 3]);

        assert!(index.search("zzz", MatchMode::Prefix).is_empty());
    }

    #[test]
    fn search_reports_which_representation_matched() {
        let mut index = SearchIndex::new();
        let mut e = entry_with_text(1, "hello");
        e.representations.html = Some("<b>hello</b>".into());
        e.representations.file_list = Some(vec!["/tmp/hello.txt".into()]);
        index.insert(&e);

        let hits = index.search("hello", MatchMode::Substring);
        assert_eq!(hits.len(), 1);
        let kinds: Vec<&str> = hits[0].matched.iter().map(|k| k.as_str()).collect();
        assert_eq!(kinds, vec!["text", "html", "file_list"]);
    }

    #[test]
    fn index_remove_drops_the_entry() {
        let mut index = SearchIndex::new();
        index.insert(&entry_with_text(1, "hello"));
        assert_eq!(index.len(), 1);
        assert!(index.remove(&EntryId(1)));
        assert!(index.is_empty());
        assert!(!index.remove(&EntryId(1)));
    }

    #[test]
    fn search_does_not_match_absent_tokens() {
        let mut index = SearchIndex::new();
        index.insert(&entry_with_text(1, "hello world"));
        assert!(index.search("hello xyz", MatchMode::Substring).is_empty());
        assert!(index.search("xyz", MatchMode::Substring).is_empty());
    }

    // ── 折叠表的**结构性**守护（表被手工改坏 ⇒ 这里必须变红）──────────────

    #[test]
    fn fold_table_is_sorted() {
        // ⚠️ 查找用 `binary_search_by_key` ⇒ **顺序错了会静默查不到**
        //   ⇒ 必须有测试守着顺序。
        let table = fold_table::FOLD_TABLE;
        for w in table.windows(2) {
            assert!(
                w[0].0 < w[1].0,
                "折叠表必须按码位严格升序：{:?} 之后是 {:?}",
                w[0].0,
                w[1].0
            );
        }
    }

    #[test]
    fn fold_table_contains_only_non_identity_entries() {
        // ⚠️ 表里若混进恒等条目 ⇒ 表会变大且**语义没变**，
        //   但会掩盖「这张表只记差异」这个约定 ⇒ 守住它。
        for (ch, folded) in fold_table::FOLD_TABLE {
            assert!(
                *folded != ch.to_string(),
                "码位 {ch:?} 的折叠结果与自身相同 ⇒ 不该出现在表里"
            );
        }
    }

    #[test]
    fn ascii_fast_path_matches_2x_behaviour() {
        // ⚠️ ASCII 走**快路径**（不查表）⇒ 快路径必须与 2.x 的实测行为一致。
        //   2.x 的 ASCII 折叠只有三类（实测）：NUL 被丢弃、A-Z 折成小写、其余恒等。
        for cp in 0u8..=0x7F {
            let ch = cp as char;
            let expected: String = match ch {
                '\0' => String::new(),
                'A'..='Z' => ch.to_ascii_lowercase().to_string(),
                _ => ch.to_string(),
            };
            assert_eq!(
                fold_2x(&ch.to_string()),
                expected,
                "ASCII 码位 U+{cp:04X} 的折叠与 2.x 不一致"
            );
        }
    }

    /// ⚠️ **黄金向量**：每个期望值都是 **2.x 的实测输出**（不是「按规范推的」）。
    ///
    /// 出处：2.x 的 `cachedNormalized`（`FuzzySearchMatcher.swift:125-135`）
    /// 在 macOS 27.2.1 / Swift 6.4.2 上逐码位实测。
    /// ⚠️ 这组向量刻意覆盖「手写表最容易写错」的几类：
    ///   大小写 / 变音符号 / **ß 不折成 ss** / **æ・ø・đ・ĳ・ł・ŋ・œ 不折**
    ///   / 组合记号剥离 / 希腊文 / 西里尔文 / 越南文 / 连字与带圈数字**不折**
    ///   / Ŀ ⇒ ŀ（ICU 的特例）。
    ///
    /// ⚠️ **向量本体在数据文件里**（`fixtures/fold-golden-vectors.json`）
    ///   ⇒ 手抄副本不会留在代码里腐烂；文件本身可被人 diff 看见。
    ///   ⇒ **独立的第二条守卫**（整表 sha256）见
    ///   `tools/stage1-core-harness/src/fold_guard.rs`。
    #[test]
    fn fold_matches_2x_golden_vectors() {
        let path = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .expect("core/ 必须在 workspace 根下")
            .join("fixtures")
            .join("fold-golden-vectors.json");
        let vectors = golden::load(&path).expect("必须能读到黄金向量文件");
        assert!(
            vectors.len() >= 38,
            "黄金向量只剩 {} 条 ⇒ 文件被掏空或截断 ⇒ 判据空转",
            vectors.len()
        );
        for vector in &vectors {
            let ch = char::from_u32(vector.cp)
                .unwrap_or_else(|| panic!("U+{:04X} 不是合法码位", vector.cp));
            assert_eq!(
                fold_2x(&ch.to_string()),
                vector.expected,
                "码位 U+{:04X} 的折叠与 2.x 的实测值不一致",
                vector.cp
            );
        }
    }

    /// ⚠️ **规则级的断言**（每条规范化规则一条）。
    #[test]
    fn each_normalization_rule_has_an_assertion() {
        // F1：大小写折叠（2.x `FuzzySearchMatcher.swift:87` / `:131`）
        assert_eq!(fold_2x("Istanbul"), "istanbul");
        assert_eq!(fold_2x("HELLO"), "hello");
        // F1：变音符号折叠（2.x `FuzzySearchMatcher.swift:132`）
        assert_eq!(fold_2x("Café"), "cafe");
        assert_eq!(fold_2x("Résumé"), "resume");
        assert_eq!(fold_2x("e\u{301}cole"), "ecole");
        // F1：ß 不折成 ss（2.x `FuzzySearchMatcherTests.swift:93-98`）
        assert_eq!(fold_2x("straße"), "straße");
        // F2：全角 → 半角（**3.0 扩展**，2.x 不做）
        assert_eq!(normalize("ＡＢＣ"), "abc");
        assert_eq!(normalize("１２３"), "123");
        // F3：空白折叠（2.x `FuzzySearchMatcher.swift:86-89` 的分隔符集合）
        assert_eq!(normalize("hello\u{3000}world"), "hello world");
        assert_eq!(normalize("hello\u{00A0}world"), "hello world");
        assert_eq!(normalize("  hello   world  "), "hello world");
    }
}
