#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ClipMemory 3.0 · 阶段 0 性能基线采集器（G0-6）。

它采什么
--------
总纲 §14 规定每份报告必须含：

    git commit / dirty 状态
    OS 版本、桌面环境、窗口系统、CPU、内存
    构建 profile 与工具链版本
    测试语料 hash、条目数、图片总量
    原始测试输出、性能采样和失败日志

⇒ 本脚本把上面每一项都**采成机器可读 JSON**，并把**原始命令输出逐字**放进 `raw`。

⚠️ **本脚本只报告「实测到的」，不报告「没测到的」**
   —— 凡本轮测不了的指标，一律进 `not_measured` 并写明原因与对应的门。
   「没测到」≠「没有」：把未测项写成 0 或省略，都会让读者误以为已验证。

⚠️ **不动用户剪贴板**：只跑探针的**只读**模式（`stage0-probe` 不带 `--write-back`）。

用法
----
    python3 Scripts/stage0-bench.py measure \
        --corpus-dir fixtures/perf-10k/out \
        --out docs/design/stage0-perf/2026-11-16/macos-release.json
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CORPUS_SCRIPT = REPO_ROOT / "Scripts" / "stage0-corpus.py"


def load_corpus_module():
    spec = importlib.util.spec_from_file_location("stage0_corpus", CORPUS_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载语料模块：%s" % CORPUS_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cargo_env():
    """给 cargo 用的环境：**产物一律出仓库**（本仓约定）。

    ⚠️ **为什么**（第三十五轮第八轮独立核验实测）：
      原版直接 `cargo run` ⇒ 产物写进**仓库自己的 target/** ⇒
      跑完 `stage0-bench.py measure` 仓内多出一个 `target/`
      ⇒ 与「门禁跑完仓内不留 target/」的约定**直接矛盾**
      （仓内产物守卫当场报红 ⇒ 门禁清单自相矛盾）。
    ⇒ 钉到仓库外；调用方若已设 CARGO_TARGET_DIR 则**尊重它**（CI 可自选）。
    """
    env = dict(os.environ)
    env.setdefault(
        "CARGO_TARGET_DIR",
        str(Path(tempfile.gettempdir()) / "cm3-bench-target"),
    )
    return env


def run_cmd(argv, cwd=None, env=None):
    """跑一条命令，返回 (returncode, stdout, stderr)；stdout 逐字保留。"""
    try:
        proc = subprocess.run(
            argv,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except Exception as exc:  # noqa: BLE001 —— 采集器不得因一条命令失败而整体崩掉
        return -1, "", "%s: %s" % (type(exc).__name__, exc)


def git_state():
    rc, commit, _ = run_cmd(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT)
    rc2, status, _ = run_cmd(["git", "status", "--porcelain"], cwd=REPO_ROOT)
    rc3, branch, _ = run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=REPO_ROOT)
    return {
        "commit": commit.strip() if rc == 0 else None,
        "branch": branch.strip() if rc3 == 0 else None,
        "dirty": bool(status.strip()) if rc2 == 0 else None,
        "dirty_files": len([l for l in status.splitlines() if l.strip()]) if rc2 == 0 else None,
        # ⚠️ 脏工作区时把**具体路径**列出来 ⇒ 这份报告能唯一定位采集当时的工作树，
        #    不会因为「commit 指的是上一次提交」而指错对象。
        "dirty_paths": [l.strip() for l in status.splitlines() if l.strip()],
    }


def environment():
    raw = {}
    env = {
        "system": platform.system(),
        "release": platform.release(),
        "version": platform.version(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "python": platform.python_version(),
    }
    cpu_model = None
    mem_bytes = None
    cores = os.cpu_count()

    if env["system"] == "Darwin":
        rc, out, _ = run_cmd(["sw_vers"])
        raw["sw_vers"] = out
        rc, out, _ = run_cmd(["sysctl", "-n", "machdep.cpu.brand_string"])
        if rc == 0:
            cpu_model = out.strip()
        raw["sysctl machdep.cpu.brand_string"] = cpu_model or ""
        rc, out, _ = run_cmd(["sysctl", "-n", "hw.memsize"])
        if rc == 0 and out.strip().isdigit():
            mem_bytes = int(out.strip())
        raw["sysctl hw.memsize"] = str(mem_bytes) if mem_bytes else ""
        rc, out, _ = run_cmd(["sysctl", "-n", "hw.ncpu"])
        raw["sysctl hw.ncpu"] = out.strip()
    elif env["system"] == "Linux":
        rc, out, _ = run_cmd(["cat", "/etc/os-release"])
        raw["etc_os_release"] = out
        rc, out, _ = run_cmd(["uname", "-a"])
        raw["uname_a"] = out
        try:
            cpuinfo = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace")
            for line in cpuinfo.splitlines():
                if line.startswith("model name"):
                    cpu_model = line.split(":", 1)[1].strip()
                    break
        except OSError:
            pass
        try:
            meminfo = Path("/proc/meminfo").read_text(encoding="utf-8", errors="replace")
            for line in meminfo.splitlines():
                if line.startswith("MemTotal:"):
                    mem_bytes = int(line.split()[1]) * 1024
                    break
        except OSError:
            pass
    else:
        rc, out, _ = run_cmd(["uname", "-a"])
        raw["uname_a"] = out

    env["cpu_model"] = cpu_model
    env["cpu_cores"] = cores
    env["memory_bytes"] = mem_bytes
    return env, raw


def toolchain():
    raw = {}
    out = {}
    for key, argv in (
        ("rustc", ["rustc", "--version"]),
        ("cargo", ["cargo", "--version"]),
        ("python", [sys.executable, "--version"]),
    ):
        rc, stdout, stderr = run_cmd(argv)
        text = (stdout or stderr).strip()
        out[key] = text or None
        raw[" ".join(argv)] = text
    return out, raw


def materialize_corpus(corpus_mod, corpus_dir: Path, entries: int, seed: str):
    """确保语料在磁盘上存在（不存在则确定性重建），返回 manifest 摘要。"""
    manifest_path = corpus_dir / "manifest.json"
    if not manifest_path.exists():
        files, stats = corpus_mod.build_corpus(entries, seed)
        for rel in sorted(files):
            dest = corpus_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(files[rel])
        digest = corpus_mod.write_files_sha256(files, corpus_dir / "files.sha256")
        manifest = corpus_mod.build_manifest(stats, digest, len(files), seed)
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return manifest


def measure_corpus_load(corpus_dir: Path):
    """模拟 core「把语料读进内存」的耗时：读 entries.jsonl + 遍历全部图片文件。"""
    t0 = time.perf_counter()
    raw = (corpus_dir / "entries.jsonl").read_bytes()
    text_bytes = len(raw)
    lines = raw.decode("utf-8").splitlines()
    entries = 0
    kinds = {}
    for line in lines:
        if not line:
            continue
        obj = json.loads(line)
        entries += 1
        kinds[obj.get("kind", "unknown")] = kinds.get(obj.get("kind", "unknown"), 0) + 1
    image_bytes = 0
    image_files = 0
    images_dir = corpus_dir / "images"
    if images_dir.exists():
        for p in sorted(images_dir.iterdir()):
            image_files += 1
            image_bytes += p.stat().st_size
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "corpus_load_ms": round(elapsed_ms, 3),
        "entries_parsed": entries,
        "kind_distribution_parsed": kinds,
        "text_bytes_read": text_bytes,
        "image_files": image_files,
        "image_bytes_total": image_bytes,
    }


def current_rss_bytes():
    """当前 RSS（ps 口径，KB → 字节）；拿不到就返回 None（不猜）。"""
    rc, out, _ = run_cmd(["ps", "-o", "rss=", "-p", str(os.getpid())])
    if rc == 0 and out.strip().isdigit():
        return int(out.strip()) * 1024
    return None


def cpu_seconds():
    ru = resource.getrusage(resource.RUSAGE_SELF)
    return ru.ru_utime + ru.ru_stime


def measure_idle_cpu(seconds: float):
    """空闲窗口内的 CPU 占用 = CPU 时间增量 / 墙钟增量。

    ⚠️ **不用 `ps -o %cpu=`**：那是「进程启动至今的平均值」，
    不是窗口内的瞬时占用 ⇒ 用来测「空闲」会得到被历史负载污染的数。
    """
    c0 = cpu_seconds()
    w0 = time.perf_counter()
    time.sleep(seconds)
    c1 = cpu_seconds()
    w1 = time.perf_counter()
    wall = max(w1 - w0, 1e-9)
    return {
        "idle_window_s": round(seconds, 3),
        "idle_cpu_seconds": round(c1 - c0, 6),
        "idle_wall_seconds": round(wall, 6),
        "idle_cpu_percent": round((c1 - c0) / wall * 100.0, 4),
    }


def run_probe(profile: str):
    """跑一次探针的**只读**模式，取它的 init/capture 计时（不改剪贴板）。"""
    argv = ["cargo", "run", "--%s" % profile, "--bin", "stage0-probe"]
    rc, stdout, stderr = run_cmd(argv, cwd=REPO_ROOT, env=cargo_env())
    raw = {
        "probe_command": " ".join(argv),
        "probe_stderr_tail": stderr.strip()[-2000:],
    }
    if rc != 0:
        return {"error": "探针执行失败（returncode=%d）" % rc}, raw
    try:
        report = json.loads(stdout)
    except json.JSONDecodeError as exc:
        return {"error": "探针输出不是合法 JSON：%s" % exc}, raw
    raw["probe_stdout"] = stdout.strip()
    return {
        "clipboard_init_us": report.get("init_us"),
        "clipboard_capture_us": report.get("capture_us"),
        "clipboard_readable": report.get("clipboard_readable"),
        "content_kind": report.get("content_kind"),
        "display_server": report.get("display_server"),
    }, raw


def build_report(args):
    corpus_mod = load_corpus_module()
    raw = {}

    env, env_raw = environment()
    raw.update(env_raw)
    tc, tc_raw = toolchain()
    raw.update(tc_raw)
    git = git_state()

    corpus_dir = Path(args.corpus_dir)
    if not corpus_dir.is_absolute():
        corpus_dir = REPO_ROOT / corpus_dir
    manifest = materialize_corpus(corpus_mod, corpus_dir, args.entries, corpus_mod.DEFAULT_SEED)

    load = measure_corpus_load(corpus_dir)
    rss = current_rss_bytes()
    idle = measure_idle_cpu(args.idle_seconds)
    probe, probe_raw = run_probe(args.profile)
    raw.update(probe_raw)

    ru = resource.getrusage(resource.RUSAGE_SELF)
    max_rss = ru.ru_maxrss
    if env["system"] == "Darwin":
        max_rss_bytes = max_rss  # macOS: 字节
    else:
        max_rss_bytes = max_rss * 1024  # Linux: KB

    not_measured = [
        {
            "metric": "10k_insert_seconds",
            "gate": "G2-4",
            "reason": (
                "3.0 侧**应用级**基线仍缺 —— 还没有 3.0 应用可测。"
                "（2026-11-17 更正：core 的**链路级**数已经有了，见 "
                "docs/design/stage1-core-minimal-chain.md；"
                "**链路级 ≠ 应用级**，不得填进 §11 的「3.0 目标」栏。"
                "2.x 侧同一项按 2026-11-20 拍板降级为「参考基线」⇒ 不再采集。）"
            ),
        },
        {
            "metric": "single_save_p95_ms",
            "gate": "G2-4",
            "reason": (
                "同上：3.0 侧缺**应用级**（链路级已有，见 stage1-core-minimal-chain.md）；"
                "2.x 侧降级为「参考基线」⇒ 不再采集。"
            ),
        },
        {
            "metric": "search_p95_ms",
            "gate": "G2-5",
            "reason": (
                "同上：3.0 侧缺**应用级**（链路级已有，见 stage1-core-minimal-chain.md）；"
                "2.x 侧降级为「参考基线」⇒ 不再采集。"
            ),
        },
        {
            "metric": "cold_start_to_queryable_ms",
            "gate": "G2-5 / G1",
            "reason": (
                "「可查询」需要**应用级**的冷启动口径；core 的搜索链路已有"
                "（见 stage1-core-minimal-chain.md），但**还没有应用**可测冷启动；"
                "本轮只测到剪贴板层初始化耗时。"
            ),
        },
        {
            "metric": "list_scroll_frame_ms",
            "gate": "G1（§11 列表滚动预算）",
            "reason": "UI 尚未选型（阶段 1），无界面可测",
        },
        {
            "metric": "installer_size_bytes",
            "gate": "G1-3",
            "reason": "3.0 尚无安装包（UI 壳与打包在阶段 1/3）",
        },
    ]

    return {
        "schema": "clipmemory3.stage0-perf/1",
        "captured_at_epoch": int(time.time()),
        "captured_at_local": time.strftime("%Y-%m-%d %H:%M:%S %z"),
        "git": git,
        "environment": env,
        "toolchain": tc,
        "build_profile": args.profile,
        "corpus": {
            "manifest_path": str(
                (REPO_ROOT / args.corpus_manifest)
                if not os.path.isabs(args.corpus_manifest)
                else args.corpus_manifest
            ),
            "corpus_sha256": manifest.get("corpus_sha256"),
            "seed": manifest.get("seed"),
            "entries": manifest.get("entries"),
            "kind_distribution": manifest.get("kind_distribution"),
            "image_count": manifest.get("image_count"),
            "image_bytes_total": manifest.get("image_bytes_total"),
            "text_bytes_total": manifest.get("text_bytes_total"),
            "long_tail_text_entries": manifest.get("long_tail_text_entries"),
            "duplicate_entries": manifest.get("duplicate_entries"),
        },
        "measurements": {
            "clipboard_probe": probe,
            "corpus_load": load,
            # ⚠️ 字段名带 `collector_` 前缀是**刻意的**：
            # 这是「采集器进程（Python）把 10K 语料读进内存后的 RSS」，
            # **不是** 3.0 应用的常驻内存（应用还不存在）。
            # ⇒ 不得拿它当 §11「常驻内存」那一栏的基线。
            "collector_rss_bytes": rss,
            "collector_max_rss_bytes": max_rss_bytes,
            "idle_cpu": idle,
        },
        "not_measured": not_measured,
        "raw": raw,
    }


def cmd_measure(args):
    report = build_report(args)
    text = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.out:
        out = Path(args.out)
        if not out.is_absolute():
            out = REPO_ROOT / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print("性能报告已写入：%s" % out)
    else:
        sys.stdout.write(text)

    m = report["measurements"]
    print("  条目数 / 语料 hash : %s / %s"
          % (report["corpus"]["entries"], report["corpus"]["corpus_sha256"]))
    print("  语料加载耗时       : %s ms" % m["corpus_load"].get("corpus_load_ms"))
    print("  常驻内存 (采集器 RSS): %s 字节" % m.get("collector_rss_bytes"))
    print("  空闲 CPU (%d 秒窗) : %s%%"
          % (m["idle_cpu"]["idle_window_s"], m["idle_cpu"]["idle_cpu_percent"]))
    print("  剪贴板 init/capture: %s / %s µs"
          % (m["clipboard_probe"].get("clipboard_init_us"),
             m["clipboard_probe"].get("clipboard_capture_us")))
    print("  未采集项           : %d 项（见 JSON 的 not_measured）" % len(report["not_measured"]))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="ClipMemory3 阶段 0 性能基线采集器")
    sub = parser.add_subparsers(dest="cmd", required=True)

    mea = sub.add_parser("measure", help="采集一次性能基线")
    mea.add_argument("--corpus-dir", default="fixtures/perf-10k/out")
    mea.add_argument("--corpus-manifest", default="fixtures/perf-10k/manifest.json")
    mea.add_argument("--entries", type=int, default=10000)
    mea.add_argument("--profile", default="release", choices=["release", "dev"])
    mea.add_argument("--idle-seconds", type=float, default=10.0)
    mea.add_argument("--out", default=None, help="输出 JSON 路径（缺省打印到 stdout）")
    mea.set_defaults(func=cmd_measure)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
