# 阶段 0 人工测试 helper

> **这些是什么**：2026-11-16 那一轮 **G0-1（macOS 2.x 现状冒烟）** 与 **G0-2** 的人工走查工具。
> 它们当时全部写在 `/tmp/g18-smoke/`（**一个都没入库**）⇒ 下一轮无法复现，
> 也没法复核它们各自到底做了什么。
> ⇒ **本轮入库**：按类分目录、每个文件补上「用途 / 用法 / 依赖 / 副作用」说明、
> 删掉调试残留，并**逐个验证能编译**。
>
> ⚠️ **它们测的是 2.x，不是 3.0** —— 保留它们是为了让 G0-1 的结论**可复现**，
> 不是把 2.x 的实现搬进 3.0。

---

## 0. 先读这一段：副作用分级

> **每个文件的头部都写了它自己的副作用**，但总体分三档：

| 档 | 含义 | 文件 |
|---|---|---|
| 🟢 **只读** | 不改任何 App 状态、不动剪贴板 | `axdump` `axfields` `axfront` `axprobe` `axrows` `axrows2` `axtest` `axwin` `cgall` `cgwin` `winlist` `pxdiff` `pbtypes` `pbtool dump` `imlist` `imsrc2` `syscolor` `syscolor2` `syscolor3` `lockscreen-helper.sh check` `check.sh` `test-exit-codes.py` `mutation-suite.py` |
| 🟡 **会改状态，但不碰用户数据** | 改窗口层级 / 焦点 / 输入源 / 辅助功能授权；**只写自己的输出目录** | `axfocus` `axprompt` `raise` `winshot` `im` `imsrc` `build.sh` |
| 🔴 **会碰用户数据** | 改剪贴板、读写用户的 App 偏好、发合成按键 | `pbtool restore` `cap_test.py` `restore` `ime_test.sh` `ime_strict.sh` `keys.applescript` `lockscreen-helper.sh schedule` |

⚠️ **三档必须能覆盖每一个 helper**（可执行脚本 / Swift 源 / Python 源）—— 漏掉的就是**副作用没登记**的文件
（纯文档如本 `README.md` 本身不在此列 —— 它不执行任何东西，没有副作用）
（`build.sh` / `lockscreen-helper.sh` 曾漏登记，前者会写编译产物、后者会覆盖用户剪贴板）。
⇒ 新增 helper 时，**先在这张表里落一档**，再写文件头。

⚠️ **三条硬规矩**（都是真踩出来的）：

1. **合成按键是会话级投递** —— `System Events key code` 落在**当时的前台 App**，
   无视调用方的意图。⇒ 发之前**必须**用 `axfront` 确认前台是谁。
   ⚠️ 真实事故：合成按键曾打进**用户的聊天输入框**。
2. **`restore` 直接写用户真实的 2.x 偏好域**（`com.clipmemory.app`）⇒ 不是沙箱。
3. **`cap_test.py` / `pbtool restore` 会覆盖用户剪贴板** ⇒ 跑之前先备份。

---

## 1. 目录结构

```
Scripts/stage0/
├── README.md                 ← 本文件
├── build.sh                  ← 编译全部 Swift helper
├── check.sh                  ← 被 source 的小工具：跑命令、验退出码（**退出码不许说谎**）
├── test-exit-codes.py        ← 「退出码不许说谎」的**机器化自测**（stub 注入故障；**项数以脚本输出为准**）
├── mutation-suite.py         ← 上面那份自测的**变异验证**（退出码自测变异套件：**10 条故障注入 + 1 条独立性断言** ⇒ 逐条报红）  # cm3-count:exit-code-fault-injections=10  # cm3-count:exit-code-independence-assertions=1
├── lockscreen-helper.sh      ← G0-1 第 8 项（锁屏唤醒）的判据 A（此前已入库）
├── ax/                       ← 辅助功能（AX）树与焦点
├── window/                   ← 窗口枚举 / 抬升 / 截图
├── clipboard/                ← 剪贴板类型、备份恢复、像素 diff、2.x 偏好写入
├── ime/                      ← 输入源与 IME 组合态
└── color/                    ← macOS 系统语义色实测
```

---

## 2. 怎么用

### 2.1 编译（Swift helper 必须先编译）

```bash
bash Scripts/stage0/build.sh              # 输出到 ${TMPDIR:-/tmp}/clipmemory3-helpers
bash Scripts/stage0/build.sh /tmp/my-helpers   # 或指定输出目录
```

⚠️ **二进制不入库**（是构建产物）⇒ 每次要么现编译，要么指到上面的输出目录。

⚠️ **「能否编译」必须当场验** —— 这些源码是按 2026-11-16 当时的 SDK 写的，
Xcode 一升级就会有 API 变化（见 §4「已知缺口」）。
⇒ `build.sh` 就是那一步的机器化：**失败会列出行号，不会静默跳过**。

### 2.2 逐个 helper

每个文件的头部都写了 **用途 / 用法 / 依赖 / 副作用**，直接看文件头即可。
下表只给一句话索引：

#### `ax/` —— 辅助功能（需**辅助功能权限**）

| 文件 | 用途 | 副作用 |
|---|---|---|
| `axdump.swift` | dump App 的 AX 树 / 转储系统菜单栏并按关键词命中 | 🟢 |
| `axfields.swift` | 列出某 App 所有文本输入区的当前值（查残留） | 🟢（但打印用户文本） |
| `axfocus.swift` | 把键盘焦点打进目标文本区（发按键的前置） | 🟡 改焦点 |
| `axfront.swift` | 列出**前台 App** 的文本输入区（发按键前必查） | 🟢 |
| `axprobe.swift` | 探 App 的列表（`AXOutline`）结构 | 🟢 |
| `axprompt.swift` | 触发系统辅助功能授权弹窗 | 🟡 弹窗 |
| `axrows.swift` | 读列表行与侧栏行 | 🟢 |
| `axrows2.swift` | 读列表行的更深一层（取到明文） | 🟢（打印明文） |
| `axtest.swift` | 检查辅助功能授权状态（**动手前先跑这个**） | 🟢 |
| `axwin.swift` | 列 `AXWindow` 与 focused / main 状态 | 🟢 |

#### `window/` —— 窗口（需**屏幕录制权限**才能拿到窗口名）

| 文件 | 用途 | 副作用 |
|---|---|---|
| `cgall.swift` | 窗口总览 + **状态栏层**（layer 24/25/26）窗口 | 🟢 |
| `cgwin.swift` | 只列 ClipMemory 自己的窗口 | 🟢 |
| `raise.swift` | 取消最小化并 raise 某 App 的全部窗口 | 🟡 改窗口层级 |
| `winlist.swift` | 列某 owner 的屏上窗口 | 🟢 |
| `winshot.swift` | 按**窗口号**截目标窗口（不拍用户其它内容） | 🟡 写 PNG |

#### `clipboard/` —— 剪贴板与 2.x 偏好

| 文件 | 用途 | 副作用 |
|---|---|---|
| `pbtool.swift` | **类型感知**的剪贴板备份 / 恢复（逐 UTI 落盘） | 🟢 dump / 🔴 restore |
| `pbtypes.swift` | 打印剪贴板有哪些类型 + 文本前 40 字符 | 🟢 |
| `pxdiff.swift` | 两张 PNG 逐像素 diff，输出变化矩形 | 🟢 |
| `restore.swift` | 往 2.x 的 `UserDefaults` 写一个键（模拟权限撤销） | 🔴 改**真实**偏好域 |
| `cap_test.py` | 捕获路径：密文长度是否随明文长度等比增长 | 🔴 写剪贴板 |

#### `ime/` —— 输入源与 IME

| 文件 | 用途 | 副作用 |
|---|---|---|
| `im.swift` | 列出 / 切换输入源（拼音类） | 🟡 切输入源 |
| `imlist.swift` | 列出拼音 / 豆包 / SCIM 类输入源 | 🟢 |
| `imsrc.swift` | 列出 / 切换输入源（通用版） | 🟡 切输入源 |
| `imsrc2.swift` | 当前输入源 + 当前 ASCII 输入源 | 🟢 |
| `keys.applescript` | 发一个 key code（**合成按键**） | 🔴 发按键 |
| `ime_test.sh` | IME 组合态端到端（TextEdit 拼音 ⇒ 复制 ⇒ 看 2.x 捕获到什么） | 🔴 发按键 + 写剪贴板 |
| `ime_strict.sh` | 同上，但**逐键校验前台 App**（更安全）；**不关新建的文档** ⇒ 每次运行**留下一份未命名文档** | 🔴 发按键 |

#### `color/` —— macOS 系统语义色

| 文件 | 用途 | 状态 |
|---|---|---|
| `syscolor.swift` | 系统语义色 sRGB 实测（**旧版**） | ⚠️ **会触碰 `NSApp`** ⇒ 无 GUI 上下文时 Swift trap ⇒ 已被 `syscolor3` 取代 |
| `syscolor2.swift` | 系统语义色 sRGB 实测 | ⚠️ 用 `NSColor(named:)` 取系统色 ⇒ 返回 nil ⇒ **取值不可靠** ⇒ 已被 `syscolor3` 取代 |
| `syscolor3.swift` | 系统语义色 sRGB 实测（**正确版**） | ✅ 用**静态属性** + `NSAppearance.performAsCurrentDrawingAppearance`，不碰 `NSApp` |

> ⚠️ `syscolor` / `syscolor2` **故意保留**（不删）：它们记录了当时的取值方式与踩过的坑。
> **要用就用 `syscolor3`**。

---

## 3. 本轮入库时做的事

| 项 | 内容 |
|---|---|
| 分类 | 按 `ax` / `window` / `clipboard` / `ime` / `color` 分目录 |
| 说明 | 每个文件补 **用途 / 用法 / 依赖 / 副作用** 四段头 |
| 删调试残留 | ① `imsrc2` 里的「占位变量」死代码；② `ime_strict.sh` 内嵌的 `raise.swift` 副本（改为复用 `window/raise.swift`）；③ `ime_strict.sh` 里硬编码的 `/tmp/g18-smoke/`（改为 `${TMPDIR:-/tmp}/clipmemory3-g18`）；④ `ime_test.sh` 里的 `./axrows2` —— ⚠️ **改成按脚本位置定位后反而坏了**（二进制不入库 ⇒ 文件不存在，错误又被 `grep` 吞掉、退出码仍是 0 ⇒ **静默失败**）⇒ 已改为**现场 `swiftc` 编译**再调用（第二轮核验发现**退出码仍在说谎**，见下） |
| 编译验证 | **26 个 Swift helper 全部实测编译通过**（`build.sh`）；Python / Bash 过语法检查 |
| 退出码纪律 | 新增 `check.sh`（`run_checked` / `run_checked_contains` / `check_contains`）与 `test-exit-codes.py`（**机器化检查，项数以脚本输出为准**：用 stub 注入故障，断言「失败 ⇒ 退出码非 0 且 stderr 有原因」）。⚠️ 自测**绝不发合成按键、绝不动真实剪贴板** |
| 独立核验发现并已修 | ① `imsrc.swift` 把 `TISSelectInputSource` 的 `OSStatus` 当 `Bool` 用 ⇒ **任何非零状态都被报成「切换成功」**（真 bug）；② `pxdiff.swift` 在非 32bpp PNG 上崩溃（见下）；③ `winshot.swift` 的 `CGWindowListCreateImage` 在当前 SDK 已 unavailable；④ `imlist.swift` 的 `kTISCategoryAll` 取不到；⑤ `ime_test.sh` 指向不存在的二进制（静默失败） |
| **第二轮**独立核验发现并已修 | ⑥ **`ime_test.sh` / `ime_strict.sh` 的退出码一直在说谎** —— `cmd \| grep … \| head` 取的是管道**最后一个**命令的退出码（`head`）⇒ **恒为 0** ⇒ 编译失败 / 二进制缺失 / helper 失败，脚本**全都报「成功」**（核验实测：三种故障注入下退出码全是 0，最后一步零输出）⇒ 已抽出 `check.sh`（`run_checked` / `run_checked_contains` / `check_contains`）统一管退出码，并给两个脚本加上**真实判据**（剪贴板 / AX 文本里必须出现「你好」）；⑦ **`pxdiff.swift` 仍会 Swift trap** —— `NSImage(contentsOfFile:)!` 在文件缺失 / 非图片时 **exit 133 且 stdout+stderr 全空**（块缓冲）⇒ 已改为 graceful 报错（exit 1 + stderr）；⑧ **11 个 Swift helper 同样有强制解包**（`CommandLine.arguments[1]` / `Int32(…)!` / `try! Data(contentsOf:)`）⇒ 同样会 trap ⇒ 已全部改为「参数缺失 ⇒ 退出码 2 + 用法提示」 |

---

## 4. 已知缺口（**别把它当「都好了」**）

| 缺口 | 事实 | 影响 |
|---|---|---|
| **5 个 helper 当初从未编译成功** | 2026-11-16 那轮 `/tmp/g18-smoke/` 里，`imlist` / `imsrc` / `imsrc2` / `pxdiff` / `winshot` **只有 `.swift`、没有可执行文件** ⇒ 当时**没编译成功过** | ⚠️ 支持矩阵 §2.3 ④ 原先说「helper 没入库」是对的，但**没说它们连编译都没过** ⇒ 那轮的部分取证结论可能没跑过这些工具。**本轮已全部修好并验证编译通过** |
| `winshot` 换了实现 | `CGWindowListCreateImage` 在当前 SDK 被标记 **unavailable** ⇒ 改用 `screencapture -l<窗口号>` | 截的是**整个窗口**而不是「窗口区域」，与原实现有差异 |
| `pxdiff` 的行/像素步长 | 原实现假设 `bytesPerRow == w*4` **且** 每像素恒 4 字节 ⇒ ① PNG 行对齐填充时算错；② **灰度 / 调色板 / 1-bit 的 PNG（1–3 字节/像素）下标越界 ⇒ Swift trap（exit 133）且 stdout 全丢（块缓冲）⇒ 用户看到零输出** | ✅ **已修**：按 `rep.bytesPerRow` 取行步长、按 `rep.bitsPerPixel` 推像素步长，**两张图各用自己的步长**；位深不同则明确报「无法逐像素比对」并退出 |
| `pxdiff` 读不进来的图 | 原实现 `NSImage(contentsOfFile:)!` ⇒ 文件缺失 / 非图片 ⇒ **强制解包失败 ⇒ exit 133 且 stdout+stderr 全空** | ✅ **已修**：graceful 报错（**exit 1 + stderr 说明**）；位深不同 / 尺寸不同的说明也改走 **stderr**（stdout 只放成功时的结果 ⇒ 避免 `cmd \| grep 成功标志` 把失败信息当结果） |
| helper 的**参数校验** | 原先多个 helper 直接 `CommandLine.arguments[1]` / `Int32(…)!` ⇒ 参数缺失或非法 ⇒ **Swift trap（exit 133）** | ✅ **已修**：有参数校验的 helper 统一改成「参数缺失 / 非法 ⇒ 退出码 2 + 用法提示到 stderr」；**每一个都在 `test-exit-codes.py` 的「无参数 ⇒ 退出 2」用例里被守护**（守护清单以脚本为准 ⇒ 不手抄条数）。⚠️ 2026-11-16 第九轮核验实测发现这里原先写着「11 个 / 9 个」两个**互相不自洽**的手写数字（实测 13 个）⇒ 已改为指向脚本 |
| shell helper 的**退出码** | `cmd \| grep … \| head` 这种写法**吞退出码**（取管道最后一个命令的）⇒ 失败也报「成功」 | ✅ **已修**：新增 `check.sh`（`run_checked` / `run_checked_contains` / `check_contains`）；两个 IME 脚本已改用它，并加了真实判据 |
| 退出码自测的 **Swift 部分暂未进 CI** | `test-exit-codes.py` 的 Swift 部分需要 **swiftc + Xcode**；helper 是按 2026-11-16 当时的 SDK 写的 ⇒ CI runner 的 Xcode 版本漂移会让它**假红**（编译失败 ≠ 退出码回归） | ⚠️ **已知缺口**：CI 的 `lint` job 只跑 `--shell-only`；Swift 部分**留本地**跑（`python3 Scripts/stage0/test-exit-codes.py`）⇒ 待 SDK 版本钉死后补进 CI |
| ScreenCaptureKit | `winshot` 若要改用官方推荐 API（`SCStream` / `SCContentFilter`），那是异步 API，需重写 | 阶段 1 若要正式做「窗口截图取证」需重做 |
| 二进制不入库 | helper 是 Swift 源码，二进制是构建产物 | 每次用要先 `build.sh` |
| 全部依赖 **2.x** | 这些工具的对象是 `ClipMemory.app`（2.x） | 3.0 阶段要重写一套 |

---

## 5. 相关文件

| 文件 | 作用 |
|---|---|
| [`docs/design/stage0-macos-smoke-checklist.md`](../../docs/design/stage0-macos-smoke-checklist.md) | G0-1 的**唯一事实源**（逐项判定标准） |
| [`docs/design/stage0-support-matrix.md`](../../docs/design/stage0-support-matrix.md) §2.2 / §2.3 ④ | 未验证项、风险与 helper 缺口的台账 |
| [`docs/design/stage0-support-matrix.md`](../../docs/design/stage0-support-matrix.md) §0 | **探针写回/恢复的语义边界**（「备份覆盖四种；恢复受独占语义限制只能恢复一组」）—— 本 README 只讲人工 helper，不含探针写回语义 |
| [`docs/design/stage0-support-matrix.md`](../../docs/design/stage0-support-matrix.md) §2.4 | **「恢复语义」的跨平台证据** + **「退出码不许说谎」的机器化**（含变异验证结果） |
| [`docs/design/stage0-smoke/2026-11-16/`](../../docs/design/stage0-smoke/2026-11-16/) | 那一轮的原始证据（10 log + 1 txt + 6 PNG） |
