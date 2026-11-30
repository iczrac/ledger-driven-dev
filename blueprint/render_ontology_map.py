"""本体行渲染器：一眼看本体声明了多少语义、图纸画得出多少、缺在哪。

首屏是覆盖率对照（实体 4/18、关系 2/8）+ 6 个限界上下文的失明点；
点「画不出的语义」展开逐条定义与来源。判定来自 ontology_probe，不重造。
"""
from __future__ import annotations

import json
from xml.sax.saxutils import escape

_BLUE, _BLUE_BG = "#185fa5", "#eaf2fc"
_GREEN, _GREEN_BG = "#2e7d32", "#e8f5e9"
_RED, _RED_BG = "#c62828", "#ffebee"
_GRAY, _GRAY_BG = "#5c6b7a", "#f3f7fb"
_AMBER, _AMBER_BG = "#ef6c00", "#fff8e1"

_CSS = """
*{box-sizing:border-box}
body{margin:0;padding:18px 22px 32px;font-family:"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;color:#1b2430;background:#f7fafd}
.hero{background:#123a5e;color:#fff;border-radius:10px;padding:14px 18px}
.hero h1{margin:0 0 4px;font-size:21px}
.hero .sub{margin:0;font-size:12px;color:#bcd6ef}
.cards{display:grid;grid-template-columns:repeat(2,minmax(280px,1fr));gap:12px;margin:14px 0}
.card{background:#fff;border:1px solid #d7e3ef;border-radius:10px;padding:14px 16px}
.card h2{margin:0 0 8px;font-size:14px;color:#123a5e}
.cov{font-size:30px;font-weight:500;color:#123a5e;line-height:1.2}
.cov small{font-size:14px;color:#5c6b7a;font-weight:400}
.track{height:10px;border-radius:5px;overflow:hidden;background:#eef3f8;margin:10px 0 6px;display:flex}
.track span{height:100%}
.kv{font-size:12px;color:#5c6b7a;line-height:1.9}
.kv b{color:#1b2430}
.note{font-size:12px;color:#5c6b7a;line-height:1.8;margin:10px 0}
.note b{color:#123a5e}
.blind{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px;margin:12px 0}
.bcard{background:#fff;border:1px solid #d7e3ef;border-left:4px solid #ef6c00;border-radius:8px;padding:10px 12px}
.bcard h3{margin:0 0 5px;font-size:13px;color:#123a5e}
.chip{display:inline-block;font-size:11px;border-radius:8px;padding:1px 8px;margin:0 4px 4px 0;background:#fff8e1;color:#854f0b}
.code{font-family:ui-monospace,Menlo,monospace;font-size:11px}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #d7e3ef;border-radius:10px;overflow:hidden;font-size:12px}
th{background:#eaf2fc;color:#123a5e;text-align:left;padding:9px 11px;font-weight:500}
td{padding:9px 11px;border-top:1px solid #eef3f8;vertical-align:top;line-height:1.7}
.foot{margin-top:14px;font-size:11px;color:#5c6b7a;line-height:1.9}
.foot code{font-family:ui-monospace,Menlo,monospace}
.hidden{display:none}
button{font:inherit;font-size:12px;padding:5px 12px;border:1px solid #4b83c4;background:#fff;color:#123a5e;border-radius:6px;cursor:pointer}
"""


def _esc(v: object) -> str:
    return escape(str(v if v is not None else ""), {'"': "&quot;", "'": "&apos;"})


def _cov(number: int, total: int) -> str:
    pct = (number / total * 100) if total else 0
    return (f'<div class="cov">{number}<small> / {total}（{pct:.0f}%）</small></div>'
            f'<div class="track"><span style="width:{pct:.1f}%;background:#2e7d32"></span>'
            f'<span style="width:{100 - pct:.1f}%;background:#fff8e1"></span></div>')


def render_ontology_map(model: dict) -> str:
    cur = model.get("cells", {}).get("current") or {}
    impact = model.get("cells", {}).get("impact") or {}
    goal = model.get("cells", {}).get("goal") or {}
    plan = model.get("cells", {}).get("plan") or {}
    drawn = model.get("drawn_entities") or []
    undrawn = model.get("undrawn_entities") or []
    drawn_rels = model.get("drawn_relations") or []
    undrawn_rels = model.get("undrawn_relations") or []

    parts = [
        '<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="utf-8">',
        '<title>本体行 · 语义字典与图纸的对账</title>',
        f'<style>{_CSS}</style>', '</head>\n<body>',
    ]
    parts.append('<header class="hero"><h1>本体行 · 本体声明的语义，图纸画得出多少</h1>'
                 '<p class="sub">本体 = 语义字典 + 对账基准。覆盖率由 ontology_probe 实测，'
                 '判定不在本页重造。</p></header>')

    parts.append('<div class="note"><b>怎么读</b>：绿＝图纸真正在用的语义；'
                 '黄＝本体声明了但图纸画不出来（能力边界，不是错误）；'
                 '红＝图上用了、本体没定义（黑户词，必须为零——本页有就有问题）。</div>')

    parts.append('<div class="cards">')
    parts.append('<div class="card"><h2>实体类型覆盖</h2>'
                 + _cov(int(cur.get("entities_drawn", 0)), int(cur.get("entities_total", 0)))
                 + f'<div class="kv">画得出：'
                 + "、".join(f'<span class="chip" style="background:{_GREEN_BG};color:{_GREEN}">'
                            f'{_esc(e["id"])}</span>' for e in drawn)
                 + '</div>'
                 + f'<div class="kv">画不出 <b>{cur.get("entities_undrawn", 0)}</b> 种</div>'
                 + '</div>')
    parts.append('<div class="card"><h2>关系类型覆盖</h2>'
                 + _cov(int(cur.get("relations_drawn", 0)), int(cur.get("relations_total", 0)))
                 + f'<div class="kv">画得出：'
                 + "、".join(f'<span class="chip" style="background:{_GREEN_BG};color:{_GREEN}">'
                            f'{_esc(e["id"])}</span>' for e in drawn_rels)
                 + '</div>'
                 + f'<div class="kv">画不出 <b>{cur.get("relations_undrawn", 0)}</b> 种</div>'
                 + '</div>')
    parts.append('</div>')

    # 失明点：按限界上下文归类
    parts.append('<div class="note"><b>失明点</b>：以下治理维度在本体里有语义，'
                 '但图纸上画不出来——改图纸时这些维度不会被看见。</div>')
    parts.append('<div class="blind">')
    for g in model.get("blind_spots_by_bc") or []:
        chips = "".join(f'<span class="chip">{_esc(x)}</span>' for x in g["entities"])
        parts.append(f'<div class="bcard"><h3>{_esc(g["bc"])}</h3>{chips}</div>')
    parts.append('</div>')

    # 逐条缺口表
    parts.append('<table><thead><tr><th style="width:160px">画不出的语义</th>'
                 '<th style="width:150px">类型 / 限界</th><th>本体里的定义与来源</th></tr></thead><tbody>')
    for e in undrawn + undrawn_rels:
        kind = "关系" if e.get("kind") == "relation" else "实体"
        meta = (f'{kind} · {e.get("bc") or "—"}'
                + (f'<br><code>{_esc(e.get("detail"))}</code>' if e.get("detail") else ""))
        parts.append(f'<tr><td><b>{_esc(e["id"])}</b></td>'
                     f'<td>{meta}</td><td class="code">{_esc(e.get("source") or "—")}</td></tr>')
    parts.append('</tbody></table>')

    parts.append('<div class="note" style="margin-top:12px"><b>目标 / 规划</b>：'
                 + _esc(goal.get("note")) + '；' + _esc(plan.get("note"))
                 + '。不编造"要画哪些语义"的计划。</div>')

    parts.append('<footer class="foot">')
    parts.append('<div><b>数据来源</b>：'
                 + "、".join(f'<code>{_esc(p)}</code>'
                            for p in sorted((model.get("sources") or {}))) + '</div>')
    probe = model.get("probe") or {}
    parts.append('<div><b>探针判定</b>：黑户词 '
                 f'{len(probe.get("undeclared_node_types") or []) + len(probe.get("undeclared_relations") or [])}'
                 f'（schema {_esc(probe.get("schema"))}）</div>')
    parts.append(f'<div><b>模型摘要（sha256）</b>：<code>{_esc(model.get("digest"))}</code></div>')
    parts.append('</footer></body>\n</html>\n')
    return "\n".join(parts)


def render_ontology_map_json(model: dict) -> str:
    return json.dumps(model, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
