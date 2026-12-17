"""测试公共夹具：全部在临时目录操作现场生成的样本项目，绝不污染真实账本。"""
from __future__ import annotations

import atexit
import json
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "templates" / "build_capability_model.py"
VERIFIER = ROOT / "templates" / "verify_ledger.py"

for extra in (ROOT / "scripts", ROOT / "templates", ROOT / "tests"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from board_path import resolve as board_resolve  # noqa: E402
from _sample import REL as SAMPLE_REL, sample_project  # noqa: E402


@lru_cache(maxsize=None)
def private_repo() -> Path:
    """本进程专用的仓库副本（含 .git）：要改仓内文件的用例改它，绝不改真仓。

    并行跑用例时，改真仓再还原会被别的进程读到，甚至把改过的内容当原稿存回。
    用例仍须自行还原（同一进程内后续用例共用这份副本）。
    """
    td = tempfile.mkdtemp(prefix="ldd-private-repo-")
    atexit.register(shutil.rmtree, td, ignore_errors=True)
    dst = Path(td) / ROOT.name
    shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(".ledger-upgrade", "__pycache__"))
    return dst


def existing_board(gov: Path) -> Path:
    """测试注入用：取治理目录里实际存在的看板，不依赖当前检出目录名。

    生产解析器按「项目目录名 + .html」给规范名（GitHub slug 是一等身份），
    这是对的；但把方法仓拷到 ``/tmp/q`` 做隔离验证时目录名变了，文件却仍叫
    ``ledger-driven-dev.html``。测试要验的是看板内容，不是检出目录名。
    """
    resolved = board_resolve(gov)
    if resolved.is_file():
        return resolved
    candidates = sorted(p for p in Path(gov).glob("*.html") if p.is_file())
    if len(candidates) == 1:
        return candidates[0]
    raise FileNotFoundError(f"治理目录下看板不唯一或缺失：{gov} · {candidates}")


def declared_check_count() -> int:
    """从验证器 verify() 的 add() 调用点派生条数，避免测试手抄 32/34。"""
    import ast
    tree = ast.parse(VERIFIER.read_text(encoding="utf-8"))
    fn = next(n for n in tree.body
              if isinstance(n, ast.FunctionDef) and n.name == "verify")
    return len({c.args[0].value for c in ast.walk(fn)
                if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
                and c.func.id == "add" and c.args
                and isinstance(c.args[0], ast.Constant)
                and isinstance(c.args[0].value, str)})


def load_ledger() -> dict:
    """样本项目的账本（只读）。"""
    return json.loads((sample_project() / "governance" / "DECISION_LEDGER.json").read_text())


def copy_sample(tmp: Path) -> Path:
    """把样本项目复制到 ``tmp/projects/sample-project``，返回项目目录。"""
    dst = Path(tmp) / SAMPLE_REL
    shutil.copytree(sample_project(), dst, ignore=shutil.ignore_patterns("__pycache__"))
    return dst


@contextmanager
def sample_copy():
    """复制完整样本项目到临时目录，yield (tmp_root, ledger, registry, board)。"""
    with __import__("tempfile").TemporaryDirectory() as td:
        tmp = Path(td)
        gov = copy_sample(tmp) / "governance"
        yield tmp, gov / "DECISION_LEDGER.json", gov / "registry.json", board_resolve(gov)


def run_generator(root: Path, ledger: Path, registry: Path, board: Path,
                  dry: bool = False, allow_regress: bool = True) -> subprocess.CompletedProcess:
    """行为探针默认绕过不降级门禁：fixture 账本的 level 是历史值，重算会回落，
    但这些测试测的是证据分层/历史/生命周期行为，不是测不降级（后者由
    test_registry2 / acceptance L5-L6 专门覆盖）。
    """
    cmd = [sys.executable, str(GENERATOR), "--root", str(root),
           "--registry", str(registry), "--ledger", str(ledger), "--board", str(board)]
    if dry:
        cmd.append("--dry-run")
    if allow_regress:
        cmd.append("--allow-regress")
    return subprocess.run(cmd, capture_output=True, text=True)


def run_verify(root: Path, ledger: Path, registry: Path,
               board: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(VERIFIER), "--root", str(root),
         "--registry", str(registry), "--ledger", str(ledger),
         "--board", str(board), "--json"],
        capture_output=True, text=True,
    )


def state_signature(ledger_path: Path) -> tuple:
    d = json.loads(ledger_path.read_text())
    return (
        len(d["history"]["events"]),
        d["history"]["events"][-1]["fingerprint_after"],
        tuple(sorted(c["id"] for c in d["lessons"]["candidates"])),
        tuple(t["code"] for t in d["capability_model"]["next_queue"]),
    )
