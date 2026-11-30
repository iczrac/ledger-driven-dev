"""图系总览渲染器：单文件 HTML，回答「从哪看起、每张讲什么、还缺什么」。

首屏四图位导航 → 7 行 × 4 列覆盖矩阵（空格如实标缺）→ 每张图的真实计数卡片。
计数来自各图模型；没有模型就写「未提供」，不编数字。
"""
from __future__ import annotations

import json
from xml.sax.saxutils import escape

_GREEN, _GREEN_BG = "#2e7d32", "#e8f5e9"
_RED, _RED_BG = "#c62828", "#ffebee"
_GRAY, _GRAY_BG = "#5c6b7a", "#f3f7fb"
_AMBER, _AMBER_BG = "#ef6c00", "#fff8e1"
_BLUE, _BLUE_BG = "#185fa5", "#eaf2fc"

_CSS = """
*{box-sizing:border-box}
body{margin:0;padding:18px 22px 32px;font-family:"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;color:#1b2430;background:#f7fafd}
.hero{background:#123a5e;color:#fff;border-radius:10px;padding:14px 18px}
.hero h1{margin:0 0 4px;font-size:21px}
.hero .sub{margin:0;font-size:12px;color:#bcd6ef}
h2{font-size:15px;color:#123a5e;margin:18px 0 8px;font-weight:500}
.slots{display:grid;grid-template-columns:repeat(4,minmax(180px,1fr));gap:10px}
.slot{background:#fff;border:1px solid #d7e3ef;border-left:4px solid #185fa5;border-radius:9px;padding:11px 12px}
.slot a{color:#123a5e;text-decoration:none;font-weight:500;font-size:14px}
.slot a:hover{text-decoration:underline}
.slot .q{font-size:11px;color:#5c6b7a;line-height:1.6;margin-top:4px}
.slot .tag{font-size:10px;border-radius:8px;padding:1px 7px;margin-top:6px;display:inline-block}
table{border-collapse:collapse;width:100%;background:#fff;border:1px solid #d7e3ef;border-radius:10px;overflow:hidden;font-size:12px}
th{background:#eaf2fc;color:#123a5e;padding:9px 10px;text-align:left;font-weight:500}
td{padding:8px 10px;border-top:1px solid #eef3f8;vertical-align:top;line-height:1.6}
td.rowname{font-weight:500;white-space:nowrap}
.yes{background:#e8f5e9;color:#2e7d32;border-radius:6px;padding:2px 7px;display:inline-block;margin:1px}
.no{color:#b4b2a9}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px}
.card{background:#fff;border:1px solid #d7e3ef;border-radius:9px;padding:11px 12px}
.card h3{margin:0 0 3px;font-size:13px}
.card h3 a{color:#123a5e;text-decoration:none}
.card h3 a:hover{text-decoration:underline}
.q{font-size:11px;color:#5c6b7a;line-height:1.6}
.kv{font-size:11px;color:#5c6b7a;line-height:1.8;margin-top:6px}
.kv b{color:#1b2430}
.st{font-size:10px;border-radius:8px;padding:1px 7px;display:inline-block}
code{font-family:ui-monospace,Menlo,monospace;font-size:10px;color:#5c6b7a}
.note{font-size:12px;color:#5c6b7a;line-height:1.8;margin:10px 0}
.note b{color:#123a5e}
.foot{margin-top:14px;font-size:11px;color:#5c6b7a;line-height:1.9}
"""


def _esc(v: object) -> str:
    return escape(str(v if v is not None else ""), {'"': "&quot;", "'": "&apos;"})


def _style(status: str) -> tuple[str, str]:
    return {
        "ready": (_GREEN, _GREEN_BG), "missing": (_GRAY, _GRAY_BG),
        "error": (_RED, _RED_BG),
    }.get(status, (_GRAY, _GRAY_BG))


def render_blueprint_index(model: dict) -> str:
    summary = model.get("summary") or {}
    parts = [
        '<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="utf-8">',
        '<title>图系总览 · 从哪看起、还缺什么</title>',
        f'<style>{_CSS}</style>', '</head>\n<body>',
    ]
    parts.append('<header class="hero"><h1>图系总览 · 从哪看起、还缺什么</h1>'
                 f'<p class="sub">已生成 {summary.get("ready", 0)} / '
                 f'{summary.get("blueprints", 0)} 张图；'
                 '所有计数取自各图自己的模型，不手写。</p></header>')

    parts.append('<h2>四张图位（你定的方法方向）</h2><div class="slots">')
    for s in model.get("slots") or []:
        fg, bg = _style(s.get("status"))
        label = {"ready": "已生成", "missing": "未生成", "error": "构建失败"}.get(
            s.get("status"), s.get("status"))
        link = (f'<a href="{_esc(s.get("file"))}">{_esc(s.get("name_of") or s.get("name"))}</a>'
                if s.get("status") == "ready" and s.get("file")
                else _esc(s.get("name_of") or s.get("name")))
        parts.append(f'<div class="slot">{link}'
                     f'<div class="q">{_esc(s.get("question"))}</div>'
                     f'<span class="tag" style="background:{bg};color:{fg}">{_esc(label)}</span>'
                     '</div>')
    parts.append('</div>')

    parts.append('<h2>7 行对象维度 × 4 状态列 · 覆盖矩阵</h2>')
    parts.append('<table><thead><tr><th style="width:120px">对象维度</th>')
    for st in model.get("states") or []:
        parts.append(f'<th>{_esc((model.get("state_title") or {}).get(st, st))}</th>')
    parts.append('</tr></thead><tbody>')
    for row in model.get("matrix") or []:
        parts.append(f'<tr><td class="rowname">{_esc(row.get("row"))}</td>')
        for cell in row.get("cells") or []:
            hits = cell.get("covered_by") or []
            if hits:
                parts.append('<td>' + "".join(
                    f'<span class="yes">{_esc(h)}</span>' for h in hits) + '</td>')
            else:
                parts.append('<td><span class="no">— 缺</span></td>')
        parts.append('</tr>')
    parts.append('</tbody></table>')

    unrepped = summary.get("unrepresented_rows") or []
    if unrepped:
        parts.append('<div class="note"><b>诚实边界</b>：以下对象维度还没有任何图覆盖，'
                     '不是「已做但隐藏」，是<u>真的没做</u>：'
                     + "、".join(f'<b>{_esc(x)}</b>' for x in unrepped)
                     + '。缺数据或缺事实源的行没有硬凑，避免造一张空图。</div>')

    parts.append('<h2>各图讲什么、当前数字是多少</h2><div class="cards">')
    for c in model.get("cards") or []:
        fg, bg = _style(c.get("status"))
        label = {"ready": "已生成", "missing": "未生成", "error": "构建失败"}.get(
            c.get("status"), c.get("status"))
        title = (_esc(c.get("name"))
                 if c.get("status") != "ready"
                 else f'<a href="{_esc(c.get("file"))}">{_esc(c.get("name"))}</a>')
        parts.append(f'<div class="card"><h3>{title}</h3>')
        parts.append(f'<div class="q">{_esc(c.get("question"))}</div>')
        parts.append(f'<div class="q">给谁看：{_esc(c.get("audience") or "—")}</div>')
        parts.append(f'<span class="st" style="background:{bg};color:{fg}">{_esc(label)}</span>')
        if c.get("status") == "error":
            parts.append(f'<div class="kv" style="color:{_RED}">构建失败：'
                         f'{_esc(c.get("error"))}</div>')
        elif c.get("summary"):
            parts.append('<div class="kv">' + " · ".join(
                f'{_esc(k["label"])} <b>{_esc(k["value"])}</b>'
                for k in c["summary"]) + '</div>')
        else:
            parts.append('<div class="kv">计数未提供（该图未建模）</div>')
        parts.append(f'<div class="kv"><code>{_esc(c.get("file"))}</code></div></div>')
    parts.append('</div>')

    parts.append('<footer class="foot">'
                 '<div><b>怎么读</b>：先看四图位知道自己要哪张；'
                 '再看覆盖矩阵知道哪行哪列已有、哪行还缺；点图名直接打开。</div>'
                 f'<div><b>模型摘要（sha256）</b>：<code>{_esc(model.get("digest"))}</code>'
                 '　——同输入必得同摘要。</div></footer>')
    parts.append('</body>\n</html>\n')
    return "\n".join(parts)


def render_blueprint_index_json(model: dict) -> str:
    return json.dumps(model, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
