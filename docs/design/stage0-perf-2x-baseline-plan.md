# G0-6「2.x 性能基线」的闭门口径与隔离方案（**口径已拍板：降级为「参考基线」；§3.3 零风险项已实施**）

> **本文件的主体是分析结论 + 方案提案，不是实施记录。**
> 授权范围：只「查清再报」+「先提出隔离方案」。
> ⇒ **方案没定、没经用户授权，不得动用户真实数据。**
>
> ⚠️ **实施状态（2026-11-17 更新）**：**§3.3 零风险项 + §4 第 1 步已实施**
> （参考硬件信息 ＋ 2.x 安装包体积，只读采集）⇒ 证据
> [`stage0-perf/2026-11-17/macos-release-2x-app-size.json`](stage0-perf/2026-11-17/macos-release-2x-app-size.json)。
> **§3.1 / §3.2 / §4 第 2–6 步已按 2026-11-20 拍板**（2.x 侧降级为「参考基线」）⇒ **不实施**。
> ⇒ **§1.3 的口径已拍板（2026-11-20）：2.x 侧降级为「参考基线」** ⇒ §3.1 / §3.2 **不实施**。
>
> 依据：总纲 §7（阶段 0 范围 / G0-6 门表）、§11（度量指标与发布预算）、
> 2.x 源码只读走查（2026-11-16）。2.x 仓 `/Users/iryke/Projects/ClipMemory`
> **全程只读、未做任何改动**（构建前后 `git status --porcelain` 均为空）。

---

## 1. 结论：G0-6 闭门要的是「**2.x 的基线数**」，不是「3.0 候选的数」

### 1.1 四处原文逐字对照

| 出处 | 原文 | 指向 |
|---|---|---|
| 总纲 §7 **阶段 0 范围**第 4 条 | 「采集 **2.x** 性能基线和参考硬件信息：启动、常驻内存、空闲 CPU、**10K 保存/搜索**、安装包体积。」 | **2.x 的数** |
| 总纲 §7 **阶段 0 范围**「不做」 | 「不改生产存储，不迁 UI，**不导入真实用户数据**。」 | ⇒ 10K 注入**必须隔离** |
| 总纲 §7 **G0-6 门表** | 「性能基线含硬件、OS、构建配置与原始数据，**后续候选可复现**」 | 读起来像「**3.0 的数** + 可复现口径」 |
| 总纲 §11 「2.x 基线」列 | 单条保存 P95 / 搜索 P95 / 冷启动 / 常驻内存·空闲 CPU / 列表滚动 = 「**阶段 0 采集**」；10K 元数据插入 = 「待统一复测」 | **2.x 的数**（6 项里 5 项明写） |

⇒ **§7 范围与 §11 都指向 2.x；只有 G0-6 的门表判据读起来指向 3.0。**
⇒ ⇒ **总纲内部存在一处口径不一致**，这正是本文件请用户拍板的事（**已拍板：降级为「参考基线」**）。

### 1.2 3.0 的目标数不属于 G0-6

| 指标 | 3.0 目标 | 真正的门 |
|---|---|---|
| 10K 元数据插入 ≤ 1s | §11 | **G2-4**（阶段 2） |
| 单条保存 P95 ≤ 50ms | §11 | **G2-4**（阶段 2） |
| 搜索 P95 ≤ 50ms | §11 | **G2-5**（阶段 2） |
| 冷启动 ≤ 1.0s | §11 | **G2-5**（阶段 2）＋ G1 锁定预算 |

⇒ **G0-6 只需「2.x 的基线」＋「3.0 后续候选可比」**。
⇒ 本轮已交付的语料契约（`fixtures/perf-10k/`）＋ 采集口径（`Scripts/stage0-bench.py`）
＝ 判据里「**后续候选可复现**」那半 ✓；**「2.x 基线」那半仍缺**。

### 1.3 建议（**已拍板：采用「降级为参考基线」** —— 2026-11-20）

把 G0-6 的判据补一句歧义消除：

> G0-6：性能基线含硬件、OS、构建配置与原始数据，**后续候选可复现**
> ⇒ **基线取 2.x**（§7 阶段 0 范围第 4 条）；**3.0 的目标数属 G2-4 / G2-5**。

⚠️ 备选口径（若用户认为 G0-6 不该绑 2.x）：把 §7 范围第 4 条的「采集 2.x 性能基线」
降级为「采集**参考**性能基线（2.x 或等价参照实现）」。⇒ **两条路都要用户选，我不自行裁定。**

---

## 2. 2.x 的隔离现状（源码只读走查，2026-11-16）

**结论：库里三个存储面已有可注入的隔离缝；只有两处是硬编码、不随 bundle id 变。**

| 存储面 | 生产值 | 2.x 已有的隔离缝 | 可注入？ |
|---|---|---|---|
| **UserDefaults 主库** | `com.clipmemory.app` 域 | `TestIsolation.defaults`：测试进程 ⇒ `UserDefaults(suiteName: "TestIsolation-XCTest-isolation")`，生产 ⇒ `.standard`；另有 `ClipboardStore.xcTestDefaults`（ID-STORE-0014） | ✅ 可注入 suite |
| **图片目录** | `~/Library/Application Support/ClipMemory/Images` | `ImageStorage.imagesDirectory`：测试进程 ⇒ `ClipMemory/Images-Tests`（**同父目录、不同子目录**；历史上正是因测试打真实目录导致「截图消失」才加的） | ⚠️ 仅子目录隔离，**父目录仍是真实的** |
| **Keychain 根密钥** | service `com.clipmemory.app` / account `root-encryption-key` | `KeychainKeyStore(service:account:)` **可注入**；2.x 自己的测试就用 `com.clipmemory.tests-x` | ✅ 可注入 |
| **单实例锁** | `~/Library/Application Support/ClipMemory/.instance.lock` | **无**（硬编码，`SingleInstanceLock`） | ❌ 需改副本 |
| **Application Support 根** | `~/Library/Application Support` | **无**；且 2.x **未启用沙盒**（`ClipMemory.entitlements`：`com.apple.security.app-sandbox = false`）⇒ **不随 bundle id 隔离** | ❌ 需改副本 |

⚠️ **由此得出一个关键结论：主线列的候选「改 bundle id 起一个隔离实例」**单独用是不够** ——
`UserDefaults.standard` 的域确实随 bundle id 变，但 **Keychain service、单实例锁路径、
Application Support 根三处都是硬编码** ⇒ 只改 bundle id 仍会碰到用户的真实 Keychain 项
与真实目录。**必须叠加「源码副本里重定向这三处」。**

---

## 3. 隔离方案（提案，**未实施**）

### 3.0 前置原则

1. **2.x 源仓零改动**：一切改动只发生在 `/tmp` 下的**源码副本**里。
2. **写入前 fail-closed 断言**（借 2.x `mustRefuseProductionDataMutation` 的同款思路）：
   副本里的任何写路径若解析到
   - `UserDefaults.standard` 的域 == `com.clipmemory.app`，或
   - Keychain service == `com.clipmemory.app`，或
   - Application Support 根 == 真实的 `~/Library/Application Support`
   ⇒ **立即 `preconditionFailure`** ⇒ **漏改一处会当场炸，而不是静默污染用户数据**。
3. 测量期间**真实 2.x 必须退出**（实例锁 / 热键 / 菜单栏会冲突）。

### 3.1 L1 · 库级指标（10K 保存 P95 / 10K 搜索 P95 / 10K 元数据插入）

⇒ **在 2.x 的 XCTest 宿主里跑一个新增的 benchmark**：

- UserDefaults ⇒ `TestIsolation` 自动给隔离 suite（**生产域根本不被寻址**）
- Keychain ⇒ 注入独立 service（如 `com.clipmemory.perf-<uuid>`，沿用 2.x 既有模式）
- 图片 ⇒ 测试进程自动走 `Images-Tests` 子目录（**真实 `Images` 目录不被碰**）

⇒ **真实数据零接触**；**不需要改 2.x 源码一行**（只需在**副本**里加一个 benchmark target
与测试文件 —— 源仓仍然零改动）。

⚠️ 语料：**复用 3.0 的 `fixtures/perf-10k/`**（固定种子、`corpus_sha256` 可校验）
⇒ 「同一基准语料」这一条跨 2.x/3.0 成立 ⇒ §11 的可比性要求满足。
⚠️ 但 2.x 的条目模型与 3.0 的 JSONL 不同 ⇒ 需要一层**确定性的映射**
（条目数、文本/图片分布、字节总量必须一一对应）⇒ 映射规则本身也要有机器校验。

### 3.2 L2 · 应用级指标（冷启动 / 常驻内存 / 空闲 CPU / 列表滚动）

⇒ 需要**真的把 GUI 跑起来** ⇒ 用**隔离实例**：

| 要改的 | 怎么改 | 为什么必须改 |
|---|---|---|
| bundle id | `com.clipmemory.app` → `com.clipmemory.app.perf.<uuid>` | 隔离 `UserDefaults.standard` 的域 |
| Keychain service | `KeychainKeyStore.defaultService` → 独立 service | 硬编码，不随 bundle id 变 |
| Application Support 根 | 指向临时目录 | 未沙盒 ⇒ 不随 bundle id 变 |
| 单实例锁路径 | 指向临时目录 | 硬编码；且避免与真实 2.x 冲突 |

⇒ 副本构建沿用 2.x 的 XcodeGen 流程（`CODE_SIGN_IDENTITY: "Apple Development"`；
G0-1 冒烟已在本机构建成功 ⇒ 证书可得）。
⇒ ⚠️ **签名 / 证书 / 公证**是这条路径的现实成本；副本**没有** Developer ID 签名
⇒ 本地可跑（开发证书），但**不能**当发布产物。

### 3.3 零风险项（现在就能做，不需授权）—— ✅ **已实施（2026-11-17）**

- **安装包体积** ⇒ 2.x 已构建产物 `.app` 的体积（只读测量，不碰任何数据）。
  ⇒ ✅ **已采集**：用**已提交**的 `ClipMemory.xcodeproj` 做 Release 构建（**未运行 `xcodegen`** ——
  `ClipMemory.xcodeproj/project.pbxproj` 是 git 跟踪文件；`-derivedDataPath` 落在 `/tmp`），
  `.app` 表观总计 **25 021 219** 字节 / APFS 分配 **25 186 304** 字节；
  逐项分项（`Contents/MacOS/` / `Frameworks/` / `Resources/` / `_CodeSignature/` / `Info.plist` / `PkgInfo`）
  见证据文件的 `app_size.breakdown`。
  ⚠️ **签名口径**：本地 Release 构建、**Apple Development** 开发证书、**未公证**、非 Developer ID
  ⇒ **不是发布产物体积**；官方 Release tarball 的真实体积**仍属「未测」**。
- **参考硬件信息** ⇒ 采集机硬件 / OS / 工具链（只读）。
  ⇒ ✅ **已采集**：Apple M4 / Mac mini（`Mac16,10`）/ **10** 物理核 = **10** 逻辑核 /
  内存 **25 769 803 776** 字节 / `arm64` / macOS **27.2.1 (26B131)** /
  工具链 rustc 1.100.0 · cargo 1.100.0 · Xcode 27.2 (27B52) · Swift 6.4.2。

⇒ **证据**：[`stage0-perf/2026-11-17/macos-release-2x-app-size.json`](stage0-perf/2026-11-17/macos-release-2x-app-size.json)
（含逐项分项表、构建命令原文与耗时、签名口径、原始输出节选、`not_measured` 明细）。

⚠️ **本节只完成「采数」**：§1.3 的口径**已于 2026-11-20 拍板**（降级为「参考基线」）——
**口径已拍板（降级为「参考基线」）**；**未实施 §3.1 / §3.2**（隔离副本 + 真实数据零接触那两条）；**未启动 2.x 应用**。

### 3.4 成本与风险

| 风险 | 说明 | 缓解 |
|---|---|---|
| **污染用户真实数据** | 副本里漏改一处路径 | §3.0 的 fail-closed 断言（写入前拦截） |
| 与真实 2.x 并存冲突 | 实例锁 / 全局热键 / 菜单栏 | 测量前退出真实 2.x；副本用独立锁路径 |
| 副本构建不成 | 签名 / 依赖 / 工具链 | 先做一次「只构建不测量」的可行性验证再投入 |
| 2.x↔3.0 语料不可比 | 模型不同 | 确定性映射层 ＋ 映射的机器校验 |

---

## 4. 建议的推进顺序（**已按 2026-11-20 拍板：2.x 侧降级为「参考基线」⇒ 第 2–6 步不实施**；第 1 步零风险项已于 2026-11-17 完成）

1. ✅ **零风险项：安装包体积 + 参考硬件信息（只读）⇒ 先把「参考硬件信息」这半补齐。**
   —— **2026-11-17 已完成**（§3.3）⇒ 证据
   [`stage0-perf/2026-11-17/macos-release-2x-app-size.json`](stage0-perf/2026-11-17/macos-release-2x-app-size.json)。
   ⚠️ 第 2–6 步**不实施**（2026-11-20 拍板：2.x 侧降级为「参考基线」⇒ 不取 2.x 应用级基线）。
2. L1 可行性验证：副本里加一个**最小** benchmark（100 条，不是 10K）⇒ 只验证
   「三面隔离真的生效」（断言：生产域零访问、图片目录不在真实路径、Keychain service 独立）。
3. L1 正式跑：10K 语料映射 ＋ 三个数（保存 P95 / 搜索 P95 / 元数据插入耗时）。
4. L2 可行性验证：副本构建 ＋ 启动 ＋ 确认四处重定向都生效。
5. L2 正式跑：冷启动 / 10 分钟空闲 CPU / 常驻内存 / 列表滚动帧时间。
6. 把 6 个数回填进支持矩阵 §1 与总纲 §7 的 G0-6 行 ⇒ **G0-6 结案**。

---

## 5. 本轮**没有**做的事

> ⚠️ **本节原为 2026-11-16 那一轮的记录；2026-11-17 追加了零风险项那一轮，两轮合并如下。**

### 5.1 2026-11-16（走查轮）没有做的事

- 未修改 2.x 仓任何文件；未构建 2.x；未启动 2.x；未向用户的真实 store 写入任何数据。
- 未注入任何 10K 条目；未触碰真实 Keychain 项、真实图片目录、真实 Application Support。
- 未改总纲 G0-6 的判据（**§1.3 的口径已拍板：降级为「参考基线」**）。

### 5.2 2026-11-17（零风险项轮）没有做的事

- **未改 2.x 仓任何文件**：构建前后各跑一次 `git status --porcelain`，**两次均为空输出** ⇒ 零改动。
  ⇒ 只读守护：**未运行 `xcodegen generate`**（`ClipMemory.xcodeproj/project.pbxproj` 是 git 跟踪文件）、
  **未运行 `Scripts/package.sh`**（它会写入仓库内的 `Casks/` 与 `Homebrew/`）、
  `-derivedDataPath` 落在 `/tmp/cm3-2x-app/DD`。
- **未启动 2.x 应用**（`ps` 复核无进程）；未向用户的真实 store 写入任何数据；
  未注入任何 10K 条目；未触碰真实 Keychain 项、真实图片目录、真实 Application Support。
- **未实施 §3.1 / §3.2**（隔离副本、fail-closed 断言、bundle id / Keychain service /
  Application Support 根 / 单实例锁路径 四处重定向）⇒ **未采集任何应用级运行时指标**
  （冷启动 / 常驻内存 / 空闲 CPU / 列表滚动帧时间 / 10K 保存 P95 / 搜索 P95 / 元数据插入耗时）。
- **未改总纲 G0-6 的判据**（§1.3 的口径**已拍板：降级为「参考基线」**）。
- **未测量官方发布物**的体积与公证状态 ⇒ 仍列在证据文件的 `not_measured` 里。

