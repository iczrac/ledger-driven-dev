"""文档里的命令示例 ↔ 脚本的 argparse：抽取方法仓脚本的调用示例，逐条用真实解析器校验。

范围：方法仓 ``scripts/`` 下**所有**带 argparse 的脚本（自动发现，不用白名单）。
只校验「子指令存在、必填参数齐、没有未知参数」，不执行脚本：子进程里把
``ArgumentParser.parse_args`` 换成「解析成功就打标记并以 0 退出」的版本，解析失败走 argparse
自己的 exit 2。

抽取不丢弃任何东西：无法解析（引号不成对等）的示例记为失败，不会被悄悄跳过。唯一的排除规则很窄：
行内反引号里「只有脚本名、没有参数」且所在行含「照抄」的说明句（例如「不要照抄 python3 scripts/X.py」）。
"""
from __future__ import annotations

import re
import shlex
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARK = "LDD_PARSE_REACHED"


def argparse_scripts() -> list[str]:
    """方法仓 scripts/ 下所有带 argparse 的 .py（不含下划线开头的内部模块）。"""
    return sorted(p.stem for p in (ROOT / "scripts").glob("*.py")
                  if not p.name.startswith("_") and "argparse" in p.read_text(encoding="utf-8"))


SCRIPTS = tuple(argparse_scripts())
RUNNER = (
    "import argparse, runpy, sys\n"
    "orig = argparse.ArgumentParser.parse_args\n"
    "def patched(self, args=None, namespace=None):\n"
    "    orig(self, args, namespace)\n"
    "    sys.stderr.write('%s\\n')\n"
    "    raise SystemExit(0)\n"
    "argparse.ArgumentParser.parse_args = patched\n"
    "path = sys.argv[1]; sys.argv = [path] + sys.argv[2:]\n"
    "sys.path.insert(0, %r)\n"
    "runpy.run_path(path, run_name='__main__')\n" % (MARK, str(ROOT / "scripts")))

PY_TOKEN = re.compile(r"^(?:python[\d.]*|\$\{?PY(?:THON)?\}?|\"\$PY(?:THON)?\")$")
SEPARATORS = {";", "&&", "||", "|", "&", ")"}


@dataclass
class Example:
    src: str
    script: str
    args: list[str]
    error: str = ""      # 抽取阶段就无法解析：记为失败，不丢弃
    bare_note: bool = False  # 仅脚本名的说明句（窄规则排除）

    def label(self) -> str:
        return f"{self.src}: {self.script} {' '.join(self.args)[:90]}"


def _fill(text: str) -> str:
    text = text.replace("<人>", "alice")
    return re.sub(r"<[^<>\n]*>", "x", text)


def _tokens(line: str) -> list[str]:
    lex = shlex.shlex(line, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = "#"
    return list(lex)


def logical_lines(text: str) -> list[tuple[str, bool, str]]:
    """(行, 是否行内片段, 所在原文行)。围栏（``` 或 ~~~）与 4 空格缩进代码块里接续行合并，围栏末行以 \\ 结尾也会冲出去。"""
    out: list[tuple[str, bool, str]] = []
    fence = ""
    buf = ""
    prev_blank = True
    for raw in text.splitlines():
        stripped = raw.lstrip()
        m = re.match(r"(```|~~~)", stripped)
        if m:
            if buf:
                out.append((buf, False, buf))
                buf = ""
            fence = "" if fence == m.group(1) else (fence or m.group(1))
            prev_blank = False
            continue
        indented = bool(re.match(r"^( {4}|\t)\S", raw)) and not fence and prev_blank is not None
        code = bool(fence) or (indented and (prev_blank or buf))
        if not code:
            if buf:
                out.append((buf, False, buf))
                buf = ""
            out += [(s, True, raw) for s in re.findall(r"`([^`\n]+)`", raw)]
            prev_blank = not raw.strip()
            continue
        body = raw.rstrip()
        if body.endswith("\\"):
            buf += body[:-1] + " "
        else:
            out.append((buf + body, False, buf + body))
            buf = ""
        prev_blank = False
    if buf:
        out.append((buf, False, buf))
    return out


_CJK = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")


def cut_prose(line: str) -> str:
    """脚本运行时印出的提示：命令后面常跟中文说明。从第一个**引号外**的中日文字符或全角标点处截断。"""
    quote = ""
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif _CJK.match(ch):
            return line[:i]
    return line


def extract_output(text: str, src: str = "") -> list[Example]:
    """脚本运行时印出的提示命令（hint／fix／下一步）：逐行抽取，命令前的「修复：」之类前缀与命令后的说明都去掉。"""
    lines = []
    for ln in text.splitlines():
        m = re.search(r"((?:python[\d.]*)\s.*)", ln)
        lines.append(cut_prose(m.group(1)) if m else "")
    return extract("```\n" + "\n".join(lines) + "\n```", src)


def json_strings(obj) -> list[str]:
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            out += json_strings(v)
    elif isinstance(obj, list):
        for v in obj:
            out += json_strings(v)
    return out


def extract(text: str, src: str = "") -> list[Example]:
    found: list[Example] = []
    names = set(SCRIPTS)
    for line, inline, context in logical_lines(text):
        if not re.search(r"\.py\b", line):
            continue
        if line.lstrip().startswith("#"):  # 注释行里夹的示例（「# 或在下游：python3 …」）也要查
            m = re.search(r"((?:python[\d.]*|\$\{?PY\w*\}?)\s.*)", line)
            if not m:
                continue
            line = m.group(1)
        filled = _fill(line)
        try:
            toks = _tokens(filled)
        except ValueError as exc:
            hit = re.search(r"(?:scripts/|\bcd\b[^\n]*scripts[^\n]*&&\s*python[\d.]*\s+)(\w+)\.py", line)
            if hit and hit.group(1) in names:
                found.append(Example(src, hit.group(1), [], error=f"无法解析（{exc}）：{line.strip()[:80]}"))
            continue
        # 文档里用 [--flag] 标「可选」：去掉这层方括号再解析（不碰引号里的 JSON 数组）
        toks = [t[1:-1] if re.fullmatch(r"\[--[\w-]+\]", t) else t for t in toks]
        cd_scripts = False
        i = 0
        while i < len(toks):
            tok = toks[i]
            if tok == "cd" and i + 1 < len(toks) and toks[i + 1].rstrip("/").endswith("scripts"):
                cd_scripts = True
            if PY_TOKEN.match(tok) or tok.strip('"').lstrip("$") in ("PY", "PYTHON"):
                j = i + 1
                while j < len(toks) and toks[j].startswith("-") and toks[j] not in SEPARATORS:
                    j += 1
                if j < len(toks):
                    path = toks[j].strip('"')
                    m = re.search(r"(?:^|/)scripts/(\w+)\.py$", path) or (
                        re.fullmatch(r"(\w+)\.py", path) if cd_scripts else None)
                    if m and m.group(1) in names:
                        k = j + 1
                        while k < len(toks) and toks[k] not in SEPARATORS and not re.match(r"^\d?>", toks[k]):
                            k += 1
                        args = toks[j + 1:k]
                        bare = inline and not args and "照抄" in context
                        found.append(Example(src, m.group(1), args, bare_note=bare))
                        i = k
                        continue
            i += 1
    return found


def parse_problem(script: str, args: list[str]) -> str:
    """空串表示解析通过；否则返回 argparse 的错误信息。"""
    proc = subprocess.run(
        [sys.executable, "-c", RUNNER, str(ROOT / "scripts" / f"{script}.py"), *args],
        capture_output=True, text=True, cwd=ROOT, timeout=60)
    if proc.returncode == 0:
        if MARK in proc.stderr or any(a in ("-h", "--help") for a in args):
            return ""
        return "没有走到参数解析（脚本在解析前就退出了）"
    return (proc.stderr.strip().splitlines() or ["退出码 %d" % proc.returncode])[-1]


def check_all(examples: list[Example]) -> list[str]:
    """逐条校验，返回问题清单（抽取失败、解析失败都算）。"""
    todo = [e for e in examples if not e.error and not e.bare_note]
    seen: dict[tuple, str] = {}
    keys = sorted({(e.script, tuple(e.args)) for e in todo})
    with ThreadPoolExecutor(max_workers=8) as pool:
        for key, err in zip(keys, pool.map(lambda k: parse_problem(k[0], list(k[1])), keys)):
            seen[key] = err
    problems = [f"{e.label()} → {e.error}" for e in examples if e.error]
    problems += [f"{e.label()} → {seen[(e.script, tuple(e.args))][:110]}"
                 for e in todo if seen[(e.script, tuple(e.args))]]
    return problems


def crude_mentions(text: str) -> set[str]:
    """独立于抽取器的粗扫：哪些脚本在文本里以「python… NAME.py」形式被调用过。"""
    names = set(SCRIPTS)
    return {m.group(1) for m in re.finditer(
        r"(?:python[\d.]*|\$\{?PY\w*\}?)\s[^\n]*?scripts/(\w+)\.py\b", text) if m.group(1) in names}
