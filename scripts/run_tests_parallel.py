#!/usr/bin/env python3
"""平行跑本仓测试：一个模块一个子行程，结果口径对齐 ``unittest discover``。

和 ``run_tests.py`` 的分工：那一支产出证据报告（按用例分派）；这一支只回答
「全部用例过不过」，给本机提交前和门禁用，不写任何文件。

    python3 scripts/run_tests_parallel.py [--dir tests] [--jobs N]

退出码：0 全过；1 有失败、错误，或一条测试都没跑到。
"""
from __future__ import annotations

import sys as _sys  # ldd-pycheck：入口版本检查（tests/adoption 逐脚本核对）
if _sys.version_info < (3, 10):
    import os as _os
    _found = {}
    for _d in _os.environ.get("PATH", "").split(_os.pathsep):
        try:
            _names = _os.listdir(_d)
        except OSError:
            continue
        for _f in _names:
            _v = _f[8:]
            if (_f.startswith("python3.") and _v.isdigit() and int(_v) >= 10
                    and _os.access(_os.path.join(_d, _f), _os.X_OK)):
                _found.setdefault(int(_v), _os.path.join(_d, _f))
    _alts = [_found[_k] for _k in sorted(_found, reverse=True)]
    _sys.stderr.write(
        "[python] FAIL: 需要 Python ≥ 3.10，当前 %d.%d（%s）。%s用环境变量指定解释器："
        "PYTHON=<解释器路径>，并用它运行本脚本（例如 $PYTHON %s ...）。\n"
        % (_sys.version_info[0], _sys.version_info[1], _sys.executable,
           ("本机找得到：" + "、".join(_alts) + "。") if _alts else "", __file__))
    raise SystemExit(2)

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# 不能和别的模块同时跑的模块 → 理由。排在平行部分之后逐个依序跑。
SERIAL: dict[str, str] = {}

# 子行程做的事等同 ``python -m unittest <模块>``（测试目录放进 sys.path，和 discover 一样），
# 只多一步把计数写成 JSON，免得从混着测试输出的文字里猜。
_CHILD = """
import json, sys, unittest
sys.path.insert(0, sys.argv[1])
suite = unittest.defaultTestLoader.loadTestsFromName(sys.argv[2])
result = unittest.TextTestRunner(warnings="default").run(suite)
with open(sys.argv[3], "w") as fh:
    json.dump({"ran": result.testsRun, "failures": len(result.failures),
               "errors": len(result.errors), "skipped": len(result.skipped),
               "expected_failures": len(result.expectedFailures),
               "unexpected_successes": len(result.unexpectedSuccesses),
               "ok": result.wasSuccessful()}, fh)
"""
COUNTS = ("ran", "failures", "errors", "skipped", "expected_failures", "unexpected_successes")
TAIL_CHARS = 4000


def discover_modules(test_dir: Path) -> list[str]:
    """``discover`` 会载入的模块：``test*.py``，且到测试目录为止每层都是套件包。"""
    out = []
    for path in sorted(Path(test_dir).rglob("test*.py")):
        rel = path.relative_to(test_dir)
        parents = [Path(test_dir).joinpath(*rel.parts[:i]) for i in range(1, len(rel.parts))]
        if all((p / "__init__.py").is_file() for p in parents):
            out.append(".".join(rel.with_suffix("").parts))
    return out


def run_module(name: str, test_dir: Path, cwd: Path, scratch: Path) -> dict:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.pop("LEDGER_TEST_JOBS", None)  # 用例里再起的执行器不该继承并行开关
    out = scratch / f"{name}.json"
    start = time.monotonic()
    proc = subprocess.run([sys.executable, "-c", _CHILD, str(test_dir), name, str(out)],
                          cwd=cwd, env=env, capture_output=True, text=True, errors="replace")
    seconds = time.monotonic() - start
    try:
        counts = json.loads(out.read_text())
    except (OSError, ValueError):  # 子行程没走到写结果：崩溃或自行退出
        counts = {**dict.fromkeys(COUNTS, 0), "errors": 1, "ok": False}
    return {"module": name, "seconds": seconds, "returncode": proc.returncode,
            "output": (proc.stdout + proc.stderr)[-TAIL_CHARS:], **counts}


def run(test_dir: Path, jobs: int, serial: dict | None = None, cwd: Path | None = None) -> dict:
    test_dir = Path(test_dir).resolve()
    cwd = Path(cwd or Path.cwd())
    serial = SERIAL if serial is None else serial
    modules = discover_modules(test_dir)
    # 大档案大多较慢，先派出去，尾巴比较短。
    size = {m: (test_dir / (m.replace(".", "/") + ".py")).stat().st_size for m in modules}
    together = sorted((m for m in modules if m not in serial), key=lambda m: -size[m])
    alone = [m for m in modules if m in serial]
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="ldd-partest-") as td:
        def one(name):
            return run_module(name, test_dir, cwd, Path(td))
        with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
            results = list(pool.map(one, together))
        results += [one(name) for name in alone]
    totals = {key: sum(r[key] for r in results) for key in COUNTS}
    return {"modules": results, "seconds": time.monotonic() - start, "jobs": jobs, **totals,
            "ok": totals["ran"] > 0 and all(r["ok"] for r in results)}


def render(report: dict) -> str:
    lines = []
    for r in report["modules"]:
        if not r["ok"]:
            crashed = f"（子行程退出码 {r['returncode']}，没走到结果）" if r["returncode"] else ""
            lines += [f"===== {r['module']}{crashed}", r["output"].rstrip()]
    lines.append("最慢的 10 个模块：")
    for r in sorted(report["modules"], key=lambda r: -r["seconds"])[:10]:
        lines.append(f"  {r['seconds']:7.1f}s  {r['module']}")
    lines.append(f"Ran {report['ran']} tests in {report['seconds']:.1f}s"
                 f"（{len(report['modules'])} 模块，jobs={report['jobs']}）")
    names = (("failures", "failures"), ("errors", "errors"), ("skipped", "skipped"),
             ("expected_failures", "expected failures"),
             ("unexpected_successes", "unexpected successes"))
    detail = ", ".join(f"{label}={report[key]}" for key, label in names if report[key])
    verdict = "OK" if report["ok"] else "FAILED"
    lines.append(f"{verdict} ({detail})" if detail else verdict)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default="tests", help="测试目录（默认 tests）")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="同时跑几个模块（默认 CPU 数）")
    args = ap.parse_args(argv)
    if args.jobs < 1 or not Path(args.dir).is_dir():
        ap.error("--jobs 要是正整数，--dir 要是存在的目录")
    report = run(Path(args.dir), args.jobs)
    print(render(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
