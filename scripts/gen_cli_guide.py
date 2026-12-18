#!/usr/bin/env python3
"""统一 CLI 的单页 HTML 上手指南生成器（派生层；权威源是清单 + 各命令 --help）。

为什么需要它
------------
``ledger --list`` 列出全部登记命令，但「第一次用的人」不知道先敲哪条。
README 有 37KB，命令写法还是 ``python3 scripts/xxx.py``，与统一入口不一致。
本生成器把两件事做成可复算的派生文档：

  * 从 ``cli_manifest.json`` 取命令名 / 脚本 / tier / writes / supports_json /
    summary / method_version —— 能力事实源仍只有清单；
  * 从每个脚本真实的 ``--help`` 取 usage 行与选项 —— 参数写法不手写、不猜测。

分组与典型闭环的展示顺序来自 ``ledger_cli.guide_groups``，与 ``ledger --list``
共用一份；它只决定展示顺序，不新增能力。未分组命令 fail-closed。

确定性纪律
----------
固定 UTF-8 / ``\\n`` / 相对路径 / 固定环境变量，不嵌时间戳、git HEAD、绝对磁盘
路径。页脚嵌 manifest 的 sha256 供核对，不嵌自身摘要（否则 --check 永远追不上
自己）。``--check`` 只在内存渲染比对，不写盘。

**路径无关**（2026-12-16 根因修复）：``--help`` 文本里可能出现运行时绝对路径
（argparse 把 ``default=<Path>`` 拼进 help），而 argparse 的折行宽度取自终端列数
——路径越长越容易在连字符处或词中间被切开，切点随 checkout 路径漂移。旧实现
「先折行、再用路径前缀正则归一」必然漏掉折行残片，于是同一份源码换个目录就
生成不同字节（CI 连续判红）。现在改为：

  1. ``COLUMNS`` 钉到极大值 → argparse **不折行** → 路径必完整；
  2. 用仓库根的精确字符串（解析前 / 解析后各形态）整体替换为 ``<repo>``；
  3. 展示用的折行由本文件按固定宽度贪心重排（纯函数，与路径长度无关）；
  4. 归一后若仍出现以仓库根的上级目录为前缀的路径（或 ``~``），fail-closed
     报错，而不是把随机器漂移的字节写进派生物。

**Python 版本无关**（同一次修复）：argparse 在 3.13 改了「多个选项共用一个
metavar」的写法（``--stages, --only STAGES``，3.12 及以前是
``--stages STAGES, --only STAGES``）。CI 的权威版本是 3.13、矩阵还有
3.10–3.12，同一份派生物必须在这四个版本逐字节相同，故选项调用写法统一由
``canonical_option`` 归一。

用法
----
    python3 scripts/gen_cli_guide.py --target . [--json]
    python3 scripts/gen_cli_guide.py --target . --check

退出码：0 成功；1 --check 漂移或生成失败；2 用法错误。
"""
from __future__ import annotations

import sys as _sys  # ldd-pycheck：入口版本检查（tests/adoption 逐脚本核对）
if _sys.version_info < (3, 10):
    import os as _os
    _found = {}
    for _d in _os.environ.get("PATH", "").split(_os.pathsep):
        try:
            _names = _os.listdir(_d)
        except OSError:
            continue
        for _f in _names:
            _v = _f[8:]
            if (_f.startswith("python3.") and _v.isdigit() and int(_v) >= 10
                    and _os.access(_os.path.join(_d, _f), _os.X_OK)):
                _found.setdefault(int(_v), _os.path.join(_d, _f))
    _alts = [_found[_k] for _k in sorted(_found, reverse=True)]
    _sys.stderr.write(
        "[python] FAIL: 需要 Python ≥ 3.10，当前 %d.%d（%s）。%s用环境变量指定解释器："
        "PYTHON=<解释器路径>，并用它运行本脚本（例如 $PYTHON %s ...）。\n"
        % (_sys.version_info[0], _sys.version_info[1], _sys.executable,
           ("本机找得到：" + "、".join(_alts) + "。") if _alts else "", __file__))
    raise SystemExit(2)

import argparse
import hashlib
import html
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "cli_manifest.json"
OUTPUT = "verification/generated/CLI_GUIDE.html"
SCHEMA = "cli-guide/1"

# 固定 --help 运行环境。
# COLUMNS 钉到极大值：argparse 用终端列数决定折行宽度，折行会把默认值的绝对
# 路径切开（切点随 checkout 路径长度漂移），归一就再也对不上整串——所以先让
# argparse 不折行，折行改由本文件在归一之后按固定宽度重排（见 _wrap_usage）。
HELP_ENV = {
    "COLUMNS": "100000",
    "LC_ALL": "C.UTF-8",
    "LANG": "C.UTF-8",
    "PYTHONDONTWRITEBYTECODE": "1",
    # help 里若枚举 set / 依赖哈希顺序，跨进程会漂；颜色与终端类型同理钉死。
    "PYTHONHASHSEED": "0",
    "NO_COLOR": "1",
    "TERM": "dumb",
}
HELP_TIMEOUT = 15
REPO_TOKEN = "<repo>"
USAGE_WIDTH = 120
# 绝对路径样式的 token（POSIX 与盘符两种）；只用于 fail-closed 残留检查，不做归一。
_PATH_TOKEN = re.compile(
    r"(?<![\w])~?/[^\s<>'\"()（）\[\]，；、]+|[A-Za-z]:[\\/][^\s<>'\"()（）\[\]，；、]+"
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_manifest(root: Path) -> tuple[dict, bytes]:
    raw = (root / MANIFEST).read_bytes()
    data = json.loads(raw.decode("utf-8"))
    if data.get("schema") != "cli-manifest/1":
        raise ValueError(f"CLI 清单 schema 不受支持：{data.get('schema')!r}")
    if not isinstance(data.get("commands"), list):
        raise ValueError("CLI 清单缺 commands 数组")
    return data, raw


def root_variants(root: Path, target: str | None = None) -> list[str]:
    """仓库根在 ``--help`` 文本里可能出现的写法（解析后 / 解析前 / 尾斜杠）。

    脚本有的用 ``Path(__file__).resolve()``，有的用 ``os.getcwd()``，有的直接用
    传入路径；symlink（如 macOS 的 ``/var`` → ``/private/var``）会让这几种写法
    字符串不同。全部列出、长的优先，逐个做**精确**整串替换。
    """
    forms = {str(root), os.path.realpath(str(root))}
    raw = Path(target).expanduser() if target else root
    if not raw.is_absolute():
        raw = Path.cwd() / raw
    forms.add(os.path.normpath(str(raw)))
    return sorted({f.rstrip(os.sep) or os.sep for f in forms}, key=len, reverse=True)


def _assert_path_independent(relative_script: str, text: str, variants: list[str]) -> None:
    """归一后不得残留「随 checkout 位置漂移」的路径；残留即 fail-closed。

    判据：token 以仓库根任一形态的上级目录（深度 ≥ 2，如 ``/home/runner``、
    ``/private/var/folders``）为前缀，或以 ``~`` 开头。静态占位符
    （``/path/to/project``、``<repo>/governance/...``）与根目录级前缀（``/tmp``）
    不在判据内——它们不随仓库位置变化。
    """
    prefixes = {str(parent) for v in variants for parent in Path(v).parents
                if len(parent.parts) >= 2}
    for match in _PATH_TOKEN.finditer(text):
        token = match.group(0)
        leaked = token.startswith("~") or any(
            token == prefix or token.startswith(prefix + os.sep) for prefix in prefixes)
        if leaked:
            raise ValueError(
                f"{relative_script} --help 残留随机器漂移的路径 {token!r}："
                "默认值请改成相对路径，或让生成器能整串替换为 <repo>")


def _wrap_usage(line: str, width: int = USAGE_WIDTH) -> list[str]:
    """把未折行的 usage 行按固定宽度贪心折行。

    纯函数：输入逐字节相同则输出逐字节相同。宽度是常量而不是终端列数，所以与
    checkout 路径长度无关。单个超长 token 不硬切，留在自己的行里由 <pre> 横向滚动。
    """
    if len(line) <= width:
        return [line]
    head = line[: len(line) - len(line.lstrip(" "))]
    # 续行缩进：首行对齐到 "usage: " 之后（与 argparse 同款），其余行多缩两格。
    indent = " " * len("usage: ") if line.startswith("usage: ") else f"{head}  "
    lines: list[str] = []
    current = head
    for word in line.split():
        candidate = word if not current.strip() else f"{current} {word}"
        if current.strip() and len(candidate) > width:
            lines.append(current)
            current = f"{indent}{word}"
        else:
            current = candidate
    lines.append(current)
    return lines


def canonical_option(line: str) -> tuple[str, str] | None:
    """把一行 argparse 选项拆成 ``(调用写法, 说明)``，调用写法归一为跨版本同一形式。

    Python 3.13 起把「多个选项共用一个 metavar」写成 ``--stages, --only STAGES``，
    3.12 及以前写成 ``--stages STAGES, --only STAGES``——同一份源码在不同 Python
    版本生成不同字节。这里一律归一为「选项串在前（保持 argparse 原序）、metavar
    只留一次」，不依赖运行生成器的 Python 版本。

    非选项行（说明里的分隔线 ``-----``、项目符号 ``- xxx`` 等）返回 None。
    """
    s = line.strip()
    if not s.startswith("-") or s.startswith("---") or s.startswith("- "):
        return None
    first = s.split(" ", 1)[0]
    if not s.startswith("--") and "," not in first:
        return None
    # argparse 的选项行 = 调用写法 + 至少两个空格的对齐填充 + 说明。
    head, _, tail = s.partition("  ")
    tokens = head.split()
    flags: list[str] = []
    metavar = ""
    for i, token in enumerate(tokens):
        if not token.startswith("-"):
            continue
        flags.append(token.rstrip(","))
        if not metavar and i + 1 < len(tokens) and not tokens[i + 1].startswith("-"):
            metavar = tokens[i + 1].rstrip(",")
    if not flags:
        return None
    invocation = ", ".join(flags) + (f" {metavar}" if metavar else "")
    return invocation, tail.strip()


def help_info(root: Path, relative_script: str, variants: list[str] | None = None) -> dict:
    """跑真实脚本 --help，取 usage 与选项；失败即 fail-closed。"""
    script = root / relative_script
    if not script.is_file():
        raise ValueError(f"清单登记脚本不存在：{relative_script}")
    env = os.environ.copy()
    env.update(HELP_ENV)
    try:
        p = subprocess.run(
            [sys.executable, str(script), "--help"],
            capture_output=True, text=True, cwd=str(root),
            env=env, timeout=HELP_TIMEOUT,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"{relative_script} --help 超时（{HELP_TIMEOUT}s）") from exc
    if p.returncode != 0:
        raise ValueError(f"{relative_script} --help 退出 {p.returncode}：{(p.stderr or '').strip()[:160]}")
    text = p.stdout or ""
    # argparse 的默认值可能拼进运行时绝对路径（如 --onto 默认 <root>/verification/...）。
    # COLUMNS 极大 → 文本未折行 → 路径必完整 → 精确整串替换即可归一，不靠前缀正则。
    if variants is None:
        variants = root_variants(root)
    for variant in variants:
        text = text.replace(variant, REPO_TOKEN)
    lines = text.splitlines()
    usage: list[str] = []
    collecting = False
    for line in lines:
        if line.startswith("usage:"):
            collecting = True
            usage.append(line)
        elif collecting:
            if not line.strip():
                break
            if line.startswith(" "):
                usage.append(line)
            else:
                break
    if not usage:
        raise ValueError(f"{relative_script} --help 无 usage 行")
    options: list[tuple[str, str]] = []
    for line in lines:
        # argparse 选项行形如 "-h, --help ..." 或 "--target TARGET ..."；
        # docstring 里的分隔线（-----）与项目符号（- 开头后接空格）不是选项。
        parsed = canonical_option(line)
        if parsed is not None:
            options.append(parsed)
    wrapped = [piece for line in usage for piece in _wrap_usage(line)]
    kept = "\n".join(wrapped) + "\n" + "\n".join(f"{o} {d}" for o, d in options)
    _assert_path_independent(relative_script, kept, variants)
    return {"usage": "\n".join(wrapped), "options": options}


def _esc(s: object) -> str:
    return html.escape(str(s), quote=True)


def _group_names() -> list[str]:
    sys.path.insert(0, str(ROOT / "ledger_cli"))
    from guide_groups import GROUPS, QUICKSTART, validate  # noqa: E402

    return [name for name, _ in GROUPS], QUICKSTART, validate


def render(root: Path, variants: list[str] | None = None) -> tuple[str, dict]:
    data, raw = load_manifest(root)
    sys.path.insert(0, str(ROOT / "ledger_cli"))
    from guide_groups import GROUPS, QUICKSTART, validate  # noqa: E402

    rows = data["commands"]
    errors = validate([r["command"] for r in rows])
    if errors:
        raise ValueError("CLI 分组 fail-closed：" + "；".join(errors))

    by_name = {r["command"]: r for r in rows}
    if variants is None:
        variants = root_variants(root)
    helps = {r["command"]: help_info(root, r["script"], variants) for r in rows}
    digest = _sha256_bytes(raw)
    version = data.get("method_version", "未绑定")

    parts: list[str] = []
    w = parts.append
    w('<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="UTF-8">')
    w('<meta name="viewport" content="width=device-width,initial-scale=1">')
    w('<title>ledger CLI 上手指南</title>')
    w('''<style>
:root{--ink:#1a1a1a;--mut:#666;--line:#e3e3e3;--bg:#fff;--soft:#f7f7f5;--purple:#534AB7;--pp:#EEEDFE;--green:#0F6E56;--gp:#E1F5EE;--amber:#854F0B;--ap:#FAEEDA;--red:#A32D2D;--rp:#FCEBEB;--blue:#185FA5;--bp:#E6F1FB}
*{box-sizing:border-box}body{font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;color:var(--ink);line-height:1.7;max-width:1060px;margin:0 auto;padding:30px 22px 80px;background:var(--bg)}
h1{font-size:24px;margin:0 0 4px}h2{font-size:17px;margin:30px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--line)}h3{font-size:14px;margin:14px 0 6px}
p,li{font-size:13px}.lead{font-size:13px;color:var(--mut);margin-bottom:18px}
code,.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px}
pre{background:var(--soft);border:1px solid var(--line);border-radius:9px;padding:10px 12px;overflow-x:auto;font-size:12px;line-height:1.6;margin:8px 0}
.banner{border:1px solid var(--purple);background:var(--pp);border-radius:10px;padding:10px 14px;font-size:13px;margin-bottom:18px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px}
.card{border:1px solid var(--line);border-radius:11px;padding:13px 15px;background:var(--bg)}
.card h3{margin-top:0}.card p{margin:6px 0}
.tags{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}
.tag{font-size:11px;padding:2px 8px;border-radius:9px;background:var(--pp);color:var(--purple)}
.tag.ro{background:var(--gp);color:var(--green)}.tag.wr{background:var(--ap);color:var(--amber)}
.tag.dep{background:var(--bp);color:var(--blue)}.tag.nojson{background:var(--soft);color:var(--mut)}
details{border:1px solid var(--line);border-radius:10px;padding:8px 12px;margin:7px 0;background:var(--bg)}
summary{cursor:pointer;font-size:13px;font-weight:600;color:var(--purple)}
ol li{margin:8px 0}.step{display:flex;gap:8px;align-items:baseline}
.warn{border-left:3px solid var(--amber);background:var(--ap);padding:8px 12px;border-radius:0 8px 8px 0;margin:8px 0;font-size:12px}
input#filter{font-size:13px;padding:8px 12px;border:1px solid var(--line);border-radius:9px;width:min(360px,100%);outline:none}
input#filter:focus{border-color:var(--purple);box-shadow:0 0 0 3px var(--pp)}
.foot{margin-top:34px;padding-top:14px;border-top:1px solid var(--line);font-size:11px;color:var(--mut);word-break:break-all}
button.copy{font-family:inherit;font-size:11px;border:1px solid var(--line);background:var(--soft);border-radius:6px;padding:2px 7px;cursor:pointer;color:var(--purple)}
@media print{input#filter,button.copy{display:none}details{display:block}}
</style></head><body>''')

    w('<h1>ledger CLI 上手指南</h1>')
    w(f'<p class="lead">方法版本 v{_esc(version)} · 从 <code>cli_manifest.json</code> 与各命令真实 <code>--help</code> 生成 · '
      f'{len(rows)} 条登记命令</p>')
    w('<div class="banner"><b>唯一入口：<code>./ledger &lt;command&gt; [参数...]</code></b>。'
      '旧写法 <code>python3 scripts/xxx.py</code> 仍然等价，但本页只展示统一写法；'
      '参数原样透传，退出码原样返回。</div>')

    # ① 一屏速览
    w('<h2>① 30 秒速览</h2>')
    w('<div class="grid">')
    w('<div class="card"><h3>我需要什么</h3><p>Python 3.10+，标准库即可；无第三方依赖。</p>'
      '<p>在仓库根目录执行 <code>./ledger</code>。命令必须在 <code>cli_manifest.json</code> 登记，否则拒绝执行。</p></div>')
    w('<div class="card"><h3>三条元命令</h3>'
      '<pre>./ledger --help\n./ledger --list\n./ledger &lt;command&gt; --help</pre>'
      '<p>第一条看总览，第二条列命令，第三条看某条命令的全部参数。</p></div>')
    w('</div>')

    # ② 分叉卡
    w('<h2>② 先选一条路</h2><div class="grid">')
    w('<div class="card"><h3>接手已有项目</h3>'
      '<pre>./ledger discover_project --target &lt;项目&gt; --dry-run</pre>'
      '<p>先看只读报告，再按草稿 <code>init_project --mode adopt</code>。不要跳过 dry-run。</p></div>')
    w('<div class="card"><h3>新建空项目</h3>'
      '<pre>./ledger init_project --target &lt;项目&gt; --code CODE --mode greenfield</pre>'
      '<p>生成治理骨架后，编辑 <code>governance/registry.json</code>（唯一需要人工维护的清单）。</p></div>')
    w('</div>')

    # ③ 典型闭环
    w('<h2>③ 一次跑通的闭环</h2><ol>')
    for i, (cmd, why) in enumerate(QUICKSTART, 1):
        row = by_name.get(cmd)
        hint = ""
        if cmd == "init_project":
            hint = " --target <项目> --code MYPROJ --mode greenfield"
        elif cmd in ("discover_project",):
            hint = " --target <项目> --dry-run"
        elif cmd in ("governance_build_capability_model",):
            hint = " --root <项目>"
        elif cmd == "rebuild_docs":
            hint = " --target <项目>"
        elif cmd == "governance_verify_ledger":
            hint = " --root <项目> --strict"
        elif cmd == "rebuild_all":
            hint = " --target <项目> --check"
        w(f'<li><div><code>./ledger {_esc(cmd)}{_esc(hint)}</code> '
          f'<button class="copy" type="button" data-copy="./ledger {_esc(cmd)}{_esc(hint)}">复制</button></div>'
          f'<span>{_esc(why)}</span></li>')
    w('</ol>')
    w('<p>看板文件名不要写死：<pre>./ledger board_path --target &lt;项目&gt; --resolved</pre></p>')

    # ④ 命令黄页
    w('<h2>④ 命令黄页（输入动词过滤）</h2>')
    w('<input id="filter" type="search" placeholder="例如 verify / board / rebuild / ledger">')
    w('<div id="groups">')
    for name, commands in GROUPS:
        present = [c for c in commands if c in by_name]
        w(f'<section class="group" data-group="{_esc(name)}"><h3>{_esc(name)}</h3><div class="grid">')
        for c in present:
            r = by_name[c]
            h = helps[c]
            tier = r.get("tier", "")
            tags = ['<span class="tag wr">会写盘</span>' if r.get("writes") else '<span class="tag ro">只读</span>']
            if tier == "deployed":
                tags.append('<span class="tag dep">部署副本</span>')
            if not r.get("supports_json"):
                tags.append('<span class="tag nojson">无 --json</span>')
            first_usage = h["usage"].splitlines()[0]
            w(f'<div class="card" data-name="{_esc(c)}"><h3><code>{_esc(c)}</code></h3>'
              f'<div class="tags">{"".join(tags)}</div>'
              f'<p>{_esc(r.get("summary", ""))}</p>'
              f'<pre>{_esc(first_usage)}</pre>'
              f'<details><summary>参数与选项</summary>'
              f'<pre>{_esc(h["usage"])}</pre>'
              + "".join(f'<div><code>{_esc(o)}</code> {_esc(d)}</div>' for o, d in h["options"][:24])
              + f'<p class="mono">脚本：<code>{_esc(r.get("script", ""))}</code> · tier：{_esc(tier)}</p>'
              '</details></div>')
        w('</div></section>')
    w('</div>')

    # ⑤ 避坑与权威源
    w('<h2>⑤ 三个常踩的坑</h2>')
    w('<div class="warn"><b>命令名前缀</b>：治理工具副本在清单里带 <code>governance_</code> 前缀，例如 '
      '<code>governance_verify_ledger</code>。敲没有前缀的名字不会被执行；用 <code>./ledger --list</code> 查登记名。</div>')
    w('<div class="warn"><b>孪生命令</b>：<code>board_path</code> / <code>governance_board_path</code>、'
      '<code>run_tests</code> / <code>governance_run_tests</code> summary 相同但 tier 不同。'
      '优先用 primary；deployed 是装到项目 governance/ 的副本，参数一致。</div>')
    w('<div class="warn"><b>写盘边界</b>：带「会写盘」徽标的命令会改文件；首次写入前先 <code>git commit</code>。'
      '<code>--dry-run</code> / <code>--check</code> 是只读预演；退出码原样透传：0 成功 / 1 判据失败 / 2 用法错误。</div>')
    w('<h2>⑥ 权威源与复算</h2>')
    w(f'<p>命令清单：<code>{MANIFEST}</code>（schema <code>cli-manifest/1</code>）；'
      f'参数写法：各脚本真实 <code>--help</code>；分组展示：<code>ledger_cli/guide_groups.py</code>。'
      f'本页是可逐字节复算的派生文档，禁止手改。校验：<code>python3 scripts/gen_cli_guide.py --target . --check</code>。</p>')
    w(f'<div class="foot">schema {SCHEMA} · cli_manifest.json sha256 <code>{digest}</code> · '
      f'method_version {_esc(version)} · 本页不含时间戳与绝对路径</div>')
    w('''<script>
document.getElementById('filter').addEventListener('input',function(){
  const q=this.value.trim().toLowerCase();
  document.querySelectorAll('#groups .group').forEach(sec=>{
    let shown=0;
    sec.querySelectorAll('.card').forEach(card=>{
      const hit=!q||card.dataset.name.toLowerCase().includes(q)||card.textContent.toLowerCase().includes(q);
      card.hidden=!hit;if(hit)shown++;
    });
    sec.hidden=shown===0;
  });
});
document.querySelectorAll('button.copy').forEach(b=>b.onclick=()=>{
  const t=b.dataset.copy||'';
  if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(t);
  b.textContent='已复制';setTimeout(()=>b.textContent='复制',1200);
});
</script></body></html>\n''')

    return "".join(parts), {
        "schema": SCHEMA,
        "commands": len(rows),
        "manifest_sha256": digest,
        "method_version": version,
        "output": OUTPUT,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="生成统一 CLI 的单页 HTML 上手指南（派生层）")
    ap.add_argument("--target", default=".", help="仓库根（默认当前目录）")
    ap.add_argument("--check", action="store_true", help="只读比对，不写盘；漂移退出 1")
    ap.add_argument("--json", action="store_true", help="输出机器可读摘要")
    args = ap.parse_args(argv)

    root = Path(args.target).expanduser().resolve()
    try:
        text, info = render(root, root_variants(root, args.target))
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"[CLI-GUIDE] 生成失败：{exc}", file=sys.stderr)
        return 1

    out = root / OUTPUT
    if args.check:
        if not out.is_file():
            print(f"[CLI-GUIDE] 漂移：产物不存在 {OUTPUT}", file=sys.stderr)
            return 1
        if out.read_text(encoding="utf-8") != text:
            print(f"[CLI-GUIDE] 漂移：{OUTPUT} 与权威源派生不一致", file=sys.stderr)
            return 1
        print(f"[CLI-GUIDE] 一致：{info['commands']} 条命令 / sha256 {info['manifest_sha256'][:12]}")
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
        print(f"[CLI-GUIDE] 已生成 {OUTPUT}：{info['commands']} 条命令")
    if args.json:
        print(json.dumps(info, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
