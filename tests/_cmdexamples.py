"""文档里的命令示例 ↔ 脚本的 argparse：抽取方法仓脚本的调用示例，逐条用真实解析器校验。

只校验「子指令存在、必填参数齐、没有未知参数」，不执行脚本：子进程里把
ArgumentParser.parse_args 换成「解析成功就以 0 退出」的版本，解析失败走 argparse 自己的 exit 2。
"""
from __future__ import annotations

import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ("ledger_decide", "ledger_finish", "ledger_runtime", "ledger_append_only",
           "ledger_lesson", "asset_bundle", "init_project", "work_panel", "ledger_control",
           "discover_project", "upgrade")
CALL = re.compile(r"python3?\s+(?:\S*/)?scripts/(%s)\.py\b(.*)" % "|".join(SCRIPTS))
RUNNER = (
    "import argparse, runpy, sys\n"
    "orig = argparse.ArgumentParser.parse_args\n"
    "def patched(self, args=None, namespace=None):\n"
    "    orig(self, args, namespace)\n"
    "    raise SystemExit(0)\n"
    "argparse.ArgumentParser.parse_args = patched\n"
    "path = sys.argv[1]; sys.argv = [path] + sys.argv[2:]\n"
    "sys.path.insert(0, %r)\n"
    "runpy.run_path(path, run_name='__main__')\n" % str(ROOT / "scripts"))


def _fill(text: str) -> str:
    text = re.sub(r"<人>", "alice", text)
    return re.sub(r"<[^<>\n]*>", "x", text)


def logical_lines(text: str) -> list[str]:
    """围栏代码里接续行合并；行内反引号片段单独成行。"""
    out, fenced, buf = [], False, ""
    for raw in text.splitlines():
        if raw.lstrip().startswith("```"):
            fenced, buf = not fenced, ""
            continue
        if not fenced:
            out += re.findall(r"`([^`\n]+)`", raw)
            continue
        body = re.sub(r"(^|\s)#.*$", "", raw).rstrip()
        if body.endswith("\\"):
            buf += body[:-1] + " "
        else:
            out.append(buf + body)
            buf = ""
    return out


def extract(text: str) -> list[tuple[str, list[str]]]:
    found = []
    for line in logical_lines(text):
        for seg in re.split(r"&&|;|\|\|", line):
            m = CALL.search(seg)
            if not m:
                continue
            rest = re.split(r"\s[|>]|\)", m.group(2))[0]
            rest = _fill(rest)
            rest = re.sub(r"\[([^\]]*)\]", r"\1", rest)
            try:
                found.append((m.group(1), shlex.split(rest)))
            except ValueError:
                continue
    return found


def parse_problem(script: str, args: list[str]) -> str:
    """None 表示解析通过；否则返回 argparse 的错误信息。"""
    proc = subprocess.run([sys.executable, "-c", RUNNER, str(ROOT / "scripts" / f"{script}.py"), *args],
                          capture_output=True, text=True, cwd=ROOT, timeout=60)
    if proc.returncode == 0:
        return ""
    return (proc.stderr.strip().splitlines() or ["退出码 %d" % proc.returncode])[-1]
