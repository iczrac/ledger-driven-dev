"""证据图渲染器：单文件 HTML，首屏看哪个绿灯名不副实，点开看它靠什么撑着。

版式沿用已验收的模块图「聚焦钻取」：健康卡片按档位排序（红的排最前），
灰卡默认收起避免淹掉问题；点一张卡片展开该能力点的三道判据、实现载体、
自有断言行使情况、竞争者和待办状态。

数据纪律：页面里每个字都来自 :func:`blueprint.evidence_map.build_evidence_map`，
判定不在这里实现；配色复用证据四态色板，不另发明。
"""
from __future__ import annotations

import json
from xml.sax.saxutils import escape

_GREEN_FG, _GREEN_BG = "#2e7d32", "#e8f5e9"
_RED_FG, _RED_BG = "#c62828", "#ffebee"
_AMBER_FG, _AMBER_BG = "#ef6c00", "#fff8e1"
_GRAY_FG, _GRAY_BG = "#5c6b7a", "#f3f7fb"

_JS = """
function focusCard(i){
  var docs=document.querySelectorAll('.focus-doc');
  for(var k=0;k<docs.length;k++){docs[k].className='focus-doc hidden';}
  var d=document.getElementById('fd-'+i); if(d){d.className='focus-doc';}
  var cards=document.querySelectorAll('.hcard');
  for(var j=0;j<cards.length;j++){cards[j].className=cards[j].className.replace(' sel','');}
  var c=document.querySelector('.hcard[data-i="'+i+'"]'); if(c){c.className+=' sel';}
  var e=document.getElementById('focus-empty'); if(e){e.className='hidden';}
  if(d && d.scrollIntoView){d.scrollIntoView({block:'nearest'});}
}
function closeFocus(){
  var docs=document.querySelectorAll('.focus-doc');
  for(var k=0;k<docs.length;k++){docs[k].className='focus-doc hidden';}
  var cards=document.querySelectorAll('.hcard');
  for(var j=0;j<cards.length;j++){cards[j].className=cards[j].className.replace(' sel','');}
  var e=document.getElementById('focus-empty'); if(e){e.className='';}
}
function toggleIdle(btn){
  var cards=document.querySelectorAll('.hcard.lv-idle');
  var show=btn.getAttribute('data-on')!=='1';
  for(var i=0;i<cards.length;i++){
    cards[i].className=cards[i].className.replace(' hidden','');
    if(!show){cards[i].className+=' hidden';}
  }
  btn.setAttribute('data-on',show?'1':'0');
  btn.textContent=(show?'收起':'显示')+'未启用模块（'+btn.getAttribute('data-idle-count')+'）';
}
"""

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
.sig{font-size:11px;line-height:1.7;margin-top:6px}
.sig.warn{color:#c62828}
.ovbar{margin:10px 0}
button{font:inherit;font-size:12px;padding:5px 12px;border:1px solid #4b83c4;background:#fff;color:#123a5e;border-radius:6px;cursor:pointer}
.focus-panel{margin:12px 0;background:#fff;border:1px solid #d7e3ef;border-radius:10px;padding:12px 14px}
.focus-hd{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.focus-hd h2{margin:0;font-size:16px;color:#123a5e}
.focus-grid{display:grid;grid-template-columns:repeat(3,minmax(240px,1fr));gap:10px;margin-top:10px}
.focus-col{border:1px solid #e6eef7;border-radius:8px;padding:9px;background:#fbfdff}
.focus-col h4{margin:0 0 6px;font-size:13px;color:#123a5e}
.kv{font-size:12px;line-height:1.8;color:#5c6b7a}
.kv b{color:#1b2430}
.chip{display:inline-block;font-size:11px;border-radius:8px;padding:1px 8px;margin:0 4px 4px 0}
code{font-family:ui-monospace,Menlo,monospace;font-size:11px}
.foot{margin-top:14px;font-size:11px;color:#5c6b7a;line-height:1.9}
.hidden{display:none}
"""


def _esc(value: object) -> str:
    return escape(str(value if value is not None else ""), {'"': "&quot;", "'": "&apos;"})


def _level(level: str) -> str:
    """账本 level_code 已带 L 前缀，渲染时避免拼成 LL5。"""
    value = str(level or "")
    return value if value.upper().startswith("L") else (f"L{value}" if value else "—")


def _card(row: dict, model: dict, index: int) -> str:
    color = {
        "attention": (_RED_FG, _RED_BG), "idle": (_GRAY_FG, _GRAY_BG),
        "solid": (_GREEN_FG, _GREEN_BG),
    }.get(row.get("health"), (_GRAY_FG, _GRAY_BG))
    fg, bg = color
    hidden = " hidden" if row.get("health") == "idle" else ""
    warns = [c for c in row.get("checks") or [] if c.get("status") == "fail"]
    sig = ("；".join(f"{c['title']}未过" for c in warns[:2])
           if warns else "三道判据均通过")
    plan_txt = ("已在待办" if row.get("in_plan") else "<b>未进待办</b>")
    return (
        f'<div class="hcard lv-{_esc(row.get("health"))}{hidden}" '
        f'data-i="{index}" style="border-left-color:{fg}" onclick="focusCard({index})" '
        f'title="点击展开三道判据与证据载体">'
        '<div class="hcard-top">'
        f'<span class="hcard-name">{_esc(row.get("name") or row.get("code"))}</span>'
        f'<span class="hcard-level" style="background:{bg};color:{fg}">'
        f'{_esc(row.get("health_label"))}</span></div>'
        f'<span class="code">{_esc(row.get("code"))} · {_esc(_level(row.get("level")))}</span>'
        f'<div class="facts">{row.get("cases", 0)} 用例 · {row.get("own_methods", 0)} 自有断言 · '
        f'载体 {row.get("carrier_ratio", 0):.0%} · {plan_txt}</div>'
        f'<div class="sig{" warn" if warns else ""}">{_esc(sig)}</div>'
        '</div>'
    )


def _focus(row: dict, model: dict, index: int) -> str:
    parts = [f'<div class="focus-doc hidden" id="fd-{index}">']
    parts.append('<div class="focus-hd">'
                 f'<h2>{_esc(row.get("name") or row.get("code"))}</h2>'
                 f'<span class="code">{_esc(row.get("code"))}</span>'
                 '<button type="button" onclick="closeFocus()">收起详情</button></div>')
    parts.append('<div class="focus-grid">')
    # 第一列：三道判据
    parts.append('<div class="focus-col"><h4>三道判据（Evidence Strength 实算）</h4>')
    for c in row.get("checks") or []:
        status = str(c.get("status") or "")
        fg, bg = {"pass": (_GREEN_FG, _GREEN_BG), "fail": (_RED_FG, _RED_BG),
                  "na": (_GRAY_FG, _GRAY_BG)}.get(status, (_GRAY_FG, _GRAY_BG))
        parts.append(
            f'<div class="kv"><span class="chip" style="background:{bg};color:{fg}">'
            f'{_esc(status)}</span> <b>{_esc(c.get("title"))}</b>'
            f'<div>{_esc(c.get("detail"))}</div></div>')
    parts.append('</div>')
    # 第二列：实现载体与断言行使
    parts.append('<div class="focus-col"><h4>载体与断言行使</h4>')
    parts.append('<div class="kv"><b>实现载体</b><br>'
                 + "".join(f"<code>{_esc(p)}</code><br>" for p in row.get("impl") or [])
                 + "</div>")
    parts.append('<div class="kv"><b>测试载体</b><br>'
                 + "".join(f"<code>{_esc(p)}</code><br>" for p in row.get("tests") or [])
                 + "</div>")
    exercised = row.get("exercised") or {}
    if exercised:
        parts.append('<div class="kv"><b>自有断言行使的载体</b><br>'
                     + "".join(f"<code>{_esc(k)}</code> → "
                               f"{_esc('、'.join(v))}<br>" for k, v in exercised.items())
                     + "</div>")
    parts.append('</div>')
    # 第三列：竞争待办与下一步
    parts.append('<div class="focus-col"><h4>竞争、待办与下一步</h4>')
    comp = row.get("competitors") or []
    parts.append('<div class="kv"><b>同档竞争者</b><br>'
                 + (_esc("、".join(comp)) if comp else "无") + "</div>")
    parts.append('<div class="kv"><b>待办</b><br>'
                 + (_esc(row.get("next_action")) or "—") + "</div>")
    for w in row.get("work_items") or []:
        parts.append(f'<div class="kv"><code>{_esc(w.get("id"))}</code> '
                     f'{_esc(w.get("status"))} · {_esc(w.get("title"))}</div>')
    q = row.get("queue")
    if q:
        parts.append(f'<div class="kv"><b>队列</b> {_esc(q.get("action"))} '
                     f'（{_esc(q.get("level"))} → {_esc(q.get("target_level"))}）</div>')
    parts.append('</div></div></div>')
    return "".join(parts)


def render_evidence_map(model: dict) -> str:
    summary = model.get("summary") or {}
    health = summary.get("health") or {}
    rows = model.get("rows") or []
    parts = [
        '<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="utf-8">',
        f'<title>证据图 · {summary.get("total", 0)} 个能力点 · '
        f'{health.get("attention", 0)} 个名不副实</title>',
        f'<style>{_CSS}</style>', '</head>\n<body>',
    ]
    parts.append('<header class="hero"><h1>证据图 · 哪个绿灯名不副实</h1>'
                 '<p class="sub">判定直接来自 evidence_strength 探针，不在图上另造；'
                 '红灯按证据强度排最前。点卡片看三道判据与它靠什么撑着。</p></header>')

    parts.append('<div class="ostat">')
    for h in model.get("health_order") or []:
        label = {"attention": "名不副实", "idle": "未启用", "solid": "证据扎实"}.get(h, h)
        fg, bg = {"attention": (_RED_FG, _RED_BG), "idle": (_GRAY_FG, _GRAY_BG),
                  "solid": (_GREEN_FG, _GREEN_BG)}.get(h, (_GRAY_FG, _GRAY_BG))
        parts.append(f'<span class="os"><span class="sw" style="background:{bg};'
                     f'border:1px solid {fg}"></span>{_esc(label)} '
                     f'<b>{health.get(h, 0)}</b></span>')
    parts.append('</div>')

    unplanned = summary.get("unplanned_codes") or []
    failures = [r for r in (model.get("rows") or []) if r.get("verdict") == "fail"]
    if failures:
        # 红灯清单**始终显示**——「名不副实的绿灯」本身就是要看的事实，
        # 不能因为进了待办就消失（否则页面从"有 3 个问题"变成"没问题"）。
        if unplanned:
            parts.append('<div class="note"><b>迭代入口</b>：以下红灯<u>没有任何工作项或队列对应</u>，'
                         '治理链路看不见它们，所以永远不会被排进下一轮：'
                         + "、".join(f"<code>{_esc(c)}</code>" for c in unplanned)
                         + '。图只指出问题；建立工作项须由人批准，不自动落盘。</div>')
        else:
            parts.append('<div class="note"><b>红灯已被跟踪</b>：以下绿灯名不副实，'
                         '但每条都已有工作项/队列对应（治理链路看得见了）——'
                         '关闭条件是「人确认归属」，不是「跑过测试」。</div>')
        parts.append('<table><thead><tr><th style="width:190px">名不副实的绿灯</th>'
                     '<th style="width:110px">等级</th><th style="width:130px">跟踪状态</th>'
                     '<th>靠什么撑着（竞争者 / 载体问题）</th></tr></thead><tbody>')
        for r in failures:
            tracked = []
            for w in r.get("work_items") or []:
                tracked.append(f'{w.get("id")}（{w.get("status")}·{w.get("severity")}）')
            q = r.get("queue")
            if q:
                tracked.append(f'队列：{q.get("action")}')
            weak = [c for c in (r.get("checks") or []) if c.get("status") == "fail"]
            parts.append(
                f'<tr><td><b>{_esc(r.get("code"))}</b><div class="code">'
                f'{_esc(r.get("name"))}</div></td>'
                f'<td>{_esc(r.get("level"))}</td>'
                f'<td>{"；".join(tracked) or "无（未进待办）"}</td>'
                f'<td class="code">'
                + "；".join(f'{c.get("title")}：{c.get("detail")}' for c in weak)
                + '</td></tr>')
        parts.append('</tbody></table>')

    parts.append('<div class="hgrid">')
    for i, row in enumerate(rows):
        parts.append(_card(row, model, i))
    parts.append('</div>')
    idle_count = health.get("idle", 0)
    if idle_count:
        parts.append(f'<div class="ovbar"><button type="button" data-on="0" '
                     f'data-idle-count="{idle_count}" onclick="toggleIdle(this)">'
                     f'显示未启用能力点（{idle_count}）</button></div>')

    parts.append('<div class="focus-panel" id="focus-panel">'
                 '<div id="focus-empty" class="note">点上方任意一张卡片，展开它的三道判据、'
                 '载体行使情况与待办状态。</div>')
    for i, row in enumerate(rows):
        parts.append(_focus(row, model, i))
    parts.append('</div>')

    parts.append('<footer class="foot">')
    parts.append('<div><b>数据来源</b>：'
                 + "、".join(f'<code>{_esc(p)}</code>'
                            for p in sorted((model.get("sources") or {}))) + '</div>')
    parts.append(f'<div><b>模型摘要（sha256）</b>：<code>{_esc(model.get("digest"))}</code>'
                 '　——同输入必得同摘要。</div>')
    parts.append('<div><b>怎么读</b>：红＝三个 L5 绿灯的证据与别人逐字相同；'
                 '点开看 S1 证据独特 / S2 载体行使 / S3 断言归属，以及它有没有进待办。</div>')
    parts.append('</footer>')
    parts.append(f'<script>{_JS}</script>')
    parts.append('</body>\n</html>\n')
    return "\n".join(parts)


def render_evidence_map_json(model: dict) -> str:
    return json.dumps(model, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
