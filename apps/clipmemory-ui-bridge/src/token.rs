//! 设计令牌解析 —— **令牌是 3.0 的唯一来源**（`design/tokens.css`）。
//!
//! ⚠️ **为什么解析而不是抄一份**：G1-7 定稿「本文件是 3.0 唯一的令牌来源，两个 UI 候选
//!   与主窗口样稿都必须引用它，不得各自内联变量」。
//!   ⇒ 抄一份 = 必然腐烂 ⇒ 腐烂后两个候选的视觉差异会**假装成实现差异**
//!   （而 G1-2 要比的就是实现差异）⇒ **令牌必须从文件现读现解析**。
//!
//! ⚠️ **零依赖**：与 `core` 同规矩 ⇒ CSS 变量解析手写，不引 cssparser。
//!
//! ## 继承语义（**本轮实测踩出来的坑，勿改回去**）
//!
//! CSS 自定义属性是**继承**的 ⇒ `design/tokens.css` 的深色块**故意不重复定义**
//! 字体 / 间距 / 圆角（那些值与主题无关）⇒ 「深色块与浅色块角色集合必须完全相同」
//! **是错的**（第一版就是这么写的，被本 crate 的测试当场打脸）。
//!
//! ⇒ 真实规则（与既有守卫 `Scripts/measure-token-contrast.py` §「角色集合一致性」
//!   **同口径**：只有**颜色角色**必须在 light / dark 两块里都定义）：
//!   1. **颜色角色**（取值形如 `#rrggbb` / `rgb(...)` / `hsl(...)`）
//!      ⇒ light / dark **必须都定义** ⇒ 深色模式不会静默继承浅色颜色。
//!   2. **非颜色角色**（字体 / 间距 / 圆角 / `color-scheme`）
//!      ⇒ 深色**可以不定义** ⇒ 解析时**回退到浅色**（= CSS 继承的真实行为）。
//!
//! ⇒ 本模块的 `get(theme, name)` **带回退**；`strict_get` 不带回退
//!   （用于「深色块到底覆盖了谁」的核对）。

use std::collections::{BTreeMap, BTreeSet};
use std::fmt;

/// 令牌主题（浅色 / 深色）。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TokenTheme {
    /// 浅色。
    Light,
    /// 深色。
    Dark,
}

impl TokenTheme {
    /// 主题标识（写进产物里的稳定字符串）。
    pub fn as_str(self) -> &'static str {
        match self {
            TokenTheme::Light => "light",
            TokenTheme::Dark => "dark",
        }
    }
}

/// 令牌解析失败。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TokenError {
    message: String,
}

impl TokenError {
    /// 构造一条错误。
    pub fn new(message: impl Into<String>) -> Self {
        Self {
            message: message.into(),
        }
    }

    /// 错误文字。
    pub fn message(&self) -> &str {
        &self.message
    }
}

impl fmt::Display for TokenError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for TokenError {}

/// 一套令牌（浅色 + 深色）。
///
/// ⚠️ **不变量（唯一）**：**颜色角色集合在 light / dark 两块里必须一致**
///   ⇒ 深色模式**不可能**静默继承浅色颜色。
///   ⇒ 非颜色角色允许深色缺失（CSS 继承）。
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct TokenSet {
    light: BTreeMap<String, String>,
    dark: BTreeMap<String, String>,
}

impl TokenSet {
    /// 从 CSS 文本解析令牌。
    ///
    /// 识别两个块：`:root { … }`（浅色）与
    /// `:root[data-theme="dark"] { … }`（深色）。
    pub fn parse(css: &str) -> Result<Self, TokenError> {
        let stripped = strip_comments(css);
        let mut light: Option<BTreeMap<String, String>> = None;
        let mut dark: Option<BTreeMap<String, String>> = None;

        for (selector, body) in css_blocks(&stripped) {
            let vars = parse_vars(&body);
            if vars.is_empty() {
                continue;
            }
            if selector == ":root" {
                light = Some(vars);
            } else if selector == ":root[data-theme=\"dark\"]" {
                dark = Some(vars);
            }
        }

        let light =
            light.ok_or_else(|| TokenError::new("tokens: 找不到 :root 块（浅色令牌缺失）"))?;
        let dark = dark.ok_or_else(|| {
            TokenError::new("tokens: 找不到 :root[data-theme=\"dark\"] 块（深色令牌缺失）")
        })?;

        // ⚠️ 只对**颜色角色**要求两套齐全（与既有守卫同口径）。
        let mut color_roles: BTreeSet<&str> = BTreeSet::new();
        for (name, value) in light.iter().chain(dark.iter()) {
            if is_color_value(value) {
                color_roles.insert(name.as_str());
            }
        }
        let missing_in_dark: Vec<&str> = color_roles
            .iter()
            .copied()
            .filter(|name| !dark.contains_key(*name))
            .collect();
        let missing_in_light: Vec<&str> = color_roles
            .iter()
            .copied()
            .filter(|name| !light.contains_key(*name))
            .collect();

        if !missing_in_dark.is_empty() || !missing_in_light.is_empty() {
            return Err(TokenError::new(format!(
                "tokens: 颜色角色集合不一致 —— 深色缺 [{}]；浅色缺 [{}]",
                missing_in_dark.join(", "),
                missing_in_light.join(", ")
            )));
        }

        Ok(Self { light, dark })
    }

    /// 取一个角色的取值（**含继承**：该主题没定义 ⇒ 回退到浅色）。
    pub fn get(&self, theme: TokenTheme, name: &str) -> Option<&str> {
        let map = match theme {
            TokenTheme::Light => &self.light,
            TokenTheme::Dark => &self.dark,
        };
        map.get(name)
            .or_else(|| self.light.get(name))
            .map(String::as_str)
    }

    /// 取一个角色的取值（**不含继承**：只看该主题自己定义了什么）。
    pub fn strict_get(&self, theme: TokenTheme, name: &str) -> Option<&str> {
        let map = match theme {
            TokenTheme::Light => &self.light,
            TokenTheme::Dark => &self.dark,
        };
        map.get(name).map(String::as_str)
    }

    /// 全部角色名（**并集**：深色独有的角色也在内）。
    pub fn names(&self) -> Vec<&str> {
        let mut set: BTreeSet<&str> = BTreeSet::new();
        for name in self.light.keys().chain(self.dark.keys()) {
            set.insert(name.as_str());
        }
        set.into_iter().collect()
    }

    /// 角色数量（并集）。
    pub fn len(&self) -> usize {
        self.names().len()
    }

    /// 是否没有角色。
    pub fn is_empty(&self) -> bool {
        self.light.is_empty() && self.dark.is_empty()
    }

    /// 深色块**自己**定义的角色（不含继承）。
    pub fn dark_defined(&self) -> Vec<&str> {
        self.dark.keys().map(String::as_str).collect()
    }

    /// 浅色块**自己**定义的角色（不含继承）。
    pub fn light_defined(&self) -> Vec<&str> {
        self.light.keys().map(String::as_str).collect()
    }

    /// 渲染成一段 CSS 变量（供 Web 前端注入）。
    ///
    /// ⚠️ 输出的是**并集**且**按主题解析后的值**（深色块没定义的 ⇒ 取浅色值）
    ///   ⇒ 注入后前端拿到的是**完整可用**的一套变量。
    pub fn to_css_variables(&self, theme: TokenTheme) -> String {
        let mut out = String::from(":root {\n");
        for name in self.names() {
            let value = self.get(theme, name).unwrap_or_default();
            out.push_str("  ");
            out.push_str(name);
            out.push_str(": ");
            out.push_str(value);
            out.push_str(";\n");
        }
        out.push_str("}\n");
        out
    }
}

/// 取值是不是**颜色**（与既有守卫的 `is_color_value` 同口径）。
fn is_color_value(value: &str) -> bool {
    let v = value.trim().to_lowercase();
    v.starts_with('#') || v.starts_with("rgb") || v.starts_with("hsl")
}

/// 去掉 CSS 注释（`/* … */`）。
fn strip_comments(css: &str) -> String {
    let bytes = css.as_bytes();
    let mut out = String::with_capacity(css.len());
    let mut i = 0usize;
    while i < bytes.len() {
        if bytes[i] == b'/' && i + 1 < bytes.len() && bytes[i + 1] == b'*' {
            let mut j = i + 2;
            while j + 1 < bytes.len() && !(bytes[j] == b'*' && bytes[j + 1] == b'/') {
                j += 1;
            }
            i = (j + 2).min(bytes.len());
            out.push(' ');
        } else {
            let ch = css[i..].chars().next().unwrap_or(' ');
            out.push(ch);
            i += ch.len_utf8();
        }
    }
    out
}

/// 拆出「选择器 → 块体」。
fn css_blocks(css: &str) -> Vec<(String, String)> {
    let chars: Vec<char> = css.chars().collect();
    let mut out: Vec<(String, String)> = Vec::new();
    let mut sel_start = 0usize;
    let mut i = 0usize;
    while i < chars.len() {
        match chars[i] {
            '{' => {
                let selector: String = chars[sel_start..i]
                    .iter()
                    .collect::<String>()
                    .trim()
                    .to_string();
                let mut depth = 1usize;
                let mut j = i + 1;
                while j < chars.len() && depth > 0 {
                    match chars[j] {
                        '{' => depth += 1,
                        '}' => depth -= 1,
                        _ => {}
                    }
                    j += 1;
                }
                let end = if j > 0 && j <= chars.len() && chars.get(j - 1) == Some(&'}') {
                    j - 1
                } else {
                    chars.len()
                };
                let body: String = chars[i + 1..end.max(i + 1)].iter().collect();
                out.push((selector, body));
                i = j;
                sel_start = j;
            }
            '}' => {
                sel_start = i + 1;
                i += 1;
            }
            _ => i += 1,
        }
    }
    out
}

/// 解析块体里的 CSS 自定义属性。
///
/// ⚠️ **不能逐行解析**（第一版就是这么写的，被本 crate 的测试当场打脸）：
///   @@BT@@design/tokens.css@@BT@@ 里 **一行有多个声明**
///   （@@BT@@--space-1: 4px;  --space-2: 8px;  …@@BT@@ 同一行）
///   ⇒ 逐行解析会把同一行的第 2 个及以后的声明**整条吞掉**
///   ⇒ 角色集合悄悄少一半 ⇒ 深色/浅色的对比结论全错。
///   ⇒ 这里改成**扫全文的「声明对」**（与既有守卫
///   @@BT@@Scripts/measure-token-contrast.py@@BT@@ 的正则口径同思路）。
fn parse_vars(body: &str) -> BTreeMap<String, String> {
    let mut map = BTreeMap::new();
    let bytes = body.as_bytes();
    let mut i = 0usize;
    while i < bytes.len() {
        if bytes[i] == b'-' && i + 1 < bytes.len() && bytes[i + 1] == b'-' {
            let mut j = i + 2;
            while j < bytes.len()
                && (bytes[j].is_ascii_alphanumeric() || bytes[j] == b'-' || bytes[j] == b'_')
            {
                j += 1;
            }
            if j > i + 2 && j < bytes.len() && bytes[j] == b':' {
                let name = body[i..j].to_string();
                let mut k = j + 1;
                while k < bytes.len() && bytes[k] != b';' {
                    k += 1;
                }
                if k < bytes.len() {
                    let value = body[j + 1..k].trim().to_string();
                    if !value.is_empty() {
                        map.insert(name, value);
                    }
                    i = k + 1;
                    continue;
                }
            }
        }
        i += 1;
    }
    map
}
