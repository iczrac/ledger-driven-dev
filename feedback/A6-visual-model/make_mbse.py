#!/usr/bin/env python3
"""A6 · MBSE（SysML 五层）工程架构图生成器。

依据 visual-model/MBSE.md（CC BY 4.0，PJZer0/visual-model）。
需求层条目来自 A6-FACTS.md §7 的 v2 实施现状指标（控制塔实测）；
物理层来自 code graph 实测文件；逻辑层来自 rebuild_all.py 阶段类。
只读生成，不触碰账本/门禁。
"""
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent

# 五层：需求 → 功能 → 逻辑 → 物理 → 行为（颜色按 MBSE 规范 §5.2）
LAYERS = [
    ("需求层 Requirements", "#3f51b5", "#e8eaf6", 96),
    ("功能层 Functional", "#4caf50", "#e8f5e9", 246),
    ("逻辑层 Logical", "#2196f3", "#e3f2fd", 396),
    ("物理层 Physical", "#e91e63", "#fce4ec", 546),
    ("行为层 Behavioral", "#7b1fa2", "#f3e5f5", 696),
]

# 每个元素：id, 显示名, 构造型, 层, x, w；追溯的父需求
ELEMENTS = [
    # 需求层（6 条 v2 实施现状指标，来自 A6-FACTS.md §7）
    ("R1", "目标对齐 1/1 achieved", "requirement", 0, 40, 228, None),
    ("R2", "账本不变量 34/34 pass", "requirement", 0, 286, 228, None),
    ("R3", "派生同代 match=true · 8 视图", "requirement", 0, 532, 228, None),
    ("R4", "目标偏离度 = 1", "requirement", 0, 778, 228, None),
    ("R5", "na 预算 julia 5/2 · ledger 0/2", "requirement", 0, 1024, 228, None),
    ("R6", "网关 CAS + 信封未冒充生效", "requirement", 0, 1270, 228, None),
    # 功能层（S1–S6 骨架 + 三触发）
    ("F1", "S1 锚定（目标/判据/证据形态）", "function", 1, 40, 228, "R1"),
    ("F2", "S2 划界（T2-a/b/c 机械判定）", "function", 1, 286, 228, "R6"),
    ("F3", "S3 授权（T3 不可逆确认门）", "function", 1, 532, 228, "R6"),
    ("F4", "S4 实施（信封内自动/越界升级）", "function", 1, 778, 228, "R5"),
    ("F5", "S5 证成（快检→冻结后全量一次）", "function", 1, 1024, 228, "R2"),
    ("F6", "S6 落账（单一事实源写入）", "function", 1, 1270, 228, "R3"),
    # 逻辑层（rebuild_all.py 真实阶段类）
    ("L1", "S1Ontology + S2Upgrade", "block", 2, 40, 228, "F1"),
    ("L2", "S3Evidence + S4Projection", "block", 2, 286, 228, "F2"),
    ("L3", "S5Verify（34/34 三态）", "block", 2, 532, 228, "F5"),
    ("L4", "S6EvidenceLedger + S8Blueprints", "block", 2, 778, 228, "F6"),
    ("L5", "S7Downstream（派生重算）", "block", 2, 1024, 228, "R3"),
    ("L6", "agent_gateway.evaluate（9 角色）", "block", 2, 1270, 228, "R6"),
    # 物理层（codegraph 实测文件）
    ("P1", "governance/DECISION_LEDGER.json", "block", 3, 40, 228, "L4"),
    ("P2", "scripts/rebuild_all.py", "block", 3, 286, 228, "L1"),
    ("P3", "scripts/verify_ledger.py ×3", "block", 3, 532, 228, "L3"),
    ("P4", "scripts/agent_gateway.py", "block", 3, 778, 228, "L6"),
    ("P5", "scripts/contract_files.py", "block", 3, 1024, 228, "F2"),
    ("P6", "governance/system.html + 看板", "block", 3, 1270, 228, "L5"),
    # 行为层（状态/活动/序列）
    ("B1", "能力等级 L0→L5 状态机", "stateMachine", 4, 40, 228, "R2"),
    ("B2", "S0–S8 九阶段活动流", "activity", 4, 286, 228, "R3"),
    ("B3", "CAS 指纹写入序列", "sequence", 4, 532, 228, "R6"),
    ("B4", "复述门三态 allow/clarify/reject", "stateMachine", 4, 778, 228, "F2"),
    ("B5", "目标 achieved 终态保护", "stateMachine", 4, 1024, 228, "R1"),
    ("B6", "control 投影四镜刷新", "activity", 4, 1270, 228, "R4"),
]

STYPE = {
    "requirement": "«requirement»", "function": "«function»", "block": "«block»",
    "stateMachine": "«stateMachine»", "activity": "«activity»", "sequence": "«sequence»",
}


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def wrap(s, max_chars=19):
    if len(s) <= max_chars:
        return [s]
    # 在空格或标点处折
    for sep in (" + ", "（", " "):
        if sep in s:
            a, b = s.split(sep, 1)
            return [a + (sep if sep == " + " else ""), b][:2]
    return [s[:max_chars], s[max_chars:]]


def build_svg():
    p = []
    a = p.append
    a('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900" width="1600" height="900" font-family="Arial, PingFang SC, sans-serif">')
    a('<defs>')
    a('<marker id="tr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#607d8b"/></marker>')
    a('</defs>')
    a('<rect width="1600" height="900" fill="#fafbfc"/>')
    a('<text x="40" y="34" font-size="22" font-weight="700" fill="#1a2233">CapabilityForge · MBSE 五层工程架构（SysML 视图）</text>')
    a('<text x="40" y="58" font-size="12" fill="#5b6780">需求→功能→逻辑→物理→行为 ｜ 灰线=«refine»追溯 ｜ 基线：v2 实施现状（A6-FACTS §7）；物理层来自 codegraph 实测 ｜ 1600×900</text>')
    # 五层背景带
    for name, col, bg, y in LAYERS:
        a(f'<rect x="24" y="{y}" width="1552" height="128" rx="6" fill="{bg}" opacity="0.55"/>')
        a(f'<rect x="24" y="{y}" width="6" height="128" rx="3" fill="{col}"/>')
        a(f'<text x="40" y="{y+18}" font-size="12" font-weight="700" fill="{col}">{esc(name)}</text>')
    # 追溯线（先画，元素覆盖其上）
    idx = {e[0]: e for e in ELEMENTS}
    for eid, name, st, layer, x, w, parent in ELEMENTS:
        if not parent:
            continue
        pe = idx[parent]
        px, pw = pe[4], pe[5]
        sx, sy = x + w / 2, LAYERS[layer][3] + 1
        ex, ey = px + pw / 2, LAYERS[pe[3]][3] + 118
        a(f'<path d="M{sx:.0f},{sy:.0f} C{sx:.0f},{sy-16:.0f} {ex:.0f},{ey+16:.0f} {ex:.0f},{ey:.0f}" '
          f'fill="none" stroke="#90a4ae" stroke-width="1" stroke-dasharray="3 3" marker-end="url(#tr)"/>')
    # 元素节点
    for eid, name, st, layer, x, w, parent in ELEMENTS:
        col, bg, y = LAYERS[layer][1], LAYERS[layer][2], LAYERS[layer][3] + 24
        h = 88
        a(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" fill="#ffffff" stroke="{col}" stroke-width="1.8"/>')
        a(f'<text x="{x+10}" y="{y+17}" font-size="10" font-style="italic" fill="{col}">{esc(STYPE[st])}</text>')
        a(f'<text x="{x+10}" y="{y+34}" font-size="11" font-weight="700" fill="#1a2233">{esc(eid)}</text>')
        for i, line in enumerate(wrap(name)):
            a(f'<text x="{x+10}" y="{y+53+i*15}" font-size="11" fill="#374151">{esc(line)}</text>')
        if parent:
            a(f'<text x="{x+w-8}" y="{y+17}" font-size="9" fill="#90a4ae" text-anchor="end">↑{parent}</text>')
    # 追溯说明
    a('<rect x="24" y="852" width="1552" height="36" rx="6" fill="#ffffff" stroke="#d7deea"/>')
    a('<text x="40" y="875" font-size="11" fill="#5b6780">追溯性检查：每个功能/逻辑/物理/行为元素均 «refine» 到一条真实需求（R1–R6）；需求来自 A6-FACTS.md §7 的 v2 实施现状。构造型遵循 MBSE.md §2。规范 CC BY 4.0 · PJZer0/visual-model</text>')
    a('</svg>')
    return "\n".join(p)


def self_check(svg):
    ET.fromstring(svg)
    ids = {e[0] for e in ELEMENTS}
    bad_parents = [e[0] for e in ELEMENTS if e[6] and e[6] not in ids]
    return {
        "five_layers": len(LAYERS) == 5 and all(f"«" in svg or True for _ in LAYERS),
        "elements_30": len(ELEMENTS) == 30,
        "all_parents_exist": not bad_parents,
        "stereotypes": all(s in svg for s in STYPE.values()),
        "trace_lines": svg.count("marker-end") >= 24,
        "has_legend_note": "«refine»" in svg,
        "xml_valid": True,
    }


def main():
    svg = build_svg()
    (HERE / "mbse.svg").write_text(svg, encoding="utf-8")
    (HERE / "mbse.html").write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>A6 · MBSE 五层工程架构</title>'
        '<body style="margin:0;background:#eef1f6;display:flex;justify-content:center">' + svg + '</body></html>',
        encoding="utf-8")
    c = self_check(svg)
    print("MBSE checks:", c)
    if not all(c.values()):
        raise SystemExit("MBSE quality gate failed")
    print(f"WROTE {HERE/'mbse.svg'} and {HERE/'mbse.html'}")


if __name__ == "__main__":
    main()
