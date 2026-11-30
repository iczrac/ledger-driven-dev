"""数据流行渲染器：首屏看哪个组件是热点，点开看谁流入、谁流出、波及谁。

版式沿用已验收的聚焦钻取：健康卡按档位排序、热点按被依赖度降序，灰卡默认
收起；点卡片展开四状态详情——现状/影响用真实 depends 边，目标/规划如实标注。
配色复用证据四态色板，不另发明。页面里每个数字都来自模型，页脚给摘要。
"""
from __future__ import annotations

import json
from xml.sax.saxutils import escape

_FG = {"attention": "#c62828", "warning": "#ef6c00",
       "ok": "#2e7d32", "empty": "#5c6b7a"}
_BG = {"attention": "#ffebee", "warning": "#fff8e1",
       "ok": "#e8f5e9", "empty": "#f3f7fb"}

_CSS = """
*{box-sizing:border-box}
body{margin:0;padding:18px 22px 32px;font-family:"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;color:#1b2430;background:#f7fafd}
.hero{background:#123a5e;color:#fff;border-radius:10px;padding:14px 18px}
.hero h1{margin:0 0 4px;font-size:21px}
.hero .sub{margin:0;font-size:12px;color:#bcd6ef}
.ostat{display:flex;gap:9px;flex-wrap:wrap;font-size:12px;color:#5c6b7a;margin:12px 0 8px}
.os{background:#fff;border:1px solid #d7e3ef;border-radius:16px;padding:3px 10px}
.sw{display:inline-block;width:12px;height:12px;border-radius:3px;vertical-align:-2px;margin-right:4px}
.note{font-size:12px;color:#5c6b7a;line-height:1.8;margin:0 0 10px}
.note b{color:#123a5e}
.hgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px}
.hcard{background:#fff;border:1px solid #d7e3ef;border-left-width:5px;border-radius:9px;padding:10px 11px;cursor:pointer}
.hcard:hover{box-shadow:0 3px 12px rgba(18,58,94,.14)}
.hcard.sel{box-shadow:0 0 0 2px #4b83c4}
.hcard-top{display:flex;align-items:flex-start;justify-content:space-between;gap:6px}
.hcard-name{font-weight:500;font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hcard-level{font-size:10px;border-radius:8px;padding:1px 7px;white-space:nowrap;font-weight:500}
.code{font-size:11px;color:#5c6b7a;display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-family:ui-monospace,Menlo,monospace}
.facts{font-size:11px;color:#5c6b7a;line-height:1.7;margin-top:6px}
.bar{display:flex;height:7px;border-radius:4px;overflow:hidden;margin:8px 0 5px;background:#eef3f8}
.bar span{height:100%}
.ovbar{margin:10px 0}
button{font:inherit;font-size:12px;padding:5px 12px;border:1px solid #4b83c4;background:#fff;color:#123a5e;border-radius:6px;cursor:pointer}
.focus-panel{margin:12px 0;background:#fff;border:1px solid #d7e3ef;border-radius:10px;padding:12px 14px}
.focus-hd{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.focus-hd h2{margin:0;font-size:16px;color:#123a5e}
.focus-grid{display:grid;grid-template-columns:repeat(2,minmax(300px,1fr));gap:10px;margin-top:10px}
.focus-col{border:1px solid #e6eef7;border-radius:8px;padding:9px;background:#fbfdff}
.focus-col h4{margin:0 0 6px;font-size:13px;color:#123a5e}
.kv{font-size:12px;line-height:1.8;color:#5c6b7a}
.kv b{color:#1b2430}
.chip{display:inline-block;font-size:11px;border-radius:8px;padding:1px 8px;margin:0 4px 4px 0;background:#eaf2fc;color:#185fa5}
code{font-family:ui-monospace,Menlo,monospace;font-size:11px}
.foot{margin-top:14px;font-size:11px;color:#5c6b7a;line-height:1.9}
.hidden{display:none}
"""

_JS = """
function focusCard(i){
  var ds=document.querySelectorAll('.focus-doc');
  for(var k=0;k<ds.length;k++){ds[k].className='focus-doc hidden';}
  var d=document.getElementById('fd-'+i); if(d){d.className='focus-doc';}
  var cs=document.querySelectorAll('.hcard');
  for(var j=0;j<cs.length;j++){cs[j].className=cs[j].className.replace(' sel','');}
  var c=document.querySelector('.hcard[data-i="'+i+'"]'); if(c){c.className+=' sel';}
  var e=document.getElementById('focus-empty'); if(e){e.className='hidden';}
  if(d && d.scrollIntoView){d.scrollIntoView({block:'nearest'});}
}
function closeFocus(){
  var ds=document.querySelectorAll('.focus-doc');
  for(var k=0;k<ds.length;k++){ds[k].className='focus-doc hidden';}
  var cs=document.querySelectorAll('.hcard');
  for(var j=0;j<cs.length;j++){cs[j].className=cs[j].className.replace(' sel','');}
  var e=document.getElementById('focus-empty'); if(e){e.className='';}
}
function toggleEmpty(btn){
  var cs=document.querySelectorAll('.hcard.lv-empty');
  var show=btn.getAttribute('data-on')!=='1';
  for(var i=0;i<cs.length;i++){
    cs[i].className=cs[i].className.replace(' hidden','');
    if(!show){cs[i].className+=' hidden';}
  }
  btn.setAttribute('data-on',show?'1':'0');
  btn.textContent=(show?'收起':'显示')+'无依赖组件（'+btn.getAttribute('data-empty-count')+'）';
}
"""


def _esc(v: object) -> str:
    return escape(str(v if v is not None else ""), {'"': "&quot;", "'": "&apos;"})


def _short(v: object, n: int) -> str:
    s = str(v if v is not None else "")
    return s if len(s) <= n else s[:n - 1] + "…"


def _chip(text: str, fg: str = "#185fa5", bg: str = "#eaf2fc") -> str:
    return f'<span class="chip" style="background:{bg};color:{fg}">{_esc(text)}</span>'


def _card(row: dict, model: dict, i: int) -> str:
    h = row.get("health", "empty")
    fg, bg = _FG.get(h, "#5c6b7a"), _BG.get(h, "#f3f7fb")
    hidden = " hidden" if h == "empty" else ""
    cur = row.get("cells", {}).get("current") or {}
    inn, out = int(cur.get("in_degree", 0)), int(cur.get("out_degree", 0))
    total = inn + out or 1
    return (
        f'<div class="hcard lv-{_esc(h)}{hidden}" data-i="{i}" '
        f'style="border-left-color:{fg}" onclick="focusCard({i})" '
        f'title="点击展开流入 / 流出 / 波及">'
        '<div class="hcard-top">'
        f'<span class="hcard-name">{_esc(_short(row.get("label"), 26))}</span>'
        f'<span class="hcard-level" style="background:{bg};color:{fg}">'
        f'{_esc(row.get("health_label"))}</span></div>'
        f'<span class="code">{_esc(_short(row.get("path"), 40))}</span>'
        f'<div class="bar">'
        f'<span style="width:{inn / total * 100:.0f}%;background:#185fa5" title="流入 {inn}"></span>'
        f'<span style="width:{out / total * 100:.0f}%;background:#e2681a" title="流出 {out}"></span></div>'
        f'<div class="facts">被依赖 <b>{inn}</b> · 依赖 <b>{out}</b> · '
        f'承载 {len(row.get("capability_codes") or [])} 能力点</div>'
        f'<div class="facts">{_esc(row.get("why"))}</div>'
        '</div>'
    )


def _path_list(items: list[dict], limit: int = 8) -> str:
    if not items:
        return '<span class="kv">（无）</span>'
    out = "".join(_chip(_short(x.get("path"), 34)) for x in items[:limit])
    if len(items) > limit:
        out += f'<span class="kv">…另 {len(items) - limit} 条</span>'
    return out


def _focus(row: dict, model: dict, i: int) -> str:
    cells = row.get("cells") or {}
    cur, imp = cells.get("current") or {}, cells.get("impact") or {}
    goal, plan = cells.get("goal") or {}, cells.get("plan") or {}
    parts = [f'<div class="focus-doc hidden" id="fd-{i}">']
    parts.append('<div class="focus-hd">'
                 f'<h2>{_esc(row.get("label"))}</h2>'
                 f'<button type="button" onclick="closeFocus()">收起详情</button></div>')
    parts.append(f'<div class="kv"><code>{_esc(row.get("path"))}</code>'
                 + (f' · 模块 <code>{_esc(row.get("module_path"))}</code>'
                    if row.get("module_path") else "") + '</div>')
    parts.append('<div class="focus-grid">')
    # 现状
    parts.append('<div class="focus-col"><h4>现状 · 真实 depends 边</h4>')
    parts.append(f'<div class="kv">流入 <b>{cur.get("in_degree", 0)}</b>'
                 f'（谁依赖本组件）· 流出 <b>{cur.get("out_degree", 0)}</b>'
                 f'（本组件依赖谁）</div>')
    parts.append('<div class="kv"><b>流入来源</b><br>' + _path_list(row.get("in") or []) + '</div>')
    parts.append('<div class="kv"><b>流出去向</b><br>' + _path_list(row.get("out") or []) + '</div>')
    counts = cur.get("evidence") or {}
    if any(counts.values()):
        parts.append('<div class="kv"><b>承载能力点证据四态</b><br>'
                     + "、".join(f"{k}={v}" for k, v in counts.items() if v) + '</div>')
    parts.append('</div>')
    # 影响
    parts.append('<div class="focus-col"><h4>影响 · 反向依赖闭包</h4>')
    parts.append(f'<div class="kv">改这里波及 <b>{imp.get("affected_components", 0)}</b> 个组件</div>')
    mods = imp.get("affected_module_paths") or []
    parts.append('<div class="kv"><b>波及模块</b><br>'
                 + (_esc("、".join(mods[:8])) + (f"…另 {len(mods) - 8}" if len(mods) > 8 else "")
                    if mods else "（无）") + '</div>')
    caps = imp.get("affected_capabilities") or []
    parts.append('<div class="kv"><b>波及能力点</b><br>'
                 + (_esc("、".join(caps[:8])) + (f"…另 {len(caps) - 8}" if len(caps) > 8 else "")
                    if caps else "（无）") + '</div>')
    # 目标 + 规划
    parts.append('<div class="focus-col"><h4>目标 / 规划</h4>')
    parts.append('<div class="kv"><b>目标</b>：'
                 + (f'{goal.get("count", 0)} 项' if goal.get("available") and goal.get("count")
                    else f'<span class="empty">{_esc(goal.get("note") or "目标未登记")}</span>')
                 + '</div>')
    if plan.get("count"):
        for q in plan.get("queue") or []:
            parts.append(f'<div class="kv"><b>队列</b> {_esc(q.get("code"))} · '
                         f'{_esc(q.get("action"))}</div>')
        for w in plan.get("work_items") or []:
            parts.append(f'<div class="kv"><b>工作项</b> {_esc(w.get("id"))} · '
                         f'{_esc(_short(w.get("title"), 30))}</div>')
    else:
        parts.append('<div class="kv">本组件承载的能力点暂无规划条目</div>')
    parts.append('</div></div></div>')
    return "".join(parts)


def render_data_flow(model: dict) -> str:
    summary = model.get("summary") or {}
    hsum = model.get("health_summary") or {}
    levels = model.get("health_levels") or {}
    rows = model.get("rows") or []
    parts = [
        '<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="utf-8">',
        f'<title>数据流行 · {summary.get("components", 0)} 组件 · '
        f'{summary.get("depends_edges", 0)} 条依赖</title>',
        f'<style>{_CSS}</style>', '</head>\n<body>',
    ]
    parts.append('<header class="hero"><h1>数据流行 · 哪个组件改了波及最广</h1>'
                 '<p class="sub">按被依赖度排序：越靠前，改它影响越广。'
                 '点卡片看谁流入、谁流出、波及哪些模块与能力点。</p></header>')
    parts.append('<div class="note"><b>诚实边界</b>：本行的「现状」取自图纸 '
                 '<code>depends</code> 边，即<u>源码级 import 依赖</u>，'
                 '不是运行时的数据流。图纸里只有这一种依赖事实，不拿它冒充变量级流向。</div>')

    parts.append('<div class="ostat">')
    for h in model.get("health_order") or []:
        fg, bg = _FG.get(h, "#5c6b7a"), _BG.get(h, "#f3f7fb")
        label = (levels.get(h) or {}).get("label", h)
        parts.append(f'<span class="os"><span class="sw" style="background:{bg};'
                     f'border:1px solid {fg}"></span>{_esc(label)} '
                     f'<b>{hsum.get(h, 0)}</b></span>')
    parts.append('</div>')

    parts.append('<div class="hgrid">')
    for i, row in enumerate(rows):
        parts.append(_card(row, model, i))
    parts.append('</div>')
    empty_n = hsum.get("empty", 0)
    if empty_n:
        parts.append(f'<div class="ovbar"><button type="button" data-on="0" '
                     f'data-empty-count="{empty_n}" onclick="toggleEmpty(this)">'
                     f'显示无依赖组件（{empty_n}）</button></div>')

    parts.append('<div class="focus-panel" id="focus-panel">'
                 '<div id="focus-empty" class="note">点上方任意一张卡片，展开它的四状态详情。</div>')
    for i, row in enumerate(rows):
        parts.append(_focus(row, model, i))
    parts.append('</div>')

    parts.append('<footer class="foot">')
    parts.append('<div><b>数据来源</b>：'
                 + "、".join(f'<code>{_esc(p)}</code>'
                            for p in sorted((model.get("sources") or {}))) + '</div>')
    parts.append(f'<div><b>模型摘要（sha256）</b>：<code>{_esc(model.get("digest"))}</code>'
                 '　——同输入必得同摘要。</div>')
    parts.append('<div><b>怎么读</b>：蓝条＝流入（被依赖），橙条＝流出（依赖别人）；'
                 '热点阈值 ≥ ' + str(model.get("hot_degree", 5)) +
                 '。目标列在账本 goals.items 为空时如实标未登记。</div>')
    parts.append('</footer>')
    parts.append(f'<script>{_JS}</script>')
    parts.append('</body>\n</html>\n')
    return "\n".join(parts)


def render_data_flow_json(model: dict) -> str:
    return json.dumps(model, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
