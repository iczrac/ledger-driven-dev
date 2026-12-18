#!/usr/bin/env python3
"""从 registry + 账本重建规范化项目文档（单一事实源 → 文档）。

第一性原理：文档不该靠人肉同步。把「目标 / 模块 / 能力编码」从可机读事实源重新渲染，
人只维护 registry 与账本，生成文档始终与证据一致。默认不覆盖既有文件。

产物（默认 <target>/docs/generated/）：
    PROJECT_BRIEF.md      目标、范围、边界、状态词
    MODULE_MAP.md         模块 → 目录 → 能力编码
    CAPABILITY_INDEX.md   能力编码 → 文档 / 测试 / 代码 / 决策

图纸产物（--with-blueprint 才落盘；--check 始终比对已存在的图纸产物）：
    ARCHITECTURE_MAP.html 架构地图（可点击展开的模块/组件视图）
    EVIDENCE_CHAIN.md     证据链摘要（能力码 → 实现载体 → 测试 → 等级）

为什么图纸也要进派生链：治理账本、证据账本、架构图纸三套数据共用同一套能力码
坐标系，但此前各自独立生成——图纸不进任何流程就会漂移。把它接进派生链，
「第三套真相」才有唯一的复算入口。

用法：
    python3 scripts/rebuild_docs.py --target /path/to/project --dry-run
    python3 scripts/rebuild_docs.py --target /path/to/project
    python3 scripts/rebuild_docs.py --target . --check --json   # 只读比对，不写盘
    python3 scripts/rebuild_docs.py --target . --force --json
    python3 scripts/rebuild_docs.py --target . --with-blueprint --force --json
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
import sys
from pathlib import Path

from doc_lifecycle import (_stale_after_expired as stale_after_state, as_of_date,
                           has_covers, is_blank_meta)
from file_layout import presence_for
from trace_common import artifact_paths, iter_caps, load_json, rel_path, write_if_absent


def _stale(value: object, as_of=None) -> bool:
    """兼容投影展示；真实三态判据在 doc_lifecycle，unknown 绝不当作未过期计数。"""
    return stale_after_state(value, as_of) == "expired"


def build_project_state(target: Path, registry: dict, ledger: dict) -> str:
    """账本与 docs.registry 的只读投影：不得含任何需人工维护的正文。"""
    code = str(registry.get("project", {}).get("code", "PROJ")).upper()
    name = registry.get("project", {}).get("name", code)
    caps = iter_caps(registry, ledger)
    cm = ledger.get("capability_model", {})
    queue = cm.get("next_queue", []) or []
    targets = {str(q.get("code", "")): str(q.get("target_level") or "no_target")
               for q in queue}
    reg = (ledger.get("docs", {}) or {}).get("registry", {}) or {}
    base = as_of_date(ledger=ledger)
    # 登记播种/批准是文档账本自身的记账事件，不是能力变更；排除它们避免自指漂移。
    events = [e for e in ((ledger.get("history", {}) or {}).get("events", []) or [])
              if str(e.get("type", "")) not in ("doc_registry_seed", "doc_registry_approve")]

    lines = [
        f"# PROJECT_STATE · {code} {name}",
        "",
        "> 由 `scripts/rebuild_docs.py` 从账本与 `docs.registry` 渲染；派生文档禁止手改。",
        "",
        "## 能力清单与等级/证据分层",
        "",
        "| 编码 | 名称 | 当前等级 | 证据分层 | 目标等级 |",
        "|---|---|---|---|---|",
    ]
    for cap in caps:
        lines.append(
            f"| {cap['code']} | {cap['name']} | L{cap['level']} | {cap['tier']} | "
            f"{targets.get(cap['code'], 'no_target')} |")
    if not caps:
        lines.append("| （无） | — | — | — | — |")

    lines += ["", "## 待复核与过期文档", "", "| 文档 | 原因 |", "|---|---|"]
    # 派生文档由机器复算，不承担人工复核义务；排除它也避免与 registry 自指漂移。
    pending = []
    for path in sorted(reg):
        meta = reg[path] if isinstance(reg[path], dict) else {}
        if meta.get("kind") == "derived":
            continue
        status = str(meta.get("status", ""))
        reasons = []
        if _stale(meta.get("stale_after"), base):
            reasons.append(f"stale_after={meta.get('stale_after')} 已过期")
        if status in ("draft", "incomplete", "suspect", "stale"):
            reasons.append(f"status={status} 待人工复核")
        if reasons:
            pending.append(f"| {path} | {'；'.join(reasons)} |")
    lines.extend(pending or ["| （无） | — |"])
    if not reg:
        lines += ["| （尚未播种） | docs.registry 尚未播种；先运行 "
                  "`scripts/doc_lifecycle.py seed` |"]

    lines += ["", "## next_queue（前 5 条）", "", "| 编码 | 动作 | 等级 | 目标等级 |",
              "|---|---|---|---|"]
    for item in queue[:5]:
        lines.append(f"| {item.get('code', '')} | {item.get('action', '')} | "
                     f"{item.get('level', '')} | {item.get('target_level') or 'no_target'} |")
    if not queue:
        lines.append("| （空） | — | — | — |")

    total_docs = len(reg)
    covered_docs = sum(1 for meta in reg.values() if has_covers(meta))
    obligation_ok = sum(
        1 for meta in reg.values()
        if isinstance(meta, dict)
        and not any(is_blank_meta(meta.get(k)) for k in ("owner", "role", "stale_after")))
    stale_expired = sum(
        1 for meta in reg.values()
        if isinstance(meta, dict)
        and stale_after_state(meta.get("stale_after"), base) == "expired")
    stale_unknown = sum(
        1 for meta in reg.values()
        if isinstance(meta, dict)
        and stale_after_state(meta.get("stale_after"), base) == "unknown")
    lines += [
        "", "## 文档生命周期指标口径", "",
        "> 0 表示「判据已执行且无命中」；n/a 表示前置数据缺失、判据不适用。"
        "所有数字都由 `scripts/doc_lifecycle.py gate` 的同名判据复算。", "",
        "| 指标 | 判据 | 已判 | 计数 |", "|---|---|---|---|",
        f"| 覆盖完整 | covers.codes / covers.decisions 非空 | {total_docs} | "
        f"{total_docs - covered_docs}（真实覆盖 {covered_docs}/{total_docs}） |",
        f"| 义务已声明 | owner / role / stale_after 已填写 | {total_docs} | "
        f"{total_docs - obligation_ok} |",
        f"| 过期 | _stale_after_expired(value, as_of={base.isoformat() if base else 'n/a'}) | "
        f"{stale_expired + (total_docs - stale_unknown - stale_expired)} | {stale_expired} |",
        f"| 无法判过期 | _stale_after_expired(...) == unknown | {total_docs} | {stale_unknown} |",
    ]

    lines += ["", "## 最近变更", "", "| seq | 类型 | 摘要 |", "|---|---|---|"]
    for ev in events[-3:]:
        changes = ev.get("changes", {}) or {}
        keys = sorted(k for k, v in changes.items() if v)
        summary = ", ".join(f"{k}={len(changes[k]) if isinstance(changes[k], list) else 1}"
                            for k in keys) or "无结构化变更"
        lines.append(f"| {ev.get('seq', '')} | {ev.get('type', '')} | {summary} |")
    if not events:
        lines.append("| （无） | — | — |")
    lines.append("")
    return "\n".join(lines)


def build_docs(target: Path, registry: dict, ledger: dict) -> dict[str, str]:
    code = str(registry.get("project", {}).get("code", "PROJ")).upper()
    name = registry.get("project", {}).get("name", code)
    caps = iter_caps(registry, ledger)
    modules = registry.get("modules", [])
    cm = ledger.get("capability_model", {})
    summary = cm.get("summary", {}) or {}
    completion = summary.get("overall_completion", "")
    level_dist = summary.get("level_distribution", {}) or {}

    goals = [
        f"覆盖 {len(modules)} 个模块、{len(caps)} 个能力点，能力编码为唯一身份证。",
        "完成度只能由真实证据派生；证据消失则等级回落。",
        "每个能力点都能对应到文档、测试、实现代码与账本决策。",
    ]
    brief = [
        f"# PROJECT_BRIEF · {code} {name}",
        "",
        "> 本文件由 `scripts/rebuild_docs.py` 从 registry 与账本重建。"
        "请勿手改；修改事实源后重新生成。",
        "",
        "## 为什么",
        "",
        str(ledger.get("purpose", "让决策、能力与证据收敛到单一事实源。")),
        "",
        "## 目标",
        "",
        *(f"- {g}" for g in goals),
        "",
        "## 现状（由账本派生）",
        "",
        f"- 整体完成度：{completion if completion != '' else '尚未生成'}",
        f"- 等级分布：{json.dumps(level_dist, ensure_ascii=False, sort_keys=True) if level_dist else '尚未生成'}",
        f"- 决策数：{len(ledger.get('entries', []))}",
        "",
        "## 边界 / 状态词",
        "",
        "- 决策：`proposed` / `decided` / `done` / `deferred` / `superseded`；",
        "- 成熟度：`L0` 规划 → `L1` 契约 → `L2` 实现 → `L3` 单测 → `L4` 运行验证 → `L5` 生产闭环；",
        "- 证据分层：`declared`（文件存在）/ `verified`（有通过的测试报告）。",
        "",
        "## 关联",
        "",
        "- `governance/registry.json`：唯一手写清单；",
        "- `governance/DECISION_LEDGER.json`：决策、历史、经验与能力派生结果；",
        "- `docs/generated/CAPABILITY_INDEX.md`：编码 ↔ 证据对应表。",
        "",
    ]

    module_lines = [
        f"# MODULE_MAP · {code}",
        "",
        "> 由单一事实源重建；`src` 是组件树扫描入口。",
        "",
        "## 模块与能力编码",
        "",
        "| 模块 | 名称 | 扫描入口 | 能力编码 |",
        "|---|---|---|---|",
    ]
    for mod in modules:
        mcode = str(mod.get("code", "CORE")).upper()
        mine = [c["code"] for c in caps if c["module_code"] == mcode]
        src = ", ".join(mod.get("src", []) or []) or "（无）"
        module_lines.append(f"| {mcode} | {mod.get('name', mcode)} | {src} | {', '.join(mine) or '（无）'} |")
    module_lines.extend(["", "## 边界", "", "- 模块边界来自 registry `modules[].src`，不是自动猜测；", "- 架构树由生成器从真实目录重算。", ""])

    cap_lines = [
        f"# CAPABILITY_INDEX · {code}",
        "",
        "> 每个编码对应文档 / 测试 / 代码 / 账本决策；路径相对项目根。",
        "",
        "| 编码 | 等级 | 证据 | 文档 | 测试 | 代码 | 决策 |",
        "|---|---|---|---|---|---|---|",
    ]
    for cap in caps:
        art = artifact_paths(cap)
        def cell(items: list[str]) -> str:
            cleaned = [rel_path(x, target) for x in items]
            return ", ".join(f"`{x}`" for x in cleaned) if cleaned else "—"
        cap_lines.append(
            f"| {cap['code']} | L{cap['level']}/{cap['tier']} | {cap['name']} | "
            f"{cell(art['docs'])} | {cell(art['tests'])} | {cell(art['code'])} | "
            f"{', '.join(cap['entry_ids']) or '—'} |"
        )
    cap_lines.extend([
        "",
        "## 关联",
        "",
        "- `governance/CODE_INDEX.json`：机器可读编码索引（含 git 提交映射）；",
        "- `docs/STANDARD.md`：命名、状态词与更新触发点。",
        "",
    ])

    return {
        "PROJECT_BRIEF.md": "\n".join(brief),
        "MODULE_MAP.md": "\n".join(module_lines),
        "CAPABILITY_INDEX.md": "\n".join(cap_lines),
        "PROJECT_STATE.md": build_project_state(target, registry, ledger),
    }


# --------------------------------------------------------------------------- #
# 图纸派生：把「第三套真相」接进文档派生链
# --------------------------------------------------------------------------- #

BLUEPRINT_MAP_DOC = "ARCHITECTURE_MAP.html"
BLUEPRINT_CHAIN_DOC = "EVIDENCE_CHAIN.md"
BLUEPRINT_DOCS = (BLUEPRINT_MAP_DOC, BLUEPRINT_CHAIN_DOC)
# 方法倉自我評估文檔不進項目級 docs/generated/（見 file_layout 分層）。
METHOD_ONLY_DOCS = {BLUEPRINT_CHAIN_DOC}


def target_for_doc(target: Path, project_out: Path, name: str) -> tuple[str, Path]:
    if name in METHOD_ONLY_DOCS:
        return f"verification/generated/{name}", target / "verification" / "generated" / name
    return f"docs/generated/{name}", project_out / name


def _import_blueprint():
    """在进程内复用 blueprint 包。

    blueprint 是**包**（内部用相对导入），按脚本直接跑会报
    "attempted relative import"；这里把仓库根放进 sys.path 后按包导入，
    等价于 `python3 -m blueprint.cli ...`，但不落中间 JSON 文件。
    """
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    from blueprint.graph import build_from_source
    from blueprint.render import render_map
    from blueprint.template import template_for
    return build_from_source, render_map, template_for


def build_blueprint_graph(target: Path, registry_path: Path) -> dict | None:
    """扫描源码 + registry 得到图纸；blueprint 不可用时返回 None。

    数据源与 `python3 -m blueprint.cli scan --root . --registry governance/registry.json`
    完全一致（同一解析模板、同一扩展名口径），只是省掉中间 JSON。
    """
    try:
        build_from_source, _render_map, template_for = _import_blueprint()
    except ImportError:
        return None
    template = template_for(target)
    return build_from_source(
        target,
        registry_path if registry_path.exists() else None,
        extensions=tuple(template["extensions"]),
        template=template,
    )


def _blueprint_impl_by_code(graph: dict) -> dict[str, list[str]]:
    """图纸视角的实现载体：能力码 → 被 contains 的组件路径（扫描得到的 .py 模块）。"""
    nodes = {n["id"]: n for n in graph.get("nodes", []) if isinstance(n, dict)}
    out: dict[str, list[str]] = {}
    for edge in graph.get("edges", []):
        if not isinstance(edge, dict) or edge.get("kind") != "contains":
            continue
        frm, to = str(edge.get("from", "")), str(edge.get("to", ""))
        if not frm.startswith("capability:"):
            continue
        node = nodes.get(to, {})
        if node.get("type") != "component":
            continue
        code = str((node.get("meta") or {}).get("code") or frm.split(":", 1)[1])
        out.setdefault(code, []).append(str(node.get("path") or to.split(":", 1)[1]))
    return {code: sorted(set(paths)) for code, paths in out.items()}


def build_evidence_chain(graph: dict, registry: dict, ledger: dict) -> str:
    """证据链摘要：能力码 → 实现载体 → 单测 → 测试记录 → 等级 / 证据分层。

    与 CAPABILITY_INDEX 的分工：那份按**账本声明**列；这份多一列**图纸扫描**
    得到的实现载体——图纸是独立扫描源码 + registry 得到的第三视角，能暴露
    「声明的实现载体不在扫描范围内」这类漂移（例如 HTML 模板这类非 Python
    模块，图纸扫不到，但它确实承载实现，需要人工确认而不是当成缺失）。
    """
    caps = iter_caps(registry, ledger)
    scanned = _blueprint_impl_by_code(graph)
    nodes = [n for n in graph.get("nodes", []) if isinstance(n, dict)]
    kinds: dict[str, int] = {}
    for n in nodes:
        kinds[str(n.get("type", ""))] = kinds.get(str(n.get("type", "")), 0) + 1
    edge_kinds: dict[str, int] = {}
    for e in graph.get("edges", []):
        if isinstance(e, dict):
            k = str(e.get("kind", ""))
            edge_kinds[k] = edge_kinds.get(k, 0) + 1

    def cell(items) -> str:
        vals = [str(x) for x in (items or []) if str(x)]
        return ", ".join(f"`{v}`" for v in vals) if vals else "—"

    lines = [
        "# EVIDENCE_CHAIN · 证据链摘要",
        "",
        "> 由 `scripts/rebuild_docs.py --with-blueprint` 从「账本 + registry + 架构图纸」派生；"
        "派生文档禁止手改。",
        "> 同一份输入 → 逐字节相同的产物；`scripts/check.sh` 的文档生命周期阶段会逐字节比对本文件。",
        "",
        "## 图纸概况",
        "",
        f"- 图纸 schema：`{graph.get('schema', 'n/a')}`",
        f"- 节点：系统 {kinds.get('system', 0)} / 模块 {kinds.get('module', 0)} / "
        f"组件 {kinds.get('component', 0)} / 能力点 {kinds.get('capability', 0)}",
        f"- 边：contains {edge_kinds.get('contains', 0)} / depends {edge_kinds.get('depends', 0)}",
        "- 数据源：`python3 -m blueprint.cli scan --root . --registry governance/registry.json`",
        "",
        "## 能力点 → 实现载体 → 证据",
        "",
        "| 能力编码 | 名称 | 等级/分层 | 声明实现载体（registry） | 图纸实现载体（扫描） | "
        "单测 | 测试记录 | 决策 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for cap in caps:
        code = str(cap["code"])
        ev = cap.get("evidence", {}) or {}
        lines.append(
            f"| {code} | {cap['name']} | L{cap['level']}/{cap['tier']} | "
            f"{cell(cap.get('impl'))} | {cell(scanned.get(code))} | "
            f"{cell(ev.get('unit_test'))} | {cell(ev.get('test_record'))} | "
            f"{', '.join(cap['entry_ids']) or '—'} |"
        )
    if not caps:
        lines.append("| （无） | — | — | — | — | — | — | — |")

    # 声明了但图纸扫不到的载体：图纸只扫 .py 模块，其他形态（HTML 模板等）
    # 仍可能是真实实现载体——列出来让人看见，而不是默默消失。
    unmatched: list[str] = []
    for cap in caps:
        code = str(cap["code"])
        found = set(scanned.get(code, []))
        for impl in cap.get("impl", []) or []:
            path = str(impl)
            if path and path not in found:
                unmatched.append(f"| {code} | `{path}` |")
    lines += [
        "",
        "## 声明了但图纸未收录的实现载体",
        "",
        "> 图纸（`blueprint.cli scan`）只收录 Python 模块（`*.py`）；治理侧绑定判据"
        "（`binding_advisory.SymbolIndex`）同样只做 Python 符号级解析。以下声明不是 .py 模块，"
        "两套口径都看不见它们：它们仍可能是真实实现载体（如 HTML 模板），"
        "但**声明存在 ≠ 证据可核对**——不可符号级解析的载体不能作为 `verified` 的证据依据。"
        "需要人工确认载体形态，或把实现收敛到可核对载体。",
        "",
        "| 能力编码 | 声明路径 |",
        "|---|---|",
    ]
    lines.extend(unmatched or ["| （无） | — |"])
    lines += [
        "",
        "## 关联",
        "",
        "- `docs/generated/ARCHITECTURE_MAP.html`：架构地图（点模块卡片展开组件）；",
        "- `docs/generated/CAPABILITY_INDEX.md`：按账本声明列的对应表；",
        "- `governance/registry.json`：唯一手写清单；",
        "- `governance/DECISION_LEDGER.json`：等级与证据分层的派生来源。",
        "",
    ]
    return "\n".join(lines)


def build_blueprint_docs(registry: dict, ledger: dict, graph: dict) -> dict[str, str]:
    """图纸产物：架构地图（HTML，可点击展开）+ 证据链摘要（Markdown）。"""
    _build_from_source, render_map, _template_for = _import_blueprint()
    return {
        BLUEPRINT_MAP_DOC: render_map(graph),
        BLUEPRINT_CHAIN_DOC: build_evidence_chain(graph, registry, ledger),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", default=".", help="项目根目录")
    ap.add_argument("--out-dir", help="文档输出目录（默认 <target>/docs/generated）")
    ap.add_argument("--force", action="store_true", help="覆盖已存在文档")
    ap.add_argument("--check", action="store_true",
                    help="只读比对：与重算结果不一致即列出文件并返回非 0，不写盘")
    ap.add_argument("--doc", action="append", default=[],
                    help="--check 时只比对指定文件名（可重复）；默认比对全部")
    ap.add_argument("--strict", action="store_true",
                    help="--check 的显式阻断语义；mismatch 一律非 0，not_applicable 永不阻断")
    ap.add_argument("--dry-run", action="store_true", help="只打印摘要，不写文件")
    ap.add_argument("--with-blueprint", action="store_true",
                    help="把架构图纸产物一并派生（架构地图 HTML + 证据链摘要 MD）")
    ap.add_argument("--json", action="store_true", help="输出机器可读摘要")
    args = ap.parse_args(argv)

    target = Path(args.target).expanduser().resolve()
    gov = target / "governance"
    if not (gov / "registry.json").exists():
        print("缺少 governance/registry.json", file=sys.stderr)
        return 2
    registry = load_json(gov / "registry.json", "registry")
    ledger_path = gov / "DECISION_LEDGER.json"
    ledger = load_json(ledger_path, "账本") if ledger_path.exists() else {}
    docs = build_docs(target, registry, ledger)
    # 图纸产物始终参与 --check 比对（漂移要能被发现），但只有显式 --with-blueprint
    # 才落盘：图纸产物是 on-demand 派生物，不该在没要求时改写工作区。
    graph = build_blueprint_graph(target, gov / "registry.json")
    blueprint_docs: dict[str, str] = {}
    if graph is not None:
        blueprint_docs = build_blueprint_docs(registry, ledger, graph)
        docs.update(blueprint_docs)
    else:
        print("[WARN] blueprint 包不可用：跳过图纸产物派生（其余文档不受影响）", file=sys.stderr)
    out = Path(args.out_dir).expanduser().resolve() if args.out_dir else target / "docs" / "generated"

    if args.check:
        mismatches = []
        not_applicable = []
        wanted_docs = set(args.doc) or set(docs)
        checked = 0
        for name, content in sorted(docs.items()):
            if name not in wanted_docs:
                continue
            rel, path = target_for_doc(target, out, name)
            presence = presence_for(rel)  # 唯一事实源：file_layout.ENTRIES
            if not path.exists() and presence == "on-demand":
                not_applicable.append({
                    "path": rel, "class": "not_applicable",
                    "reason": "file_layout presence=on-demand：未生成属正常，不判缺失"})
                continue
            checked += 1
            if not path.exists():
                mismatches.append({
                    "path": rel, "class": "missing",
                    "reason": f"file_layout presence={presence or 'unregistered'}：必需文件缺失"})
            elif path.read_text(encoding="utf-8") != content:
                mismatches.append({
                    "path": rel, "class": "hand-edited",
                    "reason": "与重算结果不一致：派生文档禁止手改"})
        counts = {
            "checked": checked,
            "missing": sum(1 for m in mismatches if m["class"] == "missing"),
            "hand_edited": sum(1 for m in mismatches if m["class"] == "hand-edited"),
            "not_applicable": len(not_applicable),
            "mismatch": len(mismatches),
        }
        report = {"schema": "doc-rebuild-check/1", "ok": not mismatches,
                  "strict": bool(args.strict), "mismatches": mismatches,
                  "not_applicable": not_applicable, "counts": counts,
                  "files": len(wanted_docs), "checked": checked,
                  "blueprint": {"available": graph is not None,
                                "docs": sorted(blueprint_docs)}}
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if not mismatches else 1

    statuses = {}
    for name, content in docs.items():
        if name in blueprint_docs and not args.with_blueprint and not args.dry_run:
            statuses[name] = "skipped"
            continue
        _rel, path = target_for_doc(target, out, name)
        statuses[name] = "dry-run" if args.dry_run else write_if_absent(path, content, args.force)
        if not args.dry_run and args.json is False:
            print(f"[{statuses[name]}] {path}")

    summary = {"schema": "doc-rebuild/1", "out_dir": rel_path(out, target),
               "files": statuses, "capabilities": len(iter_caps(registry, ledger)),
               "blueprint": {
                   "available": graph is not None,
                   "docs": sorted(blueprint_docs),
                   "requested": bool(args.with_blueprint),
                   "written": sorted(n for n in blueprint_docs
                                     if statuses.get(n) == "written"),
               }}
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
    elif args.dry_run:
        print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
        print("\n--- 预览 PROJECT_BRIEF.md ---\n" + docs["PROJECT_BRIEF.md"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
