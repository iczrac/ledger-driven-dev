#!/usr/bin/env python3
"""逐条串行跑用例，列出哪些用例写过仓库（含「建了又删」「改了又还原」）。

并行跑用例的前提是没有用例写真仓。判据是每条用例前后比对文件的 (mtime_ns, size)
与目录（含仓库根）的 mtime_ns：建删文件只会留下目录 mtime 的变化。

用法：python3 tests/tools/find_repo_writers.py [仓库根] [--only 子串]
退出码：0 无写入；1 有写入。
"""
from __future__ import annotations

import argparse
import io
import os
import sys
import unittest
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__"}


def snapshot(root: Path) -> dict:
    out = {".": os.lstat(root).st_mtime_ns}
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in dirs + files:
            path = os.path.join(base, name)
            try:
                st = os.lstat(path)
            except OSError:
                continue
            out[os.path.relpath(path, root)] = (st.st_mtime_ns,
                                                st.st_size if name in files else None)
    for rel in (".git/index", ".git/packed-refs", ".git/refs"):
        try:
            out[rel] = os.lstat(root / rel).st_mtime_ns
        except OSError:
            pass
    return out


def changed(before: dict, after: dict) -> list[str]:
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("root", nargs="?", default=Path(__file__).resolve().parents[2])
    ap.add_argument("--only", default="", help="只跑 id 含此子串的用例")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    os.chdir(root)
    sys.path.insert(0, str(root / "scripts"))
    import run_tests

    suite, errors = run_tests._load([root / "tests"], "test_*.py", root)
    writers = ran = 0
    for case in list(run_tests._leaves(suite)):
        if args.only not in case.id():
            continue
        ran += 1
        before = snapshot(root)
        unittest.TextTestRunner(stream=io.StringIO()).run(unittest.TestSuite([case]))
        paths = changed(before, snapshot(root))
        if paths:
            writers += 1
            print(f"WRITER {case.id()} {paths[:5]}", flush=True)
    print(f"ran={ran} writers={writers} load_errors={len(errors)}")
    return 1 if writers or errors or not ran else 0


if __name__ == "__main__":
    raise SystemExit(main())
