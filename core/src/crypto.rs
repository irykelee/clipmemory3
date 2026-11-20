//! 加密接口 —— **接口先行**（总纲 §4.2 规则 1：core 不得依赖任何 OS / UI crate）。
//!
//! ⚠️ **core 里只有 trait，没有实现**：
//!   具体算法（`aes-gcm`）住在**另一个 crate**（`core-crypto`）⇒
//!   core 仍然是**零依赖**（机器守卫 `Scripts/lint-core-dependencies.py` 断言）。
//!   ⇒ 「哪个算法」「密钥从哪来」都是**换实现**的事，不是改 core 的事。
//!
//! ⚠️ **密文格式由实现方定义，但必须自洽**：
//!   本 trait 约定密文是 `nonce || ciphertext || tag` 的**单块自足**字节串
//!   ⇒ 解密方只需要「密文 + 密钥」两样东西，不依赖外部状态。
//!
//! ⚠️ **密钥后端**（Keychain / DPAPI / Secret Service）**不在**本 trait 里
//!   —— 那是平台层的事（总纲 §4.2 规则 1：core 不直接调 Keychain）。

use std::fmt;

/// 加密 / 解密失败。
///
/// ⚠️ **消息里不得出现明文**（失败时最容易不小心把待加密内容拼进消息里）。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CryptoError {
    pub message: String,
}

impl CryptoError {
    pub fn new(message: impl Into<String>) -> Self {
        Self {
            message: message.into(),
        }
    }
}

impl fmt::Display for CryptoError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for CryptoError {}

/// 条目内容加密器。
///
/// ⚠️ **失败关闭**：解密失败（错误密钥 / 篡改 / 截断）**必须**返回 `Err`，
///   绝不能返回「尽力而为」的明文（总纲 §7 G1-4 的判据）。
pub trait Cipher: Send + Sync {
    /// 加密。
    ///
    /// 返回的字节是**自足**的：`nonce || ciphertext || tag`。
    fn encrypt(&self, plaintext: &[u8]) -> Result<Vec<u8>, CryptoError>;

    /// 解密（失败关闭）。
    fn decrypt(&self, ciphertext: &[u8]) -> Result<Vec<u8>, CryptoError>;

    /// 生成一个**全新**的 nonce。
    ///
    /// ⚠️ **每次都必须不同** —— 复用 nonce 会让同一密钥下的两段明文互相泄露。
    fn generate_nonce(&self) -> Result<Vec<u8>, CryptoError>;

    /// nonce 的字节长度。
    fn nonce_len(&self) -> usize;
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 冒烟：trait 可用、错误类型可用。
    #[test]
    fn crypto_error_is_displayable_and_comparable() {
        let e = CryptoError::new("boom");
        assert_eq!(e, CryptoError::new("boom"));
        assert_eq!(format!("{e}"), "boom");
        assert_eq!(format!("{e:?}"), "CryptoError { message: \"boom\" }");
    }

    /// 冒烟：`Cipher` 是**对象安全**的 ⇒ 平台层可以用 `Box<dyn Cipher>` 注入不同实现。
    #[test]
    fn cipher_trait_is_object_safe() {
        fn takes_dyn(_c: &dyn Cipher) {}
        fn _assert_object_safe(_c: Box<dyn Cipher>) {}
        // 只需要能编译 ⇒ trait 确实对象安全。
        let _ = takes_dyn;
    }
}
