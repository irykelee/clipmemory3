# 10K 性能语料（G0-6）

**这个目录里只有契约，没有语料本体。**

| 文件 | 作用 |
|---|---|
| `manifest.json` | 语料的结构化摘要：条目数、文本/图片分布、图片字节总量、种子、`corpus_sha256` |
| `files.sha256` | 语料**每个文件**的 sha256（标准 `sha256sum` 格式，`sha256sum -c` 可直接校验） |

语料本体（约 37 MB）由固定种子**确定性重建**，因此**不入库** ⇒
重建出来的是不是同一份，由 `corpus_sha256` + `files.sha256` 回答，不由「跑完没报错」回答。

## 为什么「只入库契约」

- 总纲 §7 G0-6 要求「性能基线…**后续候选可复现**」；
- §11 的性能预算表要求「**同一基准语料**」（否则 R10「性能预算失真」成立）；
- §14 要求每份报告含「**测试语料 hash、条目数、图片总量**」。

⇒ 语料是**契约**，hash 必须**机器可校验**（`Scripts/stage0-corpus.py verify`，CI job `corpus-verify`），
不能只写在文档里当人读副本。

## 重建与校验

```bash
# 重建（写到 out/，已 gitignore）
python3 Scripts/stage0-corpus.py generate --out fixtures/perf-10k/out --force

# 校验：重新生成一遍，与入库的 manifest/files.sha256 逐文件比对
python3 Scripts/stage0-corpus.py verify \
  --manifest fixtures/perf-10k/manifest.json \
  --files fixtures/perf-10k/files.sha256
```

⚠️ **改了生成器就必须把 `manifest.json` 与 `files.sha256` 一起更新** ——
只改一份 ⇒ `corpus-verify` 立即报红（这是故意的）。

## 语料形态（2026-11-16 版）

| 项 | 值 |
|---|---|
| 条目数 | **10 000**（文本 **9 000** / 图片 **1 000**，**交错**排布） |
| 文本字节总量 | 1 996 599 |
| 图片字节总量 | 30 975 380（64×64 ×970、256×256 ×25、512×512 ×4、1024×1024 ×1） |
| 长文本条目 | **20**（词数 ≥ 200，实际 209–1 022 词） |
| 重复条目 | **200** 条（**199 组**）—— 每 50 条里 1 条，取**上一条「文本」条目**的内容；图片条目不携带文本、不更新前一条文本 ⇒ 重复组 id 形如 `[48,50] [98,100] …`（步长 50 而非相邻），另有 1 组 3 成员（两条文本恰好同内容） |
| 语言 | zh-Hans / ja / en / es / fr 混排 + 少量 emoji 与 URL 形态 |
| 种子 | `clipmemory3-perf-10k-v1` |
| `corpus_sha256` | `9a584c4b563b91c33c67a2a43c5e43cd9a384fd36f70af5e6e6e4b745924a313` |

⚠️ **统计项从「语料内容」反算，不从「生成分支」计数。**
初版用分支计数（`long_tail_entries += 1`）⇒ 重复逻辑把长文本覆盖掉之后，
统计项仍记着长文本 ⇒ **manifest 记 20 条而语料里实际只有 1 条**（独立核验时实测发现）。
⇒ 现在统计项由**最终落盘的内容**反算，且 `verify` 会**独立地**再解析一遍
`entries.jsonl` 与 manifest 比对（**内容口径交叉校验**）⇒ 统计项与内容不符会报红。

## 确定性是怎么保证的

1. **不用 `random`** —— 自带 SplitMix64（纯整数运算，跨语言/跨版本可复现）。
2. **PNG 不用 `zlib.compress`** —— `zlib` 与 `zlib-ng` 的输出不同 ⇒ 同一输入可能得到不同字节；
   本项目自写 **stored（未压缩）deflate 块** + 自算 CRC32/Adler32
   ⇒ 输出由 PNG 规范完全决定，**跨平台、跨 zlib 实现字节一致**。
   代价：图片**不压缩**，体积大于真实 PNG —— 对性能语料这是**特性**（字节体积确定，不依赖编码器行为）。
3. **JSON 用固定参数** —— `ensure_ascii=True` + `sort_keys=True` + 固定分隔符 ⇒ 纯 ASCII，与 Python 版本无关。
4. 路径统一用 `/`，文件顺序固定，显式 `utf-8` + `\n`。

## 尚未覆盖

语料目前只有 **文本 / 图片** 两种 kind。**富文本（HTML）与文件列表**未纳入 ——
它们属于 G0-2 的「原始表示差异清单」范畴。
⚠️ **前置条件已在本轮满足**：`core::ContentKind` 已扩为
`Text` / `Html` / `Image` / `FileList` / `Empty`，探针已能枚举四种原生表示
（见 [`stage0-raw-representation-matrix.md`](../../docs/design/stage0-raw-representation-matrix.md)）。
⚠️ **但语料本身仍未补** —— 扩 `ContentKind` 只让「表示能被报告」，
不等于「语料里有 HTML 与文件列表样本」⇒ 采集 HTML / 文件列表样本**仍待授权**。
