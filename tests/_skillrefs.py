"""技能正文里「引用的指令」的抽取口径（测试与判准共用）。

下游项目没有方法仓的 scripts/，所以技能只有在它引用的每个脚本在下游项目里都解析得到时，
才算「核心、可下发」。抽取口径：围栏代码块与行内反引号里出现的脚本名
（*.py / *.sh / ./ledger），去掉「执行语境」小节（那一节就是在说 scripts/ 属于方法仓）。
"""
from __future__ import annotations

import re
from pathlib import Path

TOKEN = re.compile(r"[\w./$\-{}]*[\w\-]+\.(?:py|sh)\b|\./ledger\b")


def referenced_commands(text: str) -> list[str]:
    text = re.sub(r"## 执行语境.*?(?=\n## )", "", text, flags=re.S)
    spans = re.findall(r"```[\w-]*\n(.*?)```", text, re.S)
    spans += re.findall(r"`([^`\n]+)`", re.sub(r"```[\w-]*\n.*?```", "", text, flags=re.S))
    found: set[str] = set()
    for span in spans:
        for line in span.splitlines():
            line = re.sub(r"(^|\s)#.*$", "", line)
            found |= set(TOKEN.findall(line))
    return sorted(found)


def resolves(project: Path, token: str) -> bool:
    """下游项目里能不能找到：按项目根相对路径，或裸文件名在 governance/ 下。"""
    if token == "./ledger":
        return (project / "ledger").is_file()
    rel = token.lstrip("./")
    return (project / rel).is_file() or (
        "/" not in token and (project / "governance" / token).is_file())
