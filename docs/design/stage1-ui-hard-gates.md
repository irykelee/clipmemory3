# G1-2 硬门评估 —— Tauri 2 与 Slint 1.12（ClipMemory 3.0 · 阶段 1）

> **门**：总纲 `5.3「六条硬门」；门的定义见 `docs/design/stage1-entry-plan.md` `1 的 G1-2。
>
> **本文件只做两件事**：给出**逐项判定**与**证据定位**。
>
> ⚠️ **本文件不复述任何实测数字** —— 数字的唯一出处是
>   `docs/design/stage1-ui-hard-gates-evidence/` 里**文件名最新**的那份 `*-hard-gates.json`（**机器产出**）
>   ⇒ 守卫 `Scripts/check-ui-hard-gates-doc.py` **也是按文件名取最新** ⇒ 判定与证据不会错位。
>   理由：同一个数字在多处复述 ⇒ 一旦腐烂就会出现「两份实测说法互相矛盾」，而**没有任何守卫会红**。
>   ⇒ 下面每个判定都指向 JSON 里的具体 check id。
>
> ⚠️ **判定是脚本跑出来的，不是散文**：`Scripts/collect-ui-hard-gates.py`
>   跑两个候选 + 真浏览器 + 像素差分 ⇒ 脚本退出码非零即失败；
>   「未测」在 JSON 里是**独立状态**，**不计入通过**。

---

## 1. 判定口径

| 判定 | 含义 | 算不算「通过」 |
|---|---|---|
| ✅ 通过 | 脚本跑出可复现证据，且满足判据 | 是 |
| ⚠️ 部分 | 可判定部分通过，但仍有**未测**部分（见 `3） | **不是全项通过** |
| ⛔ 不通过 | 判据不满足 | 否 |
| ⬜ 未测 | 本机测不了 | **不是通过** |

⚠️ **总纲 `5.3 的规则**：任一项失败 ⇒ 该候选**直接出局**，不用平均分抵消；
**通过之后**才比较内存 / CPU / 冷启动 / 帧时间 / 包体积 / 开发成本。
⇒ 本文件**不给「哪个更好」的结论**；
   只有某候选**全项通过**，才允许出选型 ADR 与并排样稿。
⇒ **本轮两个候选都还有未测项** ⇒ **不出选型 ADR**（见 `5`）。
⇒ **放行判定**另见 [`stage1-release-adr.md`](stage1-release-adr.md)（ID-V3-0012）—— ⚠️ **它不是选型 ADR**，只是「能不能放行」的判定与阻塞项清单。

---

## 2. 逐项判定表

| # | 硬门（总纲 `5.3） | Tauri 2 | Slint 1.12 | 依据（JSON 里的 check id） |
|---|---|---|---|---|
| ① | 三平台目标环境完成同链路；降级行为符合支持矩阵 | ⬜ 未测 | ⬜ 未测 | `G1-THREE-PLATFORM` |
| ② | 10K 条列表可虚拟化滚动；搜索与键盘选择无明显阻塞 | ✅ 通过 | ✅ 通过 | `G2-TAURI-VIRTUAL` / `G2-TAURI-SEARCH` / `G2-TAURI-SELECT`；`G2-SLINT-VIRTUAL` / `G2-SLINT-SEARCH` / `G2-SLINT-SELECT` |
| ③ | 中文 / 日文 IME、全键盘操作、屏幕阅读器基础路径可用 | ⚠️ 部分 | ⚠️ 部分 | `G3-TAURI-IME` / `G3-TAURI-ARIA` / `G3-TAURI-KEYAUTO` / `G3-TAURI-KEYS`；`G3-SLINT-KEYS`；**未测** `G3-SCREENREADER-RUN` / `G3-IME-SLINT-RUN` |
| ④ | 能建立可重复的 UI 自动化与视觉回归基线 | ✅ 通过 | ⚠️ 部分 | `G4-TAURI-VISUAL` / `G4-TAURI-AUTO`；`G4-SLINT-VISUAL` / `G4-SLINT-AUTO`；**未测** `G4-SLINT-CJK-BASELINE` |
| ⑤ | 锁定后无明文渲染、无敏感计数泄露 | ✅ 通过 | ✅ 通过 | `G5-TAURI-LOCK` / `G5-SLINT-LOCK` |
| ⑥ | 可承载 7 语种、动态字体、深浅色和减少动态效果设置 | ⚠️ 部分 | ⚠️ 部分 | `G6-TAURI-THEME` / `-MOTION`；`G6-SLINT-THEME` / `-FONTSCALE` / `-MOTION`；`G6-SEVEN-LANGS` |

### 为什么 ③ / ④ / ⑥ 是「部分」而不是「通过」

| 硬门 | Tauri | Slint |
|---|---|---|
| ③ IME | ✅ **真浏览器里**组合结束（compositionend）把「日本」送进了搜索 | ⬜ 真机 IME 未验证（无头 / 离屏路径**模拟不了输入法**） |
| ③ 屏幕阅读器 | ⚠️ 渲染树里有 listbox / option / aria-selected / aria-label（**机器可查**）；**真实 AT 朗读未验证** | ⚠️ `accessible-role` / `accessible-label` 已声明（含**每行**标签）；**真实 AT 朗读未验证** |
| ④ 视觉回归 | ✅ Chromium 逐像素相同（阈值见 JSON `budgets`）；**含中日韩字形** | ⚠️ 离屏逐像素相同，但**离屏渲染器只有内嵌位图字体** ⇒ **中日韩字形不参与基线**（CJK 回归抓不到） |
| ⑥ 7 语种 | ⬜ 属阶段 1 **第 4 步**（本地化机制候选），本轮只到令牌层 | ⬜ 同左 |

---

## 3. 证据定位表

> **每一行都能自己跑一遍** ⇒ 判定不是散文。

| check id | 怎么复现 | 证据落在哪 |
|---|---|---|
| `G2-*-VIRTUAL` | `<bin> --bench` | JSON `candidates.<cand>.bench.materialized_rows` / `.total_visible` |
| `G2-*-SEARCH` / `-SELECT` | 同上 | JSON `candidates.<cand>.bench.search_p95_ms` / `.selection_p95_ms`；预算见 `budgets` |
| `G2-*-…` 的实现位置 | — | `apps/clipmemory-ui-bridge/src/session.rs`（`view_windowed` / `recompute_visible`）、`apps/clipmemory-ui-bridge/src/bench.rs` |
| `G3-*-KEYS` | `<bin> --dump` | 规范化文本（`count=` / `window=` / `locked=` 三行是本轮新增的机器可比对载体） |
| `G3-TAURI-IME` | 采集脚本里的 Chromium 探针 | JSON `candidates.tauri.browser.ime_query` |
| `G3-TAURI-ARIA` | 同上 | JSON `candidates.tauri.browser.aria` |
| `G3-TAURI-KEYAUTO` | 同上 | JSON `candidates.tauri.browser.key_events` |
| `G3-SLINT-KEYS` / `G4-SLINT-AUTO` | `<bin> --dump` / `<bin> --auto-keys` | 规范化文本；自动按键的落点见 `candidates.slint.` 的对照判定 |
| `G4-TAURI-AUTO` | 采集脚本里的 Chromium 探针 | JSON `checks` 行（浏览器自动化本身跑没跑） |
| `G4-TAURI-VISUAL` | 采集脚本（Chromium 截图 + 像素差） | 基线 `docs/design/stage1-ui-hard-gates-evidence/baseline/tauri-<渲染器>.png`（**按渲染器分文件**：不同渲染器画出的像素不完全一样 ⇒ 跨渲染器比较无意义 ⇒ 各存各的） |
| `G4-SLINT-VISUAL` | `<bin> --render-frame <ppm>` → PNG | 基线 `docs/design/stage1-ui-hard-gates-evidence/baseline/slint-offscreen.png` |
| `G5-*-LOCK` | `<bin> --dump --locked` | 规范化文本：`count=-` / `locked=1` / **无 row 行** / `status=` 为空 |
| `G6-*-THEME` | `<bin> --tokens --theme light` 与 `--theme dark` | JSON `candidates.<cand>.bench` 之外的 `checks` 行；差异角色数见 JSON |
| `G6-TAURI-MOTION` | Chromium 探针读计算样式 | JSON `candidates.tauri.browser.motion` |
| `G6-SLINT-FONTSCALE` | `<bin> --render-frame … --font-scale <两档>`（档位见 JSON） | JSON `candidates.slint.font_scale_ink_rows` |
| `G6-SLINT-MOTION` | 读 `apps/ui-candidates/clipmemory-ui-slint/ui/app.slint` | **源码级判据**（理由见 JSON 的 `why`）⇒ 判据**先去注释、再抹字符串字面量、再按元素块定位**，且**全文**（**任意被动画属性**）的动画都必须落在 `!reduce-motion` 分支里、**候选 crate 内的全部 `.slint`（含子目录）** 里也不许有动画 ⇒ 注释、字符串、**分支之外**、候选 crate 内**别的文件**里都骗不过它；采集器自带 `--self-test` 实测这条判据有牙齿；**残余失明区、覆盖范围与「完备性不可由枚举证明」见 §3.1** |
| `G1-THREE-PLATFORM` / `G6-SEVEN-LANGS` / `G3-SCREENREADER-RUN` / `G3-IME-SLINT-RUN` / `G4-SLINT-CJK-BASELINE` | —— | JSON 里状态为 `not_measured` + 原因 |

### 3.1 `G6-SLINT-MOTION` 的残余失明区（如实登记）

**判据链**：先**去注释** → 再**抹字符串字面量** → 再**按花括号块定位**（Slint 的动画只能写在状态的 `in { }` 里）⇒ **五条**都要成立：

1. 静态分支存在（`preview-open` 且 `reduce-motion`）且**里面没有**动画声明；
2. 动画分支存在（`preview-open` 且**非** `reduce-motion`）；
3. 动画分支里**确实有** `animate` 声明，且它写在 `in { }` 里；
4. **全文**（**任意被动画属性**）的每一处动画**都**落在动画分支里、且都写在 `in { }` 里；
5. **候选 crate 内**的全部 `.slint`（**含子目录**）里**没有**动画（判据只**直接解析主文件** `app.slint` ⇒ 别的 `.slint` 里的动画它**不会自己去找** ⇒ **保守**：只要有动画就**一律拒**，**不区分**是否真被 `import`）。

⚠️ 第 4 条是**第五轮独立核验 Medium** 逼出来的：旧判据只盯那两个预览分支 ⇒
**分支之外**的动画它**根本看不见**，而那段动画**照播**（触发条件与 `reduce-motion` 无关）⇒ 判据会**假绿**。
⚠️ 第 4 条的「**任意被动画属性**」是**第六轮独立核验 Medium** 逼出来的：
原先只认 `animate opacity` ⇒ 分支外的 `animate background`（**完全合法**的 Slint ⇒ 编译器收得下）**骗过判据**。
⚠️ 第 5 条是**第六轮独立核验第 7 类**逼出来的：判据只读**一个文件** ⇒ `import` 进来的 `.slint` 里的动画它**看不见**。
⚠️ 第 5 条的「**含子目录**」是**第七轮独立核验 Medium** 逼出来的：只扫**顶层**目录 ⇒
`ui/widgets/extra.slint` 里的动画**看不见**（而编译器**收得下** ⇒ 可达）⇒ 现在**递归**扫整个候选 crate。

**覆盖范围**（**这条判据管到哪里，不管哪里** —— 越界的部分**不算**已覆盖）：
- **管**：候选 crate（`apps/ui-candidates/clipmemory-ui-slint/`）内的**全部** `.slint` 文件
  （**含子目录**）＋ 主文件里的**任意属性**动画。
- **不管**：候选 crate **之外**的共享组件、**代码里**程序化的动画行为 ⇒ 这些**不在**判据覆盖内
  （⇒ 只能靠**流程**与**真实运行**兜，见下）。

| 形态 | 判据层实测 | Slint 1.12.1 编译器实测 | 结论 |
|---|---|---|---|
| 动画放在两个预览分支**之外**（**完全合法**的 Slint） | **判不通过**（全文扫 ⇒ 抓到了） | **收得下**（rc=0） | ⇒ 编译器**救不了** ⇒ 靠**判据**兜住（第五轮 Medium 的修法） |
| 分支外 `animate background`（**被动画属性不是 opacity**） | **判不通过** | **收得下**（rc=0） | 同上（第六轮 Medium 的修法） |
| 动画在**候选 crate 内另一个 `.slint` 文件**里（`import` 进来的） | **判不通过**（保守规则） | **收得下**（合法 Slint） | 同上（第六轮第 7 类的修法） |
| 动画在**子目录**的 `.slint` 里（如 `ui/widgets/extra.slint`） | **判不通过**（**递归**扫 ⇒ 抓到了） | **收得下**（合法 Slint） | 同上（第七轮 Medium 的修法） |
| 用**标识符**冒充动画声明 | 判不通过 | 编译不过（`Expected 'animate'`） | 不可达 |
| 动画声明**缺内层块** | 判通过（被骗） | 编译不过（`Syntax error: expected '{'`） | 不可达（编译器兜住） |
| **单引号**字符串（抹字符串只认双引号） | 判通过（被骗） | 编译不过（`Expected 'animate'`） | 不可达（编译器兜住） |
| `animate` 与 `opacity` **换行**分开 | 判通过（被骗） | 编译不过（`Syntax error: expected '{'`） | 不可达（编译器兜住） |
| **反引号**字符串 | 判通过（被骗） | 编译不过（`Expected 'animate'`） | 不可达（编译器兜住） |

⇒ **仍能骗过判据层**的那几类，**在 Slint 1.12.1 的编译器下全部编不过** ⇒ **不可达**。
⇒ ⚠️ 但这条「不可达」**依赖一道外部闸门**：`.slint` 必须**真的被编译**。
   · ✅ **候选进 CI 已闭合**（第四十轮）：`.github/workflows/stage0.yml` 的
     `ui-candidates` job ⇒ 真跑 `cargo build --locked` ＋ `Scripts/check-slint-motion-reachability.py`；
   ⇒ ⇒ 这道闸**现在由 CI 承担**（⇒ 它已经是 CI 的一部分）。

⚠️⚠️ **完备性不可由枚举证明**（第六轮独立核验 Medium 的教训）：
   这条判据是**文本级代理** ⇒ 它只认「文本长得像动画声明」⇒ **任何新形态**都可能骗过它；
   而**编译器**只兜得住「**语法非法**」的那一类 ⇒ **合法**的新形态仍可能假绿
   ⇒ ⇒ **真正的收口是流程，不是这张表**：
   **每次改动都要跑判据**（自测 + 可达性脚本）**＋ 候选必须能编译** ⇒ **候选必须进 CI**
   ⇒ ✅ **第四十轮已闭合**（见上面那条）⇒ 判据与编译器**两道**都在 CI 里跑了。

⇒ 本节这**四条**能力声明（覆盖范围 / 任意属性 / 含子目录 / 一律拒）**不再只靠人工核验**：
   `Scripts/check-ui-hard-gates-doc.py` 会**执行**判据**现算**它实际覆盖到哪，
   再与**本节**的措辞对账：
   · **三条**（任意属性 / 含子目录 / 一律拒）走**能力位**：能力为真 ⇒ 本节必须写出来；能力为假 ⇒ 本节不许这么写；
   · 「**覆盖范围**」另走**按章节存在性**检查（§3.1 里必须写出来）；
   ⇒ 判据退化或**本节被改弱** ⇒ 守卫当场报红（自测里含「**模拟判据回归**」那条 ⇒ 证明它咬着代码）。
   ⚠️ **但守卫覆盖的是「这几条固定措辞 ＋ 能力位」**：把散文**换成另一套说法**的漂移
   ⇒ 守卫**抓不到**（句式黑名单只兜得了一部分）⇒ **散文措辞的其余漂移仍靠核验**。

**实测方式**（可复现，**脚本在仓内**）：`python3 Scripts/check-slint-motion-reachability.py`

它建一个**最小探针工程** —— 只依赖 `slint-build = "=1.12.1"`，调用与候选 `build.rs` **完全相同**的 `slint_build::compile`（⇒ 结论等价，但不用把 slint 运行时全编一遍）：

- **对照组**：未变异的原文在同一工程里**编译通过** ⇒ 证明「编译器拒收」不是环境问题；
- 每次变异都断言输出里有 `Compiling` 行 ⇒ 证明**真的重编了**（不是拿旧产物当结论）；
- 探针解析出的编译器 crate 是 `i-slint-compiler 1.12.1` ⇒ 与候选同一套工具链；
- **判定口径**：判据被骗 **且** 编译通过 ⇒ **可达** ⇒ 脚本 `rc≠0`；判据被骗但编译被拒 ⇒ **不可达** ⇒ `rc=0`。

⚠️ **这条「不可达」依赖一道外部闸门**：`.slint` 必须**真的被编译**。

- ✅ **候选进 CI 已闭合**（第四十轮）⇒ 这道闸**现在由 CI 承担**；
- ⇒ 收口条件改由 CI 承担（`ui-candidates` job ⇒ 真编译 ＋ 跑可达性脚本）。

---

## 4. 证据 JSON 的字段口径

| 字段 | 含义 |
|---|---|
| `budgets` | 判据里的阈值（**唯一写死这些数字的地方**） |
| `provenance` | **溯源**（总纲 `14`）：`git`（commit / dirty / 状态指纹 / **状态原文**）/ `host`（OS / 桌面会话 / 窗口系统 / CPU / 内存）/ `toolchain`（rustc / cargo / python / node / playwright / pillow / **实际用的** chromium 及其 kind 与启动参数）/ `binaries`（两个候选二进制的 **sha256** 与 build profile）/ `sources`（**源码树指纹**：逐文件 sha256 + 聚合 sha256）/ `corpus`（规模 + **全量规范化文本的 sha256** + 图片总量）/ `raw`（两候选的规范化文本与锁定态原文） |
| `checks[]` | 每条判定的 `id` / `gate` / `candidate` / `status` / `why` |
| `provenance.derived_fields` | **哪些字段是「推导」而不是「实测」**（如实登记 ⇒ 读者不会把推导值当量出来的） |
| `checks[].status` | `pass` / `fail` / `not_measured`（**第三种不是通过**） |
| `candidates.<cand>.bench` | 两个候选**同形状**的基准 JSON（字段名一致 ⇒ 可逐项对照） |
| `summary` | 三种状态各自的数量（**由 checks 现算，不是手写**） |

⚠️ **`provenance` 是「生成那一刻」的快照**（`git.status_sha256` 记的是**生成时**的工作区状态）：
   · JSON 里存了 `git.status_porcelain` **原文**（git 的 stdout **原样**，**不 strip**）
     ⇒ `git.status_sha256` **就是** `sha256(git status --porcelain=v1 -uall)` ⇒ **可现算复核**（实测一致）；
   · ⚠️ **口径提醒**：`git.status_sha256` 哈希的是**那段 porcelain 文本**
     ⇒ 与「逐文件 sha256 再聚合」那种基线口径**不可比**（两者根本不是同一个数）；
   · 但它**包含**当时的未跟踪文件（**证据 JSON 自己也在里面**）
     ⇒ 它只随「**文件集合 + 状态**」变（**不含文件内容**）⇒ 提交后必然不同
   ⇒ **不要**拿它当「工作区现在干不干净」的判据（它只用来证明「这份证据是在哪棵树上采的」）。

⚠️ **跨重建对账要用 `provenance.sources`，不是 `binaries` 的 sha256**：
   debug 构建**不是逐字节可复现的** ⇒ 重新编译后二进制的 sha256 就变了
   ⇒ 二进制哈希只能钉住「**这次采集用的那个产物**」
   ⇒ **源码树指纹**（`sources.<候选>.aggregate_sha256`）才是跨重建稳定的锚点。

⚠️ **`candidates.<cand>.bench` 里有一半是共享的**（`search_p95_ms` 等来自 bridge 的会话层）
  ⇒ **那一半不构成候选差异**；候选差异在 `render_build_p95_ms` 与 `materialized_rows`。

---

## 5. 未测项与关闭条件

| 未测项 | 为什么本机测不了 | 关闭条件 |
|---|---|---|
| 三平台同链路（硬门 ①） | 本机只有 macOS | Windows / Linux **实机**各跑一遍同链路对比脚本 |
| 真机 IME（Slint 侧，硬门 ③） | 无头 / 离屏路径模拟不了输入法 | 真机上用中文 / 日文输入法各组合一次 |
| 真实屏幕阅读器朗读（硬门 ③） | 需要真实 AT 与人工判读 | VoiceOver 走一遍召回条（读出条目、选中态、计数）⇒ **必须用真实 AT**；**不能**拿「AX 树非空」当替代判据（理由见 `6`） |
| 7 语种承载（硬门 ⑥） | 属阶段 1 **第 4 步**（本地化机制候选） | 本地化机制拍板后，按同一口径重测 |
| Slint 基线的 CJK 覆盖（硬门 ④） | Slint 1.12.1 的离屏渲染器**默认不带系统字体** | 要么把离屏渲染器接上系统字体，要么**改用真窗口截图**做基线 |
| **候选进 CI**（**流程闸**：硬门 ⑥ 的「减少动态效果」判据**依赖**它 ⇒ 判据与编译器**两道**才成立） | ✅ **已闭合**（第四十轮）⇒ 「`.slint` 真被编译」这道闸**现在由 CI 承担** | **候选进 CI 已闭合** ⇒ 收口条件已由 CI 承担（`.github/workflows/stage0.yml` 的 `ui-candidates` job：构建两个候选 ＋ 跑判据自测 ＋ 跑 `Scripts/check-slint-motion-reachability.py`；⇒ 详见 `3.1` 的收口论证） |

⇒ **因为 ① 与 ③ 仍有未测项 ⇒ 两个候选都还不能判定「全项通过」**
  ⇒ **本轮不出选型 ADR**（总纲 `5.3` 的原文是「**通过硬门后**……最终产出选型 ADR」；
    而「**未测 ≠ 通过**」是**本仓的口径**（出处见 `1` 的判定口径表）—— ⚠️ **不是总纲原文**）
  ⇒ **并排样稿只做「实现差异的展示」**，不作为选型依据。
  ⇒ **放行判定与阻塞项清单**见 [`stage1-release-adr.md`](stage1-release-adr.md)（ID-V3-0012）。

---

## 6. 本轮顺带查实的几件事（**都是一手实测**）

| 事实 | 影响 |
|---|---|
| Slint 1.12.1 **没有 `ListView`**（编译期报 Unknown element；crate 源码里也不存在） | ⇒ 虚拟化**必须自己搭**（Flickable + 窗口模型），不是「配一下就有」 |
| Slint 1.12.1 的**离屏渲染器默认不带系统字体**（只有内嵌位图字体） | ⇒ 离屏基线**不含中日韩字形** ⇒ 它的覆盖范围比 Chromium 基线窄 |
| Slint 的 `accessible-role` **必须是编译期常量**（`accessible-label` 可以绑定） | ⇒ 每行**标签**可以动态，**角色**不行 |
| `CompositionEvent` **默认不冒泡** | ⇒ 只挂在 `document` 上的冒泡监听会漏掉定稿那一��� ⇒ 必须用捕获阶段 |
| Tauri 的 CSP 原先是空的 | ⇒ 总纲 `5.2 的**发布硬门**不满足 ⇒ 本轮补上 |
| 视觉回归基线**抓到了**一次真实变化（我加的焦点光标） | ⇒ 基线有牙齿；但也暴露原来的阈值太松 ⇒ 已收紧成逐像素相同 |
| **真实窗口的 AX 树**里**没有列表 / 行 / 搜索框**这类内容节点（只剩标题栏那几个；两个候选都是） | ⇒ macOS 的 AX 只在**真实 AT 客户端**在场时才把内容节点铺出来 ⇒ **机器探针替代不了 VoiceOver** ⇒ 硬门 ③ 的关闭条件只能是**真实 AT** |
| **最小** Slint 程序（单个带 `accessible-role` 的 `Text`）**同样**没有任何 AX 子节点 | ⇒ 归因到**平台 / 后端**层面（`accesskit_macos` 已在依赖树里、节点仍不铺）⇒ **不是**本仓结构或标记写法的问题 |
| 本机**未授予「屏幕录制」权限** ⇒ `winshot` 连窗口清单都拿不到 | ⇒ **真实窗口的像素内容无法观测**（离屏渲染 / Chromium 路径可观测）⇒ 真实窗口只能验「进程存活 + 交互链路跑通」，验不了「画面对不对」 |
| Chromium 在**受限沙箱**里默认起不来（多进程 + Mach 端口 rendezvous 被系统拒绝） | ⇒ 改用 `headless shell` + **单进程**（`--single-process --no-zygote`）⇒ 不需注册 Mach 端口 ⇒ **实测跑通**（渲染树 / IME / 键盘 / 截图都是真跑） |
| 不同 Chromium 渲染器画出的像素**不完全一样** | ⇒ 视觉基线**按渲染器分文件** ⇒ 换渲染器时该基线记「未测」而不是误报「失败」 |
| 采集器原先有**两条把「未测」记成 `pass`** 的路径（缺 Pillow / 基线缺失） | ⇒ **独立核验用 shim 实测复现** ⇒ 本轮改成三分支映射（`fail` / `not_measured` / `pass` 不混）＋ 基线缺失**绝不静默重建**（生成基线必须是**显式**动作）⇒ 反向对照实测已堵 |
| 浏览器探针整段缺失时，依赖它的 check 会**从 JSON 里消失**（而不是记成 `not_measured`） | ⇒ 缺口被**藏起来**（条数看着完整、其实少了几条）⇒ 本轮改成**每条都显式记成 `not_measured`**，并让「浏览器自动化本身」在**每条路径**上都有记录 |
| 源码级判据（减少动态效果）**只看两个预览分支 + 只认 `animate opacity` + 只读一个文件且不递归** | ⇒ 第五～七轮独立核验连判 **Medium**（**合法** Slint ⇒ 判据假绿且**可达**：分支之外 / 别的被动画属性 / `import` 进来的别的 `.slint` / **子目录**里的 `.slint`）⇒ 判据已改成**全文**扫**任意属性** + **递归**扫候选 crate 内全部 `.slint` ⇒ 该四类**可达**形态已堵；但**完备性不可由枚举证明** ⇒ 收口靠**流程**（每次改动都跑判据 + 候选进 CI）⇒ 逐条诊断见 `3.1` |
| Slint 1.12.1 **没有** `transition` 关键字（实测 rc=101 Parse error） | ⇒ 动画**只有** `animate` **一个**入口 ⇒ 判据的「全文扫 `animate`」覆盖了**全部**动画机制（没有第二种机制可藏） |

---

## 7. 复现方式

~~~bash
# 1) 建 bridge（**产物指到仓库外**）
cd /Users/iryke/Projects/ClipMemory3
CARGO_TARGET_DIR=$(mktemp -d) cargo test -p clipmemory-ui-bridge

# 2) 建两个候选（独立 workspace；**产物指到仓库外**）
cd apps/ui-candidates && CARGO_TARGET_DIR=$(mktemp -d) cargo build

# 3) 同链路对比（状态层 + 渲染层 + 令牌 + 反向对照）
cd /Users/iryke/Projects/ClipMemory3
CM3_SLINT_BIN=$(mktemp -d)/debug/clipmem-slint \
CM3_TAURI_BIN=$(mktemp -d)/debug/clipmem-tauri \
python3 Scripts/check-ui-candidates-parity.py

# 4) **硬门证据采集**（要 playwright + chromium + pillow）
~/.venv/bin/python Scripts/collect-ui-hard-gates.py \
  --slint-bin <候选 slint 二进制> \
  --tauri-bin <候选 tauri 二进制> \
  --out docs/design/stage1-ui-hard-gates-evidence/<日期>-hard-gates.json

# 5) 有意的 UI 改动 ⇒ **显式**更新视觉回归基线
~/.venv/bin/python Scripts/collect-ui-hard-gates.py … --update-baseline

# 6) 判定表 ↔ 证据同步守卫（含自测）
python3 Scripts/check-ui-hard-gates-doc.py
python3 Scripts/check-ui-hard-gates-doc.py --self-test

# 6b) 采集器自带自测（证明「减少动态效果」那条源码级判据有牙齿）
python3 Scripts/collect-ui-hard-gates.py --self-test

# 6c) 残余失明区**可达性实测**（真编译 Slint 编译器 ⇒ 要 cargo + 磁盘；
#     默认离线用本机缓存，依赖没缓存时会联网重试一次）
python3 Scripts/check-slint-motion-reachability.py

# 7) 真实窗口的**辅助功能树**（**只读**；需要本机授予「辅助功能」权限）
swiftc -O -o /tmp/axdump Scripts/stage0/ax/axdump.swift
/tmp/axdump app <候选进程 pid>
~~~

⚠️ **第 4 步需要 `playwright` + `chromium` + `pillow`**：
  缺 `playwright` ⇒ 浏览器自动化那几项在 JSON 里是 `not_measured`（**不是通过**）；
  缺 `pillow` ⇒ 像素差分那几项同理。

---

## 8. 相关文件

| 文件 | 作用 |
|---|---|
| `Scripts/collect-ui-hard-gates.py` | **硬门证据采集**（判定口径都在代码里） |
| `Scripts/check-slint-motion-reachability.py` | **残余失明区可达性实测**（真编译 Slint 编译器 ⇒ 逐个形态验「判据被骗 + 编译通过 ⇒ 可达」） |
| `docs/design/stage1-ui-hard-gates-evidence/<文件名最新>-hard-gates.json` | **数字的唯一出处**（机器产出；守卫按文件名取最新 ⇒ 仓内若并存旧份，**以最新那份为准**） |
| `docs/design/stage1-release-adr.md` | **阶段 1 放行判定 ADR**（ID-V3-0012）：G1-2 逐句对照、阻塞项清单与关闭条件、**不含选型结论** |
| `docs/design/stage1-ui-hard-gates-evidence/baseline/` | 视觉回归基线图 |
| `apps/clipmemory-ui-bridge/src/corpus.rs` | 10K 确定性语料（两个候选共用） |
| `apps/clipmemory-ui-bridge/src/bench.rs` | 会话层基准（**共享** ⇒ 不构成候选差异） |
| `apps/clipmemory-ui-bridge/src/session.rs` | 窗口化视图 + 锁定态 + 归一化检索索引 |
| `apps/clipmemory-ui-bridge/src/quickbar.rs` | 索引级状态机（按键不再克隆全部 id） |
| `apps/ui-candidates/clipmemory-ui-slint/ui/app.slint` | Slint 候选的窗口化模型 + IME + 可访问性语义 |
| `apps/ui-candidates/clipmemory-ui-tauri/ui/render.js` | Tauri 候选的渲染层（含 ARIA 语义） |
| `docs/design/ui-lock-contract.md` | 锁定语义的**单一事实源**（L-1…L-8） |
| `Scripts/check-ui-hard-gates-doc.py` | 判定表 ↔ 证据 JSON 的同步守卫（判定口径可现算复核） |
| `Scripts/stage0/ax/axdump.swift` | 真实窗口的**辅助功能树**转储（只读；硬门 ③ 的辅助观察手段） |
| `docs/design/stage1-ui-shells.md` | 第 3 步的外壳记录（**上一轮**） |
| `docs/design/v3.0-reset-plan.md` `5.3` | 六条硬门的原文 |
