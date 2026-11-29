"""Local pipeline orchestrator.

Local runs (run_daily.bat) go through this file: it runs the steps below in
order, each in a child process. CI does NOT call this module -- GitHub
Actions orchestrates the same business modules from
.github/workflows/daily.yml, which also handles the git commit and Pages
deploy that have no local equivalent. Keep the two step lists in sync when
adding a step.

Environment differences are read from the environment rather than
hard-coded per platform:

    secrets        config/notify.env locally, secrets.* in CI
    browser        opens the page locally, never in CI
    GitHub upload  publish.py locally; in CI the workflow deploys Pages
    dependencies   .pylib locally, pip install in CI

Usage:
    python qdii/pipeline.py                    # full run, push enabled
    python qdii/pipeline.py --no-push          # collect and build only
    python qdii/pipeline.py --open             # open the page when done
    python qdii/pipeline.py --step pages       # run a single step
    python qdii/pipeline.py --step collect,pages   # run several steps
    python qdii/pipeline.py --list             # show every step (same as --help)
"""
from __future__ import annotations

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# GitHub sets this in every Actions run. Used to skip the steps that only
# make sense on a developer machine.
CI = os.environ.get("GITHUB_ACTIONS") == "true"

# Step names and what they do. Single source for --list and for the error
# message when --step gets an unknown name.
STEP_DOCS = [
    ("collect", "采集净值 / 申购状态 / 费率 / 跟踪误差 / 限额，写入数据库"),
    ("report",  "生成日报并推送（--no-push 时只生成不推送）"),
    ("render",  "生成静态长图 data/report_<日期>.html"),
    ("pages",   "生成交互页 public/index.html"),
    ("publish", "上传 public/index.html 到 GitHub Pages（仅本机，CI 跳过）"),
    ("status",  "打印最近 10 次运行状态"),
]
STEP_DESC = dict(STEP_DOCS)


def usage(stream=sys.stdout):
    """Print options and the ordered step list."""
    print("用法: python qdii/pipeline.py [选项]", file=stream)
    print("", file=stream)
    print("选项:", file=stream)
    print("  --no-push             只采集和生成，不推送", file=stream)
    print("  --open                完成后打开交互页（CI 忽略）", file=stream)
    print("  --step NAME[,NAME]    只跑指定步骤，逗号分隔", file=stream)
    print("  --list, --help        显示本说明", file=stream)
    print("", file=stream)
    print("步骤（默认按此顺序全部执行）:", file=stream)
    for name, desc in STEP_DOCS:
        print(f"  {name:<8} {desc}", file=stream)


def run(name, args):
    """Run one step in a child process.

    A child is used rather than an import because several steps call
    sys.exit() on failure; in-process that would abort the whole pipeline
    and skip the steps that should still run. It also lets progress stream
    straight to the terminal instead of being buffered.
    """
    print(f"\n=== {name} ===", flush=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable] + args, cwd=ROOT, env=env)
    if proc.returncode:
        print(f"[warn] step {name!r} exited with {proc.returncode}", flush=True)
    return proc.returncode


def steps(push=True, open_page=False):
    """The ordered step list, with CI-only differences applied."""
    out = [
        ("collect", ["qdii/tracker.py"]),
        ("report", ["qdii/daily.py"] + (["--push"] if push else [])),
        ("render", ["qdii/render.py"]),
        ("pages", ["qdii/site.py"] + (["--open"] if open_page else [])),
        ("publish", ["qdii/publish.py"]),
        ("status", ["qdii/status.py"]),
    ]
    if CI:
        # Only reached when this file runs with GITHUB_ACTIONS=true as a
        # local simulation. The real workflow never calls this module; it
        # orchestrates the steps itself and deploys Pages via deploy-pages.
        out = [s for s in out if s[0] != "publish"]
    return out


def main():
    # Windows console defaults to GBK, where the separator and bullet
    # characters cannot be encoded; CI logs hit the same issue.
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, OSError):
        pass

    argv = sys.argv[1:]
    if {"-h", "--help", "--list"} & set(argv):
        usage()
        return 0

    push = "--no-push" not in argv
    open_page = "--open" in argv and not CI

    wanted = None
    if "--step" in argv:
        i = argv.index("--step")
        value = argv[i + 1] if i + 1 < len(argv) else ""
        if not value or value.startswith("-"):
            print("错误: --step 后面要跟步骤名，例如 --step pages", file=sys.stderr)
            usage(sys.stderr)
            return 2
        wanted = [s.strip() for s in value.split(",") if s.strip()]
        unknown = [s for s in wanted if s not in STEP_DESC]
        if unknown:
            print(f"错误: 未知步骤 {', '.join(unknown)}", file=sys.stderr)
            usage(sys.stderr)
            return 2

    plan = steps(push=push, open_page=open_page)
    if wanted:
        chosen = set(wanted)
        skipped = [s for s in wanted if s not in {n for n, _ in plan}]
        plan = [s for s in plan if s[0] in chosen]
        if skipped:
            print(f"[跳过] 当前环境不执行: {', '.join(skipped)}", flush=True)
        if not plan:
            print("没有可执行的步骤。", file=sys.stderr)
            return 2

    failed = []
    for name, args in plan:
        if run(name, args):
            failed.append(name)

    print("\n" + "=" * 44)
    print(f"pipeline done: {len(plan) - len(failed)}/{len(plan)} steps ok")
    if failed:
        print("failed steps: " + ", ".join(failed))
    print("=" * 44)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
