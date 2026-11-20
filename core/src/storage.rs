//! 最小存储 —— **内存** + **临时文件**，同一个 trait（阶段 1 B 线第 1 步 · 子步 1.2）。
//!
//! ⚠️ **原型级，明确不是生产存储**：
//!   总纲 §7 阶段 2 才做 schema 版本 / 迁移 / 备份 / 生产单写者队列
//!   ⇒ 本模块**没有** schema 版本、**没有**迁移、**没有**备份。
//!   本模块只保证「能跑、能测、能出数」。
//!
//! ⚠️ **总纲 §4.2 规则 3「单写者串行命令流」**：
//!   两个后端都用**一把 `Mutex`** 把「改内存态」与「落盘」**放在同一个临界区**里
//!   ⇒ 写操作天然串行 ⇒ 并发写不会丢数据、也不会出现「内存已改但盘上没写」的窗口。
//!
//! ⚠️ **载荷是密文**：[`StoredEntry`] 里只有 `id` / 时间戳是明文，
//!   用户内容全部在 `payload`（**密文**）里 ⇒ 落盘文件里搜不到明文。

use std::collections::BTreeMap;
use std::fmt;
use std::fs::{File, OpenOptions};
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::sync::Mutex;

use crate::codec::{CodecError, Reader, Writer};
use crate::domain::EntryId;

/// 存储层错误。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StorageError {
    pub message: String,
}

impl StorageError {
    pub fn new(message: impl Into<String>) -> Self {
        Self {
            message: message.into(),
        }
    }
}

impl fmt::Display for StorageError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for StorageError {}

impl From<CodecError> for StorageError {
    fn from(e: CodecError) -> Self {
        StorageError::new(e.message)
    }
}

impl From<std::io::Error> for StorageError {
    fn from(e: std::io::Error) -> Self {
        StorageError::new(e.to_string())
    }
}

/// 存储层的一条记录：**载荷是密文**。
///
/// ⚠️ **为什么只有 `id` 与时间戳是明文**：
///   `id` 是索引键（必须能被查）、时间戳是排序键
///   ⇒ 其余全部（来源应用 / 置顶 / 标签 / 四种表示）都在**加密后的 `payload`** 里。
#[derive(Clone, PartialEq, Eq)]
pub struct StoredEntry {
    pub id: EntryId,
    pub created_at_unix_ms: u64,
    /// 加密后的载荷（**不是明文**）。
    pub payload: Vec<u8>,
}

impl fmt::Debug for StoredEntry {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        // ⚠️ 只输出**元数据**：载荷长度（载荷本身是密文，但也不必打印）。
        f.debug_struct("StoredEntry")
            .field("id", &self.id)
            .field("created_at_unix_ms", &self.created_at_unix_ms)
            .field("payload_len", &self.payload.len())
            .finish()
    }
}

/// 存储后端（**内存**与**文件**共用同一个 trait ⇒ 换后端不改调用方）。
pub trait StorageBackend: Send + Sync {
    /// 插入 / 覆盖一条记录。
    ///
    /// ⚠️ **写操作在这里串行化**（后端内部持锁）⇒ 并发写不丢数据。
    fn insert(&self, entry: StoredEntry) -> Result<(), StorageError>;

    /// 按 id 取一条。
    fn get(&self, id: &EntryId) -> Result<Option<StoredEntry>, StorageError>;

    /// 删除一条；返回**是否真的删掉了**（`false` = 原来就没有）。
    fn delete(&self, id: &EntryId) -> Result<bool, StorageError>;

    /// 记录条数。
    fn len(&self) -> Result<usize, StorageError>;

    /// 是否**没有**记录。
    fn is_empty(&self) -> Result<bool, StorageError>;

    /// 一份**不可变快照**（总纲 §4.2 规则 2：UI 只拿快照，不持锁）。
    fn snapshot(&self) -> Result<Vec<StoredEntry>, StorageError>;
}

// ── 内存后端 ────────────────────────────────────────────────────────────────

/// 内存后端。
#[derive(Default)]
pub struct MemoryStore {
    entries: Mutex<BTreeMap<EntryId, StoredEntry>>,
}

impl MemoryStore {
    pub fn new() -> Self {
        Self::default()
    }
}

impl StorageBackend for MemoryStore {
    fn insert(&self, entry: StoredEntry) -> Result<(), StorageError> {
        let mut guard = self.entries.lock().map_err(lock_error)?;
        guard.insert(entry.id, entry);
        Ok(())
    }

    fn get(&self, id: &EntryId) -> Result<Option<StoredEntry>, StorageError> {
        let guard = self.entries.lock().map_err(lock_error)?;
        Ok(guard.get(id).cloned())
    }

    fn delete(&self, id: &EntryId) -> Result<bool, StorageError> {
        let mut guard = self.entries.lock().map_err(lock_error)?;
        Ok(guard.remove(id).is_some())
    }

    fn len(&self) -> Result<usize, StorageError> {
        let guard = self.entries.lock().map_err(lock_error)?;
        Ok(guard.len())
    }

    fn is_empty(&self) -> Result<bool, StorageError> {
        let guard = self.entries.lock().map_err(lock_error)?;
        Ok(guard.is_empty())
    }

    fn snapshot(&self) -> Result<Vec<StoredEntry>, StorageError> {
        let guard = self.entries.lock().map_err(lock_error)?;
        Ok(guard.values().cloned().collect())
    }
}

// ── 文件后端 ────────────────────────────────────────────────────────────────

/// 帧的魔数（`CM3F` = ClipMemory 3 Frame）。
const FRAME_MAGIC: [u8; 4] = *b"CM3F";
/// 帧头长度：magic(4) + kind(1) + len(8)。
const FRAME_HEADER_LEN: usize = 13;
/// 帧类型：写入一条记录。
const FRAME_KIND_UPSERT: u8 = 1;
/// 帧类型：删除一条记录。
const FRAME_KIND_DELETE: u8 = 2;

/// 文件后端（**日志追加**结构 ⇒ 写入是 O(1) 追加，不是 O(n) 全量重写）。
///
/// ⚠️ **原型级的取舍**：每次修改都**追加**一帧，打开时**重放**全部帧重建内存态。
///   ⇒ 写入快、重启不丢；代价是文件里可能有已被覆盖 / 已删除的旧帧
///   （**压实 / 校验和**属于阶段 2）。
pub struct FileStore {
    path: PathBuf,
    state: Mutex<FileState>,
}

struct FileState {
    entries: BTreeMap<EntryId, StoredEntry>,
    file: File,
}

impl FileStore {
    /// 打开（或创建）一个文件后端；**已有文件会被重放** ⇒ 重启后不丢。
    pub fn open(path: impl Into<PathBuf>) -> Result<Self, StorageError> {
        let path = path.into();
        if let Some(parent) = path.parent() {
            if !parent.as_os_str().is_empty() {
                std::fs::create_dir_all(parent)?;
            }
        }
        let mut file = OpenOptions::new()
            .read(true)
            .write(true)
            .create(true)
            // ⚠️ **必须显式 `truncate(false)`**：本后端是**日志追加**结构
            //   ⇒ 打开时**不能**清空已有内容（否则「重启后不丢」就不成立）。
            .truncate(false)
            .open(&path)?;

        let mut bytes = Vec::new();
        file.read_to_end(&mut bytes)?;
        let entries = replay_frames(&bytes)?;

        // 追加位置 = 文件末尾
        file.seek(SeekFrom::End(0))?;

        Ok(Self {
            path,
            state: Mutex::new(FileState { entries, file }),
        })
    }

    /// 后端对应的文件路径。
    pub fn path(&self) -> &Path {
        &self.path
    }
}

impl StorageBackend for FileStore {
    fn insert(&self, entry: StoredEntry) -> Result<(), StorageError> {
        let mut guard = self.state.lock().map_err(lock_error)?;
        let frame = build_upsert_frame(&entry)?;
        guard.file.write_all(&frame)?;
        // ⚠️ **先写盘再改内存**：写盘失败时内存态不动 ⇒ 不会「以为存上了其实没存」。
        guard.file.flush()?;
        guard.entries.insert(entry.id, entry);
        Ok(())
    }

    fn get(&self, id: &EntryId) -> Result<Option<StoredEntry>, StorageError> {
        let guard = self.state.lock().map_err(lock_error)?;
        Ok(guard.entries.get(id).cloned())
    }

    fn delete(&self, id: &EntryId) -> Result<bool, StorageError> {
        let mut guard = self.state.lock().map_err(lock_error)?;
        if !guard.entries.contains_key(id) {
            return Ok(false);
        }
        let frame = build_delete_frame(*id)?;
        guard.file.write_all(&frame)?;
        guard.file.flush()?;
        Ok(guard.entries.remove(id).is_some())
    }

    fn len(&self) -> Result<usize, StorageError> {
        let guard = self.state.lock().map_err(lock_error)?;
        Ok(guard.entries.len())
    }

    fn is_empty(&self) -> Result<bool, StorageError> {
        let guard = self.state.lock().map_err(lock_error)?;
        Ok(guard.entries.is_empty())
    }

    fn snapshot(&self) -> Result<Vec<StoredEntry>, StorageError> {
        let guard = self.state.lock().map_err(lock_error)?;
        Ok(guard.entries.values().cloned().collect())
    }
}

fn lock_error<E>(_: E) -> StorageError {
    StorageError::new("storage lock poisoned")
}

fn build_upsert_frame(entry: &StoredEntry) -> Result<Vec<u8>, StorageError> {
    let payload = encode_stored_entry(entry);
    let mut frame = Vec::with_capacity(FRAME_HEADER_LEN + payload.len());
    frame.extend_from_slice(&FRAME_MAGIC);
    frame.push(FRAME_KIND_UPSERT);
    frame.extend_from_slice(&(payload.len() as u64).to_le_bytes());
    frame.extend_from_slice(&payload);
    Ok(frame)
}

fn build_delete_frame(id: EntryId) -> Result<Vec<u8>, StorageError> {
    let payload = id.0.to_le_bytes();
    let mut frame = Vec::with_capacity(FRAME_HEADER_LEN + payload.len());
    frame.extend_from_slice(&FRAME_MAGIC);
    frame.push(FRAME_KIND_DELETE);
    frame.extend_from_slice(&(payload.len() as u64).to_le_bytes());
    frame.extend_from_slice(&payload);
    Ok(frame)
}

fn encode_stored_entry(entry: &StoredEntry) -> Vec<u8> {
    let mut w = Writer::new();
    w.u64(entry.id.0);
    w.u64(entry.created_at_unix_ms);
    w.u64(entry.payload.len() as u64);
    w.raw(&entry.payload);
    w.finish()
}

fn decode_stored_entry(payload: &[u8]) -> Result<StoredEntry, CodecError> {
    let mut r = Reader::new(payload);
    let id = EntryId(r.u64()?);
    let created_at_unix_ms = r.u64()?;
    let len = usize::try_from(r.u64()?)
        .ok()
        .ok_or_else(|| CodecError::new("stored payload length overflows usize"))?;
    let payload = r.raw(len)?.to_vec();
    if !r.is_empty() {
        return Err(CodecError::new(format!(
            "trailing bytes in stored entry: {}",
            r.remaining()
        )));
    }
    Ok(StoredEntry {
        id,
        created_at_unix_ms,
        payload,
    })
}

/// 重放全部帧 ⇒ 重建内存态。
///
/// ⚠️ **失败关闭**：任何一帧损坏（截断 / 魔数错 / 载荷坏）都**整份文件拒绝加载**
///   ⇒ 不会「悄悄少读几条」。
fn replay_frames(bytes: &[u8]) -> Result<BTreeMap<EntryId, StoredEntry>, StorageError> {
    let mut entries = BTreeMap::new();
    let mut pos = 0usize;

    while pos < bytes.len() {
        if bytes.len() - pos < FRAME_HEADER_LEN {
            return Err(StorageError::new(format!(
                "truncated frame header at byte {pos}"
            )));
        }
        if bytes[pos..pos + 4] != FRAME_MAGIC {
            return Err(StorageError::new(format!("bad frame magic at byte {pos}")));
        }
        let kind = bytes[pos + 4];
        let mut r = Reader::new(&bytes[pos + 5..]);
        let len = usize::try_from(r.u64()?).map_err(|_| {
            StorageError::new(format!("frame length overflows usize at byte {pos}"))
        })?;
        let payload = r.raw(len)?.to_vec();

        match kind {
            FRAME_KIND_UPSERT => {
                let entry = decode_stored_entry(&payload)?;
                entries.insert(entry.id, entry);
            }
            FRAME_KIND_DELETE => {
                if payload.len() != 8 {
                    return Err(StorageError::new(format!(
                        "bad delete frame payload length {} at byte {pos}",
                        payload.len()
                    )));
                }
                let mut id_bytes = [0u8; 8];
                id_bytes.copy_from_slice(&payload);
                entries.remove(&EntryId(u64::from_le_bytes(id_bytes)));
            }
            other => {
                return Err(StorageError::new(format!(
                    "unknown frame kind {other} at byte {pos}"
                )));
            }
        }

        pos += FRAME_HEADER_LEN + len;
    }

    Ok(entries)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::Arc;
    use std::thread;

    fn temp_path(tag: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!(
            "cm3-storage-test-{}-{}-{:?}",
            tag,
            std::process::id(),
            std::thread::current().id()
        ));
        let _ = std::fs::remove_dir_all(&dir);
        dir.join("store.bin")
    }

    fn entry(id: u64, payload: &[u8]) -> StoredEntry {
        StoredEntry {
            id: EntryId(id),
            created_at_unix_ms: 1_700_000_000_000 + id,
            payload: payload.to_vec(),
        }
    }

    /// ⚠️ **1.2 的判据**：插入 / 查询 / 删除往返一致（两个后端都跑）。
    #[test]
    fn insert_get_delete_round_trip_on_both_backends() {
        let file_path = temp_path("roundtrip");

        let memory = MemoryStore::new();
        let file = FileStore::open(&file_path).unwrap();

        for backend in [&memory as &dyn StorageBackend, &file as &dyn StorageBackend] {
            assert_eq!(backend.len().unwrap(), 0);

            backend.insert(entry(1, b"payload-1")).unwrap();
            backend.insert(entry(2, b"payload-2")).unwrap();
            assert_eq!(backend.len().unwrap(), 2);

            let got = backend.get(&EntryId(1)).unwrap().expect("must be present");
            assert_eq!(got, entry(1, b"payload-1"));
            assert!(backend.get(&EntryId(99)).unwrap().is_none());

            // 覆盖同 id ⇒ 条数不变、内容更新
            backend.insert(entry(1, b"payload-1b")).unwrap();
            assert_eq!(backend.len().unwrap(), 2);
            assert_eq!(
                backend.get(&EntryId(1)).unwrap().unwrap(),
                entry(1, b"payload-1b")
            );

            assert!(backend.delete(&EntryId(1)).unwrap());
            assert!(
                !backend.delete(&EntryId(1)).unwrap(),
                "重复删除必须返回 false"
            );
            assert_eq!(backend.len().unwrap(), 1);
            assert!(backend.get(&EntryId(1)).unwrap().is_none());

            let snapshot = backend.snapshot().unwrap();
            assert_eq!(snapshot.len(), 1);
            assert_eq!(snapshot[0].id, EntryId(2));
        }

        let _ = std::fs::remove_dir_all(file_path.parent().unwrap());
    }

    /// ⚠️ **1.2 的判据**：**重启后不丢**（写临时文件 → 重新打开 → 仍能读到）。
    #[test]
    fn file_store_survives_reopen() {
        let path = temp_path("reopen");

        {
            let store = FileStore::open(&path).unwrap();
            store.insert(entry(7, b"persisted")).unwrap();
            store.insert(entry(8, b"persisted-2")).unwrap();
            store.insert(entry(9, b"to-be-deleted")).unwrap();
            assert!(store.delete(&EntryId(9)).unwrap());
        } // 掉盘（模拟退出）

        // 重新打开 ⇒ 前两条还在，第三条（已删除）不在
        let reopened = FileStore::open(&path).unwrap();
        assert_eq!(reopened.len().unwrap(), 2);
        assert_eq!(
            reopened.get(&EntryId(7)).unwrap().unwrap(),
            entry(7, b"persisted")
        );
        assert_eq!(
            reopened.get(&EntryId(8)).unwrap().unwrap(),
            entry(8, b"persisted-2")
        );
        assert!(reopened.get(&EntryId(9)).unwrap().is_none());

        let _ = std::fs::remove_dir_all(path.parent().unwrap());
    }

    /// 覆盖写也要跨重启保留**最新**值。
    #[test]
    fn file_store_keeps_latest_value_across_reopen() {
        let path = temp_path("reopen-overwrite");
        {
            let store = FileStore::open(&path).unwrap();
            store.insert(entry(1, b"old")).unwrap();
            store.insert(entry(1, b"new")).unwrap();
        }
        let reopened = FileStore::open(&path).unwrap();
        assert_eq!(reopened.len().unwrap(), 1);
        assert_eq!(
            reopened.get(&EntryId(1)).unwrap().unwrap(),
            entry(1, b"new")
        );
        let _ = std::fs::remove_dir_all(path.parent().unwrap());
    }

    /// ⚠️ **1.2 的判据**：**并发写不丢数据**（有锁 ⇒ 串行）。
    #[test]
    fn concurrent_writes_do_not_lose_data() {
        let path = temp_path("concurrent");
        let threads = 8usize;
        let per_thread = 64usize;

        // 内存后端
        let memory = Arc::new(MemoryStore::new());
        run_concurrent(memory.clone(), threads, per_thread);
        assert_eq!(memory.len().unwrap(), threads * per_thread);

        // 文件后端
        let file = Arc::new(FileStore::open(&path).unwrap());
        run_concurrent(file.clone(), threads, per_thread);
        assert_eq!(file.len().unwrap(), threads * per_thread);

        // 重开文件 ⇒ 全部还在（并发写**确实落盘了**，不是只在内存里）
        let reopened = FileStore::open(&path).unwrap();
        assert_eq!(reopened.len().unwrap(), threads * per_thread);

        let _ = std::fs::remove_dir_all(path.parent().unwrap());
    }

    fn run_concurrent(backend: Arc<dyn StorageBackend>, threads: usize, per_thread: usize) {
        let mut handles = Vec::new();
        for t in 0..threads {
            let backend = Arc::clone(&backend);
            handles.push(thread::spawn(move || {
                for i in 0..per_thread {
                    let id = (t * per_thread + i) as u64;
                    backend
                        .insert(entry(id, format!("payload-{id}").as_bytes()))
                        .unwrap();
                }
            }));
        }
        for h in handles {
            h.join().expect("writer thread must not panic");
        }
    }

    /// 并发写的**内容**也不能互相覆盖（不只是条数对）。
    #[test]
    fn concurrent_writes_keep_distinct_payloads() {
        let backend = Arc::new(MemoryStore::new());
        let threads = 8usize;
        let per_thread = 64usize;
        run_concurrent(backend.clone(), threads, per_thread);
        let snapshot = backend.snapshot().unwrap();
        assert_eq!(snapshot.len(), threads * per_thread);
        let mut ids: Vec<u64> = snapshot.iter().map(|e| e.id.0).collect();
        ids.sort_unstable();
        ids.dedup();
        assert_eq!(ids.len(), threads * per_thread, "id 不得重复");
        for e in &snapshot {
            let expected = format!("payload-{}", e.id.0);
            assert_eq!(e.payload, expected.as_bytes());
        }
    }

    /// 损坏的文件必须**整份拒绝加载**（失败关闭，不静默少读）。
    #[test]
    fn file_store_rejects_corrupted_file() {
        let path = temp_path("corrupt");
        {
            let store = FileStore::open(&path).unwrap();
            store.insert(entry(1, b"x")).unwrap();
        }
        let mut bytes = std::fs::read(&path).unwrap();
        bytes[0] = b'Z'; // 破坏魔数
        std::fs::write(&path, &bytes).unwrap();
        assert!(FileStore::open(&path).is_err());

        // 截断 ⇒ 也必须拒绝
        let mut bytes = std::fs::read(&path).unwrap();
        bytes.truncate(bytes.len() - 3);
        std::fs::write(&path, &bytes).unwrap();
        assert!(FileStore::open(&path).is_err());

        let _ = std::fs::remove_dir_all(path.parent().unwrap());
    }

    #[test]
    fn stored_entry_debug_never_leaks_payload() {
        let e = entry(1, b"secret-payload-bytes");
        let dbg = format!("{e:?}");
        assert!(!dbg.contains("secret"), "{dbg}");
        assert!(dbg.contains("payload_len: 20"), "{dbg}");
    }

    #[test]
    fn snapshot_is_ordered_by_id() {
        let backend = MemoryStore::new();
        backend.insert(entry(30, b"c")).unwrap();
        backend.insert(entry(10, b"a")).unwrap();
        backend.insert(entry(20, b"b")).unwrap();
        let ids: Vec<u64> = backend.snapshot().unwrap().iter().map(|e| e.id.0).collect();
        assert_eq!(ids, vec![10, 20, 30]);
    }
}
