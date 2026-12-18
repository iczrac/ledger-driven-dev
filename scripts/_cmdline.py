"""脚本印给人看的「可照抄命令」的唯一生成点：方法仓绝对路径 + shlex.quote。

修复提示、下一步、hint／fix 里要印出调用方法仓脚本的命令，一律用 ``method_cmd``，不要在别处拼
``python3 …/scripts/X.py``：路径含空格、批准人名含引号都靠这里统一处理（tests/adoption 里有结构测试
守着：scripts/ 下其它文件不得用 f-string 拼这种命令）。
"""
from __future__ import annotations

import shlex
from pathlib import Path

METHOD_ROOT = Path(__file__).resolve().parents[1]


def quote(value) -> str:
    return shlex.quote(str(value))


def method_cmd(script: str, *args, method_repo: Path | str | None = None,
               interpreter: str = "python3") -> str:
    """``python3 <方法仓>/scripts/<script>.py <args…>``，路径与每个参数都 shlex.quote。"""
    base = Path(method_repo).resolve() if method_repo else METHOD_ROOT
    path = base / "scripts" / f"{script.removesuffix('.py')}.py"
    return " ".join([interpreter, quote(path), *(quote(a) for a in args)])
