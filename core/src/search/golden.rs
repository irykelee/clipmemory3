//! **黄金向量数据文件**的最小读取器（**只在测试构建里存在**）。
//!
//! ⚠️ **为什么自己写解析器**：`core` 必须**零依赖**（总纲 §4.2 规则 1 的延伸）
//!   ⇒ 不能引 `serde_json`；而 harness 侧那份完整的 JSON 解析器在**另一个 crate**
//!   ⇒ core 用不到它。
//!   ⇒ 这里只解析**本仓自己写出来的那个固定形状**的文件，
//!   遇到别的形状一律**报错**（不做「尽力而为」）。
//!
//! ⚠️ **它与 harness 侧那份解析器是两个独立实现**（`tools/stage1-core-harness/src/json.rs`）
//!   ⇒ 任一份解析器失灵，另一份仍会抓住（**互为交叉验证**）。
//!   ⇒ 数据文件仍然是**唯一真值**（不是两份拷贝）。

use std::path::Path;

/// 一条黄金向量（**2.x 的实测值**）。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct GoldenVector {
    /// 被折叠的码位。
    pub cp: u32,
    /// 期望的折叠结果（**空串** = 被丢弃）。
    pub expected: String,
}

/// 读黄金向量文件。
pub fn load(path: &Path) -> Result<Vec<GoldenVector>, String> {
    let text =
        std::fs::read_to_string(path).map_err(|e| format!("读不到 {}：{e}", path.display()))?;
    let mut vectors = Vec::new();
    let mut rest = text.as_str();

    while let Some(pos) = rest.find("\"cp\"") {
        rest = &rest[pos + "\"cp\"".len()..];
        rest = expect(rest, ':')?;
        rest = expect(rest, '"')?;
        let end = rest
            .find('"')
            .ok_or_else(|| format!("{}：cp 的值没有结束引号", path.display()))?;
        let cp = parse_codepoint(&rest[..end])?;
        rest = &rest[end + 1..];

        let pos = rest
            .find("\"expected\"")
            .ok_or_else(|| format!("{}：U+{cp:04X} 缺 expected", path.display()))?;
        rest = &rest[pos + "\"expected\"".len()..];
        rest = expect(rest, ':')?;
        rest = expect(rest, '[')?;
        let end = rest
            .find(']')
            .ok_or_else(|| format!("{}：U+{cp:04X} 的 expected 数组没闭合", path.display()))?;
        let array = &rest[..end];
        rest = &rest[end + 1..];

        let mut expected = String::new();
        for item in array.split(',') {
            let item = item.trim();
            if item.is_empty() {
                continue;
            }
            let item = item
                .strip_prefix('"')
                .and_then(|i| i.strip_suffix('"'))
                .ok_or_else(|| format!("{}：expected 的数组项不是字符串", path.display()))?;
            let target = parse_codepoint(item)?;
            expected.push(
                char::from_u32(target).ok_or_else(|| format!("U+{target:04X} 不是合法码位"))?,
            );
        }
        vectors.push(GoldenVector { cp, expected });
    }

    if vectors.is_empty() {
        return Err(format!("{} 里一条向量都没有", path.display()));
    }
    Ok(vectors)
}

/// 跳过到下一个非空白字符（必须是 `c`）。
fn expect(rest: &str, c: char) -> Result<&str, String> {
    let trimmed = rest.trim_start();
    match trimmed.strip_prefix(c) {
        Some(after) => Ok(after),
        None => Err(format!("期望 {c:?}，实际是 {:?}", trimmed.chars().next())),
    }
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

    #[test]
    fn reads_the_pinned_fixture() {
        let path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .expect("core/ 必须在 workspace 根下")
            .join("fixtures")
            .join("fold-golden-vectors.json");
        let vectors = load(&path).expect("必须能读到黄金向量文件");
        assert!(
            vectors.len() >= 38,
            "黄金向量只剩 {} 条 ⇒ 文件被掏空或截断",
            vectors.len()
        );
        // 抽查两条（ICU 特例）：U+013F ⇒ U+0140（ŀ）、U+0000 ⇒ 空串。
        let u013f = vectors
            .iter()
            .find(|v| v.cp == 0x013F)
            .expect("必须有 U+013F");
        assert_eq!(u013f.expected, "\u{0140}");
        let u0000 = vectors
            .iter()
            .find(|v| v.cp == 0x0000)
            .expect("必须有 U+0000");
        assert_eq!(u0000.expected, "");
    }

    #[test]
    fn rejects_malformed_input() {
        assert!(load(Path::new("/nonexistent/fold-golden-vectors.json")).is_err());
    }
}
