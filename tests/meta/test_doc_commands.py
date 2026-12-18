"""主题文档与 README 代码块里的命令必须跑得通：脚本在、子命令与参数在 --help 里。"""
MODULE_ID = "meta"
import re
import shlex
import subprocess
import sys
import unittest
from functools import lru_cache
from pathlib import Path

from _base import ROOT

COMMAND = re.compile(r"\b(python3|bash)\s+((?:scripts|governance)/[\w./-]+\.(?:py|sh))(.*)")


def doc_files() -> list[Path]:
    return [ROOT / "README.md", *sorted((ROOT / "docs").glob("0*.md"))]


def commands(text: str) -> list[tuple[str, str, list[str]]]:
    """代码围栏内的命令：(解释器, 脚本, 参数)。处理续行、行尾注释与 [可选] 括号。"""
    found, fenced, buffer = [], False, ""
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced, buffer = not fenced, ""
            continue
        if not fenced:
            continue
        if line.endswith("\\"):
            buffer += line[:-1] + " "
            continue
        buffer, full = "", buffer + line
        for segment in re.split(r"&&|;", full):
            match = COMMAND.search(segment)
            if match:
                rest = re.sub(r"(^|\s)#.*$", "", match.group(3))
                rest = re.split(r"[|)]|>\s", re.sub(r"\[([^\]]*)\]", r"\1", rest))[0]
                rest = re.sub(r"<[^>]*>", "X", rest)
                found.append((match.group(1), match.group(2), shlex.split(rest)))
    return found


@lru_cache(maxsize=None)
def help_text(interpreter: str, script: str, *sub: str) -> str:
    exe = sys.executable if interpreter == "python3" else interpreter
    proc = subprocess.run([exe, str(ROOT / script), *sub, "--help"], cwd=ROOT,
                          capture_output=True, text=True, timeout=60)
    return proc.stdout if proc.returncode == 0 else ""


def options(text: str) -> dict[str, bool]:
    """--help 里登记的长参数 → 是否带值。"""
    found: dict[str, bool] = {}
    for flag, value in re.findall(r"(?<![\w-])(--[a-z][\w-]*)(?:[ =]([A-Z{][\w{},.-]*))?", text):
        found[flag] = found.get(flag, False) or bool(value)
    return found


def choices(text: str) -> set[str]:
    """positional arguments 段里的 {a,b,c}（子命令或动作）。"""
    section = text.split("positional arguments:", 1)
    if len(section) != 2:
        return set()
    body = re.split(r"\n(?:options|optional arguments):", section[1])[0]
    return {c.strip() for group in re.findall(r"\{([^}]*)\}", body) for c in group.split(",")}


def problems(interpreter: str, script: str, args: list[str]) -> list[str]:
    if not (ROOT / script).is_file():
        return [f"脚本不存在：{script}"]
    top = help_text(interpreter, script)
    if not top:
        return [f"{script} --help 执行失败"]
    known, allowed, bad, sub, i = options(top), choices(top), [], None, 0
    while i < len(args):
        token = args[i]
        if token.startswith("--"):
            flag, _, inline = token.partition("=")
            if flag not in known:
                bad.append(f"{script} 没有参数 {flag}")
            elif known[flag] and not inline:
                i += 1
        elif sub is None and allowed:
            if token not in allowed:
                bad.append(f"{script} 没有子命令 {token}")
                break
            sub = token
            extra = help_text(interpreter, script, sub)
            known = {**known, **options(extra)}
        i += 1
    return bad


class DocCommandsTest(unittest.TestCase):
    def test_every_documented_command_is_real(self):
        total = 0
        for path in doc_files():
            for interpreter, script, args in commands(path.read_text(encoding="utf-8")):
                total += 1
                with self.subTest(doc=path.name, command=" ".join([script, *args])):
                    self.assertEqual(problems(interpreter, script, args), [])
        self.assertGreaterEqual(total, 45, "抽取器漏抽：item 118 人工比对过 45 条以上")

    def test_checker_rejects_wrong_script_subcommand_and_flag(self):
        sample = ("```bash\n"
                  "python3 scripts/no_such.py --json\n"
                  "python3 scripts/upgrade.py --target P explode\n"
                  "python3 scripts/upgrade.py --target P plan --no-such-flag\n"
                  "python3 scripts/agent_gateway.py --target P request \\\n  --bogus 1\n"
                  "```\n")
        found = [p for c in commands(sample) for p in problems(*c)]
        self.assertEqual(len(found), 4, found)


if __name__ == "__main__":
    unittest.main()
