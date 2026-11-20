//! `core::crypto::Cipher` 的 **AES-256-GCM** 实现。
//!
//! ⚠️ **为什么住在另一个 crate**：
//!   `core` 必须保持**零依赖**（总纲 §4.2 规则 1；机器守卫
//!   `Scripts/lint-core-dependencies.py` 断言 `core/Cargo.toml` 没有任何依赖声明）
//!   ⇒ `core` 里只放 `trait Cipher`（**接口先行**），具体算法住在这里。
//!
//! ⚠️ **选型依据**（查证结论，不是「拿最新的」）：
//!   · `aes-gcm` 0.11.1 的 `rust-version` = **1.85** ⇒ 正好等于本仓 MSRV
//!     （`rust-toolchain.toml` 钉 1.100.0，CI 的 msrv job 用 1.85）；
//!   · 许可证 `Apache-2.0 OR MIT` ⇒ 与本仓 `license = "MIT"` 兼容；
//!   · 纯 Rust 实现（RustCrypto/AEADs），有架构相关硬件加速；
//!   · **AEAD**（带认证标签）⇒ 篡改 / 截断**必然**解密失败（G1-4 的前置）。
//!   ⇒ 查证明细见 `docs/design/stage1-core-minimal-chain.md` §4.1。
//!
//! ⚠️ **密文格式**：`nonce || ciphertext || tag`（自足 ⇒ 解密只需要密文 + 密钥）。
//!   nonce 长度 12 字节（GCM 标准 96 位），tag 长度 16 字节。
//!
//! ⚠️ **没有 `unsafe`**（总纲 §4.2 规则 6：unsafe 目标为 0）。

use aes_gcm::aead::{Aead, AeadCore, Generate, KeyInit};
use aes_gcm::{Aes256Gcm, Key, Nonce};

use core::crypto::{Cipher, CryptoError};

/// 密钥长度（AES-256 = 256 位）。
pub const KEY_LEN: usize = 32;
/// nonce 长度（GCM 标准 96 位）。
pub const NONCE_LEN: usize = 12;
/// 认证标签长度。
pub const TAG_LEN: usize = 16;

/// 本实现用的 nonce 尺寸类型（由算法本身给出，不手抄）。
type NonceSize = <Aes256Gcm as AeadCore>::NonceSize;

/// AES-256-GCM 加密器。
///
/// ⚠️ **`Debug` 手写**：只输出**元数据**（算法名 / nonce 长度），
///   **不输出密钥** —— 一次 `{:?}` 就能把密钥写进日志。
#[derive(Clone)]
pub struct AesGcmCipher {
    cipher: Aes256Gcm,
}

impl std::fmt::Debug for AesGcmCipher {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("AesGcmCipher")
            .field("algorithm", &"AES-256-GCM")
            .field("nonce_len", &NONCE_LEN)
            .field("tag_len", &TAG_LEN)
            .finish()
    }
}

impl AesGcmCipher {
    /// 用给定密钥构造。
    pub fn new(key: &[u8; KEY_LEN]) -> Self {
        let key = Key::<Aes256Gcm>::try_from(&key[..])
            .expect("key length is checked by the [u8; KEY_LEN] type");
        Self {
            cipher: Aes256Gcm::new(&key),
        }
    }

    /// 生成一把**随机**密钥（原型级：密钥来自 OS 的 CSPRNG）。
    ///
    /// ⚠️ **生产环境的密钥来源不在这里** —— 那是 Keychain / DPAPI / Secret Service
    ///   的事（总纲 §4.2 规则 1：core 不直接调 Keychain）。
    ///   本函数只服务「原型跑起来」与「测试」。
    pub fn generate_key() -> Result<[u8; KEY_LEN], CryptoError> {
        <[u8; KEY_LEN]>::try_generate().map_err(|_| CryptoError::new("key generation failed"))
    }
}

impl Cipher for AesGcmCipher {
    fn encrypt(&self, plaintext: &[u8]) -> Result<Vec<u8>, CryptoError> {
        // ⚠️ **每次都用新 nonce** —— 复用 nonce 会让同一密钥下的两段明文互相泄露。
        let nonce_bytes = self.generate_nonce()?;
        let nonce = Nonce::<NonceSize>::try_from(&nonce_bytes[..])
            .map_err(|_| CryptoError::new("nonce length mismatch"))?;
        let ciphertext = self
            .cipher
            .encrypt(&nonce, plaintext)
            .map_err(|_| CryptoError::new("aes-gcm encryption failed"))?;
        let mut out = nonce_bytes;
        out.extend_from_slice(&ciphertext);
        Ok(out)
    }

    fn decrypt(&self, ciphertext: &[u8]) -> Result<Vec<u8>, CryptoError> {
        if ciphertext.len() < NONCE_LEN + TAG_LEN {
            return Err(CryptoError::new(format!(
                "ciphertext too short: {} < {}",
                ciphertext.len(),
                NONCE_LEN + TAG_LEN
            )));
        }
        let (nonce_bytes, body) = ciphertext.split_at(NONCE_LEN);
        let nonce = Nonce::<NonceSize>::try_from(nonce_bytes)
            .map_err(|_| CryptoError::new("nonce length mismatch"))?;
        // ⚠️ **失败关闭**：错误密钥 / 篡改 / 截断一律返回 `Err`，
        //   绝不返回「尽力而为」的明文（总纲 §7 G1-4 的判据）。
        self.cipher
            .decrypt(&nonce, body)
            .map_err(|_| CryptoError::new("aes-gcm decryption failed"))
    }

    fn generate_nonce(&self) -> Result<Vec<u8>, CryptoError> {
        let nonce = Nonce::<NonceSize>::try_generate()
            .map_err(|_| CryptoError::new("nonce generation failed"))?;
        Ok(nonce.to_vec())
    }

    fn nonce_len(&self) -> usize {
        NONCE_LEN
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn round_trip_recovers_plaintext() {
        let key = AesGcmCipher::generate_key().unwrap();
        let cipher = AesGcmCipher::new(&key);
        let plaintext = b"clipboard secret \xe4\xb8\xad\xe6\x96\x87";
        let ct = cipher.encrypt(plaintext).unwrap();
        assert_eq!(cipher.decrypt(&ct).unwrap(), plaintext.to_vec());
    }

    #[test]
    fn ciphertext_has_no_plaintext_bytes() {
        let key = AesGcmCipher::generate_key().unwrap();
        let cipher = AesGcmCipher::new(&key);
        let secret = b"UNIQUE-PLAINTEXT-MARKER-9f3a";
        let ct = cipher.encrypt(secret).unwrap();
        assert!(
            !ct.windows(secret.len()).any(|w| w == secret),
            "密文里出现了明文子串"
        );
    }

    #[test]
    fn nonce_is_unique_per_encryption() {
        let key = AesGcmCipher::generate_key().unwrap();
        let cipher = AesGcmCipher::new(&key);
        let a = cipher.encrypt(b"same plaintext").unwrap();
        let b = cipher.encrypt(b"same plaintext").unwrap();
        assert_ne!(
            &a[..NONCE_LEN],
            &b[..NONCE_LEN],
            "同一密钥下的两次加密必须用不同 nonce"
        );
        assert_ne!(a, b, "相同明文两次加密的密文必须不同");
    }

    #[test]
    fn wrong_key_fails_closed() {
        let key = AesGcmCipher::generate_key().unwrap();
        let other = AesGcmCipher::generate_key().unwrap();
        let cipher = AesGcmCipher::new(&key);
        let ct = cipher.encrypt(b"secret").unwrap();
        assert!(AesGcmCipher::new(&other).decrypt(&ct).is_err());
    }

    #[test]
    fn tampered_ciphertext_fails_closed() {
        let key = AesGcmCipher::generate_key().unwrap();
        let cipher = AesGcmCipher::new(&key);
        let mut ct = cipher.encrypt(b"secret payload").unwrap();
        let last = ct.len() - 1;
        ct[last] ^= 0x01;
        assert!(cipher.decrypt(&ct).is_err());
    }

    #[test]
    fn truncated_ciphertext_fails_closed() {
        let key = AesGcmCipher::generate_key().unwrap();
        let cipher = AesGcmCipher::new(&key);
        let ct = cipher.encrypt(b"secret payload").unwrap();
        assert!(cipher.decrypt(&ct[..ct.len() - 1]).is_err());
        assert!(cipher.decrypt(&ct[..NONCE_LEN]).is_err());
        assert!(cipher.decrypt(&[]).is_err());
    }

    #[test]
    fn debug_never_leaks_key() {
        let key = AesGcmCipher::generate_key().unwrap();
        let cipher = AesGcmCipher::new(&key);
        let dbg = format!("{cipher:?}");
        let hex: String = key.iter().map(|b| format!("{b:02x}")).collect();
        assert!(!dbg.contains(&hex), "Debug 泄露了密钥：{dbg}");
        assert!(dbg.contains("AES-256-GCM"), "{dbg}");
    }

    #[test]
    fn nonce_len_matches_contract() {
        let key = AesGcmCipher::generate_key().unwrap();
        let cipher = AesGcmCipher::new(&key);
        assert_eq!(cipher.nonce_len(), NONCE_LEN);
        assert_eq!(cipher.generate_nonce().unwrap().len(), NONCE_LEN);
    }

    #[test]
    fn empty_plaintext_round_trips() {
        let key = AesGcmCipher::generate_key().unwrap();
        let cipher = AesGcmCipher::new(&key);
        let ct = cipher.encrypt(b"").unwrap();
        assert_eq!(ct.len(), NONCE_LEN + TAG_LEN);
        assert_eq!(cipher.decrypt(&ct).unwrap(), Vec::<u8>::new());
    }
}
