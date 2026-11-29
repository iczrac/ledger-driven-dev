"""「模块图」样板行的渲染器：一份数据模型 → 一张单文件 HTML。

这一页要证明的事
----------------
「模块」这一行图纸，在**目标 / 现状 / 规划 / 影响**四个状态列里并排放，能不能让
非程序员一眼看出哪里不一样。所以页面只有三件事是硬要求：

1. **同一个模块在四列里行对齐**（版面只算一次，见
   :func:`blueprint.module_row._assign_grid`）——否则没法横向对读；
2. **三种比对模式可切**（叠加 / 并排 / 差异）——并排是默认，叠加把四列压成一列
   看重合与差异，差异只列真的变了的地方；
3. **中文主标签 + 能力码副标题**——主标签是人话（能力名 / 模块名），能力码是
   副标题（给人回查账本的钥匙），不把能力码当主标签。

三种模式怎么共用一份版面
----------------------
模式切换**不重新排版**：四种模式的每一行都用模型里那一行**同一个行号**
（``row["grid"][state]["row"]``），所以切模式时模块不会跳位。差异模式只在该行
有差异项时点亮，别的行灰掉。

视觉规范
--------
配色**沿用项目既有约定**，不另发明：

* 证据四态的固定色：绿=有摘要且匹配、红=摘要不符、黄=仅路径、灰=缺失，
  取自 ``blueprint/render.py`` 的 ``_GREEN`` / ``_RED`` / ``_YELLOW`` / ``_MUTED``
  与 ``render_diff`` 的三色淡底；
* 版面底色与卡片沿用 ``render_map`` 的 HTML（同一套蓝/白/灰），两个页面放在
  一处看不会像两个产品。

数据纪律
--------
页面里**每个数字都来自账本**，不许写死；页脚给出各输入文件的 sha256 与模型
摘要，同一输入必得同一输出。
"""

from __future__ import annotations

import json
from typing import Any
from xml.sax.saxutils import escape

from .module_row import DIFF_TITLE, STATE_KEYS

# 与 render_map 同一套底色与卡片（同一产品的两个视图）。
_PAGE_BG = "#f7fafd"
_CARD_BG = "#ffffff"
_BORDER = "#d7e3ef"
_ACCENT = "#4b83c4"
_HERO_BG = "#123a5e"
_HERO_SUB = "#bcd6ef"
_INK = "#1b2430"
_MUTED = "#5c6b7a"
_TINT = "#f3f7fb"
_ORANGE = "#e2681a"

_CSS = """
*{box-sizing:border-box}
body{margin:0;padding:18px 22px 32px;font-family:"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;
 color:#1b2430;background:#f7fafd}
.hero{background:#123a5e;color:#fff;border-radius:10px;padding:14px 18px}
.hero h1{margin:0 0 4px;font-size:21px}
.hero .sub{margin:0;font-size:12px;color:#bcd6ef}
.bar{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin:12px 0}
.legend{display:flex;gap:14px;align-items:center;flex-wrap:wrap;font-size:12px;color:#5c6b7a}
.sw{display:inline-block;width:13px;height:13px;border-radius:3px;vertical-align:-2px;margin-right:4px}
button{font:inherit;font-size:12px;padding:5px 12px;border:1px solid #4b83c4;background:#fff;color:#123a5e;
 border-radius:6px;cursor:pointer}
button.on{background:#123a5e;color:#fff;border-color:#123a5e}
.note{font-size:12px;color:#5c6b7a}
.matrix{background:#fff;border:1px solid #d7e3ef;border-radius:10px;padding:10px 12px;overflow-x:auto}
.row{display:grid;grid-template-columns:var(--c1) repeat(4,var(--c2));gap:0 12px;align-items:stretch;
 border-bottom:1px solid #eef3f8}
.row.ovl,.row.dif{grid-template-columns:var(--c1) 1fr}
.row.head{font-weight:700;color:#123a5e;font-size:13px;border-bottom:2px solid #d7e3ef}
.row.head .h{background:#eaf2fc;border-radius:6px;padding:7px 10px}
.row.last{border-bottom:none}
.cell{padding:7px 4px;min-width:0;font-size:13px}
.modcell{display:flex;align-items:center;gap:6px;padding-left:0}
.caret{cursor:pointer;color:#4b83c4;font-size:11px;user-select:none;width:12px;display:inline-block}
.modname{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;cursor:pointer}
.modname:hover{color:#185fa5;text-decoration:underline}
.modpath{font-size:11px;color:#5c6b7a;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.badge{display:inline-block;font-size:10px;border-radius:7px;padding:0 5px;margin-left:4px;vertical-align:1px}
.code{font-size:11px;color:#5c6b7a;display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.caplist{font-size:12px;line-height:1.7}
.caplist.capclosed{display:none}
.capwrap{margin-bottom:4px}
.capitem{cursor:pointer;border-radius:5px;padding:0 3px}
.capitem:hover{background:#f3f7fb}
.capname{font-weight:600}
.st{display:inline-block;font-size:10px;border-radius:7px;padding:0 5px;margin-left:4px}
.empty{color:#5c6b7a;font-size:12px;font-style:normal}
.emptybox{background:#f3f7fb;border-radius:6px;padding:6px 8px;color:#5c6b7a;font-size:12px}
.kv{font-size:12px;line-height:1.7}
.kv b{font-weight:600}
.chip{display:inline-block;font-size:10px;border-radius:7px;padding:0 5px;margin:0 3px 3px 0}
.detail{margin-top:8px;border-top:1px dashed #d7e3ef;padding-top:6px;font-size:12px;line-height:1.7}
.detail h4{margin:6px 0 3px;font-size:12px;color:#123a5e}
.detail code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;color:#1b2430}
.hidden{display:none}
/* ---- 三种模式：共用同一份行号，切模式不重排 ---- */
body.overlay .sideonly{display:none}
body.overlay .overlayonly{display:block}
body.diff .sideonly{display:none}
body.diff .diffonly{display:block}
/* 差异模式：只留真有变化的行；表头永远留着 */
body.diff .diffonly .row:not(.hot):not(.head){display:none}
.diffrow .cell{opacity:.34}
.diffrow.hot{opacity:1}
.diffrow.hot .modname{color:#e2681a}
/* 三个矩阵默认只显示并排那一个 */
.overlayonly,.diffonly{display:none}
.foot{margin-top:14px;font-size:11px;color:#5c6b7a;line-height:1.8}
.foot code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.legendtitle{font-weight:700;color:#123a5e}
"""

_JS = """
function setMode(m){
  var b=document.body;
  b.className=b.className.replace(/\\b(side|overlay|diff)\\b/g,' ').replace(/\\s+/g,' ').trim();
  b.classList.add(m);
  var bs=document.querySelectorAll('.bar button[data-mode]');
  for(var i=0;i<bs.length;i++){
    bs[i].className=(bs[i].getAttribute('data-mode')===m)?'on':'';
  }
}
/* 点模块名 → 展开/收起该模块的能力点清单（四个状态列共用同一行，不重排） */
function toggleMod(el){
  var row=el.closest('.row');
  if(!row){return;}
  var list=row.querySelector('.caplist');
  if(!list){return;}
  list.className=(list.className.indexOf('capclosed')>=0)?'caplist':'caplist capclosed';
  var caret=row.querySelector('.caret');
  if(caret){caret.textContent=(list.className.indexOf('capclosed')>=0)?'\\u25b8':'\\u25be';}
}
/* 点能力点 → 展开它的 impl / 单测 / 测试记录 / 证据来源 */
function toggleCap(el){
  var wrap=el.parentNode;
  var d=wrap?wrap.querySelector('.detail'):null;
  if(!d){return;}
  d.className=(d.className.indexOf('hidden')>=0)?'detail':'detail hidden';
}
function toggleAll(open){
  var ds=document.querySelectorAll('.detail');
  for(var i=0;i<ds.length;i++){
    ds[i].className=open?'detail':'detail hidden';
  }
  var ls=document.querySelectorAll('.caplist');
  for(var j=0;j<ls.length;j++){
    ls[j].className=open?'caplist':'caplist capclosed';
  }
}
"""


def _esc(value: object) -> str:
    return escape(str(value if value is not None else ""), {'"': "&quot;", "'": "&apos;"})


def _short(value: object, limit: int) -> str:
    text = str(value if value is not None else "")
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _swatch(fg: str, bg: str, label: str) -> str:
    return (f'<span class="sw" style="background:{_esc(bg)};border:1px solid {_esc(fg)}"></span>'
            f'{_esc(label)}')


def _state_chip(state: str, model: dict) -> str:
    """证据四态的小徽章：固定配色 + 中文说法（措辞取自 evidence.ledger）。"""
    color = (model.get("state_color") or {}).get(state) or {}
    tag = (model.get("state_tag") or {}).get(state, state)
    return (f'<span class="st" style="background:{_esc(color.get("bg", "#f3f7fb"))};'
            f'color:{_esc(color.get("fg", "#5c6b7a"))}" '
            f'title="{_esc((model.get("state_label") or {}).get(state, state))}">{_esc(tag)}</span>')


def _diff_chip(kind: str, model: dict) -> str:
    color = (model.get("diff_color") or {}).get(kind) or {}
    title = (model.get("diff_title") or {}).get(kind, kind)
    return (f'<span class="st" style="background:{_esc(color.get("bg", "#f3f7fb"))};'
            f'color:{_esc(color.get("fg", "#5c6b7a"))}">{_esc(title)}</span>')


def _cap_detail(cap: dict, model: dict) -> str:
    """能力点的钻取面板：impl / 单测 / 测试记录 / 证据来源与四态。"""
    parts: list[str] = ['<div class="detail hidden">']

    impl = cap.get("impl") or []
    tests = cap.get("tests") or []
    records = cap.get("test_records") or []
    parts.append("<h4>实现载体（impl）</h4>")
    if impl:
        parts.append("".join(f"<code>{_esc(p)}</code><br>" for p in impl))
    else:
        parts.append('<div class="empty">尚未声明实现载体</div>')

    parts.append("<h4>单测与测试记录</h4>")
    if tests or records:
        parts.append("".join(f"<code>{_esc(p)}</code><br>" for p in tests + records))
    else:
        parts.append('<div class="empty">尚未声明单测 / 测试记录</div>')

    parts.append("<h4>证据来源与四态</h4>")
    items = (cap.get("evidence") or {}).get("items") or []
    if items:
        for item in items:
            bound = "已绑定摘要" if item.get("bound") else "无摘要绑定"
            parts.append(
                f'<div><code>{_esc(item.get("path"))}</code> '
                f'{_state_chip(str(item.get("state") or ""), model)} '
                f'<span class="note">{_esc(item.get("kind_label"))} · {_esc(bound)}</span></div>')
    else:
        parts.append('<div class="empty">暂无证据记录</div>')
    parts.append("</div>")
    return "".join(parts)


def _cap_item(cap: dict, model: dict) -> str:
    """一个能力点：中文主标签 + 能力码副标题 + 四态徽章 + 可展开的钻取面板。

    钻取面板（impl / 单测 / 测试记录 / 证据来源四态）紧跟在这个能力点下面，
    所以「点能力点 → 看它的实现与证据」是就地展开，不用跳页。
    """
    states = (cap.get("evidence") or {}).get("counts") or {}
    chips = "".join(
        _state_chip(state, model) + f'<span class="badge" style="background:#eef3f8;color:#5c6b7a">{n}</span>'
        for state, n in states.items() if n
    )
    tier = str(cap.get("tier") or "")
    tier_bg = "#e8f5e9" if tier == "verified" else "#f3f7fb"
    tier_fg = "#2e7d32" if tier == "verified" else "#5c6b7a"
    return (
        '<div class="capwrap">'
        f'<div class="capitem" onclick="toggleCap(this)" '
        'title="点击展开 impl / 单测 / 测试记录 / 证据来源">'
        f'<span class="capname">{_esc(_short(cap.get("name"), 34))}</span>'
        f'<span class="badge" style="background:{tier_bg};color:{tier_fg}">{_esc(tier or "—")}</span>'
        f'{chips}'
        f'<span class="code">{_esc(cap.get("code"))}</span>'
        '</div>'
        f'{_cap_detail(cap, model)}'
        '</div>'
    )


def _cell_goal(row: dict, model: dict) -> str:
    """目标列。账本 goals.items 为空时**如实说未登记**（短标记，长的解释在页头说一次）。"""
    cell = row["cells"]["goal"]
    if not cell.get("available"):
        return ('<div class="emptybox" title="账本 goals.items 是空数组，没有登记任何目标">未登记</div>')
    if not cell.get("count"):
        return '<div class="emptybox">本模块暂无登记目标</div>'
    goals = {g["id"]: g for g in (model.get("goals") or [])}
    out = ['<div class="caplist">']
    for gid in cell.get("goal_ids") or []:
        goal = goals.get(gid, {})
        out.append(f'<div><b>{_esc(_short(goal.get("description"), 40))}</b>'
                   f'<span class="code">{_esc(gid)}</span></div>')
    out.append("</div>")
    return "".join(out)


def _cell_current(row: dict, model: dict) -> str:
    """现状列：摘要（能力点数 / 最高等级 / 证据四态合计）+ 可展开的能力点清单。

    能力点清单**默认收起**——24 个模块全铺开没法读（这正是要折叠的原因）；
    点模块名展开，点能力点再看它的 impl / 单测 / 测试记录 / 证据来源。
    """
    cell = row["cells"]["current"]
    if not cell.get("count"):
        return '<div class="emptybox">本模块未登记能力点</div>'
    states = cell.get("states") or {}
    chips = "".join(
        _state_chip(state, model) + f'<span class="badge" style="background:#eef3f8;color:#5c6b7a">{n}</span>'
        for state, n in states.items() if n
    )
    out = [
        f'<div class="kv"><b>{cell.get("count")}</b> 个能力点'
        f' · 最高 { _esc(cell.get("level_max") or "—") }</div>',
        f'<div class="kv">{chips}</div>',
        '<div class="caplist capclosed">',
    ]
    for cap in row.get("capabilities") or []:
        out.append(_cap_item(cap, model))
    out.append("</div>")
    return "".join(out)


def _cell_plan(row: dict, model: dict) -> str:
    """规划列：下一轮队列 + 工作项。"""
    cell = row["cells"]["plan"]
    if not cell.get("count"):
        return '<div class="emptybox">本模块暂无规划条目</div>'
    out = ['<div class="caplist">']
    for item in cell.get("queue") or []:
        out.append(
            f'<div><b>{_esc(_short(item.get("name"), 32))}</b>'
            f'<span class="badge" style="background:#eaf2fc;color:#185fa5">'
            f'{_esc(item.get("level"))} → {_esc(item.get("target_level"))}</span>'
            f'<span class="code">{_esc(item.get("code"))} · {_esc(item.get("action"))}</span></div>')
    for item in cell.get("work_items") or []:
        sev = str(item.get("severity") or "")
        bg = "#ffebee" if sev == "high" else "#fff8e1"
        fg = "#c62828" if sev == "high" else "#ef6c00"
        out.append(
            f'<div><b>{_esc(_short(item.get("title"), 34))}</b>'
            f'<span class="badge" style="background:{bg};color:{fg}">{_esc(sev or "—")}</span>'
            f'<span class="code">{_esc(item.get("id"))} · {_esc(item.get("detail"))}</span></div>')
    out.append("</div>")
    return "".join(out)


def _cell_impact(row: dict, model: dict) -> str:
    """影响列：谁依赖本模块（depends 反向邻接）。"""
    impact = row["cells"]["impact"]
    if not impact.get("affected_module_count"):
        return '<div class="emptybox">无模块依赖本模块</div>'
    paths = impact.get("affected_module_paths") or []
    chips = "".join(
        f'<span class="chip" style="background:#eaf2fc;color:#185fa5">{_esc(p)}</span>'
        for p in paths)
    caps = impact.get("affected_capabilities") or []
    cap_html = ""
    if caps:
        cap_html = ('<div class="kv" style="margin-top:4px">波及能力点 '
                    + "、".join(_esc(c) for c in caps[:6])
                    + (f' 等 {len(caps)} 个' if len(caps) > 6 else "") + "</div>")
    return (f'<div class="kv"><b>{impact.get("affected_module_count")}</b> 个模块依赖本模块'
            f' · <span class="note">{impact.get("affected_component_count")} 个组件被依赖</span></div>'
            f'<div>{chips}</div>{cap_html}')


def _cell_overlay(row: dict, model: dict) -> str:
    """叠加模式的一格：把四列压到一起看重合与差异。"""
    cell = row["cells"]
    parts: list[str] = []
    cur = cell["current"]
    parts.append(
        f'<div class="kv"><b>现状</b> {cur.get("count")} 个能力点'
        f' · 最高 {_esc(cur.get("level_max") or "—")}</div>')
    states = cur.get("states") or {}
    if states:
        parts.append('<div class="kv">' + "".join(
            _state_chip(state, model) + f'<span class="badge" style="background:#eef3f8;color:#5c6b7a">{n}</span>'
            for state, n in states.items() if n) + "</div>")
    plan = cell["plan"]
    parts.append(f'<div class="kv"><b>规划</b> {plan.get("count")} 条'
                 + (f'（队列 {len(plan.get("queue") or [])} · 工作项 {len(plan.get("work_items") or [])}）'
                    if plan.get("count") else "") + "</div>")
    goal = cell["goal"]
    parts.append(
        f'<div class="kv"><b>目标</b> ' +
        (f'{goal.get("count")} 项' if goal.get("available") and goal.get("count")
         else f'<span class="empty">{_esc(goal.get("note") or "目标未登记")}</span>') + "</div>")
    impact = cell["impact"]
    parts.append(f'<div class="kv"><b>影响</b> {impact.get("affected_module_count")} 个模块依赖</div>')
    return "".join(parts)


def _diff_row(row: dict, model: dict, diff_map: dict[str, list[dict]]) -> str:
    """差异模式的一行：只列真的变了的能力点。"""
    entries = diff_map.get(row["id"]) or []
    out = ['<div class="kv">']
    for entry in entries:
        out.append(
            f'<div>{_diff_chip(str(entry.get("kind")), model)} '
            f'<b>{_esc(_short(entry.get("name"), 26))}</b>'
            f'<span class="code">{_esc(entry.get("code"))} · {_esc(entry.get("detail"))}</span></div>')
    if not entries:
        out.append('<div class="empty">本模块无状态变化</div>')
    out.append("</div>")
    return "".join(out)


def _render_row(row: dict, model: dict, diff_map: dict[str, list[dict]],
                hot: bool) -> str:
    """一行模块：模块名列 + 四状态列（叠加 / 差异模式另有一套）。"""
    grid = row["grid"]
    indent = 12 * int(row.get("depth") or 0)
    caps = row.get("capabilities") or []
    caret = ('<span class="caret">▸</span>' if caps else '<span class="caret"></span>')
    modcell = (
        f'<div class="modcell" style="padding-left:{indent}px">'
        f'{caret}'
        f'<span style="min-width:0">'
        f'<span class="modname" onclick="toggleMod(this)" '
        f'title="点击展开 / 收起能力点清单">{_esc(_short(row.get("label"), 26))}</span>'
        f'<span class="modpath">'
        + (f'{_esc(row.get("path"))} · ' if row.get("path") else '')
        + f'{row.get("component_count")} 组件</span>'
        f'</span></div>')
    cells = {
        "goal": _cell_goal(row, model),
        "current": _cell_current(row, model),
        "plan": _cell_plan(row, model),
        "impact": _cell_impact(row, model),
    }
    parts = [f'<div class="row{" diffrow hot" if hot else ""}" data-row="{_esc(grid["goal"]["row"])}">']
    parts.append(f'<div class="cell">{modcell}</div>')
    for state in STATE_KEYS:
        parts.append(
            f'<div class="cell" style="grid-column:{grid[state]["column"]}">{cells[state]}</div>')
    parts.append("</div>")
    return "".join(parts)


def _render_overlay_row(row: dict, model: dict) -> str:
    grid = row["grid"]
    indent = 12 * int(row.get("depth") or 0)
    modcell = (
        f'<div class="modcell" style="padding-left:{indent}px">'
        f'<span class="modname">{_esc(_short(row.get("label"), 26))}</span>'
        f'<span class="modpath">{_esc(row.get("path"))}</span></div>')
    return (f'<div class="row ovl" data-row="{_esc(grid["goal"]["row"])}">'
            f'<div class="cell">{modcell}</div>'
            f'<div class="cell" style="grid-column:2">{_cell_overlay(row, model)}</div>'
            f'</div>')


def _render_diff_row(row: dict, model: dict, diff_map: dict[str, list[dict]]) -> str:
    grid = row["grid"]
    indent = 12 * int(row.get("depth") or 0)
    hot = bool(diff_map.get(row["id"]))
    modcell = (
        f'<div class="modcell" style="padding-left:{indent}px">'
        f'<span class="modname">{_esc(_short(row.get("label"), 26))}</span>'
        f'<span class="modpath">{_esc(row.get("path"))}</span></div>')
    return (f'<div class="row dif diffrow{" hot" if hot else ""}" data-row="{_esc(grid["goal"]["row"])}">'
            f'<div class="cell">{modcell}</div>'
            f'<div class="cell" style="grid-column:2">{_diff_row(row, model, diff_map)}</div>'
            f'</div>')


def render_module_row(model: dict) -> str:
    """把「模块行」数据模型渲染成单文件 HTML（零外部依赖，可离线打开）。

    :param model: :func:`blueprint.module_row.build_module_row` 的产物
    """
    summary = model.get("summary") or {}
    diff_map = {d["module_id"]: d.get("entries") or [] for d in (model.get("diff") or [])}
    rows = model.get("rows") or []

    parts: list[str] = []
    parts.append('<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="utf-8">')
    parts.append(f'<title>模块图 · 四状态对照 · {_esc(summary.get("modules", 0))} 个模块</title>')
    parts.append(f'<style>{_CSS}</style>')
    parts.append('</head>\n<body class="side" style="--c1:'
                 f'{model.get("label_col_width", 340)}px;--c2:'
                 f'{model.get("state_col_width", 300)}px">')

    # ---- 抬头 ----
    parts.append('<header class="hero">')
    parts.append('<h1>模块图 · 目标 / 现状 / 规划 / 影响 四状态对照</h1>')
    parts.append(
        f'<p class="sub">这是 7 行对象维度里的「模块」这一行样板：'
        f'{summary.get("modules", 0)} 个模块 × 4 个状态，'
        f'{summary.get("capabilities", 0)} 个能力点，'
        f'证据 {summary.get("evidence_total", 0)} 条。'
        f'同一个模块在四列里落在同一行，可横向对读。</p>')
    parts.append('</header>')

    # ---- 工具条：模式切换 + 图例 ----
    parts.append('<div class="bar">')
    parts.append('<div class="legend"><span class="legendtitle">比对模式：</span>')
    for key, title in (("side", "并排（默认）"), ("overlay", "叠加"), ("diff", "差异")):
        parts.append(f'<button type="button" data-mode="{_esc(key)}" '
                     f'onclick="setMode(\'{_esc(key)}\')">{_esc(title)}</button>')
    parts.append('</div>')
    parts.append('<div class="legend"><span class="legendtitle">证据四态：</span>')
    for state, label in (model.get("state_label") or {}).items():
        color = (model.get("state_color") or {}).get(state) or {}
        parts.append(_swatch(color.get("fg", "#5c6b7a"), color.get("bg", "#f3f7fb"), label))
    parts.append('</div>')
    parts.append('<div class="legend"><span class="legendtitle">差异：</span>')
    for kind, title in (model.get("diff_title") or {}).items():
        color = (model.get("diff_color") or {}).get(kind) or {}
        parts.append(_swatch(color.get("fg", "#5c6b7a"), color.get("bg", "#f3f7fb"), title))
    parts.append('</div>')
    parts.append('<div class="legend"><button type="button" onclick="toggleAll(true)">展开全部能力点</button>'
                 '<button type="button" onclick="toggleAll(false)">收起全部能力点</button></div>')
    parts.append('</div>')

    # ---- 目标列的真实状态提示（诚实：不编目标）----
    if not summary.get("goal_registered"):
        parts.append(
            '<div class="note" style="margin:0 0 10px">'
            '目标列当前没有真实数据：账本 <code>goals.items</code> 是空数组，'
            '因此「目标」列如实显示「目标未登记」，不用规划或现状冒充目标。</div>')

    # ---- 三种模式共用同一份行号：切模式不重排 ----
    head_cells = "".join(
        f'<div class="h">{_esc(col["title"])}'
        + (f'<div class="note" style="font-weight:400">{_esc(col.get("source"))}</div>'
           if col.get("source") else "")
        + '</div>'
        for col in (model.get("columns") or []))

    parts.append('<div class="matrix sideonly">')
    parts.append('<div class="row head">'
                 f'<div class="h">模块（图纸目录树）</div>{head_cells}</div>')
    for row in rows:
        parts.append(_render_row(row, model, diff_map, bool(diff_map.get(row["id"]))))
    parts.append('</div>')

    # 叠加模式
    parts.append('<div class="matrix overlayonly">')
    parts.append('<div class="row head ovl"><div class="h">模块</div>'
                 '<div class="h">四状态叠加（目标 · 现状 · 规划 · 影响）</div></div>')
    for row in rows:
        parts.append(_render_overlay_row(row, model))
    parts.append('</div>')

    # 差异模式
    parts.append('<div class="matrix diffonly">')
    parts.append('<div class="row head dif"><div class="h">模块</div>'
                 '<div class="h">状态变化（新增 / 消失 / 级别变化 / 证据态变化）</div></div>')
    for row in rows:
        parts.append(_render_diff_row(row, model, diff_map))
    parts.append('</div>')

    # ---- 页脚：可复算信息 ----
    parts.append('<footer class="foot">')
    parts.append('<div><b>数据来源</b>：'
                 + "、".join(f'<code>{_esc(p)}</code>' for p in sorted((model.get("sources") or {})))
                 + '</div>')
    if model.get("sources"):
        parts.append('<div><b>输入文件摘要（sha256）</b>：<br>'
                     + "".join(f'<code>{_esc(p)}</code> {_esc(d)}<br>'
                               for p, d in sorted((model.get("sources") or {}).items()))
                     + '</div>')
    parts.append(f'<div><b>模型摘要（sha256）</b>：<code>{_esc(model.get("digest"))}</code>'
                 '　——同输入必得同摘要；摘要变了说明事实源变了。</div>')
    parts.append('<div><b>怎么读</b>：一列一个状态，同一模块在四列里是同一行；'
                 '点模块看能力点与证据四态，点能力点看 impl / 单测 / 测试记录 / 证据来源。</div>')
    parts.append('</footer>')

    parts.append(f'<script>{_JS}</script>')
    parts.append('</body>\n</html>\n')
    return "\n".join(parts)


def render_module_row_json(model: dict) -> str:
    """把数据模型导出成 JSON（CLI --json 用）。"""
    return json.dumps(model, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
