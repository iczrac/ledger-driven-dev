"""下游项目端到端夹具：在临时目录里造一个「首次使用者」的小项目。

只用方法仓脚本 + 项目内 governance/ 副本，不碰真实账本；供 trial-01 摩擦点的
回归测试共用（init → 规划 → 实现 → 验证 → 收口）。
"""
from __future__ import annotations

import atexit
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
_TEMP: list[str] = []


def _cleanup() -> None:
    for p in _TEMP:
        shutil.rmtree(p, ignore_errors=True)


atexit.register(_cleanup)


def tmpdir(prefix: str = "ldd-down-") -> Path:
    d = tempfile.mkdtemp(prefix=prefix)
    _TEMP.append(d)
    return Path(d).resolve()


def run(script: Path | str, *args, cwd: Path | None = None,
        env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *map(str, args)],
                          capture_output=True, text=True, cwd=cwd, env=env)


def script(name: str) -> Path:
    return SCRIPTS / name


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), "-c", "user.email=t@t",
                           "-c", "user.name=t", *args],
                          capture_output=True, text=True)


def init_project(root: Path, code: str = "NOTES", name: str = "notes-cli",
                 *, mkdir: bool = True) -> subprocess.CompletedProcess:
    """跑 init_project；默认先建目录（init 自动建目录后可传 mkdir=False）。"""
    if mkdir:
        root.mkdir(parents=True, exist_ok=True)
    return run(script("init_project.py"), "--target", root, "--code", code,
               "--name", name)


def write_registry(root: Path, caps: list[dict], *, compact: bool = False) -> None:
    """把项目 registry 的 modules 换成给定能力点（compact=True 模拟「每 cap 一行」排版）。"""
    p = root / "governance" / "registry.json"
    reg = json.loads(p.read_text(encoding="utf-8"))
    reg["modules"] = [{"code": "CORE", "name": "core", "src": ["notes/"], "caps": caps}]
    reg["project"]["unit_test_dir"] = "tests"
    if compact:
        p.write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
    else:
        p.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")


CAPS = [
    {"name": "存储", "domain": "STORE", "impl": ["notes/store.py"],
     "tests": ["tests/unit/test_store.py"]},
    {"name": "搜索", "domain": "SEARCH", "impl": ["notes/search.py"],
     "tests": ["tests/unit/test_search.py"]},
]


def write_sources(root: Path) -> None:
    files = {
        "notes/__init__.py": "",
        "tests/__init__.py": "",
        "tests/unit/__init__.py": "",
        "notes/store.py": "def add(items, text):\n    return items + [text]\n",
        "notes/search.py": "def search(items, q):\n    return [i for i in items if q in i]\n",
        "tests/unit/test_store.py": (
            "import unittest\nfrom notes.store import add\n\n\n"
            "class T(unittest.TestCase):\n    def test_add(self):\n"
            "        self.assertEqual(add([], 'a'), ['a'])\n"),
        "tests/unit/test_search.py": (
            "import unittest\nfrom notes.search import search\n\n\n"
            "class T(unittest.TestCase):\n    def test_s(self):\n"
            "        self.assertEqual(search(['ab'], 'a'), ['ab'])\n"),
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


def planned_project(*, compact: bool = False, sources: bool = False) -> Path:
    """init + 声明两个能力点（不写实现，除非 sources=True），并 git 提交。"""
    root = tmpdir() / "notes-cli"
    proc = init_project(root)
    assert proc.returncode == 0, proc.stderr
    write_registry(root, CAPS, compact=compact)
    if sources:
        write_sources(root)
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    return root


def gov_run(root: Path, name: str, *args) -> subprocess.CompletedProcess:
    return run(root / "governance" / name, *args, cwd=root)


def generate(root: Path) -> subprocess.CompletedProcess:
    return gov_run(root, "build_capability_model.py", "--root", ".")


def verify(root: Path) -> tuple[int, list[str], str]:
    """返回 (退出码, 失败的检查 id 列表, 原始输出)。"""
    proc = gov_run(root, "verify_ledger.py", "--root", ".", "--strict")
    fails = [ln.split("—")[0].replace("[FAIL]", "").strip()
             for ln in proc.stdout.splitlines() if ln.startswith("[FAIL]")]
    return proc.returncode, fails, proc.stdout + proc.stderr


def ledger(root: Path) -> dict:
    return json.loads((root / "governance" / "DECISION_LEDGER.json")
                      .read_text(encoding="utf-8"))
