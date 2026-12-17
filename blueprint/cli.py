"""架构图纸引擎命令行入口（标准库 argparse）。

    python3 -m blueprint.cli scan  --root <path> [--registry <path>] [--template python|javascript|<path>.json] [--ext .py] [--out <graph.json>]
    python3 -m blueprint.cli templates [--out <templates.json>]
    python3 -m blueprint.cli render --graph <g.json> [--overrides <o.json>] [--out <diagram.svg>]
    python3 -m blueprint.cli map   --graph <g.json> [--focus <node_id>] [--out <map.html>]
    python3 -m blueprint.cli focus --graph <g.json> --node <id> [--node <id> ...] [--out <focus.svg>]
    python3 -m blueprint.cli impact --graph <g.json> --node <id> [--node <id> ...] [--out <impact.json>]
    python3 -m blueprint.cli diff  --before <g1.json> --after <g2.json> [--out <diff.svg>]
    python3 -m blueprint.cli check --graph <g.json>
    python3 -m blueprint.cli --check --graph <g.json>
    python3 -m blueprint.cli confirm --intent-file <intent.json> [--out <confirm.svg>] [--json]
    python3 -m blueprint.cli gate --intent-file <intent.json> [--json]
    python3 -m blueprint.cli module-row --graph <g.json> --ledger <ledger.json> [--registry <r.json>]
                                      [--evidence <e.json>] [--out <module_row.html>] [--check] [--json]

    render：清单式——单文件 SVG，一屏看全，给不能开浏览器的人看，或放进文档/邮件、离线查看。
    map   ：地图式——系统 + 模块一屏看完，点模块卡片展开组件，--focus 高亮某节点。
            （render 与 map 是同一张图的两种视角，用途不同，不是重复功能：
              要「导一份带走的」用 render，要「自己钻取着看」用 map。）
    focus ：聚焦式——以 --node 为中心画同心环，红＝被依赖、蓝＝包含，一眼看波及谁。
    scan  ：--template 选解析模板（ast_import / regex 两种声明）；省略则按项目类型自动探测；
            --ext 可覆盖模板声明的扩展名。templates 子命令列出内置模板。
    confirm：画图纸前的复述确认图（六段：原话 / 复述 / 目标 / 方法方向 /
            传导链 / 对账口径）。数据取自 intent.json，缺字段显示「待填」，
            失锁时图上标红；--json 输出摘要（三段摘要值 / 已确认 / 是否失锁）。
    gate   ：确认门只读判定。render / map / focus / diff 四个出图命令支持
            --intent-file：提供时先过门——人没点头（unconfirmed）或原确认已被
            改动（stale）则**阻断出图**并退出 2。不提供时默认消费当前目录的
            intent.json（同样阻断）；当前目录无 intent.json 才降级为提示
            「本次出图未走确认门」。
    module-row：「模块」这一行图纸的样板行——模块树 × 目标/现状/规划/影响
            四状态并排，同一模块在四列里落在同一行；三种比对模式（并排 /
            叠加 / 差异）可切。四份事实源互相矛盾时直接报错、不出图。

退出码：0 成功 / 1 参数错误（含文件不存在、JSON 解析失败）/ 2 校验失败或确认门阻断。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .blueprint_index import (BLUEPRINTS, build_index, check_index,
                              file_digest as index_digest)

from .data_flow import (DataFlowError, build_data_flow, check_data_flow,
                        file_digest as flow_file_digest)
from .evidence_map import (EvidenceMapError, build_evidence_map,
                           check_evidence_map, file_digest as evidence_file_digest,
                           to_plan as evidence_to_plan)
from .gate import EXIT_BLOCKED, gate_note, require_confirmation

# 不带 --intent-file 时默认消费的意图文件（相对当前目录）。
DEFAULT_INTENT = "intent.json"
from .goal_snapshot import (GoalSnapshotError, build_goal_snapshot,
                            check_goal_snapshot, file_digest as goal_file_digest)
from .graph import apply_overrides, build_from_source, check_graph, impact_up
from .rows import build_rows, check_rows, write_rows
from .views import VIEW_FILES, check_views, write_views
from .module_row import ModuleRowError, build_module_row, check_module_row, file_digest
from .ontology_map import (OntologyMapError, build_ontology_map,
                           check_ontology_map, file_digest as onto_map_digest)
from .render import render_diff, render_focus, render_map, render_svg
from .render_blueprint_index import (render_blueprint_index,
                                     render_blueprint_index_json)
from .render_data_flow import render_data_flow, render_data_flow_json
from .render_evidence_map import render_evidence_map, render_evidence_map_json
from .render_goal_snapshot import (render_goal_snapshot,
                                   render_goal_snapshot_json)
from .render_ontology_map import render_ontology_map, render_ontology_map_json
from .render_intent import confirmation_summary, render_confirmation
from .render_module_row import render_module_row, render_module_row_json
from .template import list_templates, load_template, template_for


def _template_ids() -> str:
    """help 中展示可用模板 id；模板缺失时也不应让 parser 构建失败。"""
    try:
        return ", ".join(t["id"] for t in list_templates())
    except (OSError, ValueError):
        return "python, javascript"


class _Parser(argparse.ArgumentParser):
    """把 argparse 默认的退出码 2 改成派工单要求的「参数错误 = 1」。"""

    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: 参数错误：{message}\n")


def _build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="python3 -m blueprint.cli",
                     description="架构图纸引擎（四层图纸 / 地图式 / 聚焦式 + 向上影响传导）")
    parser.add_argument("--check", action="store_true", help="配合顶层 --graph 校验图合法性")
    parser.add_argument("--graph", dest="top_graph", help="顶层 --check 要校验的 graph JSON")
    sub = parser.add_subparsers(dest="cmd")

    scan = sub.add_parser("scan", help="从源码 + 可选 registry 自动推导图纸")
    scan.add_argument("--root", required=True, help="源码根目录")
    scan.add_argument("--registry", help="可选 registry.json（补能力层）")
    scan.add_argument("--template", metavar="ID|PATH",
                      help=f"解析模板：内置 id 或 JSON 路径；省略则自动探测。可用：{_template_ids()}")
    scan.add_argument("--ext", action="append", help="扫描扩展名，可重复；覆盖模板声明的 extensions")
    scan.add_argument("--out", help="输出 graph JSON 路径；省略则 stdout")
    scan.add_argument("--check", action="store_true", help="产出后校验，不合法则退出 2 且不落盘")

    templates = sub.add_parser("templates", help="列出可用解析模板（id / 名称 / 扩展名 / 依赖解析方式）")
    templates.add_argument("--out", help="输出 JSON 路径；省略则 stdout")

    render = sub.add_parser(
        "render",
        help="把图纸渲染成单文件 SVG（清单式）",
        description=(
            "把图纸渲染成单文件 SVG（清单式视图）。"
            "适用场景：要给不能开浏览器的人看、要放进文档或邮件、"
            "要离线保存或版本对比时用这个。"
            "要在浏览器里点着模块展开组件，请用 map。"
        ))
    render.add_argument("--graph", required=True, help="graph JSON 路径")
    render.add_argument("--overrides", help="人确认修正 JSON（叠加且修正优先）")
    render.add_argument("--out", help="输出 SVG 路径；省略则 stdout")
    render.add_argument("--check", action="store_true", help="渲染前校验，不合法则退出 2")
    render.add_argument("--intent-file", help="intent.json 路径；缺省消费当前目录 intent.json（未点头/失锁则阻断出图）")

    impact = sub.add_parser("impact", help="沿 contains 边向上列出受影响节点与路径")
    impact.add_argument("--graph", required=True, help="graph JSON 路径")
    impact.add_argument("--node", action="append", required=True, help="底层节点 id，可重复")
    impact.add_argument("--out", help="输出 impact JSON 路径；省略则 stdout")
    impact.add_argument("--check", action="store_true", help="计算前校验，不合法则退出 2")

    map_view = sub.add_parser(
        "map",
        help="地图式 HTML（交互式浏览）：系统 + 模块一屏看完，点击展开组件",
        description=(
            "把图纸渲染成可交互的地图式 HTML：浏览器里打开，系统与模块一屏看完，"
            "点模块卡片展开组件。"
            "适用场景：要自己浏览、逐层钻取、演示给人看时用这个。"
            "要一份能直接放进文档或邮件、离线也能看的单文件，请用 render。"
        ))
    map_view.add_argument("--graph", required=True, help="graph JSON 路径")
    map_view.add_argument("--focus", help="可选，要高亮并默认展开的节点 id")
    map_view.add_argument("--out", help="输出 HTML 路径；省略则 stdout")
    map_view.add_argument("--check", action="store_true", help="渲染前校验，不合法则退出 2")
    map_view.add_argument("--intent-file", help="intent.json 路径；缺省消费当前目录 intent.json（未点头/失锁则阻断出图）")

    focus = sub.add_parser("focus", help="聚焦式 SVG：以被改节点为中心，红=被依赖 / 蓝=包含")
    focus.add_argument("--graph", required=True, help="graph JSON 路径")
    focus.add_argument("--node", action="append", required=True, help="被改的节点 id，可重复")
    focus.add_argument("--out", help="输出 SVG 路径；省略则 stdout")
    focus.add_argument("--check", action="store_true", help="计算前校验，不合法则退出 2")
    focus.add_argument("--intent-file", help="intent.json 路径；缺省消费当前目录 intent.json（未点头/失锁则阻断出图）")

    diff = sub.add_parser("diff", help="现状图 vs 规划图 SVG（绿新增/红删除/黄修改）")
    diff.add_argument("--before", required=True, help="现状图 graph JSON")
    diff.add_argument("--after", required=True, help="规划图 graph JSON（人确认修正后）")
    diff.add_argument("--out", help="输出 diff SVG 路径；省略则 stdout")
    diff.add_argument("--check", action="store_true", help="渲染前校验两图，不合法则退出 2")
    diff.add_argument("--intent-file", help="intent.json 路径；缺省消费当前目录 intent.json（未点头/失锁则阻断出图）")

    views = sub.add_parser("views", help="从领域模型切出 C4 视图并检查是否被手改")
    views.add_argument("--root", required=True, help="项目根目录")
    views.add_argument("--registry", help="可选 registry.json，用于 realizes 边")
    views.add_argument("--out-dir", default="blueprints/views",
                       help="视图目录，相对 --root")
    views.add_argument("--check", action="store_true", help="只比较，不写文件")
    views.add_argument("--json", action="store_true", help="输出摘要 JSON")

    rows = sub.add_parser("rows", help="从契约与行为事实源生成接口行、行为行")
    rows.add_argument("--root", required=True, help="项目根目录")
    rows.add_argument("--out-dir", default="blueprints/rows", help="行目录，相对 --root")
    rows.add_argument("--check", action="store_true", help="只比较，不写文件")
    rows.add_argument("--json", action="store_true", help="输出摘要 JSON")

    check = sub.add_parser("check", help="校验 graph JSON：id 唯一 / 边端点存在 / 无环")
    check.add_argument("--graph", required=True, help="graph JSON 路径")

    module_row = sub.add_parser(
        "module-row",
        help="模块图样板行 HTML：目标/现状/规划/影响 四状态并排可比",
        description=(
            "渲染「模块」这一行图纸：模块树 × 四个状态列（目标 / 现状 / 规划 / 影响），"
            "同一个模块在四列里落在同一行，可横向对读。"
            "三种比对模式可切：并排（默认）/ 叠加 / 差异。"
            "数据全部来自账本与图纸，四份事实源互相矛盾时直接报错、不出图。"
            "--json 输出结构化模型（module-row/1）供编排层消费。"))
    module_row.add_argument("--graph", required=True, help="图纸 graph JSON 路径")
    module_row.add_argument("--ledger", required=True, help="主账本 DECISION_LEDGER.json 路径")
    module_row.add_argument("--registry", help="registry.json 路径；省略则按账本同级目录推断")
    module_row.add_argument("--evidence", help="证据账本 EVIDENCE_LEDGER.json 路径；省略则按账本同级目录推断")
    module_row.add_argument("--out", help="输出 HTML 路径；省略则 stdout")
    module_row.add_argument("--check", action="store_true", help="渲染前校验，不合法则退出 2")
    module_row.add_argument("--json", action="store_true", help="stdout 输出结构化模型 JSON")
    module_row.add_argument("--intent-file", help="intent.json 路径；缺省消费当前目录 intent.json（未点头/失锁则阻断出图）")

    goal_snap = sub.add_parser(
        "goal-snapshot",
        help="整体目标 × 现状对照 HTML：目标来自人点头的 intent，现状来自账本",
        description=(
            "渲染「整体目标 × 现状」：目标侧读 intent.json 中人已确认的目标与机读判据，"
            "现状侧读账本派生事实，判据达成度由 goal_ledger.evaluate_criteria 实算。"
            "目标尚未登记进账本 goals.items 时如实标注，不冒充单一事实源。"
            "--json 输出结构化模型（blueprint-goal-snapshot/1）。"))
    goal_snap.add_argument("--intent-file", required=True, help="intent.json 路径")
    goal_snap.add_argument("--ledger", required=True, help="主账本 DECISION_LEDGER.json 路径")
    goal_snap.add_argument("--registry", help="registry.json 路径；省略则按账本同级推断")
    goal_snap.add_argument("--verify-json", help="护栏结果 JSON（含 checks）；省略则实时跑 verify_ledger")
    goal_snap.add_argument("--out", help="输出 HTML 路径；省略则 stdout")
    goal_snap.add_argument("--check", action="store_true", help="渲染前校验，不合法则退出 2")
    goal_snap.add_argument("--json", action="store_true", help="stdout 输出结构化模型 JSON")

    index = sub.add_parser(
        "index",
        help="图系总览 HTML：四图位导航 + 7行×4列覆盖矩阵 + 各图真实计数",
        description=(
            "把已生成的图纸串成一张入口页。每张图的计数从该图自己的模型里取，"
            "取不到写「未提供」；没有图的格子如实标缺，不造空图。"
            "--json 输出结构化模型（blueprint-index/1）。"))
    index.add_argument("--root", default=".", help="仓库根")
    index.add_argument("--ledger", help="主账本；缺省按 root 推断")
    index.add_argument("--registry", help="registry.json；缺省按 root 推断")
    index.add_argument("--evidence", help="证据账本；缺省按 root 推断")
    index.add_argument("--graph", help="图纸 graph JSON；缺省则实时 scan")
    index.add_argument("--onto", help="本体投影；缺省按 root 推断")
    index.add_argument("--intent-file", help="intent.json；缺省按 root 推断")
    index.add_argument("--out", help="输出 HTML 路径；省略则 stdout")
    index.add_argument("--check", action="store_true", help="渲染前校验，不合法则退出 2")
    index.add_argument("--json", action="store_true", help="stdout 输出结构化模型 JSON")

    ontology_map = sub.add_parser(
        "ontology-map",
        help="本体行：本体声明的语义，图纸画得出多少（ontology_probe 判定）",
        description=(
            "渲染「本体」这一行：直接消费 ontology_probe 的对账结果，"
            "展示画得出的实体/关系、画不出的语义（按限界上下文归类）与黑户词。"
            "--json 输出结构化模型（blueprint-ontology-map/1）。"))
    ontology_map.add_argument("--graph", required=True, help="图纸 graph JSON 路径")
    ontology_map.add_argument("--onto", help="本体投影 ONTOLOGY.json；省略则按仓库派生路径推断")
    ontology_map.add_argument("--root", default=".", help="仓库根（用于推断本体路径）")
    ontology_map.add_argument("--out", help="输出 HTML 路径；省略则 stdout")
    ontology_map.add_argument("--check", action="store_true", help="渲染前校验，不合法则退出 2")
    ontology_map.add_argument("--json", action="store_true", help="stdout 输出结构化模型 JSON")
    ontology_map.add_argument("--intent-file", help="intent.json 路径；缺省消费当前目录 intent.json（未点头/失锁则阻断出图）")

    data_flow = sub.add_parser(
        "data-flow",
        help="数据流行：哪个组件改了波及最广（图纸 depends 边）",
        description=(
            "渲染「数据流」这一行：从图纸 depends 边（源码 import 依赖）构造组件热点，"
            "按被依赖度排序；点卡片展开流入 / 流出 / 波及模块与能力点。"
            "目标列在 goals.items 为空时如实标未登记。"
            "--json 输出结构化模型（blueprint-data-flow/1）。"))
    data_flow.add_argument("--graph", required=True, help="图纸 graph JSON 路径")
    data_flow.add_argument("--ledger", required=True, help="主账本 DECISION_LEDGER.json 路径")
    data_flow.add_argument("--registry", help="registry.json；省略则按账本同级推断")
    data_flow.add_argument("--evidence", help="证据账本；省略则按账本同级推断")
    data_flow.add_argument("--out", help="输出 HTML 路径；省略则 stdout")
    data_flow.add_argument("--check", action="store_true", help="渲染前校验，不合法则退出 2")
    data_flow.add_argument("--json", action="store_true", help="stdout 输出结构化模型 JSON")
    data_flow.add_argument("--intent-file", help="intent.json 路径；缺省消费当前目录 intent.json（未点头/失锁则阻断出图）")

    evidence_map = sub.add_parser(
        "evidence-map",
        help="证据图：哪个绿灯名不副实（判定来自 evidence_strength 探针）",
        description=(
            "渲染「证据图」：直接消费 evidence_strength.evaluate 的 S1/S2/S3 判定，"
            "按名不副实→未启用→证据扎实排序；红灯若不在工作项/队列里如实标出，"
            "作为迭代入口，但不自动写账本。"
            "--json 输出结构化模型（blueprint-evidence-map/1）。"))
    evidence_map.add_argument("--root", default=".", help="仓库根（诊断要读源码，默认当前目录）")
    evidence_map.add_argument("--registry", help="registry.json；省略则按 root 推断")
    evidence_map.add_argument("--ledger", required=True, help="主账本 DECISION_LEDGER.json 路径")
    evidence_map.add_argument("--out", help="输出 HTML 路径；省略则 stdout")
    evidence_map.add_argument("--check", action="store_true", help="渲染前校验，不合法则退出 2")
    evidence_map.add_argument("--json", action="store_true", help="stdout 输出结构化模型 JSON")
    evidence_map.add_argument("--intent-file", help="intent.json 路径；缺省消费当前目录 intent.json（未点头/失锁则阻断出图）")
    evidence_map.add_argument("--plan", action="store_true",
                              help="stdout 输出 planner-plan/1：红灯转工作项方案（只读，不写账本）")

    confirm = sub.add_parser(
        "confirm",
        help="画图纸前的复述确认图（六段对齐 / 失锁标红）",
        description=(
            "把 intent.json 渲染成六段确认图：原话 / 我方复述 / 目标 / "
            "方法方向（四张图）/ 传导链 / 对账口径。"
            "目标、图名、受众、问题全部取自 intent 数据，缺字段显示「待填」；"
            "人未点头显示「待确认」，复述或目标被改动则用红字标出原确认失效。"
            "--json 输出三段摘要值与确认 / 失锁状态，供编排层消费。"))
    confirm.add_argument("--intent-file", required=True, help="intent.json 路径")
    confirm.add_argument("--out", help="输出 SVG 路径；省略则 stdout")
    confirm.add_argument("--json", action="store_true", help="stdout 输出结构化摘要 JSON")

    gate = sub.add_parser(
        "gate",
        help="确认门只读判定：人点头了吗 / 确认还作数吗",
        description=(
            "读 intent.json 判定确认门三态：confirmed（已点头且未失锁）/ "
            "stale（复述或目标被改动，原确认失效）/ unconfirmed（没点头）。"
            "--json 输出结构化判定。退出码：0=已确认，2=未确认或失锁（阻断），"
            "1=参数错误。"))
    gate.add_argument("--intent-file", required=True, help="intent.json 路径")
    gate.add_argument("--json", action="store_true", help="stdout 输出结构化判定 JSON")
    return parser


def _load(path: str | Path) -> dict:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"文件不存在：{p}")
    return json.loads(p.read_text(encoding="utf-8"))


def _relative(path: Path, root: Path) -> str:
    """把输入文件写成 root 相对路径——页脚不泄露机器绝对路径。"""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        return path.name


def _emit(text: str, out: str | None) -> int:
    if out:
        Path(out).write_text(text, encoding="utf-8")
        print(f"已写入 {out}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


def _do_check(graph: object) -> tuple[int, dict]:
    errors = check_graph(graph)
    result = {
        "schema": "blueprint-check/1",
        "ok": not errors,
        "nodes": len(graph.get("nodes", [])) if isinstance(graph, dict) else 0,
        "edges": len(graph.get("edges", [])) if isinstance(graph, dict) else 0,
        "errors": errors,
    }
    return (0 if not errors else 2), result


# 出图命令：画图纸之前必须有人点头。列出这些命令是为了让「哪些命令受门禁
# 管辖」只有一个事实源——新增出图命令时必须同步登记，否则门禁会漏。
GATED_COMMANDS = ("render", "map", "focus", "diff", "module-row", "goal-snapshot",
                  "evidence-map", "data-flow", "ontology-map")


def _gate(intent_file: str | None) -> int:
    """确认门：返回 0 放行，非 0 阻断。

    未指定 intent 文件时**默认消费当前目录的 intent.json**：受治理仓库里不带
    参数直接出图，同样要过门（此前缺省即放行，确认门形同虚设）。当前目录也没有
    intent.json（未走复述流程的仓库 / 临时目录）才降级为提示——不静默假装过了门。
    """
    if not intent_file:
        found = Path.cwd() / DEFAULT_INTENT
        if not found.is_file():
            print("[GATE] 未指定 intent 文件且当前目录无 intent.json："
                  "本次出图未走确认门（仅建议，非阻断）", file=sys.stderr)
            return 0
        print(f"[GATE] 未指定 intent 文件：默认消费 {found}", file=sys.stderr)
        intent_file = str(found)
    result = require_confirmation(intent_file)
    if result["blocked"]:
        print(gate_note(result), file=sys.stderr)
        return EXIT_BLOCKED
    print(gate_note(result), file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))

    try:
        # 顶层 --check --graph <path>
        if args.check and not args.cmd:
            if not args.top_graph:
                parser.error("顶层 --check 需要 --graph <path>（或用 check 子命令）")
            code, result = _do_check(_load(args.top_graph))
            sys.stdout.write(_json(result))
            return code

        if args.cmd == "scan":
            template = (load_template(args.template) if args.template
                        else template_for(Path(args.root)))
            extensions = tuple(args.ext) if args.ext else tuple(template["extensions"])
            graph = build_from_source(
                Path(args.root),
                Path(args.registry) if args.registry else None,
                extensions=extensions,
                template=template,
            )
            code, result = _do_check(graph)
            if args.check and code != 0:
                sys.stderr.write(_json(result))
                return 2
            return _emit(_json(graph), args.out)

        if args.cmd == "templates":
            summary = [{"id": t["id"], "name": t["name"], "extensions": t["extensions"],
                        "dependency_kind": t["dependency"]["kind"]}
                       for t in list_templates()]
            return _emit(_json(summary), args.out)

        if args.cmd == "render":
            gated = _gate(getattr(args, "intent_file", None))
            if gated != 0:
                return gated
            graph = _load(args.graph)
            if args.overrides:
                graph = apply_overrides(graph, Path(args.overrides))
            code, result = _do_check(graph)
            if args.check and code != 0:
                sys.stderr.write(_json(result))
                return 2
            return _emit(render_svg(graph), args.out)

        if args.cmd == "impact":
            graph = _load(args.graph)
            code, result = _do_check(graph)
            if args.check and code != 0:
                sys.stderr.write(_json(result))
                return 2
            return _emit(_json(impact_up(graph, args.node)), args.out)

        if args.cmd == "map":
            gated = _gate(getattr(args, "intent_file", None))
            if gated != 0:
                return gated
            graph = _load(args.graph)
            code, result = _do_check(graph)
            if args.check and code != 0:
                sys.stderr.write(_json(result))
                return 2
            return _emit(render_map(graph, args.focus), args.out)

        if args.cmd == "focus":
            gated = _gate(getattr(args, "intent_file", None))
            if gated != 0:
                return gated
            graph = _load(args.graph)
            code, result = _do_check(graph)
            if args.check and code != 0:
                sys.stderr.write(_json(result))
                return 2
            return _emit(render_focus(impact_up(graph, args.node), graph), args.out)

        if args.cmd == "diff":
            gated = _gate(getattr(args, "intent_file", None))
            if gated != 0:
                return gated
            before, after = _load(args.before), _load(args.after)
            if args.check:
                for g in (before, after):
                    code, result = _do_check(g)
                    if code != 0:
                        sys.stderr.write(_json(result))
                        return 2
            return _emit(render_diff(before, after), args.out)

        if args.cmd == "rows":
            root = Path(args.root)
            out_dir = root / args.out_dir
            try:
                if args.check:
                    errors = check_rows(root, out_dir)
                    payload = {"status": "ok" if not errors else "drift", "errors": errors,
                               "rules": build_rows(root)["rules"]}
                    if args.json:
                        sys.stdout.write(_json(payload))
                    elif errors:
                        for err in errors:
                            print(err, file=sys.stderr)
                    return 0 if not errors else 2
                docs = write_rows(root, out_dir)
                payload = {"status": "ok", "rules": docs["rules"],
                           "files": ["interface.json", "behavior.json"]}
                if args.json:
                    sys.stdout.write(_json(payload))
                else:
                    print("interface.json")
                    print("behavior.json")
                    print(docs["rules"]["status"] + " " + docs["rules"].get("reason", ""))
                return 0
            except ValueError as exc:
                if args.json:
                    sys.stdout.write(_json({"status": "invalid", "errors": [str(exc)]}))
                else:
                    print(str(exc), file=sys.stderr)
                return 2

        if args.cmd == "views":
            root = Path(args.root)
            registry = Path(args.registry) if args.registry else None
            out_dir = root / args.out_dir
            if args.check:
                errors = check_views(root, registry, out_dir)
                payload = {"status": "ok" if not errors else "drift",
                           "errors": errors,
                           "files": list(VIEW_FILES.values())}
                if args.json:
                    sys.stdout.write(_json(payload))
                elif errors:
                    for err in errors:
                        print(err, file=sys.stderr)
                return 0 if not errors else 2
            docs = write_views(root, registry, out_dir)
            payload = {"status": "ok",
                       "views": [{"view": name, "digest": doc["digest"],
                                  "path": str(Path(args.out_dir) / VIEW_FILES[name])}
                                 for name, doc in docs.items()]}
            if args.json:
                sys.stdout.write(_json(payload))
            else:
                for item in payload["views"]:
                    print(f"{item['path']} {item['digest'][:12]}")
            return 0

        if args.cmd == "check":
            code, result = _do_check(_load(args.graph))
            sys.stdout.write(_json(result))
            return code

        if args.cmd == "index":
            root = Path(args.root).resolve()
            gov = root / "governance"
            ledger_path = Path(args.ledger) if args.ledger else gov / "DECISION_LEDGER.json"
            registry_path = Path(args.registry) if args.registry else gov / "registry.json"
            evidence_path = Path(args.evidence) if args.evidence else root / "evidence" / "EVIDENCE_LEDGER.json"
            onto_path = Path(args.onto) if args.onto else root / "verification" / "generated" / "ONTOLOGY.json"
            intent_path = Path(args.intent_file) if args.intent_file else root / "intent.json"
            generated = root / "verification" / "generated"

            # 图纸：显式给就用；否则实时 scan（只读推导，不写盘）。
            graph = None
            if args.graph:
                graph = _load(args.graph)
            else:
                try:
                    graph = build_from_source(root, registry_path)
                except Exception as exc:
                    sys.stderr.write(f"[WARN] 图纸扫描失败，相关图计数将标未提供：{exc}\n")

            ledger = _load(ledger_path)
            registry = _load(registry_path)
            evidence = _load(evidence_path) if evidence_path.is_file() else None
            onto = _load(onto_path) if onto_path.is_file() else None
            intent = _load(intent_path) if intent_path.is_file() else None

            models: dict[str, dict] = {}
            errors: dict[str, str] = {}
            def try_build(key: str, fn):
                try:
                    models[key] = fn()
                except Exception as exc:
                    errors[key] = f"{type(exc).__name__}: {exc}"

            if graph is not None:
                try_build("module_row", lambda: build_module_row(
                    graph=graph, ledger=ledger, registry=registry,
                    evidence=evidence or {}))
                try_build("data_flow", lambda: build_data_flow(
                    graph=graph, ledger=ledger, registry=registry, evidence=evidence))
                if onto is not None:
                    try_build("ontology_map", lambda: build_ontology_map(graph=graph, onto=onto))
            if evidence is not None:
                try_build("evidence_map", lambda: build_evidence_map(
                    root=root, registry=registry, ledger=ledger))
            if intent is not None:
                checks = None
                try:
                    sys.path.insert(0, str(root))
                    sys.path.insert(0, str(gov))
                    from verify_ledger import board_resolve as _br, verify as _vf
                    checks = _vf(root, ledger, registry, _br(root), gov)
                except Exception:
                    pass
                try_build("goal_snapshot", lambda: build_goal_snapshot(
                    intent=intent, ledger=ledger, verify_checks=checks))

            # 文件存在性：相对 generated 目录的链接是否真能打开。
            files: dict[str, bool] = {}
            for bp in BLUEPRINTS:
                base = root / "docs" / "generated" if bp["file"] == "ARCHITECTURE_MAP.html" else generated
                p = base / bp["file"]
                files[bp["id"]] = p.is_file()

            sources = {}
            for label, path in (("账本", ledger_path), ("registry", registry_path),
                                ("本体", onto_path), ("意图", intent_path)):
                if path.is_file():
                    try:
                        sources[_relative(path, root)] = index_digest(path)
                    except OSError:
                        pass

            idx = build_index(models=models, files=files, errors=errors, sources=sources)
            problems = check_index(idx)
            if problems:
                sys.stderr.write("\n".join(f"[FAIL] {p}" for p in problems) + "\n")
                return 2
            html = render_blueprint_index(idx)
            if args.json:
                sys.stdout.write(render_blueprint_index_json(idx))
            if args.out:
                Path(args.out).write_text(html, encoding="utf-8")
                print(f"已写入 {args.out}", file=sys.stderr)
            elif not args.json:
                sys.stdout.write(html)
            return 0

        if args.cmd == "ontology-map":
            gated = _gate(getattr(args, "intent_file", None))
            if gated != 0:
                return gated
            root = Path(args.root).resolve()
            onto_path = (Path(args.onto) if args.onto
                         else root / "verification" / "generated" / "ONTOLOGY.json")
            sources = {}
            for label, path in (("图纸", Path(args.graph)), ("本体", onto_path)):
                if path.is_file():
                    try:
                        sources[_relative(path, root)] = onto_map_digest(path)
                    except OSError:
                        pass
            try:
                omap = build_ontology_map(graph=_load(args.graph), onto=_load(onto_path),
                                          sources=sources)
            except OntologyMapError as exc:
                sys.stderr.write("\n".join(f"[FAIL] {p}" for p in exc.problems) + "\n")
                return 2
            problems = check_ontology_map(omap)
            if problems:
                sys.stderr.write("\n".join(f"[FAIL] {p}" for p in problems) + "\n")
                return 2
            html = render_ontology_map(omap)
            if args.json:
                sys.stdout.write(render_ontology_map_json(omap))
            if args.out:
                Path(args.out).write_text(html, encoding="utf-8")
                print(f"已写入 {args.out}", file=sys.stderr)
            elif not args.json:
                sys.stdout.write(html)
            return 0

        if args.cmd == "data-flow":
            gated = _gate(getattr(args, "intent_file", None))
            if gated != 0:
                return gated
            ledger_path = Path(args.ledger)
            root = ledger_path.resolve().parent.parent
            registry_path = (Path(args.registry) if args.registry
                             else ledger_path.resolve().parent / "registry.json")
            evidence_path = (Path(args.evidence) if args.evidence
                             else root / "evidence" / "EVIDENCE_LEDGER.json")
            sources = {}
            for label, path in (("图纸", Path(args.graph)), ("账本", ledger_path),
                                ("registry", registry_path), ("证据账本", evidence_path)):
                if path.is_file():
                    try:
                        sources[_relative(path, root)] = flow_file_digest(path)
                    except OSError:
                        pass
            try:
                flow = build_data_flow(
                    graph=_load(args.graph), ledger=_load(ledger_path),
                    registry=_load(registry_path),
                    evidence=_load(evidence_path) if evidence_path.is_file() else None,
                    sources=sources)
            except DataFlowError as exc:
                sys.stderr.write("\n".join(f"[FAIL] {p}" for p in exc.problems) + "\n")
                return 2
            problems = check_data_flow(flow)
            if problems:
                sys.stderr.write("\n".join(f"[FAIL] {p}" for p in problems) + "\n")
                return 2
            html = render_data_flow(flow)
            if args.json:
                sys.stdout.write(render_data_flow_json(flow))
            if args.out:
                Path(args.out).write_text(html, encoding="utf-8")
                print(f"已写入 {args.out}", file=sys.stderr)
            elif not args.json:
                sys.stdout.write(html)
            return 0

        if args.cmd == "evidence-map":
            gated = _gate(getattr(args, "intent_file", None))
            if gated != 0:
                return gated
            root = Path(args.root).resolve()
            ledger_path = Path(args.ledger)
            registry_path = (Path(args.registry) if args.registry
                             else root / "governance" / "registry.json")
            sources = {}
            for label, path in (("账本", ledger_path), ("registry", registry_path)):
                if path.is_file():
                    try:
                        sources[_relative(path, root)] = evidence_file_digest(path)
                    except OSError:
                        pass
            try:
                evmap = build_evidence_map(
                    root=root, registry=_load(registry_path), ledger=_load(ledger_path),
                    sources=sources)
            except EvidenceMapError as exc:
                sys.stderr.write("\n".join(f"[FAIL] {p}" for p in exc.problems) + "\n")
                return 2
            problems = check_evidence_map(evmap)
            if problems:
                sys.stderr.write("\n".join(f"[FAIL] {p}" for p in problems) + "\n")
                return 2
            if args.plan:
                # 只读方案：交给 planner work-items 预演/人批准落账，图本身不写账本。
                sys.stdout.write(json.dumps(evidence_to_plan(evmap), ensure_ascii=False,
                                            indent=2) + "\n")
                return 0
            html = render_evidence_map(evmap)
            if args.json:
                sys.stdout.write(render_evidence_map_json(evmap))
            if args.out:
                Path(args.out).write_text(html, encoding="utf-8")
                print(f"已写入 {args.out}", file=sys.stderr)
            elif not args.json:
                sys.stdout.write(html)
            return 0

        if args.cmd == "goal-snapshot":
            # 这张图的目标侧读的就是 intent.json 本身，确认门必须对它的同一份
            # 意图判定：人没点头 / 摘要失锁就不许出图（契约与 module-row 一致）。
            gated = _gate(args.intent_file)
            if gated != 0:
                return gated
            ledger_path = Path(args.ledger)
            root = ledger_path.resolve().parent.parent
            registry_path = (Path(args.registry) if args.registry
                             else ledger_path.resolve().parent / "registry.json")
            verify_checks = None
            if args.verify_json:
                verify_data = _load(args.verify_json)
                verify_checks = verify_data.get("checks") if isinstance(verify_data, dict) else None
            else:
                # 实时跑护栏把 checks 喂给 invariant_all 判据（0.1s 级，纯只读）。
                try:
                    import json as _json_mod
                    sys.path.insert(0, str(root))
                    sys.path.insert(0, str(root / "governance"))
                    from verify_ledger import board_resolve, verify as _verify
                    reg = _load(registry_path) if registry_path.is_file() else None
                    board = board_resolve(root)
                    verify_checks = _verify(root, _load(ledger_path), reg, board,
                                            ledger_path.parent)
                except Exception as exc:  # 护栏跑不起来：如实不喂，判据 fail-closed
                    sys.stderr.write(f"[WARN] 护栏未取到，invariant_all 判据将 fail-closed：{exc}\n")
                    verify_checks = None
            sources = {}
            for label, path in (("意图", Path(args.intent_file)),
                                ("账本", ledger_path),
                                ("registry", registry_path)):
                if path.is_file():
                    try:
                        sources[_relative(path, root)] = goal_file_digest(path)
                    except OSError:
                        pass
            try:
                snap = build_goal_snapshot(
                    intent=_load(args.intent_file), ledger=_load(ledger_path),
                    verify_checks=verify_checks, sources=sources)
            except GoalSnapshotError as exc:
                sys.stderr.write("\n".join(f"[FAIL] {p}" for p in exc.problems) + "\n")
                return 2
            problems = check_goal_snapshot(snap)
            if problems:
                sys.stderr.write("\n".join(f"[FAIL] {p}" for p in problems) + "\n")
                return 2
            html = render_goal_snapshot(snap)
            if args.json:
                sys.stdout.write(render_goal_snapshot_json(snap))
            if args.out:
                Path(args.out).write_text(html, encoding="utf-8")
                print(f"已写入 {args.out}", file=sys.stderr)
            elif not args.json:
                sys.stdout.write(html)
            return 0

        if args.cmd == "module-row":
            gated = _gate(getattr(args, "intent_file", None))
            if gated != 0:
                return gated
            # registry / evidence 省略时按账本同级目录推断（governance/registry.json
            # 与 evidence/EVIDENCE_LEDGER.json 是本仓的既有布局）。
            ledger_path = Path(args.ledger)
            root = ledger_path.resolve().parent.parent
            registry_path = (Path(args.registry) if args.registry
                             else ledger_path.resolve().parent / "registry.json")
            evidence_path = (Path(args.evidence) if args.evidence
                             else root / "evidence" / "EVIDENCE_LEDGER.json")
            graph = _load(args.graph)
            code, result = _do_check(graph)
            if args.check and code != 0:
                sys.stderr.write(_json(result))
                return 2
            sources = {}
            for label, path in (("图纸", Path(args.graph)),
                                ("账本", ledger_path),
                                ("registry", registry_path),
                                ("证据账本", evidence_path)):
                if path.is_file():
                    try:
                        sources[_relative(path, root)] = file_digest(path)
                    except OSError:
                        pass
            try:
                model = build_module_row(
                    graph=graph,
                    ledger=_load(ledger_path),
                    registry=_load(registry_path),
                    evidence=_load(evidence_path),
                    sources=sources,
                )
            except ModuleRowError as exc:
                # 四份事实源互相矛盾 = **校验失败**（退出 2），不是参数错（退出 1）。
                # fail-closed：数据不自洽就不出图，绝不照画一张看着自洽的假图。
                sys.stderr.write("\n".join(f"[FAIL] {p}" for p in exc.problems) + "\n")
                return 2
            problems = check_module_row(model)
            if problems:
                sys.stderr.write("\n".join(f"[FAIL] {p}" for p in problems) + "\n")
                return 2
            html = render_module_row(model)
            if args.json:
                sys.stdout.write(render_module_row_json(model))
            if args.out:
                Path(args.out).write_text(html, encoding="utf-8")
                print(f"已写入 {args.out}", file=sys.stderr)
            elif not args.json:
                sys.stdout.write(html)
            return 0

        if args.cmd == "confirm":
            intent = _load(args.intent_file)
            svg = render_confirmation(intent)
            if args.json:
                if args.out:
                    Path(args.out).write_text(svg, encoding="utf-8")
                    print(f"已写入 {args.out}", file=sys.stderr)
                sys.stdout.write(_json(confirmation_summary(intent)))
                return 0
            return _emit(svg, args.out)

        if args.cmd == "gate":
            result = require_confirmation(args.intent_file)
            if args.json:
                sys.stdout.write(_json(result))
            else:
                print(gate_note(result))
            return EXIT_BLOCKED if result["blocked"] else 0

        parser.print_help()
        return 0
    except (OSError, ValueError, TypeError) as exc:
        # JSONDecodeError 是 ValueError 子类；文件不存在 OSError → 均按参数错误处理。
        print(f"参数错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
