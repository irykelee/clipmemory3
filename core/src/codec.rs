//! 手写二进制编解码的**基元**（core **零依赖** ⇒ 不能引 serde）。
//!
//! ⚠️ **为什么自己写**：`core/Cargo.toml` 的 `[dependencies]` **必须为空**
//!   （机器守卫 `Scripts/lint-core-dependencies.py` 用真正的 TOML 解析器断言）
//!   ⇒ 连 `serde` 都不能进 ⇒ 序列化格式只能自己定义。
//!
//! ⚠️ **字节序固定为小端** ⇒ 同一份输入在任何平台都得到**同一串字节**
//!   （与 `Scripts/stage0-corpus.py` 的「跨平台字节确定」同一条纪律）。
//!
//! ⚠️ **长度一律用 `u64`** ⇒ 没有任何 `usize → u32` 的截断风险。

use std::fmt;

/// 编解码失败。
///
/// ⚠️ **消息里只允许出现「字段名 / 字节偏移 / 版本号」**，
///   绝不允许出现被编解码的**内容**（用户剪贴板内容、文件路径…）。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CodecError {
    pub message: String,
}

impl CodecError {
    pub(crate) fn new(message: impl Into<String>) -> Self {
        Self {
            message: message.into(),
        }
    }
}

impl fmt::Display for CodecError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for CodecError {}

/// 顺序写入器（小端整数）。
#[derive(Default)]
pub(crate) struct Writer {
    buf: Vec<u8>,
}

impl Writer {
    pub(crate) fn new() -> Self {
        Self { buf: Vec::new() }
    }

    pub(crate) fn u8(&mut self, v: u8) {
        self.buf.push(v);
    }

    pub(crate) fn u16(&mut self, v: u16) {
        self.buf.extend_from_slice(&v.to_le_bytes());
    }

    pub(crate) fn u64(&mut self, v: u64) {
        self.buf.extend_from_slice(&v.to_le_bytes());
    }

    pub(crate) fn raw(&mut self, b: &[u8]) {
        self.buf.extend_from_slice(b);
    }

    /// 长度前缀（`u64`）+ UTF-8 字节。
    pub(crate) fn str(&mut self, s: &str) {
        let bytes = s.as_bytes();
        self.u64(bytes.len() as u64);
        self.raw(bytes);
    }

    /// 可选字符串：tag `0` = 无 / `1` = 有。
    pub(crate) fn opt_str(&mut self, s: Option<&str>) {
        match s {
            None => self.u8(0),
            Some(s) => {
                self.u8(1);
                self.str(s);
            }
        }
    }

    pub(crate) fn finish(self) -> Vec<u8> {
        self.buf
    }
}

/// 顺序读取器（小端整数）。
pub(crate) struct Reader<'a> {
    buf: &'a [u8],
    pos: usize,
}

impl<'a> Reader<'a> {
    pub(crate) fn new(buf: &'a [u8]) -> Self {
        Self { buf, pos: 0 }
    }

    pub(crate) fn position(&self) -> usize {
        self.pos
    }

    pub(crate) fn remaining(&self) -> usize {
        self.buf.len() - self.pos
    }

    pub(crate) fn is_empty(&self) -> bool {
        self.remaining() == 0
    }

    fn take(&mut self, n: usize) -> Result<&'a [u8], CodecError> {
        if self.remaining() < n {
            return Err(CodecError::new(format!(
                "truncated at byte {} (need {n}, have {})",
                self.pos,
                self.remaining()
            )));
        }
        let s = &self.buf[self.pos..self.pos + n];
        self.pos += n;
        Ok(s)
    }

    pub(crate) fn u8(&mut self) -> Result<u8, CodecError> {
        Ok(self.take(1)?[0])
    }

    pub(crate) fn u16(&mut self) -> Result<u16, CodecError> {
        let b = self.take(2)?;
        Ok(u16::from_le_bytes([b[0], b[1]]))
    }

    pub(crate) fn u64(&mut self) -> Result<u64, CodecError> {
        let b = self.take(8)?;
        Ok(u64::from_le_bytes([
            b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7],
        ]))
    }

    pub(crate) fn raw(&mut self, n: usize) -> Result<&'a [u8], CodecError> {
        self.take(n)
    }

    /// 长度前缀（`u64`）+ UTF-8 字节。
    pub(crate) fn str(&mut self) -> Result<String, CodecError> {
        let n = self.u64()?;
        let n = usize::try_from(n).map_err(|_| {
            CodecError::new(format!(
                "string length overflows usize at byte {}",
                self.pos
            ))
        })?;
        let b = self.take(n)?;
        String::from_utf8(b.to_vec())
            .map_err(|_| CodecError::new(format!("invalid utf-8 at byte {}", self.pos)))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn writer_reader_round_trip() {
        let mut w = Writer::new();
        w.u8(7);
        w.u16(1234);
        w.u64(u64::MAX);
        w.str("héllo 世界");
        w.opt_str(None);
        w.opt_str(Some("x"));
        w.raw(&[0xAA, 0xBB]);
        let bytes = w.finish();

        let mut r = Reader::new(&bytes);
        assert_eq!(r.u8().unwrap(), 7);
        assert_eq!(r.u16().unwrap(), 1234);
        assert_eq!(r.u64().unwrap(), u64::MAX);
        assert_eq!(r.str().unwrap(), "héllo 世界");
        assert_eq!(r.u8().unwrap(), 0);
        assert_eq!(r.u8().unwrap(), 1);
        assert_eq!(r.str().unwrap(), "x");
        assert_eq!(r.raw(2).unwrap(), &[0xAA, 0xBB]);
        assert!(r.is_empty());
    }

    #[test]
    fn reader_fails_closed_on_truncation() {
        let mut w = Writer::new();
        w.str("hello");
        let mut bytes = w.finish();
        bytes.pop();
        let mut r = Reader::new(&bytes);
        let err = r.str().unwrap_err();
        // 失败原因只含字节偏移，不含内容
        assert!(err.message.contains("truncated"), "{err}");
        assert!(!err.message.contains("hello"), "{err}");
    }

    #[test]
    fn reader_fails_closed_on_invalid_utf8() {
        let mut w = Writer::new();
        w.u64(2);
        w.raw(&[0xFF, 0xFE]);
        let bytes = w.finish();
        let mut r = Reader::new(&bytes);
        let err = r.str().unwrap_err();
        assert!(err.message.contains("utf-8"), "{err}");
    }

    #[test]
    fn lengths_are_u64_so_no_truncation() {
        let mut w = Writer::new();
        w.u64(u64::MAX);
        let bytes = w.finish();
        let mut r = Reader::new(&bytes);
        assert_eq!(r.u64().unwrap(), u64::MAX);
    }
}
