#!/usr/bin/env python3
"""用标准库跑测试，产出机器可读证据报告（供生成器判定 verified 级证据）。

设计原则
--------
1. 零依赖：只用 unittest，报告是纯 JSON。
2. 证据可追溯：报告含每个用例的模块/类名、状态、耗时、运行时间戳。
3. 源码绑定：报告含测试文件的内容摘要，生成器据此判断证据是否对**当前**源码有效。

用法
----
    python3 scripts/run_tests.py --dir tests --out governance/test_report.json
    python3 scripts/run_tests.py --dir tests --out report.json --label unit
    python3 scripts/run_tests.py --dir tests --out report.json --jobs auto

并行（--jobs，或环境变量 LEDGER_TEST_JOBS；缺省 1＝串行）
    用例分派到独立的工作进程；带 setUpClass / setUpModule 的整组一起跑。
    任何用例没跑到、或工作进程异常退出，都记入 load_errors，报告判红。
    只适合彼此不共享可写状态的测试集，因此须显式开启。

报告格式
--------
    {
      "schema": "ledger-test-report/1",
      "label": "unit",
      "generated_at": "YYYY-MM-DD HH:MM HKT",
      "method_version": "2.30.0",
      "env": {"python": "...", "os": "...", "git_sha": "...",
              "dependencies": [], "bytecode_writes_disabled": true},
      "test_dir": "tests",
      "command": "unittest discover -s tests",
      "summary": {"total": 30, "passed": 30, "failed": 0, "errors": 0, "skipped": 0},
      "cases": [
        {"id": "tests.test_x.TestY.test_z", "file": "tests/test_x.py",
         "status": "pass|fail|error|skip", "seconds": 0.001}
         // expectedFailure 记 skip 加 "expected_failure": true（已知失败不算通过证据）；
         // unexpectedSuccess 记 fail 加 "unexpected_success": true。
      ],
      "overall": "pass|fail",
      "evidence_binding": {
        "algorithm": "sha256-files-v1",
        "inputs": [{"path": "tests/test_x.py", "sha256": "..."}],
        "source_digest": "16位摘要"
      }
    }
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
import hashlib
import io
import json
import multiprocessing
import os
import platform
import subprocess
import sys
import time
import unittest
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path


def parse_test_dirs(raw: str | list[str] | tuple[str, ...]) -> list[Path]:
    """把 --dir 的值解析成目录列表：逗号分隔、去空白、保序去重。

    A2（反向回流）：升级流程在 monorepo 根用 `--dir tests,projects/*/tests`
    一类多目录时，旧实现把整串当单个目录 → 0 用例空报告覆盖权威报告。
    这里统一为一个契约函数：命令行、测试、调用方共用同一解析口径。
    """
    if isinstance(raw, (list, tuple)):
        parts = [str(x) for x in raw]
    else:
        parts = str(raw).split(",")
    out: list[Path] = []
    seen: set[str] = set()
    for p in parts:
        s = p.strip()
        if not s or s in seen:
            continue
        seen.add(s)
        out.append(Path(s))
    return out


def _third_party() -> set[str]:
    """本进程已导入的第三方顶层模块名。"""
    std = set(getattr(sys, "stdlib_module_names", ()))
    deps: set[str] = set()
    for name, mod in list(sys.modules.items()):
        top = name.split(".")[0]
        if not top or top.startswith("_") or top in std:
            continue
        loc = str(getattr(mod, "__file__", "") or "")
        if "site-packages" in loc or "dist-packages" in loc:
            deps.add(top)
    return deps


def _env_fingerprint(root: Path) -> dict:
    """同一份报告来自何种环境：Python / OS / git sha / 第三方依赖清单。

    只收可复算、可比对的事实；不收机器名、用户名与绝对路径，避免报告把
    本机隐私写进账本。git sha 是溯源信息（报告通常在提交前生成，故与当前
    HEAD 天然可能不同），门禁不要求它相等，只要求它存在且是 40 位十六进制。
    """
    try:
        cp = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root,
                            capture_output=True, text=True, timeout=10)
        sha = cp.stdout.strip() if cp.returncode == 0 else "unknown"
    except (OSError, subprocess.SubprocessError):
        sha = "unknown"
    deps = _third_party()
    return {
        "python": platform.python_version(),
        "os": platform.platform(),
        "git_sha": sha,
        "dependencies": sorted(deps),
        "dependency_policy": "stdlib-only" if not deps else "third-party-present",
        "bytecode_writes_disabled": bool(sys.dont_write_bytecode),
    }


def _method_version(root: Path) -> str | None:
    """方法版本只从 upgrade.py 的 AST 读取，不 import、不抄第二份常量。"""
    import ast
    for cand in (root / "scripts" / "upgrade.py", root / "upgrade.py"):
        if not cand.is_file():
            continue
        try:
            tree = ast.parse(cand.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        for node in tree.body:
            if isinstance(node, ast.Assign):
                targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
                val = node.value
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                targets = [node.target.id]
                val = node.value
            else:
                continue
            if "METHOD_VERSION" in targets and isinstance(val, ast.Constant):
                return str(val.value)
    return None


class _Recorder(unittest.TextTestResult):
    """在标准 runner 之上记录每个用例的结构化结果。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cases: list[dict] = []
        self._start = 0.0

    def startTest(self, test):
        self._start = time.monotonic()
        super().startTest(test)

    def _case(self, test, status: str) -> dict:
        if isinstance(test, unittest.TestCase):
            mod = getattr(test, "__class__", type(test))
            full = f"{mod.__module__}.{mod.__name__}.{test._testMethodName}"
            raw_file = self._test_filename(test)
        else:  # 模块／类级夹具出错或跳过：unittest 给的是占位对象，没有用例名
            full = test.id()  # 例如 "setUpClass (模块.类)"
            raw_file = self._fixture_filename(full)
        return {
            "id": full,
            "file": raw_file,
            "status": status,
            "seconds": round(time.monotonic() - self._start, 6),
        }

    @staticmethod
    def _fixture_filename(description: str) -> str:
        name = description.partition("(")[2].rstrip(")")
        mod = sys.modules.get(name) or sys.modules.get(name.rpartition(".")[0])
        return str(getattr(mod, "__file__", ""))

    @staticmethod
    def _test_filename(test) -> str:
        fn = getattr(test, "__file__", None)
        if fn:
            return str(fn)
        cls = type(test)
        mod = __import__(cls.__module__, fromlist=["__file__"])
        return str(getattr(mod, "__file__", ""))

    def addSuccess(self, test):
        self.cases.append(self._case(test, "pass"))
        super().addSuccess(test)

    def _red(self, test, status: str, err) -> dict:
        """失败/出错用例带上摘要信息（回溯尾部），CI 判红时才查得到是哪个用例、为什么。"""
        row = self._case(test, status)
        text = self._exc_info_to_string(err, test).strip()
        row["message"] = text[-1500:] if len(text) > 1500 else text
        return row

    def addFailure(self, test, err):
        self.cases.append(self._red(test, "fail", err))
        super().addFailure(test, err)

    def addError(self, test, err):
        self.cases.append(self._red(test, "error", err))
        super().addError(test, err)

    def addSubTest(self, test, subtest, err):
        # 子测试失败时 addSuccess/addFailure 都不会被调用；不在这里记，
        # 报告就会漏掉失败、整份判绿。同一用例只记一条，error 盖过 fail。
        if err is not None:
            status = "fail" if issubclass(err[0], test.failureException) else "error"
            row = self._red(test, status, err)
            prev = next((c for c in self.cases if c["id"] == row["id"]), None)
            if prev is None:
                self.cases.append(row)
            elif status == "error":
                prev["status"] = status
        super().addSubTest(test, subtest, err)

    def addSkip(self, test, reason):
        self.cases.append(self._case(test, "skip"))
        super().addSkip(test, reason)

    def addExpectedFailure(self, test, err):
        self.cases.append(dict(self._case(test, "skip"), expected_failure=True))
        super().addExpectedFailure(test, err)

    def addUnexpectedSuccess(self, test):
        self.cases.append(dict(self._case(test, "fail"), unexpected_success=True))
        super().addUnexpectedSuccess(test)


def _load(test_dirs: list[Path], pattern: str,
          top_dir: Path) -> tuple[unittest.TestSuite, list[str]]:
    """配置 import 环境并加载用例；主进程与并行工作进程共用同一口径。"""
    # 测试自密封：本进程与所有子进程都不写 .pyc。快照类测试用文件系统
    # 前后对比判「零写入」，导入时悄悄生成的 __pycache__ 会把它误判成写入。
    sys.dont_write_bytecode = True
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    # 保证 top_dir 在 sys.path：测试常用「from src.xxx import ...」这类项目根导入
    import importlib.util
    # 注入 import 根与测试目录本身：前者支持「from src.xxx」，后者支持「from _base」
    inject = [top_dir]
    for d in test_dirs:
        inject.extend((d, d.parent))
    for p in inject:
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))

    # 不用 discover：它对无 __init__.py 的目录/嵌套 tests/ 目录行为不一致。
    # 直接扫描文件 + importlib 加载，稳定且能捕获每个文件的导入错误。
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    load_errors: list[str] = []
    # 多目录合并：每个目录独立扫描，路径去重（重叠目录不重复加载同一用例）。
    discovered: dict[str, Path] = {}
    for d in test_dirs:
        for path in d.rglob(pattern):
            discovered.setdefault(str(path.resolve()), path)
    for path in sorted(discovered.values(), key=lambda p: str(p.resolve())):
        # 不要用內建 hash():它有 PYTHONHASHSEED 隨機化，會讓每次證據報告的 case id
        # 整批漂移。用路徑的 sha256 前 4 位，跨行程穩定、仍靈活處理同名檔案。
        # 雜湊的是「相對 import 根的 POSIX 路徑」而不是絕對路徑：絕對路徑隨
        # checkout 位置變（本機 /Volumes/... vs CI /home/runner/...），case id 整批
        # 漂移，已提交的測試記錄在別的機器上就對不上當前報告（2026-12-16 CI 判紅根因）。
        try:
            id_key = path.resolve().relative_to(top_dir).as_posix()
        except ValueError:
            id_key = path.name
        mod_name = f"_lld_{path.stem}_{hashlib.sha256(id_key.encode()).hexdigest()[:4]}"
        try:
            spec = importlib.util.spec_from_file_location(mod_name, path)
            if spec is None or spec.loader is None:
                load_errors.append(f"{path}: no spec")
                continue
            module = importlib.util.module_from_spec(spec)
            sys.modules[mod_name] = module
            spec.loader.exec_module(module)
            suite.addTests(loader.loadTestsFromModule(module))
        except Exception as exc:  # 导入失败也计入报告，避免"0 用例假通过"
            load_errors.append(f"{path}: {type(exc).__name__}: {exc}")

    return suite, load_errors


JOBS_ENV = "LEDGER_TEST_JOBS"
_WORKER_UNITS: list[list[unittest.TestCase]] = []


def _leaves(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _leaves(item)
        else:
            yield item


def _units(suite: unittest.TestSuite) -> list[list[unittest.TestCase]]:
    """并行分派单位：默认一个用例；有类级 / 模块级夹具的整组不拆。"""
    grouped: dict = {}
    for index, case in enumerate(_leaves(suite)):
        cls = type(case)
        mod = sys.modules.get(cls.__module__)
        if hasattr(mod, "setUpModule") or hasattr(mod, "tearDownModule"):
            key = cls.__module__
        elif any(getattr(cls, name).__func__ is not getattr(unittest.TestCase, name).__func__
                 for name in ("setUpClass", "tearDownClass")):
            key = (cls.__module__, cls.__qualname__)
        else:
            key = index
        grouped.setdefault(key, []).append(case)
    return list(grouped.values())


def _worker_init(test_dirs: list[Path], pattern: str, top_dir: Path) -> None:
    os.environ.pop(JOBS_ENV, None)
    suite, _ = _load(test_dirs, pattern, top_dir)  # 加载错误由主进程记录
    _WORKER_UNITS[:] = _units(suite)


def _worker_run(index: int) -> tuple[list[str], int, list[dict], set[str]]:
    # 本进程加载到的用例可能比主进程少（某模块只在这里导入失败）：
    # 越界按空单位跑，让主进程的 ID 核对点名缺了谁。
    unit = _WORKER_UNITS[index] if index < len(_WORKER_UNITS) else []
    ids = [case.id() for case in unit]  # TestSuite 跑完会丢掉用例引用
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0,
                                     resultclass=_Recorder)
    result = runner.run(unittest.TestSuite(unit))
    return ids, result.testsRun, result.cases, _third_party()


def _run_parallel(spec: tuple, units: list, jobs: int) -> tuple[list[dict], list[str], set[str]]:
    cases: list[dict] = []
    errors: list[str] = []
    deps: set[str] = set()
    with ProcessPoolExecutor(max_workers=jobs, mp_context=multiprocessing.get_context("spawn"),
                             initializer=_worker_init, initargs=spec) as pool:
        futures = [pool.submit(_worker_run, i) for i in range(len(units))]
        for unit, future in zip(units, futures):
            expected = [case.id() for case in unit]
            try:
                ids, ran, rows, seen = future.result()
            except Exception as exc:  # 进程崩溃 / 类夹具出错：不能当作没有这批用例
                errors.append(f"{expected[0]}: {type(exc).__name__}: {exc}")
                continue
            if ids != expected:
                missing = [i for i in expected if i not in ids]
                extra = [i for i in ids if i not in expected]
                errors.append(f"{expected[0]}: 并行执行不完整（缺少 {missing}；多出 {extra}）")
            elif ran != len(expected) and not any(
                    r["id"].startswith(("setUp", "tearDown")) for r in rows):  # 夹具出错已单独记录
                errors.append(f"{expected[0]}: 并行执行不完整（应跑 {len(expected)}，实跑 {ran}）")
            cases.extend(rows)
            deps |= seen
    return cases, errors, deps


def run(test_dir: Path | list[Path], pattern: str = "test_*.py",
        top_dir: Path | None = None, source_dirs: list[str] | None = None,
        jobs: int = 1) -> dict:
    """发现并运行测试，返回结构化报告。

    top_dir 是 import 根（测试里 from src.xxx 时的 src 所在目录）；默认取测试目录
    的父目录。它会被加入 sys.path，保证测试能按项目内的绝对导入正常加载。

    A2（反向回流）：test_dir 可为目录列表（多目录一次运行）；单目录保持向后兼容。
    """
    dirs = test_dir if isinstance(test_dir, (list, tuple)) else [test_dir]
    test_dirs = [Path(d).resolve() for d in dirs]
    # 兼容既有单目录调用方：top_dir 默认取首个测试目录的父目录。
    first_dir = test_dirs[0]
    top_dir = (top_dir or first_dir.parent).resolve()
    suite, load_errors = _load(test_dirs, pattern, top_dir)

    stream = io.StringIO()
    worker_deps: set[str] = set()
    if jobs > 1:
        units = _units(suite)
        cases, worker_errors, worker_deps = _run_parallel(
            (test_dirs, pattern, top_dir), units, jobs)
        load_errors.extend(worker_errors)
    else:
        runner = unittest.TextTestRunner(stream=stream, verbosity=0, resultclass=_Recorder)
        cases = runner.run(suite).cases  # type: ignore[attr-defined]
    counts = {"pass": 0, "fail": 0, "error": 0, "skip": 0}
    for c in cases:
        counts[c["status"]] = counts.get(c["status"], 0) + 1

    # 归一文件路径为仓库/项目根相对（若可判断）
    try:
        cwd = Path.cwd().resolve()
        for c in cases:
            if c["file"]:
                try:
                    c["file"] = str(Path(c["file"]).resolve().relative_to(cwd))
                except ValueError:
                    pass
    except Exception:
        pass

    overall = "pass" if (
        counts["fail"] == 0 and counts["error"] == 0 and not load_errors
        and counts["pass"] > 0
    ) else "fail"
    # test_dir 归一为相对 cwd，避免机器绝对路径泄露到分发的账本/报告
    def _display(d: Path) -> str:
        try:
            return str(d.relative_to(Path.cwd().resolve()))
        except ValueError:
            return d.name

    test_dir_display = ",".join(_display(d) for d in test_dirs)
    # 源码绑定摘要：把「这次通过」绑定到具体文件内容，而不是文件名或时间戳。
    # 生成器会在重跑时逐个重算；任一变化即判 stale，verified 自动回落 declared。
    # v2.20.0（B 项）：source_dirs 显式给出时一并绑定被测源码，口径对齐
    # work_panel import-report --source-dir；缺省仍只绑定测试，保持旧报告兼容。
    root = (top_dir or first_dir.parent).resolve()
    test_roots = {d.resolve() for d in test_dirs}
    scan_bases = list(test_dirs)
    for rel in source_dirs or []:
        base = root / rel
        if not base.is_dir():
            raise ValueError(f"源码绑定目录不存在：{rel}")
        scan_bases.append(base)
    digest_inputs: list[dict] = []
    seen_paths: set[str] = set()
    for base in scan_bases:
        is_test = base.resolve() in test_roots
        for path in base.rglob(pattern if is_test else "*"):
            if not path.is_file():
                continue
            if not is_test and path.suffix not in {
                    ".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java",
                    ".c", ".cc", ".cpp", ".h", ".hpp", ".cs", ".scala", ".sql"}:
                continue
            try:
                rel = path.resolve().relative_to(Path.cwd().resolve()).as_posix()
            except ValueError:
                rel = path.name
            if rel in seen_paths:
                continue
            seen_paths.add(rel)
            digest_inputs.append({"path": rel,
                                  "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    # A1（反向回流）：摘要必须与目录传入顺序无关。按 path 全局排序后再拼接，
    # 并对重叠目录去重（seen_paths 已保证同一 path 只入一次）。
    # 排序键必须是 parts 元组（与 rebuild_all.test_files / 既有不变量同源），
    # 不是字符串——病理路径 tests/a/ 与 tests/a-b/ 上两者顺序相反。
    digest_inputs.sort(key=lambda i: tuple(Path(i["path"]).parts))
    binding = {
        "algorithm": "sha256-files-v1",
        "inputs": digest_inputs,
        "source_digest": hashlib.sha256(
            "".join(f"{i['path']}:{i['sha256']}\n" for i in digest_inputs).encode()
        ).hexdigest()[:16],
    }
    env = _env_fingerprint(top_dir)
    if worker_deps - set(env["dependencies"]):
        env["dependencies"] = sorted(worker_deps | set(env["dependencies"]))
        env["dependency_policy"] = "third-party-present"
    return {
        "schema": "ledger-test-report/1",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M HKT"),
        "method_version": _method_version(top_dir),
        "env": env,
        "test_dir": test_dir_display,
        "command": f"unittest load from {','.join(d.name for d in test_dirs)}",
        "load_errors": load_errors,
        "summary": {
            "total": len(cases),
            "passed": counts["pass"],
            "failed": counts["fail"],
            "errors": counts["error"],
            "skipped": counts["skip"],
        },
        "cases": cases,
        "overall": overall,
        "raw_tail": stream.getvalue().strip().splitlines()[-5:],
        "evidence_binding": binding,
    }


_DISCOVER_PROBE = (
    "import sys, unittest\n"
    "try:\n"
    "    suite = unittest.TestLoader().discover(sys.argv[1], pattern=sys.argv[2],"
    " top_level_dir=sys.argv[3])\n"
    "except ImportError as exc:\n"
    "    print('IMPORT_ERROR ' + str(exc)); raise SystemExit(0)\n"
    "def walk(s):\n"
    "    for t in s:\n"
    "        if isinstance(t, unittest.TestSuite):\n"
    "            yield from walk(t)\n"
    "        else:\n"
    "            yield t\n"
    "items = list(walk(suite))\n"
    "bad = [t for t in items if type(t).__name__ == '_FailedTest']\n"
    "print('COUNT %d %d' % (len(items), len(bad)))\n")


def discover_crosscheck(test_dir: Path, pattern: str, total: int) -> str | None:
    """与标准 ``unittest discover -s <dir> -t .`` 的用例数交叉核对；不一致返回告警文本。

    run_tests 自带加载器更宽容（子目录缺 __init__.py 也能跑），别的工具与 CI 用标准口径，
    两边数字不同意味着有人会看到「ledger 说全过、标准命令却跑不起来」。
    """
    cwd = Path.cwd().resolve()
    try:
        rel = test_dir.resolve().relative_to(cwd).as_posix()
    except ValueError:
        return None
    cmd = f"python3 -m unittest discover -s {rel} -t ."
    proc = subprocess.run([sys.executable, "-c", _DISCOVER_PROBE, rel, pattern, "."],
                          capture_output=True, text=True, cwd=str(cwd))
    out = proc.stdout.strip().splitlines()[-1:] or [""]
    hint = ("常见原因：测试目录及其子目录缺 __init__.py；补上后两种口径的用例数应一致")
    if out[0].startswith("IMPORT_ERROR"):
        return (f"标准 `{cmd}` 无法加载（{out[0][13:]}），而 run_tests 报 {total} 个用例。{hint}")
    parts = out[0].split()
    if len(parts) != 3 or parts[0] != "COUNT":
        return None
    count, failed = int(parts[1]), int(parts[2])
    if count != total or failed:
        return (f"标准 `{cmd}` 发现 {count} 个用例（其中加载失败 {failed}），"
                f"run_tests 报 {total} 个。{hint}")
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default="tests", help="测试目录（默认 tests）")
    ap.add_argument("--top", help="import 根（测试里 from src.xxx 时的 src 所在目录，默认测试目录的父目录）")
    ap.add_argument("--pattern", default="test_*.py", help="用例文件模式")
    ap.add_argument("--source-dir", dest="source_dirs", default=None,
                    help="逗号分隔的源码绑定目录（如 src,tests）；缺省只绑定测试文件")
    ap.add_argument("--out", required=True, help="报告输出 JSON 路径")
    ap.add_argument("--label", default="unit", help="报告标签（如 unit/integration）")
    ap.add_argument("--no-discover-check", action="store_true",
                    help="不与标准 unittest discover 交叉核对用例数（方法仓自身另有双口径门禁，自动跳过）")
    ap.add_argument("--jobs", default=None,
                    help=f"并行进程数或 auto；缺省取环境变量 {JOBS_ENV}，再缺省 1（串行）")
    args = ap.parse_args()
    # 取走环境变量：用例里再起的子进程不该继承并行开关。
    env_jobs = os.environ.pop(JOBS_ENV, None)
    raw_jobs = str(args.jobs or env_jobs or "1")
    if raw_jobs == "auto":
        jobs = min(os.cpu_count() or 1, 8)
    elif raw_jobs.isdigit() and int(raw_jobs) >= 1:
        jobs = int(raw_jobs)
    else:
        print(f"[BLOCK] --jobs 只接受正整数或 auto：{raw_jobs}", file=sys.stderr)
        return 2

    source_dirs = ([d.strip() for d in args.source_dirs.split(",") if d.strip()]
                   if args.source_dirs else None)
    test_dirs = parse_test_dirs(args.dir)
    if not test_dirs:
        print("[BLOCK] --dir 未解析出任何测试目录", file=sys.stderr)
        return 2
    report = run(test_dirs, args.pattern,
                 top_dir=Path(args.top) if args.top else None,
                 source_dirs=source_dirs, jobs=jobs)
    report["label"] = args.label

    s = report["summary"]
    # A2（反向回流）：0 用例空报告不得覆盖权威报告。有两种情形都 fail-closed：
    # ① 整体判定失败（有 fail / error / 加载错误）；② 一个用例都没发现。
    # 后者在 monorepo 根误用 `--dir tests` 时最典型——旧实现写出 0 用例报告把
    # 上一版权威证据洗掉，只能靠 git 恢复。现在直接拒绝，且不触碰 out。
    if s["total"] == 0:
        print(f"[BLOCK] 0 用例空报告，拒绝写入 {args.out}（--dir={args.dir}）",
              file=sys.stderr)
        return 3
    # 注意：有 fail / error 的报告仍必须写盘——它们是验证器判定「实测失败」的
    # 事实源；fail-closed 只针对「一个用例都没发现」这种静默洗掉证据的情形。

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2))

    print(f"[{report['overall'].upper()}] {s['passed']}/{s['total']} passed "
          f"(fail={s['failed']} error={s['errors']} skip={s['skipped']})")
    if not args.no_discover_check and len(test_dirs) == 1 \
            and not (test_dirs[0] / "MODULES.json").is_file():
        warn = discover_crosscheck(test_dirs[0], args.pattern, s["total"])
        if warn:
            print(f"[WARN] {warn}")
    print(f"报告：{out} · 源码摘要 {report['evidence_binding']['source_digest']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
