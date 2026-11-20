//! **折叠表的两个互相独立的守卫**（数据文件在仓库根的 `fixtures/`）。
//!
//! ⚠️ **为什么要有两个**（2026-11-17 独立核验 H-2）：
//!   原来「ICU 特例映射」（`U+013F` ⇒ `ŀ`、`U+0132` ⇒ `ĳ`、`U+00E6` ⇒ `æ` …）
//!   **只有一条测试守着**（`fold_matches_2x_golden_vectors`）。
//!   实测：把 `U+013F` 的映射从 `ŀ` 改成 `l` ⇒ 只有那一条测试变红；
//!   **再把那条测试弱化成「只比较前 3 条」⇒ 0 个测试红** ⇒ ICU 特例彻底失守。
//!
//! ⚠️ **两个守卫必须互相独立** —— 弱化其中任何一个，另一个仍会因表变了而红：
//!
//! | 守卫 | 数据文件 | 覆盖 | 依赖的机制 |
//! |---|---|---|---|
//! | [`fold_table_snapshot_hash_matches_pinned`] | `fixtures/fold-table.sha256` | **整表 4123 条** | sha256（整表规范序列化的摘要） |
//! | [`fold_golden_vectors_match_pinned_fixture`] | `fixtures/fold-golden-vectors.json` | 38 条 **2.x 实测**向量 | 逐条折叠结果比对 |
//!
//! ⇒ 弱化「黄金向量」测试 ⇒ 整表 hash 仍红；弱化「整表 hash」测试 ⇒ 黄金向量仍红。
//!
//! ⚠️ **为什么守卫住在 harness crate 而不是 `core`**：
//!   `core` 必须**零依赖** ⇒ 自己写 sha256 / JSON 解析会引入**第二份实现**
//!   （本仓反复栽在「同一个算法写两遍」上）；
//!   harness 侧**已经有**自带 FIPS 180-4 测试向量的 SHA-256（`sha256.rs`）
//!   与 JSON 解析器（`json.rs`）⇒ 复用它们 ⇒ 判据逻辑与实现都**不重复**。
//!   core 侧只暴露两样东西：[`core::search::fold_2x`] 与
//!   [`core::search::fold_table_canonical_bytes`]。
//!
//! ⚠️ **本模块只读 `fixtures/`，不写** —— 写 fixture 的是那个**带 `#[ignore]` 标记**的
//!   `regenerate_fold_table_sha256_fixture`（默认不跑 ⇒ 守卫不会被「重新钉死一下」架空）。

use std::path::{Path, PathBuf};

use crate::sha256;

/// 整表 sha256 的**钉死文件**（一行：小写十六进制）。
pub const FOLD_TABLE_SHA256_FILE: &str = "fold-table.sha256";

/// 黄金向量的**数据文件**（JSON，人可读、可 diff）。
pub const FOLD_GOLDEN_VECTORS_FILE: &str = "fold-golden-vectors.json";

/// 黄金向量的**最小条数**（少于此数 ⇒ 文件被掏空 ⇒ 测试必须变红）。
pub const FOLD_GOLDEN_VECTORS_MIN: usize = 38;

/// **必须出现**在黄金向量里的码位（ICU 特例 / 易错项）。
///
/// ⚠️ 这里钉的是「**覆盖范围**」，不是「期望值」——期望值在 JSON 文件里。
///   ⇒ 有人从文件里删掉一条 ⇒ 测试变红（防「掏空文件让测试变空转」）。
pub const FOLD_GOLDEN_VECTORS_REQUIRED: &[u32] = &[
    0x00DF, // ß（不折成 ss）
    0x00E6, // æ（不折成 ae）
    0x00F8, // ø
    0x0132, // Ĳ ⇒ ĳ（不折成 ij）
    0x013F, // Ŀ ⇒ ŀ（**ICU 的特例**）
    0x0141, // ł
    0x014A, // ŋ
    0x0152, // œ
    0x01C4, // Ǆ ⇒ ǆ
    0x01C5, // ǅ ⇒ ǆ
    0x1E9E, // ẞ ⇒ ß
    0x2460, // ①（带圈数字：不折）
    0xFB00, // ﬀ（连字：不折）
];

/// 仓库根（harness crate 在 `<root>/tools/stage1-core-harness`）。
fn repo_root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .and_then(Path::parent)
        .expect("harness crate 必须在 <root>/tools/ 下")
        .to_path_buf()
}

/// `fixtures/` 里的某个文件。
fn fixture_path(name: &str) -> PathBuf {
    repo_root().join("fixtures").join(name)
}

/// 折叠表整表的 **sha256**（小写十六进制）。
///
/// ⚠️ 输入字节 = [`core::search::fold_table_canonical_bytes`]（**格式写在 core 侧**，
///   任何语言都能复算 ⇒ 这个 hash 不是「只能信」的）。
pub fn fold_table_sha256() -> String {
    sha256::sha256_hex(&core::search::fold_table_canonical_bytes())
}

/// 读**钉死**的整表 sha256（文件里的一行）。
pub fn pinned_fold_table_sha256() -> Result<String, String> {
    let path = fixture_path(FOLD_TABLE_SHA256_FILE);
    let text =
        std::fs::read_to_string(&path).map_err(|e| format!("读不到 {}：{e}", path.display()))?;
    let line = text
        .lines()
        .map(str::trim)
        .find(|l| !l.is_empty())
        .ok_or_else(|| format!("{} 是空的", path.display()))?;
    Ok(line.to_string())
}

/// 一条黄金向量（**2.x 的实测值**）。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct GoldenVector {
    /// 被折叠的码位。
    pub cp: u32,
    /// 期望的折叠结果（**空串** = 被丢弃）。
    pub expected: String,
}

/// 读黄金向量文件（JSON）。
pub fn load_golden_vectors() -> Result<Vec<GoldenVector>, String> {
    let path = fixture_path(FOLD_GOLDEN_VECTORS_FILE);
    let text =
        std::fs::read_to_string(&path).map_err(|e| format!("读不到 {}：{e}", path.display()))?;
    let doc =
        crate::json::parse(&text).map_err(|e| format!("{} 不是合法 JSON：{e}", path.display()))?;
    let items = match doc.get("vectors") {
        Some(crate::json::JsonValue::Array(items)) => items,
        _ => return Err(format!("{} 里没有 vectors 数组", path.display())),
    };
    let mut vectors = Vec::with_capacity(items.len());
    for item in items {
        let cp_text = item
            .get("cp")
            .and_then(crate::json::JsonValue::as_str)
            .ok_or_else(|| format!("{} 里有一条向量缺 cp", path.display()))?;
        let cp = parse_codepoint(cp_text)?;
        let expected_list = match item.get("expected") {
            Some(crate::json::JsonValue::Array(list)) => list,
            _ => {
                return Err(format!(
                    "{} 里 U+{cp:04X} 的 expected 不是数组",
                    path.display()
                ));
            }
        };
        let mut expected = String::new();
        for entry in expected_list {
            let text = entry.as_str().ok_or_else(|| {
                format!("{} 里 U+{cp:04X} 的 expected 项不是字符串", path.display())
            })?;
            let target = parse_codepoint(text)?;
            expected.push(
                char::from_u32(target).ok_or_else(|| format!("U+{target:04X} 不是合法码位"))?,
            );
        }
        vectors.push(GoldenVector { cp, expected });
    }
    Ok(vectors)
}

/// 解析 `U+XXXX` 形式的码位字符串。
fn parse_codepoint(text: &str) -> Result<u32, String> {
    let hex = text
        .strip_prefix("U+")
        .ok_or_else(|| format!("码位必须写成 U+XXXX：{text:?}"))?;
    u32::from_str_radix(hex, 16).map_err(|_| format!("码位不是合法十六进制：{text:?}"))
}

#[cfg(test)]
mod tests {
    use super::*;
    use core::search::fold_2x;

    #[test]
    fn fold_table_snapshot_hash_matches_pinned() {
        // ⚠️ **整表 4123 条**被**一个 sha256** 钉死（`fixtures/fold-table.sha256`）
        //   ⇒ 任何人改坏**任意一条**映射（哪怕一条）⇒ 这里必须变红。
        let actual = fold_table_sha256();
        let pinned = pinned_fold_table_sha256().expect("必须能读到钉死的 sha256");
        assert_eq!(
            actual, pinned,
            "折叠表的整表 sha256 与钉死值不符（表被改过了）\n\
             实际：{actual}\n钉死：{pinned}\n\
             ⇒ 若**确实**要改表：先按文档 §2.2 重新导出 2.x 的实测表，\
             再跑 `cargo test -p stage1-core-harness -- --ignored regenerate_fold_table_sha256_fixture` 重新钉死。"
        );
    }

    #[test]
    fn fold_golden_vectors_match_pinned_fixture() {
        // ⚠️ **独立于整表 hash 的第二条守卫**：38 条 **2.x 实测**黄金向量。
        let vectors = load_golden_vectors().expect("必须能读到黄金向量文件");
        assert!(
            vectors.len() >= FOLD_GOLDEN_VECTORS_MIN,
            "黄金向量只剩 {} 条（< {FOLD_GOLDEN_VECTORS_MIN}）⇒ 文件被掏空或截断 ⇒ 判据失效",
            vectors.len()
        );
        for cp in FOLD_GOLDEN_VECTORS_REQUIRED {
            assert!(
                vectors.iter().any(|v| v.cp == *cp),
                "黄金向量文件里必须有 U+{cp:04X}（ICU 特例 / 易错项）⇒ 不能被删掉"
            );
        }
        for vector in &vectors {
            let ch = char::from_u32(vector.cp)
                .unwrap_or_else(|| panic!("U+{:04X} 不是合法码位", vector.cp));
            let actual = fold_2x(&ch.to_string());
            assert_eq!(
                actual, vector.expected,
                "码位 U+{:04X} 的折叠与 2.x 的实测值不一致（实际 {actual:?}）",
                vector.cp
            );
        }
    }

    #[test]
    fn golden_vector_fixture_is_not_empty_and_covers_icu_special_cases() {
        // ⚠️ **防「掏空文件让判据变空转」**：空数组会让上面的循环**空转通过**。
        let vectors = load_golden_vectors().expect("必须能读到黄金向量文件");
        assert!(
            !vectors.is_empty(),
            "黄金向量文件是空的 ⇒ 判据空转（这正是审计 H-2 抓到的失效形态）"
        );
        // 关键 ICU 特例必须**逐条**对得上（不是只比前几条）。
        for cp in [0x013Fu32, 0x0132, 0x00E6, 0x00DF] {
            let vector = vectors
                .iter()
                .find(|v| v.cp == cp)
                .unwrap_or_else(|| panic!("黄金向量里必须有 U+{cp:04X}"));
            let ch = char::from_u32(cp).unwrap();
            assert_eq!(
                fold_2x(&ch.to_string()),
                vector.expected,
                "U+{cp:04X} 的实测值对不上"
            );
        }
    }

    #[test]
    #[ignore = "只在需要重新钉死整表 sha256 时手动跑（默认不跑 ⇒ 守卫不会被架空）"]
    fn regenerate_fold_table_sha256_fixture() {
        let digest = fold_table_sha256();
        let path = fixture_path(FOLD_TABLE_SHA256_FILE);
        std::fs::write(&path, format!("{digest}\n"))
            .unwrap_or_else(|e| panic!("写不进 {}：{e}", path.display()));
        println!("已重新钉死 {}：{digest}", path.display());
    }
}
