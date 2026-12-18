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

INTERPRETER = r'(?:python3?(?:\.\d+)?|"?\$\{?PY\}?"?|bash|sh)'
COMMAND = re.compile(rf'(?:^|[\s"(`])({INTERPRETER})\s+((?:scripts|governance)/[\w./-]+\.(?:py|sh))\b(.*)')
ANY_INVOCATION = re.compile(rf'(?:^|[\s"(`])({INTERPRETER})\s+(?:scripts|governance)/')


def doc_files() -> list[Path]:
    return [ROOT / "README.md", *sorted((ROOT / "docs").glob("0*.md"))]


def logical_lines(text: str) -> list[str]:
    """围栏代码里的每条命令（先逐行去注释再接续行）与正文里的行内反引号片段。"""
    lines, fenced, buffer = [], False, ""
    for raw in text.splitlines():
        if raw.lstrip().startswith("```"):
            fenced, buffer = not fenced, ""
            continue
        if not fenced:
            lines += re.findall(r"`([^`\n]+)`", raw)
            continue
        body = re.sub(r"(^|\s)#.*$", "", raw).rstrip()
        if not body.strip() and buffer:
            continue  # 续行中间的注释行不打断命令
        if body.endswith("\\"):
            buffer += body[:-1] + " "
        else:
            lines.append(buffer + body)
            buffer = ""
    return lines


def commands(text: str) -> list[tuple[str, str, list[str]]]:
    """(解释器, 脚本, 参数)。处理续行、行尾注释、[可选] 括号与 <占位>。"""
    found = []
    for line in logical_lines(text):
        for segment in re.split(r"&&|;|\|\|", line):
            match = COMMAND.search(segment)
            if match:
                rest = re.sub(r"\[([^\]]*)\]", r"\1", match.group(3))
                rest = re.split(r"[|)]|>\s", rest)[0]
                rest = re.sub(r"<[^>]*>", "X", rest)
                interpreter = "bash" if match.group(1) in ("bash", "sh") else "python3"
                found.append((interpreter, match.group(2), shlex.split(rest)))
    return found


def unextracted(text: str) -> list[str]:
    """看起来是调用脚本、却没被抽出来的行：抽取器漏抓的哨兵。"""
    return [line for line in logical_lines(text)
            if ANY_INVOCATION.search(line) and not commands(f"```\n{line}\n```")]


@lru_cache(maxsize=None)
def help_text(interpreter: str, script: str, *sub: str) -> str:
    if script.endswith(".sh"):
        # shell 入口不带统一的 --help（finalize.sh 会把它当批准人真去收口），所以绝不执行；
        # 只认它自己声明的参数：用法说明行、case 分支、与 $arg／$1 的比较。
        flags: set[str] = set()
        for line in (ROOT / script).read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if re.search(r"用法|[Uu]sage|^\s*(echo|printf)\b.*\s{2,}--[a-z]", text):
                flags |= set(re.findall(r"--[a-z][\w-]*", text))
            if re.match(r"^(--[\w-]+\|?)+\)", text):
                flags |= set(re.findall(r"--[a-z][\w-]*", text.split(")")[0]))
            flags |= set(re.findall(r'\[\s+"?\$(?:arg|1|\{?[A-Za-z_]+\}?)"?\s+=+\s+"(--[a-z][\w-]*)"', text))
        return "\n".join(f"  {flag}" for flag in sorted(flags))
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
    if not top and not script.endswith(".sh"):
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

    def test_extractor_sees_every_invocation_form(self):
        forms = {
            "python3": "```bash\npython3 scripts/work_panel.py --target P check\n```",
            "python": "```bash\npython scripts/work_panel.py --target P check\n```",
            "versioned": "```bash\npython3.11 scripts/work_panel.py --target P check\n```",
            "$PY": "```bash\n$PY scripts/work_panel.py --target P check\n```",
            '"$PY"': '```bash\n"$PY" scripts/work_panel.py --target P check\n```',
            "bash": "```bash\nbash scripts/check.sh --fast\n```",
            "inline": "先跑 `python3.12 scripts/work_panel.py --target P check`。",
            "inline bash": "收口 `bash scripts/finalize.sh <批准人>`。",
            "after &&": "```bash\ncd P && python3 scripts/work_panel.py --target P check\n```",
        }
        for name, text in forms.items():
            with self.subTest(form=name):
                found = commands(text)
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0][1].startswith("scripts/"))
                self.assertEqual(unextracted(text), [])

    def test_comment_line_inside_continuation_keeps_later_arguments(self):
        text = ("```bash\npython3 scripts/agent_gateway.py --target P request \\\n"
                "  # 先 dry-run\n  --agent ci-agent \\\n  --action claim --bogus 1\n```")
        (_, script, args), = commands(text)
        self.assertEqual(args, ["--target", "P", "request", "--agent", "ci-agent",
                                "--action", "claim", "--bogus", "1"])
        self.assertEqual(len(problems("python3", script, args)), 1, "--bogus 排在注释行之后也要被抓到")

    def test_trailing_comment_is_not_an_argument(self):
        (_, _, args), = commands("```bash\npython3 scripts/upgrade.py --target P plan --json   # 只读\n```")
        self.assertEqual(args, ["--target", "P", "plan", "--json"])

    def test_inline_commands_in_the_real_docs_are_checked(self):
        seen = {(path.name, script) for path in doc_files()
                for _, script, _ in commands(path.read_text(encoding="utf-8"))}
        self.assertIn(("README.md", "scripts/check.sh"), seen)
        self.assertIn(("03-证据与可信.md", "scripts/finalize.sh"), seen)

    def test_nothing_that_looks_like_an_invocation_is_missed(self):
        for path in doc_files():
            with self.subTest(doc=path.name):
                self.assertEqual(unextracted(path.read_text(encoding="utf-8")), [])

    def test_shell_flags_come_from_usage_or_argument_parsing_only(self):
        self.assertEqual(problems("bash", "scripts/check.sh", ["--fast"]), [])
        self.assertEqual(problems("bash", "scripts/check.sh", ["--strict"]), [])
        self.assertEqual(problems("bash", "scripts/check.sh", ["--only-doc-lifecycle"]), [])
        self.assertEqual(len(problems("bash", "scripts/check.sh", ["--bogus"])), 1)
        # --target 只出现在 finalize.sh 调别的脚本的命令行里，不是它自己的参数
        self.assertEqual(len(problems("bash", "scripts/finalize.sh", ["--target", "."])), 1)
        self.assertEqual(problems("bash", "scripts/finalize.sh", ["Julia"]), [])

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
