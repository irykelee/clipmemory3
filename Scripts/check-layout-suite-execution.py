#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""版式套件的**运行时外部见证**（第二十七轮换机制）。

它回答一个问题：**版式套件到底真的跑了多少条用例？**
答案**不能**来自套件的自报（套件可以同时改掉「执行」与「基准」⇒ 自报恒绿），
所以本脚本**亲自执行**套件，并**自己装观察器**、**自己算差值**：

  · 观察器装在**见证方**（本文件）⇒ 套件改不动它的判定逻辑；
  · 只把「**真的执行了被测守卫**」算作一次执行 ⇒ 判定依据是
    **被 spawn 的脚本文件的 sha256 与仓库里那份逐位相同**
    ⇒ argv 里带守卫名字的**诱饵进程不算数**
    （第二十七轮独立核验实测：旧版按 argv 子串匹配 ⇒ 诱饵一次就骗过了计数）；
  · 「跑没跑起来」由**观察器**回答 ⇒ 套件把自己的执行截断成子集、或把 runner
    换成空操作并伪造执行记录 ⇒ 观察器都看得到。

⚠️ **为什么 CI 必须只经由本脚本跑套件**（第二十七轮独立核验实测的逃逸 A）：
  套件能**察觉**自己正被见证（进程形态、模块表、观察器痕迹都可能露馅），
  从而**分叉执行**：被见证时跑满、独立跑时只跑一部分
  ⇒ 见证看到的是「跑满」那一份、CI 直接跑看到的是「跑一半」那一份
  ⇒ 两处都绿 ⇒ 文档承诺的条数变成谎言。
  ⇒ 因此**工作流里不许直接跑套件**（由 `Scripts/check-count-contracts.py` 的
  检查 ⓪d 机器核对）⇒ 全仓库只有**一条执行路径** ⇒ 分叉无处藏身。

用法：
    python3 Scripts/check-layout-suite-execution.py

退出码：0 = 套件真的跑完了全部已登记用例；1 = 有出入；2 = 环境不满足
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import pathlib
import subprocess
import sys

#: 仓库根 —— 可用 `CM3_ROOT` 覆盖（守卫在临时副本上跑时用）。
REPO = pathlib.Path(os.environ.get("CM3_ROOT", str(pathlib.Path(__file__).resolve().parents[1]))).resolve()

#: 被见证的套件（它的模块体**只登记、不执行** ⇒ 导入即数得出条数）。
SUITE_REL = "Scripts/lint-main-window-layout-mutation-suite.py"

#: 被测的守卫（套件的每个非自检用例都会**真的跑它**一次）。
GUARD_REL = "Scripts/lint-main-window-layout.py"

#: 允许**不跑守卫**的用例 kind（纯 Python 自检 ⇒ 不 spawn 子进程）。
PURE_KINDS = ("selftest",)

#: 被测守卫的**另一个输入**：冻结清单（守卫会读它 ⇒ 它也是被测对象的一部分）。
#:
#: ⚠️ **第三十轮（第二十九轮核验 Low-2 的修法）**：原先见证只给**守卫脚本本身**
#:   算哈希 ⇒ 清单在见证期间被改掉**看不出来** ⇒ 现在清单也进哈希核对。
MANIFEST_REL = "Scripts/frozen-design-candidates.json"

#: 见证报告的**落盘路径**（由这个环境变量给出）。
#:
#: ⚠️ **不设就不写** ⇒ 守卫自己跑见证时**不留任何文件**（工作区零副作用）。
#: ⚠️ **为什么要落盘**（第三十轮 Critical-1 的修法）：CI 里「见证步骤」可以被换成
#:   **永不执行的诱饵** ⇒ 文本层面的「工作流里有这一步」检查看不出 ⇒
#:   ⇒ 见证**成功后**写一份报告 ⇒ 工作流**必须消费它**（`test -s`）
#:   ⇒ 诱饵没跑 ⇒ 报告不存在 ⇒ CI 红。
REPORT_ENV = "CM3_WITNESS_REPORT"

#: **机器可解析的契约行**前缀（守卫检查 ⓪c 只认这一行）。
#:
#: ⚠️ **为什么非要这一行**（第二十八轮我方自测实测的洞）：
#:   守卫原先**只看见证脚本的退出码** ⇒ 见证脚本被改成空操作（`sys.exit(0)`）时
#:   守卫照样 rc=0 ⇒ **见证能力被静默撤销** ⇒ 第二十六轮的 E1 逃逸整条重开。
#: ⇒ 现在见证必须**打印一行可解析的契约**，且守卫**自己算的期望值**必须与它逐字段相等
#:   ⇒ 空操作见证（没有契约行）当场报红。
WITNESS_CONTRACT_PREFIX = "CM3-WITNESS"


def load_suite():
    """导入套件模块（**只登记、不执行** ⇒ 无副作用）。"""
    path = REPO / SUITE_REL
    if not path.exists():
        raise FileNotFoundError(f"套件不存在：{SUITE_REL}")
    spec = importlib.util.spec_from_file_location("cm3_layout_suite", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载：{SUITE_REL}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["cm3_layout_suite"] = module
    spec.loader.exec_module(module)
    return module


def main() -> int:
    # ⚠️ **仓库守卫的哈希必须在导入套件之前算**（第二十八轮核验 High-2）：
    #   套件是**被导入时**就能改仓库文件的 ⇒ 若在导入后才算，
    #   「被改过」的那份就变成了基准 ⇒ 前后哈希恒等 ⇒ 看不出来。
    guard_path = REPO / GUARD_REL
    if not guard_path.exists():
        print(f"❌ {GUARD_REL} 不存在 ⇒ 见证不成立")
        return 2
    guard_sha_before = hashlib.sha256(guard_path.read_bytes()).hexdigest()
    manifest_path = REPO / MANIFEST_REL
    try:
        manifest_sha_before = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    except OSError as exc:
        print(f"❌ {MANIFEST_REL} 读不出来：{exc!r} ⇒ 见证不成立")
        return 2
    try:
        module = load_suite()
    except (Exception, SystemExit) as exc:  # noqa: BLE001 —— 环境不满足
        print(f"❌ 导入套件失败：{exc!r}")
        return 2

    cases = getattr(module, "CASES", None)
    if not isinstance(cases, list) or not cases:
        print(f"❌ {SUITE_REL}：读不到用例登记表 `CASES` ⇒ 见证不成立")
        return 2
    registered = [(c.name, c.kind) for c in cases]
    names = [name for name, _ in registered]
    if len(set(names)) != len(names):
        print(f"❌ {SUITE_REL}：登记表里有**重名**用例 ⇒ 见证无法逐条对账")
        return 2
    expected = sum(1 for _, kind in registered if kind not in PURE_KINDS)

    # 观察器认的「被测守卫」= **导入前**那份（⇒ 内容绑定仍然有效）
    guard_sha = guard_sha_before
    guard_name = GUARD_REL.rsplit("/", 1)[-1]

    # ── 观察器（装在**见证方**） ────────────────────────────────────────────
    active = {"current": None}
    invoked: list[str] = []
    executions: dict[str, int] = {}
    originals: list[tuple[object, object]] = []
    popen_init = subprocess.Popen.__init__

    def _counting_init(self, args, *a, **kw):
        """只把「**真的执行了被测守卫**」记成一次执行（**按内容 sha256 校验**）。"""
        try:
            argv = list(args) if isinstance(args, (list, tuple)) else [args]
            for item in argv:
                if not isinstance(item, str) or not item.endswith(guard_name):
                    continue
                with open(item, "rb") as handle:
                    digest = hashlib.sha256(handle.read()).hexdigest()
                if digest == guard_sha:
                    current = active.get("current")
                    if current is not None:
                        executions[current] = executions.get(current, 0) + 1
                break
        except Exception:  # noqa: BLE001 —— 观察器出问题**不许**影响套件
            pass
        return popen_init(self, args, *a, **kw)

    def _wrap(case_obj, name: str):
        orig = case_obj.runner

        def wrapper(*args, **kwargs):
            invoked.append(name)
            active["current"] = name
            try:
                return orig(*args, **kwargs)
            finally:
                active["current"] = None

        return wrapper

    for case_obj in cases:
        originals.append((case_obj, case_obj.runner))
        case_obj.runner = _wrap(case_obj, case_obj.name)

    original_results = getattr(module, "results", None)
    module.results = []
    rc: object = None
    crash: str | None = None
    try:
        subprocess.Popen.__init__ = _counting_init
        rc = module.main()
    except (Exception, SystemExit) as exc:  # noqa: BLE001 —— 套件抛异常 ⇒ 见证不成立
        crash = repr(exc)
    finally:
        subprocess.Popen.__init__ = popen_init
        module.results = original_results
        for case_obj, orig in originals:
            case_obj.runner = orig

    # ⚠️ **仓库守卫的「后」哈希**（第二十八轮核验 High-2 的修法）：
    #   套件若在运行期间**改掉仓库里那份守卫** ⇒ 前后不同 ⇒ 报红。
    guard_sha_after = hashlib.sha256(guard_path.read_bytes()).hexdigest()
    manifest_sha_after = hashlib.sha256(manifest_path.read_bytes()).hexdigest()

    observed = sum(executions.values())
    ran_cases = sorted(name for name, count in executions.items() if count > 0)
    not_ran = [name for name, kind in registered
               if kind not in PURE_KINDS and name not in set(ran_cases)]

    problems: list[str] = []
    if crash is not None:
        problems.append(f"{SUITE_REL}：见证执行套件时抛出异常：{crash}")
    if rc != 0:
        problems.append(f"{SUITE_REL}：套件自己报 rc={rc} ⇒ 套件不绿")
    if observed != expected:
        problems.append(
            f"{SUITE_REL}：被测守卫**真正执行**了 {observed} 次，"
            f"而已登记的非自检用例有 {expected} 条 ⇒ **用例没真的跑起来**"
            f"（第二十六轮 E1 实测的逃逸：只跑前 20 条 + 比对基准换成子集 ⇒ 套件 rc=0）")
    if not_ran:
        problems.append(
            f"{SUITE_REL}：有 {len(not_ran)} 条已登记的非自检用例**没真的跑过守卫**"
            f"（前 3 条：{not_ran[:3]}）")
    print(f"   已登记 {len(names)} 条（非自检 {expected} 条）"
          f" / 被调用 {len(invoked)} 次 / **被测守卫真执行** {observed} 次"
          f" / 套件 rc={rc}")
    # ── 契约行（**守卫 ⓪c 逐字段核对这一行** ⇒ 见证不能被静默撤销）────────
    contract_line = (
        f"{WITNESS_CONTRACT_PREFIX} total={len(names)}"
        f" non_selftest={expected} executed={observed}"
        f" suite_rc={rc} status={'FAIL' if problems else 'OK'}"
        f" guard_sha_before={guard_sha_before}"
        f" guard_sha_after={guard_sha_after}"
        f" manifest_sha_before={manifest_sha_before}"
        f" manifest_sha_after={manifest_sha_after}"
    )
    print(contract_line)

    # ── 见证报告**落盘**（第三十轮 Critical-1 的修法） ────────────────────
    #   只有**环境变量给了路径**才写 ⇒ 守卫自己跑见证时工作区零副作用。
    report_path = os.environ.get(REPORT_ENV)
    if report_path:
        try:
            pathlib.Path(report_path).write_text(
                contract_line + "\n"
                + ("✅ 运行时见证通过（套件真的跑完了全部已登记用例）"
                   if not problems else "❌ 运行时见证发现出入"),
                encoding="utf-8",
            )
        except OSError as exc:
            problems.append(f"见证报告写不出来（{report_path}）：{exc!r}")

    if problems:
        print("❌ 运行时见证发现出入：")
        for item in problems:
            print("   · " + item)
        return 1
    print("✅ 运行时见证通过（套件真的跑完了全部已登记用例）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
