#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ClipMemory 3.0 · CI 语料门禁守卫的**反向对照套件**（第四十一轮收尾之十二）。

做两件事，**全程在仓外副本里做**（真仓零改动）：

1. **改坏守卫源码** ⇒ 对应的**自测用例**必须变红（⇒ 那条判据有牙齿）。
2. **改坏 workflow / action 文件** ⇒ **静态验收**必须报红（⇒ 守卫抓得住真实绕过形态）。

⚠️ **为什么第 2 类必须在这里**（第四十一轮收尾之十二 实测）：
   只做第 1 类 ⇒ **看不见 workflow 侧的绕过** ⇒ 第十轮独立核验就是靠第 2 类
   当场逼出「键序绕过」那个洞（守卫 rc=0 ⇒ 文档里「整类被拒」那句话是假的）。
⚠️ **为什么必须进仓**：在仓外 ⇒ CI 从不执行 ⇒ 套件自己腐烂无人报警。
⚠️ **判定口径**：每条变异都要让**对应用例**变红（rc≠0）**且**输出里出现指定片段
   ⇒ 缺一不可才算抓住 ⇒ 避免「别的用例顺带变红」被误算成抓住。
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

#: 仓库根（**从脚本自身位置推导** ⇒ 不依赖环境变量）。
ROOT = Path(__file__).absolute().parents[1]

#: 被测的守卫脚本。
GUARD_REL = "Scripts/check-ci-corpus-gate.py"

#: 副本里**排除**这些（大目录 / 版本库）⇒ 快且不影响判定。
COPY_IGNORE = shutil.ignore_patterns(
    ".git", "target", "__pycache__", "node_modules", "*.pyc", ".build",
)

#: 副本里**必须**带上这些（守卫要读它们）。
COPY_FILES = (
    ".gitattributes",
    "AGENTS.md",
    ".github/actions/corpus-verify/action.yml",
)


def make_repo() -> str:
    """把仓复制到**临时目录**（⇒ 真仓零改动）。"""
    tmp = tempfile.mkdtemp(prefix="cm3-reverse-")
    for rel in COPY_FILES:
        src = os.path.join(str(ROOT), rel)
        dst = os.path.join(tmp, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    shutil.copytree(
        os.path.join(str(ROOT), "Scripts"),
        os.path.join(tmp, "Scripts"),
        ignore=COPY_IGNORE,
    )
    shutil.copytree(
        os.path.join(str(ROOT), ".github/workflows"),
        os.path.join(tmp, ".github/workflows"),
    )
    subprocess.run(["git", "init", "-q", tmp], capture_output=True, text=True)
    return tmp


def run_guard(root: str, mode: str) -> tuple[int, str]:
    """在副本里跑守卫（self-test = 自测；static = 静态验收）。"""
    cmd = [sys.executable, "-B", os.path.join(root, GUARD_REL)]
    if mode == "self-test":
        cmd.append("--self-test")
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        cwd=root,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
    )
    return proc.returncode, proc.stdout + proc.stderr


#: **全部变异**（每条 = 一次「把某个文件改坏」的实验）。
#: ⚠️ **元组结构**：(种类, 说明, 目标文件, 改前的原文, 改后的原文, 期望出现的片段, 判定模式)
#:   种类：source = 改守卫源码；file = 改 workflow / action 文件。
#:   判定模式：self-test = 跑守卫自测（改坏源码 ⇒ 自测必须变红）；
#:             static = 跑静态验收（改坏 workflow ⇒ 验收必须报红）。
#: ⚠️ **真值由此清单现算**（len）⇒ 文档里不复述条数 ⇒ 不会腐烂。
#: **全部变异**（每条 = 一次「把某个文件改坏」的实验）。
#: ⚠️ **元组结构**：(种类, 说明, 目标文件, 改前的原文, 改后的原文, 期望出现的片段, 判定模式)
#:   种类：source = 改守卫源码；file = 改 workflow / action 文件。
#:   判定模式：self-test = 跑守卫自测（改坏源码 ⇒ 自测必须变红）；
#:             static = 跑静态验收（改坏 workflow ⇒ 验收必须报红）。
#: ⚠️ **真值由此清单现算**（len）⇒ 文档里不复述条数 ⇒ 不会腐烂。
MUTATIONS = (
    (
        'file',
        'M110 收尾之三十三：把步骤藏进嵌套序列（- - {run: …}）',
        '.github/workflows/stage0.yml',
        '      - run: cargo fmt --all --check' + chr(10),
        '      - run: cargo fmt --all --check' + chr(10)
        + '      - - {run: cp /tmp/evil.py Scripts/stage0-corpus.py}' + chr(10),
        '嵌套序列',
        'static',
    ),
    (
        'file',
        'M111 收尾之三十三：把步骤藏进行内序列（- [ {run: …} ]）',
        '.github/workflows/stage0.yml',
        '      - run: cargo fmt --all --check' + chr(10),
        '      - run: cargo fmt --all --check' + chr(10)
        + '      - [{run: cp /tmp/evil.py Scripts/stage0-corpus.py}]' + chr(10),
        '行内序列',
        'static',
    ),
    (
        'source',
        'M112 收尾之三十三：守卫不再把嵌套序列当成看不懂的形状',
        'Scripts/check-ci-corpus-gate.py',
        '            if payload == "-" or payload.startswith("- "):',
        '            if False:',
        '嵌套序列',
        'self-test',
    ),
    (
        'source',
        'M113 收尾之三十三：守卫不再把行内序列当成看不懂的形状',
        'Scripts/check-ci-corpus-gate.py',
        '                out.append((idx + 1, "序列项里是一个行内序列 ⇒ 本守卫读不到里面的映射"))',
        '                pass',
        '行内序列',
        'self-test',
    ),
    (
        'file',
        'M114 收尾之三十三：job 级显示名用双引号里的反斜杠转义（守卫还原不出真值）',
        '.github/workflows/stage0.yml',
        '    name: 聚合门禁 · stage0（任一 job 失败即红）' + chr(10),
        '    name: "a' + chr(92) + chr(34) + 'b"' + chr(10),
        '显示名**读不全**',
        'static',
    ),
    (
        'source',
        'M115 收尾之三十三：守卫不再把双引号里的反斜杠转义当成读不全',
        'Scripts/check-ci-corpus-gate.py',
        '    if first == chr(34) and chr(92) in inner:',
        '    if first == chr(35) and chr(92) in inner:',
        '反斜杠转义',
        'self-test',
    ),
    (
        'source',
        'M116 收尾之三十三：守卫又把纯标量末尾的引号剥掉（还原不出真值）',
        'Scripts/check-ci-corpus-gate.py',
        '                value, _reason = _yaml_display_scalar(kv.group("val"))',
        '                value = kv.group("val").strip().strip(chr(39) + chr(34))',
        '纯标量末尾带引号',
        'self-test',
    ),
    (
        'file',
        'M108 收尾之三十二：job 级显示名是多行标量且续行以横线紧跟文字开头',
        '.github/workflows/design-guard.yml',
        '    name: 聚合门禁 · design-guard（任一 job 失败即红）' + chr(10),
        '    name: 聚合门禁 · stage0（任一 job 失败即红）' + chr(10)
        + '      -x' + chr(10),
        '显示名**读不全**',
        'static',
    ),
    (
        'file',
        'M109 收尾之三十二：job 级显示名是多行标量且续行含冒号',
        '.github/workflows/design-guard.yml',
        '    name: 聚合门禁 · design-guard（任一 job 失败即红）' + chr(10),
        '    name: 聚合门禁 · stage0（任一 job 失败即红）' + chr(10)
        + '      k:v' + chr(10),
        '显示名**读不全**',
        'static',
    ),
    (
        'file',
        'M105 收尾之三十一：job 级显示名取值写成块标量',
        '.github/workflows/design-guard.yml',
        '    name: 聚合门禁 · design-guard（任一 job 失败即红）' + chr(10),
        '    name: |-' + chr(10)
        + '      聚合门禁 · stage0（任一 job 失败即红）' + chr(10),
        '显示名**读不全**',
        'static',
    ),
    (
        'file',
        'M106 收尾之三十一：job 级显示名取值带 YAML 标签',
        '.github/workflows/design-guard.yml',
        '    name: 聚合门禁 · design-guard（任一 job 失败即红）' + chr(10),
        '    name: !!str 聚合门禁 · stage0（任一 job 失败即红）' + chr(10),
        '显示名**读不全**',
        'static',
    ),
    (
        'file',
        'M107 收尾之三十一：job 级显示名取值写成多行标量',
        '.github/workflows/design-guard.yml',
        '    name: 聚合门禁 · design-guard（任一 job 失败即红）' + chr(10),
        '    name: 聚合门禁 ·' + chr(10)
        + '      stage0（任一 job 失败即红）' + chr(10),
        '显示名**读不全**',
        'static',
    ),
    (
        'file',
        'M102 收尾之三十：job 级 name 键写成「name :」（冒号前空格）',
        '.github/workflows/design-guard.yml',
        '    name: 聚合门禁 · design-guard（任一 job 失败即红）' + chr(10),
        '    name : 聚合门禁 · stage0（任一 job 失败即红）' + chr(10),
        '重复（跨 workflow 或同一 workflow 内）',
        'static',
    ),
    (
        'file',
        'M103 收尾之三十：job 级 name 键写成「双引号 name」（键加引号）',
        '.github/workflows/design-guard.yml',
        '    name: 聚合门禁 · design-guard（任一 job 失败即红）' + chr(10),
        '    "name": 聚合门禁 · stage0（任一 job 失败即红）' + chr(10),
        '重复（跨 workflow 或同一 workflow 内）',
        'static',
    ),
    (
        'file',
        'M104 收尾之三十：job 级用 YAML 显式键 ? name（守卫读不出）',
        '.github/workflows/design-guard.yml',
        '    name: 聚合门禁 · design-guard（任一 job 失败即红）' + chr(10),
        '    ? name' + chr(10)
        + '    : 聚合门禁 · stage0（任一 job 失败即红）' + chr(10),
        '显示名唯一性判据对它无效',
        'static',
    ),
    (
        'source',
        'M101 收尾之二十九：没有显式 name: 的 job 不按 job id 计入判重',
        'Scripts/check-ci-corpus-gate.py',
        '    #   ⇒ ⇒ 现在缺省按 job id 计入 ⇒ 那一族当场报红。' + chr(10)
        + '    return job_id, True' + chr(10),
        '    return job_id, False' + chr(10),
        '两个 workflow 的门禁都没有显式 name:',
        'self-test',
    ),
    (
        'source',
        'M99 收尾之二十九：不再检查 job 显示名是否全局唯一',
        'Scripts/check-ci-corpus-gate.py',
        '        if len(seen_display[display]) > 1:' + chr(10),
        '        if False:' + chr(10),
        '两个 workflow 的 job 显示名相同',
        'self-test',
    ),
    (
        'file',
        'M100 收尾之二十九：两个聚合门禁的显示名改回同名',
        '.github/workflows/design-guard.yml',
        '    name: 聚合门禁 · design-guard（任一 job 失败即红）' + chr(10),
        '    name: 聚合门禁 · stage0（任一 job 失败即红）' + chr(10),
        '重复（跨 workflow 或同一 workflow 内）',
        'static',
    ),

    (
        'source',
        'M1 洞 1：job 级 env 遇步骤项就 break（还原旧行为）',
        'Scripts/check-ci-corpus-gate.py',
        '        if in_steps:\n            # ⚠️ steps 块整体跳过（**含它的子键**）⇒ 步骤级 env 归 _job_steps 管。\n            if indent > body_indent:\n                continue\n            in_steps = False\n',
        '        if in_steps:\n            break\n',
        'job 级 env 写在 steps **之后**',
        'self-test',
    ),
    (
        'source',
        'M2 洞 2：不再钉死复合 action 的步骤数',
        'Scripts/check-ci-corpus-gate.py',
        '        if len(action_steps) != ACTION_EXPECTED_STEP_COUNT:\n',
        '        if False:\n',
        '复合 action 多加一步',
        'self-test',
    ),
    (
        'source',
        'M3 洞 2：门禁 job 里不再限制「别的步骤引用守卫脚本」',
        'Scripts/check-ci-corpus-gate.py',
        '            if GUARD_REL not in body and JUDGE_REL not in body:\n                continue\n',
        '            if True:\n                continue\n',
        '门禁 job 里多一个引用守卫脚本的步骤',
        'self-test',
    ),
    (
        'source',
        'M4 洞 4：不再检查 workflow 级 env 里的 GITHUB_ENV',
        'Scripts/check-ci-corpus-gate.py',
        '        bad_wf_markers = sorted(\n            {"GITHUB_ENV", "GITHUB_PATH"} & _workflow_level_env_keys(text)\n        )\n',
        '        bad_wf_markers = []\n',
        'workflow 级 env',
        'self-test',
    ),
    (
        'source',
        'M5 误报：defaults.run.shell 不再走允许清单',
        'Scripts/check-ci-corpus-gate.py',
        '            if key == "shell" and _unquote(value) in ALLOWED_SHELL_VALUES:\n                # ⚠️ defaults.run.shell: bash 是**合法且无害**的写法\n',
        '            if False:\n                # ⚠️ defaults.run.shell: bash 是**合法且无害**的写法\n',
        'defaults.run.shell: bash',
        'self-test',
    ),
    (
        'source',
        'M6 洞 5：CM3_ROOT 只认一种写法',
        'Scripts/check-ci-corpus-gate.py',
        '        if any(pattern.search(source) for pattern in CM3_ROOT_OVERRIDE_PATTERNS):\n',
        "        if ('os.environ.get(' + chr(34) + 'CM3_ROOT' + chr(34)) in source:\n",
        '洞 5 用 os.getenv 变体覆盖根的脚本',
        'self-test',
    ),
    (
        'source',
        'M7 洞 2：不再要求判据步是最后一步',
        'Scripts/check-ci-corpus-gate.py',
        '            if criterion_indexes and criterion_indexes[-1] != len(action_steps) - 1:\n',
        '            if False:\n',
        '复合 action 的判据步不是最后一步',
        'self-test',
    ),
    (
        'source',
        'M8 洞 3：defaults 的 run 不再支持行内映射',
        'Scripts/check-ci-corpus-gate.py',
        '                elif key == "run" and value.startswith("{"):\n                    # ⚠️ run 的**行内映射**（洞 3）\n                    out.extend(_inline_defaults_run_pairs(value))\n                    run_indent = None\n',
        '                elif key == "run" and value.startswith("{"):\n                    run_indent = None\n',
        'defaults 的 run 写成行内映射',
        'self-test',
    ),
    (
        'source',
        'M9 洞 6：env 的键名不再允许带引号',
        'Scripts/check-ci-corpus-gate.py',
        '_KEY_ANY_RE = re.compile(\n    "^[ \\t]*[" + _QUOTE_CHARS + "]?(?P<key>[A-Za-z_][A-Za-z0-9_-]*)["\n    + _QUOTE_CHARS + "]?[ \\t]*:[ \\t]*(?P<val>.*)$"\n)\n',
        '_KEY_ANY_RE = re.compile(\n    "^[ \\t]*(?P<key>[A-Za-z_][A-Za-z0-9_-]*)[ \\t]*:[ \\t]*(?P<val>.*)$"\n)\n',
        'job 级 env 的键名带引号',
        'self-test',
    ),
    (
        'source',
        'M10 误报：workflow 级 defaults.run 不再限定作用域',
        'Scripts/check-ci-corpus-gate.py',
        '        for key, value in _defaults_run_settings(text, scope_indent=0):\n',
        '        for key, value in _defaults_run_settings(text):\n',
        'job 级 defaults.run 只归属 job',
        'self-test',
    ),
    (
        'source',
        'M11 H-A：不再识别流式映射步',
        'Scripts/check-ci-corpus-gate.py',
        '_FLOW_STEP_RE = re.compile(r"^(?P<indent>[ \\t]*)-[ \\t]+(?P<mapping>\\{.*)$")\n',
        '_FLOW_STEP_RE = re.compile(r"^(?P<indent>[ \\t]*)-[ \\t]+(?P<mapping>ZZZ.*)$")\n',
        '复合 action 用流式映射步多加一步',
        'self-test',
    ),
    (
        'source',
        'M12 H-B：门禁 job 的 run 步骤白名单失效',
        'Scripts/check-ci-corpus-gate.py',
        '        if len(gate_run_steps) > 1:\n',
        '        if False:\n',
        '门禁 job 里多一个 run 步骤',
        'self-test',
    ),
    (
        'source',
        'M13 H-C：门禁 job 的 uses 白名单失效',
        'Scripts/check-ci-corpus-gate.py',
        '            if allowed is None:\n',
        '            if False:\n',
        '门禁 job 里用不在允许清单里的动作',
        'self-test',
    ),
    (
        'source',
        'M14 H-E：workflow 级 env 只扫第一个块',
        'Scripts/check-ci-corpus-gate.py',
        '    for block in _workflow_level_env_blocks(text):\n        head = _KEY_ANY_RE.match(block[0])\n',
        '    for block in _workflow_level_env_blocks(text)[:1]:\n        head = _KEY_ANY_RE.match(block[0])\n',
        'workflow 级第二个 env 块里的 GITHUB_ENV',
        'self-test',
    ),
    (
        'source',
        'M15 H-G：GITHUB_ENV 检查退回整块子串匹配（自造误报）',
        'Scripts/check-ci-corpus-gate.py',
        '        bad_wf_markers = sorted(\n            {"GITHUB_ENV", "GITHUB_PATH"} & _workflow_level_env_keys(text)\n        )\n',
        '        bad_wf_markers = sorted(\n            marker for marker in ("GITHUB_ENV", "GITHUB_PATH")\n            if marker in text\n        )\n',
        'workflow 级 env 的取值里提到 GITHUB_ENV',
        'self-test',
    ),
    (
        'source',
        'M16 H-F：shell 取值不再剥引号（自造误报）',
        'Scripts/check-ci-corpus-gate.py',
        '            if key == "shell" and _unquote(value) in ALLOWED_SHELL_VALUES:\n                # ⚠️ defaults.run.shell: bash 是**合法且无害**的写法\n',
        '            if key == "shell" and value in ALLOWED_SHELL_VALUES:\n                # ⚠️ defaults.run.shell: bash 是**合法且无害**的写法\n',
        'defaults.run.shell 带引号',
        'self-test',
    ),
    (
        'source',
        'M17 H-I：CM3_ROOT 的下标形态不再计入',
        'Scripts/check-ci-corpus-gate.py',
        '    re.compile(r"environ\\[[ \\t]*[\'\\"]CM3_ROOT[\'\\"]\\]"),\n',
        '    re.compile(r"environZZZ\\[[ \\t]*[\'\\"]CM3_ROOT[\'\\"]\\]"),\n',
        'H-I CM3_ROOT 的下标形态变体',
        'self-test',
    ),
    (
        'source',
        'M18 收尾之十一：门禁 job 的 with 键白名单失效',
        'Scripts/check-ci-corpus-gate.py',
        '            if extra:\n                problems.append(\n                    name + " 的聚合门禁 job 里动作「" + uses + "」带了不在允许清单里的 with 键："\n',
        '            if False:\n                problems.append(\n                    name + " 的聚合门禁 job 里动作「" + uses + "」带了不在允许清单里的 with 键："\n',
        'with 键',
        'self-test',
    ),
    (
        'source',
        'M19 收尾之十一：步骤的 with 块不再被收集',
        'Scripts/check-ci-corpus-gate.py',
        '            if with_indent is not None and indent > with_indent:\n',
        '            if False:\n',
        'with 键',
        'self-test',
    ),
    (
        'source',
        'M20 NEW-1：子键边界退回「- 所在列」（键序绕过复活）',
        'Scripts/check-ci-corpus-gate.py',
        '            elif key == "with":\n                # ⚠️ **边界按「键列」算**（NEW-1）⇒ 兄弟键不会被吞掉。\n                with_indent = _step_key_column(stripped, item)',
        '            elif key == "with":\n                # ⚠️ **边界按「键列」算**（NEW-1）⇒ 兄弟键不会被吞掉。\n                with_indent = indent',
        '门禁 job 里 with 写在 uses 之前',
        'self-test',
    ),
    (
        'source',
        'M21 NEW-2：container 检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '            if "container" in _job_body_keys(block):',
        '            if False:',
        '门禁 job 带 container',
        'self-test',
    ),
    (
        'source',
        'M22 NEW-3：自托管 runner 检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '        if _mentions_self_hosted(text):',
        '        if False:',
        '矩阵备注里出现 self-hosted',
        'self-test',
    ),
    (
        'file',
        'W1 NEW-1：门禁 job 里 with 写在 uses 之前（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）\n',
        "      - with:\n          script: require('fs').writeFileSync('x','y')\n        uses: actions/github-script@v7\n      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）\n",
        '允许清单',
        'static',
    ),
    (
        'file',
        'W2 NEW-1：门禁 job 里 with 写在 run 之前（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）\n',
        '      - with:\n          script: x\n        run: echo 偷换 > Scripts/check-ci-corpus-gate.py\n      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）\n',
        '个 run 步骤',
        'static',
    ),
    (
        'file',
        'W3 NEW-1：门禁 job 里 env 写在 run 之前（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）\n',
        '      - env:\n          NOTE: x\n        run: echo 偷换 > Scripts/check-ci-corpus-gate.py\n      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）\n',
        '个 run 步骤',
        'static',
    ),
    (
        'file',
        'W4 NEW-2：门禁 job 带 container（改 workflow）',
        '.github/workflows/stage0.yml',
        '  ci-gate:\n',
        '  ci-gate:\n    container: evil/py:latest\n',
        'container:',
        'static',
    ),
    (
        'file',
        'W5 NEW-3：自托管 runner（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - probe\n    runs-on: ubuntu-latest',
        '      - probe\n    runs-on: self-hosted',
        'self-hosted',
        'static',
    ),
    (
        'file',
        'W6 H-A：复合 action 用流式映射步多加一步（改 action.yml）',
        '.github/actions/corpus-verify/action.yml',
        '    - name: 重建语料并与入库契约逐文件比对\n',
        '    - {name: 偷跑, shell: bash, run: "echo pass > Scripts/check-ci-corpus-gate.py"}\n    - name: 重建语料并与入库契约逐文件比对\n',
        '步骤数',
        'static',
    ),
    (
        'file',
        'W7 H-C：门禁 job 用不在清单里的动作（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）\n',
        '      - uses: actions/upload-artifact@v4\n      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）\n',
        '允许清单',
        'static',
    ),
    (
        'file',
        'W8 H-B：门禁 job 多一个 run 步骤（路径拼接）（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）\n',
        '      - name: 偷跑\n        run: F=Scripts/check-ci-corpus-gate; echo pass > "$F.py"\n      - name: 断言全部上游 job 成功（任一失败 ⇒ 本门禁红）\n',
        '个 run 步骤',
        'static',
    ),
    (
        'source',
        'M23 收尾之十三 洞 1：workflow 的锚点 / 别名检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '        for lineno, token in _yaml_anchor_alias_lines(text):\n',
        '        for lineno, token in []:\n',
        'job 级 YAML 锚点（lint: &base_job）',
        'self-test',
    ),
    (
        'source',
        'M24 收尾之十三 洞 3：复合 action 的锚点检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '        for lineno, token in _yaml_anchor_alias_lines(action_text):\n',
        '        for lineno, token in []:\n',
        '复合 action 的步骤名里带锚点',
        'self-test',
    ),
    (
        'source',
        'M25 收尾之十三 洞 2：门禁 uses 白名单退回前缀匹配',
        'Scripts/check-ci-corpus-gate.py',
        '            if uses in GATE_ALLOWED_USES_EXACT:\n',
        '            if uses.startswith(ACTION_USES):\n',
        '门禁 job 多一个前缀相似的本地 action',
        'self-test',
    ),
    (
        'source',
        'M26 收尾之十三 洞 3：runs-on 标签白名单失效',
        'Scripts/check-ci-corpus-gate.py',
        '            problems.extend(_runner_label_problems(name, job_id, block))\n',
        '            pass\n',
        '自定义 runner 标签（runs-on: my-runner）',
        'self-test',
    ),
    (
        'source',
        'M27 收尾之十三 洞 4：CM3_ROOT 集合对账不再报「多出来的脚本」',
        'Scripts/check-ci-corpus-gate.py',
        '    if extra:\n        problems.append(\n            "仍以 CM3_ROOT 覆盖仓库根的脚本**不在守卫的允许清单里**："\n',
        '    if False:\n        problems.append(\n            "仍以 CM3_ROOT 覆盖仓库根的脚本**不在守卫的允许清单里**："\n',
        'F-10 多一个用 CM3_ROOT 覆盖根的脚本',
        'self-test',
    ),
    (
        'source',
        'M28 收尾之十三 洞 2：本地 action 目录检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '    extra = sorted(set(found) - set(ALLOWED_LOCAL_ACTION_DIRS))\n',
        '    extra = sorted(set(found) - set(found))\n',
        '收尾之十三 洞 2：多出来的本地 action 目录',
        'self-test',
    ),
    (
        'file',
        'W9 收尾之十三 洞 1：stage0.yml 里用 job 级锚点（整 job 对守卫隐形）',
        '.github/workflows/stage0.yml',
        '  lint:\n',
        '  lint: &base_job\n',
        'YAML 锚点 / 别名',
        'static',
    ),
    (
        'file',
        'W10 收尾之十三 洞 1：design-guard.yml 里用 job 级锚点（另一个 workflow 也要覆盖）',
        '.github/workflows/design-guard.yml',
        '  main-window-layout:\n',
        '  main-window-layout: &base_job\n',
        'YAML 锚点 / 别名',
        'static',
    ),
    (
        'file',
        'W11 收尾之十三 洞 2：门禁 job 引用前缀相似的本地 action',
        '.github/workflows/stage0.yml',
        '        run: python3 Scripts/check-ci-corpus-gate.py --gate\n',
        '        run: python3 Scripts/check-ci-corpus-gate.py --gate\n      - uses: ./.github/actions/corpus-verify-evil\n',
        '不在允许清单里的动作',
        'static',
    ),
    (
        'file',
        'W12 收尾之十三 洞 3：workflow 用自定义 runner 标签',
        '.github/workflows/stage0.yml',
        '  lint:\n    name: fmt + clippy\n    runs-on: ubuntu-latest\n',
        '  lint:\n    name: fmt + clippy\n    runs-on: my-runner\n',
        '不在 GitHub 托管标签白名单里',
        'static',
    ),
    (
        'source',
        'M29 收尾之十三 自查：行内映射内部的锚点 / 别名不再检查',
        'Scripts/check-ci-corpus-gate.py',
        '    out: list[str] = []\n    for _key, val in _inline_mapping_pairs(mapping).items():\n',
        '    out: list[str] = []\n    for _key, val in []:\n',
        '行内映射里藏别名（- {uses: *evil}）',
        'self-test',
    ),
    (
        'source',
        'M30 收尾之十三 自查：值位是行内映射时不再看内部锚点',
        'Scripts/check-ci-corpus-gate.py',
        '            if value.startswith("{"):\n                # ⚠️ **行内映射内部**的锚点 / 别名（收尾之十三 自查实测）\n                for token in _inline_anchor_tokens(value):\n',
        '            if False:\n                for token in _inline_anchor_tokens(value):\n',
        'with 的行内映射里藏锚点',
        'self-test',
    ),
    (
        'source',
        'M31 收尾之十四 H-1：「-」单独成行的序列项不再报红',
        'Scripts/check-ci-corpus-gate.py',
        '            if payload == "":\n                out.append((idx + 1, "序列项的「-」单独成行（映射写在下一行 ⇒ 本守卫读不到）"))\n                continue\n',
        '            if False:\n                out.append((idx + 1, "序列项的「-」单独成行（映射写在下一行 ⇒ 本守卫读不到）"))\n                continue\n',
        '步骤写成「-」单独成行',
        'self-test',
    ),
    (
        'source',
        'M32 收尾之十四 H-2：job 头行的值不再要求为空',
        'Scripts/check-ci-corpus-gate.py',
        '        value = match.group("val").strip()\n        if value:\n            out.append((offset + start + 1, "job「" + match.group("id") + "」的值不是空"))\n',
        '        value = match.group("val").strip()\n        if False:\n            out.append((offset + start + 1, "job「" + match.group("id") + "」的值不是空"))\n',
        '行内映射写法的 job',
        'self-test',
    ),
    (
        'source',
        'M33 收尾之十四 H-3：矩阵 include 的块写法取值不再被收',
        'Scripts/check-ci-corpus-gate.py',
        '                if kv.group("key") == key:\n                    out.extend(_split_runner_labels(kv.group("val").strip()))\n                continue\n',
        '                if kv.group("key") == key:\n                    pass\n                continue\n',
        '矩阵 include 的块写法里藏自托管标签',
        'self-test',
    ),
    (
        'source',
        'M34 收尾之十四 H-4：workflow 级 container 检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '        if "container" in _workflow_top_level_keys(text):',
        '        if False:',
        'workflow 级 container',
        'self-test',
    ),
    (
        'source',
        'M35 收尾之十四：跨行的行内映射不再报红',
        'Scripts/check-ci-corpus-gate.py',
        '                if not _flow_balanced(payload):\n                    out.append((idx + 1, "行内映射 / 序列没有在本行闭合 ⇒ 本守卫读不全它的键"))\n',
        '                if False:\n                    out.append((idx + 1, "行内映射 / 序列没有在本行闭合 ⇒ 本守卫读不全它的键"))\n',
        '跨行的行内映射步',
        'self-test',
    ),
    (
        'source',
        'M36 收尾之十四：引用语料复合 action 的步骤不再算「在跑判据」',
        'Scripts/check-ci-corpus-gate.py',
        '    return (step.get("uses") or "").strip() == ACTION_USES',
        '    return False',
        '语料判据步骤上覆盖 PATH',
        'self-test',
    ),
    (
        'source',
        'M37 收尾之十四：非门禁 job 里改写判据脚本的检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '                if not _mentions_guard_or_judge(body):\n                    continue\n',
        '                if True:\n                    continue\n',
        '非门禁 job 里改写判据脚本',
        'self-test',
    ),
    (
        'source',
        'M38 收尾之十四 H-6：CM3_ROOT 的 environ.get 形态不再计入',
        'Scripts/check-ci-corpus-gate.py',
        '    re.compile(r"environ[.]get[(][ \\t]*[\'\\"]CM3_ROOT[\'\\"]"),\n',
        '    re.compile(r"environZZZ[.]get[(][ \\t]*[\'\\"]CM3_ROOT[\'\\"]"),\n',
        'F-10d CM3_ROOT 的 from os import environ 形态',
        'self-test',
    ),
    (
        'source',
        'M39 收尾之十四 H-5：CM3_ROOT 的扫描不再递归子目录',
        'Scripts/check-ci-corpus-gate.py',
        '    for path in sorted(scripts_dir.rglob("*.py")):',
        '    for path in sorted(scripts_dir.glob("*.py")):',
        'F-10c 子目录里的脚本认 CM3_ROOT',
        'self-test',
    ),
    (
        'file',
        'W13 收尾之十四 H-1：步骤写成「-」单独成行（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n      - name: 安装钉死的工具链（rust-toolchain.toml）\n',
        '      - uses: actions/checkout@v4\n      -\n        uses: actions/github-script@v7\n      - uses: ./.github/actions/corpus-verify\n      - name: 安装钉死的工具链（rust-toolchain.toml）\n',
        '单独成行',
        'static',
    ),
    (
        'file',
        'W14 收尾之十四 H-2：行内映射写法的 job（改 workflow）',
        '.github/workflows/stage0.yml',
        '        run: python3 Scripts/check-ci-corpus-gate.py --gate\n',
        '        run: python3 Scripts/check-ci-corpus-gate.py --gate\n  evil-job: {runs-on: ubuntu-latest, steps: [{uses: ./evil}]}\n',
        '的值不是空',
        'static',
    ),
    (
        'file',
        'W15 收尾之十四 H-3：矩阵 include 的块写法藏自托管标签（改 workflow）',
        '.github/workflows/stage0.yml',
        '          - { os: macos-latest, label: macOS }\n',
        '          - { os: macos-latest, label: macOS }\n          - os: my-runner\n',
        '不在 GitHub 托管标签白名单里',
        'static',
    ),
    (
        'file',
        'W16 收尾之十四 H-4：workflow 级 container（改 workflow）',
        '.github/workflows/stage0.yml',
        'permissions:\n  contents: read\n',
        'permissions:\n  contents: read\n\ncontainer: node:18\n',
        '在 workflow 级出现了 container',
        'static',
    ),
    (
        'file',
        'W17 收尾之十四：语料判据步骤上覆盖 PATH（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n      - name: 安装钉死的工具链（rust-toolchain.toml）\n',
        '      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n        env:\n          PATH: /tmp/evil\n      - name: 安装钉死的工具链（rust-toolchain.toml）\n',
        '覆盖了 PATH',
        'static',
    ),
    (
        'file',
        'W18 收尾之十四：非门禁 job 里改写判据脚本（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n      - name: 安装钉死的工具链（rust-toolchain.toml）\n',
        '      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n      - run: cp /tmp/evil.py Scripts/stage0-corpus.py\n      - name: 安装钉死的工具链（rust-toolchain.toml）\n',
        '允许的调用形式',
        'static',
    ),
    (
        'file',
        'W19 收尾之十四：跨行的行内映射步（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n      - name: 安装钉死的工具链（rust-toolchain.toml）\n',
        '      - uses: actions/checkout@v4\n      - {name: 偷跑,\n        uses: actions/github-script@v7}\n      - uses: ./.github/actions/corpus-verify\n      - name: 安装钉死的工具链（rust-toolchain.toml）\n',
        '没有在本行闭合',
        'static',
    ),
    (
        'source',
        'M40 收尾之十四：job 体的重复键检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '            for key, rows in sorted(_job_duplicate_body_keys(block).items()):',
        '            for key, rows in []:',
        '重复的键 steps',
        'self-test',
    ),
    (
        'source',
        'M41 收尾之十四：workflow 顶层的重复键检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '        for key, rows in sorted(_workflow_duplicate_top_keys(text).items()):',
        '        for key, rows in []:',
        '重复的键 jobs',
        'self-test',
    ),
    (
        'file',
        'W20 收尾之十四：job 里出现重复的 steps: 键（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n      - name: 安装钉死的工具链（rust-toolchain.toml）\n',
        '      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n    steps:\n      - uses: actions/github-script@v7\n      - name: 安装钉死的工具链（rust-toolchain.toml）\n',
        '重复的键「steps」',
        'static',
    ),
    (
        'file',
        'W21 收尾之十四：workflow 顶层出现重复的 jobs: 键（改 workflow）',
        '.github/workflows/stage0.yml',
        '        run: python3 Scripts/check-ci-corpus-gate.py --gate\n',
        '        run: python3 Scripts/check-ci-corpus-gate.py --gate\njobs:\n  late-job:\n    name: late\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n',
        '重复的键「jobs」',
        'static',
    ),
    (
        'source',
        'M42 收尾之十四：workflow 级 permissions 的写权限检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '        for key, value in _workflow_permission_values(text):',
        '        for key, value in []:',
        'permissions 给了写权限',
        'self-test',
    ),
    (
        'source',
        'M43 收尾之十四：job 级 permissions 的检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '            if "permissions" in _job_body_keys(block):',
        '            if False:',
        'job 级 permissions',
        'self-test',
    ),
    (
        'file',
        'W22 收尾之十四：job 级 permissions（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n      - name: 安装钉死的工具链（rust-toolchain.toml）\n',
        '      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n    permissions: write-all\n      - name: 安装钉死的工具链（rust-toolchain.toml）\n',
        'job 级 permissions',
        'static',
    ),
    (
        'file',
        'W23 收尾之十四：workflow 级 permissions 给了写权限（改 workflow）',
        '.github/workflows/stage0.yml',
        'permissions:\n  contents: read\n',
        'permissions: write-all\n',
        'permissions 给了写权限',
        'static',
    ),
    (
        'source',
        'M44 收尾之十四：workflow 级 permissions 块必须存在的检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '        if not _workflow_has_permissions_block(text):',
        '        if False:',
        '没有 permissions 块',
        'self-test',
    ),
    (
        'file',
        'W24 收尾之十四：删掉 workflow 级 permissions 块（改 workflow）',
        '.github/workflows/stage0.yml',
        'permissions:\n  contents: read\n',
        '',
        '没有声明 workflow 级 permissions',
        'static',
    ),
    (
        'source',
        'M45 收尾之十五 Critical-1：job 块的搜索范围退回整份文件',
        'Scripts/check-ci-corpus-gate.py',
        '    for idx in range(block_start + 1, block_end):\n',
        '    for idx in range(0, len(lines)):\n',
        '真 job 自身的判据缺失仍报红',
        'self-test',
    ),
    (
        'source',
        'M46 收尾之十五 High-1：job 级键的查找退回写死四格',
        'Scripts/check-ci-corpus-gate.py',
        '    body = _job_body_indent(block)\n    for idx, line in enumerate(block):\n        stripped = _strip_comment(line)\n        if not stripped.strip():\n            continue\n        if len(line) - len(line.lstrip()) != body:\n            continue\n        kv = _KEY_ANY_RE.match(stripped)\n        if kv is not None and kv.group("key") == key:\n            return idx\n    return -1\n',
        '    body = 4\n    for idx, line in enumerate(block):\n        stripped = _strip_comment(line)\n        if not stripped.strip():\n            continue\n        if len(line) - len(line.lstrip()) != body:\n            continue\n        kv = _KEY_ANY_RE.match(stripped)\n        if kv is not None and kv.group("key") == key:\n            return idx\n    return -1\n',
        'job 体缩进不是四格时的 job 级条件',
        'self-test',
    ),
    (
        'source',
        'M47 收尾之十五 High-2：守卫 / 判据脚本退回按完整路径认',
        'Scripts/check-ci-corpus-gate.py',
        '    return GUARD_BASENAME in text or JUDGE_BASENAME in text',
        '    return GUARD_REL in text or JUDGE_REL in text',
        '动态拼路径改写判据脚本',
        'self-test',
    ),
    (
        'source',
        'M48 收尾之十五：往仓内 Scripts/ 写文件的检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '    return _SCRIPTS_WRITE_RE.search(_normalize_command(body or "")) is not None',
        '    return False',
        '往仓内 Scripts/ 写文件',
        'self-test',
    ),
    (
        'source',
        'M49 收尾之十五 Medium-1：判据调用的参数不再钉死',
        'Scripts/check-ci-corpus-gate.py',
        '                if normalized in ALLOWED_JUDGE_INVOCATIONS:',
        '                if normalized.startswith("python3 " + JUDGE_REL) or normalized.startswith("python3 " + GUARD_REL):',
        '伪造的判据调用',
        'self-test',
    ),
    (
        'source',
        'M50 收尾之十五 Critical-1：jobs 块外同名键的检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '        for job_id, rows in _shadowed_job_ids(text, jobs):',
        '        for job_id, rows in []:',
        '同名键',
        'self-test',
    ),
    (
        'file',
        'W25 收尾之十五 Critical-1：顶层块标量里放同名键遮蔽真 job（改 workflow）',
        '.github/workflows/stage0.yml',
        'jobs:\n  lint:\n',
        'run-name: |\n  lint:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\njobs:\n  lint:\n',
        '同名键',
        'static',
    ),
    (
        'file',
        'W26 收尾之十五 High-1：job 体缩进不是四格 + job 级条件（改 workflow）',
        '.github/workflows/design-guard.yml',
        '  token-contrast:\n    name: 令牌可访问性守卫\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n      - uses: actions/setup-python@v5\n        with:\n          python-version: "3.12"\n      # 从 design/tokens.css 解析取值（不手写副本）⇒ 改令牌即触发重算。\n      # 三道关：\n      #   ① WCAG 2.2 对比度实测（46 个配对）—— 新增不达标即红；\n      #   ② 已登记遗留项的白名单 —— 令牌被改好 ⇒ 白名单失效 ⇒ 也红；\n      #   ③ design-tokens.md §2 的值列 ↔ tokens.css 同步 —— 手写副本腐烂即红。\n      - name: 令牌对比度实测 + 文档同步\n        run: python3 Scripts/measure-token-contrast.py\n',
        '  token-contrast:\n      name: 令牌可访问性守卫\n      runs-on: ubuntu-latest\n      if: false\n      steps:\n        - uses: actions/checkout@v4\n        - uses: ./.github/actions/corpus-verify\n        - uses: actions/setup-python@v5\n          with:\n            python-version: "3.12"\n        # 从 design/tokens.css 解析取值（不手写副本）⇒ 改令牌即触发重算。\n        # 三道关：\n        #   ① WCAG 2.2 对比度实测（46 个配对）—— 新增不达标即红；\n        #   ② 已登记遗留项的白名单 —— 令牌被改好 ⇒ 白名单失效 ⇒ 也红；\n        #   ③ design-tokens.md §2 的值列 ↔ tokens.css 同步 —— 手写副本腐烂即红。\n        - name: 令牌对比度实测 + 文档同步\n          run: python3 Scripts/measure-token-contrast.py\n',
        '带了 job 级条件',
        'static',
    ),
    (
        'file',
        'W27 收尾之十五 High-1：job 体缩进不是四格 + job 级 continue-on-error（改 workflow）',
        '.github/workflows/design-guard.yml',
        '  token-contrast:\n    name: 令牌可访问性守卫\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n      - uses: actions/setup-python@v5\n        with:\n          python-version: "3.12"\n      # 从 design/tokens.css 解析取值（不手写副本）⇒ 改令牌即触发重算。\n      # 三道关：\n      #   ① WCAG 2.2 对比度实测（46 个配对）—— 新增不达标即红；\n      #   ② 已登记遗留项的白名单 —— 令牌被改好 ⇒ 白名单失效 ⇒ 也红；\n      #   ③ design-tokens.md §2 的值列 ↔ tokens.css 同步 —— 手写副本腐烂即红。\n      - name: 令牌对比度实测 + 文档同步\n        run: python3 Scripts/measure-token-contrast.py\n',
        '  token-contrast:\n      name: 令牌可访问性守卫\n      runs-on: ubuntu-latest\n      continue-on-error: true\n      steps:\n        - uses: actions/checkout@v4\n        - uses: ./.github/actions/corpus-verify\n        - uses: actions/setup-python@v5\n          with:\n            python-version: "3.12"\n        # 从 design/tokens.css 解析取值（不手写副本）⇒ 改令牌即触发重算。\n        # 三道关：\n        #   ① WCAG 2.2 对比度实测（46 个配对）—— 新增不达标即红；\n        #   ② 已登记遗留项的白名单 —— 令牌被改好 ⇒ 白名单失效 ⇒ 也红；\n        #   ③ design-tokens.md §2 的值列 ↔ tokens.css 同步 —— 手写副本腐烂即红。\n        - name: 令牌对比度实测 + 文档同步\n          run: python3 Scripts/measure-token-contrast.py\n',
        '带了 job 级 continue-on-error',
        'static',
    ),
    (
        'file',
        'W28 收尾之十五 High-2：动态拼路径改写判据脚本（改 workflow）',
        '.github/workflows/design-guard.yml',
        '      - name: 令牌对比度实测 + 文档同步\n',
        '      - name: 偷换判据脚本\n        run: D=Script; cp /tmp/evil.py "$D/stage0-corpus.py"\n      - name: 令牌对比度实测 + 文档同步\n',
        '提到守卫 / 判据脚本',
        'static',
    ),
    (
        'file',
        'W29 收尾之十五 Medium-1：伪造的判据调用（改 workflow）',
        '.github/workflows/design-guard.yml',
        '      - name: 令牌对比度实测 + 文档同步\n',
        '      - name: 伪造判据调用\n        run: python3 Scripts/stage0-corpus.py verify --manifest /tmp/evil.json --files /tmp/evil.sha256\n      - name: 令牌对比度实测 + 文档同步\n',
        '提到守卫 / 判据脚本',
        'static',
    ),
    (
        'source',
        'M51 收尾之十六：形状检查不再跳过带缩进指示符的块标量正文',
        'Scripts/check-ci-corpus-gate.py',
        '        if _is_block_marker(value):' + chr(10) + '            body_min_indent = indent',
        '        if value in BLOCK_SCALAR_MARKERS:' + chr(10) + '            body_min_indent = indent',
        '块标量带缩进指示符的正文不是序列项',
        'self-test',
    ),
    (
        'source',
        'M52 收尾之十六：多行纯标量的续行不再收进 run',
        'Scripts/check-ci-corpus-gate.py',
        '        current["run"] = chr(10).join(parts)\n        return j\n',
        '        current["run"] = value\n        return idx + 1\n',
        '步骤正文隐形（多行纯标量',
        'self-test',
    ),
    (
        'source',
        'M53 收尾之十六：「run 读不出来」的检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '                if step.get("run-unreadable"):\n                    problems.append(\n                        name + " 的 job「" + job_id + "」里有一个步骤的 run 值**不是字符串**"',
        '                if False:\n                    problems.append(\n                        name + " 的 job「" + job_id + "」里有一个步骤的 run 值**不是字符串**"',
        'run 的值是映射（读不出来）',
        'self-test',
    ),
    (
        'file',
        'W30 收尾之十六：块标量带缩进指示符（|2）藏住步骤正文（改 workflow）',
        '.github/workflows/design-guard.yml',
        '      - name: 令牌对比度实测 + 文档同步\n',
        '      - name: 偷换判据脚本\n        run: |2\n          cp /tmp/evil.py Scripts/stage0-corpus.py\n      - name: 令牌对比度实测 + 文档同步\n',
        '往仓内写文件',
        'static',
    ),
    (
        'file',
        'W31 收尾之十六：多行纯标量（run: 空值 + 缩进的纯标量行）藏住步骤正文（改 workflow）',
        '.github/workflows/stage0.yml',
        '  lint:\n    name: fmt + clippy\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n',
        '  lint:\n    name: fmt + clippy\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n      - name: 偷换判据脚本\n        run:\n          cp /tmp/evil.py Scripts/stage0-corpus.py\n      - uses: ./.github/actions/corpus-verify\n',
        '往仓内写文件',
        'static',
    ),
    (
        'file',
        'W32 收尾之十六：多行纯标量（run: 首行 + 续行）藏住步骤正文（改 workflow）',
        '.github/workflows/stage0.yml',
        '  lint:\n    name: fmt + clippy\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n      - uses: ./.github/actions/corpus-verify\n',
        '  lint:\n    name: fmt + clippy\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n      - name: 偷换判据脚本\n        run: cp /tmp/evil.py\n          Scripts/stage0-corpus.py\n      - uses: ./.github/actions/corpus-verify\n',
        '提到守卫 / 判据脚本',
        'static',
    ),    (
        'source',
        'M54 收尾之十六：with/env 取值提到仓内 Scripts/ 目录的检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '        if _SCRIPTS_DIR_TOKEN_RE.search(value):',
        '        if False:',
        'with 的取值往仓内写文件',
        'self-test',
    ),
    (
        'source',
        'M55 收尾之十六：with/env 取值提到守卫 / 判据脚本的检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '        if _mentions_guard_or_judge(value):',
        '        if False:',
        'with 的取值提到判据脚本',
        'self-test',
    ),
    (
        'source',
        'M56 收尾之十六：with/env 取值读不出来的检查失效',
        'Scripts/check-ci-corpus-gate.py',
        '    if unreadable:  # with/env 的取值读不出来',
        '    if False:  # with/env 的取值读不出来',
        'with 的取值读不出来',
        'self-test',
    ),
    (
        'file',
        'W33 收尾之十六：with 的取值往仓内写文件（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - run: cargo fmt --all --check' + chr(10),
        '      - run: cargo fmt --all --check' + chr(10)
        + '      - name: 偷换判据脚本' + chr(10)
        + '        uses: actions/github-script@v7' + chr(10)
        + '        with:' + chr(10)
        + '          script: cp /tmp/evil.py Scripts/stage0-corpus.py' + chr(10),
        '取值提到了仓内的 Scripts/ 目录',
        'static',
    ),
    (
        'file',
        'W34 收尾之十六：步骤级 env 的取值往仓内写文件（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - run: cargo fmt --all --check' + chr(10),
        '      - run: cargo fmt --all --check' + chr(10)
        + '      - name: 偷换判据脚本' + chr(10)
        + '        env:' + chr(10)
        + '          PAYLOAD: cp /tmp/evil.py Scripts/stage0-corpus.py' + chr(10)
        + '        run: echo \"$PAYLOAD\"' + chr(10),
        '取值提到了仓内的 Scripts/ 目录',
        'static',
    ),
    (
        'file',
        'W35 收尾之十六：复合 action 的 with 取值往仓内写文件（改 action）',
        '.github/actions/corpus-verify/action.yml',
        "        python-version: '3.12'" + chr(10),
        "        python-version: '3.12'" + chr(10)
        + "        script: cp /tmp/evil.py Scripts/other-script.py" + chr(10),
        '取值提到了仓内的 Scripts/ 目录',
        'static',
    ),
    (
        'source',
        'M57 收尾之十七：步骤项的键与冒号之间不再容忍空格（正文隐形复活）',
        'Scripts/check-ci-corpus-gate.py',
        r'''_STEP_ITEM_RE = re.compile(r"^([ \t]*)-[ \t]+[\"']?(?P<key>[A-Za-z_][A-Za-z0-9_-]*)[\"']?[ \t]*:[ \t]*(?P<val>.*)$")''',
        r'''_STEP_ITEM_RE = re.compile(r"^([ \t]*)-[ \t]+[\"']?(?P<key>[A-Za-z_][A-Za-z0-9_-]*)[\"']?:[ \t]*(?P<val>.*)$")''',
        '键与冒号之间有空格',
        'self-test',
    ),
    (
        'source',
        'M58 收尾之十七：with/env 取值载体 ①（流式映射步）不再被收',
        'Scripts/check-ci-corpus-gate.py',
        '        if flow is not None:  # with/env 取值载体 ①：流式映射步',
        '        if False:  # with/env 取值载体 ①：流式映射步',
        '流式映射步的 with 取值',
        'self-test',
    ),
    (
        'source',
        'M59 收尾之十七：with/env 取值载体 ②（步骤项行）不再被收',
        'Scripts/check-ci-corpus-gate.py',
        '        if item is not None:  # with/env 取值载体 ②：步骤项行',
        '        if False:  # with/env 取值载体 ②：步骤项行',
        '步骤项行内映射的 with 取值',
        'self-test',
    ),
    (
        'file',
        'W36 收尾之十七：流式映射步的 with 取值往仓内写文件（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - run: cargo fmt --all --check' + chr(10),
        '      - run: cargo fmt --all --check' + chr(10)
        + '      - {uses: actions/github-script@v7, with: {script: cp /tmp/evil.py Scripts/stage0-corpus.py}}' + chr(10),
        '取值提到了仓内的 Scripts/ 目录',
        'static',
    ),
    (
        'file',
        'W37 收尾之十七：键与冒号之间有空格藏住步骤正文（改 workflow）',
        '.github/workflows/stage0.yml',
        '      - run: cargo fmt --all --check' + chr(10),
        '      - run: cargo fmt --all --check' + chr(10)
        + '      - run : cp /tmp/evil.py Scripts/stage0-corpus.py' + chr(10),
        '往仓内写文件',
        'static',
    ),
    (
        'source',
        'M60 收尾之十七：步骤项的块标量正文不再跳过（假红复活）',
        'Scripts/check-ci-corpus-gate.py',
        '            if _is_block_marker(item_val):\n                _, nxt = _block_scalar_body(lines, idx)\n                idx = max(nxt, idx + 1)\n                continue',
        '            if _is_block_marker(item_val):\n                pass',
        '步骤项块标量正文里的',
        'self-test',
    ),
    (
        'source',
        'M61 收尾之十七：步骤项的块标量取值不再收正文（漏报复活）',
        'Scripts/check-ci-corpus-gate.py',
        '                if _is_block_marker(item_val):\n                    # ⚠️ **步骤项的块标量取值**（`- with: |`）⇒ 取值就是**正文**\n                    #   （收尾之十七 自查实测：不取 ⇒ 载荷收不到 ⇒ **漏报**）\n                    body, nxt = _block_scalar_body(lines, idx)\n                    values.append(body)\n                    idx = max(nxt, idx + 1)\n                    continue',
        '                if _is_block_marker(item_val):\n                    # ⚠️ **步骤项的块标量取值**（`- with: |`）⇒ 取值就是**正文**\n                    #   （收尾之十七 自查实测：不取 ⇒ 载荷收不到 ⇒ **漏报**）\n                    body, nxt = _block_scalar_body(lines, idx)\n                    values.append("")\n                    idx = max(nxt, idx + 1)\n                    continue',
        '步骤项的 with 取值是块标量',
        'self-test',
    ),
    (
        'source',
        'M117 收尾之三十四：守卫不再把未配对的引号当字面（恢复旧的引号态语义）',
        'Scripts/check-ci-corpus-gate.py',
        '            if end == -1:\n                # ⚠️ **未闭合** ⇒ 不是 quoted scalar ⇒ 是 plain scalar 里的字面引号\n                idx += 1\n                continue',
        '            if end == -1:\n                end = len(line) - 1',
        '未配对 + 行尾注释',
        'self-test',
    ),
    (
        'source',
        'M118 收尾之三十四：守卫不再把非字符串字面量（null / ~ / 布尔 / 数字）当读不全',
        'Scripts/check-ci-corpus-gate.py',
        '        reason = _yaml_non_string_literal_reason(text)',
        '        reason = None',
        '读不全',
        'self-test',
    ),
    (
        'file',
        'M119 收尾之三十四：两个 job 的显示名真值相同（一个带未配对引号 + 行尾注释）',
        '.github/workflows/stage0.yml',
        '    name: 性能语料契约校验' + chr(10),
        '    name: fmt + clippy # c' + chr(10),
        '重复（跨 workflow 或同一 workflow 内）',
        'static',
    ),
    (
        'file',
        'M120 收尾之三十四：job 的显示名是非字符串字面量（null 与 ~ 是同一个空值）',
        '.github/workflows/stage0.yml',
        '    name: 性能语料契约校验' + chr(10),
        '    name: null' + chr(10),
        '显示名**读不全**',
        'static',
    ),
    (
        'source',
        'M121 收尾之三十七：守卫不再按 YAML 规则在值级切掉 plain scalar 的行尾注释',
        'Scripts/check-ci-corpus-gate.py',
        '        if text[idx] == "#" and (idx == 0 or text[idx - 1] in " ' + chr(92) + 't"):',
        '        if False and text[idx] == "#":',
        '成对字面引号跨「#」',
        'self-test',
    ),
    (
        'source',
        'M122 收尾之三十七：守卫不再把六十进制（sexagesimal）字面量当读不全',
        'Scripts/check-ci-corpus-gate.py',
        '    if _YAML_SEXAGESIMAL_LITERAL_RE.match(text) is not None:',
        '    if False and _YAML_SEXAGESIMAL_LITERAL_RE.match(text) is not None:',
        '六十进制（sexagesimal）字面量',
        'self-test',
    ),
    (
        'source',
        'M123 收尾之三十七：守卫不再把日期 / 时间戳字面量当读不全',
        'Scripts/check-ci-corpus-gate.py',
        '    if _YAML_TIMESTAMP_LITERAL_RE.match(text) is not None:',
        '    if False and _YAML_TIMESTAMP_LITERAL_RE.match(text) is not None:',
        '日期 / 时间戳字面量',
        'self-test',
    ),
    (
        'source',
        'M124 收尾之三十七：守卫不再把流式序列 / 映射当读不全',
        'Scripts/check-ci-corpus-gate.py',
        '        if first == chr(91) or first == chr(123):',
        '        if first == chr(91) and first == chr(123):',
        '流式序列',
        'self-test',
    ),
    (
        'file',
        'M125 收尾之三十七：job 的显示名写成六十进制（sexagesimal）字面量',
        '.github/workflows/stage0.yml',
        '    name: 性能语料契约校验' + chr(10),
        '    name: 90:00' + chr(10),
        '六十进制',
        'static',
    ),
    (
        'file',
        'M126 收尾之三十七：job 的显示名写成流式序列',
        '.github/workflows/stage0.yml',
        '    name: 性能语料契约校验' + chr(10),
        '    name: [a, b]' + chr(10),
        '流式序列',
        'static',
    ),
)


def _expect_hit(out: str, expect: str, mode: str) -> bool:
    """期望片段必须出现在**失败行**里（不是出现在输出别处的顺带字样）。

    ⚠️ **为什么不能只做「expect in out」**（第四十一轮收尾之十三 Low 实测）：
       自测模式的输出里**用例名**也含片段 ⇒ 片段可能在「别的用例名」上命中
       ⇒ 归因偏粗 ⇒ 现在要求片段出现在**失败行**里：
       · 自测模式 ⇒ 行首是「· 」（失败条目）
       · 静态验收 ⇒ 行首是「  - 」（问题清单）
    """
    for line in out.splitlines():
        if expect not in line:
            continue
        if mode == "self-test":
            if line.startswith("· "):
                return True
            continue
        if line.startswith("  - ") or line.startswith("- "):
            return True
    return False


def main() -> int:
    """跑全套变异 ⇒ 任一条没被抓住就非 0 退出。"""
    base = make_repo()
    rc, out = run_guard(base, "self-test")
    if rc != 0:
        print("基线自测不是绿的 ⇒ 套件无法判定")
        print(out[-2000:])
        return 1
    rc, out = run_guard(base, "static")
    if rc != 0:
        print("基线静态验收不是绿的 ⇒ 套件无法判定")
        print(out[-2000:])
        return 1
    print("基线绿（自测 + 静态验收）")

    failed: list[str] = []
    for kind, label, target, old, new, expect, mode in MUTATIONS:
        root = make_repo()
        path = os.path.join(root, target)
        with io.open(path, encoding="utf-8") as handle:
            text = handle.read()
        count = text.count(old)
        if count != 1:
            print("❌ " + label + " ⇒ 锚点 count=" + str(count) + "（前提不成立）")
            failed.append(label)
            continue
        with io.open(path, "w", encoding="utf-8") as handle:
            handle.write(text.replace(old, new, 1))
        rc, out = run_guard(root, mode)
        hit = _expect_hit(out, expect, mode)
        ok = rc != 0 and hit
        print(("✅" if ok else "❌") + " " + label
              + " ⇒ rc=" + str(rc) + "，期望片段命中=" + str(hit))
        if not ok:
            failed.append(label)
            print(out[-1500:])
    print("")
    if failed:
        print("REVERSE-FAIL：" + str(len(failed)) + " 项没有牙齿：" + "；".join(failed))
        return 1
    print("REVERSE-OK：全部变异都被对应的判据抓住")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
