"""文档里的命令示例 ↔ 脚本的 argparse：抽取方法仓脚本的调用示例，逐条用真实解析器校验。

范围：方法仓 ``scripts/`` 下**所有**带 argparse 的脚本（自动发现，不用白名单）。
只校验「子指令存在、必填参数齐、没有未知参数」，不执行脚本：子进程里把
``ArgumentParser.parse_args`` 换成「解析成功就打标记并以 0 退出」的版本，解析失败走 argparse
自己的 exit 2。

格式约定（docs/03「文档命令格式约定」）——不从散文里猜命令，不符合约定就判失败，不跳过：
  · 可照抄执行的方法仓脚本命令只放在 ```bash／```sh 围栏里，一行一条，续行只用行尾 \\，
    围栏内只放命令和整行 # 注释（注释里不得夹命令示例）；
  · 围栏外（散文、行内反引号、<code>、缩进块、~~~ 围栏、其它语言围栏）出现「解释器＋脚本」或「脚本＋参数」
    一律失败；唯一例外：行内反引号里只有脚本名、没有任何参数（用来提到脚本名称）；
  · 围栏内按 shell 解析：# 只在词首才是注释，重定向与 |、&&、;、|| 之后的部分剥掉；解析不了就失败。
"""
from __future__ import annotations

import json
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
# 两个 runner 的开头：默认拒绝一切写入与子进程。解析拦截一旦失效（脚本换了解析方法，或根本
# 不经 argparse），脚本也写不出任何东西。抛 BaseException，脚本里的 except Exception 吞不掉。
GUARD = (
    "import os, sys\n"
    "sys.dont_write_bytecode = True\n"
    "class Refused(BaseException): pass\n"
    "def guard(event, args, w=os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):\n"
    "    if event == 'open':\n"
    "        path, mode, flags = args\n"
    "        if path == os.devnull or not (isinstance(flags, int) and flags & w):\n"
    "            return\n"
    "    elif event not in ('os.rename', 'os.remove', 'os.rmdir', 'os.mkdir', 'os.truncate',\n"
    "                       'os.link', 'os.symlink', 'os.chmod', 'shutil.rmtree',\n"
    "                       'subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn',\n"
    "                       'os.spawn', 'os.fork', 'os.forkpty'):\n"
    "        return\n"
    "    raise Refused('文档示例框架拒绝：%s %r' % (event, args[:1]))\n"
    "sys.addaudithook(guard)\n")
RUNNER = GUARD + (
    "import argparse, runpy\n"
    "orig = argparse.ArgumentParser.parse_args\n"
    "def patched(self, args=None, namespace=None):\n"
    "    orig(self, args, namespace)\n"
    "    sys.stderr.write('%s\\n')\n"
    "    raise SystemExit(0)\n"
    "argparse.ArgumentParser.parse_args = patched\n"
    "path = sys.argv[1]; sys.argv = [path] + sys.argv[2:]\n"
    "sys.path.insert(0, %r)\n"
    "runpy.run_path(path, run_name='__main__')\n" % (MARK, str(ROOT / "scripts")))


def parse_problem(script: str, args: list[str], root: Path = ROOT) -> str:
    """空串表示解析通过；否则返回 argparse 的错误信息。root 只给框架自身的测试换目录。"""
    proc = subprocess.run(
        [sys.executable, "-c", RUNNER, str(root / "scripts" / f"{script}.py"), *args],
        capture_output=True, text=True, cwd=root, timeout=60)
    if proc.returncode == 0:
        if MARK in proc.stderr or any(a in ("-h", "--help") for a in args):
            return ""
        return "没有走到参数解析（脚本在解析前就退出了）"
    return (proc.stderr.strip().splitlines() or ["退出码 %d" % proc.returncode])[-1]



@dataclass
class Call:
    src: str
    script: str
    args: list[str]
    line: int = 0

    def label(self) -> str:
        return f"{self.src}:{self.line}: {self.script} {' '.join(self.args)[:90]}"


# ------------------------------------------------------------------ shell 词法
class ShellError(ValueError):
    pass


def lex(line: str) -> tuple[list[tuple[str, str]], bool]:
    """像 shell 一样切词。返回 ([(kind, text)], 是否出现了词首注释)。

    kind：w 普通词（引号已脱）；op 分隔符（; && || | & ( )）。重定向（2>/dev/null、2>&1、&>、<、>>）
    连同目标词一起剥掉，不会混进参数。# 只在词首、引号外才算注释。引号不成对抛 ShellError。
    """
    out: list[tuple[str, str]] = []
    cur: list[str] = []
    started = False
    quoted = False
    skip_next_word = False
    comment = False
    i, n = 0, len(line)

    def flush():
        nonlocal cur, started, quoted, skip_next_word
        if started:
            if skip_next_word:
                skip_next_word = False
            else:
                out.append(("w", "".join(cur)))
        cur, started, quoted = [], False, False

    while i < n:
        c = line[i]
        if c in " \t":
            flush(); i += 1
        elif c == "\\":
            if i + 1 >= n:
                raise ShellError("行尾孤立的反斜杠")
            cur.append(line[i + 1]); started = quoted = True; i += 2
        elif c == "'":
            j = line.find("'", i + 1)
            if j < 0:
                raise ShellError("单引号不成对")
            cur.append(line[i + 1:j]); started = quoted = True; i = j + 1
        elif c == '"':
            j = i + 1
            buf: list[str] = []
            while j < n and line[j] != '"':
                if line[j] == "\\" and j + 1 < n and line[j + 1] in '"\\$`':
                    buf.append(line[j + 1]); j += 2
                else:
                    buf.append(line[j]); j += 1
            if j >= n:
                raise ShellError("双引号不成对")
            cur.append("".join(buf)); started = quoted = True; i = j + 1
        elif c == "#" and not started:
            comment = True
            break
        elif c in ";|&<>()":
            if c in "<>" and started and not quoted and "".join(cur).isdigit():
                cur, started = [], False  # 2>/dev/null 里的 fd 数字
            else:
                flush()
            if c == "&" and line[i:i + 2] == "&&":
                out.append(("op", "&&")); i += 2
            elif c == "&" and line[i:i + 2] == "&>":
                i += 2
                while i < n and line[i] == ">":
                    i += 1
                skip_next_word = True
            elif c == "&":
                out.append(("op", "&")); i += 1
            elif c == "|":
                i += 2 if line[i:i + 2] in ("||", "|&") else 1
                out.append(("op", "||" if line[i - 2:i] == "||" else "|"))
            elif c == ";":
                out.append(("op", ";")); i += 1
            elif c in "()":
                out.append(("op", c)); i += 1
            else:  # 重定向 < > >> >& <<
                j = i
                while j < n and line[j] in "<>&|":
                    j += 1
                i = j
                skip_next_word = True
        else:
            cur.append(c); started = True; i += 1
    flush()
    return out, comment


def segments(tokens: list[tuple[str, str]]) -> list[list[str]]:
    segs: list[list[str]] = [[]]
    for kind, text in tokens:
        if kind == "op":
            segs.append([])
        else:
            segs[-1].append(text)
    return [s for s in segs if s]


VALUE_OPTS = {"-X", "-W", "-Q"}
UV_VALUE_OPTS = {"--with", "--python", "-p", "--project", "--directory", "--env-file", "--extra"}
ENV_ASSIGN = re.compile(r"^[A-Za-z_]\w*=")
INTERP = re.compile(r"^(?:.*/)?(?:python|pypy)[\d.]*$")
# 解释器占位：$PYTHON / ${PY} / "${PYTHON:-python3}"（后者是脚本与文档印出的标准写法）
ENV_INTERP = re.compile(r"^(?:\"?\$\{PYTHON:-[\w.]+\}\"?|\$\{?PY(?:THON)?\}?)$")
# 合法的命令前缀：不影响「后面是不是脚本调用」
PREFIX_WORDS = {"time", "nohup", "exec", "command", "!", "{", "$", "if", "then", "else", "elif",
                "do", "while", "until"}


def strip_prefix(words: list[str]) -> list[str]:
    """去掉 shell 提示符、env 赋值、time／nohup／env -u X、if／then／do 等合法前缀。"""
    words = list(words)
    while words:
        w = words[0]
        if ENV_ASSIGN.match(w) or w in PREFIX_WORDS:
            words.pop(0)
        elif w == "env":
            words.pop(0)
            while words and (words[0].startswith("-") or ENV_ASSIGN.match(words[0])):
                opt = words.pop(0)
                if opt in ("-u", "-C", "-S") and words:
                    words.pop(0)  # 带值的选项：env -u X
        else:
            break
    return words


def call_of(seg: list[str], cd_scripts: bool) -> tuple[str, list[str]] | None:
    words = strip_prefix(seg)
    if not words:
        return None
    names = set(SCRIPTS)
    first = words[0]
    j = None
    if first == "uv" and len(words) > 1 and words[1] == "run":
        j = 2
        while j < len(words) and words[j].startswith("-"):
            j += 2 if words[j] in UV_VALUE_OPTS else 1
        if j < len(words) and INTERP.match(words[j]):
            j += 1
    elif first == "py" and len(words) > 1 and re.fullmatch(r"-[\d.]+", words[1]):
        j = 2
    elif INTERP.match(first) or ENV_INTERP.match(first):
        j = 1
    if j is not None:
        while j < len(words) and words[j].startswith("-") and len(words[j]) > 1:
            if words[j] in ("-m", "-c"):
                return None
            j += 2 if words[j] in VALUE_OPTS else 1
        if j >= len(words):
            return None
        path, rest = words[j], words[j + 1:]
    else:
        path, rest = first, words[1:]
        if not re.search(r"(?:^|/)[\w-]+\.py$", path):
            return None
    m = re.search(r"(?:^|/)scripts/(\w+)\.py$", path) or (
        re.fullmatch(r"(?:\./)?(\w+)\.py", path) if cd_scripts else None)
    if m and m.group(1) in names:
        return m.group(1), rest
    return None


def calls_in_line(line: str) -> tuple[list[tuple[str, list[str]]], bool]:
    """一行（已合并续行）里所有方法仓脚本调用；第二个返回值＝行内是否带词首注释。"""
    tokens, comment = lex(_fill(line))
    cd_scripts = False
    found: list[tuple[str, list[str]]] = []
    for seg in segments(tokens):
        if seg[0] == "cd" and len(seg) > 1 and seg[1].rstrip("/").endswith("scripts"):
            cd_scripts = True
            continue
        hit = call_of(seg, cd_scripts)
        if hit:
            found.append(hit)
    return found, comment


def _fill(text: str) -> str:
    text = text.replace("<人>", "alice")
    return re.sub(r"<[^<>\n]*>", "x", text)


# ------------------------------------------------------------------ 文档分析
FENCE = re.compile(r"^\s*(`{3,}|~{3,})\s*([\w+-]*)\s*$")
# 只认方法仓的 scripts/NAME.py（或紧跟解释器的裸 NAME.py）；governance/ 下的项目内副本不在此列。
INTERP_CALL = re.compile(
    r"(?:\b(?:python|pypy)[\d.]*|\bpy\s+-[\d.]+|\buv\s+run(?:\s+--?[\w-]+(?:\s+(?!python|pypy)[^\s-]\S*)?)*(?:\s+python[\d.]*)?"
    r"|(?:\"?\$\{PYTHON:-[\w.]+\}\"?|\$\{?PY\w*\}?)|[^\s`\"']*/(?:python|pypy)[\d.]*)\s+(?:-\S+\s+(?:(?<=-X )\S+\s+|(?<=-W )\S+\s+)?)*"
    r"(?:[^\s`\"']*/scripts/|scripts/|(?![^\s`\"']*/))(\w+)\.py\b")
FLAG_AFTER = re.compile(
    r"(?:^|[\s`(（\"'])(?:(?:[^\s`\"']*/)?scripts/)?(\w+)\.py[`\"']?\s+-{1,2}[A-Za-z]")
SPAN = re.compile(r"`([^`\n]+)`|<code>(.*?)</code>")
HINT = "改成放进 ```bash 围栏（一行一条，续行用行尾 \\）；只提到脚本名时写 `scripts/X.py`，不带参数"


HISTORY_MARK = "<!-- cmd-format: history -->"


HISTORY_FILES = ("RELEASE_CHECKLIST.md",)


def scan_text(text: str, src: str = "") -> str:
    """历史发版记录不改写：只对 RELEASE_CHECKLIST.md、且标记**独占一行**时，标记行之后的内容不纳入扫描
    （比照 CHANGELOG、docs/archive）。其它文件里哪怕行内引用了标记原文也不生效。"""
    if Path(src).name not in HISTORY_FILES:
        return text
    lines = text.splitlines(keepends=True)
    for i, ln in enumerate(lines):
        if ln.strip() == HISTORY_MARK:
            return "".join(lines[:i])
    return text


def marker_on_its_own_line(text: str) -> bool:
    return any(ln.strip() == HISTORY_MARK for ln in text.splitlines())


SUBS_RUNNER = GUARD + (
    "import argparse, json, runpy\n"
    "def patched(self, args=None, namespace=None):\n"
    "    names = []\n"
    "    for a in self._actions:\n"
    "        if not a.option_strings and a.choices:\n"
    "            names += [str(c) for c in a.choices]\n"
    "    sys.stderr.write('LDD_SUBS=' + json.dumps(names) + '\\n')\n"
    "    raise SystemExit(0)\n"
    "argparse.ArgumentParser.parse_args = patched\n"
    "path = sys.argv[1]; sys.argv = [path]\n"
    "sys.path.insert(0, %r)\n"
    "runpy.run_path(path, run_name='__main__')\n" % str(ROOT / "scripts"))
_SUBS: dict[str, frozenset[str]] = {}


def _load_subs(script: str, root: Path = ROOT) -> frozenset[str]:
    proc = subprocess.run([sys.executable, "-c", SUBS_RUNNER, str(root / "scripts" / f"{script}.py")],
                          capture_output=True, text=True, cwd=root, timeout=60)
    for ln in proc.stderr.splitlines():
        if ln.startswith("LDD_SUBS="):
            return frozenset(json.loads(ln[len("LDD_SUBS="):]))
    tail = (proc.stderr.strip().splitlines() or ["退出码 %d" % proc.returncode])[-1]
    raise AssertionError(f"{script}.py 没有走到参数解析，拿不到子命令：{tail}")


def subcommands(script: str) -> frozenset[str]:
    """脚本自己的解析器里的子命令名／位置参数候选值（运行解析器取得，不手写清单）。"""
    if not _SUBS:
        with ThreadPoolExecutor(max_workers=8) as pool:
            for name, subs in zip(SCRIPTS, pool.map(_load_subs, SCRIPTS)):
                _SUBS[name] = subs
    return _SUBS.get(script, frozenset())


SUB_AFTER = re.compile(
    r"(?:^|[\s`(（\"'])(?:(?:[^\s`\"']*/)?scripts/)?(\w+)\.py[`\"']?\s+`?([A-Za-z][\w-]*)")


def sub_after_hits(line: str) -> list[str]:
    """「X.py＋该脚本 argparse 的子命令名」：返回命中的脚本名。"""
    hits = []
    for m in SUB_AFTER.finditer(line):
        if m.group(1) in SCRIPTS and m.group(2) in subcommands(m.group(1)):
            hits.append(m.group(1))
    return hits


def analyze(text: str, src: str = "") -> tuple[list[Call], list[str]]:
    """按格式约定分析一份文档：返回 (围栏内抽到的调用, 违反约定的问题)。"""
    names = set(SCRIPTS)
    text = scan_text(text, src)
    calls: list[Call] = []
    problems: list[str] = []
    in_bash = False
    other_fence = ""
    buf, buf_start = "", 0
    outside: list[tuple[int, str]] = []
    for no, raw in enumerate(text.splitlines(), 1):
        m = FENCE.match(raw)
        if m and not other_fence:
            mark, lang = m.group(1), m.group(2).lower()
            if in_bash:
                if buf:
                    problems.append(f"{src}:{buf_start}: 围栏末行以反斜杠结尾，续行没有收尾")
                    buf = ""
                in_bash = False
            elif mark.startswith("`") and lang in ("bash", "sh"):
                in_bash = True
            else:
                other_fence = mark[0]
                outside.append((no, raw))
            continue
        if other_fence and m and m.group(1)[0] == other_fence and not m.group(2):
            other_fence = ""
            outside.append((no, raw))
            continue
        if not in_bash:
            outside.append((no, raw))
            continue
        body = raw.rstrip()
        if not body.strip():
            continue
        if not buf:
            buf_start = no
        if body.endswith("\\"):
            buf += body[:-1] + " "
            continue
        logical, buf = buf + body, ""
        if logical.lstrip().startswith("#"):
            if re.search(r"(?:python[\d.]*|(?:\"?\$\{PYTHON:-[\w.]+\}\"?|\$\{?PY\w*\}?))\s[^\n]*scripts/(\w+)\.py|\b(\w+)\.py\s+-{1,2}[A-Za-z]",
                         logical):
                found = INTERP_CALL.search(logical) or FLAG_AFTER.search(logical)
                if found and found.group(1) in names:
                    problems.append(f"{src}:{buf_start}: 围栏内注释里夹了命令示例，注释只写说明；{HINT}")
            continue
        try:
            found, comment = calls_in_line(logical)
        except ShellError as exc:
            if re.search(r"\.py\b", logical):
                problems.append(f"{src}:{buf_start}: 无法按 shell 解析（{exc}）：{logical.strip()[:70]}")
            continue
        if found and comment:
            problems.append(f"{src}:{buf_start}: 命令行尾带了注释；注释请单独成行：{logical.strip()[:70]}")
        for script, args in found:
            calls.append(Call(src, script, args, buf_start))
    if buf:
        problems.append(f"{src}:{buf_start}: 围栏末行以反斜杠结尾，续行没有收尾")
    for no, raw in outside:
        probs = _outside_problems(raw, names)
        problems += [f"{src}:{no}: {p}；{HINT}" for p in probs]
    return calls, problems


def _outside_problems(line: str, names: set[str]) -> list[str]:
    out = []
    hit = INTERP_CALL.search(line)
    if hit and hit.group(1) in names:
        out.append(f"围栏外出现「解释器＋脚本」：{hit.group(0)[:60]}")
    for m in FLAG_AFTER.finditer(line):
        if m.group(1) in names:
            out.append(f"围栏外出现「脚本＋参数」：{m.group(0).strip()[:60]}")
    for name in sub_after_hits(line):
        out.append(f"围栏外出现「脚本＋子命令」：{name}.py 后面紧跟它自己的子命令")
    for sp in SPAN.finditer(line):
        inner = (sp.group(1) or sp.group(2) or "").strip()
        m = re.match(r"^(?:(?:[^\s]*/)?scripts/)?(\w+)\.py(\s+\S.*)$", inner)
        if m and m.group(1) in names:
            out.append(f"行内代码里的脚本带了参数：`{inner[:60]}`")
    return out


def analyze_output(text: str, src: str = "") -> list[Call]:
    """脚本运行时印出的提示：逐行抽取，命令前的「修复：」之类前缀与命令后的说明都去掉。"""
    calls: list[Call] = []
    for no, ln in enumerate(text.splitlines(), 1):
        m = re.search(r"((?:python[\d.]*|(?:\"?\$\{PYTHON:-[\w.]+\}\"?|\$\{?PY\w*\}?))\s.*)", ln)
        if not m:
            continue
        try:
            found, _ = calls_in_line(cut_prose(_fill(m.group(1))).rstrip("` "))
        except ShellError:
            if re.search(r"scripts/(\w+)\.py", ln) and re.search(r"scripts/(\w+)\.py", ln).group(1) in SCRIPTS:
                calls.append(Call(src, "?", [f"无法解析：{ln.strip()[:70]}"], no))
            continue
        calls += [Call(src, s, a, no) for s, a in found]
    return calls


_CJK = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")


def cut_prose(line: str) -> str:
    """从第一个**引号外**的中日文字符或全角标点处截断（运行时提示命令后面常跟中文说明）。"""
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


def crude_counts(text: str, src: str = "") -> dict[str, int]:
    """独立于抽取器的粗扫：每个脚本以「解释器＋脚本」或「脚本＋参数」形式被调用的行数（围栏内外都数）。"""
    names = set(SCRIPTS)
    counts: dict[str, int] = {}
    for line in scan_text(text, src).splitlines():
        per: dict[str, int] = {}
        for rx in (INTERP_CALL, FLAG_AFTER):
            here: dict[str, int] = {}
            for m in rx.finditer(line):
                if m.group(1) in names:
                    here[m.group(1)] = here.get(m.group(1), 0) + 1
            for k, v in here.items():
                per[k] = max(per.get(k, 0), v)
        for name in set(sub_after_hits(line)):
            per[name] = max(per.get(name, 0), 1)
        for k, v in per.items():
            counts[k] = counts.get(k, 0) + v
    return counts


def check_calls(calls: list[Call]) -> list[str]:
    todo = [c for c in calls if c.script != "?"]
    keys = sorted({(c.script, tuple(c.args)) for c in todo})
    seen: dict[tuple, str] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for key, err in zip(keys, pool.map(lambda k: parse_problem(k[0], list(k[1])), keys)):
            seen[key] = err
    problems = [f"{c.label()}" for c in calls if c.script == "?"]
    problems += [f"{c.label()} → {seen[(c.script, tuple(c.args))][:110]}"
                 for c in todo if seen[(c.script, tuple(c.args))]]
    return problems


def coverage_gaps(text: str, calls: list[Call], src: str = "") -> list[str]:
    """按「文件×脚本」比条数：独立粗扫抓到的条数不得多于围栏内抽取到的条数。"""
    got: dict[str, int] = {}
    for c in calls:
        got[c.script] = got.get(c.script, 0) + 1
    return [f"{src}: {name} 粗扫 {n} 条，抽取 {got.get(name, 0)} 条"
            for name, n in sorted(crude_counts(text, src).items()) if n > got.get(name, 0)]


def verdict(text: str, src: str = "t") -> list[str]:
    """一份文本的全部问题：违反格式约定的、覆盖条数对不上的、围栏内命令被 argparse 拒绝的。"""
    calls, problems = analyze(text, src)
    return problems + coverage_gaps(text, calls, src) + check_calls(calls)


def printed_script_paths(text: str) -> list[str]:
    """脚本运行时印出的命令里引用的 scripts/X.py（X 是方法仓脚本）路径词，原样返回。"""
    out: list[str] = []
    for ln in text.splitlines():
        m = re.search(r"((?:python|pypy)[\d.]*\s.*|(?:\"?\$\{PYTHON:-[\w.]+\}\"?|\$\{?PY\w*\}?)\s.*)", ln)
        if not m:
            continue
        try:
            toks, _ = lex(cut_prose(_fill(m.group(1))).rstrip("` "))
        except ShellError:
            continue
        for kind, word in toks:
            hit = re.search(r"(?:^|/)scripts/(\w+)\.py$", word) if kind == "w" else None
            if hit and hit.group(1) in SCRIPTS:
                out.append(word)
    return out


# ------------------------------------------------------------------ 结构扫描：谁在拼命令字符串
def command_assemblers(paths) -> list[str]:
    """scripts/、templates/ 里「拼出 python3 + 方法仓脚本路径」的字符串：f-string、% 格式化、.format、
    字符串相加（左边不是常量也算）、" ".join([...])。只允许出现在 scripts/_cmdline.py。"""
    import ast
    offenders: list[str] = []

    def flagged(template: str) -> bool:
        m = re.search(r"python3\s+(\S*)", template)
        if not m or "{}" not in m.group(1):
            return False
        name = re.search(r"(\w+)\.py", m.group(1))
        return name is None or name.group(1) in SCRIPTS

    def flatten(node):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return flatten(node.left) + flatten(node.right)
        return [node]

    for path in paths:
        if Path(path).name == "_cmdline.py":
            continue
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            hit = ""
            if isinstance(node, ast.JoinedStr):
                t = "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
                hit = t if flagged(t) else ""
            elif (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod)
                  and isinstance(node.left, ast.Constant) and isinstance(node.left.value, str)):
                t = re.sub(r"%[-#0 +]*\d*(?:\.\d+)?[sdrfx]", "{}", node.left.value)
                hit = t if flagged(t) else ""
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                  and node.func.attr == "format" and isinstance(node.func.value, ast.Constant)
                  and isinstance(node.func.value.value, str)):
                t = re.sub(r"\{[^{}]*\}", "{}", node.func.value.value)
                hit = t if flagged(t) else ""
            elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
                parts = flatten(node)
                for i, part in enumerate(parts[:-1]):
                    nxt = parts[i + 1]
                    if (isinstance(part, ast.Constant) and isinstance(part.value, str)
                            and re.search(r"python3\s+$", part.value) and not isinstance(nxt, ast.Constant)):
                        hit = part.value + "{}"
                        break
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                  and node.func.attr == "join" and isinstance(node.func.value, ast.Constant)
                  and node.args and isinstance(node.args[0], (ast.List, ast.Tuple))):
                elts = node.args[0].elts
                if (len(elts) > 1 and isinstance(elts[0], ast.Constant) and elts[0].value == "python3"
                        and not (isinstance(elts[1], ast.Constant))):
                    hit = "python3 " + "{}"
            if hit:
                offenders.append(f"{Path(path).name}:{node.lineno}: {hit[:70]}")
    return sorted(set(offenders))
