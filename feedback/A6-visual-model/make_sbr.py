#!/usr/bin/env python3
"""A6 · SBR 结构-行为-关系图生成器。

依据 visual-model/SBR_v2.md（CC BY 4.0，PJZer0/visual-model）。
画布固定 1600×900；所有节点与连线来自 A6 事实基座 FACTS.md，不编造。
只读生成：输出 sbr.html（内嵌 SVG）+ sbr.svg，不触碰账本/门禁。
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent

NODES = [
    # id, label, role, x, y, w, h, fill, stroke
    ("human", "人 / 批准者", "外部环境 · 定目标 · 验结果", 60, 150, 190, 92, "#F5F5F5", "#757575"),
    ("intent", "复述门 intent.json", "输入处理 · 8 道校验 · contract_files", 330, 150, 230, 92, "#E3F2FD", "#1976D2"),
    ("gateway", "agent_gateway 网关", "控制 · 9 角色 · 28 动作 · CAS+人批准", 640, 150, 240, 92, "#F3E5F5", "#7B1FA2"),
    ("ledger", "DECISION_LEDGER.json", "存储 · 单一事实源 · 读16/写9 调用者", 950, 150, 250, 92, "#FFF9C4", "#F9A825"),
    ("rebuild", "rebuild_all 全链", "核心处理 · S0–S8 九阶段 · 34/34 不变量", 640, 430, 250, 92, "#E8F5E9", "#388E3C"),
    ("verify", "verify_ledger 门禁", "核心处理 · 三副本逐字一致 · 三态不变量", 950, 430, 250, 92, "#E8F5E9", "#388E3C"),
    ("board", "项目看板 + 系统看板", "输出 · 8 视图 · 控制塔 · 只读投影", 640, 690, 250, 92, "#FFE0B2", "#E65100"),
    ("julia", "Julia 执行专家团", "外部环境 · 11 人 + 19 技能 + 1 基建", 950, 690, 250, 92, "#F5F5F5", "#757575"),
]

# SBR 三维：结构体组件；行为=接口/功能；关系=连线
EDGES = [
    # frm, to, label, flow, bend, critical
    ("human", "intent", "目标 + 验收 + 证据形态", "data", 0, True),
    ("intent", "gateway", "intent.json（机器锚定）", "data", 0, True),
    ("gateway", "ledger", "CAS 指纹 + 人批准", "control", -30, True),
    ("gateway", "rebuild", "授权许可 / 动作", "control", 24, False),
    ("rebuild", "verify", "重算 S0–S8 → 全量一次", "data", 0, True),
    ("verify", "ledger", "不变量通过 → 落账", "feedback", -26, True),
    ("ledger", "board", "投影（EMBED / control）", "data", 0, False),
    ("julia", "gateway", "执行请求（code/claim）", "data", 0, False),
    ("gateway", "julia", "许可 + 任务卡经验", "control", 22, False),
    ("ledger", "rebuild", "读真相 (load_ledger ×16)", "feedback", 30, False),
]

FLOW = {
    "data": ("#1976D2", "solid", 2, "数据流"),
    "control": ("#388E3C", "6 4", 2, "控制流"),
    "feedback": ("#F57C00", "2 4", 2, "反馈流"),
}


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def text_width(s: str, size: float) -> float:
    return sum(size if ord(c) > 127 else size * 0.56 for c in s)


def wrap_role(role: str, max_w: float, size: float = 11) -> list[str]:
    """在分隔符处折行，最多两行；优先 ' · '，其次空格。"""
    if text_width(role, size) <= max_w:
        return [role]
    parts = role.split(" · ")
    if len(parts) < 2:
        parts = role.split(" ")
    lines, cur = [], ""
    for part in parts:
        cand = (cur + " · " + part) if cur else part
        if text_width(cand, size) <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = part
    if cur:
        lines.append(cur)
    return lines[:2]


def anchor(n):
    nid, label, role, x, y, w, h, fill, stroke = n
    return x + w / 2, y + h / 2, w, h


def edge_path(a, b, bend):
    ax, ay, aw, ah = anchor(a)
    bx, by, bw, bh = anchor(b)
    # 判断主方向，取源/目标边缘
    if abs(bx - ax) >= abs(by - ay):
        sx = ax + aw / 2 if bx > ax else ax - aw / 2
        sy = ay
        ex = bx - bw / 2 if bx > ax else bx + bw / 2
        ey = by
        c1x, c1y = sx + (ex - sx) * 0.45, sy + bend
        c2x, c2y = ex - (ex - sx) * 0.45, ey + bend
    else:
        sx = ax
        sy = ay + ah / 2 if by > ay else ay - ah / 2
        ex = bx
        ey = by - bh / 2 if by > ay else by + bh / 2
        c1x, c1y = sx + bend, sy + (ey - sy) * 0.45
        c2x, c2y = ex + bend, ey - (ey - sy) * 0.45
    return f"M{sx:.0f},{sy:.0f} C{c1x:.0f},{c1y:.0f} {c2x:.0f},{c2y:.0f} {ex:.0f},{ey:.0f}"


def build_svg() -> str:
    p = []
    a = p.append
    a('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900" width="1600" height="900" font-family="Arial, PingFang SC, Microsoft YaHei, sans-serif">')
    a('<defs>')
    for flow, (col, dash, w, _) in FLOW.items():
        a(f'<marker id="ar-{flow}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
          f'<path d="M0,0 L10,5 L0,10 z" fill="{col}"/></marker>')
    a('<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">'
      '<stop offset="0" stop-color="#fbfcfe"/><stop offset="1" stop-color="#f2f5fa"/></linearGradient>')
    a('</defs>')
    a('<rect width="1600" height="900" fill="url(#bg)"/>')
    a('<text x="40" y="52" font-size="26" font-weight="700" fill="#1a2233">CapabilityForge · 系统结构-行为-关系图（SBR）</text>')
    a('<text x="40" y="80" font-size="14" fill="#5b6780">结构=组件 · 行为=接口/功能 · 关系=数据流/控制流/反馈流 ｜ 基线：v2 实施现状（2026-12-02） ｜ 事实源：A6-FACTS.md ｜ 1600×900</text>')
    # 层次带
    for y, label in [(115, "外部环境 / 输入处理层"), (395, "核心处理层"), (655, "输出 / 执行层")]:
        a(f'<text x="24" y="{y}" font-size="12" fill="#8a94a8" transform="rotate(-90 24 {y})">{esc(label)}</text>')
    # 连线（先画，节点覆盖其上）
    for frm_id, to_id, label, flow, bend, critical in EDGES:
        frm = next(n for n in NODES if n[0] == frm_id)
        to = next(n for n in NODES if n[0] == to_id)
        col, dash, w, _ = FLOW[flow]
        d = edge_path(frm, to, bend)
        if critical:
            w = 3
            col = "#D32F2F"
        a(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{w}" '
          f'{"stroke-dasharray=" + chr(34) + dash + chr(34) if dash != "solid" else ""} '
          f'marker-end="url(#ar-{flow})"/>')
        # 标签取连线中点附近
        ax, ay, aw, ah = anchor(frm)
        bx, by, bw, bh = anchor(to)
        mx, my = (ax + bx) / 2, (ay + by) / 2 + bend * 0.4 - 10
        tw = len(label) * 12 + 16
        a(f'<rect x="{mx - tw/2:.0f}" y="{my - 14:.0f}" width="{tw:.0f}" height="21" rx="4" fill="#ffffff" opacity="0.92"/>')
        a(f'<text x="{mx:.0f}" y="{my + 1:.0f}" font-size="12" fill="{col}" text-anchor="middle">{esc(label)}</text>')
    # 节点（role 超过框宽时折成两行，遵守 SBR「超长文字换行为两行」）
    for nid, label, role, x, y, w, h, fill, stroke in NODES:
        a(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
        a(f'<text x="{x + w/2:.0f}" y="{y + 26}" font-size="16" font-weight="700" fill="#1a2233" text-anchor="middle">{esc(label)}</text>')
        lines = wrap_role(role, w - 20)
        for i, line in enumerate(lines):
            a(f'<text x="{x + w/2:.0f}" y="{y + 47 + i*15}" font-size="11" fill="#4a556b" text-anchor="middle">{esc(line)}</text>')
        a(f'<text x="{x + w/2:.0f}" y="{y + h - 10}" font-size="10" fill="#7b869c" text-anchor="middle">[{nid}]</text>')
    # 图例
    ly = 806
    a('<rect x="40" y="788" width="1520" height="96" rx="8" fill="#ffffff" stroke="#d7deea"/>')
    a('<text x="58" y="812" font-size="13" font-weight="700" fill="#1a2233">图例 · 形状=结构角色</text>')
    legend_shapes = [("外部环境", "#F5F5F5", "#757575"), ("输入", "#E3F2FD", "#1976D2"),
                     ("控制", "#F3E5F5", "#7B1FA2"), ("存储", "#FFF9C4", "#F9A825"),
                     ("处理", "#E8F5E9", "#388E3C"), ("输出", "#FFE0B2", "#E65100")]
    for i, (t, fc, sc) in enumerate(legend_shapes):
        x = 58 + i * 132
        a(f'<rect x="{x}" y="822" width="20" height="14" rx="3" fill="{fc}" stroke="{sc}" stroke-width="1.5"/>')
        a(f'<text x="{x + 26}" y="834" font-size="11" fill="#4a556b">{esc(t)}</text>')
    a('<text x="870" y="812" font-size="13" font-weight="700" fill="#1a2233">图例 · 箭头=关系类型</text>')
    for i, (flow, (col, dash, w, label)) in enumerate(FLOW.items()):
        x = 870 + i * 150
        a(f'<line x1="{x}" y1="830" x2="{x + 40}" y2="830" stroke="{col}" stroke-width="{w}" '
          f'{"stroke-dasharray=" + chr(34) + dash + chr(34) if dash != "solid" else ""} '
          f'marker-end="url(#ar-{flow})"/>')
        a(f'<text x="{x + 46}" y="834" font-size="11" fill="#4a556b">{esc(label)}</text>')
    a('<line x1="1400" y1="830" x2="1440" y2="830" stroke="#D32F2F" stroke-width="3"/>')
    a('<text x="1446" y="834" font-size="11" fill="#4a556b">关键路径</text>')
    a('<text x="58" y="864" font-size="11" fill="#7b869c">注：本图为给人看的展示投影，不作门禁判定依据；判定来自可机读校验（docs/24）。规范 visual-model/SBR_v2.md · CC BY 4.0 · PJZer0</text>')
    a('</svg>')
    return "\n".join(p)


def self_check(svg: str) -> dict:
    """SBR 质量清单的机器可判部分。"""
    return {
        "canvas_1600x900": 'viewBox="0 0 1600 900"' in svg,
        "nodes_5_to_9": 5 <= len(NODES) <= 9,
        "no_isolated": all(any(e[0] == n[0] or e[1] == n[0] for e in EDGES) for n in NODES),
        "has_legend": "图例" in svg and all(v[3] in svg for v in FLOW.values()),
        "has_bezier": svg.count(" C") >= len(EDGES),
        "has_arrow_markers": all(f'id="ar-{f}"' in svg for f in FLOW),
        "critical_path_marked": "#D32F2F" in svg,
    }


def main():
    svg = build_svg()
    (HERE / "sbr.svg").write_text(svg, encoding="utf-8")
    html = ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
            '<title>A6 · SBR 系统结构-行为-关系图</title>'
            '<body style="margin:0;background:#eef1f6;display:flex;justify-content:center">'
            + svg + '</body></html>')
    (HERE / "sbr.html").write_text(html, encoding="utf-8")
    checks = self_check(svg)
    print("SBR checks:", checks)
    if not all(checks.values()):
        raise SystemExit("SBR quality gate failed")
    print(f"WROTE {HERE/'sbr.svg'} and {HERE/'sbr.html'}")


if __name__ == "__main__":
    main()
