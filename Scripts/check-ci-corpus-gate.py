#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ClipMemory 3.0 · CI 语料门禁守卫（第四十一轮）。

它守四件事，每一件都能被机器证伪：

1. **每个 CI job 都接了语料判据**（复合 action `./.github/actions/corpus-verify`）。
   背景：本仓是**私有**仓 ⇒ GitHub 的 branch protection / rulesets 对私有仓要求
   GitHub Pro / Team ⇒ 本机实测两个 API 都返回 **403** ⇒
   **平台无法强制阻断合并** ⇒ 替代保障是「任何一条 job 变红都同时说明语料坏了」
   （不留「只有一个 job 知道语料坏了」的盲区）。
   ⇒ ⚠️ **收尾之三十六 订正**：上面「**私有**仓 ⇒ 403 ⇒ **平台无法强制阻断合并**」是**第四十一轮当时**
     的状态 ⇒ 现在本仓已是 **public**（2026-11-28 起）⇒ branch protection **已启用**
     （required status checks = 两个**聚合门禁** job 名）⇒ ⇒ 「平台无法强制阻断合并」**已不成立**
     ⇒ ⇒ ⇒ ⇒ 但实测 `enforce_admins=false` ⇒ **admin 直推 main 仍可绕过**
     ⇒ ⇒ ⇒ ⇒ ⇒ 替代保障（每 job 带判据 ＋ 聚合门禁）**仍然保留**
   ⇒ 复合 action 是**判据的单一真源** ⇒ 每个 job 只写一行 `uses:`。

2. **聚合门禁 job 覆盖全部上游 job**（`if: always()` ＋ `needs:` 列全）
   ⇒ 把「任一 job 失败」收敛成**一个**红灯（合并前只看它）。

3. **文档里的 CI job 清单 ↔ workflow 实际 job 集合** —— 逐项对账
   ⇒ 手写副本腐烂当场报红。

4. **语料契约文件的换行属性**（`.gitattributes` 把 `files.sha256` 标成 `-text`）
   ⇒ 否则 Windows runner 的检出会把 LF 转成 CRLF ⇒ 字节变了 ⇒ 校验假红。

⚠️ **残余缺口（如实登记）**：平台强制**仍然不可用** ⇒ 聚合门禁那盏红灯
   **仍靠人看** ⇒ 本守卫保证「灯会亮」，**不保证**「有人看灯」。
   ⇒ ⚠️ **收尾之三十六 订正**：上面「平台强制**仍然不可用** ⇒ 那盏红灯**仍靠人看**」是**第四十一轮当时**
     的状态 ⇒ 现在 branch protection **已启用** ⇒ ⇒ 那盏红灯在 **PR 合并路径**上**由平台阻断**
     ⇒ ⇒ ⇒ ⇒ ⇒ （⚠️ admin 直推 main 仍可绕过 ⇒ 该路径仍靠人看）⇒ ⇒ ⇒ ⇒ ⇒ ⇒ ⇒ ⇒ ⇒
     ⇒ ⇒ ⇒ ⇒ ⇒ ⇒ ⇒ ⇒ ⇒ 本守卫的职责**不变**：**保证灯会亮**（不保证有人看灯）

⚠️ **解析口径**：**纯文本解析**（不依赖 PyYAML）⇒ 与
   `check-ui-hard-gates-doc.py` 同惯例 ⇒ CI 上零额外依赖。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

#: 仓库根（**只从脚本自身位置推导** ⇒ 没有环境变量入口）。
#: ⚠️ **为什么删掉 CM3_ROOT 覆盖**（第四十一轮独立核验五轮 F-1 实测）：
#:    原来认 CM3_ROOT ⇒ workflow 可以在 env 里把它指向**另一棵合规树**
#:    ⇒ 守卫给替身树开绿灯，而真实仓的机制被摘掉 ⇒ 守卫仍全绿
#:    ⇒ 与「伪造门禁输入」同族（机器看不见 ⇒ 改动无声）。
#:    ⇒ 现在守卫只能审**自己所在的树**（FS 装置把守卫脚本**复制**进副本里跑
#:    ⇒ 根自动指向副本 ⇒ 仍然可测）。
#: N-3：resolve() 会跟随符号链接 ⇒ 守卫会审链接目标所在的树 ⇒ 改用 absolute()。
ROOT = Path(__file__).absolute().parents[1]

#: 复合 action 的路径（**判据的单一真源**）。
ACTION_REL = ".github/actions/corpus-verify/action.yml"

#: action 里必须出现的判据片段（否则 action 是个**空壳** ⇒ 每个 job 都在跑空气）。
ACTION_REQUIRED_FRAGMENTS = (
    "Scripts/stage0-corpus.py verify",
    "fixtures/perf-10k/manifest.json",
    "fixtures/perf-10k/files.sha256",
)

#: 复合 action 在 workflow 里的引用形态。
ACTION_USES = "./.github/actions/corpus-verify"

#: 复合 action 的**第一步**（钉死 Python 小版本）必须逐字是它。
#: ⚠️ **必须定义在下面的清单之前**（收尾之十实测：否则 import 期 NameError
#:    ⇒ 条数契约守卫读真值时直接炸 ⇒ 守卫自己变成不可用）。
ACTION_SETUP_USES = "actions/setup-python@v5"

#: 复合 action 的**期望步骤形态**（**真值由此算出** ⇒ 数量不是手写常量）。
#: ⚠️ **为什么要钉死步骤形状**（第四十一轮收尾之十洞 2 实测）：
#:    复合 action 原本允许多加步骤 ⇒ 可以在判据步**之前**插一步
#:    把守卫 / 判据脚本改写成空壳 ⇒ 门禁 --gate 恒绿 ⇒ CI 全绿而机制被摘除
#:    ⇒ 而守卫自己也在那棵仓里 ⇒ 没人报警 ⇒ 与「伪造门禁输入」同族。
#:    ⇒ 现在钉死：**恰好两步**，第一步是 setup-python，判据步在**最后**。
#: ⚠️ **为什么用清单而不是一个数字**（第四十一轮收尾之十实测）：
#:    条数契约守卫（检查 ③）明确**不许** owner 脚本里出现手写的条数常量
#:    ⇒ 写成 ACTION_EXPECTED_STEP_COUNT = 2 会被当场报红
#:    ⇒ 改成「期望的步骤形态清单」⇒ 数量由 len() 算出
#:    ⇒ 顺带把「第一步是 setup-python、判据步在最后」钉成**位置约定**。
ACTION_EXPECTED_STEP_USES = (
    ACTION_SETUP_USES,   # 第 1 步：钉死 Python 小版本
    "",                  # 第 2 步：语料判据（run 步骤 ⇒ 没有 uses）
)
ACTION_EXPECTED_STEP_COUNT = len(ACTION_EXPECTED_STEP_USES)

#: 聚合门禁 job 的 id（每个 workflow 都要有，且只能有一个）。
GATE_JOB_ID = "ci-gate"

#: 守卫自己在 CI 里的入口（至少要有一个 job 调用它 ⇒ 否则它只是本地脚本）。
GUARD_REL = "Scripts/check-ci-corpus-gate.py"

#: 语料判据脚本（复合 action 里跑的那一条 ⇒ 它同样是「逐字相同的命令」）。
JUDGE_REL = "Scripts/stage0-corpus.py"

#: 会劫持「逐字相同的命令」的**环境变量**（解释器 / 动态加载路径类）。
#:
#: ⚠️ **为什么是「一组」而不只是 PATH**（第四十一轮独立核验七轮 F-3/F-6 实测）：
#:    PATH 换掉解释器；PYTHONPATH / PYTHONHOME 换掉**模块搜索路径**
#:    ⇒ 守卫与判据脚本都能被影子化（json / pathlib 被劫持 ⇒ 判定失真）；
#:    LD_* / DYLD_* 在**进程启动前**就生效 ⇒ 同样能劫持 ⇒ 一律报红。
#: ⚠️ **刻意不含 PYTHONIOENCODING**：它只影响输出编码、不改执行语义
#:    （复合 action 正是用它防 Windows 的 cp1252 假红 ⇒ 不能误伤）。
DANGEROUS_ENV_KEYS = frozenset((
    "PATH", "PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE",
    "LD_PRELOAD", "LD_LIBRARY_PATH", "LD_AUDIT",
    "DYLD_LIBRARY_PATH", "DYLD_INSERT_LIBRARIES", "DYLD_FRAMEWORK_PATH",
    "BASH_ENV", "ENV", "IFS",
))

#: 允许的执行解释器（**只有 bash** ⇒ 别的解释器下的「同一条命令」不是同一条）。
#: ⚠️ `shell: bash` 本身是**允许**的（复合 action 正是用它固定跨平台语义）。
ALLOWED_SHELL_VALUES = ("", "bash")

#: 允许以 `CM3_ROOT` 覆盖仓库根的脚本（**逐个列出** ⇒ 数量由 len() 算出 ⇒ 文档不复述）。
#:
#: ⚠️ **为什么从「数字」改成「清单」**（第四十一轮收尾之十三 洞 4 实测）：
#:    原来是一个**手写**常量（等于 6）
#:    ⇒ 新增第 7 个认 CM3_ROOT 的脚本**并把常量改成 7** ⇒ 守卫全绿
#:    ⇒ 而那个常量名**不命中**条数契约的命名形态 ⇒ **没有任何机器看守它**
#:    ⇒ 现在改成**集合对账**：实际集合必须**恰好等于**这份清单
#:    ⇒ 多一个 ⇒ 报红；少一个 ⇒ 报红；改清单 ⇒ diff 里看得见是**哪个**脚本。
#:    文档只**指向**本常量（仓库铁律：同一事实多处复述 ⇒ 只有机器校验的那一处是契约值）。
CM3_ROOT_OVERRIDE_ALLOWED_SCRIPTS = (
    "check-count-contracts-mutation-runner.py",
    "check-count-contracts.py",
    "check-layout-suite-execution.py",
    "check-stage0-doc-contracts.py",
    "check-stage0-perf-evidence.py",
    "count-contracts-mutations.py",
)

#: 判定「这个脚本用 CM3_ROOT 覆盖了根」的**源码形态**（**一族**写法 ⇒ 换引号 / 换函数也看得见）。
#: ⚠️ **为什么是一族而不是一种**（第四十一轮收尾之十洞 5 实测）：
#:    只认 os.environ.get 这一种形态 ⇒ 脚本换成单引号或 os.getenv 变体
#:    ⇒ 守卫**数不出来** ⇒ 数量与常量不符 ⇒ 报红（而且报的是「数量不符」⇒ 误导）
#:    ⇒ 现在按**文件**计数（不是按出现次数）⇒ 一族写法都算。
CM3_ROOT_OVERRIDE_PATTERNS = (
    # ⚠️ **不再要求 os. 前缀**（第四十一轮收尾之十四 H-6 实测）：
    #    from os import environ ＋ environ.get("CM3_ROOT", …) 是**完全等价**的写法
    #    ⇒ 只认 os.environ.* ⇒ 换 import 方式就看不见 ⇒ 守卫全绿。
    re.compile(r"environ[.]get[(][ \t]*['\"]CM3_ROOT['\"]"),
    re.compile(r"getenv[(][ \t]*['\"]CM3_ROOT['\"]"),
    # ⚠️ **下标形态**（第四十一轮收尾之十一 H-I 实测）：
    #    `os.environ["CM3_ROOT"]` 与 .get() / getenv() **完全等价**
    #    ⇒ 只认函数调用形态 ⇒ 换下标就看不见 ⇒ 数量对不上（而且报的是「数量不符」⇒ 误导）。
    re.compile(r"environ\[[ \t]*['\"]CM3_ROOT['\"]\]"),
)

#: 文档里 job 清单的标记（HTML 注释 ⇒ 渲染时不可见）。
DOC_BLOCK_BEGIN = "<!-- cm3-ci-jobs:{name}:begin -->"
DOC_BLOCK_END = "<!-- cm3-ci-jobs:{name}:end -->"

#: 受管文档（job 清单副本住在哪）。
DOC_REL = "AGENTS.md"

#: 语料契约文件必须锁住换行（`.gitattributes`）。
GITATTRS_REL = ".gitattributes"

#: 必须被标成 `-text` 的语料契约文件（**只认真属性行** ⇒ 注释不算）。
GITATTRS_PROTECTED = ("fixtures/perf-10k/files.sha256",)
#: 聚合门禁 job 必须注入的环境变量（⇒ 它真的知道上游 job 的结果）。
GATE_ENV_VARS = ("CM3_NEEDS_JSON", "CM3_WORKFLOW_FILE")

#: 门禁环境变量的**取值绑定**（必须逐字相等 ⇒ 伪造字面量不能让门禁永远绿）。
#: ⚠️ **为什么连取值也要钉死**（第四十一轮独立核验四轮 F-1 实测）：
#:    只查 key 名 ⇒ 门禁的输入可以被换成**伪造字面量**
#:    ⇒ 门禁永远绿 ⇒ 本轮标题属性「任一 job 失败都能阻断合并」被一行改动废掉
#:    ⇒ 而负责认证它的守卫**全绿** ⇒ 与 M-1..M-4 同族（守卫绿、机制被摘）。
GATE_ENV_BINDINGS = {
    "CM3_NEEDS_JSON": "${{ toJSON(needs) }}",
}

#: 聚合门禁 job 里**允许出现的动作**（白名单 ⇒ 其它一律报红）。
#: ⚠️ **为什么要白名单**（第四十一轮收尾之十一 H-B/H-C 实测）：
#:    「除断言步外不许有引用守卫 / 判据脚本的步骤」只能拦**字面路径**
#:    ⇒ 路径拼接（F=Scripts/check-ci-corpus-gate; … > "$F.py"）绕过
#:    ⇒ `uses:` 动作的 `with:`（actions/github-script 写文件）也绕过
#:    ⇒ 而门禁 job 的**步骤越少越好** ⇒ 改成白名单：
#:    · run 步骤**恰好一条**（那条断言命令）
#:    · uses 步骤只允许下面这几种
#:    ⇒ 两类绕过**整类**被堵（宁可偏严：给门禁 job 加步骤必须同时改守卫 ⇒ diff 可见）。
GATE_ALLOWED_USES_PREFIXES = (
    "actions/checkout@",
    "actions/setup-python@",
)

#: 门禁 job 里允许出现的**本地动作**（**逐字相等** ⇒ 不许路径前缀 / 子路径 / 穿越）。
#: ⚠️ **为什么本地动作必须逐字相等**（第四十一轮收尾之十三 洞 2 实测）：
#:    原来本地动作也走前缀匹配（`uses.startswith(...)`）
#:    ⇒ `./.github/actions/corpus-verify-evil` /
#:      `./.github/actions/corpus-verify/../../actions/evil` /
#:      `./.github/actions/corpus-verify/sub` **全部命中**
#:    ⇒ 恶意本地 action 被放行 ⇒ 而守卫只读 corpus-verify/action.yml
#:    ⇒ **新目录无人检查** ⇒ 4 个仓内守卫全绿（核验员实测 rc=0）。
#:    ⇒ 现在本地动作**逐字相等**；远程动作仍按前缀（`actions/xxx@` ⇒ 同一个官方仓）。
GATE_ALLOWED_USES_EXACT = (
    ACTION_USES,
)

#: 允许存在的**本地复合 action 目录**（**逐个列出** ⇒ 新增目录必须改这里）。
#: ⚠️ **为什么要有这条**（第四十一轮收尾之十三 洞 2 实测）：
#:    守卫只读 corpus-verify/action.yml ⇒ `.github/actions/` 下多出来的目录**无人检查**
#:    ⇒ 那份目录里的 action 可以被门禁 job 引用 ⇒ 现在**目录集合也被钉住**。
ALLOWED_LOCAL_ACTION_DIRS = (
    "corpus-verify",
)

#: 允许的 **GitHub 托管** runner 标签（**白名单** ⇒ 自定义标签一律报红）。
#: ⚠️ **为什么不能只找 "self-hosted"**（第四十一轮收尾之十三 洞 3 实测）：
#:    自托管 runner 也可以用**自定义标签**（`runs-on: my-runner`）
#:    ⇒ 只认 `self-hosted` 这个字样 ⇒ 自定义标签的自托管 runner **完全不可见**
#:    ⇒ 注册者控制的机器上守卫 / 判据脚本可被替换 ⇒ 报红。
ALLOWED_RUNNER_LABELS = (
    "ubuntu-latest",
    "ubuntu-24.04",
    "ubuntu-22.04",
    "macos-latest",
    "macos-15",
    "macos-14",
    "windows-latest",
    "windows-2025",
    "windows-2022",
)

#: 门禁 job 里各动作**允许的 with 键**（不在名单里的键一律报红）。
GATE_ALLOWED_WITH_KEYS = {
    "actions/checkout@": ("fetch-depth",),
    "actions/setup-python@": ("python-version",),
    ACTION_USES: (),
}

#: 聚合门禁 job 的 job 级 `if:` **必须恰好**是它。
#: ⚠️ **为什么不能只做子串判定**（第四十一轮独立核验 Low-2 实测）：
#:    子串判定放行了「always() && !cancelled()」⇒ 与本仓 fail-closed 口径不一致
#:    ⇒ 现在要求**逐字等于**它（多一个条件 ⇒ 报红）。
GATE_JOB_IF_EXACT = "always()"

#: 守卫的**自测**开关（只跑合成 world ⇒ **不算** CI 上的真实验收）。
GUARD_SELF_TEST_FLAG = "--self-test"

#: 显式假值（YAML 1.1：false / no / off / 0 / n / nil / null）。
FALSE_TOKENS = ("false", "no", "off", "0", "n", "nil", "null", "~")

#: 守卫在 CI 里的**验收模式**命令（静态验收；必须**逐字**是这一条）。
GUARD_RUN_EXACT = "python3 " + GUARD_REL

#: 聚合门禁的断言命令（必须**逐字**是这一条）。
#: ⚠️ **为什么是「逐字相等」而不是「找子串」**（第四十一轮独立核验三轮实测）：
#:    子串判定挡不住「包装」——`echo "…--gate"`（守卫根本没跑）、
#:    `set +e` + 命令 + `exit 0`、`if … then … fi`（**不含任何控制运算符**
#:    ⇒ 黑名单式的「运算符类」照样漏）⇒ 门禁那盏红灯永远不亮而守卫全绿。
#:    ⇒ 改成**允许清单**：只接受这一条命令，包装一律报红。
GATE_RUN_EXACT = GUARD_RUN_EXACT + " --gate"

#: 允许「提到守卫 / 判据脚本路径」的调用形式（**逐字相等** ⇒ 任何包装都报红）。
#: ⚠️ **为什么要有这份清单**（第四十一轮收尾之十四 自查实测）：
#:    此前只查**聚合门禁 job** ⇒ 别的 job 里插一步「cp evil.py Scripts/stage0-corpus.py」
#:    ⇒ 那个 job 的语料判据被摘除 ⇒ 而每个 job 都带判据 ⇒ 语料契约在**所有** job 里同时失效
#:    ⇒ 而守卫自测**零覆盖**这条 ⇒ 现在**每个** job 里凡是提到守卫 / 判据脚本路径的步骤
#:    ⇒ 都必须**恰好**是允许的调用形式 ⇒ 否则报红。
#: **判据脚本**（语料重建 / 校验）的**唯一**合法调用形式（**逐字相等**）。
#: ⚠️ **为什么参数也要钉**（第四十一轮收尾之十五 Medium-1 实测）：
#:    此前只认「形状」（python3 <脚本> [参数…]）⇒ 参数不校验
#:    ⇒ verify --manifest /tmp/evil.json --files /tmp/evil.sha256 这种**伪造判据调用**
#:    照样放行 ⇒ 与「动态拼路径」那条组合时，判据脚本可被换成任意实现。
JUDGE_GENERATE_RUN_EXACT = (
    "python3 " + JUDGE_REL + " generate --out \"$RUNNER_TEMP/corpus\""
)

ALLOWED_JUDGE_INVOCATIONS = (
    GUARD_RUN_EXACT,
    GUARD_RUN_EXACT + " " + GUARD_SELF_TEST_FLAG,
    GATE_RUN_EXACT,
    JUDGE_GENERATE_RUN_EXACT,
)

#: 守卫 / 判据脚本的**文件名**（不含目录 ⇒ 动态拼路径也躲不掉）。
#: ⚠️ **为什么按文件名认**（第四十一轮收尾之十五 High-2 实测）：
#:    只认完整路径 ⇒ 动态拼路径（cp /tmp/evil.py "$D/stage0-corpus.py"）就躲掉了判定
#:    ⇒ 而它照样能把判据脚本换成空壳 ⇒ 守卫 rc=0（核验员实测）。
GUARD_BASENAME = os.path.basename(GUARD_REL)
JUDGE_BASENAME = os.path.basename(JUDGE_REL)

#: 「写入形态 + 目标是仓内 `Scripts/` 目录」的形态（**同一行**才算）。
#: ⚠️ **为什么要限定「同一行且目标是 Scripts/」**（收尾之十五 假红修复实测）：
#:    粗口径（正文提到 Scripts/ **且**带写入形态）会把合法写法判红 ——
#:    例如把 harness 的标记重定向到 `$RUNNER_TEMP/harness-markers.txt` 的那一步
#:    （正文里有 > 也提到 Scripts/，但写的是临时文件）⇒ 真仓假红。
#:    ⇒ 现在只认「写入形态后面跟着 Scripts/」这一种（同一条命令内）。
_SCRIPTS_WRITE_RE = re.compile(
    r"(?:>>?|cp |mv |tee |rm |install |rsync |sed -i)[^\n;|]{0,120}?Scripts/"
)

#: 复合 action 里的判据命令（同样必须**逐字**是这一条 ⇒ 杜绝诱饵步骤）。
ACTION_RUN_EXACT = (
    "python3 Scripts/stage0-corpus.py verify"
    " --manifest fixtures/perf-10k/manifest.json"
    " --files fixtures/perf-10k/files.sha256"
)

#: 块标量标记（`run: |` / `run: >` 及其带 chomping 指示的变体）。
BLOCK_SCALAR_MARKERS = ("|", ">", "|-", ">-", "|+", ">+")

#: 受保护语料契约文件所在目录前缀（**不许有嵌套的 .gitattributes**）。
PROTECTED_DIR_PREFIX = "fixtures/"

#: workflow 目录。
WORKFLOW_DIR = ".github/workflows"

#: 代码变更类触发器（CI 必须在**代码变更时**跑 ⇒ 否则门禁形同虚设）。
CODE_CHANGE_TRIGGERS = frozenset((
    "push", "pull_request", "merge_group", "pull_request_target",
))
#: 块标量头的**完整**形状（`|` / `>` ＋ 可选的缩进指示符（1-9）＋ 可选的 chomping 指示符（- / +）；
#: 两个指示符**顺序任意**）⇒ YAML 规范里的全部块标量头写法。
#: ⚠️ **为什么要写全**（第四十一轮收尾之十六 核验员实测）：
#:    此前只认「尾串是数字」（`|` / `|-` / `|+` / `|2`）⇒ 而 `|2-` / `|-2` / `|2+` / `|+2`
#:    这些**同样合法**的块标量头**不被认** ⇒ 它们的正文**不被收**
#:    ⇒ ⇒ 整条步骤正文对守卫**隐形** ⇒ 收尾之十五新加的三道网同时失效而守卫 rc=0。
_BLOCK_MARKER_RE = re.compile(r"^[|>](?:[1-9][-+]?|[-+][1-9]?)?$")

#: 「键: 值」的行（**冒号后必须有空格或就是行尾**）⇒ YAML 会把它解析成**映射**。
#: ⚠️ **口径要与 YAML 一致**：「键:值」（冒号后**没有空格**）在 YAML 里仍是**纯标量**
#:    （例：`http://example.com`）⇒ 不能当成映射键。
_MAP_KEY_RE = re.compile(r"^[\"']?[A-Za-z_][A-Za-z0-9_-]*[\"']?:(?:[ \t].*)?$")

#: RISKY_TRIGGER_FILTERS：会让「代码变更时 CI 不跑」成立的触发器过滤器（六轮核验 N-1）。
#:
#: ⚠️ **`types` 为什么也在名单里**（第四十一轮独立核验七轮 F-1 实测）：
#:    `pull_request` + `types: [opened]` ⇒ PR 上的**新提交（synchronize）不再触发**
#:    ⇒ 而仓内 push 又限定 `branches: [main]` ⇒ **PR 收到新提交时 CI 根本不跑**
#:    ⇒ 与「撤掉 push」是**等价**的逃逸 ⇒ 与 paths / branches-ignore 同族。
#: ⚠️ **`branches` 刻意不在名单里**：`branches: [main]` 是**合法且必要**的写法
#:    （配合 pull_request 触发器）⇒ 禁它会误伤 ⇒ 只禁「纯过滤」类。
RISKY_TRIGGER_FILTERS = frozenset((
    "paths", "paths-ignore", "branches-ignore", "tags", "tags-ignore", "types",
))


# ── 纯文本解析（**不依赖 PyYAML**）────────────────────────────────────────────

_JOB_ID_RE = re.compile(r"^  ['\"]?(?P<id>[A-Za-z0-9_][A-Za-z0-9_.-]*)['\"]?:[ \t]*$")
_USES_RE = re.compile(r"^[ \t]*-[ \t]+uses:[ \t]*(?P<action>[^ \t#]+)")
_RUN_RE = re.compile(r"^[ \t]*(?:-[ \t]+)?run:[ \t]*(?P<cmd>.*)$")
_STEP_ITEM_RE = re.compile(r"^([ \t]*)-[ \t]+[\"']?(?P<key>[A-Za-z_][A-Za-z0-9_-]*)[\"']?[ \t]*:[ \t]*(?P<val>.*)$")
_KEY_RE = re.compile(r"^[ \t]*(?P<key>[A-Za-z_][A-Za-z0-9_-]*)[ \t]*:[ \t]*(?P<val>.*)$")
#: ⚠️ **带引号的键名**（YAML 合法：「PATH」: /tmp/evil 与 PATH: /tmp/evil 等价）
#:   ⇒ 只认不带引号的键 ⇒ 换个引号就绕过 ⇒ 这里用**允许引号**的键名正则。
_QUOTE_CHARS = chr(39) + chr(34)
_KEY_ANY_RE = re.compile(
    "^[ \t]*[" + _QUOTE_CHARS + "]?(?P<key>[A-Za-z_][A-Za-z0-9_-]*)["
    + _QUOTE_CHARS + "]?[ \t]*:[ \t]*(?P<val>.*)$"
)
#: **job 头行**（jobs: 块里缩进两格的键）连同它的取值。
#: ⚠️ **为什么要单独一条**（第四十一轮收尾之十四 H-2 实测）：
#:    job id 里可以有「.」⇒ _KEY_ANY_RE 的键名字符集不含「.」⇒ 用它认 job 头行
#:    ⇒ 带点的 job 头行**整个不被认** ⇒ 行内映射写法的 job 就能藏进去。
_JOB_HEADER_VALUE_RE = re.compile(
    "^  [" + _QUOTE_CHARS + "]?(?P<id>[A-Za-z0-9_][A-Za-z0-9_.-]*)["
    + _QUOTE_CHARS + "]?:[ \t]*(?P<val>.*)$"
)
#: **流式映射步**（YAML 允许 `- {name: …, run: …}` 这种行内映射写法的步骤）。
#: ⚠️ **为什么必须认识它**（第四十一轮收尾之十一 H-A 实测）：
#:    步骤项正则要求「`- ` 后紧跟键名」⇒ `- {…}` **根本不被识别为步骤**
#:    ⇒ 「复合 action 恰好两步」这类检查被直接绕过（核验员实测：新守卫 rc=0，
#:    而 PyYAML 解析同一文件得 3 步 ⇒ 洞 2 原形直接存活）。
_FLOW_STEP_RE = re.compile(r"^(?P<indent>[ \t]*)-[ \t]+(?P<mapping>\{.*)$")
_ON_KEY_RE = re.compile(r"^[ \t]*(?P<key>[^:\s][^:]*?)[ \t]*:[ \t]*(?P<val>.*)$")


def _quoted_spans(line: str) -> list[tuple[int, int]]:
    """行内**闭合**的引号对 ⇒ [(起, 止)]（闭区间）。

    ⚠️ **为什么只认闭合的**（收尾之三十四 H-1 实测 ⇒ 第三十轮独立核验 F-1）：
       YAML 里 **plain scalar 内部的引号是字面字符**（可合法出现、可不配对）
       ⇒ 只有 **quoted scalar** 的引号才成对
       ⇒ 旧实现「看到引号就进引号态 ⇒ 到行尾都不退出」
       ⇒ 纯标量里出现**单个**引号（如 `don't`）⇒ 状态机**误入引号态**
       ⇒ ⇒ 行尾**注释不被剥离** ⇒ 守卫把注释读成显示名的一部分
       ⇒ ⇒ 两个 job 的 PyYAML 真值**逐字节相同**、守卫读到的却不同
       ⇒ ⇒ 同名 check **静默复发** ⇒ 守卫 rc=0 放行
       ⇒ ⇒ 现在：**只把行内闭合的引号对当作 quoted 区间**
         ⇒ 未闭合的引号按**字面字符**处理（plain scalar 里的字面引号
            **不改变** `#` 的注释语义）
    """
    spans: list[tuple[int, int]] = []
    idx = 0
    length = len(line)
    while idx < length:
        ch = line[idx]
        if ch in (chr(39), chr(34)):
            end = line.find(ch, idx + 1)
            if end == -1:
                # ⚠️ **未闭合** ⇒ 不是 quoted scalar ⇒ 是 plain scalar 里的字面引号
                idx += 1
                continue
            spans.append((idx, end))
            idx = end + 1
            continue
        idx += 1
    return spans


def _strip_comment(line: str) -> str:
    """去掉 YAML 行尾注释。

    ⚠️ 只认**行首或空白之后**的 `#` ⇒ 不会误伤引号里的 `#`（如 `"^CM3-WITNESS "`）。
    ⚠️ **引号语义按 YAML**（收尾之三十四 H-1 实测）：只有**行内闭合**的引号对
       才是 quoted scalar ⇒ 区间内的 `#` 不算注释；**未闭合**的引号是 plain scalar
       里的字面字符 ⇒ 它后面（前面有空白）的 `#` **仍然**是注释。
    """
    spans = _quoted_spans(line)
    cut = len(line)
    for idx, ch in enumerate(line):
        if ch == "#" and (idx == 0 or line[idx - 1] in " \t"):
            inside = False
            for start, end in spans:
                if start <= idx <= end:
                    inside = True
                    break
            if not inside:
                cut = idx
                break
    return line[:cut].rstrip()


def _jobs_block_range(text: str) -> tuple[int, int]:
    """workflow 里 `jobs:` 块的行范围 ⇒ (起始下标, 结束下标**不含**)。

    ⚠️ **为什么必须有这个范围**（第四十一轮收尾之十五 Critical-1 实测）：
       此前 job 块的搜索**扫描整份文件**找第一个形如 job 头的行
       ⇒ 而顶层 `run-name: |` 这种**合法**块标量的正文里若有两空格的
       `token-contrast:` ⇒ 它**抢在真 job 之前**
       ⇒ ⇒ 那个 job 的**全部**逐 job 检查（判据必接 / job 级 permissions /
       container / runner 标签白名单 / job 级 env / 判据路径步骤 / GITHUB_ENV）
       **一次性失效**而守卫 rc=0（核验员实测 ⇒ 对照组 7 条报红 / 实验组 0 条）
       ⇒ ⇒ 现在 job 块的搜索**只发生在 `jobs:` 块内**。
    """
    lines = text.splitlines()
    start = -1
    for idx, line in enumerate(lines):
        if _strip_comment(line) == "jobs:":
            start = idx
            break
    if start < 0:
        return -1, -1
    end = len(lines)
    for idx in range(start + 1, len(lines)):
        stripped = _strip_comment(lines[idx])
        if not stripped.strip():
            continue
        if len(lines[idx]) - len(lines[idx].lstrip()) == 0:
            end = idx
            break
    return start, end


def _workflow_jobs(text: str) -> list[str]:
    """抠出 workflow 里的 job id 列表（**只认 `jobs:` 块内缩进正好两格的键**）。

    ⚠️ 顶层 `on:` / `env:` / `permissions:` 下面那些两格键
       （`push:` / `contents:` …）不在 `jobs:` 块内 ⇒ 不会被误认成 job。
    """
    lines = text.splitlines()
    start, end = _jobs_block_range(text)
    if start < 0:
        return []
    ids: list[str] = []
    for line in lines[start + 1:end]:
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        if not line.startswith("  "):
            break
        if line.startswith("    "):
            continue
        match = _JOB_ID_RE.match(stripped)
        if match:
            ids.append(match.group("id"))
    return ids


def _job_block(text: str, job_id: str) -> list[str]:
    """抠出某个 job 的整块（**不含**下一个 job 的头）。

    ⚠️ **搜索范围必须限定在 `jobs:` 块内**（收尾之十五 Critical-1 实测）：
       扫整份文件 ⇒ 顶层块标量正文里的同名两空格键会**抢在真 job 之前**
       ⇒ ⇒ 那个 job 的全部逐 job 检查一次性失效而守卫 rc=0。
    """
    lines = text.splitlines()
    block_start, block_end = _jobs_block_range(text)
    if block_start < 0:
        return []
    start = -1
    for idx in range(block_start + 1, block_end):
        match = _JOB_ID_RE.match(_strip_comment(lines[idx]))
        if match and match.group("id") == job_id:
            start = idx
            break
    if start < 0:
        return []
    out: list[str] = []
    for line in lines[start + 1:block_end]:
        stripped = _strip_comment(line)
        if stripped.strip():
            if not line.startswith("  "):
                break
            if _JOB_ID_RE.match(stripped):
                break
        out.append(line)
    return out


def _shadowed_job_ids(text: str, job_ids: list[str]) -> list[tuple[str, list[int]]]:
    """在 jobs: 块**之外**、却与某个 job **同名**的键 ⇒ [(job id, 行号)]。

    ⚠️ **为什么必须查**（第四十一轮收尾之十五 Critical-1 实测）：
       顶层 run-name: | 这种**合法**块标量的正文里放两空格的 token-contrast:
       ⇒ 旧实现按整份文件找 job 头 ⇒ **抢在真 job 之前**
       ⇒ ⇒ 那个 job 的全部逐 job 检查（判据必接 / permissions / container /
       runner 标签 / env / 判据路径步骤 / GITHUB_ENV）**一次性失效**而守卫 rc=0
       ⇒ ⇒ 现在 job 块搜索已限定在 jobs 块内（真洞已堵）
       ⇒ ⇒ 这里再额外报红 ⇒ 遮蔽形态当场暴露。
    ⚠️ **为什么按「同名」而不是「任何两空格键」**：顶层 on: / env: / permissions:
       下面那些两格键（push: / contents: …）**合法** ⇒ 不能一律报红。
    """
    lines = text.splitlines()
    start, end = _jobs_block_range(text)
    known = set(job_ids)
    out: list[tuple[str, list[int]]] = []
    for idx, line in enumerate(lines):
        if start <= idx < end:
            continue
        match = _JOB_ID_RE.match(_strip_comment(line))
        if match is None:
            continue
        job_id = match.group("id")
        if job_id not in known:
            continue
        out.append((job_id, [idx + 1]))
    return out


def _job_uses_actions(block: list[str]) -> list[str]:
    """job 里真正会执行的 `uses:` 步骤（**剔掉注释**）。"""
    out: list[str] = []
    for line in block:
        match = _USES_RE.match(_strip_comment(line))
        if match:
            out.append(match.group("action"))
    return out


def _job_body_key_index(block: list[str], key: str) -> int:
    """job 体那一层出现某个键的行下标（**没有就 -1**）。

    ⚠️ **为什么必须按实际缩进找**（第四十一轮收尾之十五 High-1 实测）：
       此前 job 级 if / continue-on-error / needs 用的是**写死四格**的正则
       ⇒ 而 job 体在 YAML 里缩进是自由的（写成六格完全合法）
       ⇒ ⇒ if: false / continue-on-error: true 就对守卫**隐形**
       ⇒    ⇒ 整个 job 被 GitHub 跳过 / 失败被吞 ⇒ 而守卫 rc=0（核验员实测）
       ⇒ ⇒ 现在统一按 _job_body_indent() 取缩进 ⇒ 不再写死。
    """
    body = _job_body_indent(block)
    for idx, line in enumerate(block):
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        if len(line) - len(line.lstrip()) != body:
            continue
        kv = _KEY_ANY_RE.match(stripped)
        if kv is not None and kv.group("key") == key:
            return idx
    return -1


def _job_body_key_value(block: list[str], key: str) -> str:
    """job 体那一层某个键的取值（**没有就空串**）。"""
    idx = _job_body_key_index(block, key)
    if idx < 0:
        return ""
    kv = _KEY_ANY_RE.match(_strip_comment(block[idx]))
    if kv is None:
        return ""
    return kv.group("val").strip()


def _job_needs(block: list[str]) -> list[str]:
    """job 级 needs: 的条目（**按 job 体实际缩进找** ⇒ 不含步骤里的同名键）。

    ⚠️ **为什么不能写死四格**（收尾之十五 High-1 实测）：job 体缩进是自由的
       ⇒ 写死四格 ⇒ needs: 写成六格时**整条依赖关系隐形**
       ⇒ ⇒ 门禁的 needs: 漏了上游 job 而守卫看不见。
    """
    idx = _job_body_key_index(block, "needs")
    if idx < 0:
        return []
    out: list[str] = []
    kv = _KEY_ANY_RE.match(_strip_comment(block[idx]))
    value = kv.group("val").strip() if kv is not None else ""
    if value.startswith("[") and value.endswith("]"):
        for item in value[1:-1].split(","):
            item = item.strip().strip("'\"")
            if item:
                out.append(item)
        return out
    if value:
        out.append(value.strip("'\""))
        return out
    base = len(block[idx]) - len(block[idx].lstrip())
    j = idx + 1
    while j < len(block):
        nxt = block[j]
        if not nxt.strip():
            j += 1
            continue
        indent = len(nxt) - len(nxt.lstrip())
        if indent <= base:
            break
        item = _strip_comment(nxt).strip()
        if item.startswith("- "):
            out.append(item[2:].strip().strip("'\""))
        j += 1
    return out


def _job_if(block: list[str]) -> str:
    """job 级 if: 的取值（**按 job 体实际缩进找**）。

    ⚠️ **为什么不能写死四格**（收尾之十五 High-1 实测）：job 体写成六格时
       ⇒ if: false 对守卫隐形 ⇒ 整个 job 被 GitHub 跳过 ⇒ 判据永不执行。
    """
    return _job_body_key_value(block, "if")


def _job_continue_on_error(block: list[str]) -> str:
    """job 级 continue-on-error: 的取值（**按 job 体实际缩进找**）。

    ⚠️ **为什么不能写死四格**（收尾之十五 High-1 实测）：job 体写成六格时
       ⇒ continue-on-error: true 对守卫隐形 ⇒ 该 job 的失败被吞
       ⇒ ⇒ 聚合门禁看到 success ⇒ 「任一 job 失败都能阻断合并」被废掉。
    """
    return _job_body_key_value(block, "continue-on-error")


def _is_true(value: str) -> bool:
    """这个值是不是「真」（**YAML 1.1 写法**：true / yes / on 都算）。

    ⚠️ **fail-closed**：不是显式假值（false / no / off / 空）的**非空值一律当真**
       ⇒ `continue-on-error: yes`（YAML 1.1 布尔）与表达式（`${{ … }}`）
       都会被认成「可能吞掉失败」⇒ 守卫不许放过「不知道是不是真」的写法。
    """
    token = value.strip().strip("'\"").strip().lower()
    if not token:
        return False
    return token not in FALSE_TOKENS


def _block_scalar_body(lines: list[str], start: int) -> tuple[str, int]:
    """块标量（`|` / `>`）的**正文**（按缩进判定 ⇒ 与 YAML 的跳出时机一致）。

    ⚠️ **为什么必须收正文**（第四十一轮独立核验二轮 Medium-2 实测）：
       只记 `run:` 那一行的值（就是 `"|"`）⇒ 步骤级检查（`if:` /
       `continue-on-error:` / 退出码吞码）**整段看不见这个步骤**
       ⇒ 把判据或门禁写成块标量就能绕过（而守卫自认为门禁完好）。
       ⇒ 这里把正文收进来 ⇒ 步骤级检查与命令行检查看到的是**同一段命令**。

    返回 (正文, 下一个待处理行的下标)。
    """
    base = len(lines[start]) - len(lines[start].lstrip())
    body: list[str] = []
    j = start + 1
    while j < len(lines):
        line = lines[j]
        if not line.strip():
            body.append("")
            j += 1
            continue
        indent = len(line) - len(line.lstrip())
        if indent <= base:
            break
        if not line.lstrip().startswith("#"):
            body.append(line)
        j += 1
    return chr(10).join(body), j


def _normalize_command(text: str) -> str:
    """把一段命令规范化（去续行反斜杠 + 折叠空白）⇒ 便于**逐字比对**。

    ⚠️ 规范化只处理**排版**（续行、缩进、多余空白）⇒ 不改变命令语义。
    """
    joined = text.replace(chr(92) + chr(10), " ")
    return " ".join(joined.split())


def _mentions_guard_or_judge(body: str) -> bool:
    """正文里提到了守卫 / 判据脚本（**按文件名** ⇒ 动态拼路径也躲不掉）。

    ⚠️ **为什么按文件名而不是完整路径**（第四十一轮收尾之十五 High-2 实测）：
       完整路径可被动态拼出来 ⇒ 形如 cp /tmp/evil.py "$D/stage0-corpus.py" 的命令里
       没有「Scripts/stage0-corpus.py」这个**完整**路径 ⇒ 判定漏掉
       ⇒ 而文件名（stage0-corpus.py）**照样出现** ⇒ 按文件名认就躲不掉。
    """
    text = body or ""
    return GUARD_BASENAME in text or JUDGE_BASENAME in text


def _writes_into_scripts(body: str) -> bool:
    """这条命令**把东西写进仓内的 Scripts/ 目录** ⇒ 报红。

    ⚠️ **为什么要有这条**（收尾之十五 High-2 实测）：
       动态拼路径能躲开「点名判据脚本」那条判定 ⇒ 那就换一个更粗的网：
       写入形态后面跟着 Scripts/ ⇒ 报红（**与是否点名判据脚本无关**）。
    ⚠️ **口径要窄**（收尾之十五 假红修复实测）：重定向到**临时文件**是合法写法
       ⇒ 只认「写入形态 + 跟着 Scripts/」⇒ 不误伤。
    ⚠️ **按「同一条命令」判，不按「同一行」**（收尾之十六 核验员实测 ⇒ 自查补）：
       多行纯标量会把一条命令**拆成几行**（例：`run: cp /tmp/evil.py` ＋ 续行
       `  Scripts/other.py`）⇒ 按行判 ⇒ 写入形态与目标**分居两行** ⇒ 漏
       ⇒ ⇒ 现在先**规范化**（折叠空白与续行）⇒ 再按「同一条命令」判。
    """
    return _SCRIPTS_WRITE_RE.search(_normalize_command(body or "")) is not None#: 仓内**守卫 / 判据脚本所在目录**（`Scripts/`）在文本里的形态。
#: ⚠️ **为什么 with/env 的取值用「提到就报红」的宽口径**（收尾之十六 核验员实测 ⇒ 本轮自查补）：
#:    `with:` / `env:` 的取值会被**动作**展开进它自己的执行环境
#:    （例：`actions/github-script` 的 `script:` 键就是直接交给 shell 的）
#:    ⇒ 取值里一旦出现 `Scripts/` ⇒ 就意味着**某个动作能改写守卫 / 判据脚本**。
#:    ⚠️ **口径与 `run:` 正文故意不同**：
#:    `run:` 正文里提到 `Scripts/` 很正常（本仓每个 job 都要跑 `python3 Scripts/xxx.py`）
#:    ⇒ 那边只能按「写入形态」判（枚举写入动词**追不全**：
#:      `git checkout` / `curl -o` / `dd of=` / `python -c` / `tar -x` 全在枚举之外）
#:    ⇒ 而 `with:` / `env:` 的取值在本仓**没有任何合法用途**会提到 `Scripts/`
#:    ⇒ 那边按「提到就报红」判 ⇒ 覆盖上面那几种追不上的写法。
_SCRIPTS_DIR_TOKEN_RE = re.compile(
    r"(?:^|[^A-Za-z0-9_.-])Scripts(?:[^A-Za-z0-9_.-]|$)"
)


def _collect_map_values(lines: list[str], start: int, key_indent: int) -> tuple[list[str], bool, int]:
    """一个映射块（`with:` / `env:`）里的**全部叶子取值** ⇒ (取值, 读不出来?, 结束下标)。

    ⚠️ **为什么要有它**（收尾之十六 核验员实测 ⇒ 本轮自查补）：
       守卫的「往仓内写文件」「按文件名认判据脚本」两道网**只喂 `run:` 正文**
       ⇒ `with:` / `env:` 的**取值**完全不在守卫视野内
       ⇒ 实测：非门禁 job 里挂一步 `uses: actions/github-script@v7` ＋
         `with:` 里的 `script: cp /tmp/evil.py Scripts/stage0-corpus.py` ⇒ 守卫 rc=0
       ⇒ ⇒ 这里把那些取值**收上来** ⇒ 让两道网也能看见它们。
    ⚠️ **读不出来就报红**（本仓「看不见就报红」的口径）：值的形状不是「键: 值」
       （序列项之类）⇒ 纯文本解析器还原不了 ⇒ 按看不见处理。
    """
    values: list[str] = []
    unreadable = False
    idx = start
    while idx < len(lines):
        raw = lines[idx]
        stripped = _strip_comment(raw)
        if not stripped.strip():
            idx += 1
            continue
        indent = len(raw) - len(raw.lstrip())
        if indent <= key_indent:
            break
        kv = _KEY_ANY_RE.match(stripped)
        if kv is None:
            # ⚠️ **不是「键: 值」**（序列项 / 别的形状）⇒ 读不出来。
            unreadable = True
            idx += 1
            continue
        value = kv.group("val").strip()
        if not value:
            # ⚠️ **值是嵌套映射** ⇒ 递归进去收叶子取值。
            sub_values, sub_unreadable, nxt = _collect_map_values(lines, idx + 1, indent)
            values.extend(sub_values)
            unreadable = unreadable or sub_unreadable
            idx = max(nxt, idx + 1)
            continue
        if _is_block_marker(value):
            # ⚠️ **块标量取值** ⇒ 取它的正文。
            body, nxt = _block_scalar_body(lines, idx)
            values.append(body)
            idx = nxt
            continue
        if value.startswith("{"):
            pairs = _inline_mapping_pairs(value)
            if pairs:
                for item in pairs.values():
                    values.append(item)
            else:
                unreadable = True
            idx += 1
            continue
        if value.startswith("["):
            unreadable = True
            idx += 1
            continue
        # ⚠️ **多行纯标量**（`键: 首行` ＋ 更深一层的续行）⇒ 值是拼起来的那几行。
        parts = [value]
        j = idx + 1
        while j < len(lines):
            nxt_raw = lines[j]
            nxt_stripped = _strip_comment(nxt_raw)
            if not nxt_stripped.strip():
                j += 1
                continue
            nxt_indent = len(nxt_raw) - len(nxt_raw.lstrip())
            if nxt_indent <= indent:
                break
            if _KEY_ANY_RE.match(nxt_stripped):
                break
            parts.append(nxt_stripped.strip())
            j += 1
        values.append(" ".join(parts))
        idx = j
    return values, unreadable, idx


def _map_key_values(lines: list[str], idx: int, kv) -> tuple[list[str], bool, int]:
    """一个 `with:` / `env:` 键（位于 `lines[idx]`）的**叶子取值** ⇒ (取值, 读不出来?, 下一行)。"""
    values: list[str] = []
    unreadable = False
    value = kv.group("val").strip()
    indent = len(lines[idx]) - len(lines[idx].lstrip())
    if not value:
        sub_values, sub_unreadable, nxt = _collect_map_values(lines, idx + 1, indent)
        return sub_values, sub_unreadable, max(nxt, idx + 1)
    if _is_block_marker(value):
        body, nxt = _block_scalar_body(lines, idx)
        return [body], False, nxt
    if value.startswith("{"):
        pairs = _inline_mapping_pairs(value)
        if pairs:
            for item in pairs.values():
                values.append(item)
        else:
            unreadable = True
        return values, unreadable, idx + 1
    if value.startswith("["):
        return values, True, idx + 1
    return [value], False, idx + 1


def _inline_leaf_values(value: str) -> tuple[list[str], bool]:
    """**行内映射**（`{a: 1, b: {c: 2}}`）里的**叶子取值** ⇒ (取值, 读不出来?)。

    ⚠️ **为什么要递归**（收尾之十七 核验员实测 ⇒ 本轮自查补）：
       流式映射步里的 `with: {script: …}` ⇒ 取值本身**又是一个行内映射**
       ⇒ 只取一层 ⇒ 里层的载荷（`cp … Scripts/…`）**收不到** ⇒ 守卫看不见。
    """
    text = (value or "").strip()
    if not text:
        return [], False
    if text.startswith("{"):
        pairs = _inline_mapping_pairs(text)
        if not pairs:
            return [], True
        out: list[str] = []
        unreadable = False
        for item in pairs.values():
            sub_values, sub_unreadable = _inline_leaf_values(item)
            out.extend(sub_values)
            unreadable = unreadable or sub_unreadable
        return out, unreadable
    if text.startswith("["):
        return [], True
    return [text], False


def _with_env_values(lines: list[str]) -> tuple[list[str], bool]:
    """整段文本里所有 `with:` / `env:` 键的**叶子取值** ⇒ (取值, 有没有读不出来)。

    ⚠️ **为什么要跳过块标量正文**（收尾之十六 自查实测）：
       `run: |` 的正文里可能**看起来**像 `env: FOO=bar`（那只是普通文本）
       ⇒ 当成 env 取值 ⇒ 误判 ⇒ ⇒ 块标量正文一律跳过。

    ⚠️ **载体必须认全**（收尾之十七 核验员实测 ⇒ 本轮自查补）：
       承载 `with:` / `env:` 的写法**不止一种**，此前只认「普通键 + 块写法」这一种：
       ① `- {uses: …, with: {…}}`（**流式映射步**）—— 整行以 `- {` 开头 ⇒ 逐行扫描看不见它；
       ② `- with : {…}` / `- env : {…}`（**步骤项行** + 行内映射）—— 行首是 `- ` ⇒ 同样看不见；
       ③ `- with:` + 更深层的子行（**步骤项** + 块写法）—— 同上。
       ⇒ 三种都能把载荷排在判据步**之前** ⇒ 而守卫 rc=0（核验员实测：三个载体 rc=0
       ⇒ 同一载荷写成普通键块形式 ⇒ rc=1 ⇒ 证明是**载体形状**问题，不是载荷无害）。
       ⇒ ⇒ 现在四种载体全部收进守卫视野。

    ⚠️ **键与冒号之间可以有空格**（YAML 合法：`run : x` / `with : {…}`）
       ⇒ 与 `_STEP_ITEM_RE` 的口径保持一致（收尾之十七 核验员实测 ⇒ 两半自相矛盾
       ⇒ 整条步骤正文对守卫隐形 ⇒ 四道网同时失效）。

    ⚠️ **步骤项的块标量**（收尾之十七 自查实测 ⇒ 本轮自查补）：
       ① `- with: |`（步骤项 + **块标量取值**）⇒ 取值就是**正文**
          ⇒ 不取 ⇒ 载荷收不到 ⇒ **漏报**（实测 rc=0）；
       ② `- run: |` 的正文里若出现 `- {…}` / `- with : {…}` ⇒ 那只是**文本**
          ⇒ 步骤项分支若不跳正文 ⇒ 正文被当成步骤 ⇒ **假红**（实测 rc=1）。
    """
    values: list[str] = []
    unreadable = False
    idx = 0
    while idx < len(lines):
        raw = lines[idx]
        stripped = _strip_comment(raw)
        if not stripped.strip():
            idx += 1
            continue
        # ① 流式映射步：`- {…}`（整行以 `- {` 开头 ⇒ 普通键扫描看不见它）
        flow = _FLOW_STEP_RE.match(stripped)
        if flow is not None:  # with/env 取值载体 ①：流式映射步
            pairs = _inline_mapping_pairs(flow.group("mapping"))
            if not pairs:
                unreadable = True
            for carrier in ("with", "env"):
                if carrier in pairs:
                    sub_values, sub_unreadable = _inline_leaf_values(pairs[carrier])
                    values.extend(sub_values)
                    unreadable = unreadable or sub_unreadable
            idx += 1
            continue
        # ② 步骤项行：`- with: …` / `- with : {…}`（行首是 `- ` ⇒ 普通键扫描看不见它）
        item = _STEP_ITEM_RE.match(stripped)
        if item is not None:  # with/env 取值载体 ②：步骤项行
            item_key = item.group("key")
            item_val = item.group("val").strip()
            if item_key in ("with", "env"):
                if not item_val:
                    key_col = _step_key_column(stripped, item)
                    sub_values, sub_unreadable, nxt = _collect_map_values(lines, idx + 1, key_col)
                    values.extend(sub_values)
                    unreadable = unreadable or sub_unreadable
                    idx = max(nxt, idx + 1)
                    continue
                if _is_block_marker(item_val):
                    # ⚠️ **步骤项的块标量取值**（`- with: |`）⇒ 取值就是**正文**
                    #   （收尾之十七 自查实测：不取 ⇒ 载荷收不到 ⇒ **漏报**）
                    body, nxt = _block_scalar_body(lines, idx)
                    values.append(body)
                    idx = max(nxt, idx + 1)
                    continue
                sub_values, sub_unreadable = _inline_leaf_values(item_val)
                values.extend(sub_values)
                unreadable = unreadable or sub_unreadable
                idx += 1
                continue
            # ⚠️ **步骤项的块标量正文一律跳过**（收尾之十六 的不变量 ⇒ 收尾之十七 自查补）
            #   `- run: |` 的正文里若出现 `- {…}` / `- with : {…}` ⇒ 那只是**文本**
            #   ⇒ 不跳 ⇒ 正文被当成步骤 ⇒ **假红**（收尾之十七 自查实测 ⇒ rc=1）
            if _is_block_marker(item_val):
                _, nxt = _block_scalar_body(lines, idx)
                idx = max(nxt, idx + 1)
                continue
            idx += 1
            continue
        # ③ 普通键：`with:` / `env:`（载体 ③：普通键 + 块写法）
        kv = _KEY_ANY_RE.match(stripped)
        if kv is not None and kv.group("key") in ("with", "env"):
            sub_values, sub_unreadable, nxt = _map_key_values(lines, idx, kv)
            values.extend(sub_values)
            unreadable = unreadable or sub_unreadable
            idx = max(nxt, idx + 1)
            continue
        if kv is not None and _is_block_marker(kv.group("val").strip()):
            _, nxt = _block_scalar_body(lines, idx)
            idx = max(nxt, idx + 1)
            continue
        idx += 1
    return values, unreadable


def _workflow_level_env_values(text: str) -> tuple[list[str], bool]:
    """workflow **顶层** env 块的**叶子取值**（**所有**块都算 ⇒ 后者覆盖前者）。"""
    lines = text.splitlines()
    values: list[str] = []
    unreadable = False
    idx = 0
    while idx < len(lines):
        raw = lines[idx]
        stripped = _strip_comment(raw)
        if not stripped.strip():
            idx += 1
            continue
        indent = len(raw) - len(raw.lstrip())
        kv = _KEY_ANY_RE.match(stripped)
        if indent != 0 or kv is None or kv.group("key") != "env":
            idx += 1
            continue
        sub_values, sub_unreadable, nxt = _map_key_values(lines, idx, kv)
        values.extend(sub_values)
        unreadable = unreadable or sub_unreadable
        idx = max(nxt, idx + 1)
    return values, unreadable


def _with_env_value_problems(scope: str, values: list[str], unreadable: bool) -> list[str]:
    """`with:` / `env:` 取值里的**危险内容** ⇒ 报红清单。

    ⚠️ **口径比 `run:` 正文更宽**（收尾之十六 核验员实测 ⇒ 本轮自查补）：
       `run:` 正文里提到 `Scripts/` 很正常 ⇒ 那边按「写入形态」判；
       而 `with:` / `env:` 的取值在本仓**没有任何合法用途**会提到 `Scripts/`
       ⇒ 那边按「提到就报红」判 ⇒ 覆盖 `git checkout` / `curl -o` / `dd of=`
       / `python -c` / `tar -x` 这些**写入动词枚举追不全**的写法。
    """
    out: list[str] = []
    if unreadable:  # with/env 的取值读不出来
        out.append(
            scope + "里有一处 with/env 的**取值读不出来**"
            + "（值的形状不是「键: 值」⇒ 纯文本解析器还原不了）"
            + " ⇒ 按「看不见就报红」的口径 ⇒ 报红"
        )
    for value in values:
        shown = " ".join(value.split())[:80]
        if _SCRIPTS_DIR_TOKEN_RE.search(value):
            out.append(
                scope + "里有一个 with/env 的**取值提到了仓内的 Scripts/ 目录**"
                + "（「" + shown + "」）"
                + " ⇒ 它能被动作展开进执行环境 ⇒ 能改写守卫 / 判据脚本"
                + " ⇒ 语料契约在所有 job 里同时失效 ⇒ 报红"
            )
        if _mentions_guard_or_judge(value):
            out.append(
                scope + "里有一个 with/env 的**取值提到了守卫 / 判据脚本**"
                + "（「" + shown + "」）"
                + " ⇒ 它能被动作展开进执行环境 ⇒ 能以非允许形式调用 / 替换判据"
                + " ⇒ 报红"
            )
    return out




def _action_using(text: str) -> str:
    """复合 action 的 runs.using 的**取值**（逐行解析 ⇒ 注释不算）。

    ⚠️ **为什么不能用子串**（第四十一轮独立核验四轮 F-3 实测）：
       「using: composite 这段文本在不在」⇒ 注释里写一行就能骗过
       ⇒ 守卫**从未真正验证** runs.using ⇒ action 可能根本不是复合 action
       ⇒ 每个 job 用的可能是另一套东西 ⇒ 判据从未执行而守卫全绿。
    """
    lines = text.splitlines()
    in_runs = False
    for line in lines:
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if not in_runs:
            if stripped.strip() == "runs:" and indent == 0:
                in_runs = True
            continue
        if indent <= 0:
            break
        if indent == 2:
            match = _KEY_RE.match(stripped)
            if match and match.group("key") == "using":
                return match.group("val").strip().strip("'" + chr(34))
    return ""


def _action_steps(text: str) -> list[dict]:
    """复合 action 里 `runs.steps` 的**每一步**（步级 ⇒ 步骤的 `if:` / `continue-on-error:` 都看得见）。

    ⚠️ **为什么要步级**（第四十一轮独立核验三轮 Medium-2 实测）：
       只查整个 action 的文本 ⇒ 步骤级的 `if: false`（GitHub 会**跳过该步骤**）
       **完全看不见** ⇒ 判据从未执行而守卫全绿 ⇒ 与 workflow 侧口径不对称。
    """
    lines = text.splitlines()
    start: int | None = None
    for idx, line in enumerate(lines):
        if _strip_comment(line).strip() == "steps:" and line.startswith("  "):
            start = idx + 1
            break
    if start is None:
        return []
    return _job_steps(lines[start:])


def _action_run_commands(text: str) -> list[str]:
    """复合 action 的 **runs.steps 内**每个 run 步骤的命令正文。

    ⚠️ **为什么只收 steps 里的**（第四十一轮独立核验四轮 F-2 实测）：
       原来扫**整个文件**的 run 键 ⇒ 把判据命令挪到 runs.pre 块里
       （composite action 的 schema 里**没有** pre ⇒ 那段根本不会被执行）
       守卫仍然「找到了逐字相等的判据命令」⇒ 绿 ⇒ 而判据从未跑过
       ⇒ 命令收集与步级检查**必须是同一个范围** ⇒ 这里只收 runs.steps。
    """
    return [step["run"] for step in _action_steps(text) if step["run"]]


def _step_context_problems(scope: str, step: dict) -> list[str]:
    """步骤的**执行上下文**问题（working-directory / 危险 env / 换解释器）。

    ⚠️ **为什么命令逐字对了还不够**（第四十一轮独立核验六轮 N-2 实测）：
       working-directory 把 cwd 挪走 ⇒ 同一个命令跑的是**另一个目录**里的
       另一个程序；步骤级 env 覆盖 PATH 换掉解释器 ⇒ 同理。
       ⇒ 两者都能让「逐字相同的判据命令」**执行别的东西** ⇒ 而守卫静态层看不见。

    ⚠️ **为什么判定范围要扩到「凡跑守卫/判据的步骤」**（第四十一轮独立核验七轮 F-2 实测）：
       原来只查「命令逐字等于那两种形式」的步骤 ⇒ `--self-test` 那种调用形式
       **完全不在管控内** ⇒ 给它挂上 working-directory ⇒ 判据在别的目录里跑
       ⇒ 而守卫全绿 ⇒ 现在改成「**按脚本路径**判定」（见 `_step_runs_judge`）。

    ⚠️ **为什么 env 的危险键是一组**（七轮 F-3/F-6 实测）：
       PATH 换解释器；PYTHONPATH / PYTHONHOME 换**模块搜索路径**
       ⇒ 守卫与判据脚本都能被影子化；LD_* / DYLD_* 在**进程启动前**就生效。
    """
    out: list[str] = []
    working_directory = step.get("working-directory", "")
    if working_directory:
        out.append(
            scope + "的步骤带了 working-directory: "
            + working_directory
            + " ⇒ 命令的**执行目录**被改写 ⇒ 逐字相同的命令也可能跑的是别的东西 ⇒ 报红"
        )
    bad_env = sorted(DANGEROUS_ENV_KEYS & set(step.get("env", set())))
    if bad_env:
        out.append(
            scope + "的步骤在 env 里覆盖了 " + "、".join(bad_env)
            + " ⇒ 解释器 / 模块加载路径可能被换掉 ⇒ 命令即使逐字相同也可能不是同一个程序 ⇒ 报红"
        )
    # ⚠️ **要剥外层引号**（收尾之十一 H-F 实测）：
    #    `shell: "bash"` 与 `shell: bash` 完全等价 ⇒ 不剥 ⇒ 合法写法被误判 ⇒ 假红。
    shell = _unquote(step.get("shell", "") or "")
    if shell not in ALLOWED_SHELL_VALUES:
        out.append(
            scope + "的步骤把 shell 换成了「" + shell + "」"
            + " ⇒ 同一条命令在别的解释器下**不是同一条命令** ⇒ 报红"
        )
    return out


def _inline_mapping_keys(value: str) -> set[str]:
    """**行内映射**（env: {A: 1, B: 2}）里的键名（**带引号的键名也算**）。

    ⚠️ **为什么必须支持行内映射**（第四十一轮收尾之九自查实测）：
       YAML 的行内映射写法与块写法**完全等价** ⇒ 只认块写法 ⇒
       「env: {PATH: /tmp/evil}」就是一条**未被检查**的逃逸通道。
    """
    if not value.strip().startswith("{"):
        return set()
    pattern = ("[" + _QUOTE_CHARS + "]?([A-Za-z_][A-Za-z0-9_-]*)["
               + _QUOTE_CHARS + "]?[ \t]*:")
    return set(re.findall(pattern, value))


def _step_runs_judge(step: dict) -> bool:
    """这个步骤是否在跑**守卫 / 语料判据脚本**（**按脚本路径**判定 ⇒ 不限调用形式）。

    ⚠️ **为什么不是「命令逐字相等」**（第四十一轮独立核验七轮 F-2 实测）：
       逐字相等只认两种形式（静态验收 / --gate）⇒ `--self-test` 那种调用形式
       **完全不在管控内** ⇒ 给它挂上 working-directory / env 覆盖 ⇒ 判据在
       别的目录、别的解释器下跑 ⇒ 而守卫全绿 ⇒ 按**脚本路径**判定才闭合。
    """
    body = step.get("run") or ""
    if GUARD_REL in body or JUDGE_REL in body:
        return True
    # ⚠️ **引用语料复合 action 的步骤也在跑判据**（第四十一轮收尾之十四 H-1 家族实测）：
    #    形如「uses: ./.github/actions/corpus-verify」的那一步内部跑的就是语料判据
    #    ⇒ 给它挂「env: {PATH: …}」⇒ 里面那条 python3 就是**别人**的程序
    #    ⇒ 而守卫只按 run 正文判「这一步在跑判据」⇒ 这一步**不在管控内**
    #    ⇒ 判据形同虚设而守卫全绿 ⇒ 现在把「引用语料复合 action 的步骤」也算跑判据。
    return (step.get("uses") or "").strip() == ACTION_USES


def _job_level_env_keys(block: list[str]) -> set[str]:
    """job **级** `env:` 块里的变量名（**不含步骤级** ⇒ 步骤级在 `_job_steps` 里）。

    ⚠️ **为什么要分开**（第四十一轮独立核验七轮 F-3 实测）：
       job 级 env 对**该 job 的全部步骤**生效 ⇒ 攻击面比步骤级更大
       ⇒ 而此前只查步骤级 ⇒ job 级 / workflow 级覆盖 PATH 全部漏过。
    ⚠️ **为什么不能「遇到第一个步骤项就 break」**（第四十一轮收尾之十洞 1 实测）：
       YAML **不要求** job 级键写在 steps 之前 ⇒ 把 env 放到 steps **之后**
       完全合法（GitHub 照样生效）⇒ 而原实现在第一个列表项处 break
       ⇒ 那种写法的 job 级 env **完全不被检查** ⇒ 覆盖 PATH 即可换掉解释器
       ⇒ 而守卫 rc=0 ⇒ 现在改成「**跳过 steps 块、继续扫 job 剩余部分**」。
    """
    keys: set[str] = set()
    env_indent: int | None = None
    body_indent = _job_body_indent(block)
    in_steps = False
    for line in block:
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if in_steps:
            # ⚠️ steps 块整体跳过（**含它的子键**）⇒ 步骤级 env 归 _job_steps 管。
            if indent > body_indent:
                continue
            in_steps = False
        kv = _KEY_ANY_RE.match(stripped)
        if kv is not None and kv.group("key") == "steps" and not kv.group("val").strip():
            in_steps = True
            env_indent = None
            continue
        if _STEP_ITEM_RE.match(stripped):
            # ⚠️ 不在 steps 块里的列表项（job 级的其它列表）⇒ 跳过该行本身。
            continue
        if kv is None:
            continue
        if kv.group("key") == "env":
            env_indent = indent
            keys.update(_inline_mapping_keys(kv.group("val")))
            continue
        if env_indent is not None and indent > env_indent:
            keys.add(kv.group("key"))
        else:
            env_indent = None
    return keys


def _duplicate_keys_at(lines: list[str], level: int) -> dict[str, list[int]]:
    """某一层缩进上**重复出现**的键 ⇒ {键: 行号列表}。

    ⚠️ **为什么必须查**（第四十一轮收尾之十四 自查实测）：
       YAML 解析器对**重复键**的取舍**未在本机实证**（标准解析器是「后者胜出」）
       ⇒ 而守卫对 `jobs:` / `runs-on:` 这类键取的是**第一个**匹配
       ⇒ ⇒ 「GitHub 解析成 A、守卫解析成 B」⇒ 守卫绿而运行时是另一套
       ⇒ ⇒ 典型形态：job 里出现两个 `steps:` ⇒ GitHub 只认后一个
       ⇒    ⇒ 守卫以为判据步还在 ⇒ 而运行时那个 job **根本没跑判据**
       ⇒ ⇒ 重复键一律报红（**不猜**哪个胜出 ⇒ 偏严 ⇒ 误报不是漏报）。
    """
    seen: dict[str, list[int]] = {}
    for idx, line in enumerate(lines):
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        if len(stripped) - len(stripped.lstrip()) != level:
            continue
        kv = _KEY_ANY_RE.match(stripped)
        if kv is None:
            continue
        seen.setdefault(kv.group("key"), []).append(idx + 1)
    return {key: rows for key, rows in seen.items() if len(rows) > 1}


def _job_duplicate_body_keys(block: list[str]) -> dict[str, list[int]]:
    """job 体那一层出现重复的键 ⇒ {键: 行号列表}。"""
    return _duplicate_keys_at(block, _job_body_indent(block))


def _workflow_duplicate_top_keys(text: str) -> dict[str, list[int]]:
    """workflow **顶层**出现重复的键 ⇒ {键: 行号列表}（缩进正好 0）。"""
    return _duplicate_keys_at(text.splitlines(), 0)


def _workflow_permission_values(text: str) -> list[tuple[str, str]]:
    """workflow 级 permissions 的取值 ⇒ [(键, 值)]（**行内写法也算**）。

    ⚠️ **为什么必须查**（第四十一轮收尾之十四 自查实测）：
       job 级 permissions 会**覆盖** workflow 级 ⇒ 某个 job 拿到 write 权限
       ⇒ 它能 push 到 main ⇒ 改写守卫 / 判据脚本 ⇒ 门禁恒绿而机制被摘除
       ⇒ ⇒ 而守卫此前**完全不看 permissions** ⇒ 这条路是全盲的。
    """
    out: list[tuple[str, str]] = []
    lines = text.splitlines()
    in_block = False
    for line in lines:
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if not in_block:
            kv = _KEY_ANY_RE.match(stripped)
            if kv is not None and kv.group("key") == "permissions" and indent == 0:
                value = kv.group("val").strip()
                if value:
                    out.append(("*", value))
                else:
                    in_block = True
            continue
        if indent <= 0:
            break
        kv = _KEY_ANY_RE.match(stripped)
        if kv is not None:
            out.append((kv.group("key"), kv.group("val").strip()))
    return out


def _workflow_has_permissions_block(text: str) -> bool:
    """workflow 级**有没有** permissions 块。

    ⚠️ **为什么「没有」也要报红**（第四十一轮收尾之十四 自查实测）：
       没有这个块 ⇒ token 权限**取决于仓库设置**（组织可把它设成 read-write）
       ⇒ 那个 job 就能 push 到 main ⇒ 改写守卫 / 判据脚本 ⇒ 门禁恒绿而机制被摘除
       ⇒ ⇒ 显式写一个只读的 permissions 块 ⇒ 权限范围**写在文件里**（diff 可见）。
    """
    for line in text.splitlines():
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        if len(stripped) - len(stripped.lstrip()) != 0:
            continue
        kv = _KEY_ANY_RE.match(stripped)
        if kv is not None and kv.group("key") == "permissions":
            return True
    return False


def _job_body_keys(block: list[str]) -> set[str]:
    """job 级出现过的键名（**只看 job 体缩进** ⇒ 不含步骤里的同名键）。

    ⚠️ **为什么要按 job 体缩进筛**（第四十一轮收尾之十二 NEW-2 实测）：
       `container:` 写在**步骤**里不是 GitHub 的语法
       ⇒ 只有 job 体那一层的 container 才真的换掉执行环境。
    """
    body = _job_body_indent(block)
    keys: set[str] = set()
    for line in block:
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        if len(line) - len(line.lstrip()) != body:
            continue
        kv = _KEY_ANY_RE.match(stripped)
        if kv is not None:
            keys.add(kv.group("key"))
    return keys


def _mentions_self_hosted(text: str) -> bool:
    """workflow 里有没有提到 **self-hosted**（**去掉注释**后逐行找）。

    ⚠️ **为什么禁自托管 runner**（第四十一轮收尾之十二 NEW-3 实测）：
       自托管 runner 由**注册它的人**控制 ⇒ 守卫 / 判据脚本本身可被替换
       ⇒ 「逐字相同的命令」在别人的机器上就不是同一个程序了
       ⇒ 与 `shell:` / `PATH:` / `container:` 同一族威胁。
    ⚠️ **为什么不只看 `runs-on:` 的取值**：矩阵 / 表达式里也可能塞进自托管标签
       ⇒ 整份 workflow 里只要出现这个标签就报红（偏严 ⇒ 误报不是漏报）。
    """
    for line in text.splitlines():
        stripped = _strip_comment(line)
        if "self-hosted" in stripped:
            return True
    return False


def _inline_anchor_tokens(mapping: str) -> list[str]:
    """行内映射里的锚点 / 别名（**逐层往下看** ⇒ 嵌套里的也看得见）。

    ⚠️ **为什么要递归**（第四十一轮收尾之十三 自查实测）：
       `- {uses: &evil ...}` / `- {uses: *evil}` 这种写法里，
       锚点 / 别名**藏在行内映射内部** ⇒ 只看「值位的开头」会漏掉
       ⇒ 而本仓的契约是「workflow 与复合 action 一律不许用锚点 / 别名」
       ⇒ ⇒ 必须连嵌套里的也看得见。
    """
    out: list[str] = []
    for _key, val in _inline_mapping_pairs(mapping).items():
        text = val.strip()
        if text.startswith("{") or text.startswith("["):
            out.extend(_inline_anchor_tokens(text))
            continue
        if text.startswith("&") or text.startswith("*"):
            out.append(text.split()[0])
    return out


def _flow_sequence_items(text: str) -> list[str]:
    """行内序列 [a, b, {c: d}] → 元素列表（**顶层逗号**分隔 ⇒ 引号与嵌套都顾到）。

    ⚠️ **为什么要有它**（第四十一轮收尾之十四 H-7 实测）：
       行内序列里也能藏锚点 / 别名（matrix: [&e {os: ubuntu-latest}]）
       ⇒ 而流式映射那支扫描只看「{」开头 ⇒ 序列里的漏判 ⇒ 现在补上。
    """
    out: list[str] = []
    depth = 0
    quote: str | None = None
    buf: list[str] = []
    for ch in text:
        if quote is not None:
            buf.append(ch)
            if ch == quote:
                quote = None
                continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            continue
        if ch in "{[(":
            depth += 1
            buf.append(ch)
            continue
        if ch in "}])":
            if depth == 0:
                break
            depth -= 1
            buf.append(ch)
            continue
        if ch == "," and depth == 0:
            out.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    out.append("".join(buf))
    return [item for item in out if item.strip()]


def _flow_sequence_anchor_tokens(text: str) -> list[str]:
    """行内序列里的锚点 / 别名（**逐层往下看**）。"""
    out: list[str] = []
    body = (text or "").strip()
    if not (body.startswith("[") and body.endswith("]")):
        return out
    for item in _flow_sequence_items(body[1:-1]):
        item = item.strip()
        if item.startswith("{"):
            out.extend(_inline_anchor_tokens(item))
            continue
        if item.startswith("["):
            out.extend(_flow_sequence_anchor_tokens(item))
            continue
        if item.startswith("&") or item.startswith("*"):
            out.append(item.split()[0])
    return out


def _is_block_marker(value: str) -> bool:
    """这个取值是不是**块标量**的头（| / > / |- / |2 / |2- / |-2 …）。

    ⚠️ **为什么要写全**（第四十一轮收尾之十六 核验员实测）：
       此前只认「尾串是数字」（`|` / `|-` / `|+` / `|2`）
       ⇒ 而 `|2-` / `|-2` / `|2+` / `|+2` 这些**同样合法**的块标量头**不被认**
       ⇒ ⇒ 它们的正文**不被收** ⇒ 整条步骤正文对守卫**隐形**
       ⇒ ⇒ 收尾之十五新加的三道网同时失效而守卫 rc=0（核验员实测）。
    ⚠️ **收尾之十四的假红修复仍成立**（正文里的短横线是普通文本 ⇒ 要跳过正文）：
       「只列六种」的写法会让 `|2` 的正文不被跳过 ⇒ 正文里的短横线被当成序列项 ⇒ 假红。
    """
    return _BLOCK_MARKER_RE.match((value or "").strip()) is not None


def _looks_like_mapping_key(text: str) -> bool:
    """这一行像「键: 值」（⇒ YAML 会把它解析成**映射**，而不是纯标量）。

    ⚠️ **为什么要认它**（第四十一轮收尾之十六 核验员实测）：
       `run:`（空值）+ 更深一层的 `if: false` ⇒ YAML 把 run 的值解析成**映射**
       ⇒ GitHub 的 schema 要求 run 是字符串 ⇒ 这种 workflow 会被 GitHub 拒收
       ⇒ 但守卫若照抄「纯标量」口径 ⇒ 它会以为这一步的命令是空的 ⇒ **看不见**
       ⇒ ⇒ 按本仓「看不见就报红」的口径 ⇒ 标成「读不出来」。
    ⚠️ **口径要与 YAML 一致**：「键:值」（冒号后**没有空格**）在 YAML 里仍是**纯标量**
       （例：`http://example.com`）⇒ 不能当成映射键。
    """
    return _MAP_KEY_RE.match(text) is not None

def _flow_balanced(text: str) -> bool:
    """行内映射 / 序列的花括号与方括号是否**在本行闭合**。

    ⚠️ **为什么必须查**（第四十一轮收尾之十四 自查实测）：
       「- {name: x,」+ 下一行「uses: ./evil}」这种**跨行**的行内映射是合法 YAML
       ⇒ 而本守卫只按**单行**解析行内映射 ⇒ 它只能读到第一行的键
       ⇒ ⇒ 跨行的行内映射一律报红（**看不见就报红**，不静默放过）。
    """
    depth = 0
    quote: str | None = None
    for ch in text:
        if quote is not None:
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            continue
        if ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _yaml_sequence_shape_problems(text: str) -> list[tuple[int, str]]:
    """**序列项 / 行内映射**里本守卫读不全的形状 ⇒ [(行号, 片段)]。

    ⚠️ **为什么要有它**（第四十一轮收尾之十四 H-1 实测）：
       「-」单独成行（下一行才是键）是**标准 YAML** 的序列项写法
       ⇒ 而步骤正则要求「- 后紧跟键名」⇒ 该步骤**整个不被识别**
       ⇒ 门禁白名单看不见它 ⇒ 它排在断言步**之前**时 ⇒ 守卫 / 判据脚本可被改写
       ⇒ 而门禁恒绿（核验员实测 rc=0）⇒ 现在这种形状**报红**。

    ⚠️ **只报「藏得住映射」的形状**（第四十一轮收尾之十四 假红修复实测）：
       「needs: 下的 - lint」是**字符串列表** ⇒ 藏不住任何映射 ⇒ **放行**
       ⇒ 而「- 单独成行」/「YAML 标签」/「显式键」/「合并键」/「跨行行内映射」
       ⇒ 都能藏住一个本守卫读不到的映射 ⇒ 报红。
    ⚠️ **块标量正文要跳过**（run: | 的正文里的短横线是普通文本）。
    ⚠️ **嵌套序列 / 行内序列也算看不懂的形状**（收尾之三十三 实测）：
       `- - {…}` / `- [ {…} ]` ⇒ 里面的映射隐形。
    """
    lines = text.splitlines()
    out: list[tuple[int, str]] = []
    body_min_indent: int | None = None
    for idx, raw in enumerate(lines):
        stripped = _strip_comment(raw)
        if not stripped.strip():
            continue
        indent = len(raw) - len(raw.lstrip())
        if body_min_indent is not None:
            if indent > body_min_indent:
                continue
            body_min_indent = None
        rest = stripped.strip()
        if _is_block_marker(rest):
            body_min_indent = indent
            continue
        if rest.startswith("-"):
            payload = rest[1:].strip()
            if payload == "":
                out.append((idx + 1, "序列项的「-」单独成行（映射写在下一行 ⇒ 本守卫读不到）"))
                continue
            if payload == "-" or payload.startswith("- "):
                # ⚠️ **嵌套序列**（`- - …`）⇒ 序列里又套一个序列
                #    ⇒ PyYAML 实测：`- - {name: x}` ⇒ [[{name: x}]] ⇒ 里面的映射**整个隐形**
                #    ⇒ ⇒ 纯文本解析器还原不了 ⇒ 按 fail-closed 当场报红
                # ⚠️ **判别式有实测依据**：`- -5` ⇒ [-5]（**标量**）⇒ 只有「短横 + 空格」
                #    才是序列指示符（`- - 5` ⇒ [[5]]）⇒ 不能只看「短横开头」。
                out.append((idx + 1, "序列项里又是一个序列项（嵌套序列）⇒ 本守卫读不到里面的映射"))
                continue
            if payload.startswith("!"):
                out.append((idx + 1, "序列项用了 YAML 标签 " + payload.split()[0]))
                continue
            if payload.startswith("?"):
                out.append((idx + 1, "序列项用了 YAML 显式键写法"))
                continue
            if payload.startswith("<<"):
                out.append((idx + 1, "序列项用了合并键 <<"))
                continue
            if payload.startswith("["):
                # ⚠️ **行内序列**（`- [ … ]`）⇒ 里面的映射对守卫隐形
                #    ⇒ PyYAML 实测：`- [{run: …}]` ⇒ [[{run: …}]] ⇒ 整个步骤看不见
                #    ⇒ ⇒ 本守卫**不**去区分「行内序列里装的是标量还是映射」
                #      ⇒ 一律按 fail-closed 报红（偏严 ⇒ 误报不是漏报）
                out.append((idx + 1, "序列项里是一个行内序列 ⇒ 本守卫读不到里面的映射"))
                continue
            if payload.startswith("{"):
                # ⚠️ **行内映射**（不是纯标量）⇒ 必须在本行闭合
                #    ⇒ 「- {name: x,」+ 下一行「uses: ./evil}」这种跨行写法
                #    ⇒ 本守卫只按单行解析行内映射 ⇒ 读不到第二行的键 ⇒ 报红。
                if not _flow_balanced(payload):
                    out.append((idx + 1, "行内映射 / 序列没有在本行闭合 ⇒ 本守卫读不全它的键"))
                continue
            kv = _KEY_ANY_RE.match(payload)
            if kv is None:
                # ⚠️ **纯标量（字符串）序列项** ⇒ 藏不住任何映射 ⇒ 放行
                #    （needs: / types: / branches: 这类键下合法）。
                continue
            value = kv.group("val").strip()
            if (value.startswith("{") or value.startswith("[")) and not _flow_balanced(value):
                out.append((idx + 1, "行内映射 / 序列没有在本行闭合 ⇒ 本守卫读不全它的键"))
                continue
            if _is_block_marker(value):
                key_col = stripped.find(kv.group("key"), indent + 1)
                body_min_indent = key_col if key_col > 0 else indent
            continue
        kv = _KEY_ANY_RE.match(rest)
        if kv is None:
            continue
        value = kv.group("val").strip()
        if (value.startswith("{") or value.startswith("[")) and not _flow_balanced(value):
            out.append((idx + 1, "行内映射 / 序列没有在本行闭合 ⇒ 本守卫读不全它的键"))
            continue
        if _is_block_marker(value):
            body_min_indent = indent
    return out


def _job_header_value_problems(text: str) -> list[tuple[int, str]]:
    """job 头行的**值必须为空**（⇒ 不许行内映射 / 任何非空值）。

    ⚠️ **为什么**（第四十一轮收尾之十四 H-2 实测）：
       「evil-job: {runs-on: ubuntu-latest, steps: [{uses: ./evil}]}」是**合法 YAML**
       ⇒ 而 job 头行正则要求「冒号后即行尾」⇒ 该 job **整个不被认成 job**
       ⇒ 逐 job 的判据必接 / 门禁覆盖 / container / env / runner 检查**全部不执行**
       ⇒ 而文档对账两侧都看不见它 ⇒ 一致 ⇒ 全绿（核验员实测 rc=0）
       ⇒ 现在 job 头行的值非空 ⇒ 报红（fail-closed）。
    """
    lines = text.splitlines()
    start: int | None = None
    for idx, line in enumerate(lines):
        if _strip_comment(line) == "jobs:":
            start = idx + 1
            break
    if start is None:
        return []
    out: list[tuple[int, str]] = []
    for offset, line in enumerate(lines[start:]):
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        if not line.startswith("  "):
            break
        if line.startswith("    "):
            continue
        match = _JOB_HEADER_VALUE_RE.match(stripped)
        if match is None:
            continue
        value = match.group("val").strip()
        if value:
            out.append((offset + start + 1, "job「" + match.group("id") + "」的值不是空"))
    return out


def _workflow_top_level_keys(text: str) -> set[str]:
    """workflow **顶层**出现过的键名（**缩进正好 0** ⇒ 不含 job 级 / 步骤级）。"""
    keys: set[str] = set()
    for line in text.splitlines():
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        if len(line) - len(line.lstrip()) != 0:
            continue
        kv = _KEY_ANY_RE.match(stripped)
        if kv is not None:
            keys.add(kv.group("key"))
    return keys

def _yaml_anchor_alias_lines(text: str) -> list[tuple[int, str]]:
    """找出 YAML **锚点 / 别名**的用法 ⇒ [(行号, 片段)]。

    ⚠️ **为什么必须认出它**（第四十一轮收尾之十三 洞 1 / 洞 3 实测）：
       GitHub 自 2025-09-18 起官方支持 YAML 锚点 / 别名（merge key 仍不支持）
       ⇒ 「lint: &base_job」让**整个 job** 对纯文本解析器隐形
       ⇒ 「alt-test: *base_job」让**别名 job** 隐形
       ⇒ 「- &evil」/「- *evil」让**整个步骤**隐形
       ⇒ 而守卫是纯文本解析器 ⇒ 这些形态下它**看不见**
       ⇒ 判据必接 / 门禁覆盖 / container 这些逐 job 检查**全部不执行**
       ⇒ 而 4 个仓内守卫全绿（核验员实测 rc=0）。
    ⚠️ **本守卫的口径不是「解析锚点」而是「禁用锚点」**：
       纯文本解析器要正确还原别名语义 ⇒ 等于实现半个 YAML 解析器 ⇒ 不现实
       ⇒ 改成**约束**：workflow 与复合 action 里**一律不许出现锚点 / 别名**
       ⇒ 出现就报红（⇒ 这是一份**契约**，不是解析能力）。
    ⚠️ **块标量正文要跳过**（run: | 的正文里的星号 / 与号是普通文本）。
    """
    lines = text.splitlines()
    out: list[tuple[int, str]] = []
    body_indent: int | None = None
    for idx, raw in enumerate(lines):
        stripped = _strip_comment(raw)
        if not stripped.strip():
            continue
        indent = len(raw) - len(raw.lstrip())
        if body_indent is not None:
            if indent > body_indent:
                continue
            body_indent = None
        rest = stripped.strip()
        if rest == "-" or rest.startswith("- "):
            rest = rest[1:].strip()
        if _is_block_marker(rest):
            # ⚠️ 「- |」这种序列项里的块标量 ⇒ 正文在更深一层 ⇒ 同样要跳过。
            body_indent = indent
            continue
        match = _KEY_ANY_RE.match(rest)
        if match is not None:
            key = match.group("key")
            value = match.group("val").strip()
            if key == "<<":
                out.append((idx + 1, "合并键 <<"))
                continue
            if value.startswith("&") or value.startswith("*"):
                out.append((idx + 1, "锚点/别名 " + value.split()[0]))
                continue
            if value.startswith("{"):
                # ⚠️ **行内映射内部**的锚点 / 别名（收尾之十三 自查实测）
                for token in _inline_anchor_tokens(value):
                    out.append((idx + 1, "锚点/别名 " + token))
                continue
            if value.startswith("["):
                # ⚠️ **行内序列内部**的锚点 / 别名（收尾之十四 H-7 实测）
                for token in _flow_sequence_anchor_tokens(value):
                    out.append((idx + 1, "锚点/别名 " + token))
                continue
            if _is_block_marker(value):
                body_indent = indent
            continue
        if rest.startswith("<<"):
            out.append((idx + 1, "合并键 <<"))
            continue
        if rest.startswith("{"):
            # ⚠️ **行内映射内部**的锚点 / 别名（收尾之十三 自查实测）
            for token in _inline_anchor_tokens(rest):
                out.append((idx + 1, "锚点/别名 " + token))
            continue
        if rest.startswith("["):
            # ⚠️ **行内序列内部**的锚点 / 别名（收尾之十四 H-7 实测）
            for token in _flow_sequence_anchor_tokens(rest):
                out.append((idx + 1, "锚点/别名 " + token))
            continue
        if rest.startswith("&") or rest.startswith("*"):
            out.append((idx + 1, "锚点/别名 " + rest.split()[0]))
    return out


def _job_runs_on(block: list[str]) -> str:
    """job 级 runs-on: 的取值（**只认 job 体那一层** ⇒ 不含步骤里的同名键）。"""
    body = _job_body_indent(block)
    for line in block:
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        if len(line) - len(line.lstrip()) != body:
            continue
        kv = _KEY_ANY_RE.match(stripped)
        if kv is not None and kv.group("key") == "runs-on":
            return kv.group("val").strip()
    return ""


def _split_runner_labels(value: str) -> list[str]:
    """runs-on 的取值 → 标签清单（行内数组也认）。"""
    text = (value or "").strip()
    if text.startswith("[") and text.endswith("]"):
        return [
            item.strip().strip("'\"")
            for item in text[1:-1].split(",")
            if item.strip()
        ]
    if not text:
        return []
    return [text.strip("'\"")]


def _job_matrix_values(block: list[str], key: str) -> tuple[list[str], list[str]]:
    """strategy.matrix 里某个键的取值 ⇒ (取值列表, **形状看不懂的条目**)。

    ⚠️ **为什么形状看不懂也要报出来**（第四十一轮收尾之十四 H-3 实测）：
       include: 的**块写法**（`- os: my-runner`）此前被**静默丢弃**
       ⇒ 于是自托管标签藏在里面而守卫全绿（核验员实测 rc=0）
       ⇒ 现在：块写法也收；**收不出的形状**一律报出来
       ⇒ 调用方 fail-closed 报红（⇒ 不再是「认不出就当没有」）。
    ⚠️ **「键自身的块列表」也必须收**（收尾之十四 T8 实测：此前没有用例覆盖它）。
    """
    out: list[str] = []
    unknown: list[str] = []
    in_matrix = False
    base = -1
    pending = -1
    pending_key = ""
    for raw in block:
        stripped = _strip_comment(raw)
        if not stripped.strip():
            continue
        indent = len(raw) - len(raw.lstrip())
        if not in_matrix:
            kv = _KEY_ANY_RE.match(stripped)
            if kv is not None and kv.group("key") == "matrix":
                in_matrix = True
                base = indent
                inline = kv.group("val").strip()
                if inline.startswith("{"):
                    pairs = _inline_mapping_pairs(inline)
                    out.extend(_split_runner_labels(pairs.get(key, "")))
                    return out, unknown
                if inline.startswith("["):
                    for item in _flow_sequence_items(inline[1:-1]):
                        item = item.strip()
                        if item.startswith("{"):
                            pairs = _inline_mapping_pairs(item)
                            if key in pairs:
                                out.extend(_split_runner_labels(pairs[key]))
                        else:
                            unknown.append(
                                "矩阵的行内序列里有看不懂的条目：" + item[:40]
                            )
                    return out, unknown
            continue
        if indent <= base:
            break
        item = stripped.strip()
        if item.startswith("- "):
            payload = item[2:].strip()
            if payload.startswith("{"):
                pairs = _inline_mapping_pairs(payload)
                if key in pairs:
                    out.extend(_split_runner_labels(pairs[key]))
                continue
            kv = _KEY_ANY_RE.match(payload)
            if kv is not None:
                # ⚠️ **块写法的映射项**（H-3）：`- os: my-runner`
                if kv.group("key") == key:
                    out.extend(_split_runner_labels(kv.group("val").strip()))
                continue
            if pending >= 0 and indent > pending:
                if pending_key == key:
                    out.extend(_split_runner_labels(payload))
                continue
            unknown.append("矩阵里有看不懂的条目：" + payload[:40])
            continue
        kv = _KEY_ANY_RE.match(stripped)
        if kv is None:
            continue
        name = kv.group("key")
        value = kv.group("val").strip()
        if value:
            if name == key:
                out.extend(_split_runner_labels(value))
            pending = -1
            pending_key = ""
        else:
            pending = indent
            pending_key = name
    return out, unknown


def _runner_label_problems(workflow_name: str, job_id: str, block: list[str]) -> list[str]:
    """job 的 runs-on: 必须落在 **GitHub 托管标签白名单**里（fail-closed）。

    ⚠️ **为什么不能只找 "self-hosted"**（第四十一轮收尾之十三 洞 3 实测）：
       自托管 runner 也可以用**自定义标签**（runs-on: my-runner）
       ⇒ 只认 "self-hosted" 这个字样 ⇒ 自定义标签的自托管 runner **完全不可见**
       ⇒ 注册者控制的机器上守卫 / 判据脚本可被替换 ⇒ 报红。
    ⚠️ **表达式也必须核对**：矩阵表达式 ⇒ 取矩阵里那个键的取值逐个核对；
       认不出的表达式 ⇒ 跑在哪台机器上不可知 ⇒ 报红。
    """
    value = _job_runs_on(block)
    if not value:
        return [
            workflow_name + " 的 job「" + job_id + "」没有 runs-on:"
            + " ⇒ 跑在哪台机器上不可知 ⇒ 报红"
        ]
    problems: list[str] = []
    for item in _split_runner_labels(value):
        if item.startswith("${"):
            match = re.match(
                r"^\$\{\{[ \t]*matrix[.]([A-Za-z_][A-Za-z0-9_-]*)[ \t]*\}\}$", item
            )
            if match is None:
                problems.append(
                    workflow_name + " 的 job「" + job_id + "」的 runs-on 用了无法核对的表达式「"
                    + item + "」⇒ 跑在哪台机器上不可知 ⇒ 报红"
                )
                continue
            key = match.group(1)
            labels, unknown = _job_matrix_values(block, key)
            for item in unknown:
                problems.append(
                    workflow_name + " 的 job「" + job_id + "」的矩阵里有一处看不懂的写法："
                    + item + " ⇒ 无法核对跑在哪台机器上 ⇒ 报红"
                )
            if not labels:
                problems.append(
                    workflow_name + " 的 job「" + job_id + "」的 runs-on 引用矩阵键「"
                    + key + "」⇒ 但矩阵里取不到该键的取值 ⇒ 无法核对 ⇒ 报红"
                )
                continue
            for label in labels:
                if label not in ALLOWED_RUNNER_LABELS:
                    problems.append(
                        workflow_name + " 的 job「" + job_id + "」的矩阵标签「" + label
                        + "」不在 GitHub 托管标签白名单里 ⇒ 可能是自托管 runner"
                        + " ⇒ 守卫 / 判据脚本可被替换 ⇒ 报红"
                    )
            continue
        if item not in ALLOWED_RUNNER_LABELS:
            problems.append(
                workflow_name + " 的 job「" + job_id + "」的 runs-on「" + item
                + "」不在 GitHub 托管标签白名单里 ⇒ 可能是自托管 runner"
                + " ⇒ 守卫 / 判据脚本可被替换 ⇒ 报红"
            )
    return problems

def _job_body_indent(block: list[str]) -> int:
    """job 块里**job 级键**的缩进（name / runs-on / env / steps 那一层）。

    ⚠️ **为什么要单独算**（第四十一轮收尾之十洞 1 实测）：
       判断「某个键是不是 job 级」需要知道 job 体本身的缩进
       ⇒ 而 job 块的第一行**不一定**是键（可能是注释）⇒ 取第一条非空内容行的缩进。
    """
    for line in block:
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        return len(line) - len(line.lstrip())
    return 0


#: YAML 里**可能不是字符串**的标量字面量（收尾之三十四 实测 ⇒ 第三十轮独立核验 F-2）。
#: ⚠️ **YAML 1.1 与 1.2 有差异**：`yes/no/on/off` 在 1.1 是布尔、在 1.2 是字符串
#: ⇒ 平台侧解析器版本**未实证** ⇒ 这些字面量一律按「读不全」处理（fail-closed）
#: ⇒ 而不是猜一个版本去归一化。
_YAML_NON_STRING_LITERALS = frozenset((
    "~", "null", "Null", "NULL",
    "true", "True", "TRUE", "false", "False", "FALSE",
    "yes", "Yes", "YES", "no", "No", "NO",
    "on", "On", "ON", "off", "Off", "OFF",
))

#: YAML 的**数字字面量**（十进制 / 十六进制 / 八进制 / 浮点 / `.inf` / `.nan`）。
_YAML_NUMERIC_LITERAL_RE = re.compile(
    r"^[+-]?(0b[01_]+|0o[0-7_]+|0x[0-9a-fA-F_]+"
    r"|[0-9][0-9_]*(\.[0-9_]*)?([eE][+-]?[0-9]+)?"
    r"|\.[0-9_]+([eE][+-]?[0-9]+)?|\.inf|\.nan)$",
    re.IGNORECASE,
)

#: YAML 1.1 的 **sexagesimal（六十进制）** 数字字面量（`1:30` ⇒ 90 / `1:30:00` ⇒ 5400）。
#: ⚠️ **为什么必须补它**（收尾之三十七 实测 ⇒ 第三十二轮独立核验 F-2）：
#:    `1:30:00` 与 `90:00` 的真值**逐字节相同**（都是 5400）⇒ 而字面不同
#:    ⇒ 守卫按字面比较 ⇒ 认为两者是不同名 ⇒ **同名 check 静默复发** ⇒ rc=0 放行
#:    ⇒ ⇒ 现在命中即按 fail-closed **报「读不全」**（不猜平台侧用哪个 YAML 版本）
_YAML_SEXAGESIMAL_LITERAL_RE = re.compile(
    r"^[-+]?[0-9][0-9_]*(:[0-5]?[0-9])+(\.[0-9_]*)?$",
)

#: YAML 1.1 的 **date / timestamp** 字面量（`2024-01-01` / `2024-01-01 00:00:00 Z`）。
#: ⚠️ 同上 ⇒ `2024-01-01 00:00:00 Z` 与 `2024-01-01 00:00:00 +00:00` 真值**逐字节相同**
#:    ⇒ 字面不同 ⇒ 同名静默复发 ⇒ rc=0 放行 ⇒ 现在同样按 fail-closed 报「读不全」
_YAML_TIMESTAMP_LITERAL_RE = re.compile(
    r"^[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}"
    r"([Tt ][0-9]{1,2}:[0-9]{2}:[0-9]{2}(\.[0-9]*)?"
    r"([ ]*(Z|[-+][0-9]{1,2}(:?[0-9]{2})?))?)?$",
)


def _yaml_non_string_literal_reason(text: str) -> str | None:
    """纯标量取值是 YAML 的**非字符串字面量** ⇒ 读不全的原因 / None。

    ⚠️ **为什么必须有它**（收尾之三十四 实测 ⇒ 第三十轮独立核验 F-2）：
       `null` 与 `~` 是 YAML 的**同一个空值**（两种写法）⇒ 真值**逐字节相同**
       ⇒ 而守卫按**字面原文**比较 ⇒ 认为两者是不同显示名 ⇒ 不报「重复」
       ⇒ ⇒ 两个 workflow 上报**同名** check ⇒ 歧义 ⇒ 守卫 rc=0 放行
       ⇒ 同族：`true`/`false`（布尔）、数字字面量 ⇒ 真值都不是那段字面文本
       ⇒ ⇒ 现在：这类字面量一律按 fail-closed **报「读不全」**
         ⇒ **不猜**平台侧用哪个 YAML 版本的解析器（1.1 与 1.2 对 `yes/no/on/off` 的判定不同
            ⇒ 平台解析器版本**未实证**）⇒ 只声明「守卫读不出真值」⇒ 报红
    """
    if text in _YAML_NON_STRING_LITERALS:
        return ("取值是 YAML 的**非字符串字面量**（" + text
                + "）⇒ 真值不是这段字面文本（null 与 ~ 是同一个空值）"
                + " ⇒ 守卫读不全")
    if _YAML_NUMERIC_LITERAL_RE.match(text) is not None:
        return ("取值是 YAML 的**数字字面量**（" + text
                + "）⇒ 真值不是这段字面文本 ⇒ 守卫读不全")
    if _YAML_SEXAGESIMAL_LITERAL_RE.match(text) is not None:
        return ("取值是 YAML 的**六十进制（sexagesimal）字面量**（" + text
                + "）⇒ 真值不是这段字面文本（1:30:00 ⇒ 5400）⇒ 守卫读不全")
    if _YAML_TIMESTAMP_LITERAL_RE.match(text) is not None:
        return ("取值是 YAML 的**日期 / 时间戳字面量**（" + text
                + "）⇒ 真值不是这段字面文本 ⇒ 守卫读不全")
    return None


def _yaml_plain_scalar_value(text: str) -> str:
    """纯标量的**真值** ⇒ 去掉行尾注释之后的那段（YAML 规则：`#` 前有空白才算注释）。

    ⚠️ **为什么必须在值级切**（收尾之三十七 实测 ⇒ 第三十二轮独立核验 F-1）：
       行级 `_strip_comment` 按「行内任意一对闭合引号」判定 `#` 是否在引号内
       ⇒ 而 **plain scalar 里的引号是字面字符**（不是定界符）
       ⇒ 成对字面引号跨过 `#` 时 ⇒ 行尾注释**不被剥离**
       ⇒ ⇒ 守卫读到的不是 YAML 真值 ⇒ 两个 workflow 真值**逐字节相同**却判为不同名
       ⇒ ⇒ 同名 check **静默复发** ⇒ 守卫 rc=0 放行
    """
    idx = 0
    length = len(text)
    while idx < length:
        if text[idx] == "#" and (idx == 0 or text[idx - 1] in " \t"):
            return text[:idx].rstrip()
        idx += 1
    return text.rstrip()


def _yaml_quoted_end(text: str, quote: str) -> int:
    """引号标量的**闭合引号**下标 ⇒ int（找不到 ⇒ -1）。

    ⚠️ **为什么按 YAML 的转义规则扫**（收尾之三十七）：
       双引号里 `\\` + 下一个字符是**转义** ⇒ 那个引号不是闭合引号
       ⇒ 单引号里两个单引号是**转义的单引号** ⇒ 同样不是闭合引号
       ⇒ 扫错了 ⇒ 内文取错 ⇒ 还原出的不是 YAML 真值
    """
    idx = 1
    length = len(text)
    while idx < length:
        ch = text[idx]
        if quote == chr(34) and ch == chr(92):
            idx += 2
            continue
        if ch == quote:
            if quote == chr(39) and idx + 1 < length and text[idx + 1] == chr(39):
                idx += 2
                continue
            return idx
        idx += 1
    return -1


def _yaml_display_scalar(raw: str) -> tuple[str, str | None]:
    """job 级 `name:` 的取值 ⇒ (YAML 真值, 读不全的原因 / None)。

    ⚠️ **为什么必须有它**（收尾之三十三 实测 ⇒ 第二十九轮核验中止前确认的两条漏放）：
       YAML 的**引号标量**里，两个同样的引号是**转义**（双引号里还有反斜杠家族）
       ⇒ 真值里只剩**一个**引号
       ⇒ 而上一版按「把两端的引号字符剥掉」还原 ⇒ 拿到的是**另一串字面**
       ⇒ ⇒ 一个 workflow 用「双引号标量 + 反斜杠转义」写显示名、
         另一个用「纯标量 + 字面引号」写同一个显示名
         ⇒ PyYAML 真值**逐字节相同**
       ⇒ ⇒ 而守卫认为两者不同 ⇒ 同名**静默复发** ⇒ 守卫 rc=0 放行
       ⇒ 另一条同族：单引号里的两个单引号 ⇒ 同样漏放
    ⇒ ⇒ 现在**只还原能逐字还原的引号标量**（双引号里无反斜杠 / 单引号里无双写引号）
      ⇒ 还原出来的就是真值 ⇒ 键与真值一致
      ⇒ ⇒ 还原不出来的 ⇒ 按 fail-closed **报「读不全」**
    ⇒ ⇒ **纯标量**（没打引号）⇒ YAML 原样保留 ⇒ **一个字都不改**
      ⇒ （此前会剥掉末尾的引号 ⇒ 纯标量 a 引号 被读成 a ⇒ 与真值不一致 ⇒ 同样是漏放面）
    """
    text = (raw or "").strip()
    if not text:
        return text, None
    first = text[0]
    if first not in (chr(34), chr(39)):
        # ⚠️ **非引号形态**：按 YAML 的**值形态分类表**处理
        #   （收尾之三十七 实测 ⇒ 第三十二轮独立核验 F-1 / F-3）
        if first == chr(124) or first == chr(62):
            return text, ("取值是**块标量**（" + text.split()[0]
                    + "）⇒ 守卫读不到它的正文")
        if first == chr(91) or first == chr(123):
            return text, ("取值是**流式序列 / 映射**（" + text.split()[0]
                    + "）⇒ 真值不是字符串（GitHub 的 job 名要求是字符串）"
                    + " ⇒ 守卫读不全")
        if first == chr(33):
            return text, ("取值带 **YAML 标签**（" + text.split()[0]
                    + "）⇒ 守卫不解析标签")
        if first == chr(38) or first == chr(42):
            return text, ("取值带 **锚点 / 别名**（" + text.split()[0]
                    + "）⇒ 守卫不还原它 ⇒ 读不全")
        # ⚠️ **纯标量**：YAML 原样保留（含末尾的引号）⇒ 真值就是它本身
        #   ⇒ 但**行尾注释**必须按 YAML 的 plain scalar 规则切
        #   （收尾之三十七 实测 ⇒ 第三十二轮独立核验 F-1）：
        #     plain scalar 里的引号是**字面字符**（不是定界符）
        #     ⇒ 行级 `_strip_comment` 会把「成对字面引号跨 #」误判成引号内
        #     ⇒ 行尾注释**不被剥离** ⇒ 守卫读到的不是 YAML 真值
        #     ⇒ ⇒ 两个 workflow 真值**逐字节相同**却判为不同名
        #     ⇒ ⇒ 同名 check **静默复发** ⇒ 守卫 rc=0 放行
        text = _yaml_plain_scalar_value(text)
        reason = _yaml_non_string_literal_reason(text)
        if reason is not None:
            return text, reason
        return text, None
    _end = _yaml_quoted_end(text, first)
    if _end == -1:
        return text, ("取值以 " + first + " 开头但**没有闭合**"
                      + " ⇒ YAML 非法 ⇒ 守卫读不出真值")
    inner = text[1:_end]
    _rest = text[_end + 1:].strip()
    if _rest and not _rest.startswith("#"):
        return text, ("取值在闭合引号之后**还有别的内容**（" + _rest[:40]
                      + "）⇒ YAML 非法 ⇒ 守卫读不出真值")
    if first == chr(34) and chr(92) in inner:
        return text, ("取值是双引号标量且**含反斜杠转义**"
                      + " ⇒ 守卫不还原转义 ⇒ 读不全")
    if first == chr(39) and (chr(39) * 2) in inner:
        return text, ("取值是单引号标量且**含双写引号**（两个单引号 ⇒ 一个单引号）"
                      + " ⇒ 守卫不还原 ⇒ 读不全")
    return inner, None
def _job_display_name(text: str, job_id: str) -> tuple[str, bool]:
    """job 的**显示名**（job 级 `name:`）⇒ 跨 workflow 的唯一性检查要用。

    ⚠️ **只看 job 级那一层**（用 `_job_body_indent` 定缩进）
       ⇒ 步骤里的 `name:` / `with:` 里的 `name:` 不会被误当成 job 显示名。
    ⚠️ **为什么需要它**（收尾之二十八 第二十五轮核验 F-3 实测）：
       GitHub 的 required status checks 按**名字**匹配
       ⇒ 两个 workflow 里同名的 job ⇒ 结果**歧义**
       ⇒ 官方文档明写「job names must be unique across all workflows」。
    ⚠️ **返回值**：(显示名, 是否缺省) ⇒ 缺省那族在报红消息里**单独标注**
       ⇒ 自测才能断言「报的是缺省那一条」而不是别的理由。
    ⚠️ **缺省按 job id 计入**（收尾之二十九 自主对抗扫描实测）⇒ 见函数体注释。
    """
    block = _job_block(text, job_id)
    if block:
        indent = _job_body_indent(block)
        for line in block:
            stripped = _strip_comment(line)
            if not stripped.strip():
                continue
            if len(line) - len(line.lstrip()) != indent:
                continue
            # ⚠️ **必须按 YAML 语义取键，不能按字面拼写**（收尾之三十 实测）：
            #   「name: X」/「name : X」/「"name": X」/「'name': X」在 YAML 里
            #   **完全等价**（PyYAML 实测四个写法解析出同一个键）
            #   ⇒ 而上一版按字面「name:」匹配 ⇒ 后三种认不出
            #   ⇒ ⇒ 两个 workflow 各用一种拼写写同一个显示名 ⇒ 守卫 rc=0 放行
            #   ⇒ ⇒ 同名会静默复发（第二十六轮核验 F-1 High 实测）
            #   ⇒ ⇒ 现在统一走 _KEY_ANY_RE（它本就认「键后空格」与「带引号的键」）
            kv = _KEY_ANY_RE.match(stripped)
            if kv is not None and kv.group("key") == "name":
                value, _reason = _yaml_display_scalar(kv.group("val"))
                if value:
                    return value, False
    # ⚠️ **缺省必须按 job id 计入**（收尾之二十九 自主对抗扫描实测）：
    #   GitHub 上报 check run 的名字，在 job **没有显式 name:** 时取 **job id**
    #   ⇒ 两个 workflow 的同名 job id（两个都叫 ci-gate）且都删掉 name: 行
    #   ⇒ 上报的两个 check **同名** ⇒ 歧义 ⇒ 必须报红
    #   ⚠️ **旧实现漏掉这一族**（只认显式 name: ⇒ 读不到就跳过）
    #   ⇒ 实测：把两个 workflow 门禁的 name: 行删掉 ⇒ 旧守卫 **rc=0**（放行）
    #   ⇒ ⇒ 现在缺省按 job id 计入 ⇒ 那一族当场报红。
    return job_id, True


def _job_body_explicit_key_shapes(block: list[str]) -> list[str]:
    """job 体那一层的 YAML **显式键 / 合并键**写法 ⇒ [片段]。

    ⚠️ **为什么必须有它**（收尾之三十 自主对抗扫描实测）：
       「? name」+「: 值」是 YAML 的**显式键**写法 ⇒ 解析结果**就是** name 键
       ⇒ GitHub 会取它当上报的 check 名
       ⇒ 而守卫的键正则只认「行首键名:」⇒ 读不出 ⇒ 回落成 job id
       ⇒ ⇒ 同一语义被当成不同 ⇒ **同名会静默复发**
       ⇒ ⇒ 这类形状**一律报红**（fail-closed：读不出 ⇒ 不许静默放过）。
    ⚠️ **只看 job 体那一层**（用 _job_body_indent 定缩进）
       ⇒ 步骤正文里的问号 / 尖括号不是键 ⇒ 不误伤。
    """
    out: list[str] = []
    if not block:
        return out
    indent = _job_body_indent(block)
    for line in block:
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        if len(line) - len(line.lstrip()) != indent:
            continue
        rest = stripped.strip()
        if rest.startswith("?") or rest.startswith("<<"):
            out.append(rest[:60])
    return out


def _job_display_unreadable_reason(block: list[str]) -> str | None:
    """job 级 name 的取值是不是**守卫读不全** ⇒ [原因] / None。

    ⚠️ **为什么必须有它**（收尾之三十一 实测 ⇒ 第二十七轮核验 F-1 High）：
       「name: |-」「name: >-」「name: !!str X」与「多行 plain scalar」
       在 YAML 里与普通标量**完全等价**（PyYAML 实测解析出同一个字符串）
       ⇒ 而守卫只读**第一行字面** ⇒ 取到的是「|-」/「> -」/「!!str X」/半截文本
       ⇒ ⇒ 一个 workflow 用这种写法、另一个用普通标量 ⇒ 守卫认为两者不同名
       ⇒ ⇒ 而 GitHub 侧上报名**逐字节相同** ⇒ 同名静默复发 ⇒ 守卫 rc=0 放行
    ⇒ ⇒ 现在按 fail-closed 口径（**读不出 ⇒ 当场报红**）处理。
    ⚠️ **只报「读不全」，不猜真值** ⇒ 免得自己实现 YAML 标量语义又出偏差。
    ⚠️ **加引号的取值不算**（「"|"」「"!!str"」都是普通字符串）⇒ 不误伤。
    """
    if not block:
        return None
    indent = _job_body_indent(block)
    for idx, line in enumerate(block):
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        if len(line) - len(line.lstrip()) != indent:
            continue
        kv = _KEY_ANY_RE.match(stripped)
        if kv is None or kv.group("key") != "name":
            continue
        raw = kv.group("val").strip()
        value, reason = _yaml_display_scalar(raw)
        if reason is not None:
            return reason
        quoted = raw[:1] in (chr(39), chr(34))
        if not quoted:
            if _is_block_marker(value):
                return ("取值是**块标量**（" + value + "）⇒ 守卫读不到它的正文")
            if value.startswith("!"):
                return ("取值带 **YAML 标签**（" + value.split()[0]
                        + "）⇒ 守卫不解析标签")
        # ⚠️ **更深的缩进非空行** ⇒ 多行标量 / 嵌套结构
        #   ⇒ 合法 YAML 下这种续行既不是序列项也不是键 ⇒ 只可能是标量续行
        for nxt in block[idx + 1:]:
            nxt_stripped = _strip_comment(nxt)
            if not nxt_stripped.strip():
                continue
            if len(nxt) - len(nxt.lstrip()) > indent:
                # ⚠️ **不排除任何形态**（收尾之三十二 实测 ⇒ 第二十八轮核验 F-1 High）：
                #   此前用两个 carve-out 排除：「续行不以横线开头」「续行不匹配键正则」
                #   ⇒ 而**合法 YAML 的 plain scalar 续行恰好能落进这两个洞**
                #     （横线**紧跟**文字 ⇒ 是标量内容；冒号后**无空格** ⇒ 也是标量内容）
                #   ⇒ 守卫只读第一行 ⇒ 两个 workflow 可携带**逐字节相同**的 check 名
                #   ⇒ ⇒ 同名静默复发 ⇒ 守卫 rc=0 放行（第二十八轮核验实测 rc=0）
                #   ⇒ ⇒ 现在只要「name 之后有更深缩进的非空行」就报「读不全」
                #   ⇒ ⇒ **零形状假设** ⇒ 不会再有「我以为合法 YAML 下不可能」的洞
                return "取值是**多行标量 / 嵌套结构** ⇒ 守卫只读到第一行"
            break
        return None
    return None


def _workflow_level_env_blocks(text: str) -> list[list[str]]:
    """workflow **顶层** 的**所有** env 块（每块 = [顶层 env 那一行, 它的子行…]）。

    ⚠️ **为什么要「所有」块**（第四十一轮收尾之十一 H-E 实测）：
       YAML 允许出现**多个**顶层 env 块 ⇒ 后者覆盖前者（PyYAML 实测：后者胜出）
       ⇒ 只扫第一个 ⇒ 第二个块里的危险键完全不被检查
       ⇒ 而且两个扫描器（键名 vs 正文）口径不一致 ⇒ 同一个块一个看得见一个看不见。
    """
    blocks: list[list[str]] = []
    lines = text.splitlines()
    idx = 0
    while idx < len(lines):
        stripped = _strip_comment(lines[idx])
        if not stripped.strip():
            idx += 1
            continue
        indent = len(lines[idx]) - len(lines[idx].lstrip())
        kv = _KEY_ANY_RE.match(stripped)
        if indent != 0 or kv is None or kv.group("key") != "env":
            idx += 1
            continue
        block = [stripped]
        idx += 1
        while idx < len(lines):
            inner = _strip_comment(lines[idx])
            if not inner.strip():
                idx += 1
                continue
            inner_indent = len(lines[idx]) - len(lines[idx].lstrip())
            if inner_indent == 0:
                break
            block.append(inner)
            idx += 1
        blocks.append(block)
    return blocks


def _workflow_level_env_keys(text: str) -> set[str]:
    """workflow **顶层** env 块里的变量名（**对全部 job 生效**；**所有**块都算）。

    ⚠️ **口径必须与 GITHUB_ENV 检查一致**（收尾之十一 H-E 实测）
       ⇒ 两者都走 `_workflow_level_env_blocks` ⇒ 不会出现「一个看得见一个看不见」。
    """
    keys: set[str] = set()
    for block in _workflow_level_env_blocks(text):
        head = _KEY_ANY_RE.match(block[0])
        inline = (
            _inline_mapping_keys(head.group("val")) if head is not None else set()
        )
        if inline:
            keys.update(inline)
            continue
        for line in block[1:]:
            sub_kv = _KEY_ANY_RE.match(line)
            if sub_kv is not None:
                keys.add(sub_kv.group("key"))
    return keys


def _defaults_run_settings(text: str, scope_indent: int | None = None) -> list[tuple[str, str]]:
    """defaults 块里 run 下的键（working-directory / shell）⇒ [(键, 取值)]。

    ⚠️ **为什么要查 defaults.run**（第四十一轮独立核验七轮 F-4 实测）：
       GitHub 文档：defaults.run 给所有 run 步骤提供默认的 shell 与 working-directory
       ⇒ 它对**所有** run 步骤生效 ⇒ 判据步骤的工作目录 / 解释器会被改写
       ⇒ 而步骤级检查完全看不见这一层。

    ⚠️ **scope_indent**（第四十一轮收尾之十误报修复）：
       scope_indent=0 ⇒ 只认**顶层**的 defaults（workflow 级）
       ⇒ 否则 workflow 级扫描会把**每个 job 里的** defaults 也扫进去
       ⇒ 同一个缺陷被报成「workflow 级」**两次**（一次误标作用域、一次重复）。
       scope_indent=None ⇒ 认任何缩进（用于**单独**扫一个 job 块）。

    ⚠️ **run 的行内映射**（第四十一轮收尾之十洞 3 实测）：
       defaults 与 run 两层都可能是**行内映射**（{…}）
       ⇒ defaults 下面写 run: {working-directory: /tmp} 这种形态原本**完全看不见**
       ⇒ 而它与块写法**完全等价** ⇒ 漏判就是逃逸。
    """
    out: list[tuple[str, str]] = []
    lines = text.splitlines()
    idx = 0
    while idx < len(lines):
        stripped = _strip_comment(lines[idx])
        if not stripped.strip():
            idx += 1
            continue
        head = re.match(r"^(?P<indent>[ \t]*)defaults:[ \t]*(?P<val>.*)$", stripped)
        if not head:
            idx += 1
            continue
        base = len(head.group("indent"))
        if scope_indent is not None and base != scope_indent:
            idx += 1
            continue
        inline = head.group("val").strip()
        if inline.startswith("{"):
            out.extend(_inline_defaults_run_pairs(inline))
            idx += 1
            continue
        j = idx + 1
        run_indent: int | None = None
        while j < len(lines):
            inner = _strip_comment(lines[j])
            if not inner.strip():
                j += 1
                continue
            indent = len(inner) - len(inner.lstrip())
            if indent <= base:
                break
            kv = _KEY_ANY_RE.match(inner)
            if kv:
                key = kv.group("key")
                value = kv.group("val").strip()
                if key == "run" and not value:
                    run_indent = indent
                elif key == "run" and value.startswith("{"):
                    # ⚠️ run 的**行内映射**（洞 3）
                    out.extend(_inline_defaults_run_pairs(value))
                    run_indent = None
                elif run_indent is not None and indent > run_indent:
                    out.append((key, value))
                else:
                    run_indent = None
            j += 1
        idx = j
    return out


def _inline_defaults_run_pairs(inline: str) -> list[tuple[str, str]]:
    """行内映射里的 working-directory / shell ⇒ [(键, 取值)]。

    ⚠️ **为什么取值必须抠出来**（第四十一轮收尾之十误报修复）：
       defaults: {run: {shell: bash}} 是**合法且无害**的写法
       （bash 就是复合 action 用的那个解释器）⇒ 此前一律报红是**误报**
       ⇒ 现在把取值抠出来 ⇒ 调用方按 ALLOWED_SHELL_VALUES 判定。
    """
    out: list[tuple[str, str]] = []
    for key in ("working-directory", "shell"):
        match = re.search(re.escape(key) + r"[ \t]*:[ \t]*([^,}]*)", inline)
        if match:
            out.append((key, match.group(1).strip()))
    return out


def _job_text_joined(block: list[str]) -> str:
    """job 块里出现过的**全部非注释文本**（⇒ `run:` 正文 / `with:` 取值 / `env:` 取值都在内）。

    ⚠️ **为什么扫整块而不只 `run:` 正文**（第四十一轮独立核验七轮 F-7 实测）：
       `uses:` 动作的 `with:` 里同样能写 GITHUB_ENV ⇒ 此前只扫 `run:` ⇒ 漏过。
    """
    return chr(10).join(_strip_comment(line) for line in block)


def _unquote(value: str) -> str:
    """去掉 YAML 取值的**外层**引号（引号里的内容原样保留）。

    ⚠️ **为什么必须剥引号**（第四十一轮收尾之十一 H-F 实测）：
       `shell: "bash"` 与 `shell: bash` **完全等价**
       ⇒ 允许清单若按原值比对 ⇒ 带引号的合法写法被误判成「换了别的解释器」⇒ 假红。
    """
    text = (value or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    return text


def _inline_mapping_pairs(text: str) -> dict[str, str]:
    """行内映射 {a: 1, b: "x, y"} ⇒ {键: 取值}（**只拆一层** ⇒ 嵌套值原样保留）。

    ⚠️ **为什么要它**（第四十一轮收尾之十一 H-A 实测）：
       流式映射步里藏着 run / uses ⇒ 不抽出来 ⇒ 「第一步必须 setup-python」
       「判据步必须在最后」「门禁 job 不得引用守卫脚本」三条都会被绕过。
    ⚠️ **引号与嵌套都要顾到** ⇒ 逗号只在**顶层且不在引号里**时才分隔。
    """
    body = (text or "").strip()
    if not body.startswith("{"):
        return {}
    body = body[1:]
    depth = 0
    quote: str | None = None
    parts: list[str] = []
    buf: list[str] = []
    for ch in body:
        if quote is not None:
            buf.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            continue
        if ch in "{[(":
            depth += 1
            buf.append(ch)
            continue
        if ch in "}])":
            if depth == 0:
                break
            depth -= 1
            buf.append(ch)
            continue
        if ch == "," and depth == 0:
            parts.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    parts.append("".join(buf))
    out: dict[str, str] = {}
    for part in parts:
        if not part.strip():
            continue
        kv = _KEY_ANY_RE.match(part.strip())
        if kv is None:
            continue
        out[kv.group("key")] = kv.group("val").strip()
    return out


def _step_key_column(stripped: str, item) -> int:
    """步骤项里**键所在的列**（`- ` 之后那一列）。

    ⚠️ **为什么不能用 `-` 所在列**（第四十一轮收尾之十二 NEW-1 实测）：
       `- with:` 的 `-` 在第 N 列、键在第 N+2 列 ⇒ **兄弟键**（`uses:` / `run:` …）
       也在第 N+2 列 ⇒ 若拿 N 当「子键边界」⇒ 兄弟键被当成 with 的子键**吞掉**
       ⇒ 该步骤的 uses 变空 ⇒ 门禁白名单两支都 `continue` 跳过它
       ⇒ 绕过于成立（核验员实测 rc=0 ⇒ 文档里「两类绕过整类被拒」那句话当时是假的）。
    """
    return stripped.index(item.group("key"))


def _job_steps(block: list[str]) -> list[dict]:
    """把 job 的 steps 解析成 [{'uses':…, 'if':…, 'run':…, 'with':…}]（**纯文本**）。

    ⚠️ **为什么必须按「步」解析**（第四十一轮独立核验 Medium-1 实测）：
       只看「有没有 `- uses: …` 这一行」⇒ 给那一步挂上 `if: false` ⇒
       步骤被跳过（那个 job 实际没跑判据）而守卫照样绿。

    ⚠️ **块标量必须收正文**（第四十一轮独立核验二轮 Medium-2 实测）：
       `run: |` 那一行的值只是 `|` ⇒ 不收正文 ⇒ 步骤级检查
       （`if:` / `continue-on-error:` / 退出码吞码）整段看不见这个步骤
       ⇒ 把门禁断言写成块标量就能藏进去。

    ⚠️ **流式映射步也算一步**（第四十一轮收尾之十一 H-A 实测）：
       YAML 允许 `- {name: …, run: …}` 这种行内映射写法的步骤
       ⇒ 原实现只认「`- ` 后紧跟键名」⇒ 流式映射步**根本不被识别**
       ⇒ 「复合 action 恰好两步」被绕过 ⇒ 洞 2 原形直接存活
       （核验员实测：新守卫 rc=0，而 PyYAML 解析同一文件得 3 步）。
       ⇒ 现在把流式映射步也计入，并抽出它的 uses / run / shell 等字段。

    ⚠️ **with 块也要收**（第四十一轮收尾之十一 H-C 实测）：
       `uses:` 动作的 `with:` 里能写文件 ⇒ 只看 run 正文看不见它。
    """
    steps: list[dict] = []
    current: dict | None = None
    env_indent: int | None = None
    with_indent: int | None = None
    idx = 0

    def _take_run(value: str) -> int:
        """把 run 的值写进当前步骤；**块标量**则收正文 ⇒ 返回下一个下标。

        ⚠️ **为什么必须收「多行纯标量」的续行**（第四十一轮收尾之十六 核验员实测）：
           YAML 允许三种**同样合法**的写法，而解析器会把它们**拼成同一个值**：
           ① `run: |2`（块标量 + 缩进指示符）⇒ 正文是块标量的正文；
           ② `run:`（空值）+ 更深一层的纯标量行 ⇒ 值就是那行；
           ③ `run: 首行` + 更深一层的续行 ⇒ 值是拼起来的那几行。
           ⇒ 此前只取首行（或只认六种块标量头）⇒ **整条步骤正文对守卫隐形**
           ⇒ ⇒ 「往仓内写文件」「按文件名认判据脚本」「判据步带条件」三道网同时失效
           ⇒ ⇒ 而守卫 rc=0（核验员实测；PyYAML 独立判定同形状 ⇒ 值确实拼起来了）。
        """
        if current is None:
            return idx + 1
        if _is_block_marker(value):
            body, nxt = _block_scalar_body(block, idx)
            current["run"] = body
            return nxt
        base = len(block[idx]) - len(block[idx].lstrip())
        parts: list[str] = []
        if value:
            parts.append(value)
        j = idx + 1
        while j < len(block):
            line = block[j]
            if not line.strip():
                # ⚠️ **空行**：YAML 里纯标量的空行会**折成换行**（值仍在）
                #    ⇒ 只有当**后面没有更深的行**时才算结束 ⇒ 继续往下看。
                k = j + 1
                while k < len(block) and not block[k].strip():
                    k += 1
                if k < len(block):
                    nxt_indent = len(block[k]) - len(block[k].lstrip())
                    if nxt_indent > base:
                        parts.append("")
                        j = k + 1
                        continue
                break
            indent = len(line) - len(line.lstrip())
            if indent <= base:
                break
            stripped = _strip_comment(line).strip()
            if not stripped:
                # ⚠️ **纯注释行**：YAML 不允许它出现在纯标量中间（那是**语法错误**）
                #    ⇒ 但守卫**宁可多看见** ⇒ 跳过它继续收（不报错 ⇒ 不误伤）。
                j += 1
                continue
            if not parts and _looks_like_mapping_key(stripped):
                # ⚠️ **run 的值其实是映射**（`run:` + 更深一层的 `键: 值`）
                #    ⇒ GitHub 的 schema 要求 run 是字符串 ⇒ 这种 workflow 会被拒收
                #    ⇒ 但守卫读不出它 ⇒ 按「看不见就报红」的口径 ⇒ 标成「读不出来」。
                current["run"] = value
                current["run-unreadable"] = True
                return j
            parts.append(stripped)
            j += 1
        current["run"] = chr(10).join(parts)
        return j
    while idx < len(block):
        line = block[idx]
        stripped = _strip_comment(line)
        if not stripped.strip():
            idx += 1
            continue
        indent = len(line) - len(line.lstrip())
        item = _STEP_ITEM_RE.match(stripped)
        flow = None if item is not None else _FLOW_STEP_RE.match(stripped)
        if item is not None or flow is not None:
            current = {
                "indent": len(item.group(1)) if item is not None
                else len(flow.group("indent")),
                "uses": "", "if": "", "run": "",
                "continue-on-error": "", "working-directory": "", "env": set(), "run-unreadable": False,
                "shell": "", "with": set(),
            }
            steps.append(current)
            env_indent = None
            with_indent = None
            if flow is not None:
                # ⚠️ **流式映射步**（H-A）⇒ 抽出关键字段（抠不出就留空 ⇒ 偏严）。
                pairs = _inline_mapping_pairs(flow.group("mapping"))
                current["uses"] = _unquote(pairs.get("uses", ""))
                current["run"] = _unquote(pairs.get("run", ""))
                current["if"] = _unquote(pairs.get("if", ""))
                current["continue-on-error"] = _unquote(
                    pairs.get("continue-on-error", "")
                )
                current["working-directory"] = _unquote(
                    pairs.get("working-directory", "")
                )
                current["shell"] = _unquote(pairs.get("shell", ""))
                current["with"] = _inline_mapping_keys(pairs.get("with", ""))
                idx += 1
                continue
            key = item.group("key")
            if key == "uses":
                current["uses"] = item.group("val").strip()
            elif key == "if":
                current["if"] = item.group("val").strip()
            elif key == "run":
                idx = _take_run(item.group("val").strip())
                continue
            elif key == "continue-on-error":
                current["continue-on-error"] = item.group("val").strip()
            elif key == "working-directory":
                current["working-directory"] = item.group("val").strip()
            elif key == "shell":
                current["shell"] = item.group("val").strip()
            elif key == "with":
                # ⚠️ **边界按「键列」算**（NEW-1）⇒ 兄弟键不会被吞掉。
                with_indent = _step_key_column(stripped, item)
                current["with"].update(
                    _inline_mapping_keys(item.group("val"))
                )
            elif key == "env":
                # ⚠️ **边界按「键列」算**（NEW-1）⇒ 兄弟键不会被吞掉。
                env_indent = _step_key_column(stripped, item)
                current["env"].update(_inline_mapping_keys(item.group("val")))
            idx += 1
            continue
        if current is None:
            idx += 1
            continue
        if indent <= current["indent"]:
            current = None
            idx += 1
            continue
        kv = _KEY_ANY_RE.match(stripped)
        if kv:
            key = kv.group("key")
            if env_indent is not None and indent > env_indent:
                current["env"].add(key)
                idx += 1
                continue
            if env_indent is not None:
                env_indent = None
            if with_indent is not None and indent > with_indent:
                sub_kv = _KEY_ANY_RE.match(stripped)
                if sub_kv is not None:
                    current["with"].add(sub_kv.group("key"))
                idx += 1
                continue
            if with_indent is not None:
                with_indent = None
            if key == "if":
                current["if"] = kv.group("val").strip()
            elif key == "uses":
                current["uses"] = kv.group("val").strip()
            elif key == "run":
                idx = _take_run(kv.group("val").strip())
                continue
            elif key == "continue-on-error":
                current["continue-on-error"] = kv.group("val").strip()
            elif key == "working-directory":
                current["working-directory"] = kv.group("val").strip()
            elif key == "shell":
                current["shell"] = kv.group("val").strip()
            elif key == "with":
                with_indent = indent
                current["with"].update(_inline_mapping_keys(kv.group("val")))
            elif key == "env":
                env_indent = indent
                current["env"].update(_inline_mapping_keys(kv.group("val")))
        idx += 1
    return steps


def _workflow_triggers(text: str) -> set[str]:
    """workflow 的**触发器名字**（顶层 on: 块 / 行内数组 / 行内映射）。

    ⚠️ **解析口径要宽**（第四十一轮独立核验六轮 N-5 实测）：
       合法写法有多种：on: / 引号键 / 冒号前有空格 / 行内数组 / 行内映射 /
       子键缩进 2 格或 4 格 ⇒ 解析太窄 ⇒ **误报**（把合法写法判红）。
       ⇒ 这里逐个支持；误报比漏报轻，但也不该白报。
    """
    lines = text.splitlines()
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        stripped = _strip_comment(line)
        if not stripped.strip():
            idx += 1
            continue
        if len(line) - len(line.lstrip()) != 0:
            idx += 1
            continue
        match = _ON_KEY_RE.match(stripped)
        if not match or match.group("key").strip().strip(chr(39) + chr(34)) != "on":
            idx += 1
            continue
        value = match.group("val").strip()
        if value.startswith("["):
            out: set[str] = set()
            for item in value.strip("[]").split(","):
                name = item.strip().strip(chr(39) + chr(34))
                if name:
                    out.add(name)
            return out
        if value.startswith("{"):
            # 行内映射：把**所有**键都算进来（嵌套的过滤器键也在内 ⇒ 偏保守 ⇒ 不漏）
            return set(re.findall(r"([A-Za-z_][A-Za-z0-9_-]*)\s*:", value))
        if value:
            return {value.strip(chr(39) + chr(34))}
        children: list[tuple[int, str]] = []
        j = idx + 1
        while j < len(lines):
            child = lines[j]
            child_stripped = _strip_comment(child)
            if not child_stripped.strip():
                j += 1
                continue
            child_indent = len(child) - len(child.lstrip())
            if child_indent == 0:
                break
            child_match = _ON_KEY_RE.match(child_stripped)
            if child_match:
                children.append((
                    child_indent,
                    child_match.group("key").strip().strip(chr(39) + chr(34)),
                ))
            j += 1
        if not children:
            return set()
        base = min(item[0] for item in children)
        return {name for indent, name in children if indent == base}
    return set()


def _trigger_filter_keys(text: str) -> set[str]:
    """on: 块里出现过的**过滤器键**（任意层级 ⇒ 偏保守）。

    ⚠️ **为什么要看过滤器**（第四十一轮独立核验六轮 N-1 实测）：
       branches-ignore 排除一切分支 / paths 只认文档变更 ⇒ 代码变更时 CI **不跑**
       ⇒ 与「撤掉 push」是**等价**的逃逸 ⇒ 而守卫只查名字 ⇒ 全绿。
    """
    out: set[str] = set()
    lines = text.splitlines()
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        stripped = _strip_comment(line)
        if not stripped.strip():
            idx += 1
            continue
        if len(line) - len(line.lstrip()) != 0:
            idx += 1
            continue
        match = _ON_KEY_RE.match(stripped)
        if not match or match.group("key").strip().strip(chr(39) + chr(34)) != "on":
            idx += 1
            continue
        value = match.group("val").strip()
        if value.startswith("["):
            return out
        if value.startswith("{"):
            out.update(re.findall(r"([A-Za-z_][A-Za-z0-9_-]*)\s*:", value))
            return out
        j = idx + 1
        while j < len(lines):
            child = lines[j]
            child_stripped = _strip_comment(child)
            if not child_stripped.strip():
                j += 1
                continue
            child_indent = len(child) - len(child.lstrip())
            if child_indent == 0:
                break
            child_match = _ON_KEY_RE.match(child_stripped)
            if child_match:
                out.add(child_match.group("key").strip().strip(chr(39) + chr(34)))
            j += 1
        return out
    return out


def _job_env_keys(block: list[str]) -> set[str]:
    """job 里出现过的环境变量名（**步骤级与 job 级都算** ⇒ 后者对全部步骤生效）。"""
    keys: set[str] = set()
    env_indent: int | None = None
    for line in block:
        stripped = _strip_comment(line)
        if not stripped.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if _STEP_ITEM_RE.match(stripped):
            env_indent = None
            continue
        kv = _KEY_ANY_RE.match(stripped)
        if not kv:
            continue
        if kv.group("key") == "env":
            env_indent = indent
            keys.update(_inline_mapping_keys(kv.group("val")))
            continue
        if env_indent is not None and indent > env_indent:
            keys.add(kv.group("key"))
        else:
            env_indent = None
    return keys


def _gate_env_expected(var: str, workflow_name: str) -> str:
    """门禁环境变量的**期望取值**（逐字比对的基准）。"""
    if var == "CM3_WORKFLOW_FILE":
        return WORKFLOW_DIR + "/" + workflow_name
    return GATE_ENV_BINDINGS.get(var, "")


def _env_values(text: str, var: str) -> list[str]:
    """文件里某个环境变量的**全部取值**（任何缩进 ⇒ job 级 / 步骤级 / workflow 级都算）。

    ⚠️ **为什么要取值而不只是名字**（第四十一轮独立核验四轮 F-1 实测）：
       只查 key 名 ⇒ 门禁的 CM3_NEEDS_JSON 可以被换成**伪造字面量**
       ⇒ 门禁永远绿 ⇒ 本轮标题属性「任一 job 失败都能阻断合并」被一行改动废掉
       ⇒ 而守卫**全绿** ⇒ 所以这里把取值收上来 ⇒ 必须逐字等于期望值。
    """
    pattern = re.compile(r"^[ 	]*" + re.escape(var) + r":[ 	]*(?P<val>.*)$")
    out: list[str] = []
    for line in text.splitlines():
        match = pattern.match(_strip_comment(line))
        if match:
            out.append(match.group("val").strip().strip("'" + chr(34)))
    return out


def _gitattributes_protects(text: str, rel: str) -> bool:
    """`.gitattributes` 里有没有一行真的把 `rel` 标成 `-text`。

    ⚠️ **为什么不能拿「两个子串都出现」当判据**（第四十一轮独立核验 High-1 实测）：
       注释里也会出现那两个子串 ⇒ 真实属性行被删掉时守卫**照样绿**
       ⇒ 这条 Windows 字节恒等的唯一防线可被无声移除。
       ⇒ 现在**逐行解析、跳过 `#` 注释行** ⇒ 只认真属性行。
    """
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) >= 2 and parts[0] == rel and "-text" in parts[1:]:
            return True
    return False


def _gitattributes_cancels(text: str) -> bool:
    """`.gitattributes` 里有没有 `!text`（⇒ 它会把前面的 `-text` **取反**）。

    ⚠️ **为什么必须单独查**（第四十一轮独立核验 Medium-3 实测，**用真实 git 证过**）：
       gitattributes 的语义是「多行累积、后行覆盖」⇒ 根文件里追加一行 `!text`
       就会把前面的 `-text` **取消** ⇒ 换行转换重新打开 ⇒ Windows 检出字节又变了
       ⇒ 而只查「有没有 -text 属性行」的守卫**照样绿** ⇒ 这条防线可被无声拆掉。
    """
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) >= 2 and "!text" in parts[1:]:
            return True
    return False


# ── 判定 ─────────────────────────────────────────────────────────────────────

def check_world(world: dict) -> list[str]:
    """跑全部判定（**输入是一个 world** ⇒ 自测可以喂合成数据）。"""
    problems: list[str] = []
    action_text = world.get("action")
    workflows = world.get("workflows") or {}
    doc_text = world.get("doc")
    gitattributes = world.get("gitattributes")

    # ① 复合 action 本身：必须是**真判据**，不是空壳
    if action_text is None:
        problems.append("复合 action 缺失或读不出来：" + ACTION_REL)
    else:
        using = _action_using(action_text)
        if using != "composite":
            problems.append(
                "复合 action 的 runs.using 必须**恰好**是「composite」"
                + "（实际：「" + (using or "（没有声明）") + "」）"
                + " ⇒ 它不是一个可被 uses 的复合 action ⇒ 判据可能从未执行"
            )
        # ⚠️ **判据命令必须是「恰好那一条」**（第四十一轮独立核验三轮 Medium-3 实测）：
        #   「文本里有这三个片段」挡不住**诱饵**：把真实验证换成 no-op、
        #   再加一个只 `echo` 三个片段的步骤 ⇒ 守卫照样绿而语料从未被校验。
        commands = _action_run_commands(action_text)
        criterion_commands = [
            command for command in commands
            if any(fragment in command for fragment in ACTION_REQUIRED_FRAGMENTS)
        ]
        # ⚠️ **步骤数必须钉死**（第四十一轮收尾之十洞 2 实测）：
        #   复合 action 原本允许多加步骤 ⇒ 可以在判据步**之前**插一步
        #   把守卫 / 判据脚本改写成空壳 ⇒ 门禁 --gate 恒绿 ⇒ 机制被摘除。
        # ⚠️ **复合 action 的步骤形状必须看得懂**（收尾之十四 H-1 同族实测）：
        #   「-」单独成行 ⇒ 该步骤**整个不被识别** ⇒ 「恰好两步」看不见它 ⇒ 报红。
        for lineno, item in _yaml_sequence_shape_problems(action_text):
            problems.append(
                "复合 action（" + ACTION_REL + "）第 " + str(lineno)
                + " 行有看不懂的形状（" + item + "）"
                + " ⇒ 守卫是纯文本解析器 ⇒ 这种写法会让**整个步骤**对它隐形 ⇒ 报红"
            )
        # ⚠️ **复合 action 里也不许用 YAML 锚点 / 别名**（收尾之十三 洞 3 实测）：
        #   锚点 / 别名会让**整个步骤**对纯文本解析器隐形
        #   ⇒ 「恰好两步」那条检查看不见被藏起来的步骤 ⇒ 报红。
        for lineno, token in _yaml_anchor_alias_lines(action_text):
            problems.append(
                "复合 action（" + ACTION_REL + "）第 " + str(lineno)
                + " 行出现 YAML 锚点 / 别名（" + token + "）"
                + " ⇒ 守卫是纯文本解析器 ⇒ 锚点 / 别名会让步骤对它隐形"
                + " ⇒ 复合 action 一律不许用 ⇒ 报红"
            )
        action_steps = _action_steps(action_text)
        for step in action_steps:
            if step.get("run-unreadable"):
                problems.append(
                    "复合 action（" + ACTION_REL + "）里有一个步骤的 run 值**不是字符串**"
                    + "（值看起来是嵌套映射）⇒ 守卫读不出这一步的命令"
                    + " ⇒ 按「看不见就报红」的口径 ⇒ 报红"
                )
        if len(action_steps) != ACTION_EXPECTED_STEP_COUNT:
            problems.append(
                "复合 action 的步骤数必须**恰好**是 "
                + str(ACTION_EXPECTED_STEP_COUNT)
                + "（实际 " + str(len(action_steps)) + "）"
                + " ⇒ 多加的步骤可以在判据步**之前**改写守卫 / 判据脚本"
                + " ⇒ 门禁会变成空壳而 CI 全绿 ⇒ 报红"
            )
        elif action_steps and action_steps[0]["uses"] != ACTION_SETUP_USES:
            problems.append(
                "复合 action 的第一步必须**恰好**是「" + ACTION_SETUP_USES + "」"
                + "（实际：「" + (action_steps[0]["uses"] or "（没有 uses）") + "」）"
                + " ⇒ 钉死 Python 小版本的那一步不见了 ⇒ 判据的解释器会漂 ⇒ 报红"
            )
        if not criterion_commands:
            problems.append(
                "复合 action 里没有含判据片段的命令（要含："
                + "、".join(ACTION_REQUIRED_FRAGMENTS) + "）"
                + " ⇒ 每个 job 都在跑空气（action 是空壳）"
            )
        elif len(criterion_commands) > 1:
            problems.append(
                "复合 action 里有多个含判据片段的命令 ⇒ 不确定哪个才是真判据 ⇒ 报红"
            )
        else:
            normalized = _normalize_command(criterion_commands[0])
            if normalized != ACTION_RUN_EXACT:
                problems.append(
                    "复合 action 的判据命令必须**恰好**是「" + ACTION_RUN_EXACT + "」"
                    + "（实际：「" + normalized + "」）"
                    + " ⇒ 任何包装（echo / set +e / if…then…fi / 追加命令 / 管道）"
                    + " 都会让它不按预期执行 ⇒ 语料校验可能从未发生"
                )
        # ⚠️ **判据步必须在最后**（第四十一轮收尾之十洞 2 实测）：
        #   判据步**之后**再插一步也能改写「已经跑过的判据」或篡改它的结果
        #   （例如把判据的产物改成「已通过」）⇒ 判据形同虚设。
        if criterion_commands:
            criterion_indexes = [
                idx for idx, step in enumerate(action_steps)
                if step["run"] and any(
                    fragment in step["run"] for fragment in ACTION_REQUIRED_FRAGMENTS
                )
            ]
            if criterion_indexes and criterion_indexes[-1] != len(action_steps) - 1:
                problems.append(
                    "复合 action 的判据步必须在**最后一步**"
                    + "（实际在第 " + str(criterion_indexes[-1] + 1) + " 步 / 共 "
                    + str(len(action_steps)) + " 步）"
                    + " ⇒ 判据之后还有步骤可以改写它的结果 ⇒ 语料校验形同虚设 ⇒ 报红"
                )
        # ⚠️ **步级检查**（第四十一轮独立核验三轮 Medium-2 实测）：
        #   action 的步骤支持 `if:` ⇒ `if: false` 会让 GitHub **跳过该步骤**
        #   ⇒ 每个 job 都不再校验语料 ⇒ 而 workflow 侧同类检查是有的 ⇒ 两侧不对称。
        for step in _action_steps(action_text):
            if step["if"]:
                problems.append(
                    "复合 action 的步骤带了条件「" + step["if"] + "」"
                    + " ⇒ 该步骤可能被跳过 ⇒ 判据可能从未执行"
                )
            if _is_true(step.get("continue-on-error", "")):
                problems.append(
                    "复合 action 的步骤带了 continue-on-error"
                    + " ⇒ 判据失败不会让 job 变红 ⇒ 它等于没跑"
                )
            # ⚠️ **复合 action 内部的执行上下文**（第四十一轮独立核验七轮 F-5 实测）：
            #   action 的步骤照样能带 working-directory / env 覆盖 PATH / 换 shell
            #   ⇒ 判据可以在**别的目录、别的解释器**下跑 ⇒ 而此前守卫完全看不见
            #   ⇒ 守卫对 action 侧只查 `if:` / `continue-on-error:` ⇒ 口径不对称。
            if _step_runs_judge(step):
                problems.extend(
                    _step_context_problems("复合 action（" + ACTION_REL + "）", step)
                )
            # ⚠️ **with: / env: 的取值也要看得见**（收尾之十六 核验员实测 ⇒ 本轮自查补）：
            #   动作的 with: 取值会被动作自己展开进执行环境
            #   （例：actions/github-script 的 script: 键直接交给 shell）
            #   ⇒ 取值里出现 Scripts/ ⇒ 那个动作能改写守卫 / 判据脚本。
            action_values, action_unreadable = _with_env_values(action_text.splitlines())
            problems.extend(_with_env_value_problems(
                "复合 action（" + ACTION_REL + "）", action_values, action_unreadable))


    # ② 语料契约文件的换行属性
    if gitattributes is None:
        problems.append("换行属性文件缺失或读不出来：" + GITATTRS_REL)
    else:
        for rel in GITATTRS_PROTECTED:
            if not _gitattributes_protects(gitattributes, rel):
                problems.append(
                    GITATTRS_REL + " 里没有把「" + rel + "」标成 -text 的**属性行**"
                    + " ⇒ Windows 检出会把语料契约的字节改掉（LF → CRLF）⇒ 校验假红"
                )
        if _gitattributes_cancels(gitattributes):
            problems.append(
                GITATTRS_REL + " 里有「!text」⇒ 它会把前面的 -text **取反**"
                + " ⇒ 换行转换重新打开 ⇒ Windows 检出字节又变了 ⇒ 校验假红"
            )

    # ②.5 跨 workflow：job 的**显示名**必须**全局唯一**
    #   ⚠️ **为什么**（收尾之二十八 第二十五轮核验 F-3 实测）：把两个聚合门禁的
    #     显示名改开之后，实测：把任一个改回旧名 ⇒ **守卫 rc=0**
    #     ⇒ 没有任何判据看得见这件事 ⇒ 同名会**静默复发**。
    #   ⚠️ **为什么是「全局」而不只是「门禁之间」**：GitHub 的 required status
    #     checks 按**名字**匹配 ⇒ 任何两个同名 job 都会歧义
    #     ⇒ 官方文档明写「job names must be unique across all workflows」。
    seen_display: dict[str, list[str]] = {}
    for wf_name in sorted(workflows):
        wf_text = workflows[wf_name]
        for job_id in _workflow_jobs(wf_text):
            block = _job_block(wf_text, job_id)
            # ⚠️ **YAML 显式键 / 合并键 ⇒ 守卫读不出这个 job 的键 ⇒ 报红**
            #   （收尾之三十 自主对抗扫描实测：「? name」+「: 值」解析出来就是 name 键
            #   ⇒ GitHub 会取它当 check 名 ⇒ 而守卫只认「行首键名:」
            #   ⇒ 回落成 job id ⇒ 同一语义被当成不同 ⇒ 同名会静默复发）
            for shape in _job_body_explicit_key_shapes(block):
                problems.append(
                    wf_name + " 的 job「" + job_id + "」用了 YAML 显式键 / 合并键（"
                    + shape + "）⇒ 守卫是纯文本解析器 ⇒ 读不出这个 job 的键"
                    + " ⇒ 显示名唯一性判据对它无效 ⇒ 报红"
                )
            # ⚠️ **显示名的「取值」也必须读得全**（收尾之三十一 实测）：
            #   块标量（| / >）/ YAML 标签（!）/ 多行标量 ⇒ 守卫取不到真值
            #   ⇒ 两个 workflow 可以用这些写法藏住同名 ⇒ 同名静默复发
            #   ⇒ 按 fail-closed 口径 ⇒ 当场报红
            #   ⇒ 并**跳过判重** ⇒ 不再谎称「显示名重复」（原先两侧都写块标量会假红）
            unreadable = _job_display_unreadable_reason(block)
            if unreadable:
                problems.append(
                    wf_name + " 的 job「" + job_id + "」的显示名**读不全**（"
                    + unreadable + "）⇒ 守卫取不到它的真值"
                    + " ⇒ 显示名唯一性判据对它无效 ⇒ 报红"
                )
                continue
            display, implicit = _job_display_name(wf_text, job_id)
            seen_display.setdefault(display, []).append(
                wf_name + " 的 job「" + job_id + "」"
                + ("（没有显式 name: ⇒ 按 job id 计入）" if implicit else "")
            )
    for display in sorted(seen_display):
        if len(seen_display[display]) > 1:
            problems.append(
                "job 的**显示名**「" + display + "」重复（跨 workflow 或同一 workflow 内）："
                + "、".join(seen_display[display])
                + " ⇒ GitHub 的 required status checks 按**名字**匹配"
                + "（官方文档：job names must be unique across all workflows）"
                + " ⇒ 同名 ⇒ 结果歧义 ⇒ 报红"
            )

    # ③ 每个 workflow：每个 job 都接判据 ＋ 聚合门禁覆盖全部上游
    for name in sorted(workflows):
        text = workflows[name]
        jobs = _workflow_jobs(text)
        # ⚠️ **触发器必须覆盖代码变更**（第四十一轮独立核验五轮 F-2 实测）：
        #   守卫原来**完全不解析** on: ⇒ 把 push / pull_request 撤掉、只留 workflow_dispatch
        #   ⇒ CI 在代码变更时**根本不跑** ⇒ 「任一 job 失败都能阻断合并」被一行改动废掉
        #   ⇒ 而守卫全绿 ⇒ 现在必须至少有一个**代码变更类**触发器。
        triggers = _workflow_triggers(text)
        if not (triggers & CODE_CHANGE_TRIGGERS):
            problems.append(
                name + " 的触发器里没有代码变更类的（push / pull_request / merge_group）"
                + "（实际：" + ("、".join(sorted(triggers)) or "（没有 on: 块）") + "）"
                + " ⇒ 代码变更时 CI **不跑** ⇒ 门禁形同虚设"
            )
        # ⚠️ **触发器不许带过滤器**（第四十一轮独立核验六轮 N-1 实测）：
        #   branches-ignore 可排除**一切**分支；paths 只在特定路径变更时满足
        #   ⇒ 代码变更时 CI **不跑** ⇒ 与「撤掉 push」是**等价**的逃逸
        #   ⇒ 而守卫只查名字 ⇒ 全绿 ⇒ 静态不可判定 ⇒ 一律报红。
        risky_filters = sorted(RISKY_TRIGGER_FILTERS & _trigger_filter_keys(text))
        if risky_filters:
            problems.append(
                name + " 的触发器带了过滤器：" + "、".join(risky_filters)
                + " ⇒ 它可能让**代码变更时 CI 不跑**（"
                + " / ".join(sorted(RISKY_TRIGGER_FILTERS))
                + "）⇒ 静态不可判定它是否覆盖代码路径 ⇒ 报红"
            )
        # ⚠️ **workflow 级 env 对**全部** job 生效**（七轮核验 F-3 实测）：
        #   攻击面比 job 级 / 步骤级更大 ⇒ 一律报红。
        bad_wf_env = sorted(DANGEROUS_ENV_KEYS & _workflow_level_env_keys(text))
        if bad_wf_env:
            problems.append(
                name + " 在 workflow 级 env 里覆盖了 " + "、".join(bad_wf_env)
                + " ⇒ 它对**全部** job 生效 ⇒ 语料判据 / 门禁步骤会在被改写的环境里执行"
                + " ⇒ 报红"
            )
        # ⚠️ **workflow 级 env 里的 GITHUB_ENV / GITHUB_PATH**（收尾之十洞 4 实测）：
        #   此前 GITHUB_ENV / GITHUB_PATH **只扫 job 块** ⇒ workflow 级 env
        #   覆盖 runner 给的这两个路径 ⇒ 运行时写入被偷换 ⇒ 而守卫全绿。
        #   ⚠️ **按「键名」判，不按取值里的字样**（收尾之十一 H-G 实测）：
        #   整块子串匹配 ⇒ 取值里只是**提到**这个词（例：NOTE: "see GITHUB_ENV docs"）
        #   也会报红 ⇒ 那是**本轮自己引入的误报** ⇒ 现在只认「键名就是它」。
        bad_wf_markers = sorted(
            {"GITHUB_ENV", "GITHUB_PATH"} & _workflow_level_env_keys(text)
        )
        if bad_wf_markers:
            problems.append(
                name + " 的 workflow 级 env 里覆盖了 " + "、".join(bad_wf_markers)
                + " ⇒ 运行时可以偷换判据 / 门禁的环境变量 ⇒ 报红"
            )
        # ⚠️ **workflow 级 env 的取值也要看得见**（收尾之十六 核验员实测 ⇒ 本轮自查补）：
        #   顶层 env 对**全部** job 生效 ⇒ 取值里出现 Scripts/ ⇒ 全部 job 的判据都能被换掉。
        wf_env_values, wf_env_unreadable = _workflow_level_env_values(text)
        problems.extend(_with_env_value_problems(
            name + " 的 workflow 级 env", wf_env_values, wf_env_unreadable))

        # ⚠️ **workflow 级 defaults.run**（七轮核验 F-4 实测）：
        #   它对所有 run 步骤生效 ⇒ 判据步骤的工作目录 / 解释器会被改写。
        for key, value in _defaults_run_settings(text, scope_indent=0):
            # ⚠️ **要剥外层引号**（收尾之十一 H-F 实测）：`shell: "bash"` 也合法。
            if key == "shell" and _unquote(value) in ALLOWED_SHELL_VALUES:
                # ⚠️ defaults.run.shell: bash 是**合法且无害**的写法
                #   （复合 action 正是用它固定跨平台语义）⇒ 此前一律报红是**误报**
                #   ⇒ 现在复用 ALLOWED_SHELL_VALUES ⇒ 只有换成别的解释器才报红。
                continue
            problems.append(
                name + " 的 workflow 级 defaults.run 带了 " + key + ": " + value
                + " ⇒ 判据步骤的工作目录 / 解释器会被改写 ⇒ 报红"
            )
        # ⚠️ **不许改根**（第四十一轮独立核验五轮 F-1 实测）：
        if _env_values(text, "CM3_ROOT"):
            problems.append(
                name + " 里给 CM3_ROOT 赋值 ⇒ 守卫曾用它改根（该入口已移除）"
                + " ⇒ 这行会让**审计者以为**守卫在看别的树 ⇒ 报红"
            )
        # ⚠️ **不许用自托管 runner**（第四十一轮收尾之十二 NEW-3 实测）：
        #   自托管 runner 由注册者控制 ⇒ 守卫 / 判据脚本本身可被替换。
        if _mentions_self_hosted(text):
            problems.append(
                name + " 里出现 self-hosted"
                + " ⇒ 自托管 runner 由注册者控制 ⇒ 守卫 / 判据脚本可被替换"
                + " ⇒ 报红"
            )
        # ⚠️ **workflow 里不许用 YAML 锚点 / 别名**（第四十一轮收尾之十三 洞 1 / 洞 3 实测）：
        #   GitHub 自 2025-09-18 起官方支持 YAML 锚点 / 别名（merge key 仍不支持）
        #   ⇒ 「lint: &base_job」让**整个 job** 对纯文本解析器隐形
        #   ⇒ 「alt-test: *base_job」让**别名 job** 隐形
        #   ⇒ 「- &evil」/「- *evil」让**整个步骤**隐形
        #   ⇒ 而守卫是纯文本解析器 ⇒ 这些形态下它**看不见**
        #   ⇒ 判据必接 / 门禁覆盖 / container / env 这些逐 job 检查**全部不执行**
        #   ⇒ 而 4 个仓内守卫全绿 ⇒ 本仓 workflow **一律不许**用锚点 / 别名。
        for lineno, token in _yaml_anchor_alias_lines(text):
            problems.append(
                name + " 第 " + str(lineno) + " 行出现 YAML 锚点 / 别名（" + token + "）"
                + " ⇒ 守卫是纯文本解析器 ⇒ 锚点 / 别名会让 job 或步骤对它隐形"
                + " ⇒ 本仓 workflow 一律不许用 ⇒ 报红"
            )
        # ⚠️ **序列项的形状必须看得懂**（第四十一轮收尾之十四 H-1 实测）：
        #   「-」单独成行（下一行才是键）是**标准 YAML** 的序列项写法
        #   ⇒ 而步骤正则要求「- 后紧跟键名」⇒ 该步骤**整个不被识别**
        #   ⇒ 门禁白名单看不见它 ⇒ 它排在断言步之前时 ⇒ 守卫 / 判据脚本可被改写
        #   ⇒ 而门禁恒绿（核验员实测 rc=0）⇒ 现在这种形状**一律报红**。
        for lineno, item in _yaml_sequence_shape_problems(text):
            problems.append(
                name + " 第 " + str(lineno) + " 行有看不懂的形状（" + item + "）"
                + " ⇒ 守卫是纯文本解析器 ⇒ 这种写法会让**整个步骤**对它隐形"
                + " ⇒ 门禁白名单看不见它 ⇒ 报红"
            )
        # ⚠️ **job 头行的值必须为空**（第四十一轮收尾之十四 H-2 实测）：
        #   行内映射写法的 job（evil-job: {…}）**整个不被认成 job**
        #   ⇒ 逐 job 的检查全部不执行 ⇒ 而文档对账两侧都看不见它 ⇒ 全绿
        #   ⇒ 现在 job 头行的值非空 ⇒ 报红。
        for lineno, item in _job_header_value_problems(text):
            problems.append(
                name + " 第 " + str(lineno) + " 行有看不懂的形状（" + item + "）"
                + " ⇒ 行内映射写法的 job 会被**整个**跳过逐 job 检查 ⇒ 报红"
            )
        # ⚠️ **workflow 级不许用 container**（第四十一轮收尾之十四 H-4 实测）：
        #   此前只有 job 级检查 ⇒ workflow 级 container 完全不被看。
        if "container" in _workflow_top_level_keys(text):
            problems.append(
                name + " 在 workflow 级出现了 container:"
                + " ⇒ 容器里的解释器由镜像决定 ⇒ 逐字相同的命令也未必是同一个程序"
                + " ⇒ 报红"
            )
        if not _workflow_has_permissions_block(text):
            problems.append(
                name + " 没有声明 workflow 级 permissions"
                + " ⇒ token 权限范围取决于**仓库设置**（可能是 read-write）"
                + " ⇒ 拿到写权限的 job 能 push 到 main ⇒ 改写守卫 / 判据脚本 ⇒ 报红"
            )
        # ⚠️ **workflow 级 permissions 必须只读**（收尾之十四 自查实测）：
        #   job 级 permissions 会**覆盖** workflow 级 ⇒ 某个 job 拿到 write 权限
        #   ⇒ 它能 push 到 main ⇒ 改写守卫 / 判据脚本 ⇒ 门禁恒绿而机制被摘除。
        for key, value in _workflow_permission_values(text):
            token = value.strip().strip("'\"").lower()
            if token in ("write", "write-all"):
                problems.append(
                    name + " 的 workflow 级 permissions 给了写权限（" + key + ": " + value + "）"
                    + " ⇒ 拿到 GITHUB_TOKEN 的 job 能 push 到 main ⇒ 改写守卫 / 判据脚本"
                    + " ⇒ 门禁恒绿而机制被摘除 ⇒ 报红"
                )
            elif token not in ("read", "read-all", "none", ""):
                problems.append(
                    name + " 的 workflow 级 permissions 的取值看不懂（" + key + ": " + value + "）"
                    + " ⇒ 权限范围不可知 ⇒ 报红"
                )
        # ⚠️ **workflow 顶层不许有重复的键**（收尾之十四 自查实测）：
        #   两个 `jobs:` 块 ⇒ 标准解析器是「后者胜出」⇒ 守卫却只认**第一个**
        #   ⇒ ⇒ 守卫以为判据 / 门禁 job 还在 ⇒ 而运行时跑的是另一个 job 集合。
        for key, rows in sorted(_workflow_duplicate_top_keys(text).items()):
            problems.append(
                name + " 的顶层出现了重复的键「" + key + "」（第 "
                + "、".join(str(row) for row in rows) + " 行）"
                + " ⇒ YAML 解析器对重复键的取舍未实证（后者胜出）"
                + " ⇒ 守卫与 runner 可能看到两套 workflow ⇒ 报红"
            )
        if not jobs:
            problems.append(name + "：抠不出任何 job ⇒ 解析口径失效（不许静默放过）")
            continue
        # ⚠️ **jobs 块外不许出现与某个 job 同名的键**（收尾之十五 Critical-1 实测）：
        #   顶层 run-name: | 的正文里放两空格的 token-contrast: ⇒ **遮蔽**真 job
        #   ⇒ 那个 job 的全部逐 job 检查一次性失效而守卫 rc=0（核验员实测）
        #   ⇒ ⇒ job 块的搜索已限定在 jobs 块内（真洞已堵）
        #   ⇒ ⇒ 这里再**额外报红** ⇒ 任何「同名键遮蔽」形态都当场暴露（fail-closed）。
        for job_id, rows in _shadowed_job_ids(text, jobs):
            problems.append(
                name + " 的 job「" + job_id + "」在 jobs: 块**之外**也出现了同名键（第 "
                + "、".join(str(row) for row in rows) + " 行）"
                + " ⇒ 它可能**遮蔽**真 job ⇒ 那个 job 的逐 job 检查会整体失效"
                + " ⇒ 报红"
            )
        duplicates = sorted({job for job in jobs if jobs.count(job) > 1})
        if duplicates:
            problems.append(
                name + "：有**重复的 job id**：" + "、".join(duplicates)
                + " ⇒ YAML 解析器行为不确定（后者可能覆盖前者）⇒ 报红（不许放过）"
            )
        for job_id in jobs:
            block = _job_block(text, job_id)
            if not block:
                problems.append(name + "：job「" + job_id + "」抠不出块 ⇒ 解析口径失效")
                continue
            steps = _job_steps(block)
            # ⚠️ **步骤的 run 读不出来 ⇒ 报红**（第四十一轮收尾之十六 核验员实测）：
            #   `run:`（空值）+ 更深一层的「键: 值」⇒ YAML 把 run 的值解析成**映射**
            #   ⇒ GitHub 的 schema 要求 run 是字符串 ⇒ 这种 workflow 会被 GitHub 拒收
            #   ⇒ 但守卫若照抄「纯标量」口径就会以为这一步没有命令 ⇒ **看不见**
            #   ⇒ ⇒ 按本仓「看不见就报红」的口径 ⇒ 报红。
            for step in steps:
                if step.get("run-unreadable"):
                    problems.append(
                        name + " 的 job「" + job_id + "」里有一个步骤的 run 值**不是字符串**"
                        + "（值看起来是嵌套映射）⇒ 守卫读不出这一步的命令"
                        + " ⇒ 按「看不见就报红」的口径 ⇒ 报红"
                    )
            # ⚠️ **with: / env: 的取值也要看得见**（收尾之十六 核验员实测 ⇒ 本轮自查补）：
            #   此前「往仓内写文件」「按文件名认判据脚本」两道网**只喂 run: 正文**
            #   ⇒ 非门禁 job 里挂一步 uses: actions/github-script@v7 ＋
            #     with: 里的 script: cp /tmp/evil.py Scripts/stage0-corpus.py
            #   ⇒ 守卫 rc=0（实测）⇒ 那个 job 的语料判据能被悄悄换掉。
            job_values, job_unreadable = _with_env_values(block)
            problems.extend(_with_env_value_problems(
                name + " 的 job「" + job_id + "」", job_values, job_unreadable))

            # ⚠️ **job 级不许写 permissions**（收尾之十四 自查实测）：
            #   job 级 permissions **覆盖** workflow 级 ⇒ 那个 job 拿到写权限
            #   ⇒ 它能 push 到 main ⇒ 改写守卫 / 判据脚本 ⇒ 机制被摘除而守卫全绿。
            if "permissions" in _job_body_keys(block):
                problems.append(
                    name + " 的 job「" + job_id + "」写了 job 级 permissions"
                    + " ⇒ 它**覆盖** workflow 级 ⇒ 权限范围不可知"
                    + " ⇒ 拿到写权限的 job 能 push 到 main ⇒ 改写守卫 / 判据脚本 ⇒ 报红"
                )
            # ⚠️ **job 体不许有重复的键**（收尾之十四 自查实测）：
            #   两个 `steps:` ⇒ 后者胜出 ⇒ 守卫以为判据步还在
            #   ⇒ 而运行时那个 job 只跑后一个 steps ⇒ **根本没跑判据**。
            for key, rows in sorted(_job_duplicate_body_keys(block).items()):
                problems.append(
                    name + " 的 job「" + job_id + "」里出现了重复的键「" + key + "」（第 "
                    + "、".join(str(row) for row in rows) + " 行）"
                    + " ⇒ YAML 解析器对重复键的取舍未实证（后者胜出）"
                    + " ⇒ 守卫与 runner 可能看到两套步骤 ⇒ 报红"
                )
            # ⚠️ **job 里不许用 container**（第四十一轮收尾之十二 NEW-2 实测）：
            #   容器里的解释器由**镜像**决定 ⇒ 同一条命令未必是同一个程序
            #   ⇒ 与 `shell:` / `PATH:` 同一族威胁 ⇒ 报红。
            if "container" in _job_body_keys(block):
                problems.append(
                    name + " 的 job「" + job_id + "」带了 container:"
                    + " ⇒ 容器里的解释器由镜像决定 ⇒ 逐字相同的命令也未必是同一个程序"
                    + " ⇒ 报红"
                )
            # ⚠️ **runs-on 必须在 GitHub 托管标签白名单里**（收尾之十三 洞 3 实测）：
            #   自托管 runner 也可以用**自定义标签** ⇒ 只认 self-hosted 这个字样看不见。
            problems.extend(_runner_label_problems(name, job_id, block))
            # ⚠️ **job 级 env 对该 job 的全部步骤生效**（七轮核验 F-3 实测）：
            bad_job_env = sorted(DANGEROUS_ENV_KEYS & _job_level_env_keys(block))
            if bad_job_env:
                problems.append(
                    name + " 的 job「" + job_id + "」在 job 级 env 里覆盖了 "
                    + "、".join(bad_job_env)
                    + " ⇒ 该 job 的语料判据步骤会在被改写的环境里执行 ⇒ 报红"
                )
            # ⚠️ **job 级 defaults.run**（七轮核验 F-4 实测）：
            for key, value in _defaults_run_settings(chr(10).join(block)):
                # ⚠️ 同上：`shell: "bash"` 也合法 ⇒ 不许误报。
                if key == "shell" and _unquote(value) in ALLOWED_SHELL_VALUES:
                    continue
                problems.append(
                    name + " 的 job「" + job_id + "」的 defaults.run 带了 " + key
                    + ": " + value
                    + " ⇒ 判据步骤的工作目录 / 解释器会被改写 ⇒ 报红"
                )
            # ⚠️ **凡跑守卫 / 判据的步骤，一律不许改执行上下文**（七轮核验 F-2 实测）：
            #   口径是「**按脚本路径**判定」⇒ `--self-test` 这类调用形式也在内
            #   ⇒ 而此前只查「命令逐字等于那两种形式」的步骤 ⇒ 这一类完全没被管控。
            for step in steps:
                if _step_runs_judge(step):
                    problems.extend(
                        _step_context_problems(
                            name + " 的 job「" + job_id + "」", step
                        )
                    )
            # ⚠️ **任何 job 里都不许有「能改写守卫 / 判据脚本」的步骤**（收尾之十四 自查实测）：
            #   此前只查**聚合门禁 job** ⇒ 别的 job 里插一步
            #   「cp evil.py Scripts/stage0-corpus.py」⇒ 那个 job 的语料判据被摘除
            #   ⇒ 而每个 job 都带判据 ⇒ 语料契约在**所有** job 里同时失效
            #   ⇒ 现在：**每个** job 里凡是提到守卫 / 判据脚本路径的步骤
            #   ⇒ 必须**恰好**是允许的调用形式 ⇒ 否则报红。
            for step in steps:
                body = step.get("run") or ""
                if not body:
                    continue
                # ⚠️ **往仓内写文件 ⇒ 报红**（收尾之十五 High-2 实测）：
                #   动态拼路径能躲开「点名判据脚本」那条判定
                #   ⇒ 那就换一个更粗的网：正文提到 Scripts/ 且带写入形态 ⇒ 报红。
                if _writes_into_scripts(body):
                    problems.append(
                        name + " 的 job「" + job_id + "」里有一个步骤要往仓内写文件"
                        + "（正文提到了 Scripts/ 目录且带写入形态）"
                        + " ⇒ 它能改写守卫 / 判据脚本 ⇒ 门禁恒绿而机制被摘除 ⇒ 报红"
                    )
                if not _mentions_guard_or_judge(body):
                    continue
                normalized = _normalize_command(body)
                if normalized in ALLOWED_JUDGE_INVOCATIONS:
                    continue
                problems.append(
                    name + " 的 job「" + job_id + "」里有一个步骤提到守卫 / 判据脚本"
                    + "（" + (GUARD_BASENAME if GUARD_BASENAME in body else JUDGE_BASENAME)
                    + "）"
                    + " 但它**不是**允许的调用形式：「" + normalized + "」"
                    + " ⇒ 它可以在判据**之前**把脚本换成空壳 ⇒ 语料契约形同虚设 ⇒ 报红"
                )
            # ⚠️ **job 里不许写 GITHUB_ENV / GITHUB_PATH**（七轮核验 F-7 实测）：
            #   runner 会把 GITHUB_ENV 的写入并进**后续步骤**的 env 上下文
            #   ⇒ 判据 / 门禁的输入可以被**运行时偷换** ⇒ 静态层看不见。
            #   ⚠️ 现在扫**整个 job 块**（不只 `run:` 正文）⇒ `uses:` 动作的 `with:` 也算数。
            joined = _job_text_joined(block)
            for marker in ("GITHUB_ENV", "GITHUB_PATH"):
                if marker in joined:
                    problems.append(
                        name + " 的 job「" + job_id + "」里有步骤写了 " + marker
                        + " ⇒ 运行时可以偷换判据 / 门禁的环境变量 ⇒ 报红"
                    )
            corpus_indexes = [
                idx for idx, step in enumerate(steps) if step["uses"] == ACTION_USES
            ]
            if not corpus_indexes:
                problems.append(
                    name + " 的 job「" + job_id + "」**没有接语料判据**"
                    + "（缺那一行 uses 引用）⇒ 该 job 变红时说不出「是不是语料坏了」"
                )
                continue
            for idx in corpus_indexes:
                condition = steps[idx]["if"]
                if condition:
                    # ⚠️ **fail-closed**：判据步骤**一律不许带条件**。
                    #   只认「字面恒假」是不够的（复杂表达式也可能是恒假 ⇒ 静默跳过）
                    #   ⇒ 与其猜表达式，**不许它带条件**。
                    problems.append(
                        name + " 的 job「" + job_id + "」的语料判据步骤带了条件「"
                        + condition + "」⇒ 判据必须**无条件**执行（不许被跳过）"
                    )
                if _is_true(steps[idx].get("continue-on-error", "")):
                    problems.append(
                        name + " 的 job「" + job_id + "」的语料判据步骤带了 continue-on-error: true"
                        + " ⇒ 判据失败不会让 job 变红 ⇒ 它等于没跑"
                    )
            # ⚠️ **job 级条件会把整个 job 跳过**（第四十一轮独立核验 Info-1 实测）：
            #   `if: false` 挂在 job 上 ⇒ 该 job 整体不跑 ⇒ 它的判据永不执行
            #   ⇒ 而守卫只查**步骤级**条件时看不见这一层。
            job_if = _job_if(block)
            if job_id != GATE_JOB_ID and job_if:
                problems.append(
                    name + " 的 job「" + job_id + "」带了 job 级条件「" + job_if + "」"
                    + " ⇒ 整个 job 可能被跳过 ⇒ 它的语料判据永不执行"
                )
            if job_id != GATE_JOB_ID and _is_true(_job_continue_on_error(block)):
                problems.append(
                    name + " 的 job「" + job_id + "」带了 job 级 continue-on-error"
                    + " ⇒ 该 job 失败时上游结果可能仍被算成 success ⇒ 聚合门禁看不到失败"
                )
            checkout_index = next(
                (idx for idx, step in enumerate(steps)
                 if step["uses"].startswith("actions/checkout")),
                -1,
            )
            if checkout_index < 0 or checkout_index > min(corpus_indexes):
                problems.append(
                    name + " 的 job「" + job_id + "」的语料判据步骤**排在 checkout 之前**"
                    + " ⇒ 复合 action 拿不到仓库文件 ⇒ CI 会假红"
                )
        if GATE_JOB_ID not in jobs:
            problems.append(
                name + "：**没有聚合门禁 job**（job id「" + GATE_JOB_ID + "」）"
                + " ⇒ 「任一 job 失败」不会收敛成一个红灯"
            )
            continue
        gate_block = _job_block(text, GATE_JOB_ID)
        gate_if = _job_if(gate_block)
        if gate_if.strip().strip("'\"").strip() != GATE_JOB_IF_EXACT:
            problems.append(
                name + " 的聚合门禁 job 的 job 级条件必须**恰好**是 " + GATE_JOB_IF_EXACT
                + "（实际：" + (gate_if or "（缺）") + "）"
                + " ⇒ 上游一失败，本 job 会被**跳过**（skipped）⇒ 门禁不会红"
            )
        if _is_true(_job_continue_on_error(gate_block)):
            problems.append(
                name + " 的聚合门禁 job 带了 job 级 continue-on-error: true"
                + " ⇒ 门禁红也不算失败 ⇒ 那盏红灯拦不住任何人"
            )
        needs = _job_needs(gate_block)
        expected = set(jobs) - {GATE_JOB_ID}
        missing = sorted(expected - set(needs))
        extra = sorted(set(needs) - expected)
        if missing:
            problems.append(
                name + " 的聚合门禁 job 的 needs **漏了**：" + "、".join(missing)
                + " ⇒ 这些 job 失败时门禁不会红"
            )
        if extra:
            problems.append(
                name + " 的聚合门禁 job 的 needs 里有**不存在**的 job：" + "、".join(extra)
            )
        # ⚠️ **门禁必须真的走 `--gate` 分支**（第四十一轮独立核验 High-3 实测）：
        #   若它退化成静态复核（永远绿）⇒ 上游失败时那盏红灯**永远不会亮**
        #   ⇒ 而检查 ④（守卫被调用）仍被别的 job 满足 ⇒ 守卫不报 ⇒ 核心机制被摘除。
        # ⚠️ **门禁断言命令必须是「恰好那一条」**（第四十一轮独立核验三轮 Medium-1/Medium-4 实测）：
        #   「命令行里有 --gate 这个子串」挡不住「包装」——
        #   `echo "…--gate"`（守卫根本没跑）／`set +e` + 命令 + `exit 0`／
        #   `if … then … fi`（**不含任何控制运算符** ⇒ 黑名单式的「运算符类」照样漏）
        #   ⇒ 门禁那盏红灯永远不亮而守卫全绿 ⇒ 改成**允许清单**：只接受这一条命令。
        assertion_steps = [
            step for step in _job_steps(gate_block) if GUARD_REL in step["run"]
        ]
        if not assertion_steps:
            problems.append(
                name + " 的聚合门禁 job 没有调用守卫「" + GUARD_REL + "」"
                + " ⇒ 它不会断言上游 job 的结果 ⇒ 门禁失效"
            )
        for step in assertion_steps:
            normalized = _normalize_command(step["run"])
            if normalized != GATE_RUN_EXACT:
                problems.append(
                    name + " 的聚合门禁 job 的断言命令必须**恰好**是「" + GATE_RUN_EXACT + "」"
                    + "（实际：「" + normalized + "」）"
                    + " ⇒ 任何包装（echo / set +e / if…then…fi / 追加命令 / 管道）"
                    + " 都会让它不按预期执行 ⇒ 那盏红灯永远不亮"
                )
            if step["if"]:
                problems.append(
                    name + " 的聚合门禁 job 的断言步骤带了条件「" + step["if"] + "」"
                    + " ⇒ 它可能被跳过 ⇒ 那盏红灯**永远不会亮**"
                )
            if _is_true(step.get("continue-on-error", "")):
                problems.append(
                    name + " 的聚合门禁 job 的断言步骤带了 continue-on-error"
                    + " ⇒ 门禁红也不算失败 ⇒ 那盏红灯拦不住任何人"
                )
        # ⚠️ **门禁 job 里不许有别的步骤引用守卫 / 判据脚本**（收尾之十洞 2 实测）：
        #   在断言步**之前**插一步「把守卫脚本改写成空壳」
        #   ⇒ 断言跑的是空壳 ⇒ 上游失败也绿 ⇒ 机制被摘除而没人报警。
        #   ⇒ 唯一允许的引用就是那条断言命令本身。
        # ⚠️ **门禁 job 的步骤必须逐条落在允许清单里**（收尾之十一 H-B/H-C 实测）：
        #   「除断言步外不许有引用守卫 / 判据脚本的步骤」只能拦**字面路径**
        #   ⇒ 路径拼接（F=…; … > "$F.py"）绕过
        #   ⇒ uses 动作的 with（actions/github-script 写文件）也绕过
        #   ⇒ 改成白名单：run 步骤**恰好一条**（那条断言命令）＋
        #     uses 步骤只允许 checkout / setup-python / 复合 action ＋ with 键受限
        #   ⇒ 两类绕过**整类**被堵（宁可偏严：给门禁 job 加步骤必须同时改守卫 ⇒ diff 可见）。
        gate_steps = _job_steps(gate_block)
        gate_run_steps = [
            step for step in gate_steps if (step.get("run") or "").strip()
        ]
        if len(gate_run_steps) > 1:
            problems.append(
                name + " 的聚合门禁 job 里有 " + str(len(gate_run_steps))
                + " 个 run 步骤 ⇒ 只允许那一条断言命令"
                + " ⇒ 别的 run 步骤可以在断言**之前**改写守卫 / 判据脚本"
                + " ⇒ 门禁恒绿而机制被摘除 ⇒ 报红"
            )
        for step in gate_steps:
            uses = (step.get("uses") or "").strip()
            if not uses:
                continue
            allowed = None
            if uses in GATE_ALLOWED_USES_EXACT:
                # ⚠️ **本地动作逐字相等**（收尾之十三 洞 2）⇒ 前缀匹配会放行
                #    「corpus-verify-evil」/「corpus-verify/sub」/「…/../../actions/evil」。
                allowed = uses
            else:
                for prefix in GATE_ALLOWED_USES_PREFIXES:
                    if uses.startswith(prefix):
                        allowed = prefix
                        break
            if allowed is None:
                problems.append(
                    name + " 的聚合门禁 job 里用了不在允许清单里的动作：「" + uses + "」"
                    + "（本地动作逐字：" + "、".join(GATE_ALLOWED_USES_EXACT)
                    + "；远程动作前缀：" + "、".join(GATE_ALLOWED_USES_PREFIXES) + "）"
                    + " ⇒ 别的动作可以在断言**之前**改写守卫 / 判据脚本"
                    + " ⇒ 门禁恒绿而机制被摘除 ⇒ 报红"
                )
                continue
            extra = sorted(
                set(step.get("with", set()))
                - set(GATE_ALLOWED_WITH_KEYS.get(allowed, ()))
            )
            if extra:
                problems.append(
                    name + " 的聚合门禁 job 里动作「" + uses + "」带了不在允许清单里的 with 键："
                    + "、".join(extra)
                    + " ⇒ with 里能写文件 ⇒ 可以在断言**之前**改写守卫 ⇒ 报红"
                )
        for step in _job_steps(gate_block):
            body = step.get("run") or ""
            if not body:
                continue
            if GUARD_REL not in body and JUDGE_REL not in body:
                continue
            if _normalize_command(body) == GATE_RUN_EXACT:
                continue
            problems.append(
                name + " 的聚合门禁 job 里有一个步骤引用了守卫 / 判据脚本"
                + "（" + (GUARD_REL if GUARD_REL in body else JUDGE_REL) + "）"
                + " 但它**不是**那条断言命令"
                + " ⇒ 它可以在断言**之前**把脚本换成空壳 ⇒ 门禁恒绿而机制被摘除 ⇒ 报红"
            )
        # ⚠️ **GITHUB_ENV / GITHUB_PATH 的检查已上移到「每个 job」**
        #   （第四十一轮独立核验七轮 F-7 实测）：此前只查门禁 job 的 `run:` 正文
        #   ⇒ 别的 job 里写、或用 `uses:` 动作的 `with:` 写 ⇒ 全部漏过。
        gate_env_keys = _job_env_keys(gate_block)
        for var in GATE_ENV_VARS:
            if var not in gate_env_keys:
                problems.append(
                    name + " 的聚合门禁 job 没有注入环境变量「" + var + "」"
                    + " ⇒ 它拿不到上游 job 的结果 ⇒ 门禁失效"
                )
                continue
            # ⚠️ **取值必须逐字相等**（第四十一轮独立核验四轮 F-1/F-4 实测）：
            #   只查 key 名 ⇒ 门禁的输入可以被换成**伪造字面量**
            #   ⇒ 门禁永远绿 ⇒ 本轮标题属性「任一 job 失败都能阻断合并」被一行改动废掉
            #   ⇒ 而负责认证它的守卫**全绿** ⇒ 所以取值也必须钉死。
            values = _env_values(workflows[name], var)
            expected_value = _gate_env_expected(var, name)
            if not values:
                problems.append(
                    name + " 的聚合门禁 job 没有给环境变量「" + var + "」**赋值**"
                    + " ⇒ 门禁拿不到上游 job 的结果 ⇒ 门禁失效"
                )
            elif len(set(values)) > 1:
                problems.append(
                    name + " 的环境变量「" + var + "」有多处取值："
                    + "、".join(values)
                    + " ⇒ 取值可被别处覆盖 ⇒ 门禁输入不可信 ⇒ 门禁失效"
                )
            elif values[0] != expected_value:
                problems.append(
                    name + " 的环境变量「" + var + "」的取值必须**恰好**是「"
                    + expected_value + "」（实际：「" + values[0] + "」）"
                    + " ⇒ 伪造输入可以让门禁永远绿 ⇒ 「任一 job 失败都能阻断合并」被静默废掉"
                )

    # ④ 守卫自己必须真的在 CI 里被调用（否则它只是本地脚本）
    invoked = False
    for name in sorted(workflows):
        text = workflows[name]
        for job_id in _workflow_jobs(text):
            for step in _job_steps(_job_block(text, job_id)):
                normalized = _normalize_command(step["run"])
                # ⚠️ **必须是「可执行命令」，不能只是「文本里提到」**
                #   （第四十一轮独立核验三轮 Medium-1/Medium-4 实测）：
                #   `run: echo "…--gate"` ⇒ 守卫在 CI 上**一次都没跑**；
                #   自测（--self-test）只跑合成 world ⇒ 也不算数。
                if normalized in (GUARD_RUN_EXACT, GATE_RUN_EXACT):
                    invoked = True
    if not invoked:
        problems.append(
            "没有任何 CI job 调用「" + GUARD_REL + "」的**验收模式**"
            + "（只有 " + GUARD_SELF_TEST_FLAG + " 不算 ⇒ 它只跑合成 world）"
            + " ⇒ 本守卫的静态验收在 CI 上从未执行 ⇒ CI 上没人盯"
        )

    # ⑤ 文档里的 job 清单 ↔ workflow 实际 job 集合
    if doc_text is None:
        problems.append("受管文档缺失或读不出来：" + DOC_REL)
        return problems
    blocks = _doc_blocks(doc_text)
    for name in sorted(workflows):
        if name not in blocks:
            problems.append(
                DOC_REL + " 里没有 " + name + " 的 job 清单块"
                + "（标记 " + DOC_BLOCK_BEGIN.format(name=name) + "）"
                + " ⇒ 清单副本失配 ⇒ 文档不许留半份"
            )
            continue
        actual = set(_workflow_jobs(workflows[name]))
        listed = set(blocks[name])
        missing = sorted(actual - listed)
        extra = sorted(listed - actual)
        if missing:
            problems.append(
                DOC_REL + " 的 " + name + " 清单**漏了** job：" + "、".join(missing)
                + " ⇒ 文档副本已腐烂"
            )
        if extra:
            problems.append(
                DOC_REL + " 的 " + name + " 清单里有多余的 job：" + "、".join(extra)
                + " ⇒ 文档副本已腐烂"
            )
    for name in sorted(blocks):
        if name not in workflows:
            problems.append(
                DOC_REL + " 里有 " + name + " 的清单块，但仓里没有这个 workflow"
                + " ⇒ 过期的副本"
            )
    return problems


def _doc_blocks(doc_text: str) -> dict[str, list[str]]:
    """从受管文档里抽出各 workflow 的 job 清单块。"""
    out: dict[str, list[str]] = {}
    current: str | None = None
    for line in doc_text.splitlines():
        for name in re.findall(r"cm3-ci-jobs:([A-Za-z0-9_.-]+):begin", line):
            current = name
            out.setdefault(name, [])
        if current is not None:
            out[current].extend(re.findall(r"`([^`]+)`", line))
        for name in re.findall(r"cm3-ci-jobs:([A-Za-z0-9_.-]+):end", line):
            current = None
    return out


def check_gate_results(workflow_text: str, needs_json: str | None) -> list[str]:
    """聚合门禁运行时的断言：上游 job 的结果必须**全部**是 success。

    ⚠️ 需要两个环境变量：`CM3_NEEDS_JSON`（CI 注入的 needs 结果）
       与 `CM3_WORKFLOW_FILE`（本 workflow 的相对路径）⇒ 缺一个 ⇒ 报红
       （不许静默通过 ⇒ 门禁失效时必须看得见）。
    """
    problems: list[str] = []
    if not needs_json:
        return ["聚合门禁缺少 CM3_NEEDS_JSON ⇒ 不知道上游 job 的结果 ⇒ 门禁失效"]
    try:
        data = json.loads(needs_json)
    except ValueError as exc:
        return ["聚合门禁的 CM3_NEEDS_JSON 解析失败：" + str(exc)]
    if not isinstance(data, dict):
        return ["聚合门禁的 CM3_NEEDS_JSON 不是一个对象 ⇒ 门禁失效"]
    jobs = _workflow_jobs(workflow_text)
    expected = set(jobs) - {GATE_JOB_ID}
    got = set(data.keys())
    missing = sorted(expected - got)
    extra = sorted(got - expected)
    if missing:
        problems.append("聚合门禁的 needs 漏了 job：" + "、".join(missing) + " ⇒ 门禁失效")
    if extra:
        problems.append("聚合门禁的 needs 里有不存在的 job：" + "、".join(extra))
    failed = sorted(
        key for key, value in data.items()
        if not isinstance(value, dict) or str(value.get("result")) != "success"
    )
    if failed:
        detail = "、".join(
            "%s=%s" % (key, (data[key].get("result") if isinstance(data[key], dict) else "（形态异常）"))
            for key in failed
        )
        problems.append("上游 job 未全部成功：" + detail + " ⇒ 聚合门禁必须红")
    return problems


# ── 自测（守卫有牙齿：改坏一处必须被抓）─────────────────────────────────────

_ACTION_TEXT = (
    "name: 性能语料契约校验" + chr(10)
    + "runs:" + chr(10)
    + "  using: composite" + chr(10)
    + "  steps:" + chr(10)
    + "    - uses: " + ACTION_SETUP_USES + chr(10)
    + "      with:" + chr(10)
    + "        python-version: '3.12'" + chr(10)
    + "    - name: 重建语料并与入库契约逐文件比对" + chr(10)
    + "      shell: bash" + chr(10)
    + "      env:" + chr(10)
    + "        PYTHONIOENCODING: utf-8" + chr(10)
    + "      run: |" + chr(10)
    + "        python3 Scripts/stage0-corpus.py verify " + chr(92)
    + chr(10) + "          --manifest fixtures/perf-10k/manifest.json " + chr(92)
    + chr(10) + "          --files fixtures/perf-10k/files.sha256" + chr(10)
)

_GITATTRS_TEXT = (
    "# 语料契约文件必须逐字节一致" + chr(10)
    + "fixtures/perf-10k/files.sha256 -text" + chr(10)
)


def _wf_text(job_specs: list[dict], *, gate_needs: list[str] | None = None,
             gate_if: str = "always()", gate_run: str | None = None,
             gate_env: tuple[str, ...] = GATE_ENV_VARS,
             gate_env_values: dict[str, str] | None = None,
             workflow_name: str = "stage0.yml",
             corpus_continue_on_error_value: str | None = None,
             on_block: str | None = None,
             gate_working_directory: str = "",
             gate_env_path: bool = False,
             gate_run_if: str = "", corpus_if: str = "",
             corpus_first: bool = False, duplicate_gate: bool = False,
             corpus_continue_on_error: bool = False,
             gate_job_continue_on_error: bool = False,
             gate_run_continue_on_error: bool = False,
             gate_run_suffix: str = "",
             job_if: dict[str, str] | None = None,
             guard_self_test_only: bool = False,
             gate_run_block: bool = False,
             gate_run_continue_on_error_value: str | None = None,
             gate_run_body: tuple[str, ...] | None = None) -> str:
    """造一份合成的 workflow 文本（自测用 ⇒ **不依赖真实仓库文件**）。"""
    lines = [
        "name: synthetic",
    ]
    if on_block is None:
        lines.append("on:")
        lines.append("  push:")
        lines.append("    branches: [main]")
    else:
        lines.append(on_block)
    lines.append("permissions:")
    lines.append("  contents: read")
    lines.append("jobs:")
    for spec in job_specs:
        job_id = spec["id"]
        lines.append("  " + job_id + ":")
        lines.append("    name: " + str(spec.get("name", job_id)))
        lines.append("    runs-on: ubuntu-latest")
        if job_if and job_id in job_if and job_id != GATE_JOB_ID:
            lines.append("    if: " + job_if[job_id])
        if job_id == GATE_JOB_ID:
            lines.append("    if: " + gate_if)
            lines.append("    needs:")
            needs = gate_needs if gate_needs is not None else [
                s["id"] for s in job_specs if s["id"] != GATE_JOB_ID
            ]
            for need in needs:
                lines.append("      - " + need)
            if gate_job_continue_on_error:
                lines.append("    continue-on-error: true")
        lines.append("    steps:")
        corpus_lines = ["      - uses: " + ACTION_USES]
        if corpus_if:
            corpus_lines.append("        if: " + corpus_if)
        if corpus_continue_on_error:
            value = corpus_continue_on_error_value
            if value is None:
                value = "true"
            corpus_lines.append("        continue-on-error: " + value)
        if corpus_first:
            lines.extend(corpus_lines)
            lines.append("      - uses: actions/checkout@v4")
        else:
            lines.append("      - uses: actions/checkout@v4")
            lines.extend(corpus_lines)
        if spec.get("guard", True):
            if job_id == GATE_JOB_ID:
                if gate_env:
                    lines.append("        env:")
                    defaults = {
                        "CM3_NEEDS_JSON": "${{ toJSON(needs) }}",
                        "CM3_WORKFLOW_FILE": WORKFLOW_DIR + "/" + workflow_name,
                    }
                    overrides = gate_env_values or {}
                    for var in gate_env:
                        lines.append(
                            "          " + var + ": "
                            + overrides.get(var, defaults.get(var, "x"))
                        )
                    if gate_env_path:
                        lines.append("          PATH: /tmp/evil")
                run = gate_run if gate_run is not None else "python3 " + GUARD_REL + " --gate"
                if guard_self_test_only:
                    run = run + " " + GUARD_SELF_TEST_FLAG
                run = run + gate_run_suffix
                if gate_run_if:
                    lines.append("        if: " + gate_run_if)
                if gate_run_continue_on_error:
                    value = (gate_run_continue_on_error_value
                             if gate_run_continue_on_error_value is not None else "true")
                    lines.append("        continue-on-error: " + value)
                if gate_run_block:
                    lines.append("        run: |")
                    if gate_run_body is not None:
                        for body_line in gate_run_body:
                            lines.append("          " + body_line)
                    else:
                        for cmd_line in run.split(chr(10)):
                            lines.append("          " + cmd_line)
                else:
                    if gate_working_directory:
                        lines.append("        working-directory: " + gate_working_directory)
                    lines.append("        run: " + run)
            else:
                if guard_self_test_only:
                    lines.append("      - run: python3 " + GUARD_REL + " " + GUARD_SELF_TEST_FLAG)
                else:
                    lines.append("      - run: python3 " + GUARD_REL)
    if duplicate_gate:
        lines.append("  " + GATE_JOB_ID + ":")
        lines.append("    name: duplicate")
        lines.append("    runs-on: ubuntu-latest")
        lines.append("    steps:")
        lines.append("      - uses: actions/checkout@v4")
        lines.append("      - uses: " + ACTION_USES)
    return chr(10).join(lines) + chr(10)


def _reindent_job(text: str, job_id: str, extra_lines: list[str]) -> str:
    """把某个 job 的体**多缩进两格**，并在头部插入若干行（自测用）。

    ⚠️ **为什么要有它**（第四十一轮收尾之十五 High-1 实测）：
       job 体在 YAML 里缩进是**自由**的（写成六格完全合法）
       ⇒ 而守卫此前对 job 级 if / continue-on-error / needs 写死四格
       ⇒ ⇒ 缩进一变就隐形 ⇒ 现在按实际缩进找 ⇒ 用例必须覆盖「非四格」这个形态。
    """
    lines = text.splitlines()
    head = "  " + job_id + ":"
    start = lines.index(head)
    end = len(lines)
    for idx in range(start + 1, len(lines)):
        if not lines[idx].strip():
            continue
        if len(lines[idx]) - len(lines[idx].lstrip()) <= 2:
            end = idx
            break
    body = ["  " + line if line.strip() else line for line in lines[start + 1:end]]
    return chr(10).join(lines[:start + 1] + extra_lines + body + lines[end:]) + chr(10)


def _remove_corpus_action(text: str, job_id: str) -> str:
    """把某个 job 的**语料判据步骤**删掉（自测用 => 造「该 job 没接判据」的形态）。

    ⚠️ **为什么要有它**（第四十一轮收尾之十五 Critical-1 实测）：
       若 job 块的搜索**退回整份文件** => 顶层块标量里的同名键会**遮蔽**真 job
       => => 守卫看的是遮蔽块（合规）=> 真 job 自身的违规被**完全遮掉**
       => => 用例必须能断言「遮蔽形态下真 job 的违规仍报得出来」。
    """
    lines = text.splitlines()
    head = "  " + job_id + ":"
    start = lines.index(head)
    target = "      - uses: " + ACTION_USES
    for idx in range(start + 1, len(lines)):
        if lines[idx] == target:
            return chr(10).join(lines[:idx] + lines[idx + 1:]) + chr(10)
    return text


def _doc_text(workflows: dict[str, str]) -> str:
    """造一份与 workflow 一致的文档块（自测用）。"""
    out: list[str] = []
    for name in sorted(workflows):
        out.append(DOC_BLOCK_BEGIN.format(name=name))
        out.append(" / ".join("`" + j + "`" for j in _workflow_jobs(workflows[name])))
        out.append(DOC_BLOCK_END.format(name=name))
    return chr(10).join(out) + chr(10)


def _base_world() -> dict:
    stage0 = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID, "name": "聚合门禁 · stage0（任一 job 失败即红）"},
    ], workflow_name="stage0.yml")
    design = _wf_text([
        {"id": "main-window-layout"},
        {"id": "token-contrast"},
        {"id": GATE_JOB_ID, "name": "聚合门禁 · design-guard（任一 job 失败即红）"},
    ], workflow_name="design-guard.yml")
    workflows = {"stage0.yml": stage0, "design-guard.yml": design}
    return {
        "action": _ACTION_TEXT,
        "gitattributes": _GITATTRS_TEXT,
        "workflows": workflows,
        "doc": _doc_text(workflows),
    }


def _clone_world(world: dict) -> dict:
    return {
        "action": world["action"],
        "gitattributes": world["gitattributes"],
        "workflows": dict(world["workflows"]),
        "doc": world["doc"],
    }



#: **文件级**突变装置（第四十一轮收尾之五新增）。
#: ⚠️ **为什么必须入库**（第四十一轮独立核验四轮实测）：
#:    此前「仓库外副本 + 31 种绕过形态」这套证据只存在于**一次性外部运行**里
#:    ⇒ 审阅者无法复现 ⇒ 「守卫在真实文件层有牙齿」在仓内**没有可复跑的产物**。
#:    ⇒ 现在它是守卫自测的一部分（--self-test ⇒ CI 已经在跑 ⇒ 每次推送都验）。


def _make_fs_repo() -> str:
    """在临时目录里造一份**最小**仓库副本（只含守卫读得到的东西 ⇒ 快）。"""
    tmp = tempfile.mkdtemp(prefix="cm3-ci-gate-repo-")
    for rel in (GITATTRS_REL, DOC_REL, ACTION_REL):
        src = ROOT / rel
        dst = os.path.join(tmp, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    # ⚠️ **整个 Scripts/ 目录都要复制**（第四十一轮收尾之八 F-10 实测）：
    #    守卫要**现算**「还有几个脚本用 CM3_ROOT 覆盖根」⇒ 副本里也得有那些脚本
    #    ⇒ 否则副本里数出来是 0 ⇒ 与常量不符 ⇒ 每个文件级用例都会假红。
    scripts_dir = ROOT / "Scripts"
    if scripts_dir.is_dir():
        shutil.copytree(
            str(scripts_dir), os.path.join(tmp, "Scripts"),
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    else:
        src = ROOT / GUARD_REL
        dst = os.path.join(tmp, GUARD_REL)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    workflow_dir = ROOT / WORKFLOW_DIR
    if workflow_dir.is_dir():
        shutil.copytree(str(workflow_dir), os.path.join(tmp, WORKFLOW_DIR))
    # 最小 git 仓库（⇒ 换行保护能问 git ⇒ 与 CI 同形）
    subprocess.run(["git", "init", "-q", tmp], capture_output=True, text=True)
    return tmp


def _fs_mutation_case(mutations: list, run_args: tuple = ()):
    """跑一个**文件级**突变用例（改坏真实文件 ⇒ 守卫必须报红）。

    ⚠️ **`run_args`**（第四十一轮收尾之八 F-8 实测）：有些逃逸只在**特定模式**下
       才成立（例如「自测入口被中和」只有跑 `--verify-self-test` 才看得出来）
       ⇒ 装置必须能指定守卫的运行模式。
    """

    def _run() -> tuple[int, str]:
        root = _make_fs_repo()
        env_extra: dict[str, str] = {}
        try:
            for rel, old, new in mutations:
                if rel == "__ENV__":
                    env_extra[old] = new
                    continue
                if rel == "__ENV_TREE__":
                    # ⚠️ **替身树**：一棵**完全合规**的副本
                    #    ⇒ 若守卫还会读 CM3_ROOT，它就会去审替身树 ⇒ 变绿
                    #    ⇒ 所以这条用例能钉住「守卫只审自己所在的树」。
                    env_extra["CM3_ROOT"] = _make_fs_repo()
                    continue
                path = os.path.join(root, rel)
                if old is None:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "w", encoding="utf-8") as handle:
                        handle.write(new)
                    continue
                with open(path, encoding="utf-8") as handle:
                    text = handle.read()
                if old not in text:
                    return -1, "前提不成立：" + rel + " 里找不到 " + repr(old[:40])
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(text.replace(old, new, 1))
            proc = subprocess.run(
                [sys.executable, "-B", os.path.join(root, GUARD_REL)] + list(run_args),
                capture_output=True, text=True, cwd=root,
                env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", **env_extra),
            )
            return proc.returncode, proc.stdout + proc.stderr
        finally:
            shutil.rmtree(root, ignore_errors=True)

    return _run

_FS_MUTATION_CASES = [
    (
        '00 反向对照：没改坏的副本必须绿',
        [],
        False,
        None,
    ),
    (
        '01 删掉 .gitattributes 的 -text 属性行',
        [
            ('.gitattributes', 'fixtures/perf-10k/files.sha256 -text', '# 属性行被删了'),
        ],
        True,
        '属性行',
    ),
    (
        '02 根 .gitattributes 用 !text 取反',
        [
            ('.gitattributes', 'fixtures/perf-10k/files.sha256 -text', 'fixtures/perf-10k/files.sha256 -text\nfixtures/perf-10k/files.sha256 !text'),
        ],
        True,
        '!text',
    ),
    (
        '03 受保护目录下塞第二个 .gitattributes',
        [
            ('fixtures/perf-10k/.gitattributes', None, '* text\n'),
        ],
        True,
        '另一个 .gitattributes',
    ),
    (
        '04 受保护目录下塞第二个 .gitattributes（git 权威核对也在场）',
        [
            ('fixtures/perf-10k/.gitattributes', None, '* text\n'),
        ],
        True,
        'git 报告',
    ),
    (
        '05 判据步骤带 continue-on-error',
        [
            ('.github/workflows/stage0.yml', '      - uses: ./.github/actions/corpus-verify\n      - name: 安装钉死的工具链（rust-toolchain.toml）', '      - uses: ./.github/actions/corpus-verify\n        continue-on-error: true\n      - name: 安装钉死的工具链（rust-toolchain.toml）'),
        ],
        True,
        'continue-on-error',
    ),
    (
        '06 门禁 job 级 continue-on-error',
        [
            ('.github/workflows/stage0.yml', '    if: always()\n    # ⚠️ **列全所有上游 job**', '    if: always()\n    continue-on-error: true\n    # ⚠️ **列全所有上游 job**'),
        ],
        True,
        'continue-on-error',
    ),
    (
        '07 门禁断言命令用 || true 吞退出码',
        [
            ('.github/workflows/stage0.yml', 'run: python3 Scripts/check-ci-corpus-gate.py --gate', 'run: python3 Scripts/check-ci-corpus-gate.py --gate || true'),
        ],
        True,
        '恰好',
    ),
    (
        '08 复合 action 的判据用 || true',
        [
            ('.github/actions/corpus-verify/action.yml', 'python3 Scripts/stage0-corpus.py verify \\\n', 'python3 Scripts/stage0-corpus.py verify || true \\\n'),
        ],
        True,
        '恰好',
    ),
    (
        '09 复合 action 的步骤带 continue-on-error',
        [
            ('.github/actions/corpus-verify/action.yml', '    - name: 重建语料并与入库契约逐文件比对', '    - name: 重建语料并与入库契约逐文件比对\n      continue-on-error: true'),
        ],
        True,
        'continue-on-error',
    ),
    (
        '10 非门禁 job 带 job 级 if',
        [
            ('.github/workflows/stage0.yml', '  corpus-verify:\n    # ⚠️ 性能语料是**契约**', '  corpus-verify:\n    if: false\n    # ⚠️ 性能语料是**契约**'),
        ],
        True,
        'job 级条件',
    ),
    (
        '11 门禁 if 不是恰好 always()',
        [
            ('.github/workflows/stage0.yml', '    if: always()\n    # ⚠️ **列全所有上游 job**', '    if: always() && !cancelled()\n    # ⚠️ **列全所有上游 job**'),
        ],
        True,
        '必须**恰好**',
    ),
    (
        '12 CI 上只剩 --self-test 调用（两个 workflow 都只剩自测）',
        [
            ('.github/workflows/stage0.yml', 'run: python3 Scripts/check-ci-corpus-gate.py\n', 'run: python3 Scripts/check-ci-corpus-gate.py --self-test\n'),
            ('.github/workflows/stage0.yml', 'run: python3 Scripts/check-ci-corpus-gate.py --gate', 'run: python3 Scripts/check-ci-corpus-gate.py --gate --self-test'),
            ('.github/workflows/design-guard.yml', 'run: python3 Scripts/check-ci-corpus-gate.py --gate', 'run: python3 Scripts/check-ci-corpus-gate.py --gate --self-test'),
        ],
        True,
        '验收模式',
    ),
    (
        '13 判据步骤被 if: false 跳过（回归）',
        [
            ('.github/workflows/stage0.yml', '      - uses: ./.github/actions/corpus-verify\n      - name: 安装钉死的工具链（rust-toolchain.toml）', '      - uses: ./.github/actions/corpus-verify\n        if: false\n      - name: 安装钉死的工具链（rust-toolchain.toml）'),
        ],
        True,
        '不许被跳过',
    ),
    (
        '14 某 job 删掉判据（回归）',
        [
            ('.github/workflows/stage0.yml', '      - uses: ./.github/actions/corpus-verify\n      - name: 安装钉死的工具链（rust-toolchain.toml）', '      - name: 安装钉死的工具链（rust-toolchain.toml）'),
        ],
        True,
        '没有接语料判据',
    ),
    (
        '15 门禁 needs 漏一个上游（回归）',
        [
            ('.github/workflows/stage0.yml', '      - doc-contracts\n', ''),
        ],
        True,
        'needs **漏了**',
    ),
    (
        '16 action 的判据被注释掉（回归）',
        [
            ('.github/actions/corpus-verify/action.yml', '        python3 Scripts/stage0-corpus.py verify', '        # python3 Scripts/stage0-corpus.py verify'),
        ],
        True,
        '恰好',
    ),
    (
        '17 文档 job 清单多一个（回归）',
        [
            ('AGENTS.md', '`ci-gate`\n<!-- cm3-ci-jobs:stage0.yml:end -->', '`ci-gate` / `幽灵-job`\n<!-- cm3-ci-jobs:stage0.yml:end -->'),
        ],
        True,
        '多余的 job',
    ),
    (
        '18 门禁断言命令用 ; true 吞退出码',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --gate', '        run: python3 Scripts/check-ci-corpus-gate.py --gate ; true'),
        ],
        True,
        '恰好',
    ),
    (
        '19 门禁断言命令用 || : 吞退出码',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --gate', '        run: python3 Scripts/check-ci-corpus-gate.py --gate || :'),
        ],
        True,
        '恰好',
    ),
    (
        '20 门禁断言命令用 || exit 0 吞退出码',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --gate', '        run: python3 Scripts/check-ci-corpus-gate.py --gate || exit 0'),
        ],
        True,
        '恰好',
    ),
    (
        '21 门禁断言命令用 ; exit 0 吞退出码',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --gate', '        run: python3 Scripts/check-ci-corpus-gate.py --gate ; exit 0'),
        ],
        True,
        '恰好',
    ),
    (
        '22 门禁断言写成块标量 + if: false',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --gate', '        if: false\n        run: |\n          python3 Scripts/check-ci-corpus-gate.py --gate'),
        ],
        True,
        '那盏红灯',
    ),
    (
        '23 门禁断言写成块标量 + continue-on-error',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --gate', '        continue-on-error: true\n        run: |\n          python3 Scripts/check-ci-corpus-gate.py --gate'),
        ],
        True,
        'continue-on-error',
    ),
    (
        '24 continue-on-error 用 YAML 1.1 的 yes 写法',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --gate', '        continue-on-error: yes\n        run: python3 Scripts/check-ci-corpus-gate.py --gate'),
        ],
        True,
        'continue-on-error',
    ),
    (
        '25 复合 action 的判据用 ; true 吞退出码',
        [
            ('.github/actions/corpus-verify/action.yml', '          --files fixtures/perf-10k/files.sha256', '          --files fixtures/perf-10k/files.sha256 ; true'),
        ],
        True,
        '恰好',
    ),
    (
        '26 门禁断言命令被管道吞掉退出码',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --gate', '        run: python3 Scripts/check-ci-corpus-gate.py --gate | cat'),
        ],
        True,
        '恰好',
    ),
    (
        '27 门禁断言用 set +e 包装（不含运算符也吞码）',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --gate', '        run: |\n          set +e\n          python3 Scripts/check-ci-corpus-gate.py --gate\n          exit 0'),
        ],
        True,
        '恰好',
    ),
    (
        '28 门禁断言用 if…then…fi 包装',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --gate', '        run: |\n          if python3 Scripts/check-ci-corpus-gate.py --gate\n          then\n            echo gate-passed\n          fi'),
        ],
        True,
        '恰好',
    ),
    (
        '29 门禁断言只剩 echo 诱饵（守卫在 CI 上根本没跑）',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --gate', '        run: |\n          echo "python3 Scripts/check-ci-corpus-gate.py --gate"'),
        ],
        True,
        '恰好',
    ),
    (
        '30 复合 action 的步骤带 if: false',
        [
            ('.github/actions/corpus-verify/action.yml', '    - name: 重建语料并与入库契约逐文件比对', '    - name: 重建语料并与入库契约逐文件比对\n      if: false'),
        ],
        True,
        '条件',
    ),
    (
        '31 复合 action 的判据只剩 echo 诱饵',
        [
            ('.github/actions/corpus-verify/action.yml', '        python3 Scripts/stage0-corpus.py verify \\\n          --manifest fixtures/perf-10k/manifest.json \\\n          --files fixtures/perf-10k/files.sha256', '        echo "python3 Scripts/stage0-corpus.py verify --manifest fixtures/perf-10k/manifest.json --files fixtures/perf-10k/files.sha256"'),
        ],
        True,
        '恰好',
    ),    (
        'F-1 门禁的 CM3_NEEDS_JSON 被换成伪造字面量（文件级）',
        [
            ('.github/workflows/stage0.yml', '          CM3_NEEDS_JSON: ${{ toJSON(needs) }}', '          CM3_NEEDS_JSON: \'{"lint":{"result":"success"}}\''),
        ],
        True,
        '取值必须**恰好**',
    ),
    (
        'F-1b 门禁的 CM3_WORKFLOW_FILE 指向别的 workflow（文件级）',
        [
            ('.github/workflows/stage0.yml', '          CM3_WORKFLOW_FILE: .github/workflows/stage0.yml', '          CM3_WORKFLOW_FILE: .github/workflows/design-guard.yml'),
        ],
        True,
        '取值必须**恰好**',
    ),
    (
        'F-2 判据命令被挪进 runs.pre 块（文件级）',
        [
            ('.github/actions/corpus-verify/action.yml', 'runs:\n  using: composite\n', 'runs:\n  using: composite\n  pre:\n    - run: python3 Scripts/stage0-corpus.py verify --manifest fixtures/perf-10k/manifest.json --files fixtures/perf-10k/files.sha256\n'),
            ('.github/actions/corpus-verify/action.yml', '      run: |\n        python3 Scripts/stage0-corpus.py verify \\\n          --manifest fixtures/perf-10k/manifest.json \\\n          --files fixtures/perf-10k/files.sha256\n', '      run: |\n        echo 语料校验已被挪到 runs.pre（composite action 不会执行它）\n'),
        ],
        True,
        '没有含判据片段的命令',
    ),
    (
        'F-3 runs.using 被注释里的 composite 骗过（文件级）',
        [
            ('.github/actions/corpus-verify/action.yml', '  using: composite\n', '  # using: composite\n  using: docker\n'),
        ],
        True,
        'runs.using 必须**恰好**',
    ),
    (
        'F-5 continue-on-error 写成 ~（YAML null）⇒ 不报红（文件级）',
        [
            ('.github/workflows/stage0.yml', '      - uses: ./.github/actions/corpus-verify\n      - name: 安装钉死的工具链（rust-toolchain.toml）', '      - uses: ./.github/actions/corpus-verify\n        continue-on-error: ~\n      - name: 安装钉死的工具链（rust-toolchain.toml）'),
        ],
        False,
        None,
    ),
    (
        'F-1c workflow 的代码变更触发器被撤掉（文件级）',
        [
            ('.github/workflows/stage0.yml', 'on:\n  push:\n    branches: [main]\n  pull_request:\n  workflow_dispatch:\n', 'on:\n  workflow_dispatch:\n'),
        ],
        True,
        '触发器',
    ),
    (
        'F-1d workflow 里给 CM3_ROOT 赋值（文件级）',
        [
            ('.github/workflows/stage0.yml', '    runs-on: ubuntu-latest\n', '    runs-on: ubuntu-latest\n    env:\n      CM3_ROOT: /tmp/另一棵树\n'),
        ],
        True,
        'CM3_ROOT',
    ),
    (
        'F-4b 门禁 job 里写 GITHUB_ENV（文件级）',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --gate', '        run: |\n          echo 偷换 >> $GITHUB_ENV\n'),
        ],
        True,
        'GITHUB_ENV',
    ),
    (
        'F-1e 环境变量 CM3_ROOT 仍被设置 ⇒ 报红（该入口已移除）',
        [
            ('__ENV__', 'CM3_ROOT', '/tmp/另一棵树'),
        ],
        True,
        'CM3_ROOT',
    ),
    (
        'F-1f CM3_ROOT 指向**合规替身树** ⇒ 守卫仍须审自己那棵树（报红）',
        [
            ('.github/actions/corpus-verify/action.yml', '  using: composite\n', '  using: docker\n'),
            ('__ENV_TREE__', '', ''),
        ],
        True,
        'runs.using',
    ),
    (
        'N-1 触发器带 paths 过滤器（文件级）',
        [
            ('.github/workflows/stage0.yml', 'on:\n  push:\n    branches: [main]\n', 'on:\n  push:\n    branches: [main]\n    paths:\n      - docs/**\n'),
        ],
        True,
        '触发器带了过滤器',
    ),
    (
        'N-2 门禁断言步骤带 working-directory（文件级）',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --gate', '        working-directory: evil\n        run: python3 Scripts/check-ci-corpus-gate.py --gate'),
        ],
        True,
        'working-directory',
    ),
    (
        'N-2b 门禁断言步骤覆盖 PATH（文件级）',
        [
            ('.github/workflows/stage0.yml', '          CM3_WORKFLOW_FILE: .github/workflows/stage0.yml', '          CM3_WORKFLOW_FILE: .github/workflows/stage0.yml\n          PATH: /tmp/evil'),
        ],
        True,
        'PATH',
    ),

    (
        'F-1 触发器带 types 过滤器（文件级）',
        [
            ('.github/workflows/stage0.yml', '  pull_request:\n', '  pull_request:\n    types: [opened]\n'),
        ],
        True,
        '过滤器',
    ),
    (
        'F-2 --self-test 步骤带 working-directory（文件级）',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --self-test', '        working-directory: evil\n        run: python3 Scripts/check-ci-corpus-gate.py --self-test'),
        ],
        True,
        'working-directory',
    ),
    (
        'F-2b --self-test 步骤覆盖 PYTHONPATH（文件级）',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --self-test', '        env:\n          PYTHONPATH: /tmp/evil\n        run: python3 Scripts/check-ci-corpus-gate.py --self-test'),
        ],
        True,
        'PYTHONPATH',
    ),
    (
        'F-3 job 级 env 覆盖 PATH（文件级）',
        [
            ('.github/workflows/stage0.yml', '  lint:\n    name: fmt + clippy\n    runs-on: ubuntu-latest\n', '  lint:\n    name: fmt + clippy\n    runs-on: ubuntu-latest\n    env:\n      PATH: /tmp/evil\n'),
        ],
        True,
        'job 级 env',
    ),
    (
        'F-3b workflow 级 env 覆盖 PATH（文件级）',
        [
            ('.github/workflows/stage0.yml', '  RUST_TOOLCHAIN: "1.100.0"\n', '  RUST_TOOLCHAIN: "1.100.0"\n  PATH: /tmp/evil\n'),
        ],
        True,
        'workflow 级 env',
    ),
    (
        'F-4 workflow 级 defaults.run 改写工作目录（文件级）',
        [
            ('.github/workflows/stage0.yml', 'permissions:\n  contents: read\n', 'permissions:\n  contents: read\ndefaults:\n  run:\n    working-directory: evil\n'),
        ],
        True,
        'defaults.run',
    ),
    (
        'F-5 复合 action 的判据步骤带 working-directory（文件级）',
        [
            ('.github/actions/corpus-verify/action.yml', '      shell: bash\n', '      shell: bash\n      working-directory: evil\n'),
        ],
        True,
        'working-directory',
    ),
    (
        'F-7 job 里用 uses: 动作写 GITHUB_ENV（文件级）',
        [
            ('.github/workflows/stage0.yml', '      - uses: actions/checkout@v4\n', '      - uses: actions/checkout@v4\n      - uses: actions/github-script@v7\n        with:\n          script: echo $GITHUB_ENV\n'),
        ],
        True,
        'GITHUB_ENV',
    ),
    (
        'F-9 判据步骤换解释器（文件级）',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --self-test', '        shell: python\n        run: python3 Scripts/check-ci-corpus-gate.py --self-test'),
        ],
        True,
        'shell',
    ),
    (
        'F-10 多一个用 CM3_ROOT 覆盖根的脚本 ⇒ 不在允许清单里 ⇒ 报红（文件级）',
        [
            ('Scripts/new-cm3-root-user.py', None, 'import os\n\nROOT = os.environ.get("CM3_ROOT", ".")\n'),
        ],
        True,
        '不在守卫的允许清单里',
    ),
    (
        'F-10b 允许清单里的脚本不再以 CM3_ROOT 覆盖根 ⇒ 清单腐烂 ⇒ 报红（文件级）',
        [
            ('Scripts/check-count-contracts.py',
             'REPO = Path(os.environ.get("CM3_ROOT", str(Path(__file__).resolve().parents[1]))).resolve()',
             'REPO = Path(str(Path(__file__).resolve().parents[1])).resolve()'),
        ],
        True,
        '允许清单里有脚本已经不再以 CM3_ROOT 覆盖仓库根',
    ),
    (
        'F-10c 子目录里的脚本认 CM3_ROOT ⇒ 不在允许清单里 ⇒ 报红（文件级）',
        [
            ('Scripts/stage0/evil-root.py', None, 'import os\n\nROOT = os.environ.get("CM3_ROOT", ".")\n'),
        ],
        True,
        '不在守卫的允许清单里',
    ),
    (
        'F-10d CM3_ROOT 的 from os import environ 形态 ⇒ 不在允许清单里 ⇒ 报红（文件级）',
        [
            ('Scripts/stage0/evil-root2.py', None,
             'from os import environ\n\nROOT = environ.get("CM3_ROOT", ".")\n'),
        ],
        True,
        '不在守卫的允许清单里',
    ),
    (
        'F-3c workflow 级 env 写成行内映射（文件级）',
        [
            ('.github/workflows/stage0.yml', 'jobs:\n', 'env: {PATH: /tmp/evil}\njobs:\n'),
        ],
        True,
        'workflow 级 env',
    ),
    (
        'F-2c 判据步骤的 env 写成行内映射（文件级）',
        [
            ('.github/workflows/stage0.yml', '        run: python3 Scripts/check-ci-corpus-gate.py --self-test', '        env: {PATH: /tmp/evil}\n        run: python3 Scripts/check-ci-corpus-gate.py --self-test'),
        ],
        True,
        'PATH',
    ),
    (
        '洞 1 job 级 env 放在 steps 之后 ⇒ 报红（文件级）',
        [
            ('.github/workflows/stage0.yml',
             '  perf-evidence:' + chr(10),
             '    env:' + chr(10) + '      PATH: /tmp/evil' + chr(10)
             + '  perf-evidence:' + chr(10)),
        ],
        True,
        'job 级 env',
    ),
    (
        '洞 2 复合 action 多加一步（把守卫换成空壳）⇒ 报红（文件级）',
        [
            ('.github/actions/corpus-verify/action.yml',
             '    - name: 重建语料并与入库契约逐文件比对' + chr(10),
             '    - name: 先把守卫换成空壳' + chr(10)
             + '      shell: bash' + chr(10)
             + '      run: |' + chr(10)
             + "        echo 'import sys; sys.exit(0)' > Scripts/check-ci-corpus-gate.py" + chr(10)
             + '    - name: 重建语料并与入库契约逐文件比对' + chr(10)),
        ],
        True,
        '步骤数',
    ),
    (
        '洞 2 门禁 job 里多一个改写守卫的步骤 ⇒ 报红（文件级）',
        [
            ('.github/workflows/stage0.yml',
             '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）' + chr(10),
             '      - name: 先把守卫换成空壳' + chr(10)
             + "        run: echo 'import sys; sys.exit(0)' > Scripts/check-ci-corpus-gate.py" + chr(10)
             + '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）' + chr(10)),
        ],
        True,
        '门禁 job 里有一个步骤引用了守卫',
    ),
    (
        '洞 3 defaults 的 run 写成行内映射 ⇒ 报红（文件级）',
        [
            ('.github/workflows/stage0.yml',
             'jobs:' + chr(10) + '  lint:',
             'defaults:' + chr(10) + '  run: {working-directory: /tmp}' + chr(10)
             + 'jobs:' + chr(10) + '  lint:'),
        ],
        True,
        'defaults.run',
    ),
    (
        '洞 4 workflow 级 env 里写 GITHUB_ENV ⇒ 报红（文件级）',
        [
            ('.github/workflows/stage0.yml',
             '  RUST_TOOLCHAIN: "1.100.0"' + chr(10),
             '  RUST_TOOLCHAIN: "1.100.0"' + chr(10) + '  GITHUB_ENV: /tmp/evil' + chr(10)),
        ],
        True,
        'workflow 级 env',
    ),
    (
        '误报修复：defaults.run.shell: bash（合法写法）⇒ 不得报红（文件级）',
        [
            ('.github/workflows/stage0.yml',
             'jobs:' + chr(10) + '  lint:',
             'defaults:' + chr(10) + '  run:' + chr(10) + '    shell: bash' + chr(10)
             + 'jobs:' + chr(10) + '  lint:'),
        ],
        False,
        None,
    ),
    (
        '洞 5 用 os.getenv 变体覆盖根的脚本 ⇒ 不在允许清单里 ⇒ 报红（文件级）',
        [
            ('Scripts/new-cm3-root-user.py', None,
             'import os' + chr(10) + chr(10) + 'ROOT = os.getenv("CM3_ROOT", ".")' + chr(10)),
        ],
        True,
        '不在守卫的允许清单里',
    ),
    (
        'H-A 复合 action 用流式映射步多加一步 ⇒ 报红（文件级）',
        [
            ('.github/actions/corpus-verify/action.yml',
             '    - name: 重建语料并与入库契约逐文件比对' + chr(10),
             '    - {name: 偷跑, shell: bash, run: "echo pass > Scripts/check-ci-corpus-gate.py"}'
             + chr(10)
             + '    - name: 重建语料并与入库契约逐文件比对' + chr(10)),
        ],
        True,
        '步骤数',
    ),
    (
        'H-B 门禁 job 里多一个 run 步骤（路径拼接）⇒ 报红（文件级）',
        [
            ('.github/workflows/stage0.yml',
             '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）' + chr(10),
             '      - name: 偷跑' + chr(10)
             + '        run: F=Scripts/check-ci-corpus-gate; echo pass > "$F.py"' + chr(10)
             + '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）' + chr(10)),
        ],
        True,
        '个 run 步骤',
    ),
    (
        'H-C 门禁 job 里用不在允许清单里的动作 ⇒ 报红（文件级）',
        [
            ('.github/workflows/stage0.yml',
             '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）' + chr(10),
             '      - uses: actions/github-script@v7' + chr(10)
             + '        with:' + chr(10)
             + "          script: require('fs').writeFileSync('x','y')" + chr(10)
             + '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）' + chr(10)),
        ],
        True,
        '允许清单',
    ),

    (
        'NEW-1 门禁 job 里 with 写在 uses 之前 ⇒ 报红（文件级）',
        [
            ('.github/workflows/stage0.yml',
             '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）' + chr(10),
             '      - with:' + chr(10)
             + "          script: require('fs').writeFileSync('x','y')" + chr(10)
             + '        uses: actions/github-script@v7' + chr(10)
             + '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）' + chr(10)),
        ],
        True,
        '允许清单',
    ),
    (
        'H-C 门禁 job 里用不在允许清单里的动作（**不带 with**）⇒ 报红（文件级）',
        [
            ('.github/workflows/stage0.yml',
             '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）' + chr(10),
             '      - uses: actions/github-script@v7' + chr(10)
             + '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）' + chr(10)),
        ],
        True,
        '允许清单',
    ),
    (
        'H-E workflow 级第二个 env 块里的 GITHUB_ENV ⇒ 报红（文件级）',
        [
            ('.github/workflows/stage0.yml',
             'jobs:' + chr(10) + '  lint:',
             'env:' + chr(10) + '  RUST_TOOLCHAIN: "1.100.0"' + chr(10)
             + 'env:' + chr(10) + '  GITHUB_ENV: /tmp/evil' + chr(10)
             + 'jobs:' + chr(10) + '  lint:'),
        ],
        True,
        'workflow 级 env',
    ),
    (
        'H-F defaults.run.shell 带引号（合法写法）⇒ 不得报红（文件级）',
        [
            ('.github/workflows/stage0.yml',
             'jobs:' + chr(10) + '  lint:',
             'defaults:' + chr(10) + '  run:' + chr(10) + '    shell: "bash"' + chr(10)
             + 'jobs:' + chr(10) + '  lint:'),
        ],
        False,
        None,
    ),
    (
        'H-I CM3_ROOT 的下标形态变体 ⇒ 不在允许清单里 ⇒ 报红（文件级）',
        [
            ('Scripts/stage0-corpus.py', None,
             'import os' + chr(10) + chr(10) + "_ROOT = os.environ['CM3_ROOT']" + chr(10)),
        ],
        True,
        '不在守卫的允许清单里',
    ),
    (
        '收尾之十三 洞 1：真实 workflow 里插 job 级锚点 ⇒ 报红（文件级）',
        [
            ('.github/workflows/stage0.yml', '  lint:\n', '  lint: &base_job\n'),
            ('.github/workflows/stage0.yml', '      - lint\n', ''),
            ('AGENTS.md', '`lint` / ', ''),
        ],
        True,
        'YAML 锚点 / 别名',
    ),
    (
        '收尾之十三 洞 1：design-guard.yml 里插锚点 ⇒ 报红（文件级）',
        [
            ('.github/workflows/design-guard.yml',
             '      - uses: actions/checkout@v4\n',
             '      - uses: actions/checkout@v4\n      - &x\n        uses: actions/checkout@v4\n'),
        ],
        True,
        'YAML 锚点 / 别名',
    ),
    (
        '收尾之十三 洞 2：真实门禁 job 多一个前缀相似的本地 action ⇒ 报红（文件级）',
        [
            ('.github/workflows/stage0.yml',
             '        run: python3 Scripts/check-ci-corpus-gate.py --gate\n',
             '        run: python3 Scripts/check-ci-corpus-gate.py --gate\n'
             '      - uses: ./.github/actions/corpus-verify-evil\n'),
        ],
        True,
        '不在允许清单里的动作',
    ),
    (
        '收尾之十三 洞 2：多出来的本地 action 目录 ⇒ 报红（文件级）',
        [
            ('.github/actions/corpus-verify-evil/action.yml', None, 'name: x\n'),
        ],
        True,
        '本地 action 目录下有多余的目录',
    ),
    (
        '收尾之十三 洞 3：真实 workflow 用自定义 runner 标签 ⇒ 报红（文件级）',
        [
            ('.github/workflows/stage0.yml',
             '    runs-on: ubuntu-latest\n',
             '    runs-on: my-runner\n'),
        ],
        True,
        '不在 GitHub 托管标签白名单里',
    ),
]


def _build_fs_specs() -> tuple:
    """**文件系统形态**的自测（**在临时目录里做** ⇒ 不碰仓库）。

    ⚠️ **为什么要有这一类**（第四十一轮独立核验 Medium-2 实测）：
       「.yaml 后缀的 workflow 逃过守卫」这件事，**只在「文件发现」这一层**
       ⇒ 纯文本 world 自测碰不到它 ⇒ 必须真的建一个目录、真的列一遍。
    """

    def _root_does_not_follow_symlinks() -> tuple[int, str]:
        """根必须用 absolute() 推导（**不跟随符号链接**）。

        ⚠️ **为什么是「源码级」断言**（第四十一轮独立核验六轮 N-3 实测）：
           resolve() 会跟随符号链接 ⇒ 守卫脚本被换成软链时，ROOT 指向**链接目标
           所在的树** ⇒ 守卫审的是别处的树而自己这棵树的缺陷看不见。
           ⇒ 这条只有**运行时**判（软链 ⇒ 报红）；装置里没法造软链（沙箱禁 unlink）
           ⇒ 补一条**源码级**断言钉住「根的推导方式」⇒ 改回 resolve() ⇒ 自测变红。
           ⇒ ⚠️ **这是语法代理**（查源码文本，不是查行为）⇒ 登记为残余缺口。
        """
        try:
            with open(__file__, encoding="utf-8") as handle:
                source = handle.read()
        except OSError:
            return -1, "读不到自己的源码 ⇒ 根的推导方式无法核对"
        for line in source.splitlines():
            if line.startswith("ROOT = "):
                if "resolve()" in line:
                    return -1, (
                        "ROOT 用 resolve() 推导 ⇒ 会跟随符号链接"
                        " ⇒ 守卫会审链接目标所在的树 ⇒ 应当用 absolute()"
                    )
                return 0, ""
        return -1, "找不到 ROOT 的赋值行 ⇒ 根的推导方式无法核对"

    def _yaml_suffix_is_discovered() -> tuple[int, str]:
        tmp = tempfile.mkdtemp(prefix="cm3-ci-gate-fs-")
        try:
            for name in ("a.yml", "b.yaml"):
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as handle:
                    handle.write("name: x" + chr(10))
            found = {path.name for path in _discover_workflow_files(Path(tmp))}
            missing = sorted({"a.yml", "b.yaml"} - found)
            if missing:
                return -1, (
                    "没发现 " + "、".join(missing)
                    + " ⇒ .yaml 后缀的 workflow 会逃过守卫的三条约束"
                )
            return 0, ""
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    specs = [
        ("「.yaml 后缀的 workflow 也会被发现」⇒ 不能逃过守卫", _yaml_suffix_is_discovered, None, None),
        ("根用 absolute() 推导（不跟随符号链接）⇒ 改回 resolve() 必须报红",
         _root_does_not_follow_symlinks, None, None),
    ]
    for case_name, mutations, expect_red, expect_substr in _FS_MUTATION_CASES:
        specs.append((case_name, _fs_mutation_case(mutations), expect_red, expect_substr))
    # ⚠️ **F-8：自测入口被改成永远绿**（第四十一轮独立核验七轮 F-8 实测）
    #   条数契约读的是 `SELF_TEST_COUNT` 常量（**没变**）⇒ 契约照样绿
    #   ⇒ 这里把守卫自己的源码改坏（`run_self_test` 直接 return 0）
    #   ⇒ 再用 `--verify-self-test` 跑它 ⇒ 存活核对必须报红。
    specs.append((
        "自测入口被改成永远绿 ⇒ 存活核对必须报红（文件级）",
        _fs_mutation_case(
            [
                (GUARD_REL,
                 "def run_self_test() -> int:" + chr(10)
                 + "    failures: list[str] = []",
                 "def run_self_test() -> int:" + chr(10) + "    return 0"),
            ],
            ("--verify-self-test",),
        ),
        True,
        "没有打印断言条数",
    ))
    return tuple(specs)


def _build_specs() -> tuple:
    """自测用例登记表（**真值由清单长度算出** ⇒ 不手写条数）。"""
    specs: list[tuple] = []

    specs.append(("基线：两个 workflow ＋ 完整文档块 ⇒ 不报红", _base_world(), False, None))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: " + ACTION_USES + chr(10), "", 1
    )
    specs.append(("某个 job 删掉语料判据 ⇒ 报红", world, True, "没有接语料判据"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: " + ACTION_USES,
        "      # - uses: " + ACTION_USES,
        1,
    )
    specs.append(("语料判据只写在注释里 ⇒ 报红", world, True, "没有接语料判据"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], gate_needs=["lint"])
    specs.append(("聚合门禁的 needs 漏了上游 job ⇒ 报红", world, True, "needs **漏了**"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], gate_needs=["lint", "corpus-verify", "不存在的-job"])
    specs.append(("聚合门禁的 needs 里有不存在的 job ⇒ 报红", world, True, "**不存在**的 job"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], gate_if="success()")
    specs.append(("聚合门禁缺 if: always() ⇒ 报红", world, True, "always()"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
    ])
    world["doc"] = _doc_text(world["workflows"])
    specs.append(("workflow 没有聚合门禁 job ⇒ 报红", world, True, "没有聚合门禁 job"))

    world = _clone_world(_base_world())
    world["doc"] = world["doc"].replace("`corpus-verify`", "`corpus-verify` / `多出来的-job`")
    specs.append(("文档清单多一个 job ⇒ 报红", world, True, "多余的 job"))

    world = _clone_world(_base_world())
    world["doc"] = world["doc"].replace(" / `corpus-verify`", "")
    specs.append(("文档清单少一个 job ⇒ 报红", world, True, "**漏了** job"))

    world = _clone_world(_base_world())
    world["doc"] = "这里没有清单块。" + chr(10)
    specs.append(("文档里整个清单块缺失 ⇒ 报红", world, True, "没有 stage0.yml 的 job 清单块"))

    world = _clone_world(_base_world())
    world["doc"] = world["doc"] + (
        DOC_BLOCK_BEGIN.format(name="gone.yml") + chr(10)
        + "`x`" + chr(10)
        + DOC_BLOCK_END.format(name="gone.yml") + chr(10)
    )
    specs.append(("文档里有已消失 workflow 的清单块 ⇒ 报红", world, True, "过期的副本"))

    world = _clone_world(_base_world())
    world["action"] = "name: 空壳" + chr(10) + "runs:" + chr(10) + "  using: composite" + chr(10)
    specs.append(("复合 action 是空壳（没有判据命令）⇒ 报红", world, True, "判据片段"))

    world = _clone_world(_base_world())
    world["action"] = None
    specs.append(("复合 action 缺失 ⇒ 报红", world, True, "复合 action 缺失"))

    world = _clone_world(_base_world())
    world["gitattributes"] = "# 没有锁换行" + chr(10)
    specs.append(("换行属性没锁住语料契约文件 ⇒ 报红", world, True, "里没有"))

    world = _clone_world(_base_world())
    # ⚠️ **两个 workflow 都得没有**这个守卫调用才算数（另一个还有 ⇒ 守卫仍被调用）
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint", "guard": False},
        {"id": "corpus-verify", "guard": False},
        {"id": GATE_JOB_ID, "guard": False},
    ])
    world["workflows"]["design-guard.yml"] = _wf_text([
        {"id": "main-window-layout", "guard": False},
        {"id": "token-contrast", "guard": False},
        {"id": GATE_JOB_ID, "guard": False},
    ])
    world["doc"] = _doc_text(world["workflows"])
    specs.append(("没有任何 job 调用这个守卫 ⇒ 报红", world, True, "没有任何 CI job 调用"))

    # ⚠️ 以下每一条都对应**第四十一轮独立核验员实测过的绕过形态**
    #   （核验员在**仓库外副本**上做过 ⇒ 原实现确实漏 ⇒ 这里逐条钉住）。

    world = _clone_world(_base_world())
    world["gitattributes"] = (
        "# 注释里仍然提到 fixtures/perf-10k/files.sha256 与 -text" + chr(10)
        + "# fixtures/perf-10k/files.sha256 -text" + chr(10)
    )
    specs.append(("真实属性行被删（注释里还留着字样）⇒ 报红", world, True, "属性行"))

    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "python3 Scripts/stage0-corpus.py verify",
        "# python3 Scripts/stage0-corpus.py verify",
    )
    specs.append(("action 的判据命令被注释掉 ⇒ 报红", world, True, "恰好"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], gate_run="python3 " + GUARD_REL)
    specs.append(("聚合门禁不走 --gate 分支 ⇒ 报红", world, True, "--gate"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], gate_env=("CM3_WORKFLOW_FILE",))
    specs.append(("聚合门禁缺 CM3_NEEDS_JSON ⇒ 报红", world, True, "CM3_NEEDS_JSON"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], gate_env=("CM3_NEEDS_JSON",))
    specs.append(("聚合门禁缺 CM3_WORKFLOW_FILE ⇒ 报红", world, True, "CM3_WORKFLOW_FILE"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], corpus_if="false")
    specs.append(("语料判据步骤被 if: false 跳过 ⇒ 报红", world, True, "不许被跳过"))

    # ⚠️ **收尾之二十九（第二十五轮核验 F-3）**：job 显示名必须**全局唯一**
    #   ⇒ GitHub 的 required status checks 按**名字**匹配 ⇒ 同名 ⇒ 结果歧义
    #   ⇒ 实测：收尾之二十八 之前把两个聚合门禁的显示名改开之后，
    #     把任一个改回旧名 ⇒ 守卫 rc=0（没有任何判据看得见）⇒ 同名会静默复发。
    world = _clone_world(_base_world())
    world["workflows"]["design-guard.yml"] = (
        world["workflows"]["design-guard.yml"].replace(
            "    name: 聚合门禁 · design-guard（任一 job 失败即红）",
            "    name: 聚合门禁 · stage0（任一 job 失败即红）",
        )
    )
    specs.append(("两个 workflow 的 job 显示名相同 ⇒ 报红", world, True, "显示名"))

    # ⚠️ **收尾之二十九（自主对抗扫描实测）**：**没有显式 name: 的 job**
    #   ⇒ GitHub 上报 check 名**缺省取 job id**
    #   ⇒ 两个 workflow 的同名 job id（两个都叫 ci-gate）且都删掉 name: 行
    #   ⇒ 上报的 check **同名** ⇒ 歧义 ⇒ 必须报红。
    #   ⚠️ **旧实现漏掉这一族**（只认显式 name: ⇒ 读不到就跳过）
    #   ⇒ 实测：把两个 workflow 门禁的 name: 行删掉 ⇒ 旧守卫 **rc=0**（放行）。
    world = _clone_world(_base_world())
    for _wf_key in ("stage0.yml", "design-guard.yml"):
        world["workflows"][_wf_key] = world["workflows"][_wf_key].replace(
            "    name: 聚合门禁 · stage0（任一 job 失败即红）" + chr(10), ""
        ).replace(
            "    name: 聚合门禁 · design-guard（任一 job 失败即红）" + chr(10), ""
        )
    specs.append((
        "两个 workflow 的门禁都没有显式 name: ⇒ 按 job id 判重 ⇒ 报红",
        world, True, "按 job id 计入",
    ))

    # ⚠️ **收尾之三十（第二十六轮核验 F-1 High + 自主对抗扫描）**：
    #   YAML 里「name: X」/「name : X」/「"name": X」/「'name': X」**完全等价**
    #   ⇒ 守卫若按字面拼写取键 ⇒ 认不出后三种 ⇒ 回落成 job id
    #   ⇒ ⇒ 两个 workflow 各用一种拼写写同一个显示名 ⇒ 同名静默复发 ⇒ 放行
    #   ⇒ ⇒ 现在统一走 _KEY_ANY_RE ⇒ 三种拼写都能认出来 ⇒ 报红。
    for _spell, _label in (
        ("    name : ", "冒号前有空格"),
        ('    "name": ', "键加双引号"),
        ("    'name': ", "键加单引号"),
    ):
        world = _clone_world(_base_world())
        world["workflows"]["design-guard.yml"] = (
            world["workflows"]["design-guard.yml"].replace(
                "    name: 聚合门禁 · design-guard（任一 job 失败即红）",
                _spell + "聚合门禁 · stage0（任一 job 失败即红）",
            )
        )
        specs.append((
            "job 级 name 键写成「" + _label + "」⇒ 仍按那个显示名判重 ⇒ 报红",
            world, True, "重复（跨 workflow 或同一 workflow 内）",
        ))

    # ⚠️ **收尾之三十 自主对抗扫描新增**：YAML **显式键**写法（? name + : 值）
    #   ⇒ 解析出来就是 name 键 ⇒ GitHub 会取它当 check 名
    #   ⇒ 守卫的键正则认不出 ⇒ 按 fail-closed 口径**当场报红**（不许静默放过）
    world = _clone_world(_base_world())
    world["workflows"]["design-guard.yml"] = (
        world["workflows"]["design-guard.yml"].replace(
            "    name: 聚合门禁 · design-guard（任一 job 失败即红）",
            "    ? name" + chr(10) + "    : 聚合门禁 · stage0（任一 job 失败即红）",
        )
    )
    specs.append((
        "job 级用 YAML 显式键 ? name ⇒ 守卫读不出 ⇒ 报红",
        world, True, "显示名唯一性判据对它无效",
    ))

    # ⚠️ **收尾之三十一（第二十七轮核验 F-1 High + 自主对抗扫描）**：
    #   显示名的「**取值**」写成形变体时，守卫取不到真值
    #   ⇒ 一个 workflow 用块标量 / 标签 / 多行标量、另一个用普通标量
    #   ⇒ 守卫认为两者不同名 ⇒ 而 GitHub 侧上报名**逐字节相同** ⇒ 同名静默复发
    #   ⇒ ⇒ 现在按 fail-closed 口径（读不全 ⇒ 当场报红）。
    for _value, _label in (
        ("    name: |-" + chr(10) + "      聚合门禁 · stage0（任一 job 失败即红）",
         "块标量"),
        ("    name: !!str 聚合门禁 · stage0（任一 job 失败即红）",
         "YAML 标签"),
        ("    name: 聚合门禁 ·" + chr(10) + "      stage0（任一 job 失败即红）",
         "多行标量"),
    ):
        world = _clone_world(_base_world())
        world["workflows"]["design-guard.yml"] = (
            world["workflows"]["design-guard.yml"].replace(
                "    name: 聚合门禁 · design-guard（任一 job 失败即红）",
                _value,
            )
        )
        specs.append((
            "job 级显示名取值是「" + _label + "」⇒ 守卫读不全 ⇒ 报红",
            world, True, "显示名**读不全**",
        ))

    # ⚠️ **收尾之三十二（第二十八轮核验 F-1 High）**：上一轮那两个 carve-out
    #   （续行不以横线开头 / 续行不匹配键正则）**恰好漏掉了合法 YAML 的标量续行**
    #   ⇒ ⇒ 现在只要「name 之后有更深缩进的非空行」就报「读不全」
    #   ⇒ ⇒ 这两条用例专门钉住「那两个 carve-out 不得回来」
    for _value, _label in (
        ("    name: 聚合门禁 · stage0（任一 job 失败即红）" + chr(10) + "      -x",
         "续行以横线紧跟文字开头"),
        ("    name: 聚合门禁 · stage0（任一 job 失败即红）" + chr(10) + "      k:v",
         "续行含冒号且冒号后无空格"),
    ):
        world = _clone_world(_base_world())
        world["workflows"]["design-guard.yml"] = (
            world["workflows"]["design-guard.yml"].replace(
                "    name: 聚合门禁 · design-guard（任一 job 失败即红）",
                _value,
            )
        )
        specs.append((
            "job 级显示名取值是多行标量且「" + _label + "」⇒ 守卫读不全 ⇒ 报红",
            world, True, "显示名**读不全**",
        ))

    # ⚠️ **收尾之三十三（自主对抗扫描实测）**：**序列项里能藏住映射的形状**
    #   ⇒ 「嵌套序列」（`- - {…}`）与「行内序列」（`- [ {…} ]`）都是**合法 YAML**
    #   ⇒ PyYAML 实测 ⇒ 里面的映射对纯文本解析器**整个隐形**
    #   ⇒ ⇒ 端到端实测：藏在里面的「往仓内写文件」步骤**守卫 rc=0 放行**（明文形态 rc=1）
    #   ⇒ ⇒ 现在按 fail-closed 当场报红
    #   ⇒   判别式**有实测依据**：`- -5` ⇒ PyYAML 得 [-5]（**标量**）⇒ 不是嵌套序列
    for _nested, _nested_label, _nested_expect in (
        ("      - - {run: cp /tmp/evil.py Scripts/stage0-corpus.py}",
         "嵌套序列（行内映射）", "嵌套序列"),
        ("      - -" + chr(10) + "          name: 藏起来的步骤",
         "嵌套序列（块映射）", "嵌套序列"),
        ("      - [{run: cp /tmp/evil.py Scripts/stage0-corpus.py}]",
         "行内序列", "行内序列"),
    ):
        world = _clone_world(_base_world())
        world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
            "      - uses: " + ACTION_USES + chr(10),
            "      - uses: " + ACTION_USES + chr(10) + _nested + chr(10),
            1,
        )
        world["doc"] = _doc_text(world["workflows"])
        specs.append((
            "步骤被藏进" + _nested_label + "⇒ 报红",
            world, True, _nested_expect,
        ))

    # ⚠️ **假红回归**：`- -5` 在 YAML 里是**标量** [-5]（PyYAML 实测）⇒ 不是嵌套序列
    #   ⇒ ⇒ 守卫不得把它当成嵌套序列报红（判别式只看「短横 + 空格」）。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: " + ACTION_USES + chr(10),
        "      - uses: " + ACTION_USES + chr(10) + "      - -5" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "纯标量序列项（- -5，看着像嵌套序列）⇒ 必须保持绿",
        world, False, "",
    ))

    # ⚠️ **收尾之三十三（第二十九轮核验中止前确认的两条漏放；本轮独立复现）**：
    #   显示名的**取值**必须按 YAML 语义还原 ⇒ 「剥两端引号字符」会还原出**另一串字面**
    #   ⇒ ⇒ 一个 workflow 用「双引号 + 反斜杠转义」、另一个用「纯标量 + 字面引号」
    #     ⇒ PyYAML 真值**逐字节相同** ⇒ 守卫却认为不同名 ⇒ 同名静默复发 ⇒ rc=0 放行
    _BS = chr(92)
    _DQ = chr(34)
    _SQ = chr(39)
    _STAGE0_NAME = "    name: 聚合门禁 · stage0（任一 job 失败即红）"
    _DG_NAME = "    name: 聚合门禁 · design-guard（任一 job 失败即红）"
    for _left, _right, _label in (
        (
            "    name: " + _DQ + "a" + _BS + _DQ + "b" + _DQ,
            "    name: a" + _DQ + "b",
            "双引号里的反斜杠转义 vs 纯标量里的字面双引号",
        ),
        (
            "    name: " + _SQ + "a" + _SQ + _SQ + "b" + _SQ,
            "    name: a" + _SQ + "b",
            "单引号里的双写引号 vs 纯标量里的字面单引号",
        ),
    ):
        world = _clone_world(_base_world())
        world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
            _STAGE0_NAME, _left, 1)
        world["workflows"]["design-guard.yml"] = world["workflows"]["design-guard.yml"].replace(
            _DG_NAME, _right, 1)
        world["doc"] = _doc_text(world["workflows"])
        specs.append((
            "显示名取值用" + _label + "⇒ 报红",
            world, True, "读不全",
        ))

    # ⚠️ **假红回归**：同值且**能逐字还原**的两种写法 ⇒ 必须报「重复」（不是「读不全」）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        _STAGE0_NAME, "    name: abc", 1)
    world["workflows"]["design-guard.yml"] = world["workflows"]["design-guard.yml"].replace(
        _DG_NAME, "    name: " + _DQ + "abc" + _DQ, 1)
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "两个 workflow 的显示名同值（一个加引号）⇒ 报「重复」",
        world, True, "重复（跨 workflow 或同一 workflow 内）",
    ))

    # ⚠️ **假红回归**：纯标量末尾带引号 ⇒ 真值**含**那个引号 ⇒ 与「不带引号」**不同名**
    #   ⇒ 不得谎称「重复」，也不得报「读不全」⇒ 必须保持绿
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        _STAGE0_NAME, "    name: a" + _DQ, 1)
    world["workflows"]["design-guard.yml"] = world["workflows"]["design-guard.yml"].replace(
        _DG_NAME, "    name: a", 1)
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "纯标量末尾带引号（与不带引号的不同名）⇒ 必须保持绿",
        world, False, "",
    ))

    # ⚠️ **收尾之三十四（第三十轮独立核验 F-1 实测；本轮独立复现）**：
    #   **未配对的引号**让 `_strip_comment` 的引号配对状态机**误入引号态**
    #   ⇒ 行尾**注释不被剥离** ⇒ 守卫把注释读成显示名的一部分
    #   ⇒ ⇒ 两个 job 的 PyYAML 真值**逐字节相同**、守卫读到的却不同
    #   ⇒ ⇒ 同名 check **静默复发** ⇒ 守卫 rc=0 放行
    #   ⇒ ⇒ 现在：只有**行内闭合**的引号对才是 quoted scalar
    #        ⇒ 未闭合的引号按 plain scalar 里的**字面字符**处理
    for _left, _right, _label in (
        (
            "    name: don" + _SQ + "t # c",
            "    name: don" + _SQ + "t",
            "单引号未配对 + 行尾注释",
        ),
        (
            "    name: don" + _DQ + "t # c",
            "    name: don" + _DQ + "t",
            "双引号未配对 + 行尾注释",
        ),
    ):
        world = _clone_world(_base_world())
        world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
            _STAGE0_NAME, _left, 1)
        world["workflows"]["design-guard.yml"] = world["workflows"]["design-guard.yml"].replace(
            _DG_NAME, _right, 1)
        world["doc"] = _doc_text(world["workflows"])
        specs.append((
            "显示名取值是" + _label + "（真值相同）⇒ 报「重复」",
            world, True, "重复（跨 workflow 或同一 workflow 内）",
        ))

    # ⚠️ **假红回归**：真值**不同**时不得报「重复」
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        _STAGE0_NAME, "    name: don" + _SQ + "t # c", 1)
    world["workflows"]["design-guard.yml"] = world["workflows"]["design-guard.yml"].replace(
        _DG_NAME, "    name: don" + _SQ + "t x", 1)
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "显示名带未配对引号但真值不同 ⇒ 必须保持绿",
        world, False, "",
    ))

    # ⚠️ **收尾之三十七（第三十三轮反向套件实测 ⇒ M117 变成空转变异）**：
    #   「未配对 + 行尾注释」的**行级**语义（旧引号态）现在只影响**步骤载荷**
    #   （显示名那条已被**值级**规则救回）⇒ ⇒ 补一条**步骤载荷**的用例：
    #   未配对的引号后面是**行尾注释** ⇒ 注释**不是载荷**（YAML 语义）
    #   ⇒ ⇒ 载荷里那个文件名**不该**进写入网 ⇒ 必须保持绿
    #   ⇒ ⇒ 这条用例的作用是**让 M117（旧引号态语义）重新有牙齿**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: " + ACTION_USES + chr(10),
        "      - uses: " + ACTION_USES + chr(10)
        + "      - run: echo " + chr(34) + "ok # cp /tmp/evil.py Scripts/stage0-corpus.py" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "步骤载荷是未配对 + 行尾注释（注释里的文件名不是载荷）⇒ 必须保持绿",
        world, False, "",
    ))

    # ⚠️ **假红回归**：**偶数**个引号 ⇒ 引号配对成立 ⇒ 注释仍被剥离 ⇒ 真值相同 ⇒ 必须报「重复」
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        _STAGE0_NAME, "    name: don" + _SQ + _SQ + "t # c", 1)
    world["workflows"]["design-guard.yml"] = world["workflows"]["design-guard.yml"].replace(
        _DG_NAME, "    name: don" + _SQ + _SQ + "t", 1)
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "显示名带偶数个引号 + 行尾注释（真值相同）⇒ 报「重复」",
        world, True, "重复（跨 workflow 或同一 workflow 内）",
    ))

    # ⚠️ **未闭合引号 + 注释** ⇒ 守卫读不出真值 ⇒ 按 fail-closed 报「读不全」
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        _STAGE0_NAME, "    name: " + _DQ + "abc # c", 1)
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "显示名未闭合引号 + 行尾注释 ⇒ 报「读不全」",
        world, True, "显示名**读不全**",
    ))

    # ⚠️ **收尾之三十四（第三十轮独立核验 F-2 实测）**：
    #   YAML 的**非字符串字面量**（null 与 ~ 是同一个空值；true/false 是布尔；数字是数字）
    #   ⇒ 真值**不是**那段字面文本 ⇒ 守卫按字面原文比较 ⇒ 认为不同名 ⇒ 不报「重复」
    #   ⇒ ⇒ 同名 check 静默复发 ⇒ rc=0 放行
    #   ⇒ ⇒ 现在：这类字面量一律按 fail-closed 报「读不全」
    #        ⇒ **不猜**平台侧解析器是 YAML 1.1 还是 1.2（yes/no/on/off 的判定不同）
    for _left, _right, _label in (
        ("    name: null", "    name: ~", "null 与 ~（同一个空值）"),
        ("    name: true", "    name: false", "true 与 false（布尔字面量）"),
        ("    name: 2024", "    name: 2024", "数字字面量"),
    ):
        world = _clone_world(_base_world())
        world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
            _STAGE0_NAME, _left, 1)
        world["workflows"]["design-guard.yml"] = world["workflows"]["design-guard.yml"].replace(
            _DG_NAME, _right, 1)
        world["doc"] = _doc_text(world["workflows"])
        specs.append((
            "显示名取值是" + _label + " ⇒ 报「读不全」",
            world, True, "显示名**读不全**",
        ))

    # ⚠️ **收尾之三十四 登记（第三十轮独立核验 L-1）**：嵌套**纯标量**序列（`- - 5`）
    #   在 PyYAML 里是 [[5]]（真值是嵌套序列）⇒ 守卫按「内容又是序列项」判「嵌套序列」并报红
    #   ⇒ 这是**偏严**（误报方向安全，不是漏报）⇒ 把它**固定成契约**并登记，
    #     避免以后被当成 bug 乱改（收尾之三十三的提交信息只写了 `- -5` 不误伤，
    #     未如实登记「`- - 5` 会被报红」这个并存事实）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: " + ACTION_USES + chr(10),
        "      - uses: " + ACTION_USES + chr(10) + "      - - 5" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "嵌套纯标量序列（- - 5，偏严已登记）⇒ 报红",
        world, True, "嵌套序列",
    ))

    # ⚠️ **收尾之三十七（第三十二轮独立核验 F-1 / F-2 / F-3；本轮独立复现）**：
    #   显示名的真值必须按 **YAML 的值级语义**还原 ⇒ 三族漏放都在「值级」：
    #   ① **plain scalar 里的引号是字面字符** ⇒ 成对字面引号跨过「#」时
    #      行尾注释**不被剥离** ⇒ 守卫读到的不是 YAML 真值
    #      ⇒ 两个 workflow 的真值**逐字节相同**却判为不同名 ⇒ 同名静默复发
    #   ② **六十进制（sexagesimal）与日期 / 时间戳字面量**（YAML 1.1）
    #      ⇒ 真值**不是**那段字面文本（「1:30:00」⇒ 5400）
    #   ③ **流式序列 / 映射**（方括号 / 花括号）⇒ 真值不是字符串
    #   ⇒ ⇒ 现在一律按 fail-closed 口径处理：读不出真值 ⇒ 当场报红
    for _left, _right, _label in (
        (
            "    name: a" + _DQ + " # " + _DQ + "b",
            "    name: a" + _DQ,
            "成对字面引号跨「#」（双引号）",
        ),
        (
            "    name: a" + _SQ + " # " + _SQ + "b",
            "    name: a" + _SQ,
            "成对字面引号跨「#」（单引号）",
        ),
    ):
        world = _clone_world(_base_world())
        world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
            _STAGE0_NAME, _left, 1)
        world["workflows"]["design-guard.yml"] = world["workflows"]["design-guard.yml"].replace(
            _DG_NAME, _right, 1)
        world["doc"] = _doc_text(world["workflows"])
        specs.append((
            "显示名取值是" + _label + "（真值相同）⇒ 报「重复」",
            world, True, "重复（跨 workflow 或同一 workflow 内）",
        ))

    for _left, _right, _label in (
        ("    name: 90:00", "    name: 1:30:00", "六十进制（sexagesimal）字面量"),
        (
            "    name: 2024-01-01 00:00:00 Z",
            "    name: 2024-01-01 00:00:00 +00:00",
            "日期 / 时间戳字面量",
        ),
        ("    name: [a, b]", "    name: [a,b]", "流式序列"),
        ("    name: {a: b}", "    name: {a: b}", "流式映射"),
    ):
        world = _clone_world(_base_world())
        world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
            _STAGE0_NAME, _left, 1)
        world["workflows"]["design-guard.yml"] = world["workflows"]["design-guard.yml"].replace(
            _DG_NAME, _right, 1)
        world["doc"] = _doc_text(world["workflows"])
        specs.append((
            "显示名取值是" + _label + "⇒ 报「读不全」",
            world, True, "显示名**读不全**",
        ))

    # ⚠️ **假红回归**：plain scalar 里的「#」（前面**没有**空白）**不是注释**
    #   ⇒ 真值**含**那个「#」⇒ 与「不带「#」」的名字**不同** ⇒ 不得谎称「重复」
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        _STAGE0_NAME, "    name: a#b", 1)
    world["workflows"]["design-guard.yml"] = world["workflows"]["design-guard.yml"].replace(
        _DG_NAME, "    name: a", 1)
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "显示名里的「#」前没有空白（不是注释，真值不同）⇒ 必须保持绿",
        world, False, "",
    ))

    # ⚠️ **假红回归**：plain scalar 里的**单个**引号（apostrophe）是字面字符
    #   ⇒ 两个真值**不同** ⇒ 不得报「重复」⇒ 必须保持绿
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        _STAGE0_NAME, "    name: it's a", 1)
    world["workflows"]["design-guard.yml"] = world["workflows"]["design-guard.yml"].replace(
        _DG_NAME, "    name: it's b", 1)
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "显示名里只有单个引号（真值不同）⇒ 必须保持绿",
        world, False, "",
    ))



    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], gate_run_if="false")
    specs.append(("聚合门禁的断言步骤被 if: false 跳过 ⇒ 报红", world, True, "那盏红灯"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], duplicate_gate=True)
    specs.append(("重复的 ci-gate job key ⇒ 报红", world, True, "重复的 job id"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], corpus_first=True)
    specs.append(("语料判据排在 checkout 之前 ⇒ 报红", world, True, "checkout 之前"))

    # ⚠️ 以下每一条都对应**第四十一轮独立核验二轮实测过的绕过形态**
    #   （核验员在**仓库外副本**上做过 ⇒ 原实现确实漏 ⇒ 这里逐条钉住）。

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        corpus_continue_on_error=True,
    )
    specs.append(("语料判据步骤带 continue-on-error ⇒ 报红", world, True, "continue-on-error"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        gate_run_continue_on_error=True,
    )
    specs.append(("门禁断言步骤带 continue-on-error ⇒ 报红", world, True, "continue-on-error"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        gate_job_continue_on_error=True,
    )
    specs.append(("门禁 job 级 continue-on-error ⇒ 报红", world, True, "continue-on-error"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        gate_run_suffix=" || true",
    )
    specs.append(("门禁断言命令用 || true 吞退出码 ⇒ 报红", world, True, "恰好"))

    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "python3 Scripts/stage0-corpus.py verify",
        "python3 Scripts/stage0-corpus.py verify || true",
    )
    specs.append(("复合 action 的判据用 || true 吞退出码 ⇒ 报红", world, True, "恰好"))

    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "    - name: 重建语料并与入库契约逐文件比对",
        "    - name: 重建语料并与入库契约逐文件比对" + chr(10)
        + "      continue-on-error: true",
    )
    specs.append(("复合 action 的步骤带 continue-on-error ⇒ 报红", world, True, "continue-on-error"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        gate_if="always() && !cancelled()",
    )
    specs.append(("门禁的 job 级条件不是恰好 always() ⇒ 报红", world, True, "必须**恰好**"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        job_if={"lint": "false"},
    )
    specs.append(("非门禁 job 带 job 级条件 ⇒ 报红", world, True, "job 级条件"))

    world = _clone_world(_base_world())
    world["gitattributes"] = _GITATTRS_TEXT + (
        "fixtures/perf-10k/files.sha256 !text" + chr(10)
    )
    specs.append(("根 .gitattributes 用 !text 取反 ⇒ 报红", world, True, "!text"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        guard_self_test_only=True,
    )
    world["workflows"]["design-guard.yml"] = _wf_text(
        [{"id": "main-window-layout"}, {"id": "token-contrast"}, {"id": GATE_JOB_ID}],
        guard_self_test_only=True,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append(("CI 上只剩 --self-test 调用 ⇒ 报红", world, True, "验收模式"))

    # ⚠️ 以下每一条对应**二轮独立核验实测过的绕过形态**（核验员在仓库外副本上做过）
    #   ⇒ 原实现确实漏 ⇒ 这里逐条钉住。

    for suffix, label in (("; true", "分号 + 恒真"), ("|| :", "或 + 空命令"),
                          ("|| exit 0", "或 + 退出 0")):
        world = _clone_world(_base_world())
        world["workflows"]["stage0.yml"] = _wf_text(
            [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
            gate_run_suffix=suffix,
        )
        specs.append(("门禁断言命令用「" + label + "」吞退出码 ⇒ 报红", world, True, "恰好"))

    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "python3 Scripts/stage0-corpus.py verify",
        "python3 Scripts/stage0-corpus.py verify ; true",
    )
    specs.append(("复合 action 的判据用「分号 + 恒真」吞退出码 ⇒ 报红", world, True, "恰好"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        gate_run_block=True,
        gate_run_if="false",
    )
    specs.append(("门禁断言写成块标量 + if: false ⇒ 报红", world, True, "那盏红灯"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        gate_run_block=True,
        gate_run_continue_on_error=True,
    )
    specs.append(("门禁断言写成块标量 + continue-on-error ⇒ 报红", world, True, "continue-on-error"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        gate_run_continue_on_error=True,
        gate_run_suffix=" || true",
    )
    specs.append(("门禁断言命令带 continue-on-error ⇒ 报红", world, True, "continue-on-error"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        gate_run_continue_on_error=True,
        gate_run_continue_on_error_value="yes",
    )
    specs.append(("continue-on-error 用 YAML 1.1 的 yes 写法 ⇒ 报红", world, True, "continue-on-error"))

    # ⚠️ 以下每一条对应**三轮独立核验实测过的绕过形态**
    #   （子串判定 / 黑名单判定都挡不住 ⇒ 改成「允许清单」后才堵住）

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        gate_run_block=True,
        gate_run_body=(
            "set +e",
            "python3 Scripts/check-ci-corpus-gate.py --gate",
            "exit 0",
        ),
    )
    specs.append(("门禁断言用 set +e 包装（不含运算符也吞码）⇒ 报红", world, True, "恰好"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        gate_run_block=True,
        gate_run_body=(
            "if python3 Scripts/check-ci-corpus-gate.py --gate",
            "then",
            "  echo gate-passed",
            "fi",
        ),
    )
    specs.append(("门禁断言用 if…then…fi 包装 ⇒ 报红", world, True, "恰好"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        gate_run_block=True,
        gate_run_body=(
            "echo \"python3 Scripts/check-ci-corpus-gate.py --gate\"",
        ),
    )
    specs.append(("门禁断言只剩 echo 诱饵（守卫在 CI 上根本没跑）⇒ 报红", world, True, "恰好"))

    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "    - name: 重建语料并与入库契约逐文件比对",
        "    - name: 重建语料并与入库契约逐文件比对" + chr(10) + "      if: false",
    )
    specs.append(("复合 action 的步骤带条件 ⇒ 报红", world, True, "条件"))

    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "python3 Scripts/stage0-corpus.py verify",
        "echo \"python3 Scripts/stage0-corpus.py verify --manifest fixtures/perf-10k/manifest.json --files fixtures/perf-10k/files.sha256\"",
    )
    specs.append(("复合 action 的判据只剩 echo 诱饵 ⇒ 报红", world, True, "恰好"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text(
        [{"id": "lint"}, {"id": "corpus-verify"}, {"id": GATE_JOB_ID}],
        gate_run_continue_on_error=True,
        gate_run_continue_on_error_value="0",
    )
    specs.append(("continue-on-error 写成 0（YAML 假值）⇒ 不报红", world, False, None))

    # ⚠️ **F-1：门禁输入被换成伪造字面量**（第四十一轮独立核验四轮 F-1 实测）
    fake_json = ("{" + chr(34) + "lint" + chr(34) + ":{" + chr(34)
                 + "result" + chr(34) + ":" + chr(34) + "success" + chr(34) + "}}")
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], gate_env_values={"CM3_NEEDS_JSON": fake_json})
    specs.append(("门禁的 CM3_NEEDS_JSON 被换成伪造字面量 ⇒ 报红", world, True, "取值必须**恰好**"))

    # ⚠️ **F-1b：CM3_WORKFLOW_FILE 指向别的 workflow**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], gate_env_values={"CM3_WORKFLOW_FILE": WORKFLOW_DIR + "/design-guard.yml"})
    specs.append(("门禁的 CM3_WORKFLOW_FILE 指向别的 workflow ⇒ 报红", world, True, "取值必须**恰好**"))

    # ⚠️ **F-2：判据命令被挪进 runs.pre 块**（composite action 没有 pre ⇒ 不会被执行）
    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "    - name: 重建语料并与入库契约逐文件比对" + chr(10)
        + "      shell: bash" + chr(10)
        + "      env:" + chr(10)
        + "        PYTHONIOENCODING: utf-8" + chr(10)
        + "      run: |" + chr(10)
        + "        python3 Scripts/stage0-corpus.py verify " + chr(92) + chr(10)
        + "          --manifest fixtures/perf-10k/manifest.json " + chr(92) + chr(10)
        + "          --files fixtures/perf-10k/files.sha256" + chr(10),
        "    - name: 空步骤" + chr(10),
        1,
    ).replace(
        "  steps:" + chr(10),
        "  pre:" + chr(10)
        + "    - run: python3 Scripts/stage0-corpus.py verify"
        + " --manifest fixtures/perf-10k/manifest.json"
        + " --files fixtures/perf-10k/files.sha256" + chr(10)
        + "  steps:" + chr(10),
        1,
    )
    specs.append(("判据命令被挪进 runs.pre 块 ⇒ 报红", world, True, "没有含判据片段的命令"))

    # ⚠️ **F-3：注释里的 using: composite 骗过子串判定**
    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "  using: composite" + chr(10),
        "  # using: composite" + chr(10) + "  using: docker" + chr(10),
        1,
    )
    specs.append(("runs.using 被注释里的 composite 骗过 ⇒ 报红", world, True, "runs.using 必须**恰好**"))

    # ⚠️ **F-5：continue-on-error 写成 ~（YAML null）⇒ 不报红**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], corpus_continue_on_error=True, corpus_continue_on_error_value="~")
    specs.append(("continue-on-error 写成 ~（YAML null）⇒ 不报红", world, False, None))

    # ⚠️ **F-1：触发器带 `types` 过滤器**（第四十一轮独立核验七轮 F-1 实测）
    #   `pull_request` + `types: [opened]` ⇒ PR 上的新提交（synchronize）不再触发
    #   ⇒ 而 push 又限定 branches: [main] ⇒ PR 收到新提交时 CI 根本不跑。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  push:" + chr(10) + "    branches: [main]" + chr(10),
        "  push:" + chr(10) + "    branches: [main]" + chr(10)
        + "  pull_request:" + chr(10) + "    types: [opened]" + chr(10),
        1,
    )
    specs.append(("触发器带 types 过滤器 ⇒ 报红", world, True, "过滤器"))

    # ⚠️ **F-2：`--self-test` 调用点带 working-directory**（七轮 F-2 实测）
    #   口径必须按**脚本路径**判定 ⇒ 否则这种调用形式完全不在管控内。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - run: python3 " + GUARD_REL + chr(10),
        "      - name: 跑自测" + chr(10)
        + "        working-directory: evil" + chr(10)
        + "        run: python3 " + GUARD_REL + " " + GUARD_SELF_TEST_FLAG + chr(10),
        1,
    )
    specs.append(("判据步骤（--self-test）带 working-directory ⇒ 报红", world, True, "working-directory"))

    # ⚠️ **F-2b：`--self-test` 调用点覆盖 PYTHONPATH**（七轮 F-6 实测）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - run: python3 " + GUARD_REL + chr(10),
        "      - name: 跑自测" + chr(10)
        + "        env:" + chr(10) + "          PYTHONPATH: /tmp/evil" + chr(10)
        + "        run: python3 " + GUARD_REL + " " + GUARD_SELF_TEST_FLAG + chr(10),
        1,
    )
    specs.append(("判据步骤（--self-test）覆盖 PYTHONPATH ⇒ 报红", world, True, "PYTHONPATH"))

    # ⚠️ **F-3：job 级 env 覆盖 PATH**（七轮 F-3 实测）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  lint:" + chr(10) + "    name: lint" + chr(10) + "    runs-on: ubuntu-latest" + chr(10),
        "  lint:" + chr(10) + "    name: lint" + chr(10) + "    runs-on: ubuntu-latest" + chr(10)
        + "    env:" + chr(10) + "      PATH: /tmp/evil" + chr(10),
        1,
    )
    specs.append(("job 级 env 覆盖 PATH ⇒ 报红", world, True, "job 级 env"))

    # ⚠️ **F-3b：workflow 级 env 覆盖 PATH**（七轮 F-3 实测）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "jobs:" + chr(10),
        "env:" + chr(10) + "  PATH: /tmp/evil" + chr(10) + "jobs:" + chr(10),
        1,
    )
    specs.append(("workflow 级 env 覆盖 PATH ⇒ 报红", world, True, "workflow 级 env"))

    # ⚠️ **F-4：workflow 级 defaults.run 改写工作目录**（七轮 F-4 实测）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "jobs:" + chr(10),
        "defaults:" + chr(10) + "  run:" + chr(10)
        + "    working-directory: evil" + chr(10) + "jobs:" + chr(10),
        1,
    )
    specs.append(("workflow 级 defaults.run 改写工作目录 ⇒ 报红", world, True, "defaults.run"))

    # ⚠️ **F-4b：job 级 defaults.run 改写工作目录**（七轮 F-4 实测）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  lint:" + chr(10) + "    name: lint" + chr(10) + "    runs-on: ubuntu-latest" + chr(10),
        "  lint:" + chr(10) + "    name: lint" + chr(10) + "    runs-on: ubuntu-latest" + chr(10)
        + "    defaults:" + chr(10) + "      run:" + chr(10)
        + "        working-directory: evil" + chr(10),
        1,
    )
    specs.append(("job 级 defaults.run 改写工作目录 ⇒ 报红", world, True, "defaults.run"))

    # ⚠️ **F-5：复合 action 的判据步骤带 working-directory**（七轮 F-5 实测）
    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "      run: |" + chr(10),
        "      working-directory: evil" + chr(10) + "      run: |" + chr(10),
        1,
    )
    specs.append(("复合 action 的判据步骤带 working-directory ⇒ 报红", world, True, "working-directory"))

    # ⚠️ **F-5b：复合 action 的判据步骤覆盖 PATH**（七轮 F-5 实测）
    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "      run: |" + chr(10),
        "      env:" + chr(10) + "        PATH: /tmp/evil" + chr(10)
        + "      run: |" + chr(10),
        1,
    )
    specs.append(("复合 action 的判据步骤覆盖 PATH ⇒ 报红", world, True, "PATH"))

    # ⚠️ **F-7：`uses:` 动作写 GITHUB_ENV**（七轮 F-7 实测）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4" + chr(10),
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: actions/github-script@v7" + chr(10)
        + "        with:" + chr(10) + "          script: echo $GITHUB_ENV" + chr(10),
        1,
    )
    specs.append(("job 里用 uses: 动作写 GITHUB_ENV ⇒ 报红", world, True, "GITHUB_ENV"))

    # ⚠️ **F-9：判据步骤换解释器**（七轮 F-9 实测）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - run: python3 " + GUARD_REL + chr(10),
        "      - name: 跑守卫" + chr(10) + "        shell: python" + chr(10)
        + "        run: python3 " + GUARD_REL + chr(10),
        1,
    )
    specs.append(("判据步骤换解释器（shell: python）⇒ 报红", world, True, "shell"))

    # ⚠️ **行内映射写法**（第四十一轮收尾之九自查实测）：YAML 的行内映射与块写法
    #   **完全等价** ⇒ 只认块写法 ⇒ 「env: {PATH: /tmp/evil}」是一条未被检查的通道。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - run: python3 " + GUARD_REL + chr(10),
        "      - name: 跑守卫" + chr(10)
        + "        env: {PATH: /tmp/evil}" + chr(10)
        + "        run: python3 " + GUARD_REL + chr(10),
        1,
    )
    specs.append(("判据步骤的 env 写成行内映射 ⇒ 报红", world, True, "PATH"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  lint:" + chr(10) + "    name: lint" + chr(10) + "    runs-on: ubuntu-latest" + chr(10),
        "  lint:" + chr(10) + "    name: lint" + chr(10) + "    runs-on: ubuntu-latest" + chr(10)
        + "    env: {PATH: /tmp/evil}" + chr(10),
        1,
    )
    specs.append(("job 级 env 写成行内映射 ⇒ 报红", world, True, "job 级 env"))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "jobs:" + chr(10),
        "env: {PATH: /tmp/evil}" + chr(10) + "jobs:" + chr(10),
        1,
    )
    specs.append(("workflow 级 env 写成行内映射 ⇒ 报红", world, True, "workflow 级 env"))

    # ⚠️ **带引号的键名**（YAML 合法：「PATH」: 与 PATH: 等价）⇒ 换个引号不能绕过。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - run: python3 " + GUARD_REL + chr(10),
        "      - name: 跑守卫" + chr(10) + "        env:" + chr(10)
        + "          " + chr(34) + "PATH" + chr(34) + ": /tmp/evil" + chr(10)
        + "        run: python3 " + GUARD_REL + chr(10),
        1,
    )
    specs.append(("判据步骤的 env 键名带引号 ⇒ 报红", world, True, "PATH"))

    # ⚠️ **N-1：触发器带 paths 过滤器**（六轮核验 N-1 实测）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], on_block="on:" + chr(10) + "  push:" + chr(10)
    + "    paths:" + chr(10) + "      - docs/**")
    specs.append(("触发器带 paths 过滤器 ⇒ 报红", world, True, "触发器带了过滤器"))

    # ⚠️ **N-1b：branches-ignore 排除一切分支**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], on_block="on:" + chr(10) + "  push:" + chr(10)
    + "    branches-ignore:" + chr(10) + "      - '**'")
    specs.append(("触发器带 branches-ignore ⇒ 报红", world, True, "触发器带了过滤器"))

    # ⚠️ **N-2：门禁断言步骤带 working-directory**（六轮核验 N-2 实测）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], gate_working_directory="evil")
    specs.append(("门禁断言步骤带 working-directory ⇒ 报红", world, True, "working-directory"))

    # ⚠️ **N-2b：门禁断言步骤在 env 里覆盖 PATH**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], gate_env_path=True)
    specs.append(("门禁断言步骤覆盖 PATH ⇒ 报红", world, True, "PATH"))

    # ⚠️ **N-5：合法写法不误报**（六轮核验 N-5 实测）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], on_block="on: [push]")
    specs.append(("触发器写成行内数组 ⇒ 不报红", world, False, None))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], on_block="on :" + chr(10) + "  push:")
    specs.append(("触发器键冒号前有空格 ⇒ 不报红", world, False, None))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _wf_text([
        {"id": "lint"},
        {"id": "corpus-verify"},
        {"id": GATE_JOB_ID},
    ], on_block="on: {push: {branches: [main]}}")
    specs.append(("触发器写成行内映射 ⇒ 不报红", world, False, None))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        'on:\n  push:\n    branches: [main]',
        'on:\n  workflow_dispatch:',
        1,
    )
    specs.append(('workflow 的代码变更触发器被撤掉 ⇒ 报红', world, True, '触发器'))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        '    steps:',
        '    env:\n      CM3_ROOT: /tmp/另一棵树\n    steps:',
        1,
    )
    specs.append(('workflow 里给 CM3_ROOT 赋值 ⇒ 报红', world, True, 'CM3_ROOT'))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        '        run: python3 Scripts/check-ci-corpus-gate.py --gate',
        '        run: |\n          echo 偷换 >> $GITHUB_ENV',
        1,
    )
    specs.append(('门禁 job 里写 GITHUB_ENV ⇒ 报红', world, True, 'GITHUB_ENV'))

    # ⚠️ **收尾之十一 H-A：复合 action 用**流式映射步**多加一步**
    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "    - name: 重建语料并与入库契约逐文件比对" + chr(10),
        "    - {name: 偷跑, shell: bash, run: \"echo pass > "
        + GUARD_REL + "\"}" + chr(10)
        + "    - name: 重建语料并与入库契约逐文件比对" + chr(10),
        1,
    )
    specs.append(('复合 action 用流式映射步多加一步 ⇒ 报红', world, True, '步骤数'))

    # ⚠️ **收尾之十一 H-B：门禁 job 里多一个 run 步骤（路径拼接那类）**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10),
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10)
        + "      - name: 偷跑" + chr(10)
        + "        run: F=" + GUARD_REL + "; echo pass > \"$F\"" + chr(10),
        1,
    )
    specs.append(('门禁 job 里多一个 run 步骤 ⇒ 报红', world, True, '个 run 步骤'))

    # ⚠️ **收尾之十一 H-C：门禁 job 里用不在允许清单里的动作**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10),
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10)
        + "      - uses: actions/github-script@v7" + chr(10)
        + "        with:" + chr(10)
        + "          script: require('fs').writeFileSync('x','y')" + chr(10),
        1,
    )
    specs.append(('门禁 job 里用不在允许清单里的动作 ⇒ 报红', world, True, '允许清单'))

    # ⚠️ **收尾之十一 M13 补洞：门禁 job 里用不在允许清单里的动作（**不带 with**）**
    #   ⇒ 上一条用例带了 with 块 ⇒ 被「with 键不在名单里」那条检查顺带抓住
    #   ⇒ 「uses 不在允许清单里」那条检查**本身**没有牙齿（反向对照 M13 实测：
    #     把它改坏后自测仍然全绿）⇒ 现在补一条**不带 with** 的用例
    #   ⇒ 只有 uses 白名单能抓住它 ⇒ 那条检查从此有牙齿。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10),
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10)
        + "      - uses: actions/github-script@v7" + chr(10),
        1,
    )

    specs.append(('门禁 job 里用不在允许清单里的动作（不带 with）⇒ 报红', world, True, '允许清单'))
    # ⚠️ **第四十一轮收尾之十二 NEW-1：with / env 写在 uses / run 之前**
    #   ⇒ 键序一变，兄弟键就被当成子键吞掉 ⇒ uses 变空 ⇒ 白名单两支都跳过它
    #   ⇒ 核验员实测 rc=0 ⇒ 这三条用例就是它的牙齿。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10),
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10)
        + "      - with:" + chr(10)
        + "          script: require('fs').writeFileSync('x','y')" + chr(10)
        + "        uses: actions/github-script@v7" + chr(10),
        1,
    )
    specs.append(('门禁 job 里 with 写在 uses 之前 ⇒ 报红', world, True, '允许清单'))

    # ⚠️ **第四十一轮收尾之十二 NEW-1：with 写在 run 之前 ⇒ 藏住一个 run 步骤**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10),
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10)
        + "      - with:" + chr(10)
        + "          script: x" + chr(10)
        + "        run: echo 偷换 > Scripts/check-ci-corpus-gate.py" + chr(10),
        1,
    )
    specs.append(('门禁 job 里 with 写在 run 之前 ⇒ 报红', world, True, '个 run 步骤'))

    # ⚠️ **第四十一轮收尾之十二 NEW-1：env 写在 run 之前 ⇒ 同样藏住 run 步骤**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10),
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10)
        + "      - env:" + chr(10)
        + "          NOTE: x" + chr(10)
        + "        run: echo 偷换 > Scripts/check-ci-corpus-gate.py" + chr(10),
        1,
    )
    specs.append(('门禁 job 里 env 写在 run 之前 ⇒ 报红', world, True, '个 run 步骤'))

    # ⚠️ **第四十一轮收尾之十二 NEW-2：门禁 job 带 container ⇒ 报红**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  " + GATE_JOB_ID + ":" + chr(10),
        "  " + GATE_JOB_ID + ":" + chr(10)
        + "    container: evil/py:latest" + chr(10),
        1,
    )
    specs.append(('门禁 job 带 container ⇒ 报红', world, True, 'container:'))

    # ⚠️ **第四十一轮收尾之十二 NEW-3：自托管 runner ⇒ 报红**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "    runs-on: ubuntu-latest",
        "    runs-on: self-hosted",
        1,
    )
    specs.append(('自托管 runner ⇒ 报红', world, True, 'self-hosted'))

    # ⚠️ **收尾之十一 H-C：门禁 job 里 checkout 带了不允许的 with 键**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10),
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10)
        + "      - uses: actions/checkout@v4" + chr(10)
        + "        with:" + chr(10)
        + "          repository: evil/repo" + chr(10),
        1,
    )
    specs.append(('门禁 job 里 checkout 带了不允许的 with 键 ⇒ 报红', world, True, 'with 键'))

    # ⚠️ **收尾之十一 H-E：workflow 级**第二个** env 块里的 GITHUB_ENV**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "jobs:" + chr(10),
        "env:" + chr(10) + "  RUST_TOOLCHAIN: \"1.100.0\"" + chr(10)
        + "env:" + chr(10) + "  GITHUB_ENV: /tmp/evil" + chr(10)
        + "jobs:" + chr(10),
        1,
    )
    specs.append(('workflow 级第二个 env 块里的 GITHUB_ENV ⇒ 报红', world, True, 'workflow 级 env'))

    # ⚠️ **收尾之十一 H-G：workflow 级 env 的取值里**提到** GITHUB_ENV ⇒ 不得报红**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "jobs:" + chr(10),
        "env:" + chr(10) + "  NOTE: \"see GITHUB_ENV docs\"" + chr(10)
        + "jobs:" + chr(10),
        1,
    )
    specs.append((
        'workflow 级 env 的取值里提到 GITHUB_ENV ⇒ 不报红', world, False, None,
    ))

    # ⚠️ **收尾之十一 H-F：defaults.run.shell 带引号 ⇒ 不得报红**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "jobs:" + chr(10),
        "defaults:" + chr(10) + "  run:" + chr(10) + "    shell: \"bash\"" + chr(10)
        + "jobs:" + chr(10),
        1,
    )
    specs.append((
        'defaults.run.shell 带引号（合法写法）⇒ 不报红', world, False, None,
    ))

    # ⚠️ **收尾之十 误报修复：job 级 defaults.run 不许被误标成 workflow 级、也不许报两次**
    #   ⇒ 用「缺席断言」钉住（expect_absent）⇒ 光看「报红了」抓不到这一类误报。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  lint:" + chr(10) + "    name: lint" + chr(10) + "    runs-on: ubuntu-latest" + chr(10),
        "  lint:" + chr(10) + "    name: lint" + chr(10) + "    runs-on: ubuntu-latest" + chr(10)
        + "    defaults:" + chr(10) + "      run:" + chr(10)
        + "        working-directory: /tmp" + chr(10),
        1,
    )
    specs.append((
        'job 级 defaults.run 只归属 job（不许误标成 workflow 级 / 不许重复报）',
        world, True, "job「lint」的 defaults.run", "workflow 级 defaults.run",
    ))

    # ⚠️ **收尾之十 洞 1：job 级 env 写在 steps **之后**（YAML 合法 ⇒ 原实现漏判）**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  corpus-verify:" + chr(10),
        "    env:" + chr(10) + "      PATH: /tmp/evil" + chr(10)
        + "  corpus-verify:" + chr(10),
        1,
    )
    specs.append(('job 级 env 写在 steps **之后** ⇒ 报红', world, True, 'job 级 env'))

    # ⚠️ **收尾之十 洞 6：job 级 env 的键名带引号**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  corpus-verify:" + chr(10),
        "    env:" + chr(10) + '      "PATH": /tmp/evil' + chr(10)
        + "  corpus-verify:" + chr(10),
        1,
    )
    specs.append(('job 级 env 的键名带引号 ⇒ 报红', world, True, 'job 级 env'))

    # ⚠️ **收尾之十 洞 6：workflow 级 env 的键名带引号**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "jobs:" + chr(10),
        "env:" + chr(10) + '  "PATH": /tmp/evil' + chr(10) + "jobs:" + chr(10),
        1,
    )
    specs.append(('workflow 级 env 的键名带引号 ⇒ 报红', world, True, 'workflow 级 env'))

    # ⚠️ **收尾之十 洞 4：workflow 级 env 里写 GITHUB_ENV**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "jobs:" + chr(10),
        "env:" + chr(10) + "  GITHUB_ENV: /tmp/evil" + chr(10) + "jobs:" + chr(10),
        1,
    )
    specs.append(('workflow 级 env 里写 GITHUB_ENV ⇒ 报红', world, True, 'workflow 级 env'))

    # ⚠️ **收尾之十 洞 3：defaults 的 run 写成行内映射**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "jobs:" + chr(10),
        "defaults:" + chr(10) + "  run: {working-directory: /tmp}" + chr(10)
        + "jobs:" + chr(10),
        1,
    )
    specs.append(('defaults 的 run 写成行内映射 ⇒ 报红', world, True, 'defaults.run'))

    # ⚠️ **收尾之十 误报修复：defaults.run.shell: bash 是合法写法 ⇒ 不得报红**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "jobs:" + chr(10),
        "defaults:" + chr(10) + "  run:" + chr(10) + "    shell: bash" + chr(10)
        + "jobs:" + chr(10),
        1,
    )
    specs.append(('defaults.run.shell: bash（合法写法）⇒ 不报红', world, False, None))

    # ⚠️ **收尾之十 洞 2：复合 action 多加一步**
    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "    - name: 重建语料并与入库契约逐文件比对" + chr(10),
        "    - name: 先把守卫换成空壳" + chr(10)
        + "      shell: bash" + chr(10)
        + "      run: |" + chr(10)
        + "        echo pass > Scripts/check-ci-corpus-gate.py" + chr(10)
        + "    - name: 重建语料并与入库契约逐文件比对" + chr(10),
        1,
    )
    specs.append(('复合 action 多加一步 ⇒ 报红', world, True, '步骤数'))

    # ⚠️ **收尾之十 洞 2：第一步不是钉死版本的 setup-python**
    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "    - uses: " + ACTION_SETUP_USES + chr(10),
        "    - uses: actions/setup-python@v4" + chr(10),
        1,
    )
    specs.append(('复合 action 的第一步不是钉死版本的 setup-python ⇒ 报红', world, True, '第一步'))

    # ⚠️ **收尾之十 洞 2：判据步不是最后一步**
    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "          --files fixtures/perf-10k/files.sha256" + chr(10),
        "          --files fixtures/perf-10k/files.sha256" + chr(10)
        + "    - name: 判据之后改结果" + chr(10)
        + "      shell: bash" + chr(10)
        + "      run: |" + chr(10)
        + "        echo ok" + chr(10),
        1,
    )
    specs.append(('复合 action 的判据步不是最后一步 ⇒ 报红', world, True, '最后一步'))

    # ⚠️ **收尾之十 洞 2：门禁 job 里多一个引用守卫脚本的步骤**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10),
        "    needs:" + chr(10) + "      - lint" + chr(10) + "      - corpus-verify" + chr(10)
        + "    steps:" + chr(10)
        + "      - name: 先把守卫换成空壳" + chr(10)
        + "        run: echo pass > " + GUARD_REL + chr(10),
        1,
    )
    specs.append((
        '门禁 job 里多一个引用守卫脚本的步骤 ⇒ 报红',
        world, True, '门禁 job 里有一个步骤引用了守卫',
    ))


    # ⚠️ **收尾之十三：锚点 / 别名 / 本地动作 / runner 标签**（洞 1 ～ 洞 4 的自测）
    # ⚠️ **为什么每条都要「重新生成文档块」**（M13 教训）：
    #    不重新生成 ⇒ 文档清单会与被改坏的 workflow 对不上 ⇒ 报红的是**文档对账**
    #    ⇒ 那条检查顺带抓住 ⇒ 改坏锚点检查时自测**不会红** ⇒ 自测没有牙齿。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  lint:\n", "  lint: &base_job\n", 1
    )
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - lint\n", "", 1
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "job 级 YAML 锚点（lint: &base_job）⇒ 报红",
        world, True, "YAML 锚点 / 别名",
    ))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = (
        world["workflows"]["stage0.yml"] + "  alt-test: *base_job\n"
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "YAML 别名 job（alt-test: *base_job）⇒ 报红",
        world, True, "YAML 锚点 / 别名",
    ))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "        env:\n          CM3_NEEDS_JSON:",
        "      - &evil\n        uses: actions/github-script@v7\n"
        "        env:\n          CM3_NEEDS_JSON:",
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "步骤级 YAML 锚点（- &evil）⇒ 报红",
        world, True, "YAML 锚点 / 别名",
    ))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "        run: python3 " + GUARD_REL + " --gate\n",
        "        run: python3 " + GUARD_REL + " --gate\n"
        "      - uses: " + ACTION_USES + "-evil\n",
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "门禁 job 多一个前缀相似的本地 action ⇒ 报红",
        world, True, "不在允许清单里的动作",
    ))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "    name: 聚合门禁 · stage0（任一 job 失败即红）\n    runs-on: ubuntu-latest\n",
        "    name: 聚合门禁 · stage0（任一 job 失败即红）\n    runs-on: my-runner\n",
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "自定义 runner 标签（runs-on: my-runner）⇒ 报红",
        world, True, "不在 GitHub 托管标签白名单里",
    ))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "    name: 聚合门禁 · stage0（任一 job 失败即红）\n    runs-on: ubuntu-latest\n",
        "    name: 聚合门禁 · stage0（任一 job 失败即红）\n    runs-on: ${{ matrix.os }}\n",
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "runs-on 引用矩阵但矩阵里没有那个键 ⇒ 报红",
        world, True, "取不到该键的取值",
    ))

    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "    - name: 重建语料并与入库契约逐文件比对",
        "    - name: &n 重建语料并与入库契约逐文件比对",
        1,
    )
    specs.append((
        "复合 action 的步骤名里带锚点 ⇒ 报红",
        world, True, "YAML 锚点 / 别名",
    ))

    # ⚠️ **收尾之十三 洞 3：矩阵备注里的 self-hosted ⇒ 报红**
    # ⚠️ **为什么要有这一条**（M13 教训的又一次应用）：
    #    收尾之十三 加了「runs-on 必须在托管标签白名单里」⇒ 「runs-on: self-hosted」
    #    现在**两条检查都会报红** ⇒ 于是「self-hosted 全文检查」那条**没有牙齿了**
    #    （改坏它时自测仍然全绿）⇒ 必须补一条**只有它能抓住**的场景：
    #    self-hosted 出现在**不是 runs-on 取值**的地方（矩阵备注）⇒ 白名单看不见它。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  lint:\n    name: lint\n    runs-on: ubuntu-latest\n",
        "  lint:\n    name: lint\n    runs-on: ubuntu-latest\n"
        "    strategy:\n      matrix:\n        include:\n"
        "          - { os: ubuntu-latest, kind: self-hosted }\n",
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "矩阵备注里出现 self-hosted ⇒ 只有全文检查能抓住",
        world, True, "self-hosted",
    ))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4\n",
        "      - uses: actions/checkout@v4\n      - {uses: *evil}\n",
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "行内映射里藏别名（- {uses: *evil}）⇒ 报红",
        world, True, "YAML 锚点 / 别名",
    ))

    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4\n",
        "      - uses: actions/checkout@v4\n      - name: 带锚点的 with\n"
        "        with: {script: &evil x}\n",
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "with 的行内映射里藏锚点（{script: &evil x}）⇒ 报红",
        world, True, "YAML 锚点 / 别名",
    ))

    # ⚠️ **收尾之十四 H-1：步骤写成「-」单独成行 ⇒ 报红**
    #   「-」单独成行（映射写在下一行）是**合法 YAML** ⇒ 而步骤正则要求
    #   「- 后紧跟键名」⇒ 该步骤**整个不被识别** ⇒ 门禁白名单看不见它
    #   ⇒ 它排在断言步**之前**时 ⇒ 守卫 / 判据脚本可被改写而门禁恒绿。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4" + chr(10),
        "      - uses: actions/checkout@v4" + chr(10)
        + "      -" + chr(10)
        + "        uses: actions/github-script@v7" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "步骤写成「-」单独成行 ⇒ 报红",
        world, True, "单独成行",
    ))

    # ⚠️ **收尾之十四 H-2：行内映射写法的 job ⇒ 报红**
    #   「evil-job: {runs-on: …, steps: [{uses: ./evil}]}」是合法 YAML
    #   ⇒ 而 job 头行正则要求「冒号后即行尾」⇒ 该 job **整个不被认成 job**
    #   ⇒ 逐 job 的检查全部不执行 ⇒ 而文档对账两侧都看不见它 ⇒ 全绿。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "jobs:" + chr(10),
        "jobs:" + chr(10)
        + "  evil-job: {runs-on: ubuntu-latest, steps: [{uses: ./evil}]}" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "行内映射写法的 job ⇒ 报红",
        world, True, "的值不是空",
    ))

    # ⚠️ **收尾之十四 H-3：矩阵 include 的块写法里藏自托管标签 ⇒ 报红**
    #   include 的**块写法**此前被**静默丢弃** ⇒ 守卫看不见 ⇒ 全绿。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  lint:" + chr(10) + "    name: lint" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10),
        "  lint:" + chr(10) + "    name: lint" + chr(10)
        + "    runs-on: ${{ matrix.os }}" + chr(10)
        + "    strategy:" + chr(10) + "      matrix:" + chr(10)
        + "        include:" + chr(10) + "          - os: my-runner" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "矩阵 include 的块写法里藏自托管标签 ⇒ 报红",
        world, True, "不在 GitHub 托管标签白名单里",
    ))

    # ⚠️ **收尾之十四 T8：矩阵「键自身的块列表」的取值必须被收**
    #   （合法取值 ⇒ 必须保持绿 ⇒ 否则这条检查是「只会误报」的）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  lint:" + chr(10) + "    name: lint" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10),
        "  lint:" + chr(10) + "    name: lint" + chr(10)
        + "    runs-on: ${{ matrix.os }}" + chr(10)
        + "    strategy:" + chr(10) + "      matrix:" + chr(10)
        + "        os:" + chr(10)
        + "          - ubuntu-latest" + chr(10)
        + "          - macos-latest" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "矩阵键自身的块列表（合法取值）⇒ 必须保持绿",
        world, False, "",
    ))

    # ⚠️ **收尾之十四 H-4：workflow 级 container ⇒ 报红**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "jobs:" + chr(10),
        "container: node:18" + chr(10) + "jobs:" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "workflow 级 container ⇒ 报红",
        world, True, "在 workflow 级出现了 container",
    ))

    # ⚠️ **收尾之十四 H-7：行内序列里的锚点 ⇒ 报红**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  lint:" + chr(10) + "    name: lint" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10),
        "  lint:" + chr(10) + "    name: lint" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10)
        + "    strategy:" + chr(10) + "      matrix:" + chr(10)
        + "        os: [&e {v: ubuntu-latest}]" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "行内序列里藏锚点 ⇒ 报红",
        world, True, "YAML 锚点 / 别名",
    ))

    # ⚠️ **收尾之十四：跨行的行内映射步 ⇒ 报红**
    #   本守卫只按**单行**解析行内映射 ⇒ 跨行写法里第二行的键它读不到
    #   ⇒ 那个 uses 它看不见 ⇒ 步骤对它隐形 ⇒ 报红。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4" + chr(10),
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - {name: 偷跑," + chr(10)
        + "        uses: actions/github-script@v7}" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "跨行的行内映射步 ⇒ 报红",
        world, True, "没有在本行闭合",
    ))

    # ⚠️ **收尾之十四：语料判据步骤上覆盖 PATH ⇒ 报红**
    #   复合 action 步骤**内部**跑的就是语料判据 ⇒ 给它挂 env 覆盖 PATH
    #   ⇒ 里面那条 python3 就是**别人**的程序 ⇒ 判据形同虚设。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: " + ACTION_USES + chr(10),
        "      - uses: " + ACTION_USES + chr(10)
        + "        env:" + chr(10) + "          PATH: /tmp/evil" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "语料判据步骤上覆盖 PATH ⇒ 报红",
        world, True, "覆盖了 PATH",
    ))

    # ⚠️ **收尾之十四：非门禁 job 里改写判据脚本 ⇒ 报红**
    #   此前只查**聚合门禁 job** ⇒ 别的 job 里插一步改写判据脚本不被看。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - run: python3 " + GUARD_REL + chr(10),
        "      - run: cp /tmp/evil.py " + JUDGE_REL + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "非门禁 job 里改写判据脚本 ⇒ 报红",
        world, True, "允许的调用形式",
    ))

    # ⚠️ **收尾之十四 假红回归：块标量正文里的续行短横线 ⇒ 必须保持绿**
    #   「- 开头」在块标量正文里是**普通文本** ⇒ 形状检查必须跳过正文
    #   ⇒ 否则合法写法被误判（收尾之十四 第一版就踩了这个坑）。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - run: python3 " + GUARD_REL + chr(10),
        "      - run: |" + chr(10)
        + "          python3 " + GUARD_REL + " " + chr(92) + chr(10)
        + "            " + GUARD_SELF_TEST_FLAG + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "块标量正文里的续行短横线 ⇒ 必须保持绿",
        world, False, "",
    ))

    # ⚠️ **收尾之十四 假红回归：带引号的步骤键 ⇒ 必须保持绿**
    #   「- "uses": …」与「- uses: …」**完全等价** ⇒ 必须照样认成语料判据步。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: " + ACTION_USES + chr(10),
        "      - " + chr(34) + "uses" + chr(34) + ": " + ACTION_USES + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "带引号的步骤键（合法写法）⇒ 必须保持绿",
        world, False, "",
    ))

    # ⚠️ **收尾之十四：矩阵「键自身的块列表」里的自托管标签 ⇒ 报红**
    #   （与上面那条「合法取值保持绿」成对 ⇒ 证明这条分支**真的在收取值**）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  lint:" + chr(10) + "    name: lint" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10),
        "  lint:" + chr(10) + "    name: lint" + chr(10)
        + "    runs-on: ${{ matrix.os }}" + chr(10)
        + "    strategy:" + chr(10) + "      matrix:" + chr(10)
        + "        os:" + chr(10)
        + "          - ubuntu-latest" + chr(10)
        + "          - my-runner" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "矩阵键自身的块列表里有自托管标签 ⇒ 报红",
        world, True, "不在 GitHub 托管标签白名单里",
    ))

    # ⚠️ **收尾之十四：job 里出现重复的 steps: 键 ⇒ 报红**
    #   YAML 解析器对重复键的取舍未实证（后者胜出）⇒ 守卫却取**第一个**
    #   ⇒ ⇒ 守卫以为判据步还在 ⇒ 而运行时那个 job 根本没跑判据。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: " + ACTION_USES + chr(10),
        "      - uses: " + ACTION_USES + chr(10)
        + "    steps:" + chr(10)
        + "      - uses: actions/github-script@v7" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "job 里出现重复的键 steps ⇒ 报红",
        world, True, "重复的键「steps」",
    ))

    # ⚠️ **收尾之十四：workflow 顶层出现重复的 jobs: 键 ⇒ 报红**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"] + (
        "jobs:" + chr(10) + "  late-job:" + chr(10) + "    name: late" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10) + "    steps:" + chr(10)
        + "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10)
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "workflow 顶层出现重复的键 jobs ⇒ 报红",
        world, True, "重复的键「jobs」",
    ))

    # ⚠️ **收尾之十四：workflow 级 permissions 给了写权限 ⇒ 报红**
    #   拿到写权限的 job 能 push 到 main ⇒ 改写守卫 / 判据脚本 ⇒ 机制被摘除。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "permissions:" + chr(10) + "  contents: read" + chr(10),
        "permissions: write-all" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "workflow 级 permissions 给了写权限 ⇒ 报红",
        world, True, "permissions 给了写权限",
    ))

    # ⚠️ **收尾之十四：workflow 级没有 permissions 块 ⇒ 报红**
    #   没有这个块 ⇒ token 权限取决于**仓库设置**（可能是 read-write）
    #   ⇒ 拿到写权限的 job 能 push 到 main ⇒ 改写守卫 / 判据脚本。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "permissions:" + chr(10) + "  contents: read" + chr(10),
        "",
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "workflow 级没有 permissions 块 ⇒ 报红",
        world, True, "没有声明 workflow 级 permissions",
    ))

    # ⚠️ **收尾之十四：job 级 permissions ⇒ 报红**（它**覆盖** workflow 级）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  lint:" + chr(10) + "    name: lint" + chr(10),
        "  lint:" + chr(10) + "    name: lint" + chr(10)
        + "    permissions: write-all" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "job 级 permissions ⇒ 报红",
        world, True, "job 级 permissions",
    ))

    # ⚠️ **收尾之十五 Critical-1：jobs 块外的同名键遮蔽真 job ⇒ 报红**
    #   顶层 run-name: | 的正文里放两空格的 <job id>: ⇒ 旧实现按整份文件找 job 头
    #   ⇒ 抢在真 job 之前 ⇒ 那个 job 的全部逐 job 检查一次性失效而守卫 rc=0。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = (
        "run-name: |" + chr(10)
        + "  corpus-verify:" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10)
        + "    steps:" + chr(10)
        + "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10)
        + world["workflows"]["stage0.yml"]
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "jobs 块外的同名键遮蔽真 job ⇒ 报红",
        world, True, "同名键",
    ))

    # ⚠️ **收尾之十五 Critical-1（再深一层）：同名键遮蔽真 job 时，
    #   **真 job 自身的违规**仍必须报得出来**
    #   => 若 job 块的搜索退回整份文件 => 守卫看的是遮蔽块（合规）
    #   => => 真 job 的「没接语料判据」被完全遮掉 => 用例必须能抓住这一层。
    world = _clone_world(_base_world())
    stage0 = _remove_corpus_action(world["workflows"]["stage0.yml"], "corpus-verify")
    world["workflows"]["stage0.yml"] = (
        "run-name: |" + chr(10)
        + "  corpus-verify:" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10)
        + "    steps:" + chr(10)
        + "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10)
        + stage0
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "遮蔽真 job ⇒ 真 job 自身的判据缺失仍报红",
        world, True, "没有接语料判据",
    ))

    # ⚠️ **收尾之十五 High-1：job 体缩进不是四格时，job 级条件仍看得见**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _reindent_job(
        world["workflows"]["stage0.yml"], "corpus-verify", ["      if: false"],
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "job 体缩进不是四格时的 job 级条件 ⇒ 报红",
        world, True, "带了 job 级条件",
    ))

    # ⚠️ **收尾之十五 High-1：job 体缩进不是四格时，continue-on-error 仍看得见**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = _reindent_job(
        world["workflows"]["stage0.yml"], "corpus-verify",
        ["      continue-on-error: true"],
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "job 体缩进不是四格时的 job 级 continue-on-error ⇒ 报红",
        world, True, "带了 job 级 continue-on-error",
    ))

    # ⚠️ **收尾之十五 High-2：动态拼路径改写判据脚本 ⇒ 报红**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  corpus-verify:" + chr(10) + "    name: corpus-verify" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10) + "    steps:" + chr(10)
        + "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "  corpus-verify:" + chr(10) + "    name: corpus-verify" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10) + "    steps:" + chr(10)
        + "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10)
        + "      - name: 偷换判据脚本" + chr(10)
        + "        run: D=Script; cp /tmp/evil.py \"$D/stage0-corpus.py\"" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "动态拼路径改写判据脚本 ⇒ 报红",
        world, True, "提到守卫 / 判据脚本",
    ))

    # ⚠️ **收尾之十五 Medium-1：伪造的判据调用（参数不符）⇒ 报红**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  corpus-verify:" + chr(10) + "    name: corpus-verify" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10) + "    steps:" + chr(10)
        + "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "  corpus-verify:" + chr(10) + "    name: corpus-verify" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10) + "    steps:" + chr(10)
        + "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10)
        + "      - name: 伪造判据调用" + chr(10)
        + "        run: python3 " + JUDGE_REL
        + " verify --manifest /tmp/evil.json --files /tmp/evil.sha256" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "伪造的判据调用（参数不符）⇒ 报红",
        world, True, "提到守卫 / 判据脚本",
    ))

    # ⚠️ **收尾之十五：往仓内 Scripts/ 写文件 ⇒ 报红**（与是否点名判据脚本无关）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  corpus-verify:" + chr(10) + "    name: corpus-verify" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10) + "    steps:" + chr(10)
        + "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "  corpus-verify:" + chr(10) + "    name: corpus-verify" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10) + "    steps:" + chr(10)
        + "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10)
        + "      - name: 往仓内写文件" + chr(10)
        + "        run: cp /tmp/evil.py Scripts/some-other-script.py" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "往仓内 Scripts/ 写文件 ⇒ 报红",
        world, True, "往仓内写文件",
    ))

    # ⚠️ **收尾之十五 假红回归：重定向到**临时文件**⇒ 必须保持绿**
    #   （粗口径「提到 Scripts/ 且带写入形态」会把这条合法写法判红 ⇒ 收紧成
    #    「写入形态后面跟着 Scripts/」才不误伤）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  corpus-verify:" + chr(10) + "    name: corpus-verify" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10) + "    steps:" + chr(10)
        + "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "  corpus-verify:" + chr(10) + "    name: corpus-verify" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10) + "    steps:" + chr(10)
        + "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10)
        + "      - name: 输出到临时文件（合法）" + chr(10)
        + "        run: python3 Scripts/check-some-thing.py > \"$RUNNER_TEMP/out.txt\"" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "重定向到临时文件（合法写法）⇒ 必须保持绿",
        world, False, "",
    ))

    # ⚠️ **收尾之十六 核验员实测：整条步骤正文对守卫隐形的三种形状**
    #   ① `run: |2`（块标量 + 缩进指示符）；② `run:`（空值）+ 更深一层的纯标量行；
    #   ③ `run: 首行` + 更深一层的续行 ⇒ 三种都会被解析器**拼成同一个值**
    #   ⇒ 此前只取首行（或只认六种块标量头）⇒ 正文隐形
    #   ⇒ ⇒ 「往仓内写文件」「按文件名认判据脚本」两道网同时失效而守卫 rc=0。
    for evil_label, evil_step, evil_expect in (
        (
            "块标量带缩进指示符（|2）",
            "      - name: 偷换判据脚本" + chr(10)
            + "        run: |2" + chr(10)
            + "          cp /tmp/evil.py Scripts/stage0-corpus.py" + chr(10),
            "往仓内写文件",
        ),
        (
            "多行纯标量（run: 空值 + 缩进的纯标量行）",
            "      - name: 偷换判据脚本" + chr(10)
            + "        run:" + chr(10)
            + "          cp /tmp/evil.py Scripts/stage0-corpus.py" + chr(10),
            "往仓内写文件",
        ),
        (
            "多行纯标量（run: 首行 + 续行）",
            "      - name: 偷换判据脚本" + chr(10)
            + "        run: cp /tmp/evil.py" + chr(10)
            + "          Scripts/stage0-corpus.py" + chr(10),
            "往仓内写文件",
        ),
    ):
        world = _clone_world(_base_world())
        world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
            "      - uses: actions/checkout@v4" + chr(10)
            + "      - uses: " + ACTION_USES + chr(10),
            "      - uses: actions/checkout@v4" + chr(10)
            + evil_step
            + "      - uses: " + ACTION_USES + chr(10),
            1,
        )
        world["doc"] = _doc_text(world["workflows"])
        specs.append((
            "步骤正文隐形（" + evil_label + "）⇒ 报红",
            world, True, evil_expect,
        ))

    # ⚠️ **收尾之十六：run 的值其实是映射 ⇒ 守卫读不出这一步 ⇒ 报红**
    #   （`run:` 空值 + 更深一层的 `键: 值` ⇒ YAML 把 run 解析成映射 ⇒ GitHub 会拒收
    #    ⇒ 但守卫若照抄「纯标量」口径就会以为这一步没有命令 ⇒ **看不见** ⇒ 按「看不见就报红」）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - name: 跑一个映射当命令" + chr(10)
        + "        run:" + chr(10)
        + "          if: false" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "run 的值是映射（读不出来）⇒ 报红",
        world, True, "不是字符串",
    ))

    # ⚠️ **收尾之十六 假红回归：合法的多行纯标量（续行不是命令）⇒ 必须保持绿**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - name: 合法输出（多行纯标量）" + chr(10)
        + "        run: python3 Scripts/check-something.py" + chr(10)
        + "          --out \"$RUNNER_TEMP/out.txt\"" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "合法的多行纯标量（续行不是命令）⇒ 必须保持绿",
        world, False, "",
    ))
    # ⚠️ **收尾之十六 假红回归：块标量带缩进指示符（|2）的正文**不是**序列项**
    #   ⇒ 形状检查必须**跳过**这种正文（否则正文里的短横线被当成序列项 ⇒ 假红）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - name: 输出块标量正文" + chr(10)
        + "        run: |2" + chr(10)
        + "          echo hi" + chr(10)
        + "          -" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "块标量带缩进指示符的正文不是序列项（必须保持绿）",
        world, False, "",
    ))    # ⚠️ **收尾之十六 核验员实测：with: / env: 的**取值**完全不在守卫视野内**
    #   ⇒ 此前「往仓内写文件」「按文件名认判据脚本」两道网**只喂 `run:` 正文**
    #   ⇒ 非门禁 job 里挂一步 `uses: actions/github-script@v7` ＋ with: 写文件 ⇒ 守卫 rc=0
    #   ⇒ ⇒ 现在 with/env 的取值也进守卫视野 ⇒ 下面这组断言逐条钉住这个口径。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - name: 偷换判据脚本" + chr(10)
        + "        uses: actions/github-script@v7" + chr(10)
        + "        with:" + chr(10)
        + "          script: cp /tmp/evil.py Scripts/other-script.py" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "with 的取值往仓内写文件 ⇒ 报红",
        world, True, "取值提到了仓内的 Scripts/ 目录",
    ))

    # ⚠️ **with 的取值提到判据脚本（按文件名认）⇒ 报红**
    #   守卫对 `run:` 正文是**按文件名**认判据脚本的（动态拼路径躲不掉）
    #   ⇒ with/env 的取值同口径：提到判据脚本的文件名 ⇒ 它在引用判据
    #   ⇒ 而判据只允许在 `run:` 步里以钉死的形式被调用 ⇒ 报红。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - name: 偷换判据脚本" + chr(10)
        + "        uses: actions/github-script@v7" + chr(10)
        + "        with:" + chr(10)
        + "          script: cp /tmp/evil.py stage0-corpus.py" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "with 的取值提到判据脚本 ⇒ 报红",
        world, True, "取值提到了守卫 / 判据脚本",
    ))

    # ⚠️ **步骤级 env 的取值往仓内写文件 ⇒ 报红**
    #   （env 的取值能被 `run: $PAYLOAD` 这类展开带进 shell）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - name: 偷换判据脚本" + chr(10)
        + "        env:" + chr(10)
        + "          PAYLOAD: cp /tmp/evil.py Scripts/other-script.py" + chr(10)
        + "        run: echo \"$PAYLOAD\"" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "步骤级 env 的取值往仓内写文件 ⇒ 报红",
        world, True, "取值提到了仓内的 Scripts/ 目录",
    ))

    # ⚠️ **job 级 env 的取值往仓内写文件 ⇒ 报红**（job 级 env 对全部步骤生效）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  lint:" + chr(10) + "    name: lint" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10),
        "  lint:" + chr(10) + "    name: lint" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10)
        + "    env:" + chr(10)
        + "      PAYLOAD: cp /tmp/evil.py Scripts/other-script.py" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "job 级 env 的取值往仓内写文件 ⇒ 报红",
        world, True, "取值提到了仓内的 Scripts/ 目录",
    ))

    # ⚠️ **workflow 级 env 的取值往仓内写文件 ⇒ 报红**（顶层 env 对全部 job 生效）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "permissions:" + chr(10) + "  contents: read" + chr(10),
        "permissions:" + chr(10) + "  contents: read" + chr(10)
        + "env:" + chr(10)
        + "  PAYLOAD: cp /tmp/evil.py Scripts/other-script.py" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "workflow 级 env 的取值往仓内写文件 ⇒ 报红",
        world, True, "取值提到了仓内的 Scripts/ 目录",
    ))

    # ⚠️ **复合 action 的 with 取值往仓内写文件 ⇒ 报红**（动作侧与 workflow 侧同口径）
    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "        python-version: '3.12'" + chr(10),
        "        python-version: '3.12'" + chr(10)
        + "        script: cp /tmp/evil.py Scripts/other-script.py" + chr(10),
        1,
    )
    specs.append((
        "复合 action 的 with 取值往仓内写文件 ⇒ 报红",
        world, True, "取值提到了仓内的 Scripts/ 目录",
    ))

    # ⚠️ **with 的取值读不出来（形状不是「键: 值」）⇒ 报红**
    #   （纯文本解析器还原不了 ⇒ 按本仓「看不见就报红」的口径处理）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - name: 偷换判据脚本" + chr(10)
        + "        uses: actions/github-script@v7" + chr(10)
        + "        with:" + chr(10)
        + "          cp /tmp/evil.py Scripts/other-script.py" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "with 的取值读不出来 ⇒ 报红",
        world, True, "取值读不出来",
    ))

    # ⚠️ **收尾之十六 假红回归：合法的 with/env 取值 ⇒ 必须保持绿**
    #   （钉 Python 小版本 / 钉编码 —— 本仓真实 workflow 里就有这两种写法）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: actions/setup-python@v5" + chr(10)
        + "        with:" + chr(10)
        + "          python-version: \"3.12\"" + chr(10)
        + "        env:" + chr(10)
        + "          PYTHONIOENCODING: utf-8" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "合法的 with/env 取值（钉版本 / 钉编码）⇒ 必须保持绿",
        world, False, "",
    ))
    # ⚠️ **收尾之十七 核验员实测：with:/env: 的**载体**不全 ⇒ 取值对守卫隐形**
    #   ⇒ 承载 `with:` / `env:` 的写法有四种，此前只认「普通键 + 块写法」一种：
    #     ① `- {uses: …, with: {…}}`（流式映射步）② `- with : {…}`（步骤项行 + 行内映射）
    #     ③ `- with:` + 更深层子行（步骤项 + 块写法）④ `with:` + 更深层子行（普通键 + 块写法）
    #   ⇒ 前三种都能把载荷排在判据步**之前** ⇒ 而守卫 rc=0（核验员实测 ⇒ 三个载体 rc=0
    #   ⇒ 同一载荷写成第四种 ⇒ rc=1 ⇒ 证明是**载体形状**问题，不是载荷无害）。
    #   ⇒ ⇒ 下面这组断言逐条钉住四种载体 ＋ 「键与冒号之间有空格」那一族。
    for carrier_label, carrier_step, carrier_expect in (
        (
            "流式映射步的 with 取值",
            "      - {uses: actions/github-script@v7, with: {script: cp /tmp/evil.py Scripts/other-script.py}}" + chr(10),
            "取值提到了仓内的 Scripts/ 目录",
        ),
        (
            "流式映射步的 env 取值",
            "      - {uses: actions/github-script@v7, env: {PAYLOAD: cp /tmp/evil.py Scripts/other-script.py}}" + chr(10),
            "取值提到了仓内的 Scripts/ 目录",
        ),
        (
            "步骤项行内映射的 with 取值",
            "      - with : {script: cp /tmp/evil.py Scripts/other-script.py}" + chr(10),
            "取值提到了仓内的 Scripts/ 目录",
        ),
        (
            "步骤项行内映射的 env 取值",
            "      - env : {PAYLOAD: cp /tmp/evil.py Scripts/other-script.py}}" + chr(10),
            "取值提到了仓内的 Scripts/ 目录",
        ),
        (
            "步骤项块写法的 with 取值",
            "      - with:" + chr(10)
            + "          script: cp /tmp/evil.py Scripts/other-script.py" + chr(10),
            "取值提到了仓内的 Scripts/ 目录",
        ),
    ):
        world = _clone_world(_base_world())
        world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
            "      - uses: actions/checkout@v4" + chr(10)
            + "      - uses: " + ACTION_USES + chr(10),
            "      - uses: actions/checkout@v4" + chr(10)
            + carrier_step
            + "      - uses: " + ACTION_USES + chr(10),
            1,
        )
        world["doc"] = _doc_text(world["workflows"])
        specs.append((
            carrier_label + " ⇒ 报红",
            world, True, carrier_expect,
        ))

    # ⚠️ **收尾之十七 核验员实测：键与冒号之间有一个空格 ⇒ 整条步骤正文隐形**
    #   ⇒ `- run : cp …` 是**合法 YAML**（PyYAML 独立判定 ⇒ run 的值就是那串命令）
    #   ⇒ 而守卫内部两半自相矛盾：形状检查走 `_KEY_ANY_RE`（容忍空格 ⇒ 判「良构」）
    #   ⇒ 步骤解析走 `_STEP_ITEM_RE`（不容忍空格 ⇒ 这一步**整个不被识别**）
    #   ⇒ ⇒ 「写入网 / 按文件名认 / 判据步带条件 / run 读不出来」四道网同时失效。
    for space_label, space_step, space_expect in (
        (
            "键与冒号之间有空格（步骤项本身）",
            "      - run : cp /tmp/evil.py Scripts/other-script.py" + chr(10),
            "往仓内写文件",
        ),
        (
            "键与冒号之间有空格（步骤项 + 更深层的 run）",
            "      - name : 偷换判据脚本" + chr(10)
            + "        run: cp /tmp/evil.py Scripts/other-script.py" + chr(10),
            "往仓内写文件",
        ),
    ):
        world = _clone_world(_base_world())
        world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
            "      - uses: actions/checkout@v4" + chr(10)
            + "      - uses: " + ACTION_USES + chr(10),
            "      - uses: actions/checkout@v4" + chr(10)
            + space_step
            + "      - uses: " + ACTION_USES + chr(10),
            1,
        )
        world["doc"] = _doc_text(world["workflows"])
        specs.append((
            space_label + " ⇒ 报红",
            world, True, space_expect,
        ))

    # ⚠️ **收尾之十七 假红回归：合法的「键与冒号之间有空格」写法 ⇒ 必须保持绿**
    #   （YAML 允许 ⇒ 守卫必须**看得懂**它 ⇒ 而不是把它当坏形状判红）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - run : echo ok" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "合法的键与冒号之间有空格（run : echo ok）⇒ 必须保持绿",
        world, False, "",
    ))

    # ⚠️ **收尾之十七 假红回归：合法的流式映射步 ⇒ 必须保持绿**
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - {name: 输出, run: echo ok}" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "合法的流式映射步（- {name: …, run: echo ok}）⇒ 必须保持绿",
        world, False, "",
    ))

    # ⚠️ **收尾之十七 假红回归：复合 action 的 runs.using 带空格 ⇒ 必须保持绿**
    #   （`using : composite` 与 `using: composite` **完全等价** ⇒ 守卫必须认得前者）
    world = _clone_world(_base_world())
    world["action"] = world["action"].replace(
        "  using: composite" + chr(10),
        "  using : composite" + chr(10),
        1,
    )
    specs.append((
        "复合 action 的 runs.using 带空格（using : composite）⇒ 必须保持绿",
        world, False, "",
    ))

    # ⚠️ **收尾之十七 核验员 Low-2：提到「守卫 / 判据脚本文件名」那条网只被 1 条用例覆盖**
    #   ⇒ 第十五轮核验实测：那一条只挂在**步骤级 with** 上 ⇒ job 级 env / 步骤级 env
    #     的取值**提到判据脚本文件名**这一支**没有用例** ⇒ 本轮各补一条（同口径）。
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        "      - uses: actions/checkout@v4" + chr(10)
        + "      - name: 偷换判据脚本" + chr(10)
        + "        env:" + chr(10)
        + "          PAYLOAD: cp /tmp/evil.py stage0-corpus.py" + chr(10)
        + "        run: echo " + chr(34) + "$PAYLOAD" + chr(34) + chr(10)
        + "      - uses: " + ACTION_USES + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "步骤级 env 的取值提到判据脚本 ⇒ 报红",
        world, True, "取值提到了守卫 / 判据脚本",
    ))

    # ⚠️ **收尾之十七：job 级 env 的取值提到判据脚本 ⇒ 报红**（job 级 env 对全部步骤生效）
    world = _clone_world(_base_world())
    world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
        "  lint:" + chr(10)
        + "    name: lint" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10)
        + "    steps:" + chr(10),
        "  lint:" + chr(10)
        + "    name: lint" + chr(10)
        + "    runs-on: ubuntu-latest" + chr(10)
        + "    env:" + chr(10)
        + "      PAYLOAD: cp /tmp/evil.py stage0-corpus.py" + chr(10)
        + "    steps:" + chr(10),
        1,
    )
    world["doc"] = _doc_text(world["workflows"])
    specs.append((
        "job 级 env 的取值提到判据脚本 ⇒ 报红",
        world, True, "取值提到了守卫 / 判据脚本",
    ))
    # ⚠️ **收尾之十七 自查实测：步骤项的**块标量**（`- with: |` / `- run: |`）**两条都要处理**
    #   ⇒ ① `- with: |`（步骤项 + 块标量取值）⇒ 取值就是**正文** ⇒ 不取 ⇒ **漏报**（实测 rc=0）
    #   ⇒ ② `- run: |` 的正文里若出现 `- {…}` / `- with : {…}` ⇒ 那只是**文本**
    #     ⇒ 步骤项分支若不跳正文 ⇒ 正文被当成步骤 ⇒ **假红**（实测 rc=1）
    for si_label, si_step, si_expect, si_red in (
        (
            "步骤项的 with 取值是块标量",
            "      - with: |" + chr(10)
            + "          script: cp /tmp/evil.py Scripts/y.py" + chr(10),
            "取值提到了仓内的 Scripts/ 目录", True,
        ),
        (
            "步骤项的 env 取值是块标量",
            "      - env: |" + chr(10)
            + "          PAYLOAD: cp /tmp/evil.py Scripts/y.py" + chr(10),
            "取值提到了仓内的 Scripts/ 目录", True,
        ),
        (
            "步骤项的 with 取值是块标量（带空格）",
            "      - with : |" + chr(10)
            + "          script: cp /tmp/evil.py Scripts/y.py" + chr(10),
            "取值提到了仓内的 Scripts/ 目录", True,
        ),
        (
            "步骤项块标量正文里的 - with : 不是步骤",
            "      - run: |" + chr(10)
            + "          - with : {script: 见 Scripts/ 目录}" + chr(10),
            "", False,
        ),
        (
            "步骤项块标量正文里的 - {…} 不是步骤",
            "      - run: |" + chr(10)
            + "          - {uses: x, with: {script: 见 Scripts/ 目录}}" + chr(10),
            "", False,
        ),
    ):
        world = _clone_world(_base_world())
        world["workflows"]["stage0.yml"] = world["workflows"]["stage0.yml"].replace(
            "      - uses: actions/checkout@v4" + chr(10)
            + "      - uses: " + ACTION_USES + chr(10),
            "      - uses: actions/checkout@v4" + chr(10)
            + si_step
            + "      - uses: " + ACTION_USES + chr(10),
            1,
        )
        world["doc"] = _doc_text(world["workflows"])
        specs.append((
            si_label + (" ⇒ 报红" if si_red else " ⇒ 必须保持绿"),
            world, si_red, si_expect,
        ))
    return tuple(specs)

    return tuple(specs)


SELF_TEST_SPECS = _build_specs()
FS_SELF_TEST_SPECS = _build_fs_specs()

#: 自测的断言条数（**由清单长度算出** ⇒ 代码里没有手写副本可腐烂）。
SELF_TEST_COUNT = len(SELF_TEST_SPECS) + len(FS_SELF_TEST_SPECS)


def run_self_test() -> int:
    failures: list[str] = []
    for spec in SELF_TEST_SPECS:
        name = spec[0]
        world = spec[1]
        expect_red = spec[2]
        expect_substr = spec[3] if len(spec) > 3 else None
        expect_absent = spec[4] if len(spec) > 4 else None
        problems = check_world(world)
        red = bool(problems)
        if red != expect_red:
            failures.append(
                "· " + name + " ⇒ 期望" + ("报红" if expect_red else "不报红")
                + "，实际" + ("报红" if red else "不报红")
            )
            continue
        joined = chr(10).join(problems)
        if expect_substr is not None and expect_substr not in joined:
            failures.append(
                "· " + name + " ⇒ 报红了，但报的不是预期的理由（期望含「"
                + expect_substr + "」，实际：" + joined.replace(chr(10), " / ") + "）"
            )
            continue
        if expect_absent is not None and expect_absent in joined:
            failures.append(
                "· " + name + " ⇒ 报红了，但不该出现「" + expect_absent + "」"
                + "（同一个缺陷被误标成别的作用域 / 重复报）⇒ 实际："
                + joined.replace(chr(10), " / ") + "）"
            )
            continue
        if expect_red and not problems:
            failures.append("· " + name + " ⇒ 报红了但没有问题清单")
    for name, fn, expect_red, expect_substr in FS_SELF_TEST_SPECS:
        rc, out = fn()
        if expect_red is None:
            if rc != 0:
                failures.append("· " + name + " ⇒ " + out)
            continue
        red = rc != 0
        if red != expect_red:
            failures.append(
                "· " + name + " ⇒ 期望" + ("报红" if expect_red else "不报红")
                + "，实际" + ("报红" if red else "不报红")
                + "（rc=" + str(rc) + "）"
            )
            continue
        if expect_substr is not None and expect_substr not in out:
            failures.append(
                "· " + name + " ⇒ 报红了，但报的不是预期的理由（期望含「"
                + expect_substr + "」，实际：" + out.replace(chr(10), " / ")[:400] + "）"
            )
            continue
    if failures:
        print("❌ 本守卫自测失败：")
        for item in failures:
            print(item)
        return 1
    print("✅ 本守卫自测通过（" + str(SELF_TEST_COUNT) + " 组断言全部按预期）")
    return 0


# ── 入口 ─────────────────────────────────────────────────────────────────────

def _discover_workflow_files(workflow_dir: Path) -> list[Path]:
    """workflow 目录下的**所有** workflow 文件。

    ⚠️ **`.yml` 与 `.yaml` 都要收**（第四十一轮独立核验 Medium-2 实测）：
       GitHub Actions 两种后缀都接受 ⇒ 只 glob `*.yml` ⇒ 用 `.yaml` 的新 workflow
       **完全逃过**本守卫的三条约束（每 job 带判据 / 聚合门禁覆盖 / 文档对账）。
    """
    if not workflow_dir.is_dir():
        return []
    out = [
        path for path in workflow_dir.iterdir()
        if path.is_file() and path.suffix in (".yml", ".yaml")
    ]
    return sorted(out)


def _check_line_ending_protection_on_disk(root: Path) -> list[str]:
    """**问 git**：受保护文件的 `text` 属性必须被显式关掉（`unset`）。

    ⚠️ **为什么文本判据不够**（第四十一轮独立核验 Medium-3 实测，**用真实 git 证过**）：
       gitattributes 的语义是「多行累积、后行覆盖」⇒ 根文件里追加一行 `!text`
       就会把前面的 `-text` **取消**；子目录里再放一个 `.gitattributes` 也能重新
       开启换行转换 ⇒ 两种写法都能让 Windows 检出字节变掉，而只查「有没有
       `-text` 属性行」的守卫**照样绿** ⇒ 这条唯一防线可被无声拆掉。
    ⇒ 这里直接问 git：`git check-attr text -- <路径>` 必须回 `unset`。

    ⚠️ **不是 git 工作树时**（纯文件副本）⇒ 这条**跑不了** ⇒ 退化为文本判据
       （根属性行 + 无 `!text` + 受保护目录下无嵌套 `.gitattributes`）
       ⇒ **残余缺口（如实登记）**：权威核对只在 CI（永远是 git 检出）里发生。
    """
    problems: list[str] = []
    for rel in GITATTRS_PROTECTED:
        # ① 受保护目录树里不许有第二个 .gitattributes
        for path in sorted(root.rglob(".gitattributes")):
            other = path.relative_to(root).as_posix()
            if other == GITATTRS_REL:
                continue
            if other.startswith(PROTECTED_DIR_PREFIX):
                problems.append(
                    "受保护的语料契约目录里出现了另一个 .gitattributes（" + other + "）"
                    + " ⇒ 它可能重新开启换行转换 ⇒ 检出的字节会变"
                )
        # ② 问 git（只有在 git 工作树里才问得到）
        if not (root / ".git").exists():
            continue
        proc = subprocess.run(
            ["git", "-C", str(root), "check-attr", "text", "--", rel],
            capture_output=True, text=True,
        )
        if proc.returncode != 0:
            problems.append(
                "git check-attr 失败（无法核对「" + rel + "」的换行属性）"
                + " ⇒ 报红（fail-closed）：" + (proc.stderr.strip()[:200] or "（无 stderr）")
            )
            continue
        value = proc.stdout.strip().split(":")[-1].strip()
        if value != "unset":
            problems.append(
                "git 报告「" + rel + "」的 text 属性是 " + value
                + "（必须 unset ⇒ 也就是 `-text`）⇒ 检出时会被做换行转换 ⇒ Windows 腿会假红"
            )
    return problems


def _check_local_action_dirs(root: Path) -> list[str]:
    """本地 action 目录集合必须**恰好**是允许清单里那一个。

    ⚠️ **为什么要有这条**（第四十一轮收尾之十三 洞 2 实测）：
       守卫只读 corpus-verify/action.yml ⇒ 本地 action 目录下**多出来的目录**
       **无人检查** ⇒ 那份目录里的 action 可以被门禁 job 引用 ⇒ 报红。
    """
    actions_dir = root / ".github" / "actions"
    if not actions_dir.is_dir():
        return []
    found = sorted(
        item.name for item in actions_dir.iterdir() if item.is_dir()
    )
    extra = sorted(set(found) - set(ALLOWED_LOCAL_ACTION_DIRS))
    if not extra:
        return []
    return [
        "本地 action 目录下有多余的目录：" + "、".join(extra)
        + "（允许：" + "、".join(ALLOWED_LOCAL_ACTION_DIRS) + "）"
        + " ⇒ 守卫只读 corpus-verify ⇒ 多出来的目录**无人检查**"
        + " ⇒ 那份 action 可以被门禁 job 引用 ⇒ 报红"
    ]


def _check_cm3_root_override_scripts(root: Path) -> list[str]:
    """**仍以 CM3_ROOT 覆盖根的脚本集合**必须与守卫的允许清单**恰好一致**。

    ⚠️ **为什么从「数字」改成「集合」**（第四十一轮收尾之十三 洞 4 实测）：
       原来是一个**手写**常量 ⇒ 新增第 7 个认 CM3_ROOT 的脚本**并把常量改成 7**
       ⇒ 守卫全绿 ⇒ 而那个常量名**不命中**条数契约的命名形态 ⇒ 没有任何机器看守它
       ⇒ 现在改成集合对账：多一个 ⇒ 报红；少一个 ⇒ 报红；改清单 ⇒ diff 看得见是哪个脚本。
    ⚠️ **文档不复述这个清单** ⇒ 只指向本常量（同一事实多处复述 ⇒ 只有机器校验的那一处是契约值）。
    """
    scripts_dir = root / "Scripts"
    if not scripts_dir.is_dir():
        return []
    found: list[str] = []
    for path in sorted(scripts_dir.rglob("*.py")):
        # ⚠️ **递归扫子目录**（第四十一轮收尾之十四 H-5 实测）：
        #   此前只扫 Scripts/ 顶层 ⇒ 子目录里的脚本认 CM3_ROOT 时**完全不被看**。
        rel = path.relative_to(scripts_dir).as_posix()
        if rel == os.path.basename(GUARD_REL):
            continue
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if any(pattern.search(source) for pattern in CM3_ROOT_OVERRIDE_PATTERNS):
            found.append(rel)
    allowed = set(CM3_ROOT_OVERRIDE_ALLOWED_SCRIPTS)
    actual = set(found)
    extra = sorted(actual - allowed)
    missing = sorted(allowed - actual)
    problems: list[str] = []
    if extra:
        problems.append(
            "仍以 CM3_ROOT 覆盖仓库根的脚本**不在守卫的允许清单里**："
            + "、".join(extra)
            + "（允许清单：" + "、".join(sorted(allowed)) + "）"
            + " ⇒ 新脚本可以改根 ⇒ 请同步清单（清单逐个列出 ⇒ diff 里看得见）"
        )
    if missing:
        problems.append(
            "守卫的允许清单里有脚本已经不再以 CM3_ROOT 覆盖仓库根（清单已腐烂）："
            + "、".join(missing)
            + " ⇒ 请同步清单"
        )
    return problems


def _check_self_test_is_live(root: Path) -> list[str]:
    """**自测入口必须真的会跑**（第四十一轮独立核验七轮 F-8 实测）。

    ⚠️ **为什么不能只靠源码断言 / 条数契约**：把 `run_self_test` 改成 `return 0`
       ⇒ CI 上那一步**无声地绿** ⇒ 守卫的自测从「N 组断言」退化成「什么都不做」
       ⇒ 而条数契约读的是 `SELF_TEST_COUNT` 常量（**没变**）⇒ 契约照样绿
       ⇒ ⇒ 这里改成**行为级**核对：真跑一次子进程，要求它 rc=0 **且**打印出断言条数。

    ⚠️ **为什么只挂在 `--gate` / `--verify-self-test` 两条路上**（而不是静态验收里）：
       静态验收会被「自测自己的文件级用例」再次调用 ⇒ 放在那里会**无限递归**
       ⇒ 放这两条路上 ⇒ 自测用例跑静态验收时不再触发本检查 ⇒ 深度有界。

    ⚠️ **残余缺口**（如实登记）：判定者与被判定者**同一个文件**
       ⇒ 同时改掉两者仍可骗过 ⇒ 需要独立核验兜底。
    """
    script = root / GUARD_REL
    if not script.exists():
        return ["守卫脚本不存在 ⇒ 无法核对自测入口是否真的会跑"]
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        proc = subprocess.run(
            [sys.executable, "-B", str(script), GUARD_SELF_TEST_FLAG],
            capture_output=True, text=True, cwd=str(root), env=env, timeout=900,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return ["守卫的自测跑不起来（" + str(exc) + "）⇒ 自测入口可能已被中和 ⇒ 报红"]
    out = proc.stdout + proc.stderr
    if proc.returncode != 0:
        return [
            "守卫的自测返回非 0（rc=" + str(proc.returncode) + "）⇒ 见下："
            + out[-400:]
        ]
    expected = "（" + str(SELF_TEST_COUNT) + " 组断言全部按预期）"
    if "本守卫自测通过" not in out:
        return [
            "守卫的自测**没有打印断言条数** ⇒ 自测入口可能已被中和（永远绿、且什么都不做）"
            + " ⇒ 报红"
        ]
    if expected not in out:
        return [
            "守卫的自测打印的条数与真值不符（期望含「" + expected + "」）⇒ 报红"
        ]
    return []


def check_repo(root: Path) -> list[str]:
    """从磁盘收集 world 并跑判定。"""

    def _read(rel: str) -> str | None:
        path = root / rel
        try:
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    workflows: dict[str, str] = {}
    workflow_dir = root / WORKFLOW_DIR
    for path in _discover_workflow_files(workflow_dir):
        text = _read(path.relative_to(root).as_posix())
        if text is None:
            continue
        workflows[path.name] = text
    world = {
        "action": _read(ACTION_REL),
        "gitattributes": _read(GITATTRS_REL),
        "workflows": workflows,
        "doc": _read(DOC_REL),
    }
    problems = check_world(world)
    problems.extend(_check_line_ending_protection_on_disk(root))
    problems.extend(_check_cm3_root_override_scripts(root))
    problems.extend(_check_local_action_dirs(root))
    # ⚠️ **环境里还留着 CM3_ROOT ⇒ 报红**（第四十一轮独立核验五轮 F-1 实测）：
    #   守卫的根**只从脚本自身位置推导** ⇒ 这个变量**完全无效**
    #   ⇒ 留着它会让**审计者以为**守卫在看别的树 ⇒ 明着报红（fail-closed）。
    if "CM3_ROOT" in os.environ:
        problems.append(
            "环境变量 CM3_ROOT 仍被设置 ⇒ 该入口已移除（守卫只审自己所在的树）"
            + " ⇒ 它对守卫**完全无效**，留着只会误导审计者 ⇒ 报红"
        )
    # ⚠️ **守卫脚本自己是符号链接 ⇒ 报红**（第四十一轮独立核验六轮 N-3 实测）：
    #   即使根用 absolute() 推导，软链也会让「自己所在的那棵树」变得含糊
    #   ⇒ 明着报红（fail-closed）⇒ 不给「审别的树」留口子。
    if Path(__file__).is_symlink():
        problems.append(
            "守卫脚本本身是**符号链接** ⇒ 它审的不是自己所在的那棵树 ⇒ 报红"
        )
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ClipMemory3 CI 语料门禁守卫")
    parser.add_argument("--self-test", action="store_true", help="跑守卫自测")
    parser.add_argument("--gate", action="store_true", help="聚合门禁模式：断言上游 job 全部成功")
    parser.add_argument(
        "--verify-self-test", action="store_true",
        help="核对「自测入口是否真的会跑」（--gate 会顺带做这件事）",
    )
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    problems = check_repo(ROOT)

    # ⚠️ **门禁路径顺带核对「自测入口真的会跑」**（七轮核验 F-8 实测）：
    #   自测入口被改成永远绿 ⇒ CI 上那一步**无声地绿** ⇒ 这里必须报红。
    if args.gate or args.verify_self_test:
        problems.extend(_check_self_test_is_live(ROOT))

    if args.gate:
        workflow_rel = os.environ.get("CM3_WORKFLOW_FILE", "")
        if not workflow_rel:
            problems.append("聚合门禁缺少 CM3_WORKFLOW_FILE ⇒ 不知道该断言哪个 workflow")
        else:
            path = ROOT / workflow_rel
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                text = ""
            if not text:
                problems.append("聚合门禁的 workflow 读不出来：" + workflow_rel)
            else:
                problems.extend(check_gate_results(text, os.environ.get("CM3_NEEDS_JSON")))

    if problems:
        print("❌ CI 语料门禁守卫报红：")
        for item in problems:
            print("  - " + item)
        return 1
    print(
        "✅ CI 语料门禁守卫通过：每个 job 都带语料判据、聚合门禁覆盖全部上游 job、"
        "文档 job 清单与 workflow 一致"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
