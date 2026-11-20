//! 阶段 1 B 线第 1 步 · 子步 1.5 —— **端到端最小链路 harness**。
//!
//! ⚠️ **这是可执行程序，不是单元测试**（入口方案 §3 第 1 步的完成判据）：
//!   `capture → encrypt → store → search → 取回`，用 **10K 语料**跑一遍，
//!   产出**耗时 + 内存 + 产物大小 + 语料 hash**（机器可读 JSON）。
//!
//! ⚠️ **它就是「应用级基线」的采集器**（G0-6 的可测对象）：
//!   入口方案 §2 的「依赖倒置」—— G0-6 的应用级基线需要 core 已有 storage/search 链路
//!   ⇒ 这个 harness 就是那条链路的**第一个**可测对象。
//!
//! ⚠️ **零外部依赖**（与 core 同一条纪律）：JSON 解析、SHA-256、PNG 解码都自己写
//!   （`json.rs` / `sha256.rs` / `png.rs`）⇒ 依赖树里只有 `core` 与 `core-crypto`。
//!
//! ⚠️ **搜索 P95 预算有机器执行**（`budget.rs`）：超预算 ⇒ **stderr 说明超出多少**
//! ⇒ **非 0 退出**。默认值 = 总纲 §11 的 50 ms ⇒ **不默认可绕过**；
//! 显式改预算会在 JSON 里留痕（`search_p95_budget.budget_overridden`）。
//!
//! 用法：
//!
//! ```text
//! python3 Scripts/stage0-corpus.py generate --out <临时目录>
//! cargo run --release -p stage1-core-harness -- --corpus <临时目录>
//! ```

// ⚠️ **辅助 lint：只挡 `let _ =` 一种丢弃形态，且只在 `cargo clippy` 下求值**
//   （2026-11-17 第十四轮独立核验 H-1 实测 ⇒ 这里曾被写成「结构性保证」，是**错的**）：
//   · `clippy::let_underscore_must_use` 属 **pedantic** 组 ⇒ 默认**不启用**
//     ⇒ 这里显式 deny ⇒ `cargo clippy` 下能抓住 `let _ = expr;` 这一种写法。
//   · ⚠️ **它挡不住别的形态**：`std::mem::drop(expr)` / `expr.unwrap_or(0)`
//     实测在 `cargo clippy -D warnings` 下**照样编译通过**。
//   · ⚠️ **clippy lint 只在 `cargo clippy` 下求值** ⇒ `cargo build` / `cargo test`
//     / `cargo run` 下**完全惰性**（实测：`let _ =` 变体在 `cargo run` 里 exit 0）。
//   ⇒ 所以**真正**的保证**不靠这条 lint**，而靠**类型层面**的设计：
//     门函数 `plaintext_scan_gate` 返回 `usize`（**不是 `Result`**）
//     ⇒ **调用点根本没有可丢弃的错误** ⇒ 丢弃与否都无关紧要
//     （判定失败时门函数**直接终止进程**）。
//     另有 `--self-check-plaintext-gate` 自检模式 + CI 步骤机器验证这一点。
//   ⚠️ 这条 lint **只覆盖 harness 这一个 crate** —— `core` / `core-crypto` 不受约束。
#![deny(clippy::let_underscore_must_use)]

mod budget;
// ⚠️ **只存在于测试构建里** —— 这两个守卫是**测试**（折叠表的两个数据文件契约），
//   生产路径不碰它们 ⇒ `#[cfg(test)]` ⇒ 不会有「没被用到」的 dead_code 警告。
#[cfg(test)]
mod fold_guard;
mod json;
mod png;
mod sha256;

use std::path::{Path, PathBuf};
use std::time::Instant;

use core::ImageFingerprint;
use core::crypto::Cipher;
use core::domain::{Entry, EntryId, Representations, decode_entry, encode_entry};
use core::search::{MatchMode, SearchIndex};
use core::storage::{FileStore, StorageBackend, StoredEntry};
use core_crypto::AesGcmCipher;

use budget::{DEFAULT_MAX_SEARCH_P95_MS, SearchP95Sample};
use json::JsonValue;

/// 输出 JSON 的 schema 版本（**改结构就要改它** ⇒ 消费方能判别）。
///
/// ⚠️ `/2` ＝ 增加了 `search_p95_budget` 段（预算 / 是否被改过 / 违规列表）。
const SCHEMA: &str = "clipmemory3.stage1-core-harness/2";

/// 明文标记的**最少条数**（少于这个数 ⇒ 判据不成立 ⇒ 跑不了）。
///
/// ⚠️ 这是「判据自检」的一部分：标记必须是**从语料条目真实抽出来的**
///   （审计 H-3：把扫描目标换成一个不存在的串 ⇒ 真实泄漏完全不被发现）。
const MIN_PLAINTEXT_MARKERS: usize = 16;

fn main() {
    let args = match Args::parse(std::env::args().skip(1)) {
        Ok(a) => a,
        Err(e) => {
            eprintln!("❌ {e}");
            eprintln!();
            eprintln!(
                "用法：stage1-core-harness --corpus <语料目录> [--store <目录>] [--out <json 文件>]"
            );
            eprintln!(
                "                                       [--repeat <n>] [--queries <n>] [--keep-store]"
            );
            eprintln!(
                "                                       [--max-search-p95-ms <ms>]  （默认 {DEFAULT_MAX_SEARCH_P95_MS}）"
            );
            eprintln!("       [--self-check-plaintext-gate]  自检：门函数必须终止进程");
            eprintln!("       [--print-plaintext-markers]    打印本 harness 的明文标记（hex）");
            std::process::exit(2);
        }
    };

    // ⚠️ **明文扫描门函数的自检模式**（2026-11-17 第十四轮核验 H-1 的修法）：
    //   门函数现在「失败 ⇒ 直接终止进程」⇒ **调用点没有可丢弃的错误**
    //   ⇒ 「改回返回 Result」这种退化**必须**有人抓住 ⇒ 本模式：
    //     造一个**含明文**的存储副本 ⇒ 门函数**必须**终止进程（exit 1）
    //     ⇒ 若门函数只是「返回」⇒ 打印标记 + exit 0 ⇒ CI 那条自检会判红。
    if args.self_check_plaintext_gate {
        let marker = b"CM3_SELF_CHECK_PLAINTEXT_MARKER_0123456789abcdef".to_vec();
        let mut store = b"\x00\x01\x02ciphertext-only".to_vec();
        store.extend_from_slice(&marker);
        let markers = vec![marker];
        // ⚠️ 这里**必须**因门函数 exit(1) 而**到不了**下面这行
        let _hits = plaintext_scan_gate(&store, &markers);
        println!("❌ 明文扫描门函数没有终止进程 ⇒ 判定可被绕过（门函数应当直接 exit 1）");
        std::process::exit(0);
    }

    // ⚠️ **打印本 harness 自己的明文标记**（hex，每行一条）
    //   ⇒ CI 用它做「canary 必须落在 harness 标记之外」的跨层契约检查
    //   ⇒ 避免 CI 内联脚本**复述**一遍 harness 的派生规则（那会变成第二份真值）。
    if args.print_plaintext_markers {
        let entries = match load_entries(&args.corpus) {
            Ok(e) => e,
            Err(e) => {
                eprintln!("❌ {e}");
                std::process::exit(1);
            }
        };
        for marker in plaintext_markers(&entries) {
            let hex: String = marker.iter().map(|b| format!("{b:02x}")).collect();
            println!("{hex}");
        }
        std::process::exit(0);
    }

    match run(&args) {
        Ok(report) => {
            let json = report.to_json();
            if let Some(path) = &args.out {
                if let Err(e) = std::fs::write(path, json.as_bytes()) {
                    eprintln!("❌ 写不进 {path:?}：{e}");
                    std::process::exit(1);
                }
            }
            println!("{json}");
            // ⚠️ **预算判据在这里生效** —— 超预算 ⇒ stderr 说明超出多少 + 非 0 退出。
            //   （JSON 仍然输出 ⇒ 失败也有**可读的原始证据**。）
            let violations = report.budget_violations();
            if !violations.is_empty() {
                eprintln!(
                    "❌ 搜索 P95 超出预算（预算 {:.3} ms）：",
                    report.budget.budget_ms
                );
                for v in violations {
                    eprintln!("   · {v}");
                }
                eprintln!("⇒ 判据来自总纲 §11 的搜索 P95 预算；超预算即失败（退出码 1）。");
                std::process::exit(1);
            }
        }
        Err(e) => {
            eprintln!("❌ {e}");
            std::process::exit(1);
        }
    }
}

// ── 参数 ────────────────────────────────────────────────────────────────────

#[derive(Debug)]
struct Args {
    corpus: PathBuf,
    store: Option<PathBuf>,
    out: Option<PathBuf>,
    repeat: usize,
    queries: usize,
    keep_store: bool,
    /// 搜索 P95 预算（毫秒）—— **默认 = 总纲 §11 的 50 ms**。
    max_search_p95_ms: f64,
    /// 预算是否被**显式**传过（⇒ JSON 里留痕 ⇒ 报告里看得出有人改过预算）。
    max_search_p95_ms_explicit: bool,
    /// **自检模式**：造一个含明文的存储副本 ⇒ 门函数**必须终止进程**（exit 1）。
    ///   ⇒ 若门函数退化成「只返回错误」⇒ 打印标记 + exit 0 ⇒ CI 那条自检会判红。
    self_check_plaintext_gate: bool,
    /// **打印本 harness 自己的明文标记**（hex，每行一条）⇒ CI 用它做
    ///   「canary 必须落在 harness 标记之外」的**跨层契约**检查
    ///   ⇒ 避免 CI 内联脚本**复述**一遍 harness 的派生规则（那会变成第二份真值）。
    print_plaintext_markers: bool,
}

impl Args {
    fn parse(args: impl Iterator<Item = String>) -> Result<Self, String> {
        let mut corpus = None;
        let mut store = None;
        let mut out = None;
        let mut repeat = 1usize;
        let mut queries = 50usize;
        let mut keep_store = false;
        let mut max_search_p95_ms = DEFAULT_MAX_SEARCH_P95_MS;
        let mut max_search_p95_ms_explicit = false;
        let mut self_check_plaintext_gate = false;
        let mut print_plaintext_markers = false;

        let mut args = args.peekable();
        while let Some(arg) = args.next() {
            match arg.as_str() {
                "--corpus" => {
                    corpus = Some(PathBuf::from(args.next().ok_or("--corpus 缺参数")?));
                }
                "--store" => {
                    store = Some(PathBuf::from(args.next().ok_or("--store 缺参数")?));
                }
                "--out" => {
                    out = Some(PathBuf::from(args.next().ok_or("--out 缺参数")?));
                }
                "--repeat" => {
                    repeat = args
                        .next()
                        .ok_or("--repeat 缺参数")?
                        .parse()
                        .map_err(|_| "--repeat 必须是正整数")?;
                }
                "--queries" => {
                    queries = args
                        .next()
                        .ok_or("--queries 缺参数")?
                        .parse()
                        .map_err(|_| "--queries 必须是正整数")?;
                }
                "--max-search-p95-ms" => {
                    let raw = args.next().ok_or("--max-search-p95-ms 缺参数")?;
                    let value: f64 = raw
                        .parse()
                        .map_err(|_| format!("--max-search-p95-ms 必须是一个数字：{raw}"))?;
                    if !value.is_finite() || value < 0.0 {
                        return Err(format!("--max-search-p95-ms 必须是非负有限数：{raw}"));
                    }
                    max_search_p95_ms = value;
                    max_search_p95_ms_explicit = true;
                }
                "--keep-store" => keep_store = true,
                "--self-check-plaintext-gate" => self_check_plaintext_gate = true,
                "--print-plaintext-markers" => print_plaintext_markers = true,
                other => return Err(format!("未知参数 {other}")),
            }
        }

        // ⚠️ `--corpus` 只在**正常跑**时必填 —— `--self-check-plaintext-gate`
        //   自检模式**不需要语料**（它造的是合成存储）⇒ CI 那条自检步骤不必先备语料。
        let corpus = match corpus {
            Some(c) => c,
            None if self_check_plaintext_gate => PathBuf::new(),
            None => return Err("必须给 --corpus <语料目录>".to_string()),
        };
        if repeat == 0 || queries == 0 {
            return Err("--repeat / --queries 必须是正整数".to_string());
        }
        Ok(Self {
            corpus,
            store,
            out,
            repeat,
            queries,
            keep_store,
            max_search_p95_ms,
            max_search_p95_ms_explicit,
            self_check_plaintext_gate,
            print_plaintext_markers,
        })
    }
}

// ── 报告 ────────────────────────────────────────────────────────────────────

/// 一次 harness 运行的报告。
struct Report {
    /// **可复现的部分**（两次跑必须**逐字节相同**）。
    deterministic: Deterministic,
    /// **随机器/负载变化的部分**（时间、内存）⇒ 不参与「两次一致」的比较。
    timings: Vec<Timings>,
    environment: Environment,
    /// **搜索 P95 预算的判据结果**（预算 / 是否被改过 / 违规清单）。
    budget: BudgetInfo,
}

/// 预算判据的**可读摘要**（进 JSON ⇒ 报告里看得出有没有人改过预算）。
struct BudgetInfo {
    /// 预算（毫秒）。
    budget_ms: f64,
    /// 预算是否**被显式改过**（默认 `false` ⇒ 用的就是总纲 §11 的 50 ms）。
    budget_overridden: bool,
    /// 违规清单（每条 = 一行人话）。
    violations: Vec<String>,
}

impl Report {
    /// 预算违规（人话形式）。
    fn budget_violations(&self) -> &[String] {
        &self.budget.violations
    }
}

struct Deterministic {
    corpus_sha256: String,
    corpus_files_verified: usize,
    corpus_entries: usize,
    entries_inserted: usize,
    entries_read_back: usize,
    text_entries: usize,
    html_entries: usize,
    image_entries: usize,
    file_list_entries: usize,
    multi_representation_entries: usize,
    plaintext_bytes_total: usize,
    encrypted_store_bytes: u64,
    search_queries: usize,
    search_index_entries: usize,
    search_hit_counts_substring: Vec<usize>,
    search_hit_counts_prefix: Vec<usize>,
    plaintext_scan_markers: usize,
    plaintext_scan_hits: usize,
    readback_text_equal: usize,
    readback_image_equal: usize,
}

struct Timings {
    total_ms: f64,
    insert_10k_ms: f64,
    save_p50_ms: f64,
    save_p95_ms: f64,
    save_max_ms: f64,
    search_substring_p50_ms: f64,
    search_substring_p95_ms: f64,
    search_substring_max_ms: f64,
    search_prefix_p50_ms: f64,
    search_prefix_p95_ms: f64,
    search_prefix_max_ms: f64,
    index_build_ms: f64,
    readback_verify_ms: f64,
}

struct Environment {
    os: &'static str,
    arch: &'static str,
    profile: &'static str,
    repeat: usize,
    rss_kb_after_load: Option<u64>,
    cipher: &'static str,
}

impl Report {
    fn to_json(&self) -> String {
        let d = &self.deterministic;
        let mut s = String::new();
        s.push_str("{\n");
        s.push_str(&format!("  \"schema\": \"{SCHEMA}\",\n"));
        s.push_str("  \"deterministic\": {\n");
        s.push_str(&format!(
            "    \"corpus_sha256\": \"{}\",\n",
            d.corpus_sha256
        ));
        s.push_str(&format!(
            "    \"corpus_files_verified\": {},\n",
            d.corpus_files_verified
        ));
        s.push_str(&format!("    \"corpus_entries\": {},\n", d.corpus_entries));
        s.push_str(&format!(
            "    \"entries_inserted\": {},\n",
            d.entries_inserted
        ));
        s.push_str(&format!(
            "    \"entries_read_back\": {},\n",
            d.entries_read_back
        ));
        s.push_str(&format!(
            "    \"representations\": {{ \"text\": {}, \"html\": {}, \"image\": {}, \"file_list\": {} }},\n",
            d.text_entries, d.html_entries, d.image_entries, d.file_list_entries
        ));
        s.push_str(&format!(
            "    \"multi_representation_entries\": {},\n",
            d.multi_representation_entries
        ));
        s.push_str(&format!(
            "    \"plaintext_bytes_total\": {},\n",
            d.plaintext_bytes_total
        ));
        s.push_str(&format!(
            "    \"encrypted_store_bytes\": {},\n",
            d.encrypted_store_bytes
        ));
        s.push_str(&format!("    \"search_queries\": {},\n", d.search_queries));
        s.push_str(&format!(
            "    \"search_index_entries\": {},\n",
            d.search_index_entries
        ));
        s.push_str(&format!(
            "    \"search_hit_counts_substring\": [{}],\n",
            d.search_hit_counts_substring
                .iter()
                .map(|n| n.to_string())
                .collect::<Vec<_>>()
                .join(", ")
        ));
        s.push_str(&format!(
            "    \"search_hit_counts_prefix\": [{}],\n",
            d.search_hit_counts_prefix
                .iter()
                .map(|n| n.to_string())
                .collect::<Vec<_>>()
                .join(", ")
        ));
        s.push_str(&format!(
            "    \"plaintext_scan_markers\": {},\n",
            d.plaintext_scan_markers
        ));
        s.push_str(&format!(
            "    \"plaintext_scan_hits\": {},\n",
            d.plaintext_scan_hits
        ));
        s.push_str(&format!(
            "    \"readback_text_equal\": {},\n",
            d.readback_text_equal
        ));
        s.push_str(&format!(
            "    \"readback_image_equal\": {}\n",
            d.readback_image_equal
        ));
        s.push_str("  },\n");

        s.push_str("  \"timings\": {\n");
        s.push_str("    \"runs\": [\n");
        for (i, t) in self.timings.iter().enumerate() {
            let comma = if i + 1 == self.timings.len() { "" } else { "," };
            s.push_str(&format!(
                "      {{ \"total_ms\": {:.3}, \"insert_10k_ms\": {:.3}, \"save_p50_ms\": {:.3}, \
                 \"save_p95_ms\": {:.3}, \"save_max_ms\": {:.3}, \
                 \"search_substring_p50_ms\": {:.3}, \"search_substring_p95_ms\": {:.3}, \
                 \"search_substring_max_ms\": {:.3}, \"search_prefix_p50_ms\": {:.3}, \
                 \"search_prefix_p95_ms\": {:.3}, \"search_prefix_max_ms\": {:.3}, \
                 \"index_build_ms\": {:.3}, \"readback_verify_ms\": {:.3} }}{comma}\n",
                t.total_ms,
                t.insert_10k_ms,
                t.save_p50_ms,
                t.save_p95_ms,
                t.save_max_ms,
                t.search_substring_p50_ms,
                t.search_substring_p95_ms,
                t.search_substring_max_ms,
                t.search_prefix_p50_ms,
                t.search_prefix_p95_ms,
                t.search_prefix_max_ms,
                t.index_build_ms,
                t.readback_verify_ms
            ));
        }
        s.push_str("    ]\n");
        s.push_str("  },\n");

        // ⚠️ **预算判据的留痕** —— 报告里必须看得出「用的哪个预算」与「有没有被改过」。
        s.push_str("  \"search_p95_budget\": {\n");
        s.push_str(&format!(
            "    \"budget_ms\": {:.3},\n",
            self.budget.budget_ms
        ));
        s.push_str(&format!(
            "    \"budget_overridden\": {},\n",
            self.budget.budget_overridden
        ));
        s.push_str("    \"violations\": [");
        if self.budget.violations.is_empty() {
            s.push_str("]\n");
        } else {
            s.push('\n');
            for (i, v) in self.budget.violations.iter().enumerate() {
                let comma = if i + 1 == self.budget.violations.len() {
                    ""
                } else {
                    ","
                };
                s.push_str(&format!("      \"{v}\"{comma}\n"));
            }
            s.push_str("    ]\n");
        }
        s.push_str("  },\n");

        let e = &self.environment;
        s.push_str("  \"environment\": {\n");
        s.push_str(&format!("    \"os\": \"{}\",\n", e.os));
        s.push_str(&format!("    \"arch\": \"{}\",\n", e.arch));
        s.push_str(&format!("    \"profile\": \"{}\",\n", e.profile));
        s.push_str(&format!("    \"repeat\": {},\n", e.repeat));
        s.push_str(&format!(
            "    \"rss_kb_after_load\": {},\n",
            match e.rss_kb_after_load {
                Some(v) => v.to_string(),
                None => "null".to_string(),
            }
        ));
        s.push_str(&format!("    \"cipher\": \"{}\"\n", e.cipher));
        s.push_str("  }\n");
        s.push('}');
        s
    }
}

// ── 主流程 ──────────────────────────────────────────────────────────────────

fn run(args: &Args) -> Result<Report, String> {
    // ① 语料校验（机器可校验的 hash 契约）
    let corpus = verify_corpus(&args.corpus)?;

    // ② 读语料 → 条目
    let entries = load_entries(&args.corpus)?;

    // ③ 存储目录
    let store_dir = match &args.store {
        Some(p) => p.clone(),
        None => std::env::temp_dir().join(format!(
            "cm3-stage1-harness-{}-{}",
            std::process::id(),
            corpus.corpus_sha256
        )),
    };
    reset_store_or_die(std::fs::remove_dir_all(&store_dir), "清空存储目录");
    std::fs::create_dir_all(&store_dir)
        .map_err(|e| format!("建不了存储目录 {store_dir:?}：{e}"))?;
    let store_path = store_dir.join("store.bin");

    let key = AesGcmCipher::generate_key().map_err(|e| format!("生成密钥失败：{e}"))?;
    let cipher = AesGcmCipher::new(&key);

    let mut timings = Vec::new();
    let mut deterministic: Option<Deterministic> = None;

    for _ in 0..args.repeat {
        // 每次重跑都从**空的**存储开始（⇒ 数字之间可比）
        // ⚠️ **失败必须响亮**：重置不干净 ⇒ 数字不可比 + 落盘字节静默翻倍
        reset_store_or_die(std::fs::remove_file(&store_path), "清空存储文件");

        let (det, tim) = one_run(&entries, &store_path, &cipher, args.queries)?;
        deterministic = Some(det);
        timings.push(tim);
    }

    let mut deterministic = deterministic.expect("repeat >= 1 ⇒ 至少跑过一次");
    deterministic.corpus_sha256 = corpus.corpus_sha256.clone();
    deterministic.corpus_files_verified = corpus.files_verified;

    // ④ 明文扫描（对**落盘后的文件**逐字节找明文子串）
    let store_bytes = std::fs::read(&store_path).map_err(|e| format!("读不回存储文件：{e}"))?;
    let markers = plaintext_markers(&entries);
    // ⚠️ **判据自检（审计 H-3）**：标记必须是**从语料条目真实抽出来的**。
    //   标记为空 / 不足 16 条 ⇒ 判据本身不成立 ⇒ **必须失败**，
    //   不能「扫描 0 个标记 ⇒ 0 命中 ⇒ 通过」。
    if markers.len() < MIN_PLAINTEXT_MARKERS {
        return Err(format!(
            "明文标记只有 {} 条（< {MIN_PLAINTEXT_MARKERS}）⇒ 判据不成立（不能给「0 命中」这个结论）",
            markers.len()
        ));
    }
    // ⚠️ **判据自检（运行期）**：每个标记都必须**真的出现在语料的明文里**
    //   ⇒ 「扫的是一个不存在的串」这种退化在**运行期**就会被抓住
    //   （审计 H-3 的原始失效形态：换成一个不存在的串 ⇒ 真实泄漏完全不被发现）。
    let corpus_plaintext: Vec<u8> = entries
        .iter()
        .filter_map(|e| e.representations.text.as_ref())
        .flat_map(|t| t.as_bytes().to_vec())
        .collect();
    for marker in &markers {
        if !contains_bytes(&corpus_plaintext, marker) {
            return Err(
                "有明文标记在语料里不存在 ⇒ 判据失效（扫的是一个不存在的串 ⇒ 真实泄漏不会被发现）"
                    .to_string(),
            );
        }
    }
    // ⚠️ **明文扫描的唯一入口**（审计 H-1 / M-2 / 第十四轮 H-1）：
    //   「扫描 + 判定 + 活性探针」**整体**封在 `plaintext_scan_gate` 里，
    //   它返回 `usize`（**不是 `Result`**）⇒ **调用点没有可丢弃的错误**
    //   ⇒ 「调用了但丢弃结果」这种绕过在**类型层面**不可表达；
    //   判定失败 ⇒ **进程直接 exit 1** ⇒ 磁盘上躺着明文时**不可能** exit 0。
    //   ⇒ 而且 harness 自己也**不是**唯一的裁判：CI 另有一条**独立实现**
    //     （`Scripts/check-stage0-plaintext-scan.py`，Python）扫**全量**前缀
    //     ⇒ 两边同源自证才无效，独立路径才有效。
    let hits = plaintext_scan_gate(&store_bytes, &markers);
    deterministic.plaintext_scan_markers = markers.len();
    deterministic.plaintext_scan_hits = hits;

    // ⑤ **搜索 P95 预算判据**（每轮都判 ⇒ 任一轮超预算即失败）
    let mut violations: Vec<String> = Vec::new();
    for (index, t) in timings.iter().enumerate() {
        let sample = SearchP95Sample {
            substring_p95_ms: t.search_substring_p95_ms,
            prefix_p95_ms: t.search_prefix_p95_ms,
        };
        for violation in budget::check_search_p95(&sample, args.max_search_p95_ms) {
            violations.push(format!(
                "第 {} 轮 · {} P95 = {:.3} ms ⇒ 超出 {:.3} ms",
                index + 1,
                violation.metric,
                violation.actual_ms,
                violation.excess_ms()
            ));
        }
    }

    if !args.keep_store && args.store.is_none() {
        best_effort_cleanup(std::fs::remove_dir_all(&store_dir), "清理临时存储目录");
    }

    Ok(Report {
        deterministic,
        timings,
        environment: Environment {
            os: std::env::consts::OS,
            arch: std::env::consts::ARCH,
            profile: if cfg!(debug_assertions) {
                "debug"
            } else {
                "release"
            },
            repeat: args.repeat,
            rss_kb_after_load: read_rss_kb(),
            cipher: "AES-256-GCM (aes-gcm 0.11)",
        },
        budget: BudgetInfo {
            budget_ms: args.max_search_p95_ms,
            budget_overridden: args.max_search_p95_ms_explicit
                && args.max_search_p95_ms != DEFAULT_MAX_SEARCH_P95_MS,
            violations,
        },
    })
}

/// 一轮完整链路。
fn one_run(
    entries: &[Entry],
    store_path: &Path,
    cipher: &AesGcmCipher,
    query_count: usize,
) -> Result<(Deterministic, Timings), String> {
    let run_start = Instant::now();

    // ── capture → encrypt → store ──
    let store = FileStore::open(store_path).map_err(|e| format!("开不了存储：{e}"))?;
    let mut save_ms: Vec<f64> = Vec::with_capacity(entries.len());
    let insert_start = Instant::now();
    for entry in entries {
        let t0 = Instant::now();
        let plaintext = encode_entry(entry);
        let ciphertext = cipher
            .encrypt(&plaintext)
            .map_err(|e| format!("加密失败：{e}"))?;
        store
            .insert(StoredEntry {
                id: entry.id,
                created_at_unix_ms: entry.created_at_unix_ms,
                payload: ciphertext,
            })
            .map_err(|e| format!("写存储失败：{e}"))?;
        save_ms.push(t0.elapsed().as_secs_f64() * 1000.0);
    }
    let insert_10k_ms = insert_start.elapsed().as_secs_f64() * 1000.0;

    // ── 搜索索引（从**明文**建索引 —— 生产路径是「解密后建索引」，等价）──
    let index_start = Instant::now();
    let mut index = SearchIndex::new();
    for entry in entries {
        index.insert(entry);
    }
    let index_build_ms = index_start.elapsed().as_secs_f64() * 1000.0;

    // ── 搜索 ──
    let (substring_queries, prefix_queries) = build_queries(entries, query_count);
    let mut substring_ms: Vec<f64> = Vec::new();
    let mut prefix_ms: Vec<f64> = Vec::new();
    let mut hit_counts_substring: Vec<usize> = Vec::new();
    let mut hit_counts_prefix: Vec<usize> = Vec::new();
    for q in &substring_queries {
        let t0 = Instant::now();
        let hits = index.search(q, MatchMode::Substring);
        substring_ms.push(t0.elapsed().as_secs_f64() * 1000.0);
        hit_counts_substring.push(hits.len());
    }
    for q in &prefix_queries {
        let t0 = Instant::now();
        let hits = index.search(q, MatchMode::Prefix);
        prefix_ms.push(t0.elapsed().as_secs_f64() * 1000.0);
        hit_counts_prefix.push(hits.len());
    }

    // ── 取回（**重新打开**存储 ⇒ 验证「重启后不丢」）──
    let readback_start = Instant::now();
    let reopened = FileStore::open(store_path).map_err(|e| format!("重开存储失败：{e}"))?;
    let snapshot = reopened
        .snapshot()
        .map_err(|e| format!("读快照失败：{e}"))?;
    let mut readback_text_equal = 0usize;
    let mut readback_image_equal = 0usize;
    for original in entries {
        let stored = snapshot
            .iter()
            .find(|s| s.id == original.id)
            .ok_or_else(|| format!("取不回条目 {}", original.id))?;
        let plain = cipher
            .decrypt(&stored.payload)
            .map_err(|e| format!("解密失败：{e}"))?;
        let decoded = decode_entry(&plain).map_err(|e| format!("解码失败：{e}"))?;
        // 四种表示**各自**相等
        if decoded.representations.text != original.representations.text {
            return Err(format!("条目 {} 的纯文本往返不一致", original.id));
        }
        if decoded.representations.html != original.representations.html {
            return Err(format!("条目 {} 的 HTML 往返不一致", original.id));
        }
        if decoded.representations.file_list != original.representations.file_list {
            return Err(format!("条目 {} 的文件列表往返不一致", original.id));
        }
        if decoded.representations.image != original.representations.image {
            return Err(format!("条目 {} 的图片往返不一致", original.id));
        }
        if original.representations.text.is_some() {
            readback_text_equal += 1;
        }
        if original.representations.image.is_some() {
            readback_image_equal += 1;
        }
    }
    let readback_verify_ms = readback_start.elapsed().as_secs_f64() * 1000.0;

    let encrypted_store_bytes = std::fs::metadata(store_path).map(|m| m.len()).unwrap_or(0);
    let plaintext_bytes_total = entries.iter().map(encode_entry).map(|b| b.len()).sum();

    let text_entries = entries
        .iter()
        .filter(|e| e.representations.text.is_some())
        .count();
    let html_entries = entries
        .iter()
        .filter(|e| e.representations.html.is_some())
        .count();
    let image_entries = entries
        .iter()
        .filter(|e| e.representations.image.is_some())
        .count();
    let file_list_entries = entries
        .iter()
        .filter(|e| e.representations.file_list.is_some())
        .count();
    let multi_representation_entries = entries
        .iter()
        .filter(|e| e.representations.present_kinds().len() > 1)
        .count();

    let deterministic = Deterministic {
        corpus_sha256: String::new(), // 由调用方填
        corpus_files_verified: 0,
        corpus_entries: entries.len(),
        entries_inserted: entries.len(),
        entries_read_back: snapshot.len(),
        text_entries,
        html_entries,
        image_entries,
        file_list_entries,
        multi_representation_entries,
        plaintext_bytes_total,
        encrypted_store_bytes,
        search_queries: substring_queries.len(),
        // ⚠️ **索引里的条目数**（机器可读）⇒ 「10K 条下搜索」这句话有数字支撑，
        //   而不是散文断言。
        search_index_entries: index.len(),
        search_hit_counts_substring: hit_counts_substring,
        search_hit_counts_prefix: hit_counts_prefix,
        plaintext_scan_markers: 0,
        plaintext_scan_hits: 0,
        readback_text_equal,
        readback_image_equal,
    };

    let timings = Timings {
        total_ms: run_start.elapsed().as_secs_f64() * 1000.0,
        insert_10k_ms,
        save_p50_ms: percentile(&save_ms, 0.50),
        save_p95_ms: percentile(&save_ms, 0.95),
        save_max_ms: save_ms.iter().copied().fold(0.0, f64::max),
        search_substring_p50_ms: percentile(&substring_ms, 0.50),
        search_substring_p95_ms: percentile(&substring_ms, 0.95),
        search_substring_max_ms: substring_ms.iter().copied().fold(0.0, f64::max),
        search_prefix_p50_ms: percentile(&prefix_ms, 0.50),
        search_prefix_p95_ms: percentile(&prefix_ms, 0.95),
        search_prefix_max_ms: prefix_ms.iter().copied().fold(0.0, f64::max),
        index_build_ms,
        readback_verify_ms,
    };

    Ok((deterministic, timings))
}

// ── 语料校验 ────────────────────────────────────────────────────────────────

struct Corpus {
    corpus_sha256: String,
    files_verified: usize,
}

/// 按 `files.sha256` **逐文件**校验语料，并复算聚合计 `corpus_sha256`。
///
/// ⚠️ 这就是 `Scripts/stage0-corpus.py verify` 的**独立复算**
///   （生成器算一遍、harness 再算一遍 ⇒ 两边同源时仍能互查）。
fn verify_corpus(dir: &Path) -> Result<Corpus, String> {
    let files_sha = dir.join("files.sha256");
    let manifest_path = dir.join("manifest.json");
    let text = std::fs::read_to_string(&files_sha)
        .map_err(|e| format!("读不到 {}：{e}", files_sha.display()))?;

    let mut verified = 0usize;
    let mut blob = String::new();
    for line in text.lines() {
        if line.trim().is_empty() {
            continue;
        }
        let (digest, rel) = line
            .split_once("  ")
            .ok_or_else(|| format!("files.sha256 行格式不对：{line}"))?;
        let bytes =
            std::fs::read(dir.join(rel)).map_err(|e| format!("读不到语料文件 {rel}：{e}"))?;
        let actual = sha256::sha256_hex(&bytes);
        if actual != digest {
            return Err(format!(
                "语料文件 {rel} 的 hash 不符（{actual} != {digest}）"
            ));
        }
        blob.push_str(&format!("{digest}  {rel}\n"));
        verified += 1;
    }
    let corpus_sha256 = sha256::sha256_hex(blob.as_bytes());

    // 与 manifest 里的契约值对账（**两处独立算出同一个值**才算通过）
    let manifest_text = std::fs::read_to_string(&manifest_path)
        .map_err(|e| format!("读不到 {}：{e}", manifest_path.display()))?;
    let manifest =
        json::parse(&manifest_text).map_err(|e| format!("manifest 不是合法 JSON：{e}"))?;
    let declared = manifest
        .get("corpus_sha256")
        .and_then(JsonValue::as_str)
        .ok_or("manifest 里没有 corpus_sha256")?;
    if declared != corpus_sha256 {
        return Err(format!(
            "语料聚合 hash 与 manifest 不符：算出 {corpus_sha256}，manifest 写 {declared}"
        ));
    }

    Ok(Corpus {
        corpus_sha256,
        files_verified: verified,
    })
}

/// 读 `entries.jsonl` ⇒ 条目（**文本与图片两种原生表示**）。
fn load_entries(dir: &Path) -> Result<Vec<Entry>, String> {
    let path = dir.join("entries.jsonl");
    let text =
        std::fs::read_to_string(&path).map_err(|e| format!("读不到 {}：{e}", path.display()))?;

    let mut entries = Vec::new();
    for (lineno, line) in text.lines().enumerate() {
        if line.trim().is_empty() {
            continue;
        }
        let value = json::parse(line)
            .map_err(|e| format!("entries.jsonl 第 {} 行不是合法 JSON：{e}", lineno + 1))?;
        let id = value
            .get("id")
            .and_then(JsonValue::as_i64)
            .ok_or_else(|| format!("第 {} 行没有 id", lineno + 1))?;
        let created_at = value
            .get("created_at")
            .and_then(JsonValue::as_i64)
            .ok_or_else(|| format!("第 {} 行没有 created_at", lineno + 1))?;
        let kind = value
            .get("kind")
            .and_then(JsonValue::as_str)
            .ok_or_else(|| format!("第 {} 行没有 kind", lineno + 1))?;

        let mut representations = Representations::default();
        match kind {
            "text" => {
                let content = value
                    .get("text")
                    .and_then(JsonValue::as_str)
                    .ok_or_else(|| format!("第 {} 行没有 text", lineno + 1))?;
                representations.text = Some(content.to_string());
            }
            "image" => {
                let rel = value
                    .get("image")
                    .and_then(JsonValue::as_str)
                    .ok_or_else(|| format!("第 {} 行没有 image", lineno + 1))?;
                let bytes =
                    std::fs::read(dir.join(rel)).map_err(|e| format!("读不到图片 {rel}：{e}"))?;
                let image =
                    png::decode_png(&bytes).map_err(|e| format!("解码图片 {rel} 失败：{e}"))?;
                representations.image = Some(ImageFingerprint {
                    width: image.width,
                    height: image.height,
                    bytes: image.pixels,
                });
            }
            other => return Err(format!("第 {} 行是未知的 kind {other}", lineno + 1)),
        }

        let lang = value.get("lang").and_then(JsonValue::as_str);
        entries.push(Entry {
            id: EntryId(id as u64),
            created_at_unix_ms: created_at as u64,
            source_app: Some("stage1-core-harness".to_string()),
            pinned: false,
            tags: lang.map(|l| vec![l.to_string()]).unwrap_or_default(),
            representations,
        });
    }

    if entries.is_empty() {
        return Err("语料里一条条目都没有".to_string());
    }
    Ok(entries)
}

// ── 查询构造（**确定性**：只由语料内容决定）────────────────────────────────

fn build_queries(entries: &[Entry], count: usize) -> (Vec<String>, Vec<String>) {
    let mut substring = Vec::new();
    let mut prefix = Vec::new();
    for entry in entries {
        if substring.len() >= count {
            break;
        }
        let Some(text) = &entry.representations.text else {
            continue;
        };
        let Some(first_word) = text.split_whitespace().next() else {
            continue;
        };
        substring.push(first_word.to_string());
        if prefix.len() < count / 2 {
            let head: String = first_word.chars().take(3).collect();
            if !head.is_empty() {
                prefix.push(head);
            }
        }
    }
    // 固定的「不命中」查询 ⇒ 判据里也覆盖「查得到但为 0」这一情形
    substring.push("zzz-no-such-token-9f3a".to_string());
    prefix.push("zzz".to_string());
    (substring, prefix)
}

// ── 明文扫描 ────────────────────────────────────────────────────────────────

/// 取一批**确定性的**明文标记（用于扫落盘文件）。
///
/// ⚠️ **标记必须是从语料条目里真实抽出来的**（审计 H-3）：
///   这里的每一条都是**某条语料文本的前 40 个字节**
///   ⇒ 「加密路径有洞 ⇒ 明文落盘」时，这些字节**必然**能被扫到。
///   ⇒ 反过来：若有人把这里换成**硬编码常量**或**不存在的串**，
///   真实泄漏就**完全不被发现** ⇒ 因此有两条测试守着这条性质
///   （`plaintext_markers_are_derived_from_corpus_entries` 与
///   `plaintext_marker_scanner_detects_real_plaintext`），
///   运行期还有一条**硬断言**（标记 < `MIN_PLAINTEXT_MARKERS` 条 ⇒ 直接失败）。
fn plaintext_markers(entries: &[Entry]) -> Vec<Vec<u8>> {
    let mut markers = Vec::new();
    for entry in entries {
        // ⚠️ 这里原来写的是**裸字面量 `16`** ⇒ 同一文件里 `MIN_PLAINTEXT_MARKERS`
        //   与它构成**两份真值**（改一处忘另一处 ⇒ 标记数与断言阈值悄悄脱钩）。
        //   ⇒ 统一用常量：标记数**恰好** = `MIN_PLAINTEXT_MARKERS`
        //   （下面 `>=` 截断 ⇒ 上界；运行期 `< MIN` 硬断言 ⇒ 下界 ⇒ 两边夹住）。
        if markers.len() >= MIN_PLAINTEXT_MARKERS {
            break;
        }
        let Some(text) = &entry.representations.text else {
            continue;
        };
        let bytes = text.as_bytes();
        if bytes.len() < 40 {
            continue;
        }
        markers.push(bytes[..40].to_vec());
    }
    markers
}

/// 在 `haystack` 里找 `needle`（子串搜索）。
fn contains_bytes(haystack: &[u8], needle: &[u8]) -> bool {
    if needle.is_empty() || needle.len() > haystack.len() {
        return false;
    }
    haystack.windows(needle.len()).any(|w| w == needle)
}

/// 明文扫描的**计数**部分（**纯函数**，可单测）。
///
/// ⚠️ **为什么单独抽出来**（2026-11-17 第十一轮独立核验 H-1）：
///   审计发现「扫描**执行**这一层」没有任何**正向对照** ⇒
///   把 needle 换成不存在的串 / 把命中计数架空 / 把 `hits > 0` 的判定整段跳过
///   ⇒ **单测 0 红 + harness exit 0 + JSON 仍报 `hits=0`**
///   ⇒ 真实明文泄漏 + 判据被改坏 ⇒ **CI 全绿**。
///   ⇒ 现在扫描本身有单测（见 `tests::plaintext_scan_detects_plaintext_in_store`
///   与 `tests::plaintext_scan_reports_clean_store_as_clean`）。
fn scan_plaintext(store_bytes: &[u8], markers: &[Vec<u8>]) -> usize {
    markers
        .iter()
        .filter(|marker| contains_bytes(store_bytes, marker))
        .count()
}

/// 判定失败时的消息（生产与测试**共用同一个函数** ⇒ 不会分叉）。
fn plaintext_verdict_message(hits: usize) -> String {
    format!(
        "存储文件里搜到了 {hits} 处明文 ⇒ 本语料的明文落盘了\
         （⚠️ 本判据**只覆盖语料前缀**，**不是**「无明文落盘」的证明）"
    )
}

/// 「失败处理」的契约：**接收原因，且不返回**。
///
/// ⚠️ **为什么自己写 trait 而不是 `FnOnce(String) -> !`**：
///   `!` 写在 `Fn` trait 的**参数位置**（`FnOnce(String) -> !`）仍是**实验特性**
///   （`never_type` 未稳定）⇒ 实测在 **MSRV 1.85** 上编译失败（`error[E0658]`）
///   ⇒ 写成自己的 trait ⇒ 同样的类型性质，且**不依赖实验特性**。
///   ⚠️ 而 `-> !` 作为**方法返回类型**是稳定的（1.41 起）⇒ trait 方法可以这么写。
trait FailSink {
    /// 处理失败原因并**终止**（**不返回**）。
    fn fail(self, reason: String) -> !;
}

/// 生产用的失败 sink：打印原因 + **终止进程**。
struct ExitOnFailure;

impl FailSink for ExitOnFailure {
    fn fail(self, reason: String) -> ! {
        eprintln!("❌ 明文扫描判据失败：{reason}");
        std::process::exit(1);
    }
}

/// **判定 + 活性探针的唯一实现**（生产与测试共用同一段代码）。
///
/// ⚠️ **失败时不返回**，而是交给 `on_fail` 处理 ⇒
///   **本函数没有任何 `Result` 变体** ⇒ **生产二进制里不存在**一个
///   「可以被丢弃的错误」⇒ 「调用了但丢弃结果」这种绕过**结构上不可表达**。
///   ⚠️ 更强的性质：`on_fail` 必须实现 `FailSink`（其 `fail` 返回 `!`）
///   ⇒ **调用方写不出一个「不失败的 sink」** ⇒ 判定不可能被悄悄跳过。
///   ⚠️ 因此**不依赖任何 lint**（clippy lint 只在 `cargo clippy` 下求值，
///   且只覆盖 `let _ =` 一种形态 ⇒ 不能当结构性保证用）。
///
/// ⚠️ 判定层活性探针（原「对同一份探针 store，判定必须判失败」）
///   现在由**判定内联**保证：命中 ⇒ 立刻 `on_fail`（不返回）⇒
///   「计数能扫到、但判定不报错」这种半失效**在结构上不可表达**；
///   且它仍被单测 `plaintext_scan_gate_rejects_every_marker_shape` 与
///   **自检模式**（`--self-check-plaintext-gate`）**双重覆盖**。
fn gate_inner<S: FailSink>(store_bytes: &[u8], markers: &[Vec<u8>], on_fail: S) -> usize {
    let Some(first) = markers.first() else {
        on_fail.fail("明文标记为空 ⇒ 判据不成立（不能给「0 命中」这个结论）".to_string());
    };
    // ① 活性探针（计数层）：把一个标记**追加进 store 副本**，
    //    用**同一条**扫描路径扫一遍 ⇒ **必须命中**
    //    ⇒ 抓住「needle 换成不存在的串 / 命中计数架空 / 扫描函数被替换」。
    let mut probe = store_bytes.to_vec();
    probe.extend_from_slice(first);
    if scan_plaintext(&probe, markers) == 0 {
        on_fail.fail(
            "明文扫描判据自身失效（把标记追加进存储副本都扫不到 ⇒ 扫描器坏了，\
             不能给「0 命中」这个结论）"
                .to_string(),
        );
    }
    // ② 真实 store 的判定：命中 ⇒ **失败**（`on_fail` 不返回）
    let hits = scan_plaintext(store_bytes, markers);
    if hits > 0 {
        on_fail.fail(plaintext_verdict_message(hits));
    }
    hits
}

/// **明文扫描的唯一入口**（生产代码只能用这个）⇒ 判定失败**直接终止进程**。
///
/// ⚠️ **返回 `usize`（不是 `Result`）⇒ 调用点根本没有可丢弃的错误**
///   ⇒ 「调用了但丢弃结果」这种绕过**在类型层面不可表达**；
///   判定失败时**进程直接 exit 1** ⇒ 在**本判据覆盖的语料前缀范围内**，
///   磁盘上躺着明文时**不可能** exit 0。
///
/// ⚠️ 「判定被改坏 / 门函数被改回返回」这类退化由
///   `--self-check-plaintext-gate` 自检模式 + CI 步骤
///   （`stage1-harness-budget` job）**机器抓住**。
fn plaintext_scan_gate(store_bytes: &[u8], markers: &[Vec<u8>]) -> usize {
    gate_inner(store_bytes, markers, ExitOnFailure)
}

/// **仅测试构建**：把 `gate_inner` 的失败 sink 换成「记录原因」⇒ 于是这里才有 `Result`。
///
/// ⚠️ **带 `#[cfg(test)]`** ⇒ **生产二进制里根本不存在这个函数**
///   ⇒ 「生产代码调它并丢弃 `Result`」这种绕过**在编译期就不存在**。
///   （这是第十五轮独立核验 F-1 抓到的残余洞：上一版把它留在生产构建里，
///   实测「生产调用点改调它并丢弃结果」⇒ 整条门被跳过 ⇒ exit 0 + 明文在盘。）
#[cfg(test)]
fn plaintext_scan_gate_check(store_bytes: &[u8], markers: &[Vec<u8>]) -> Result<usize, String> {
    let reason = std::sync::Mutex::new(None::<String>);
    let sink = PanicOnFailure { slot: &reason };
    let outcome = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        gate_inner(store_bytes, markers, sink)
    }));
    match outcome {
        Ok(hits) => Ok(hits),
        Err(_) => {
            let taken = reason.lock().expect("锁中毒").take();
            Err(taken.unwrap_or_else(|| "门函数失败（测试 sink 未记录原因）".to_string()))
        }
    }
}

/// **仅测试构建**的失败 sink：记录原因后 `panic!`（由 `catch_unwind` 接住）。
#[cfg(test)]
struct PanicOnFailure<'a> {
    slot: &'a std::sync::Mutex<Option<String>>,
}

#[cfg(test)]
impl FailSink for PanicOnFailure<'_> {
    fn fail(self, reason: String) -> ! {
        *self.slot.lock().expect("锁中毒") = Some(reason);
        panic!("门函数失败（测试 sink）");
    }
}

/// **必须成功**的清理（存储重置）⇒ 失败 ⇒ **响亮失败**（退出码 1）。
///
/// ⚠️ **为什么不能静默吞**：存储重置失败 ⇒ 本轮数字**与上一轮不可比**
///   ⇒ §3.2「每次重跑都从**空的**存储开始 ⇒ 数字之间可比」这条结论**当场失效**；
///   而且落盘字节数会**静默翻倍**（实测：删不掉时 34 306 312 → 68 612 624）
///   ⇒ 证据产物会说谎 ⇒ 必须失败，不能只 log。
fn reset_store_or_die(result: std::io::Result<()>, what: &str) {
    match result {
        Ok(()) => {}
        // 「本来就没有」= 已经是空的 ⇒ 等于重置成功
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
        Err(e) => {
            eprintln!("❌ {what} 失败：{e}");
            eprintln!("   ⇒ 存储没能重置 ⇒ 本轮数字与上一轮**不可比**（判据失效）");
            std::process::exit(1);
        }
    }
}

/// 收尾清理（**尽力**）⇒ 失败**记到 stderr**（不影响已完成的判据）。
///
/// ⚠️ 这里的失败**只**意味着临时目录留下 ⇒ 已产出的 JSON 仍然有效 ⇒ 只记日志。
fn best_effort_cleanup(result: std::io::Result<()>, what: &str) {
    if let Err(e) = result {
        eprintln!("⚠️ {what} 失败（不影响已完成的判据）：{e}");
    }
}

// ── 工具 ────────────────────────────────────────────────────────────────────

/// 百分位（**最近秩**法）。
fn percentile(samples: &[f64], p: f64) -> f64 {
    if samples.is_empty() {
        return 0.0;
    }
    let mut sorted = samples.to_vec();
    sorted.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let rank = ((p * sorted.len() as f64).ceil() as usize).clamp(1, sorted.len());
    sorted[rank - 1]
}

/// 读本进程当前的 RSS（KB）。
///
/// ⚠️ **用 `/bin/ps` 而不是 `getrusage`** —— 后者要 `unsafe`，
///   而总纲 §4.2 规则 6 的目标是 `unsafe` 为 0。
/// ⚠️ 读不到就返回 `None`（**不猜**）。
fn read_rss_kb() -> Option<u64> {
    let output = std::process::Command::new("/bin/ps")
        .args(["-o", "rss=", "-p", &std::process::id().to_string()])
        .output()
        .ok()?;
    let text = String::from_utf8(output.stdout).ok()?;
    text.trim().parse::<u64>().ok()
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 造一批**确定性的**条目（纯文本 ≥ 40 字节）⇒ 用来测「明文标记从语料里抽」。
    ///
    /// ⚠️ **为什么用合成条目而不是真语料**：真语料**不入库**
    ///   （`fixtures/perf-10k/` 只存 hash 契约）⇒ CI 里拿不到
    ///   ⇒ 用合成条目测**同一条代码路径**（`plaintext_markers` 本身）。
    fn synthetic_entries(count: usize) -> Vec<Entry> {
        (0..count)
            .map(|i| Entry {
                id: EntryId(i as u64),
                created_at_unix_ms: 0,
                source_app: None,
                pinned: false,
                tags: Vec::new(),
                representations: Representations {
                    text: Some(format!(
                        "clipmemory3-stage1-synthetic-marker-{i:04}-{}",
                        "x".repeat(48)
                    )),
                    ..Default::default()
                },
            })
            .collect()
    }

    #[test]
    fn plaintext_markers_are_derived_from_corpus_entries() {
        // ⚠️ **审计 H-3**：把扫描目标换成一个**不存在的串**
        //   ⇒ 真实注入的明文泄漏**完全不被发现**（harness 仍 exit 0）。
        //   ⇒ 判据：标记**非空**、**≥ 16 条**，且**每一条都真的出现在语料条目里**。
        let entries = synthetic_entries(20);
        let markers = plaintext_markers(&entries);
        assert!(!markers.is_empty(), "明文标记不能是空的 ⇒ 判据空转");
        assert!(
            markers.len() >= MIN_PLAINTEXT_MARKERS,
            "明文标记只有 {} 条（< {MIN_PLAINTEXT_MARKERS}）⇒ 判据不成立",
            markers.len()
        );
        for marker in &markers {
            let found = entries.iter().any(|e| {
                e.representations
                    .text
                    .as_ref()
                    .is_some_and(|t| contains_bytes(t.as_bytes(), marker))
            });
            assert!(
                found,
                "明文标记必须真的出现在语料条目里（否则扫的是一个不存在的串 ⇒ 判据失效）"
            );
        }
    }

    #[test]
    fn plaintext_marker_scanner_detects_real_plaintext() {
        // ⚠️ **判据自检**：扫描器**必须能**在明文里找到标记
        //   ⇒ 「扫描器坏了」或「标记是假的」这类退化会被当场抓住。
        let entries = synthetic_entries(20);
        let markers = plaintext_markers(&entries);
        assert!(!markers.is_empty(), "明文标记不能是空的 ⇒ 判据空转");
        assert!(
            markers.len() >= MIN_PLAINTEXT_MARKERS,
            "明文标记只有 {} 条（< {MIN_PLAINTEXT_MARKERS}）⇒ 判据不成立",
            markers.len()
        );
        let plaintext: Vec<u8> = entries
            .iter()
            .filter_map(|e| e.representations.text.as_ref())
            .flat_map(|t| t.as_bytes().to_vec())
            .collect();
        for marker in &markers {
            assert!(
                contains_bytes(&plaintext, marker),
                "扫描器必须在明文里找到标记（判据自检失败）"
            );
        }
        // 反向对照：语料里**不存在**的串必须找不到 ⇒ 判据有区分力（不是恒真）。
        assert!(!contains_bytes(&plaintext, b"zzz-not-in-corpus-9f3a"));
    }

    // ── 扫描**执行层**的正对照（2026-11-17 第十一轮独立核验 H-1）────────────
    // ⚠️ **为什么补这一组**：前面的测试守的是「**标记派生**」；
    //   审计发现「扫描执行」这一层没有正对照 ⇒ 把 needle 换成不存在的串 /
    //   把命中计数架空 / 把「扫到了 ⇒ 失败」整段跳过 ⇒ **全部静默通过**。
    //   ⇒ 这一组直接对**落盘字节**做正/反对照。

    #[test]
    fn plaintext_scan_detects_plaintext_in_store() {
        // 正对照：store 里**确实有**明文 ⇒ 必须扫到，且判据必须**判失败**。
        let entries = synthetic_entries(20);
        let markers = plaintext_markers(&entries);
        assert!(!markers.is_empty(), "明文标记不能是空的 ⇒ 判据空转");

        let mut store: Vec<u8> = b"\x00\x01\x02binary-store-bytes".to_vec();
        store.extend_from_slice(&markers[0]);

        assert_eq!(
            scan_plaintext(&store, &markers),
            1,
            "store 里明明有明文，扫描却没扫到 ⇒ 扫描执行层失效"
        );
        assert!(
            plaintext_scan_gate_check(&store, &markers).is_err(),
            "store 里有明文，判据却判「通过」⇒ 「扫到了 ⇒ 失败」这条判定失效"
        );
    }

    #[test]
    fn plaintext_scan_reports_clean_store_as_clean() {
        // 反对照：干净的 store（**只有标记的碎片、没有完整标记**）⇒ 必须判「干净」。
        let entries = synthetic_entries(20);
        let markers = plaintext_markers(&entries);
        let store: Vec<u8> = b"\x00\x01\x02ciphertext-only-bytes-here".to_vec();
        assert_eq!(
            scan_plaintext(&store, &markers),
            0,
            "干净 store 不该扫到明文"
        );
        assert_eq!(
            plaintext_scan_gate_check(&store, &markers).expect("干净 store 必须判通过"),
            0
        );
    }

    #[test]
    fn plaintext_scan_gate_rejects_every_marker_shape() {
        // 判据必须对**每个**标记都有区分力 ⇒ 逐个标记单独放进 store 都必须被扫到**并判失败**。
        // ⚠️ 这里**真的调用门函数**（审计 S-2：名字说门函数，代码里就必须真的走门函数
        //   ⇒ 判定层被绕过时它不会红 ⇒ 名字与断言必须一致）。
        let entries = synthetic_entries(20);
        let markers = plaintext_markers(&entries);
        for (i, marker) in markers.iter().enumerate() {
            let mut store = b"\x00binary".to_vec();
            store.extend_from_slice(marker);
            assert_eq!(
                scan_plaintext(&store, &markers),
                1,
                "第 {i} 个标记单独落盘却没被扫到 ⇒ 扫描对某些标记失效"
            );
            assert!(
                plaintext_scan_gate_check(&store, &markers).is_err(),
                "第 {i} 个标记单独落盘却没被判失败 ⇒ 判定层失效"
            );
            assert!(
                plaintext_scan_gate_check(&store, &markers).is_err(),
                "第 {i} 个标记单独落盘却没被门函数判失败 ⇒ 门函数没守住判定层"
            );
        }
    }

    #[test]
    fn plaintext_scan_gate_catches_leaks_and_passes_clean_stores() {
        // 门函数（唯一入口）的**端到端**行为：
        // · store 里有明文 ⇒ Err
        // · store 干净 ⇒ Ok(0)
        // · 门函数自己被架空（判定层失效）⇒ 也必须被抓到（活性探针的判定层分支）
        let entries = synthetic_entries(20);
        let markers = plaintext_markers(&entries);

        let mut leaky = b"\x00binary".to_vec();
        leaky.extend_from_slice(&markers[0]);
        assert!(
            plaintext_scan_gate_check(&leaky, &markers).is_err(),
            "store 里有明文，门函数必须判失败"
        );

        let clean: Vec<u8> = b"\x00\x01\x02ciphertext-only".to_vec();
        assert_eq!(
            plaintext_scan_gate_check(&clean, &markers).expect("干净 store 必须通过"),
            0
        );

        // 空标记 ⇒ 判据不成立 ⇒ 直接失败（不能给「0 命中」这个结论）
        assert!(
            plaintext_scan_gate_check(&clean, &[]).is_err(),
            "空标记时门函数必须失败（判据不成立）"
        );
    }

    #[test]
    fn percentile_uses_nearest_rank() {
        let samples: Vec<f64> = (1..=100).map(|i| i as f64).collect();
        assert_eq!(percentile(&samples, 0.50), 50.0);
        assert_eq!(percentile(&samples, 0.95), 95.0);
        assert_eq!(percentile(&samples, 1.0), 100.0);
        assert_eq!(percentile(&[], 0.95), 0.0);
    }

    #[test]
    fn contains_bytes_finds_substrings() {
        assert!(contains_bytes(b"hello world", b"lo wo"));
        assert!(!contains_bytes(b"hello world", b"xyz"));
        assert!(!contains_bytes(b"short", b"much longer needle"));
        assert!(!contains_bytes(b"anything", b""));
    }

    #[test]
    fn args_parse_requires_corpus() {
        let err = Args::parse(std::iter::empty()).unwrap_err();
        assert!(err.contains("--corpus"), "{err}");
        let ok = Args::parse(["--corpus".to_string(), "/tmp/x".to_string()].into_iter()).unwrap();
        assert_eq!(ok.corpus, PathBuf::from("/tmp/x"));
        assert_eq!(ok.repeat, 1);
    }

    #[test]
    fn args_reject_unknown_and_zero() {
        assert!(Args::parse(["--nope".to_string()].into_iter()).is_err());
        assert!(
            Args::parse(
                [
                    "--corpus".to_string(),
                    "/tmp/x".to_string(),
                    "--repeat".to_string(),
                    "0".to_string()
                ]
                .into_iter()
            )
            .is_err()
        );
    }

    #[test]
    fn args_parse_search_p95_budget_defaults_and_overrides() {
        // ⚠️ **默认 = 总纲 §11 的 50 ms** ⇒ 不默认可绕过。
        let ok = Args::parse(["--corpus".to_string(), "/tmp/x".to_string()].into_iter()).unwrap();
        assert_eq!(ok.max_search_p95_ms, DEFAULT_MAX_SEARCH_P95_MS);
        assert_eq!(ok.max_search_p95_ms, 50.0);
        assert!(!ok.max_search_p95_ms_explicit);

        // 显式改预算 ⇒ 留痕（JSON 里的 `budget_overridden`）。
        let ok = Args::parse(
            [
                "--corpus".to_string(),
                "/tmp/x".to_string(),
                "--max-search-p95-ms".to_string(),
                "120".to_string(),
            ]
            .into_iter(),
        )
        .unwrap();
        assert_eq!(ok.max_search_p95_ms, 120.0);
        assert!(ok.max_search_p95_ms_explicit);

        // 非法值 ⇒ 拒绝（负数 / 非数字）。
        for bad in ["-1", "abc"] {
            assert!(
                Args::parse(
                    [
                        "--corpus".to_string(),
                        "/tmp/x".to_string(),
                        "--max-search-p95-ms".to_string(),
                        bad.to_string(),
                    ]
                    .into_iter()
                )
                .is_err(),
                "必须拒绝 {bad}"
            );
        }
    }
}
