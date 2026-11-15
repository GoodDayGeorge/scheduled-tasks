"""Daily pipeline: one code path for local runs and GitHub Actions.

The point is that there is no separate CI script. Both environments run
exactly these steps; only the environment differs, and each difference is
read from the environment rather than hard-coded per platform:

    secrets        config/notify.env locally, secrets.* in CI
    browser        opens the page locally, never in CI
    GitHub upload  publish.py locally; in CI the workflow pushes the repo
    dependencies   .pylib locally, pip install in CI

Usage:
    python qdii/pipeline.py              # full run, push enabled
    python qdii/pipeline.py --no-push    # collect and build only
    python qdii/pipeline.py --open       # open the page when done
    python qdii/pipeline.py --step pages # run a single step (debugging)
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
        # In CI the artifact ships as a commit from the workflow itself.
        # Running publish.py there would need a second token and could
        # race with that commit.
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
    push = "--no-push" not in argv
    open_page = "--open" in argv and not CI

    wanted = None
    if "--step" in argv:
        wanted = argv[argv.index("--step") + 1]

    plan = steps(push=push, open_page=open_page)
    if wanted:
        plan = [s for s in plan if s[0] == wanted]
        if not plan:
            names = ", ".join(n for n, _ in steps(push, open_page))
            print(f"unknown step {wanted!r}; choose from: {names}")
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
