"""脚本印给人看的「可照抄命令」的唯一生成点：方法仓绝对路径 + shlex.quote。

修复提示、下一步、hint／fix 里要印出调用方法仓脚本的命令，一律用 ``method_cmd``，不要在别处拼
``python3 …/scripts/X.py``：路径含空格、批准人名含引号都靠这里统一处理（tests/adoption 里有结构测试
守着：scripts/ 下其它文件不得用 f-string 拼这种命令）。
"""
from __future__ import annotations

import re
import shlex
from pathlib import Path

METHOD_ROOT = Path(__file__).resolve().parents[1]


# 印出的命令里的解释器：PYTHON 没设时回落到 python3（直接 `$PYTHON x.py` 会把 .py 当可执行文件跑，得到 126）
PY_REF = '"${PYTHON:-python3}"'


def quote(value) -> str:
    return shlex.quote(str(value))


def method_cmd(script: str, *args, method_repo: Path | str | None = None,
               interpreter: str = PY_REF) -> str:
    """``"${PYTHON:-python3}" <方法仓>/scripts/<script>.py <args…>``，路径与每个参数都 shlex.quote。

    解释器写 ``"${PYTHON:-python3}"``（引号要带），和 README、init 印出的步骤一致：先 ``export PYTHON=<≥3.10 的解释器>``。"""
    base = Path(method_repo).resolve() if method_repo else METHOD_ROOT
    path = base / "scripts" / f"{script.removesuffix('.py')}.py"
    return " ".join([interpreter, quote(path), *(quote(a) for a in args)])


_REL_SCRIPT = re.compile(r"(?<![\w/.\-])scripts/(\w+)\.py\b")


def absolutize(command: str, method_repo: Path | str | None = None) -> str:
    """把一条印给人看的命令里相对的 ``scripts/X.py`` 换成方法仓的绝对路径（带 shlex.quote）。

    升级流程的步骤清单（PRE/POST_UPGRADE）保持字面量，因为别处按 AST 数步数；输出给人的时候
    才过这里，所以印出来的命令都能在任何目录照抄。
    """
    base = Path(method_repo).resolve() if method_repo else METHOD_ROOT
    out = _REL_SCRIPT.sub(lambda m: quote(base / "scripts" / f"{m.group(1)}.py"), command)
    return re.sub(r"(?<![\w$./\"-])python3(?=\s)", lambda m: PY_REF, out)
