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
固定 UTF-8 / ``\\n`` / 相对路径 / 固定环境变量（COLUMNS=120 等），不嵌时间戳、
git HEAD、绝对磁盘路径。页脚嵌 manifest 的 sha256 供核对，不嵌自身摘要
（否则 --check 永远追不上自己）。``--check`` 只在内存渲染比对，不写盘。

用法
----
    python3 scripts/gen_cli_guide.py --target . [--json]
    python3 scripts/gen_cli_guide.py --target . --check

退出码：0 成功；1 --check 漂移或生成失败；2 用法错误。
"""
from __future__ import annotations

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

# 固定 --help 运行环境：argparse 的换行随 COLUMNS 变，不钉住会逐字节漂移。
HELP_ENV = {
    "COLUMNS": "120",
    "LC_ALL": "C.UTF-8",
    "PYTHONDONTWRITEBYTECODE": "1",
}
HELP_TIMEOUT = 15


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


def help_info(root: Path, relative_script: str) -> dict:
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
    # argparse 的默认值可能拼进运行时绝对路径（如 --onto 默认 <root>/docs/...，
    # ontology_probe 用 Path 对象作 default）。这类路径随机器和工作目录漂移，
    # 必须归一为 token；否则同一份源码在不同机器生成不同字节。
    text = text.replace(str(root), "<repo>")
    # argparse 会把长 default 路径折成两行（".../ledger-driven-" + "\n  dev/docs/..."），
    # 此时整串 replace 失效。用 DOTALL 把「盘符根 + 折行路径」整体折叠为 <repo>/...。
    text = re.sub(
        r"/(?:Volumes|Users|home|private/var/folders)/\S+?(?:/docs/|/governance/|/scripts/|/tests/)",
        "<repo>", text, flags=re.S,
    )
    # 兜底：未拼完整的绝对路径片段（折行残片）统一去掉盘符根。
    text = re.sub(r"/(?:Volumes|Users|home)/[\w.\-/]+", "<repo>", text)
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
        s = line.strip()
        # argparse 选项行形如 "-h, --help ..." 或 "--target TARGET ..."；
        # docstring 里的分隔线（-----）与项目符号（- 开头后接空格）不是选项。
        if not s.startswith("-") or s.startswith("---"):
            continue
        if s.startswith("- ") or "," not in s.split(" ", 1)[0] and not s.startswith("--"):
            continue
        parts = s.split(None, 1)
        options.append((parts[0], parts[1] if len(parts) > 1 else ""))
    return {"usage": "\n".join(usage), "options": options}


def _esc(s: object) -> str:
    return html.escape(str(s), quote=True)


def _group_names() -> list[str]:
    sys.path.insert(0, str(ROOT / "ledger_cli"))
    from guide_groups import GROUPS, QUICKSTART, validate  # noqa: E402

    return [name for name, _ in GROUPS], QUICKSTART, validate


def render(root: Path) -> tuple[str, dict]:
    data, raw = load_manifest(root)
    sys.path.insert(0, str(ROOT / "ledger_cli"))
    from guide_groups import GROUPS, QUICKSTART, validate  # noqa: E402

    rows = data["commands"]
    errors = validate([r["command"] for r in rows])
    if errors:
        raise ValueError("CLI 分组 fail-closed：" + "；".join(errors))

    by_name = {r["command"]: r for r in rows}
    helps = {r["command"]: help_info(root, r["script"]) for r in rows}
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
        text, info = render(root)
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
