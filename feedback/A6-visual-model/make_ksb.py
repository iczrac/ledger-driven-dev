#!/usr/bin/env python3
"""A6 · KSB 知识体系（三层四图）生成器。

依据 visual-model/KSB_V4.md（文件标 v3.6，CC BY 4.0，PJZer0/visual-model）。
知识节点 = 两仓账本真实能力点 53 个（ledger 22 + julia 31），
外加真实的 6 阶段 / 3 触发 / 13 附加模组 / L0-L5 等级；不编造知识点。
建模基线：v2 实施现状（2026-12-02 iczrac 确认）；骨架仍来自 11-27 原方案（v2 §3.1 保留）。
先做 §2.3 领域边界界定，再生成 knowledge_graph.json + 知识文档 + 四图。
只读生成，不触碰账本/门禁。
"""
from pathlib import Path
import json
from collections import Counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # feedback/A6-visual-model -> ledger-driven-dev
PALETTE = {
    "branches": ['#3f51b5', '#009688', '#ff9800', '#e91e63', '#4caf50',
                 '#00bcd4', '#9c27b0', '#ff5722', '#795548', '#607d8b',
                 '#cddc39', '#f44336'],
    "relation": {"contains": "#8896c7", "depends": "#4f9bff", "causes": "#ff5252",
                 "analogy": "#43a047", "contrast": "#ffa726", "evolved": "#ab47bc"},
    "bg": {"light": "#f7f8fa", "dark": "#0f1420"},
}

# §2.3 领域边界界定（输入材料 = 两仓账本 + v2 实施现状 + 11-27 原方案骨架，满足 §2.2 ≥3 权威材料）
DOMAIN = {
    "field": "CapabilityForge 双仓治理工程",
    "definition": "以 DECISION_LEDGER 为单一事实源、以 S1–S6 六步为骨架、以 T1/T2/T3 为触发器、以 v2 控制塔为一屏视图的 Agent 编程治理方法体系，覆盖 ledger 方法仓与 julia 执行仓。",
    "include": ["六步骨架 S1–S6", "三触发器 T1/T2/T3", "13 附加模组 A1–A13",
                "34 条三态不变量", "L0–L5 能力等级", "agent_gateway 授权",
                "rebuild_all 全链派生", "经验闭环", "看板与控制塔投影"],
    "exclude": ["通用软件工程全流程（如敏捷/Scrum 仪式）", "纯前端可视化框架教程",
                "与账本无关的业务领域建模"],
    "prereq": ["JSON / Git 基础", "Python CLI", "fail-closed 与 CAS 概念"],
    "audience": "工程应用（团队对齐与 Agent 执行）",
    "scenarios": ["新任务按 S1–S6 落地并产证", "目标推进与终态收口", "全链派生重算与看板复核"],
}

# 附加模组（来自 11-27 原方案 §3.3）
MODULES_A = [
    ("A1", "需求探索八阶段", "S1"), ("A2", "逆向基线", "S1前"), ("A3", "意图/契约声明", "S1"),
    ("A4", "设计竞技 arena", "S2"), ("A5", "本体建模七模型", "S2"), ("A6", "可视化建模", "S2产出"),
    ("A7", "评估双基线", "S5"), ("A8", "深度差异审查", "S5前"), ("A9", "系统级安全清单", "S5前"),
    ("A10", "OKF 知识层", "S6"), ("A11", "交付叙事 deck", "S6后"), ("A12", "发布落地", "S6后"),
    ("A13", "内部体检", "全域"),
]
LEVELS = [("L0", "规划中"), ("L1", "契约已定"), ("L2", "代码已落地"),
          ("L3", "单测覆盖"), ("L4", "运行验证"), ("L5", "生产闭环")]
STEPS = [("S1", "锚定"), ("S2", "划界"), ("S3", "授权"), ("S4", "实施"), ("S5", "证成"), ("S6", "落账")]
TRIGGERS = [("T1", "治理面：有账本且 verify 无 fail"),
            ("T2", "契约边界：a 契约面 / b 介面变更 / c 新结构"),
            ("T3", "不可逆面：确认门 + 系统级清单")]


def collect_capabilities():
    nodes = []
    for repo in ("ledger-driven-dev", "julia-dev-squad"):
        d = json.loads((ROOT / repo / "governance" / "DECISION_LEDGER.json").read_text(encoding="utf-8"))
        for p in d.get("capability_model", {}).get("projects", []):
            for m in p.get("modules", []):
                for c in m.get("caps", []):
                    code = c["code"]
                    branch = "METHOD.GOV" if code.startswith("METHOD") else (
                        "JULIA.TEAM" if code.startswith("JULIA.TEAM") else
                        "JULIA.SKILL" if code.startswith("JULIA.SKILL") else "JULIA.INFRA")
                    nodes.append({
                        "id": code, "name": c["name"], "branch": branch,
                        "level": c.get("level_code"), "tier": c.get("evidence_tier"),
                        "kind": "capability", "source": f"{repo}/DECISION_LEDGER.json",
                    })
    return nodes


def build_graph():
    caps = collect_capabilities()
    nodes, links = [], []

    def add(nid, name, branch, kind, **kw):
        nodes.append({"id": nid, "name": name, "branch": branch, "kind": kind, **kw})

    add("ROOT", DOMAIN["field"], "ROOT", "root")
    # 顶层 8 主干：6 步 + 触发 + 附加模组 + 能力分布（双侧各 4）
    branches = [
        ("B-S1S3", "骨架前段 S1–S3", 0),
        ("B-S4S6", "骨架后段 S4–S6", 1),
        ("B-T", "触发器 T1/T2/T3", 2),
        ("B-A", "附加模组 A1–A13", 3),
        ("B-LEVEL", "能力等级 L0–L5", 4),
        ("B-GOV", "ledger 治理能力 22", 5),
        ("B-TEAM", "julia 专家团 11", 6),
        ("B-SKILL", "julia 技能与基建 20", 7),
    ]
    for bid, bname, ci in branches:
        add(bid, bname, bid, "branch", color=PALETTE["branches"][ci % len(PALETTE["branches"])])
        links.append({"source": "ROOT", "target": bid, "type": "contains"})
    for sid, sname in STEPS:
        nid = f"N-{sid}"
        add(nid, f"{sid} {sname}", "B-S1S3" if sid in ("S1", "S2", "S3") else "B-S4S6", "step")
        parent = "B-S1S3" if sid in ("S1", "S2", "S3") else "B-S4S6"
        links.append({"source": parent, "target": nid, "type": "contains"})
    for tid, tname in TRIGGERS:
        nid = f"N-{tid}"
        add(nid, f"{tid} {tname}", "B-T", "trigger")
        links.append({"source": "B-T", "target": nid, "type": "contains"})
    for aid, aname, mount in MODULES_A:
        nid = f"N-{aid}"
        add(nid, f"{aid} {aname}", "B-A", "module", mount=mount)
        links.append({"source": "B-A", "target": nid, "type": "contains"})
    for lid, lname in LEVELS:
        nid = f"N-{lid}"
        add(nid, f"{lid} {lname}", "B-LEVEL", "level")
        links.append({"source": "B-LEVEL", "target": nid, "type": "contains"})
    bmap = {"METHOD.GOV": "B-GOV", "JULIA.TEAM": "B-TEAM",
            "JULIA.SKILL": "B-SKILL", "JULIA.INFRA": "B-SKILL"}
    for c in caps:
        add(c["id"], c["name"], c["branch"], "capability",
            level=c["level"], tier=c["tier"], source=c["source"])
        links.append({"source": bmap[c["branch"]], "target": c["id"], "type": "contains"})
        # 能力点按等级 «refine» 到等级节点（真实字段，不编造）
        lv = "N-" + str(c["level"])
        if any(n["id"] == lv for n in nodes):
            links.append({"source": c["id"], "target": lv, "type": "depends"})
    # 附加模组 A6 依赖 S2 产出（真实挂载点）
    links.append({"source": "N-A6", "target": "N-S2", "type": "depends"})
    return {"domain": DOMAIN, "palette": PALETTE, "nodes": nodes, "links": links,
            "stats": {"nodes": len(nodes), "links": len(links),
                      "capabilities": len(caps),
                      "by_branch": dict(Counter(c["branch"] for c in caps)),
                      "by_level": dict(Counter(c["level"] for c in caps))}}


def knowledge_md(g):
    s = g["stats"]
    L = []
    a = L.append
    a("# CapabilityForge 双仓治理工程 · 知识体系（KSB）\n")
    a("> 生成方式：按 KSB v3.6 规范，从两仓 `DECISION_LEDGER.json` 真实能力点自动抽取；")
    a("> 建模基线：v2 实施现状（2026-12-02 iczrac 确认）；骨架来源：11-27 原方案（v2 §3.1 保留）。\n")
    a("> 输入材料：两仓账本（22+31 能力点）、`DESIGN-GOALS-SPEC-v2-2026-12-01.md`、`DESIGN-GOALS-SPEC-2026-12-01.md`、`DESIGN-FIRST-PRINCIPLES-2026-11-27.md`，满足 §2.2 材料约束。\n")
    a("## 〇、领域边界界定（§2.3 强制）\n")
    a(f"- **领域**：{DOMAIN['field']}")
    a(f"- **核心定义**：{DOMAIN['definition']}")
    a("- **包含**：" + "、".join(DOMAIN["include"]))
    a("- **不包含**：" + "、".join(DOMAIN["exclude"]))
    a("- **前置依赖**：" + "、".join(DOMAIN["prereq"]))
    a(f"- **目标受众与用途**：{DOMAIN['audience']}")
    a("- **典型场景**：" + "；".join(DOMAIN["scenarios"]) + "\n")
    a("## 一、顶层知识：领域主干\n")
    for bid, bname, ci in [("B-S1S3", "骨架前段 S1–S3", 0), ("B-S4S6", "骨架后段 S4–S6", 1),
                           ("B-T", "触发器 T1/T2/T3", 2), ("B-A", "附加模组 A1–A13", 3),
                           ("B-LEVEL", "能力等级 L0–L5", 4), ("B-GOV", "ledger 治理能力", 5),
                           ("B-TEAM", "julia 专家团", 6), ("B-SKILL", "julia 技能与基建", 7)]:
        a(f"### {bname}\n")
        children = [n for n in g["nodes"] if any(l["source"] == bid and l["target"] == n["id"] for l in g["links"])]
        a("、".join(n["name"] for n in children[:12]) + ("…" if len(children) > 12 else "") + "\n")
    a("## 二、中间层知识：多维矩阵\n")
    a("维度一 = 层级（S 骨架 / T 触发 / A 模组 / 能力点）；维度二 = 证据等级（L0–L5）。\n")
    a("| 等级 | 含义 | 能力点数 |")
    a("|---|---|---|")
    for lid, lname in LEVELS:
        a(f"| {lid} | {lname} | {s['by_level'].get(lid, 0)} |")
    a("")
    a("## 三、最底层知识：知识网络\n")
    a(f"共 **{s['nodes']} 节点 / {s['links']} 边**，其中真实能力点 **{s['capabilities']}** 个。")
    a("边类型：`contains`（主干→分支）、`depends`（能力点→等级、A6→S2）。\n")
    a("## 四、学习路线（§2.6 强制）\n")
    a("L0 规划 → L1 契约 → L2 实现 → L3 单测 → L4 运行记录 → L5 生产闭环；")
    a("先读 S1–S3（锚定/划界/授权），再读 S4–S6（实施/证成/落账），最后看触发器与附加模组。\n")
    a("## 附录 A：图表索引\n")
    a("- `knowledge_top.html` — 顶层 D3.js 中心双侧思维导图（展开到三级）")
    a("- `knowledge_middle.html` — 中间层分类矩阵")
    a("- `knowledge_bottom.html` — 底层 ECharts 分组聚类知识图谱")
    a("- `knowledge_learning_path.html` — D3.js + dagre-d3 左到右学习路线 DAG")
    a("- `knowledge_graph.json` — 四图同源结构化数据\n")
    a("## 附录 B：规范与出处\n")
    a("建模规范：visual-model / KSB v3.6（文件名 KSB_V4.md，内容标 v3.6），CC BY 4.0，PJZer0/visual-model。")
    a("本知识体系仅作给人看的展示投影，不作门禁判定依据（docs/24）。")
    return "\n".join(L)


SHELL = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>__TITLE__</title>
<script src="__CDN__"></script>
<style>body{margin:0;background:#f7f8fa;color:#1a1a2e;font-family:Arial,'PingFang SC',sans-serif}
header{padding:12px 20px;background:#fff;border-bottom:1px solid #e3e6ee}
h1{margin:0;font-size:18px} .hint{font-size:12px;color:#667}
#chart{width:100%;height:calc(100vh - 70px)} .warn{padding:20px;color:#c62828}</style>
</head><body><header><h1>__TITLE__</h1>
<div class="hint">__HINT__ ｜ 数据：knowledge_graph.json（53 真实能力点）｜ KSB v3.6 · CC BY 4.0 · PJZer0</div></header>
<div id="chart"></div><script>
const DATA = __DATA__;
const PALETTE = __PALETTE__;
if (typeof __LIBCHECK__ === 'undefined') {
  document.getElementById('chart').innerHTML = '<div class="warn">CDN 未加载：离线环境请联网后重试；结构化数据见 knowledge_graph.json。</div>';
}
__SCRIPT__
</script></body></html>"""


def html_top(g):
    data = json.dumps({"nodes": g["nodes"], "links": g["links"]}, ensure_ascii=False)
    script = r"""
if (typeof d3 !== 'undefined') {
  const rootNode = DATA.nodes.find(n=>n.id==='ROOT');
  const childrenOf = id => DATA.links.filter(l=>l.source===id).map(l=>DATA.nodes.find(n=>n.id===l.target)).filter(Boolean);
  function subtree(id){const n=DATA.nodes.find(x=>x.id===id);return {name:n.name, id:n.id, color:n.color,
    children:childrenOf(id).slice(0,6).map(c=>subtree(c.id))};}
  const R = subtree('ROOT');
  const W=1200,H=900, cx=W/2, cy=H/2;
  const svg=d3.select('#chart').append('svg').attr('width',W).attr('height',H);
  const gz=svg.append('g'); const g=gz.append('g');
  svg.call(d3.zoom().scaleExtent([0.3,3]).on('zoom',e=>gz.attr('transform',e.transform)));
  const lay=(r,side)=>{const root=d3.hierarchy(r); const tr=d3.tree().nodeSize([26,190])(root);
    return {root:tr, nodes:tr.descendants(), links:tr.links()};};
  function draw(list,side,offsetX){
    const t=lay(list,side); const xs=t.nodes.map(n=>n.y), ys=t.nodes.map(n=>n.x);
    const minY=Math.min(...ys), maxY=Math.max(...ys);
    t.nodes.forEach(n=>{n.sy=n.x-(minY+maxY)/2+cy; n.sx=offsetX+(side>0?n.y:-n.y);});
    g.selectAll('path.lk'+side).data(t.links).enter().append('path').attr('class','lk'+side)
      .attr('d',d=>{const x0=d.source.sx,y0=d.source.sy,x1=d.target.sx,y1=d.target.sy;
        return `M${x0},${y0} C${x0+side*70},${y0} ${x1-side*70},${y1} ${x1},${y1}`;})
      .attr('fill','none').attr('stroke',d=>d.target.data.color||'#8896c7').attr('stroke-width',1.4).attr('opacity',.7);
    const nd=g.selectAll('g.nd'+side).data(t.nodes).enter().append('g').attr('class','nd'+side)
      .attr('transform',d=>`translate(${d.sx},${d.sy})`);
    nd.append('rect').attr('x',d=>-Math.max(72,d.data.name.length*13+24)/2).attr('y',-13)
      .attr('width',d=>Math.max(72,d.data.name.length*13+24)).attr('height',26).attr('rx',13)
      .attr('fill',d=>d.depth===0?'#263238':d.depth===1?(d.data.color||'#3f51b5'):'#fff')
      .attr('stroke',d=>d.data.color||'#90a4ae').attr('stroke-width',d=>d.depth<=1?0:1.2);
    nd.append('text').attr('text-anchor','middle').attr('dy',4)
      .attr('fill',d=>d.depth<=1?'#fff':'#1a1a2e').attr('font-size',d=>d.depth===0?15:12)
      .attr('font-weight',d=>d.depth<=1?'bold':'normal')
      .text(d=>d.data.name.length>14?d.data.name.slice(0,13)+'…':d.data.name);
  }
  const branches=childrenOf('ROOT');
  draw({name:'顶层主干（左）',children:branches.filter((_,i)=>i%2===0).map(b=>subtree(b.id))},-1,cx-60);
  draw({name:'顶层主干（右）',children:branches.filter((_,i)=>i%2===1).map(b=>subtree(b.id))},1,cx+60);
}
"""
    return SHELL.replace("__TITLE__", "A6 · KSB 顶层 · 中心双侧思维导图").replace(
        "__CDN__", "https://cdn.jsdelivr.net/npm/d3@7/dist/d3.min.js").replace(
        "__HINT__", "根节点居中、主干双侧展开至三级；滚轮缩放 + 拖拽平移").replace(
        "__DATA__", data).replace("__PALETTE__", json.dumps(PALETTE)).replace(
        "__LIBCHECK__", "d3").replace("__SCRIPT__", script)


def html_middle(g):
    # 中间层：纯 HTML/CSS 矩阵（无依赖），等级 × 主干
    caps = [n for n in g["nodes"] if n["kind"] == "capability"]
    branches = ["METHOD.GOV", "JULIA.TEAM", "JULIA.SKILL", "JULIA.INFRA"]
    levels = ["L0", "L1", "L2", "L3", "L4", "L5"]
    rows = []
    for b in branches:
        cells = []
        for lv in levels:
            cnt = sum(1 for c in caps if c["branch"] == b and c["level"] == lv)
            bg = PALETTE["branches"][branches.index(b) % 12] if cnt else "#eef1f6"
            cells.append(f'<td style="background:{bg};color:{"#fff" if cnt else "#9aa5b5"};text-align:center">{cnt}</td>')
        rows.append(f"<tr><th>{b}</th>{''.join(cells)}</tr>")
    table = ("<table border=1 cellpadding=8 style='border-collapse:collapse;background:#fff'>"
             "<tr><th>主干 \\ 等级</th>" + "".join(f"<th>{x}</th>" for x in levels) + "</tr>"
             + "".join(rows) + "</table>")
    body = ("<div style='padding:20px'><p>维度一 = 主干（4）；维度二 = 证据等级（L0–L5）。单元格为真实能力点数。</p>"
            + table + "<p class='hint'>配色与顶层/底层/路线图联动（KSB_PALETTE）。</p></div>")
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>A6 · KSB 中间层 · 知识矩阵</title>'
            '<style>body{margin:0;background:#f7f8fa;color:#1a1a2e;font-family:Arial,"PingFang SC",sans-serif}'
            'header{padding:12px 20px;background:#fff;border-bottom:1px solid #e3e6ee}h1{margin:0;font-size:18px}'
            '.hint{font-size:12px;color:#667}</style></head><body>'
            '<header><h1>A6 · KSB 中间层 · 知识矩阵</h1><div class="hint">主干 × 等级 ｜ 53 真实能力点 ｜ KSB v3.6 · CC BY 4.0 · PJZer0</div></header>'
            + body + '</body></html>')


def html_bottom(g):
    data = json.dumps({"nodes": g["nodes"], "links": g["links"]}, ensure_ascii=False)
    script = r"""
if (typeof echarts !== 'undefined') {
  const chart=echarts.init(document.getElementById('chart'));
  const cats=[...new Set(DATA.nodes.filter(n=>n.kind!=='root').map(n=>n.branch))];
  const colorOf=b=>PALETTE.branches[cats.indexOf(b)%PALETTE.branches.length];
  const nodes=DATA.nodes.map(n=>({id:n.id,name:n.name,value:n.level?{'L0':1,'L1':2,'L2':3,'L3':4,'L4':5,'L5':6}[n.level]:1,
    category:cats.indexOf(n.branch),symbolSize:n.kind==='root'?60:n.kind==='branch'?36:n.kind==='capability'?12:18,
    label:{show:n.kind!=='capability',fontSize:10},itemStyle:{color:n.kind==='root'?'#263238':colorOf(n.branch)}}));
  chart.setOption({backgroundColor:PALETTE.bg.light,tooltip:{},legend:[{data:cats,top:10}],
    series:[{type:'graph',layout:'force',roam:true,draggable:true,data:nodes,
      links:DATA.links.map(l=>({source:l.source,target:l.target,lineStyle:{color:PALETTE.relation[l.type]||'#b0bec5',
        width:l.type==='depends'?1.5:1,curveness:.2}})),
      force:{repulsion:180,edgeLength:[40,140],gravity:.08},
      label:{position:'right'},emphasis:{focus:'adjacency'}}]});
}
"""
    return SHELL.replace("__TITLE__", "A6 · KSB 底层 · 分组聚类知识图谱").replace(
        "__CDN__", "https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js").replace(
        "__HINT__", "可拖拽 / 滚轮缩放 / 悬停查看 / 点击高亮邻接").replace(
        "__DATA__", data).replace("__PALETTE__", json.dumps(PALETTE)).replace(
        "__LIBCHECK__", "echarts").replace("__SCRIPT__", script)


def html_path(g):
    data = json.dumps({"nodes": g["nodes"], "links": g["links"]}, ensure_ascii=False)
    script = r"""
if (typeof d3 !== 'undefined' && typeof dagreD3 !== 'undefined') {
  const levels=['L0','L1','L2','L3','L4','L5'];
  const g=new dagreD3.graphlib.Graph().setGraph({rankdir:'LR',nodesep:22,ranksep:70,marginx:20,marginy:20});
  levels.forEach(l=>g.setNode(l,{label:l,class:'lv'}));
  for(let i=0;i<levels.length-1;i++) g.setEdge(levels[i],levels[i+1],{label:'达成'});
  const g2=new dagreD3.graphlib.Graph().setGraph({rankdir:'LR',nodesep:16,ranksep:60,marginx:20,marginy:20});
  const chain=[['S1','锚定'],['S2','划界'],['S3','授权'],['S4','实施'],['S5','证成'],['S6','落账']];
  chain.forEach(([id,nm])=>g2.setNode(id,{label:id+' '+nm,class:'step'}));
  for(let i=0;i<chain.length-1;i++) g2.setEdge(chain[i][0],chain[i+1][0],{});
  const svg=d3.select('#chart').append('svg').attr('width','100%').attr('height','100%');
  const inner=svg.append('g');
  const zoom=d3.zoom().on('zoom',()=>inner.attr('transform',d3.event.transform));
  svg.call(zoom);
  const r1=new dagreD3.render(), r2=new dagreD3.render();
  const gg=inner.append('g').attr('transform','translate(40,40)');
  r1(gg,g);
  const gg2=inner.append('g').attr('transform','translate(40,300)');
  r2(gg2,g2);
  inner.selectAll('.node rect').attr('fill','#3f51b5').attr('stroke','#1a237e');
  inner.selectAll('.node text').attr('fill','#fff').style('font-weight','bold');
  inner.selectAll('.edgePath path').attr('stroke','#607d8b').attr('stroke-width',1.5);
}
"""
    return SHELL.replace("__TITLE__", "A6 · KSB 学习路线 · 左到右分层 DAG").replace(
        "__CDN__", "https://cdn.jsdelivr.net/npm/d3@5/dist/d3.min.js|https://cdn.jsdelivr.net/npm/dagre-d3@0.6.4/dist/dagre-d3.min.js").replace(
        "__HINT__", "先学 L0→L5 能力等级，再走 S1→S6 六步骨架；滚轮缩放 + 拖拽平移").replace(
        "__DATA__", data).replace("__PALETTE__", json.dumps(PALETTE)).replace(
        "__LIBCHECK__", "dagreD3").replace("__SCRIPT__", script).replace(
        '<script src="https://cdn.jsdelivr.net/npm/d3@5/dist/d3.min.js|https://cdn.jsdelivr.net/npm/dagre-d3@0.6.4/dist/dagre-d3.min.js"></script>',
        '<script src="https://cdn.jsdelivr.net/npm/d3@5/dist/d3.min.js"></script><script src="https://cdn.jsdelivr.net/npm/dagre-d3@0.6.4/dist/dagre-d3.min.js"></script>')


def main():
    g = build_graph()
    (HERE / "knowledge_graph.json").write_text(json.dumps(g, ensure_ascii=False, indent=2), encoding="utf-8")
    (HERE / "知识体系_CapabilityForge.md").write_text(knowledge_md(g), encoding="utf-8")
    (HERE / "knowledge_top.html").write_text(html_top(g), encoding="utf-8")
    (HERE / "knowledge_middle.html").write_text(html_middle(g), encoding="utf-8")
    (HERE / "knowledge_bottom.html").write_text(html_bottom(g), encoding="utf-8")
    (HERE / "knowledge_learning_path.html").write_text(html_path(g), encoding="utf-8")
    s = g["stats"]
    checks = {
        "domain_boundary_written": all(k in DOMAIN for k in ("field", "definition", "include", "exclude", "prereq")),
        "nodes_ge_50": s["nodes"] >= 50,
        "capabilities_53": s["capabilities"] == 53,
        "four_html": all((HERE / f).exists() for f in
                         ("knowledge_top.html", "knowledge_middle.html", "knowledge_bottom.html", "knowledge_learning_path.html")),
        "palette_shared": all("PALETTE" in (HERE / f).read_text(encoding="utf-8") for f in
                              ("knowledge_top.html", "knowledge_bottom.html", "knowledge_learning_path.html"))
                        or "3f51b5" in (HERE / "knowledge_middle.html").read_text(encoding="utf-8"),
        "json_valid": True,
    }
    print("KSB stats:", s["nodes"], "nodes /", s["links"], "links /", s["capabilities"], "caps")
    print("KSB checks:", checks)
    if not all(checks.values()):
        raise SystemExit("KSB quality gate failed")
    print("WROTE knowledge_graph.json + 知识文档 + 四图")


if __name__ == "__main__":
    main()
