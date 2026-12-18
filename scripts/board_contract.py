#!/usr/bin/env python3
"""看板骨架契约：让「同一套样式与结构」成为可校验事实，而不是靠人记得别改。

问题
----
`templates/index.html.template` 里有完整的 CSS、DOM 骨架与渲染 JS。但
`ledger_io.sync_board()` / 生成器只替换 `const EMBED = {...};\nlet DATA`
这一段数据，**其余字节一律保留**。于是 35 条不变量里的 board_embed_synced
只保证「数据一致」，无法发现：
  - 某个项目手工改了 CSS 或删了 tab，形成差异化版面；
  - 项目初始化用了旧模板，升级了工具副本却没升级看板骨架；
  - 有人往 HTML 里塞了另一份状态（第二事实源）。

定义
----
骨架摘要 = 把 HTML 中的 EMBED 数据段替换为固定占位符后，对**剩余全部字节**
取 sha256。CSS、DOM、JS 任何一处不同都会改变摘要；账本数据变化不会。
`templates/index.html.template` 是唯一权威，摘要写进账本内
`governance_meta.board_skeleton`，不新建项目文件。

纪律
----
1. `check` 全程只读；`--diff` 式报告可以直接进 CI；
2. 归一化必须有人批准，默认 dry-run，写前把原看板存进运行时备份目录；
3. 要换样式就改方法论模板并发版，再由 upgrade 推到所有项目——禁止在项目里改。

输出 schema: board-contract/1 · board-normalize/1。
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
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from board_path import resolve  # noqa: E402
from goal_window import (GOAL_PLACEHOLDER, GOAL_WINDOW_RE,  # noqa: E402
                         build_goal_window, inject as inject_goal_window)
from ledger_io import EMBED_RE, load_ledger, sha256_bytes  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_REL = "templates/index.html.template"
SCHEMA_CHECK = "board-contract/1"
SCHEMA_NORMALIZE = "board-normalize/1"
PLACEHOLDER = "const EMBED = /*LEDGER*/;\nlet DATA"
# v2.7.0：本体投影词表段（第二个数据段）。与 EMBED 同范式——数据由权威
# ONTOLOGY.json 注入，骨架摘要归一化该段，避免本体内容变化触发骨架漂移。
ONTO_TERMS_RE = re.compile(
    r"const ONTO_TERMS = \[.*?\];\nlet ONTO_DATA = ONTO_TERMS;", re.S)
ONTO_PLACEHOLDER = "const ONTO_TERMS = /*ONTO*/;\nlet ONTO_DATA = ONTO_TERMS;"
ONTOLOGY_REL = "verification/generated/ONTOLOGY.json"
# v2.32.0：目标对齐窗口数据段（第三数据段），与 EMBED/ONTO_TERMS 同范式。
# 原始意图、设计基线、目标编排、决策链与版本轨迹由 goal_window 纯函数投影。
# 看板的数据段：(变量名, 识别式, 占位符, 内容)。骨架摘要归一化它们，文档由此列出。
DATA_SEGMENTS: tuple[tuple[str, re.Pattern, str, str], ...] = (
    ("EMBED", EMBED_RE, PLACEHOLDER, "账本"),
    ("ONTO_TERMS", ONTO_TERMS_RE, ONTO_PLACEHOLDER, "本体词表"),
    ("GOAL_WINDOW", GOAL_WINDOW_RE, GOAL_PLACEHOLDER, "目标对齐时间线"),
)
STYLE_RE = re.compile(r"<style>(.*?)</style>", re.S)
REQUIRED_IDS = ("stats", "legend", "list", "foot", "q")
# v2.9.0 / v2.10.0 视图专属标记词表：把「哪些模板标记属于哪个视图契约」
# 固化到可核对的 Python 载体。模板不在治理侧 SymbolIndex 的索引范围，
# 只写模板会让证据强度 S2 判为「自有断言只落在不可核对载体」。
VISUAL_NEEDLES = (
    'data-v="design"', 'data-v="diagram"', 'data-v="flow"',
    'const DESIGN_PRINCIPLES=[', 'function renderDesign(',
    'function renderDiagram(', 'function renderFlow(',
    'function flowData(', 'function bindJumps(',
    'class="navgroup primary"', 'id="navtoggle"',
    '<svg', "data-jump=\"'+esc(jump)+'\"", 'tabindex="0"',
    '账本驱动的实时计数', '数据流 · 实时计数',
)
WORKBENCH_NEEDLES = (
    "let view='workbench', query='';", 'let DATA_SOURCE=',
    'class="focus-grid"', 'class="trustbar"', 'class="launchpad"',
    'class="diagram-scroll"', '可信度', '下一轮队列', '入口矩阵',
    'DATA_SOURCE', '账本路径', '命中节点将高亮',
)
# v2.32.0 / GOAL-ALIGN.14：目标对齐窗口的可核对载体。把视图标记固化到 Python，
# 让「对齐窗口不是只写在文档里的愿望」能被证据强度追到真实实现。
GOAL_WINDOW_NEEDLES = (
    'data-v="goalalign"', '目标对齐', 'const GOAL_WINDOW = ',
    'let GOAL_DATA = GOAL_WINDOW;', 'function renderGoalAlign(',
    '原始意图', '设计基线', '目标编排', '决策链', '版本轨迹',
    'gw-flow', 'gw-check', 'gw-source',
    # v2.35.0：目标对齐架构视图的可核对载体，证据强度要能追到真实渲染实现。
    'gw-arch', 'function gwArchHtml(', '目标对齐架构视图',
    'data-view-path', 'window.open(new URL(',
)
def view_contract_missing(html: str, needles: tuple[str, ...]) -> list[str]:
    """返回模板里缺失的视图标记；空列表=该视图契约成立。

    由 VISUAL.12 / WORKBENCH.13 的自有断言调用：让「行使了哪个实现载体」
    能被治理侧 SymbolIndex 追到 Python 本体，而不是只剩模板路径。
    """
    return [n for n in needles if n not in html]


BACKUP_DIR = ".ledger-upgrade/backups"


def skeleton_digest(html: str) -> str:
    """忽略 EMBED / ONTO_TERMS / GOAL_WINDOW 数据内容，对骨架字节取摘要。"""
    if not EMBED_RE.search(html):
        raise ValueError("找不到 const EMBED / let DATA 标记，无法计算骨架摘要")
    normalized = html
    # EMBED 之外的数据段存在才归一化：兼容升级前的老看板（无该段）。
    for _name, pattern, placeholder, _what in DATA_SEGMENTS:
        normalized = pattern.sub(lambda _m, text=placeholder: text, normalized, count=1)
    return sha256_bytes(normalized.encode("utf-8"))


def ontology_terms(source_root: Path = ROOT) -> list[dict]:
    """从权威本体投影读取 ubiquitous_language（只读派生，非第二事实源）。"""
    p = Path(source_root) / ONTOLOGY_REL
    if not p.is_file():
        return []
    onto = json.loads(p.read_text(encoding="utf-8"))
    return list(onto.get("ubiquitous_language") or [])


def template_digest(source_root: Path = ROOT) -> str:
    p = Path(source_root) / TEMPLATE_REL
    if not p.is_file():
        raise ValueError(f"权威模板不存在：{TEMPLATE_REL}")
    return skeleton_digest(p.read_text(encoding="utf-8"))


def board_digest(gov: Path) -> str | None:
    p = resolve(gov)
    return skeleton_digest(p.read_text(encoding="utf-8")) if p.is_file() else None


def _layout_facts(html: str) -> dict:
    style = STYLE_RE.search(html)
    css = style.group(1) if style else ""
    return {
        "style_bytes": len(css.encode("utf-8")),
        "style_sha256": sha256_bytes(css.encode("utf-8")),
        "missing_ids": [i for i in REQUIRED_IDS if f'id="{i}"' not in html],
        "tab_count": html.count('class="tab'),
        "has_search": 'id="q"' in html,
    }


def check(target: Path, source_root: Path = ROOT) -> dict:
    """只读对比目标看板与权威模板的骨架。"""
    target = Path(target)
    gov = target / "governance"
    want = template_digest(source_root)
    board = resolve(gov)
    if not board.is_file():
        return {"schema": SCHEMA_CHECK, "target": ".", "match": False,
                "template_digest": want, "board_digest": None,
                "reason": "看板缺失", "layout": {}, "hint": "由 init_project.py 生成或重跑 upgrade.py"}
    html = board.read_text(encoding="utf-8")
    try:
        got = skeleton_digest(html)
    except ValueError as exc:
        return {"schema": SCHEMA_CHECK, "target": ".", "match": False,
                "template_digest": want, "board_digest": None,
                "reason": str(exc), "layout": {},
                "hint": "用 normalize 从模板重建骨架"}
    facts = _layout_facts(html)
    reasons: list[str] = []
    if got != want:
        reasons.append("CSS / DOM / JS 骨架与权威模板不同")
    if facts["missing_ids"]:
        reasons.append("缺少结构锚点：" + ", ".join(facts["missing_ids"]))
    return {"schema": SCHEMA_CHECK, "target": ".", "match": got == want and not reasons,
            "template_digest": want, "board_digest": got, "layout": facts,
            "reason": "；".join(reasons) or "骨架一致，数据段由账本同步",
            "hint": "" if got == want and not reasons else
                    "python3 scripts/board_contract.py --target P normalize "
                    "--approved-by <人> --apply"}


def normalize_board(gov: Path, ledger: dict, source_root: Path = ROOT,
                    *, approved_by: str = "", apply: bool = False,
                    backup_root: Path | None = None) -> dict:
    """用权威模板骨架 + 当前账本重建看板（路径由 board_path 解析）。默认 dry-run。"""
    if not apply:
        return {"schema": SCHEMA_NORMALIZE, "applied": False,
                "message": "dry-run：未写盘。加 --apply --approved-by <人> 才执行"}
    if not approved_by:
        raise ValueError("归一化必须提供 --approved-by（人工批准）")
    gov = Path(gov)
    tpl = (Path(source_root) / TEMPLATE_REL).read_text(encoding="utf-8")
    compact = json.dumps(ledger, ensure_ascii=False, separators=(",", ":"))
    if not EMBED_RE.search(tpl):
        raise ValueError("权威模板缺少 EMBED 标记")
    rebuilt = EMBED_RE.sub(lambda _m: "const EMBED = " + compact + ";\nlet DATA",
                           tpl, count=1)
    # 注入本体投影词表（v2.7.0）：数据来自权威 ONTOLOGY.json，非硬编码。
    terms = ontology_terms(source_root)
    terms_json = json.dumps(terms, ensure_ascii=False, separators=(",", ":"))
    if ONTO_TERMS_RE.search(rebuilt):
        rebuilt = ONTO_TERMS_RE.sub(
            lambda _m: "const ONTO_TERMS = " + terms_json + ";\nlet ONTO_DATA = ONTO_TERMS;",
            rebuilt, count=1)
    # 注入目标对齐窗口数据（v2.32.0）：目标项目自身的 intent/设计基线/CHANGELOG
    # 与当前账本都由纯函数投影；缺源时如实降级，不用模板占位冒充事实。
    goal = build_goal_window(gov.parent, ledger)
    rebuilt = inject_goal_window(rebuilt, goal)
    board = resolve(gov)
    before = board_digest(gov) if board.is_file() else None
    backup = None
    if backup_root is not None and board.is_file():
        bdir = Path(backup_root) / BACKUP_DIR
        bdir.mkdir(parents=True, exist_ok=True)
        name = "board-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".html"
        shutil.copyfile(board, bdir / name)
        backup = (Path(BACKUP_DIR) / name).as_posix()
    board.parent.mkdir(parents=True, exist_ok=True)
    board.write_text(rebuilt, encoding="utf-8")
    return {"schema": SCHEMA_NORMALIZE, "applied": True,
            "approved_by": approved_by, "backup": backup,
            "before_digest": before, "after_digest": skeleton_digest(rebuilt),
            "template_digest": template_digest(source_root),
            "message": "已用模板骨架重建看板；数据段仍是当前账本"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", required=True, help="目标项目根")
    ap.add_argument("command", nargs="?", default="check",
                    choices=("check", "normalize", "template-digest"))
    ap.add_argument("--apply", action="store_true", help="normalize 才写盘")
    ap.add_argument("--approved-by", default="", help="人工批准人姓名")
    ap.add_argument("--no-backup", action="store_true",
                    help="调用方已自行备份时使用（例如 upgrade.py 的统一快照）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args(argv)
    target = Path(args.target)
    try:
        if args.command == "template-digest":
            out: dict = {"schema": SCHEMA_CHECK, "template_digest": template_digest()}
            rc = 0
        elif args.command == "check":
            out = check(target)
            rc = 0 if out["match"] else 1
        else:
            ledger = load_ledger(target / "governance")
            out = normalize_board(target / "governance", ledger,
                                  approved_by=args.approved_by, apply=args.apply,
                                  backup_root=None if args.no_backup else target)
            rc = 0
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    elif args.command == "check":
        print(("看板骨架一致 · " if out["match"] else "看板骨架漂移 · ") +
              out["template_digest"][:16] + " / " +
              str(out.get("board_digest") or "∅")[:16] + " · " + out["reason"])
    else:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    return rc


if __name__ == "__main__":
    sys.exit(main())
