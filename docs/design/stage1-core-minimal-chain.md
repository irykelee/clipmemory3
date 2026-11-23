# 阶段 1 B 线第 1 步 —— core 最小可运行链路（原型级）

> **本文件回答的问题**：阶段 1 B 线第 1 步（入口方案 §3）做到哪一步了？
> 哪些判据**实测通过**、哪些**没做**、数字是多少、怎么复现？
>
> ⚠️ **口径纪律**（AGENTS.md §6）：
> 1. **「退出码 0」≠「通过」** —— 每条判据都写清它**限定到哪条路径**。
> 2. **手写数字当契约必然腐烂** —— 本文件里的数字**不是**契约；
>    契约是**机器可校验的东西**：**语料 hash**（`fixtures/perf-10k/manifest.json`）、
>    **harness 的 JSON 输出**（脚本产出，不是抄进本文）、
>    **折叠表的整表 sha256**（`fixtures/fold-table.sha256`）与
>    **黄金向量数据文件**（`fixtures/fold-golden-vectors.json`）。
>    本文只引用它们，**不复制它们的真值当人读副本**。
>    ⇒ **例外**：§2.2 那三个「全量码位比对」的数字**一次性实测、不可复现**
>    ⇒ 已**明确标注为「不是契约」**（不是漏标）。
> 3. **规范文档的主张 ≠ 实现** —— 引用总纲 / 入口方案的条款前，
>    已在代码里反证；**没写「已支持 X」除非有对应测试**。

---

## 0. 摘要（一段话）

core 的**最小可运行链路**已跑通：`core::domain`（四种原生表示分列存储 + 手写序列化）
→ `core::crypto`（**接口先行**，core 零依赖）→ `core-crypto`（AES-256-GCM 实现）
→ `core::storage`（内存 + 临时文件，同一个 trait，写操作串行化）
→ `core::search`（规范化 + 前缀 / 子串搜索）→ `tools/stage1-core-harness`（**可执行程序**，
10K 语料跑一遍并产出机器可读 JSON）。

**规范化规则不是「按规范猜的」**：3.0 的折叠表由 **2.x 的实测行为**逐码位导出
（本批**一次性实测**（2026-11-17）报「1,112,064 个码位里 0 处实质差异」——
⚠️ **该导出脚本未入库 ⇒ 这个结论不可独立复现、不是契约**，见 §2.2）。
⇒ **可复现的那部分是**：折叠表本身被**整表 sha256 钉死**
（`fixtures/fold-table.sha256`），ICU 特例另有 **38 条 2.x 实测黄金向量**
钉在 `fixtures/fold-golden-vectors.json` ⇒ 「表当前是什么」与
「这 38 个特例与 2.x 一致」都是**机器可校验**的（§2.2 / §2.3）。

⚠️ **本批没做**：与 2.x 黄金密文的**跨语言解密**（总纲 §7 的 **G1-4**）—— 见 §5 第 1 项 / §7。

---

## 1. 做了什么（逐子步）

### 1.1 `core::domain` —— 条目模型

| 项 | 内容 |
|---|---|
| 文件 | `core/src/domain.rs`、`core/src/codec.rs` |
| 条目模型 | `Entry` = `id` + `created_at_unix_ms` + `source_app` + `pinned` + `tags` + `Representations` |
| 四种表示 | `Representations { text, html, image, file_list }` —— **四个独立字段**，各自 `Option` |
| 序列化 | **手写**（core 零依赖 ⇒ 不能引 serde）：`encode_entry` / `decode_entry`，小端、字段顺序固定 |

⚠️ **「分列」的含义**：四种表示**互不派生**。改 HTML 不会动纯文本；
一条条目**可以同时**携带四种（从网页复制富文本 ⇒ 纯文本 + HTML 并存，
见 `docs/design/stage0-raw-representation-matrix.md` §2）。

⚠️ **图片表示复用了 core 已有的 `ImageFingerprint`**（RGBA8 像素 + 只报元数据的 `Debug`）
⇒ 没有引入「长得一样的第二个类型」⇒ 符合「core 是唯一事实源」。
**命名债**：类型名里的 "Fingerprint" 与「承载完整像素」不符，阶段 2 统一（本批**未改**
`core/src/lib.rs` 已有类型的语义）。

⚠️ **隐私**：承载内容的类型**一律手写 `Debug`**（只报长度 / 计数）——
沿用 `core/src/lib.rs` 里 `ImageFingerprint` / `RestoreSemanticsInputs` 的既有做法与理由。

**判据 ↔ 测试函数**（`core/src/domain.rs` 的 `mod tests`）：

| 判据 | 测试函数 |
|---|---|
| 四种表示**各自独立**往返 | `four_representations_round_trip_independently` |
| 改一种表示**不影响**另外三种 | `representations_do_not_derive_from_each_other` |
| 缺席的表示往返后仍缺席 | `absent_representations_stay_absent_after_round_trip` |
| 四种表示的固定顺序 | `present_kinds_lists_all_four_in_fixed_order` |
| `Debug` 不泄露明文 | `entry_debug_never_leaks_content` |
| 编码确定性 | `encoding_is_deterministic` |
| 损坏 / 截断 / 多余字节**失败关闭** | `decode_fails_closed_on_truncation_and_corruption` |
| 错误消息不含内容 | `error_messages_contain_no_content` |

### 1.2 `core::storage` —— 最小存储

| 项 | 内容 |
|---|---|
| 文件 | `core/src/storage.rs` |
| trait | `StorageBackend`（`insert` / `get` / `delete` / `len` / `is_empty` / `snapshot`） |
| 内存后端 | `MemoryStore`（`Mutex<BTreeMap<…>>`） |
| 文件后端 | `FileStore`（**日志追加**结构：每次修改追加一帧，打开时重放重建内存态） |
| 载荷 | `StoredEntry.payload` = **密文**（只有 `id` 与时间戳是明文） |

⚠️ **总纲 §4.2 规则 3「单写者串行命令流」**：两个后端都用**一把 `Mutex`** 把
「改内存态」与「落盘」放在**同一个临界区** ⇒ 写操作天然串行。
`FileStore` 先写盘再改内存 ⇒ 写盘失败时内存态不动（不会「以为存上了其实没存」）。

⚠️ **刻意不是生产存储**：**没有** schema 版本、**没有**迁移、**没有**备份、
**没有**压实（被覆盖 / 已删除的旧帧仍留在文件里）—— 这些属阶段 2。

**判据 ↔ 测试函数**（`core/src/storage.rs` 的 `mod tests`）：

| 判据 | 测试函数 |
|---|---|
| 插入 / 查询 / 删除往返一致（**两个后端都跑**） | `insert_get_delete_round_trip_on_both_backends` |
| **重启后不丢**（写文件 → 重新打开 → 仍能读到） | `file_store_survives_reopen` |
| 覆盖写跨重启保留**最新**值 | `file_store_keeps_latest_value_across_reopen` |
| **并发写不丢数据**（8 线程 × 64 条） | `concurrent_writes_do_not_lose_data` |
| 并发写的**内容**不互相覆盖 | `concurrent_writes_keep_distinct_payloads` |
| 损坏的文件**整份拒绝加载**（失败关闭） | `file_store_rejects_corrupted_file` |
| `Debug` 不泄露载荷 | `stored_entry_debug_never_leaks_payload` |
| 快照按 id 有序 | `snapshot_is_ordered_by_id` |

### 1.3 `core::search` —— 规范化 + 搜索

| 项 | 内容 |
|---|---|
| 文件 | `core/src/search.rs`、`core/src/search/fold_table.rs` |
| 规范化 | `normalize`（F1 → F2 → F3，顺序固定） |
| 分词 | `tokenize` |
| 搜索 | `SearchIndex::search(query, MatchMode::{Prefix, Substring})` |
| 命中信息 | `SearchHit { id, matched: Vec<ContentKind> }` —— **说出命中了哪一种表示** |

⚠️ **「子串搜索」= 2.x 的 token-AND 语义**（每个查询 token 都以子串形式出现），
**不是**「整串连续子串」。理由与出处见 §2.1。

### 1.4 `core::crypto` + `core-crypto` —— 加密（接口先行）

| 项 | 内容 |
|---|---|
| `core/src/crypto.rs` | **只有** `trait Cipher { encrypt, decrypt, generate_nonce, nonce_len }` + `CryptoError` ⇒ **core 仍零依赖** |
| `core-crypto/src/lib.rs` | `AesGcmCipher`（AES-256-GCM），`Debug` 手写（**不输出密钥**） |
| 密文格式 | `nonce(12) ‖ ciphertext ‖ tag(16)` —— 自足，解密只需「密文 + 密钥」 |

**判据 ↔ 测试函数**：

| 判据 | 测试函数（`core-crypto/src/lib.rs`） |
|---|---|
| 加密 → 解密往返 | `round_trip_recovers_plaintext` |
| 密文里**搜不到明文** | `ciphertext_has_no_plaintext_bytes` |
| 每次 nonce **不同** | `nonce_is_unique_per_encryption` |
| 错误密钥**失败关闭** | `wrong_key_fails_closed` |
| 篡改**失败关闭** | `tampered_ciphertext_fails_closed` |
| 截断**失败关闭** | `truncated_ciphertext_fails_closed` |
| `Debug` 不泄露密钥 | `debug_never_leaks_key` |
| 空明文往返 | `empty_plaintext_round_trips` |

⚠️ **「临时文件里搜不到明文」的端到端判据**在 harness 里（§1.5 的
`plaintext_scan_hits`）：harness 对**落盘后的存储文件**逐字节扫 harness 自带的 16 条明文标记 ⇒ **0 命中**。

⚠️⚠️⚠️ **本节所有「明文」判据的覆盖域**（2026-11-17 第十三轮独立核验 N-4 / F-3 实测）：
本节说「搜不到明文」，指的是**本语料的明文标记**
（harness 自带 **16 条** / 独立扫描器 **8120 条**语料文本前缀）
⇒ **不是**「用户真实剪贴板内容不会明文落盘」的证明 ——
**非语料来源**的明文（真用户粘贴的内容）**两条扫描都看不见**
（实测：往**干净**存储尾部追加一段非语料明文 ⇒ 独立扫描器仍报「0 命中」）。
⇒ 要真正证明「没有明文落盘」，需要的是**熵源级别的检查**
（如「存储里不存在任何高熵可读文本段」）⇒ **不在本步范围**（已登记进 §5 第 13 条）。

⚠️⚠️ **这条判据曾经可以被静默废掉**（2026-11-17 独立核验 H-3 实测）：
把 `plaintext_markers` 换成一个**不存在的字符串** ⇒ **真实注入的明文泄漏完全不被发现**
（harness 仍 `exit 0`、`plaintext_scan_hits = 0`）。
⇒ 现在有**三层**保护（缺一层都可能被绕过）：
1. **标记从语料条目真实抽出**（不是硬编码常量）；
2. **单测** `plaintext_markers_are_derived_from_corpus_entries`（每条标记都必须
   **真的出现在语料条目里** ＋ 数量 ≥ 16）与
   `plaintext_marker_scanner_detects_real_plaintext`（扫描器**必须能**在明文里
   找到标记 ⇒ 判据是「活的」）；
3. **运行期硬断言**：标记数不足 `MIN_PLAINTEXT_MARKERS`（harness 自带的 16 条）⇒ **直接失败**；任一标记在语料里不存在 ⇒ **直接失败**。

⚠️⚠️⚠️ **但「扫描执行」这一层曾经**单独**没有保护**（2026-11-17 第十一轮独立核验 H-1 实测）：
上面三层守的是「**标记派生**」；而**扫描执行**（拿什么 needle 去扫、命中怎么数、
「扫到了 ⇒ 失败」这条判定）当时**没有任何正对照** ⇒
把 needle 换成不存在的串 / 把命中计数架空 / 把「扫到了 ⇒ 失败」整段跳过
⇒ **单测 0 红 + harness `exit 0` + JSON 仍报 `hits = 0`** ⇒ 真实泄漏 + 判据被改坏 ⇒ **CI 全绿**。

⚠️⚠️⚠️⚠️ **连「独立实现」这条兜底当时也没有**（2026-11-17 第十二轮独立核验 M-2 实测）：
核验员**往存储文件里真的写入了一段明文**，结果：
· 未变异的 harness ⇒ `exit 1`（抓到了）；
· 变体「调用了 verdict 但**丢弃结果**」⇒ `exit 0`、`cargo test` 绿、`cargo clippy` 绿、
JSON 仍报 `hits = 1`，而**全仓没有任何脚本 / workflow 读 `plaintext_scan_hits`**
⇒ **磁盘上真躺着明文，CI 全绿** —— 与原始症状完全同构。
⇒ 根因是**同源自证**：harness 自带的扫描**既是运动员又是裁判**
⇒ **「A 与 B 一致」的断言，若 A 与 B 同出自一段代码 ⇒ 该断言没有证明力**（仓库 AGENTS.md §6）。

⇒ 现在**扫描执行层**有**四层**保护（层号接在上面三层之后）：
4. **纯函数 + 正/反对照单测**：`scan_plaintext` / `plaintext_verdict_message`
   （`tools/stage1-core-harness/src/main.rs`）——
   ⚠️ 原先这里写的是 `plaintext_scan_verdict` ⇒ **该函数已删除**
   （第十六轮核验 I-1 实测发现 ⇒ 全仓已无此符号）⇒ 现行名字是 `plaintext_verdict_message`。
   `plaintext_scan_detects_plaintext_in_store`（store 里有明文 ⇒ 必须扫到 **且**判失败）·
   `plaintext_scan_reports_clean_store_as_clean`（干净 store ⇒ 判通过）·
   `plaintext_scan_gate_rejects_every_marker_shape`（**逐个**标记单独落盘都必须被扫到 **且**被判失败）；
5. **运行期「判据活性」探针**（**计数层**）：把一个标记**追加进 store 副本**，
   用**同一条**扫描路径扫一遍 ⇒ **必须命中**
   ⇒ 抓住「needle 换成不存在的串 / 命中计数架空 / 扫描函数被替换」。
   ⚠️ **原「判定层探针」已随第 6 层的设计变化而消失**（判定现在**内联**在
   `gate_inner` 里 ⇒ 命中即 `on_fail`（不返回）⇒ 「计数能扫到、但判定不报错」
   **在结构上不可表达**）⇒ 它的覆盖面由**单测**
   `plaintext_scan_gate_rejects_every_marker_shape` ＋ **自检模式**
   （`--self-check-plaintext-gate`）**接管**（后者是端到端的 ⇒ 更强）；
6. **唯一实现 + 类型层面不可绕过**：判定与活性探针只有**一个实现**
   `gate_inner(store, markers, on_fail)`，其中 `on_fail` 必须实现
   **`trait FailSink`**（其 `fail(self, String) -> !`）⇒
   · **失败时不返回**，而是交给 `on_fail`（生产 sink = `eprintln!` + `exit 1`）
     ⇒ **本函数没有任何 `Result` 变体**
     ⇒ **生产二进制里不存在**一个「可以被丢弃的错误」
     ⇒ 「调用了但丢弃结果」这种绕过**在类型层面不可表达**；
   · `FailSink::fail` 的返回类型是 `!` ⇒ **调用方写不出一个「不失败的 sink」**
     ⇒ 判定不可能被悄悄跳过（这是比「没有 Result 变体」更强的一条**类型性质**）；
   · ⚠️ **为什么不用 `FnOnce(String) -> !`**：`!` 写在 `Fn` trait 的**参数位置**
     仍是**实验特性**（`never_type` 未稳定）⇒ 实测在 **MSRV 1.85** 上编译失败
     （`error[E0658]`）⇒ 故写成自己的 `FailSink` trait（`-> !` 作为**方法返回类型**
     是稳定的）⇒ **同样的类型性质，且不依赖实验特性**；
   · 判定失败 ⇒ **进程直接 `exit 1`** ⇒ 在**本判据覆盖的语料前缀范围内**，
     磁盘上躺着明文时**不可能** `exit 0`。
   ⚠️ **可断言的 `Result` 变体 `plaintext_scan_gate_check` 带 `#[cfg(test)]`**
     ⇒ **生产二进制里根本不存在** ⇒ 「生产代码调它并丢弃结果」**在编译期就不可能**。
   ⚠️ **这里曾两次写成「结构上不可表达」，两次都被独立核验实测证伪**：
     · 第十四轮：crate 级 `#![deny(clippy::let_underscore_must_use)]`
       —— 只覆盖 `let _ =` **一种**形态（`drop()` / `unwrap_or()` 照样编译通过），
       且 clippy lint **只在 `cargo clippy` 下求值** ⇒ `cargo build` / `test` / `run`
       下**完全惰性**；
     · 第十五轮：`plaintext_scan_gate_check`（`Result` 变体）**还在生产构建里**
       ⇒ 生产调用点改调它并丢弃结果 ⇒ 整条门被跳过 ⇒ exit 0 + 明文在盘 + JSON 报 `hits=0`。
     ⇒ 那条 lint 现在只算**辅助**（在 `cargo clippy` 下多抓一种写法），
       **不作为结构性保证**。结构性保证来自**上面的类型设计**。
   ⇒ **机器守卫**（新增）：`Scripts/check-harness-scan-gate.py`
     —— 扫描门守卫变异套件：**3 条变异**<!--cm3-count:scan-gate-mutations=3-->
     （① 删掉**判定分支** ⇒ **自检模式** `--self-check-plaintext-gate` 必须**变红**
        ⇒ CI 那条自检能抓住这个退化；
      ② 生产代码引用**仅测试可见**的 `Result` 变体 ⇒ **必须编译不过**
        ⇒ 证明「生产二进制里根本不存在可被丢弃的错误」；
      ③ 写一个**不失败**的 sink ⇒ **必须编译不过**
        ⇒ 证明「调用方写不出不失败的 sink」这条**类型性质**成立）
     ⇒ 「文档写了类型层面不可绕过」**不等于**「它真的不可绕过」⇒ 必须有这条守卫。
   （⚠️ 第 6 层是第十二轮核验后补的；第十四、十五轮各被证伪一次后重写成上面的形态）；
7. **独立路径（不同源）**：`Scripts/check-stage0-plaintext-scan.py` ——
   **另一门语言（Python）、另一份实现**、扫**全部**语料文本前缀（**独立扫描器 8120 条**，远多于 **harness 自带 16 条**），
   且自带**阳性对照**（植入 canary 必须能被扫到 ⇒ 扫描器不能恒空转）。
   CI 里它有**正跑 + 反向自检**（植入真实明文 ⇒ 必须报红）。
   ⇒ **harness 的判断被改坏 ⇒ 这条独立路径仍然会红**（反过来也一样）。
   ⚠️ 独立核验员实测：植入的 canary 取自**第 5000 条**语料文本 ——
   **不在** harness 自带的 16 条标记里 ⇒ harness 自扫**会漏掉**，独立路径**抓到了**。
   ✅ 这条**跨层契约现在是机器可复现的**：CI 用
   `stage1-core-harness --print-plaintext-markers` 打印 **harness 自带**的 16 条标记，
   再断言 canary **不在其中** ⇒ 断言验的是**harness 的真实规则**，不是 CI 内联脚本
   **复述**一遍规则（后者会变成第二份真值）。
   ⚠️ **覆盖域**（第十三轮核验 F-3）：两条扫描都**只搜语料前缀**
   ⇒ **非语料来源**的明文（真用户粘贴的内容）**两条都看不见**
   ⇒ 它的「0 命中」应读作「**独立扫描器那 8120 条前缀**没出现」，
   **不是**「没有明文落盘」⇒ 脚本文案已据此收窄。

⚠️ 措辞更正（同一轮）：本节原先写「三层保护（缺一层都可能被绕过）」——
那**只对标记派生层成立**；扫描执行层当时是**空缺**的 ⇒ 已按上面补齐并订正表述。

### 1.5 `tools/stage1-core-harness` —— 端到端 harness（**可执行程序**）

| 项 | 内容 |
|---|---|
| 流程 | 读 10K 语料 → capture → encrypt → store → search → **重开文件取回** → 逐条比对 |
| 语料校验 | **独立复算** `files.sha256`（逐文件）+ 聚合计 `corpus_sha256`，并与 `manifest.json` 对账 |
| 输出 | stdout 的 JSON（`schema: clipmemory3.stage1-core-harness/2`），可 `--out <file>` |
| **搜索 P95 预算** | `--max-search-p95-ms <ms>`（**默认 50** = 总纲 §11）⇒ **两个 P95 都判**；超预算 ⇒ stderr 说明超出多少 + **非 0 退出** |
| 零外部依赖 | JSON 解析 / SHA-256 / PNG 解码都自己写（`json.rs` / `sha256.rs` / `png.rs`） |

⚠️ **搜索 P95 预算必须有机器执行**（2026-11-17 独立核验 H-1 实测）：
把 `SearchIndex::search` 人为拖慢 100 ms/次 ⇒ 原来 `cargo test` **0 红**、
harness **exit 0**（实测 `substring_p95 ≈ 110 ms` / `prefix_p95 ≈ 115 ms`——
**超预算 2.2 倍仍然「通过」**）⇒ 因为 `p95` 当时只出现在**字段名**里，**没有任何比较**。
⇒ 现在：判据是 `budget.rs` 里的**纯函数** `check_search_p95`（**与「跑 harness」解耦**）
⇒ 超预算 ⇒ **stderr 逐条说明超出多少** + **退出码 1**；
⇒ 预算**可配置但不默认可绕过**：默认值就是 50 ms；显式改预算会在 JSON 的
`search_p95_budget` 段留痕（`budget_ms` / `budget_overridden`）⇒ 报告里看得出有人改过。

⚠️ **为什么自己写 SHA-256**：harness 要对语料做**机器可校验**的 hash 校验
⇒ 自己实现 ⇒ 只有一个需要审计的实现，且能写**标准测试向量**
（`sha256.rs` 的 `matches_fips_180_4_test_vectors` 用 FIPS 180-4 的向量）。

⚠️ **为什么自己写 PNG 解码**：语料生成器产出的是 **stored（未压缩）deflate + filter 0**
的 PNG ⇒ 只需实现 stored 块；遇到别的 deflate 块类型会**明确报错**（不做「尽力而为」）。
PNG 的 5 种行过滤器全部实现（换生成器不必改这里）。

---

## 2. 规范化规则：每条的出处

### 2.1 规则表

2.x 仓是**只读**参考：`/Users/iryke/Projects/ClipMemory/ClipMemory/Utils/FuzzySearchMatcher.swift`
（`file:line` 指该文件）。

| # | 规则 | 2.x 出处 | 2.x 测试出处 | 3.0 实现 | 3.0 测试函数 |
|---|---|---|---|---|---|
| **F1** | 大小写折叠（**与 locale 无关**，POSIX 钉死） | `FuzzySearchMatcher.swift:87`（查询侧）、`:131`（内容侧） | `FuzzySearchMatcherTests.swift:79-84`（土耳其语大写 I） | `fold_2x` 查表 | `fold_matches_2x_golden_vectors`（**读数据文件**）、`fold_golden_vectors_match_pinned_fixture`、`ascii_fast_path_matches_2x_behaviour` |
| **F1** | 变音符号折叠（`.diacriticInsensitive` ⇒ 兼容分解 + 去记号） | `FuzzySearchMatcher.swift:132` | `FuzzySearchMatcherTests.swift:57-60`（café/résumé） | `fold_2x` 查表 | `fold_matches_2x_golden_vectors`（**读数据文件**）、`fold_golden_vectors_match_pinned_fixture`、`normalize_strips_diacritics`、`normalize_strips_combining_marks` |
| **F1** | **ß 不折成 ss** | `FuzzySearchMatcher.swift:132` 的实测后果 | `FuzzySearchMatcherTests.swift:93-98` | 表里**无** `U+00DF` 条目 ⇒ 恒等 | `normalize_keeps_eszett_distinct_from_ss` |
| **F1** | 组合记号**剥离**（分解形也要折） | `FuzzySearchMatcher.swift:132` | — | 表里 2237 条非 ASCII 条目映射到空串 | `normalize_strips_combining_marks` |
| **F2** | 全角 → 半角 | ⚠️ **2.x 没有这条** ⇒ **3.0 扩展** | — | `fold_width` | `normalize_folds_fullwidth_to_halfwidth` |
| **F3** | 空白折叠（Unicode `White_Space` ∋ `U+3000`/`U+00A0`） | `FuzzySearchMatcher.swift:86-89`（分隔符集合）、`:88`（`U+3000`/`U+00A0`） | `FuzzySearchMatcherTests.swift:227-254` | `collapse_whitespace` | `normalize_collapses_whitespace`、`tokenize_splits_on_unicode_whitespace` |
| — | 空查询 = 匹配全部 | `FuzzySearchMatcher.swift:90` | `FuzzySearchMatcherTests.swift:116-118`、`:241-246` | `SearchIndex::search` | `empty_query_matches_everything` |
| — | 子串 = **token-AND**（顺序无关） | `FuzzySearchMatcher.swift:97-105` | `FuzzySearchMatcherTests.swift:14-22` | `field_matches` | `substring_search_is_token_and_like_2x` |

⚠️ **F2 / F3 是 3.0 刻意比 2.x 更宽的两条**（不是 bug，是取舍）：
· **F2**：2.x **不**折叠全角 ASCII（实测：`Ａ` ⇒ `ａ`，仍是全角）
  ⇒ 3.0 折成半角，让「全角输入」能被半角查询命中。
  规范依据：Unicode 字符数据库的 **NFKC 兼容分解**（UAX #15）。
· **F3**：2.x 的 `cachedNormalized` **不折叠空白**（只把空白当**查询侧**的分隔符）
  ⇒ 3.0 在**内容侧**也折叠 ⇒ 「多空格 / 全角空格」的条目能被单空格查询命中。

### 2.2 F1 的表是**导出的**，不是手抄的

`core/src/search/fold_table.rs` 的 4123 条非恒等映射，由 **2.x 的实测行为**逐码位导出。

**导出步骤**（本批的实测记录；⚠️ **导出脚本未入库** ⇒ 见 §5 第 12 项）：

1. **复刻 2.x 的确切管线**（`FuzzySearchMatcher.swift:125-135`）：

   ```swift
   func normalized2x(_ s: String) -> String {
       return s.lowercased(with: Locale(identifier: "en_US_POSIX"))
               .folding(options: .diacriticInsensitive, locale: nil)
   }
   ```

2. **上下文探针**：对每个码位 `X`，取 `normalized2x("a" + X + "b")`，
   取出 `X` 的贡献（首尾是 `a`/`b`；`X` 被丢弃时结果就是 `"a"`）。
   ⚠️ **必须用上下文探针，不能用单字符探针** —— 实测：单字符时
   Foundation 对某些字符返回 `""`（例如孤立 `\n`），而在字符串里它**被保留**
   （`"a\nb"` ⇒ `"a\nb"`）。用单字符探针会导出**错**的表。
   同理，**组合记号**在单字符下不剥离、在上下文里剥离（`"cafe\u{301}"` ⇒ `"cafe"`）。

3. **全 Unicode 覆盖**：`U+0000..U+10FFFF`（跳过代理区）共 **1,112,064** 个码位。

4. **比对**：3.0 的 `normalize` 与 2.x 的 `normalized2x` 逐码位比对，
   差异**分类**为「可由 F2/F3 解释」与「实质差异」。

⚠️ **本批一次性实测（macOS 27.2.1 / Swift 6.4.2 / rustc 1.100.0，2026-11-17）**：

| 项 | 值 |
|---|---|
| 比对的码位数 | 1,112,064 |
| 与 2.x **完全相同** | 1,111,945 |
| 差异**可由 F2 + F3 解释** | 119 |
| **实质差异** | **0** |

⚠️⚠️ **这三个数字不是契约，且当前不可独立复现**：

- **导出脚本未入库**（全仓没有 fold / export 脚本）⇒ 别人**没法重跑**这次全量比对
  ⇒ 「0 处实质差异」只是**本批的一次性实测记录**；
- 这三个数字在本仓**没有任何机器检查** ⇒ 它们**不会**在将来自己报警
  ⇒ **不要**把它们当成「折叠 ≡ 2.x」的证明来引用。

⇒ **可复现的那部分是什么**（本批补上的，两条**互相独立**的机器守卫）：

| 守卫 | 位置 | 数据文件 | 覆盖 | 守的是哪一句 |
|---|---|---|---|---|
| `fold_table_snapshot_hash_matches_pinned` | harness crate | `fixtures/fold-table.sha256` | **整表 4123 条** | 「表**当前是什么**」 |
| `fold_golden_vectors_match_pinned_fixture` | harness crate | `fixtures/fold-golden-vectors.json` | 38 条 **2.x 实测**向量 | 「这 38 个 **ICU 特例**与 2.x 一致」 |
| `fold_matches_2x_golden_vectors`（既有测试，**改成读数据文件**） | core crate | 同一份 JSON（**另一个独立解析器**） | 同上 38 条 | 同上（**两个解析器互为交叉验证**） |

⇒ ⇒ 「折叠表没被改坏」与「ICU 特例与 2.x 一致」是**机器可校验、可复现**的；
⇒ ⇒ 「全部 1,112,064 个码位与 2.x 一致」**仍然是**一次性实测、不可复现 ⇒ **不是契约**。

⚠️ **为什么守卫住在 harness crate**（`tools/stage1-core-harness/src/fold_guard.rs`）：
`core` 必须**零依赖** ⇒ 自己写 sha256 / JSON 解析会引入**第二份实现**；
harness 侧**已经有**自带 FIPS 180-4 测试向量的 SHA-256（`sha256.rs`）与 JSON 解析器
（`json.rs`）⇒ 复用它们 ⇒ 判据逻辑与实现都**不重复**。
⇒ `cargo test --workspace`（CI 的门）就会跑到它们。
⚠️ core 侧那条（`fold_matches_2x_golden_vectors`）用的是**另一个**最小解析器
（`core/src/search/golden.rs`）⇒ **两份解析器互为交叉验证**（任一份失灵，另一份仍会红）。

⚠️ **这张表是「快照」，不是「会自动更新的东西」**：
2.x 若升级 Swift / ICU（Unicode 版本变），表就**过期**。
⇒ §7 把它列为**必须随 2.x 重新导出**的项。

**CI 守护**（表被手工改坏 ⇒ 测试变红）：
· `fold_table_is_sorted`（二分查找的前提）
· `fold_table_contains_only_non_identity_entries`
· `ascii_fast_path_matches_2x_behaviour`（ASCII 快路径与 2.x 实测行为一致）
· **`fold_table_snapshot_hash_matches_pinned`**（**整表 4123 条**的 sha256 钉死）
· **`fold_golden_vectors_match_pinned_fixture`**（38 条**实测**黄金向量，从**数据文件**读）

⚠️ **黄金向量是「实测值」而非「规范推导值」** —— 例如 `U+013F`（Ŀ）⇒ `ŀ`
（ICU 的特例）、`U+0132`（Ĳ）⇒ `ĳ`（**不**折成 `ij`）、`U+00E6`（æ）⇒ `æ`（**不**折成 `ae`）
—— 这些**手写表最容易写错**，所以必须钉死。
⚠️ **它们曾经只有一条测试守着**（2026-11-17 独立核验 H-2 实测：把 `U+013F` 改成 `l`
⇒ 只有那一条红；**再把那条弱化成「只比较前 3 条」⇒ 0 个测试红**）
⇒ 现在是**两条互相独立**的守卫（整表 hash + 黄金向量文件）⇒ 弱化其中一条，另一条仍会红。

### 2.3 两个数据文件的**生成命令**（能重建，不必只能信）

| 文件 | 内容 | 重新生成 |
|---|---|---|
| `fixtures/fold-table.sha256` | 整表 sha256（**一行**十六进制） | `cargo test -p stage1-core-harness -- --ignored regenerate_fold_table_sha256_fixture --nocapture` |
| `fixtures/fold-golden-vectors.json` | 38 条 **2.x 实测**黄金向量（JSON ⇒ 人可读、可 diff） | 下面的 Swift 探针（**不能**从表反推 —— 那样会变成循环论证） |

**规范字节的格式**（写在 `core/src/search/fold_table.rs` 的 `canonical_bytes` 文档里
⇒ **任何语言**都能复算同一个 hash）：
每项一行 `U+<源码位大写十六进制>→<折叠结果的码位列表>`；码位列表里每个码位写成
`U+<大写十六进制>`、多个之间用**单个空格**分隔；折叠结果是**空串**时 `→` 之后
**什么都没有**；行间用 `\n`（LF）；**整个字节串以一个 `\n` 结尾**。
（2026-11-17 已用一个**独立的 Python 实现**复算过同一个 hash ⇒ 格式说明够精确。）

**黄金向量的重测命令**（Swift 6.4.2 / macOS 27.2.1，2026-11-17 实测过）：

```bash
cat > /tmp/fold-probe.swift <<'SWIFT'
import Foundation
func normalized2x(_ s: String) -> String {
    s.lowercased(with: Locale(identifier: "en_US_POSIX"))
     .folding(options: .diacriticInsensitive, locale: nil)
}
// 码位清单 = fixtures/fold-golden-vectors.json 里每条的 "cp"
for cp in [0x0041, 0x005A, 0x0000, 0x00C0, 0x00C7, 0x00C9, 0x00D1, 0x00DD, 0x00DF,
           0x00E6, 0x00F0, 0x00F8, 0x00FE, 0x0100, 0x010C, 0x0132, 0x0141, 0x014A,
           0x0152, 0x0130, 0x013F, 0x01C4, 0x01C5, 0x1EA0, 0x1EBF, 0x1EC8, 0x0386,
           0x03AC, 0x038F, 0x03CE, 0x0416, 0x0451, 0x0401, 0x0301, 0x0308, 0x1E9E,
           0xFB00, 0x2460] {
    guard let scalar = Unicode.Scalar(cp) else { continue }
    var contribution = normalized2x("a" + String(Character(scalar)) + "b")
    if contribution.hasPrefix("a") { contribution.removeFirst() }
    if contribution.hasSuffix("b") { contribution.removeLast() }
    print(String(format: "U+%04X -> %@", cp, contribution))
}
SWIFT
swift /tmp/fold-probe.swift
```

⇒ 输出的每一行都应与 `fixtures/fold-golden-vectors.json` 的 `expected` **逐条相等**
⇒ 不等 ⇒ 2.x 的行为变了（或探针写法错了）⇒ 表需要重新导出（§7 的 🟢 低项）。

⚠️ **注意**：上面这个探针脚本**不在本仓**（`Scripts/` 未入库）⇒ 它是**验证**手段，
不是**契约**；契约是两个数据文件本身（机器可校验）。

---

## 3. 实测数字

### 3.1 采集环境

| 项 | 值 |
|---|---|
| 机器 | Apple M4 / 24 GiB |
| OS | macOS 27.2.1（26B131） |
| 工具链 | rustc 1.100.0 / cargo 1.100.0（`rust-toolchain.toml` 钉 1.100.0） |
| MSRV 校验 | `cargo +1.85 build --workspace --locked`（cargo 1.85.1） |
| 2.x 折叠探针 | Swift 6.4.2（swiftlang-6.4.2.1.9） |
| 构建 profile | `release`（`lto = true`, `codegen-units = 1`, `strip = true`） |
| 语料 | `Scripts/stage0-corpus.py generate --out /tmp/cm3-stage1-corpus` |
| 语料 hash | `9a584c4b563b91c33c67a2a43c5e43cd9a384fd36f70af5e6e6e4b745924a313`（harness **独立复算**并与 `manifest.json` 对账） |
| 重复次数 | `--repeat 3`（每次重跑都从**空的**存储开始 ⇒ 数字之间可比） |
| 仓库 HEAD | `4a5ea83dce89e23f2e4cf3add733db3351056475`（`main`）——⚠️ **采集时工作树 dirty**（本批改动**尚未提交**）⇒ HEAD 只标出「基线在哪儿」，不是「跑的就是这个 commit」 |
| 机器负载 | ⚠️ **采集时 load avg ≈ 6.7**（不是空载）⇒ 入库报告里的**时间**数字是**保守值**（比空载慢）⇒ 别拿它当「最好成绩」 |
| 采集日期 | 2026-11-17 |

⚠️ 机器 / OS / 架构 / profile 的**机器可读**副本在 JSON 报告的 `environment` 段
（`docs/design/stage0-perf/2026-11-17/stage1-core-harness-run.json`）。

### 3.2 复现命令

```bash
cd /Users/iryke/Projects/ClipMemory3

# ① 生成语料（不入库）
python3 Scripts/stage0-corpus.py generate --out /tmp/cm3-stage1-corpus

# ② 跑 harness（**全新 target 目录** ⇒ 排除陈旧产物假绿）
CARGO_TARGET_DIR=/tmp/cm3-core-harness-target-1 \
  cargo run --release --locked -p stage1-core-harness -- \
    --corpus /tmp/cm3-stage1-corpus --repeat 3 --out /tmp/cm3-harness-run-1.json

# ③ 再用**另一个**全新 target 目录跑一遍（连构建产物都不复用）
CARGO_TARGET_DIR=/tmp/cm3-core-harness-target-2 \
  cargo run --release --locked -p stage1-core-harness -- \
    --corpus /tmp/cm3-stage1-corpus --repeat 3 --out /tmp/cm3-harness-run-2.json

# ④ 比较两次的**确定性段**（时间/RSS 本来就会变 ⇒ 不参与比较）
python3 - <<'EOF'
import json
a=json.load(open('/tmp/cm3-harness-run-1.json'))['deterministic']
b=json.load(open('/tmp/cm3-harness-run-2.json'))['deterministic']
print("deterministic EQUAL:", a==b)
EOF

# ⑤ 预算判据**自检**：把预算压到 0 ⇒ 必须失败（非 0 退出）并说明超出多少
CARGO_TARGET_DIR=/tmp/cm3-core-harness-target-1 \
  cargo run --release --locked -p stage1-core-harness -- \
    --corpus /tmp/cm3-stage1-corpus --repeat 1 --max-search-p95-ms 0
echo "exit=$?"      # ⚠️ 必须是 1（超预算 ⇒ 失败）

# ⑥ 回收 target 目录（每个约 29 MB）
/Users/iryke/.minimax/bin/mavis-trash -- \
  /tmp/cm3-core-harness-target-1 /tmp/cm3-core-harness-target-2
```

⚠️ **②③ 两次跑都用 `--max-search-p95-ms` 的默认值（50 ms）** ⇒
超预算时两次跑**都会**非 0 退出（预算判据是 harness 的一部分，不是事后检查）。

### 3.3 实测结果

⚠️ **真值在机器可读的 JSON 里，本文不复制**（AGENTS.md §6「手写数字当契约必然腐烂」）：

**一次完整运行的原始报告** = [`stage0-perf/2026-11-17/stage1-core-harness-run.json`](stage0-perf/2026-11-17/stage1-core-harness-run.json)
（schema `clipmemory3.stage1-core-harness/2`；采集 2026-11-17 / Apple M4 24 GiB /
macOS 27.2.1 / release profile / `--repeat 3`）。

| JSON 段 / 字段 | 含义 | 为什么不在本文里抄一遍 |
|---|---|---|
| `deterministic` | **可复现的部分**（两次跑**逐字节相同**） | 真值在文件里 |
| `deterministic.corpus_sha256` | 语料聚合 hash（harness **独立复算**并与 `manifest.json` 对账） | 契约在 `fixtures/perf-10k/manifest.json` 里 |
| `deterministic.plaintext_scan_markers` / `_hits` | 明文扫描的标记条数 / 命中数 | 真值在文件里 |
| `timings.runs[]` | **时间**：10K 插入 / 单条保存 P50・P95・max / 两个搜索 P50・P95・max / 索引构建 / 取回比对 / 总耗时 | 随机器与负载变化 ⇒ **抄进文档必然腐烂** |
| `environment.rss_kb_after_load` | 加载后的 RSS（内存） | 同上 |
| `search_p95_budget` | 预算（`budget_ms` / `budget_overridden`）与违规清单 | 真值在文件里 |
| `environment` | OS / 架构 / profile / 重复次数 / cipher | 与 §3.1 的采集环境对照 |

**该次运行的结论**（由**机器判据**给出，不是抄来的散文）：

· **明文扫描 0 命中** —— `plaintext_scan_hits = 0` ⇒ 落盘文件里搜不到任何一条明文标记；
· **两个搜索 P95 都在 50 ms 预算内** —— `search_p95_budget.violations = []`
  ⇒ 预算判据由 harness **机器执行**（超预算 ⇒ 非 0 退出，§1.5）；
· **两次跑（两个全新 target 目录）的 `deterministic` 段逐字节相同** —— 复现命令见 §3.2。

⚠️ **落盘体积的口径**（**结构性**结论，不是实测值）：
落盘字节 ≈ 明文字节 + 每条 (37 字节帧头 + 12 字节 nonce + 16 字节 tag)
⇒ 说明**载荷确实被加密**（未压缩、无膨胀 ⇒ 体积与明文同量级）。
实测值见 JSON 的 `deterministic.plaintext_bytes_total` / `deterministic.encrypted_store_bytes`。

⚠️ **搜索 P95 的口径**：查询集由**语料内容确定性构造**（每条文本条目的首词 ⇒ 51 条子串查询；
其中一半取前 3 字符 ⇒ 26 条前缀查询；外加 1 条固定「不命中」查询）
⇒ 查询集在两次跑之间**相同** ⇒ 命中数也相同（已实测：两组命中数逐项相等，
见 JSON 的 `deterministic.search_hit_counts_*`）。

⚠️ **「10K 条下搜索」的准确含义**：索引里是**语料的全部条目**
（9000 条有可搜索的文本字段 + 1000 条图片条目**没有**文本字段 ⇒ 被跳过；
分布见 `fixtures/perf-10k/manifest.json` 的 `kind_distribution`）
⇒ **图片不进文本索引**（二进制；2.x 也没有「按内容搜图」）—— 见 §5。

⚠️ **前缀搜索比子串搜索更贵**：前缀匹配要对每个字段**逐 token** 切分比较
（子串匹配用 `str::contains`，走的是 memchr 路径）
⇒ **前缀是更贵的那条** ⇒ 两个 P95 都判（预算判据不是只判一个）。

---

## 4. 选型查证记录

### 4.1 `aes-gcm`（1.4 的具体实现）

| 查证项 | 结论 | 依据 |
|---|---|---|
| 版本 | `aes-gcm` **0.11.1** | crates.io API（`default_version` / `max_version`） |
| **MSRV** | `rust_version = "1.85"` ⇒ **正好等于本仓 MSRV** | crates.io API 的 `versions[].rust_version` 字段 |
| 许可证 | `Apache-2.0 OR MIT` ⇒ 与本仓 `license = "MIT"` 兼容 | crates.io API 的 `versions[].license` 字段 |
| 实现 | 纯 Rust（RustCrypto/AEADs），有架构相关硬件加速 | crates.io `description` / `repository` |
| 特性 | **AEAD**（带认证标签）⇒ 篡改 / 截断**必然**解密失败 | crate 文档（`aead` 的 `Aead` trait） |
| 版本锁定 | 根 `Cargo.toml` 的 `[workspace.dependencies]` 写 `aes-gcm = "0.11"`，精确版本由 `Cargo.lock` 钉死 | 本仓 `Cargo.toml` |

⚠️ **为什么不是 0.10.x**：0.10.3 的 `rust_version` 是 `1.56`（**更低**），
但 0.11.x 才是当前稳定主线（0.11.1 是 crates.io 的 `max_stable_version`）
⇒ 选 0.11.1（它的 MSRV 1.85 与本仓**正好**相等 ⇒ 不抬高本仓 MSRV）。

⚠️ **实测**：`cargo +1.85 build --workspace --locked` **绿**
⇒ 不只是「声明的 MSRV 满足」，而是**真的在 1.85 上编译过**。

⚠️ **依赖树**：新增 **20 个外部传递依赖**（`aead` / `aes` / `ghash` / `cipher` / `ctr` / …），
外加本仓自己的 2 个 workspace 成员（`core-crypto` / `stage1-core-harness`）
⇒ `Cargo.lock` 新增 22 个 `[[package]]`。
这是本仓**第一次**引入加密依赖 ⇒ 记录在此，便于阶段 2 的依赖面复审。

### 4.2 core 零依赖的实现方式

`core` 的 `[dependencies]` 仍然**完全为空** ⇒ 手写了四样东西：
序列化（`core/src/codec.rs`）、SHA-256（harness）、JSON 解析（harness）、PNG 解码（harness）。

---

## 5. 未完成 / 未验证（**明确登记**）

| # | 项 | 状态 | 原因 / 后果 |
|---|---|---|---|
| 1 | **与 2.x 黄金密文的跨语言解密**（总纲 §7 **G1-4**） | ⛔ **本批未做** | 本批只实现「3.0 自己的密文」往返。**2.x 的 v1/v2 密文格式尚未提炼**，⇒ 3.0 **读不了** 2.x 的历史数据。**这是 G1-4 的主体，不是本步的收尾。** |
| 2 | HTML / 文件列表两种表示的**端到端**路径 | ⚠️ **未测** | 语料里**没有** html / file_list 条目（`representations.html = 0`）。四种表示的**分列存取**在 1.1 的单元测试里覆盖（`four_representations_round_trip_independently`），但**没有**跑过 10K 规模的 html / file_list。 |
| 3 | 折叠表**不是**「会自动更新的东西」 | ⚠️ **已知过期风险** | 表是 2.x 当前 Swift/ICU 版本的**快照**。2.x 升级 ⇒ 表过期。**必须**随 2.x 重新导出（§2.2 的步骤）。 |
| 4 | 存储**压实 / 校验和 / 迁移 / 备份** | ⛔ **未做**（设计如此） | 属阶段 2（入口方案 §5「不做生产存储 / schema 版本 / 迁移 / 备份」）。当前文件后端是**日志追加**，被覆盖 / 已删除的旧帧仍在文件里。 |
| 5 | 加密密钥的**生产来源**（Keychain / DPAPI / Secret Service） | ⛔ **未做** | 总纲 §4.2 规则 1：core 不直接调 Keychain。本批用 OS CSPRNG 现场生成密钥（**进程退出即失**）⇒ **本批的密文不可跨进程解密**（harness 里也只在单次运行内解密）。 |
| 6 | 搜索索引的**增量更新**（构造之后 insert / remove 的**重建语义**） | ⚠️ **未测**（但**入库路径是有覆盖的**） | ⚠️ **更正旧的说法**（2026-11-17 核验发现「只测了 `remove`」不准确）：`SearchIndex::insert` 是**唯一**的入库路径（`new()` 走 `default()`），harness 跑 **10000 次**插入，多条搜索测试经 `entry_with_text` 覆盖 ⇒ **入库路径本身有覆盖**。**真正没测的是**：索引**构造完成之后**再 `insert` / `remove` 的**重建语义**（该不该增量维护、移除后条目该出现在哪）—— **增量更新未实现**。 |
| 7 | 搜索**不做**图片内容检索 | ⚠️ **刻意** | 图片是二进制；2.x 也没有「按内容搜图」。⇒ 1000 条图片条目在文本搜索里**永远不命中**。 |
| 8 | 前缀搜索的**性能余量** | 🟢 **实测够用**（余量数字见 JSON） | 实测值见 `stage0-perf/2026-11-17/stage1-core-harness-run.json` 的 `timings.runs[]`（**不抄进本文**）。⚠️ 但**前缀比子串贵一个量级** ⇒ 语料再大一个量级时余量会明显变小 ⇒ **预算判据必须常驻**（`--max-search-p95-ms`，默认 50 ms ⇒ 超预算即非 0 退出，§1.5）。 |
| 9 | 崩溃一致性（写到一半断电） | ⚠️ **未测** | 帧格式能**检出**截断（`file_store_rejects_corrupted_file`），但「半帧 + 后续帧」的**恢复策略**未定义。 |
| 10 | `unsafe` 计数守卫 | ⛔ **未加** | 总纲 §4.2 规则 6 说「阶段 1 加 CI 计数守卫」。**本仓自己的代码实测 0 处 `unsafe`**（机械核对：`unsafe {` / `unsafe fn` / `unsafe impl` / `unsafe trait` 全仓 0 命中；仓库里出现的 "unsafe" 一词全在注释与 `core/tests/architecture.rs` 的关键字表里）。但**守卫本身还没加** ⇒ 下次改动可能悄悄引入。⚠️ 另见 §5.1 的 `libc` 披露。 |
| 11 | 三平台 | ⛔ **未测** | 本批的 core 链路是**平台无关**的（core 零依赖），但**没有**在 Windows / Linux 上跑过 harness。 |
| 12 | **折叠表的导出脚本未入库** | ⚠️ **已登记（🟢 低优先）** | 全仓**没有** fold / export 脚本 ⇒ §2.2 的「1,112,064 码位全量比对 ⇒ 0 处实质差异」**不可独立复现** ⇒ 那三个数字**不是契约**（§2.2）。⇒ **可复现的替代保证**：表本身被**整表 sha256** 钉死（`fixtures/fold-table.sha256`）+ 38 条 **2.x 实测**黄金向量（`fixtures/fold-golden-vectors.json`，可按 §2.3 的 Swift 探针**重测**）。⇒ 剩下的缺口 = 「全量码位比对」这一条 ⇒ 属 §7 的 🟢 低项（把导出脚本入库）。 |
| 13 | **「存储里没有任何明文」的熵源级检查** | ⛔ **不在本步范围**（已登记） | §1.4 的两条明文判据都是**语料前缀制**（harness 自带 **16 条** / 独立扫描器 **8120 条**）⇒ **非语料来源**的明文看不见（第十三轮核验 F-3 实测：追加非语料明文 ⇒ 独立扫描器仍报「0 命中」）⇒ 它们的「0 命中」**只能**读作「本语料前缀没出现」。真正的「无明文落盘」需要熵源/可读文本段级别的检查 ⇒ 本步**未做**。 |

### 5.1 ⚠️ `unsafe` 的准确口径（别把它说得比事实更宽）

总纲 §4.2 规则 6 写的是「`unsafe` 目标为 0」。**本批的实测口径**：

| 范围 | 结论 |
|---|---|
| **本仓自己的代码**（`core` / `core-crypto` / `tools/stage1-core-harness`） | **0 处** `unsafe`（机械核对：`unsafe {` / `unsafe fn` / `unsafe impl` / `unsafe trait` 全仓 0 命中） |
| **编译产物的依赖树** | ⚠️ **含 unsafe 代码** —— `aes-gcm` 的依赖树里 `getrandom` 与 `cpufeatures` 拉进了 `libc`（`cargo tree -p core-crypto` 可见）⇒ **不能说「产物里没有 unsafe」** |

⇒ 「`unsafe` 目标为 0」在 3.0 的当前阶段**只能**理解为「**本仓自己的代码** 0 unsafe」。
⇒ 这是**必须登记的口径限制**，不是可以忽略的细节（阶段 2 复审依赖面时要一并看）。

---

## 6. 验收命令与原始退出码

| 命令 | 退出码 | 关键输出 |
|---|---|---|
| `CARGO_TARGET_DIR=/tmp/cm3-main-target cargo fmt --all --check` | **0** | 无 diff |
| `CARGO_TARGET_DIR=/tmp/cm3-main-target cargo clippy --workspace --all-targets --locked -- -D warnings` | **0** | 无 warning |
| `CARGO_TARGET_DIR=/tmp/cm3-main-target cargo test --workspace --locked` | **0** | **169 passed / 0 failed / 1 ignored**（54+4+9+26+3+33+40；基线 43 全部保留；ignored = 手动重新钉死 fixture 的那条） |
| `CARGO_TARGET_DIR=/tmp/cm3-main-target cargo +1.85 build --workspace --locked` | **0** | `Finished dev profile` |
| `python3 Scripts/lint-core-dependencies.py` | **0** | `✅ core/Cargo.toml 无任何依赖声明` + `✅ platform/common、platform/macos、platform/windows、platform/linux 均在 [dependencies] 里声明了 core` |
| `CARGO_TARGET_DIR=/tmp/cm3-main-target cargo test -p core --test architecture` | **0** | `4 passed; 0 failed` |
| `CARGO_TARGET_DIR=/tmp/cm3-main-target cargo tree -p core --locked` | **0** | 只有 `core v0.1.0` ⇒ **依赖数 0** |
| **harness 预算判据自检**：`--max-search-p95-ms 0`（额外） | **1**（**必须非 0**） | `❌ 搜索 P95 超出预算（预算 0.000 ms）` + 逐条「超出多少」 |
| `python3 Scripts/architecture-mutation-suite.py`（额外） | **0** | `✅ 14/14 条变异全部符合预期`<!--cm3-count:arch-mutations=14--> |
| `python3 Scripts/check-harness-scan-gate.py`（额外） | **0** | `✅ 3/3 条变异全部符合预期`（M-A 判定分支被删 ⇒ 自检变红 / M-B 生产引用 `Result` 变体 ⇒ 编译不过 / M-C 不失败的 sink ⇒ 编译不过）<!--cm3-count:scan-gate-mutations=3--> |
| `CARGO_TARGET_DIR=/tmp/cm3-main-target cargo run --release -p stage1-core-harness -- --self-check-plaintext-gate`（额外） | **1**（**必须非 0**） | `❌ 明文扫描判据失败：存储文件里搜到了 1 处明文` ⇒ 门函数**确实终止进程** |
| `python3 Scripts/check-stage0-plaintext-scan.py --self-test`（额外） | **0** | `✅ 独立扫描器自测通过（3 个用例全部按预期）`<!--cm3-count:plaintext-scan-self-tests=3--> |
| `python3 Scripts/stage0-corpus.py verify --manifest fixtures/perf-10k/manifest.json --files fixtures/perf-10k/files.sha256`（额外） | **0** | `语料校验 PASS：1001 个文件，10000 条条目，corpus_sha256=9a584c…a313` |
| `python3 Scripts/check-stage0-doc-contracts.py`（额外） | **0** | `✅ 全部契约一致`（**逐条数字以脚本实测输出为准** ⇒ 这里刻意不复述，避免再造一份手写副本） |
| `python3 Scripts/check-stage0-doc-contracts.py --mutation-suite`（额外） | **0** | `✅ 12/12 条变异全部符合预期（守卫有牙齿）`（M1–M5/M7–M10 改**文档侧** / M6 改**实测侧**语料 ⇒ 标记数变 ⇒ 报红 / M11 改**实测侧**的 MSRV 比较口径 ⇒ 计数变 ⇒ 报红 / M12 把基线测量的族删掉 ⇒ 变异函数须**干净地 fail-closed**、不得抛裸 traceback）<!--cm3-count:doc-contracts-mutations=12--> |
| `python3 Scripts/check-stage0-doc-contracts.py --self-test`（额外） | **0** | `✅ 自测通过（12 项：1 应绿 + 11 应红且命中预期契约编号）`<!--cm3-count:doc-contracts-self-tests=12--> |
| `python3 Scripts/check-count-contracts.py`（额外） | **0** | `✅ 全部条数契约一致`（**逐条数字以脚本实测输出为准** ⇒ 这里刻意不复述） |
| `python3 Scripts/check-count-contracts-self-test.py`（额外） | **0** | `✅ 本守卫自测通过（45 组断言全部按预期）`<!--cm3-count:count-contracts-self-tests=45--> |
| `python3 Scripts/check-count-contracts-mutation-runner.py`（额外） | **0** | `✅ 38/38 条变异全部符合预期（守卫有牙齿）`<!--cm3-count:count-contracts-mutations=38--> |
| `python3 Scripts/check-repo-artifacts.py`（额外） | **0** | `✅ 仓内无编译产物（target/）；允许的构建期产物均已被 gitignore` |
| `python3 Scripts/check-repo-artifacts.py --self-test`（额外） | **0** | `✅ 自测通过（分类 / 扫描 / 未忽略须报红 / 已忽略不得报红）` |

⚠️ **「退出码 0」不等于通过** —— 各条判据**限定到哪条路径**：

| 判据 | 限定 |
|---|---|
| core 依赖数 = 0 | `cargo tree -p core` 只列出 core 自己；`lint-core-dependencies.py` 额外断言**依赖表本身**为空（含根级点号键 / 内联表 / BOM / target.* / workspace.* 这些绕过口） |
| 架构守卫仍全绿 | 只覆盖 `platform/{common,macos,windows,linux}`；**新增的 `core-crypto` 与 `tools/stage1-core-harness` 不在两个守卫的扫描范围**（守卫只查 core 与 platform）⇒ 「两台守卫仍绿」**不等于**「新 crate 已被守卫覆盖」 |
| 「重启后不丢」 | 只覆盖 **`FileStore` 的帧重放**路径；未覆盖「写到一半崩溃」的恢复 |
| 「搜不到明文」 | 只覆盖 **harness 的落盘文件**（harness 自带 16 条标记 / 独立扫描器 8120 条**语料前缀** × 逐字节扫）⇒ **非语料来源**的明文**看不见**（§1.4 覆盖域 + §5 第 13 条）；**未**覆盖日志、崩溃转储、swap |
| 搜索 P95 | 只覆盖 **本机 + 本语料 + release profile + 内存后端形态的索引**；不是端到端 UI 搜索 |
| **折叠表没被改坏** | 只覆盖「表与**钉死的 sha256** 一致」；**不**覆盖「表与 2.x 当前的折叠语义一致」（那条只有 38 条黄金向量，且全量比对不可复现 ⇒ §2.2） |

---

## 7. 下一步

| 优先级 | 项 | 说明 |
|---|---|---|
| 🔴 高 | **G1-4：跨语言黄金密文**（2.x v1/v2 ↔ Rust） | 总纲 §7 G1-4：「黄金密文可跨 Swift/Rust 解密；错误密钥 / 篡改 / 截断均失败关闭」。**本批明确未做**（§5 第 1 项）。入口方案 §3 第 2 步「跨语言黄金样本」是它的前置。⇒ **下一步应先提炼 2.x 的加密格式规格**（2.x `CryptoService.swift` 的 v1/v2），再产跨语言样本。 |
| 🔴 高 | **入口方案 §3 第 2 步：行为规格提炼表** | 把 2.x 的行为规格（加密 v1/v2、备份、去重、回收站、保留策略、敏感内容、搜索规范化、图片完整性、失败重试）提成**机器可校验**的清单（JSON + 校验脚本），每项标「已移植 / 不适用及理由」。**本批只覆盖了其中「搜索规范化」一项**，且是**实测对齐**（§2.2）。 |
| 🟡 中 | **html / file_list 的端到端路径** | §5 第 2 项：让 harness 能跑带 HTML 与文件列表的语料（语料要扩 ⇒ 要同步 `fixtures/perf-10k` 的契约）。 |
| 🟡 中 | **存储压实 / schema 版本 / 迁移** | 阶段 2 的正题（入口方案 §5）。 |
| 🟡 中 | **密钥后端**（Keychain / DPAPI / Secret Service） | §5 第 5 项：core 保持零依赖 ⇒ 密钥后端在 `platform/*` 或新的 crate 里。 |
| 🟢 低 | **`unsafe` 计数守卫** | §5 第 10 项：总纲 §4.2 规则 6 说阶段 1 加 CI 守卫；本批未加。 |
| 🟢 低 | **折叠表的自动再导出**（导出脚本入库） | §2.2 / §5 第 3 项 / §5 第 12 项：把 §2.2 的导出步骤做成**可重复运行的脚本**（需要 Swift 工具链 + 2.x 探针），避免「表过期」靠人记 ⇒ 也让「1,112,064 码位全量比对」**可独立复现**（当前**不可复现** ⇒ §2.2 那三个数字**不是契约**）。⚠️ 本批已把**可复现的部分**补上：整表 sha256 钉死 + 38 条 2.x 实测黄金向量（§2.2 / §2.3）。 |

---

## 8. 相关文件

| 文件 | 作用 |
|---|---|
| `core/src/domain.rs` | 条目模型（**四种原生表示分列**）+ 手写序列化 |
| `core/src/codec.rs` | 编解码基元（长度用 `u64` ⇒ 无截断） |
| `core/src/storage.rs` | `StorageBackend` + `MemoryStore` + `FileStore`（**日志追加**） |
| `core/src/search.rs` | 规范化（F1/F2/F3）+ `SearchIndex` + `fold_table_canonical_bytes` |
| `core/src/search/fold_table.rs` | **2.x 实测导出**的折叠表（4123 条）+ **规范序列化**（快照 hash 的输入） |
| `core/src/search/golden.rs` | 黄金向量**数据文件**的最小读取器（**只在测试构建里存在**） |
| `core/src/crypto.rs` | `trait Cipher`（**接口先行** ⇒ core 零依赖） |
| `core-crypto/src/lib.rs` | `AesGcmCipher`（AES-256-GCM，`Debug` 不泄露密钥） |
| `tools/stage1-core-harness/src/main.rs` | 端到端 harness（**可执行程序**）+ 明文标记的自检 |
| `tools/stage1-core-harness/src/budget.rs` | **搜索 P95 预算判据**（纯函数 ⇒ 可单测） |
| `tools/stage1-core-harness/src/fold_guard.rs` | 折叠表的**两个独立守卫**（整表 sha256 + 黄金向量文件） |
| `tools/stage1-core-harness/src/{json,sha256,png}.rs` | harness 的零依赖支撑模块 |
| `fixtures/fold-table.sha256` | **折叠表整表的 sha256 钉死值**（一行） |
| `fixtures/fold-golden-vectors.json` | **38 条 2.x 实测黄金向量**（人可读、可 diff） |
| `docs/design/stage0-perf/2026-11-17/stage1-core-harness-run.json` | **一次完整 harness 运行的原始报告**（机器可读真值） |
| [`stage1-entry-plan.md`](stage1-entry-plan.md) §3 | 本步的规格来源（**规范文档 ≠ 实现**） |
| [`stage0-raw-representation-matrix.md`](stage0-raw-representation-matrix.md) | 四种表示的跨平台差异（1.1 的直接输入） |
| 2.x `ClipMemory/Utils/FuzzySearchMatcher.swift`（**只读**） | 规范化规则的出处 |
