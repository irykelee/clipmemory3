//! ClipMemory 3.0 · CLI 版剪贴板管理器（阶段 1 B 线第 2 步）。
//!
//! ⚠️ **原型级** —— 能力边界见 `docs/design/stage1-cli-app.md`，别把它当成 2.x 的替代品：
//!   · 密钥落**文件**（0o600）⇒ **不是** Keychain / DPAPI / Secret Service
//!   · 无 schema 版本、无迁移、无备份、无单写者队列（`core::storage` 自己的注释已写明）
//!   · `watch` 是**轮询 + 内容比对**（arboard 没有变更监听 API）
//!   · `copy` 只写回**文本**表示
//!
//! ✅ **它是真的能用**：真实系统剪贴板 → 加密落盘 → 检索 → 取回。
//!
//! ⚠️ **隐私口径**（与 core 的硬约束对齐）：
//!   · `watch` 的输出**只有元数据**（长度 / 计数）⇒ 一次 `{:?}` 也不会泄露内容；
//!   · `list` / `search` / `show` 打印**内容**是**用户主动请求的终端输出**（功能本身），
//!     **不是日志** ⇒ 二者不可混为一谈。

use std::fs;
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use core::ClipboardPort;
use core::crypto::Cipher;
use core::domain::{Entry, EntryId, Representations};
use core::search::{MatchMode, SearchIndex};
use core::storage::{FileStore, StorageBackend, StoredEntry};
use core_crypto::AesGcmCipher;
use platform_common::ArboardClipboard;

const HELP: &str = r#"ClipMemory 3.0 · CLI 版剪贴板管理器（阶段 1 B 线第 2 步 · 原型级）

用法：
  clipmem watch [--interval-ms N] [--once]   监听剪贴板 → 加密入库
  clipmem list [--limit N]                   列出最近的条目（默认 20 条）
  clipmem search <关键词> [--limit N]        搜索（子串语义，与 2.x 一致）
  clipmem show <id>                          打印一条目的完整内容
  clipmem copy <id>                          把条目的文本表示写回剪贴板

数据目录（macOS）：
  ~/Library/Application Support/ClipMemory3/
    key.bin        加密密钥（0o600）—— 原型级，不是 Keychain
    history.bin    条目库（追加式；载荷全部是密文）

已知边界（原型级）：
  · watch 是轮询 + 内容比对 ⇒ arboard 无变更监听 ⇒ 漏掉「复制完全相同的内容」
  · copy 写回的内容若不在库里，会被 watch 当成新条目再收一次
  · copy 只支持文本表示；图片 / 文件列表写回尚未支持
  · 无 schema 版本、无迁移、无备份、无单写者队列"#;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match run(&args) {
        Ok(()) => ExitCode::SUCCESS,
        Err(msg) => {
            eprintln!("❌ {msg}");
            ExitCode::FAILURE
        }
    }
}

fn run(args: &[String]) -> Result<(), String> {
    let cmd = args.first().map(String::as_str).unwrap_or("help");
    let rest = if args.is_empty() { &[][..] } else { &args[1..] };
    match cmd {
        "watch" => cmd_watch(rest),
        "list" => cmd_list(rest),
        "search" => cmd_search(rest),
        "show" => cmd_show(rest),
        "copy" => cmd_copy(rest),
        "help" | "--help" | "-h" => {
            println!("{HELP}");
            Ok(())
        }
        other => Err(format!("未知命令「{other}」—— 用 clipmem help 看用法")),
    }
}

// ── 数据目录 / 密钥 ─────────────────────────────────────────────────────────

// TODO(阶段 1 第 3 步 · UI 外壳)：本函数与 platform_id() 的平台差异应收进 platform 层
// ⇒ 届时会有**第二份**实现 ⇒ 本文件是「第一份」，不是「唯一一份」 ⇒ 分叉风险。
fn data_dir() -> PathBuf {
    let home = std::env::var_os("HOME")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("/"));
    if cfg!(target_os = "macos") {
        home.join("Library")
            .join("Application Support")
            .join("ClipMemory3")
    } else if let Some(x) = std::env::var_os("XDG_DATA_HOME") {
        PathBuf::from(x).join("clipmemory3")
    } else {
        home.join(".local").join("share").join("clipmemory3")
    }
}

// TODO(阶段 1 第 3 步 · UI 外壳)：本函数与 platform_id() 的平台差异应收进 platform 层
// ⇒ 届时会有**第二份**实现 ⇒ 本文件是「第一份」，不是「唯一一份」 ⇒ 分叉风险。
fn platform_id() -> &'static str {
    if cfg!(target_os = "macos") {
        "macos"
    } else if cfg!(target_os = "windows") {
        "windows"
    } else if cfg!(target_os = "linux") {
        "linux"
    } else {
        "unknown"
    }
}

/// 设置 POSIX 权限位（数据目录 `0o700`、密钥文件 `0o600`）。
fn set_mode(path: &Path, mode: u32) {
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = fs::set_permissions(path, fs::Permissions::from_mode(mode));
    }
    #[cfg(not(unix))]
    let _ = (path, mode);
}

/// 以 **0600** 一次性建文件并写入密钥。
///
/// ⚠️ **为什么不能用 `fs::write` 再 chmod**（第三十四轮独立核验 S-3【Low】实测）：
///   `fs::write` 以 `0o666 & ~umask` 建文件 ⇒ 在 chmod 之前存在 **0644 世界可读窗口**
///   ⇒ 拿到 `key.bin` 就能解开 `history.bin` 的**全部**内容 ⇒ 影响面是全部历史的机密性。
///   ⇒ 改为**建文件时就带 0600 模式**（`OpenOptionsExt::mode`）⇒ 窗口**不存在**。
fn write_key_file(path: &Path, key: &[u8; core_crypto::KEY_LEN]) -> Result<(), String> {
    #[cfg(unix)]
    {
        use std::io::Write;
        use std::os::unix::fs::OpenOptionsExt;
        let mut f = std::fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .mode(0o600)
            .open(path)
            .map_err(|e| format!("创建密钥文件失败：{e}"))?;
        f.write_all(key).map_err(|e| format!("写密钥失败：{e}"))?;
        f.sync_all().map_err(|e| format!("落盘密钥失败：{e}"))?;
        Ok(())
    }
    #[cfg(not(unix))]
    {
        fs::write(path, key).map_err(|e| format!("写密钥失败：{e}"))?;
        set_mode(path, 0o600);
        Ok(())
    }
}

/// 取密钥；没有就生成一个并落盘（0o600）。
///
/// ⚠️ **原型级的明文密钥文件** —— 阶段 2 要换成 Keychain / DPAPI / Secret Service。
fn load_or_create_key(dir: &Path) -> Result<[u8; core_crypto::KEY_LEN], String> {
    let path = dir.join("key.bin");
    if path.exists() {
        let bytes = fs::read(&path).map_err(|e| format!("读密钥失败：{e}"))?;
        if bytes.len() != core_crypto::KEY_LEN {
            return Err(format!(
                "密钥文件长度异常（{} 字节，应为 {}）",
                bytes.len(),
                core_crypto::KEY_LEN
            ));
        }
        let mut key = [0u8; core_crypto::KEY_LEN];
        key.copy_from_slice(&bytes);
        return Ok(key);
    }
    let key = AesGcmCipher::generate_key().map_err(|e| format!("生成密钥失败：{e}"))?;
    fs::create_dir_all(dir).map_err(|e| format!("创建数据目录失败：{e}"))?;
    set_mode(dir, 0o700);
    write_key_file(&path, &key)?;
    Ok(key)
}

// ── 历史库 ─────────────────────────────────────────────────────────────────

struct History {
    store: FileStore,
    cipher: AesGcmCipher,
}

impl History {
    fn open() -> Result<Self, String> {
        let dir = data_dir();
        fs::create_dir_all(&dir).map_err(|e| format!("创建数据目录失败：{e}"))?;
        set_mode(&dir, 0o700);
        let key = load_or_create_key(&dir)?;
        let cipher = AesGcmCipher::new(&key);
        let store =
            FileStore::open(dir.join("history.bin")).map_err(|e| format!("打开条目库失败：{e}"))?;
        Ok(Self { store, cipher })
    }

    /// 加密后落盘（载荷里**只有密文**）。
    fn insert(&self, entry: &Entry) -> Result<(), String> {
        let bytes = core::domain::encode_entry(entry);
        let payload = self
            .cipher
            .encrypt(&bytes)
            .map_err(|e| format!("加密失败：{e}"))?;
        self.store
            .insert(StoredEntry {
                id: entry.id,
                created_at_unix_ms: entry.created_at_unix_ms,
                payload,
            })
            .map_err(|e| format!("写条目库失败：{e}"))
    }

    /// 读出全部条目（解密 + 解码）。
    fn entries(&self) -> Result<Vec<Entry>, String> {
        let snapshot = self
            .store
            .snapshot()
            .map_err(|e| format!("读条目库失败：{e}"))?;
        let mut out = Vec::with_capacity(snapshot.len());
        for s in snapshot {
            let plain = self
                .cipher
                .decrypt(&s.payload)
                .map_err(|e| format!("解密失败（#{}）：{e}", s.id.0))?;
            let entry = core::domain::decode_entry(&plain)
                .map_err(|e| format!("解码失败（#{}）：{e}", s.id.0))?;
            out.push(entry);
        }
        Ok(out)
    }

    /// 库里最大的 id（**不解密**，快）。
    fn max_id(&self) -> Result<u64, String> {
        let snapshot = self
            .store
            .snapshot()
            .map_err(|e| format!("读条目库失败：{e}"))?;
        Ok(snapshot.iter().map(|s| s.id.0).max().unwrap_or(0))
    }
}

fn now_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis() as u64)
        .unwrap_or(0)
}

// ── 子命令 ─────────────────────────────────────────────────────────────────

fn cmd_watch(args: &[String]) -> Result<(), String> {
    let interval = flag_duration(args, "--interval-ms", Duration::from_millis(1000))?;
    let once = args.iter().any(|a| a == "--once");
    let history = History::open()?;
    let mut next_id = history.max_id()? + 1;
    let mut port =
        ArboardClipboard::new(platform_id()).map_err(|e| format!("打开剪贴板失败：{e}"))?;
    println!(
        "👀 监听剪贴板（每 {} ms 轮询一次）—— Ctrl-C 停止",
        interval.as_millis()
    );
    let mut last: Option<Representations> = None;
    loop {
        let reps = port
            .capture_content()
            .map_err(|e| format!("读剪贴板失败：{e}"))?;
        // ⚠️ **空快照不入库**（第三十四轮独立核验 S-2【Medium】实测：150 次**真实复制**里
        //   **59 次**读到空快照 ⇒ macOS 复制是「clearContents → setString」两段式，
        //   四次独立读会落进 clear 之后的空窗 ⇒ 历史里会混入垃圾行）。
        let is_empty = reps.text.is_none()
            && reps.html.is_none()
            && reps.image.is_none()
            && reps.file_list.is_none();
        let is_new = match &last {
            // 首轮只建基线（不把启动前的陈旧内容收进来）；`--once` 例外（那是自测用）。
            None => once && !is_empty,
            Some(prev) => prev != &reps && !is_empty,
        };
        if is_new {
            let id = EntryId(next_id);
            next_id += 1;
            let entry = Entry {
                id,
                created_at_unix_ms: now_ms(),
                source_app: None,
                pinned: false,
                tags: Vec::new(),
                representations: reps.clone(),
            };
            history.insert(&entry)?;
            println!("✅ #{} 已入库 · {}", id, meta_line(&entry));
            last = Some(reps);
        } else if last.is_none() {
            last = Some(reps);
        }
        if once {
            return Ok(());
        }
        std::thread::sleep(interval);
    }
}

fn cmd_list(args: &[String]) -> Result<(), String> {
    let limit = flag_usize(args, "--limit", 20)?;
    let history = History::open()?;
    let mut entries = history.entries()?;
    entries.sort_by(|a, b| {
        b.created_at_unix_ms
            .cmp(&a.created_at_unix_ms)
            .then(b.id.cmp(&a.id))
    });
    entries.truncate(limit);
    if entries.is_empty() {
        println!("（库里还没有条目 —— 先跑 `clipmem watch`）");
        return Ok(());
    }
    println!("{:<6} {:<14} 内容预览", "ID", "时间(Unix 秒)");
    for e in &entries {
        println!(
            "{:<6} {:<14} {}",
            e.id.0,
            e.created_at_unix_ms / 1000,
            preview(e)
        );
    }
    Ok(())
}

fn cmd_search(args: &[String]) -> Result<(), String> {
    let query =
        positional(args, &["--limit"]).ok_or("用法：clipmem search <关键词> [--limit N]")?;
    let limit = flag_usize(args, "--limit", 20)?;
    let history = History::open()?;
    let entries = history.entries()?;
    let mut index = SearchIndex::new();
    for e in &entries {
        index.insert(e);
    }
    let hits = index.search(&query, MatchMode::Substring);
    if hits.is_empty() {
        println!("没有命中「{query}」");
        return Ok(());
    }
    println!("{:<6} {:<14} 命中表示", "ID", "时间(Unix 秒)");
    for h in hits.iter().take(limit) {
        let kinds: Vec<String> = h.matched.iter().map(|k| format!("{k:?}")).collect();
        let when = entries
            .iter()
            .find(|e| e.id == h.id)
            .map(|e| e.created_at_unix_ms / 1000)
            .unwrap_or(0);
        println!("{:<6} {:<14} {}", h.id.0, when, kinds.join("+"));
    }
    Ok(())
}

fn cmd_show(args: &[String]) -> Result<(), String> {
    let id = positional(args, &[]).ok_or("用法：clipmem show <id>")?;
    let id: u64 = id.parse().map_err(|_| "id 必须是整数".to_string())?;
    let history = History::open()?;
    let entries = history.entries()?;
    let e = entries
        .iter()
        .find(|e| e.id.0 == id)
        .ok_or_else(|| format!("库里没有 #{id}"))?;
    println!(
        "#{} · {} · {}",
        e.id.0,
        e.created_at_unix_ms / 1000,
        meta_line(e)
    );
    let r = &e.representations;
    if let Some(t) = &r.text {
        println!("\n--- 文本 ---\n{t}");
    }
    if let Some(h) = &r.html {
        println!("\n--- HTML ---\n{h}");
    }
    if let Some(f) = &r.file_list {
        println!("\n--- 文件列表 ---\n{}", f.join("\n"));
    }
    if let Some(i) = &r.image {
        println!(
            "\n--- 图片 ---\n{}×{} 像素（{} 字节）",
            i.width,
            i.height,
            i.bytes.len()
        );
    }
    Ok(())
}

fn cmd_copy(args: &[String]) -> Result<(), String> {
    let id = positional(args, &[]).ok_or("用法：clipmem copy <id>")?;
    let id: u64 = id.parse().map_err(|_| "id 必须是整数".to_string())?;
    let history = History::open()?;
    let entries = history.entries()?;
    let e = entries
        .iter()
        .find(|e| e.id.0 == id)
        .ok_or_else(|| format!("库里没有 #{id}"))?;
    let text = e
        .representations
        .text
        .as_deref()
        .or(e.representations.html.as_deref())
        .ok_or("该条目没有可写回的文本表示（图片 / 文件列表写回尚未支持）")?;
    let mut port =
        ArboardClipboard::new(platform_id()).map_err(|e| format!("打开剪贴板失败：{e}"))?;
    port.write_text(text)
        .map_err(|e| format!("写回剪贴板失败：{e}"))?;
    println!("✅ #{} 已写回剪贴板（{} 字节文本）", id, text.len());
    Ok(())
}

// ── 输出helper ──────────────────────────────────────────────────────────────

/// **元数据**摘要（**不含内容**）—— 与 core 的隐私硬约束一致。
fn meta_line(entry: &Entry) -> String {
    let r = &entry.representations;
    let mut parts: Vec<String> = Vec::new();
    if r.text.is_some() {
        parts.push("文本".to_string());
    }
    if r.html.is_some() {
        parts.push("HTML".to_string());
    }
    if let Some(i) = &r.image {
        parts.push(format!("图片 {}×{}", i.width, i.height));
    }
    if let Some(f) = &r.file_list {
        parts.push(format!("文件 {} 个", f.len()));
    }
    if parts.is_empty() {
        parts.push("空".to_string());
    }
    let text_bytes = r.text.as_ref().map(|t| t.len()).unwrap_or(0);
    format!("{} · 文本 {} 字节", parts.join("+"), text_bytes)
}

/// 内容预览（**用户主动请求的终端输出** ⇒ 这里显示内容是功能本身，不是日志泄漏）。
fn preview(entry: &Entry) -> String {
    let r = &entry.representations;
    if let Some(t) = &r.text {
        let s: String = t.chars().take(80).collect();
        return s.replace(char::from(10), "⏎");
    }
    if let Some(h) = &r.html {
        let s: String = h.chars().take(80).collect();
        return format!("[HTML] {}", s.replace(char::from(10), "⏎"));
    }
    if let Some(i) = &r.image {
        return format!("[图片 {}×{}]", i.width, i.height);
    }
    if let Some(f) = &r.file_list {
        return format!("[文件 {} 个] {}", f.len(), f.join(", "));
    }
    "[空]".to_string()
}

// ── 参数解析（零依赖） ──────────────────────────────────────────────────────

/// 取第一个**位置参数**；`skip` 里的 flag 会连同它的取值一起跳过。
fn positional(args: &[String], skip: &[&str]) -> Option<String> {
    let mut i = 0;
    while i < args.len() {
        let a = &args[i];
        if skip.contains(&a.as_str()) {
            i += 2;
            continue;
        }
        if a.starts_with("--") {
            i += 1;
            continue;
        }
        return Some(a.clone());
    }
    None
}

fn flag_usize(args: &[String], name: &str, default: usize) -> Result<usize, String> {
    for (i, a) in args.iter().enumerate() {
        if a == name {
            let v = args.get(i + 1).ok_or_else(|| format!("{name} 缺少取值"))?;
            return v
                .parse::<usize>()
                .map_err(|_| format!("{name} 的取值必须是非负整数"));
        }
    }
    Ok(default)
}

fn flag_duration(args: &[String], name: &str, default: Duration) -> Result<Duration, String> {
    let ms = flag_usize(args, name, default.as_millis() as usize)?;
    if ms == 0 {
        return Err(format!("{name} 必须是正数"));
    }
    Ok(Duration::from_millis(ms as u64))
}
