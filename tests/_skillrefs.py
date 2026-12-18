"""技能正文里「引用的指令」的抽取口径（测试与判准共用）。

下游项目没有方法仓的 scripts/，所以技能只有在它引用的每个脚本在下游项目里都解析得到时，
才算「核心、可下发」。抽取口径：围栏代码块与行内反引号里出现的脚本名
（*.py / *.sh / ./ledger），去掉「执行语境」小节（那一节就是在说 scripts/ 属于方法仓）。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

TOKEN = re.compile(r"[\w./$\-{}]*[\w\-]+\.(?:py|sh)\b|\./ledger\b")


# registry 示例里这些键的值是被治理项目自己的文件路径，不是命令
REGISTRY_PATH_KEYS = ("impl", "tests", "src", "test_records", "hints")
_JSON_FENCE = re.compile(r"```json[ \t]*\n(.*?)```", re.S | re.I)


def _strip_registry_paths(obj):
    if isinstance(obj, dict):
        return {k: ("" if k in REGISTRY_PATH_KEYS else _strip_registry_paths(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_strip_registry_paths(v) for v in obj]
    return obj


def _json_fence_body(m: "re.Match[str]") -> str:
    """json 围栏：只排除 registry 的项目文件路径键；其余内容（含 governance/ 工具、.sh）照常检查。"""
    body = m.group(1)
    try:
        data = json.loads(body)
    except ValueError:
        return body  # 不是合法 JSON：不豁免任何东西
    return "\n".join(re.findall(r'"([^"\n]*)"', json.dumps(_strip_registry_paths(data), ensure_ascii=False)))


def referenced_commands(text: str) -> list[str]:
    text = re.sub(r"## 执行语境.*?(?=\n## )", "", text, flags=re.S)
    jspans = [_json_fence_body(m) for m in _JSON_FENCE.finditer(text)]
    text = _JSON_FENCE.sub("", text)
    spans = jspans + re.findall(r"```[\w-]*\n(.*?)```", text, re.S)
    spans += re.findall(r"`([^`\n]+)`", re.sub(r"```[\w-]*\n.*?```", "", text, flags=re.S))
    found: set[str] = set()
    for span in spans:
        for line in span.splitlines():
            line = re.sub(r"(^|\s)#.*$", "", line)
            found |= set(TOKEN.findall(line))
    # 示例里的测试文件路径不是指令
    return sorted(t for t in found if "/test_" not in t and not t.startswith("test_")
                  and not t.startswith("tests/"))


def resolves(project: Path, token: str, method_repo: Path | None = None) -> bool:
    """下游项目里能不能解析到：下游 governance/ 里的副本，或方法仓里「对下游也能跑」的脚本。

    方法仓脚本按安装时记录的方法仓路径（method_repo）用绝对路径调用；不是任何 scripts/
    文件都算——只有 _skill_scope.DOWNSTREAM_CALLABLE 里的才算（check.sh 之类只服务方法仓）。
    """
    from _skill_scope import DOWNSTREAM_CALLABLE
    if token == "./ledger":
        return (project / "ledger").is_file()
    rel = token.lstrip("./")
    if (project / rel).is_file() or (
            "/" not in token and (project / "governance" / token).is_file()):
        return True
    name = Path(token).name
    if method_repo is not None and name.rsplit(".", 1)[0] in DOWNSTREAM_CALLABLE:
        return (Path(method_repo) / "scripts" / name).is_file()
    return False
