"""规划清单生成：把一句人话变成「要改哪些、缺什么、按什么顺序」的可执行清单。

三步走
------
1. **定位**——用 :func:`planner.match.match_capabilities` 找到相关能力，
   命中理由逐条带出来（命中了哪个词、命中在哪）；
2. **查账**——逐条证据读证据账本里**已冻结**的四态结论
   （``capabilities[].evidence[].state``）：**有摘要且匹配 / 摘要不符 / 仅路径 / 缺失**。
   四态的语义定义与判定**只有一处**（``evidence.ledger``），本模块不再自己判一遍；
   旧账本缺 ``state`` 字段时也退回那一套判定，不另起炉灶。
   「摘要不符」与「仅路径」「缺失」是待办的来源；
3. **算波及**——用 ``blueprint.graph.impact_up`` 算「改了这里会连带影响谁」。

输出 schema ``planner-plan/1``
------------------------------
::

    {
      "schema": "planner-plan/1",
      "intent": "改进看板的搜索体验",
      "matched": true,
      "confidence": "high|medium|low|none",
      "targets": [                    # 要动的能力
        {"code", "name", "why", "files",
         "evidence": {"ok", "stale", "path_only", "missing"},   # 四态计数（见下）
         "evidence_state_source": "ledger|derived",  # 四态取自账本冻结值还是按同一套判定补算
         "todos": [{"kind", "target", "detail"}]}
      ],
      "suggestions": [                # 未命中时给沾边的建议
        {"kind": "相关能力|相关模块", "label", "reason"}
      ],
      "impact": {"components": [], "modules": [], "capabilities": [], "detail": {}},
      "order": [                      # 建议执行顺序
        {"step": 1, "code", "name", "because"}
      ],
      "match": {…}                    # 完整匹配结果（逐条理由，供机器核对）
    }

``targets[].evidence`` 的四个计数字段名是 ``planner-plan/1`` 的历史契约，
对应关系见 :data:`PLAN_COUNT_KEY`——**只做名字映射，不做判定**。

零第三方依赖、纯函数、不写任何文件。
"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:          # 允许从任意工作目录 import 本包
    sys.path.insert(0, str(_ROOT))

from blueprint.graph import impact_up    # noqa: E402  （只 import，不改 blueprint/）

from evidence.ledger import (            # noqa: E402  （四态的唯一定义处）
    ALL_STATES,
    STATE_BOUND_MATCH,
    STATE_BOUND_MISMATCH,
    STATE_LABEL,
    STATE_MISSING,
    STATE_PATH_ONLY,
    resolve_state,
)

from .match import match_capabilities    # noqa: E402

SCHEMA = "planner-plan/1"

# planner-plan/1 的历史计数字段名 ↔ 规范四态。
# 这是一张**名字映射表**，不是判定表：判定在 evidence.ledger.classify_state。
PLAN_COUNT_KEY = {
    STATE_BOUND_MATCH: "ok",
    STATE_BOUND_MISMATCH: "stale",
    STATE_PATH_ONLY: "path_only",
    STATE_MISSING: "missing",
}
# 「有缺口」的三个计数字段名（用于排序时的缺口计数）。
GAP_COUNT_KEYS = tuple(
    PLAN_COUNT_KEY[state]
    for state in (STATE_BOUND_MISMATCH, STATE_PATH_ONLY, STATE_MISSING)
)

# 待办四类（kind 取值固定，便于机器消费）
TODO_BIND_DIGEST = "补摘要绑定"
TODO_ADD_FILE = "补证据文件"
TODO_RETAKE = "重跑取证"
TODO_CONFIRM_OWNER = "确认归属"

TODO_KINDS = (TODO_BIND_DIGEST, TODO_ADD_FILE, TODO_RETAKE, TODO_CONFIRM_OWNER)


# --------------------------------------------------------------------------- #
# 证据四态：**只读账本，不再自己判**
# --------------------------------------------------------------------------- #
def check_evidence(cap: dict, sources: dict) -> tuple[dict, list[tuple[str, str]]]:
    """返回 (四态计数, [(状态, 路径)])。

    状态一律取自证据账本：``evidence[].state``（账本冻结值）优先；
    旧账本没有该字段时，由 :func:`evidence.ledger.resolve_state` 用**同一套**
    判定补齐——本模块不实现任何判定分支。

    ``cap["missing"]`` 里的路径按缺失态计入，但已在 ``evidence`` 里出现过的
    路径不重复计（同一事实只算一次）。
    """
    cap = cap if isinstance(cap, dict) else {}
    counts = {key: 0 for key in PLAN_COUNT_KEY.values()}
    states: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in cap.get("evidence") or []:
        state = resolve_state(item, sources)
        path = str(item.get("path", "")) if isinstance(item, dict) else ""
        counts[PLAN_COUNT_KEY[state]] += 1
        states.append((state, path))
        seen.add(path)
    for path in cap.get("missing") or []:
        key = str(path)
        if key in seen:
            continue          # 同一事实只算一次：evidence 里已按缺失态计过
        counts[PLAN_COUNT_KEY[STATE_MISSING]] += 1
        states.append((STATE_MISSING, key))
        seen.add(key)
    return counts, states


def evidence_state_source(cap: dict) -> str:
    """这条能力的四态结论来自哪里：``ledger``=账本冻结值，``derived``=按同一套判定补算。

    旧账本没有 ``state`` 字段时如实说 ``derived``——不把补算说成账本事实。
    """
    cap = cap if isinstance(cap, dict) else {}
    items = [item for item in (cap.get("evidence") or []) if isinstance(item, dict)]
    if not items:
        return "ledger" if not (cap.get("missing") or []) else "derived"
    if all(isinstance(item.get("state"), str) and item["state"] in ALL_STATES
           for item in items):
        return "ledger"
    return "derived"


# --------------------------------------------------------------------------- #
# 待办生成
# --------------------------------------------------------------------------- #
def build_todos(code: str, cap: dict, states: list[tuple[str, str]],
                components: list[str]) -> list[dict]:
    """把证据缺口翻成待办。

    规则（什么情况产生哪类待办）：

    * **摘要不符** → ``重跑取证``：文件内容变了，记录里的摘要还是旧的，
      重新取一次证让记录跟上现状；
    * **仅路径**   → ``补摘要绑定``：只记了路径没记内容摘要，
      没法证明「现在的文件」和「当初判定的文件」是同一个；
    * **缺失**     → ``补证据文件``：文件找不到了，判定无法复算；
    * **图纸里没有实现组件** 或 **证据里没有实现代码** → ``确认归属``：
      这条能力到底落在哪些文件上还没落地，先确认落点，否则改起来没有抓手。
    """
    todos: list[dict] = []
    for state, path in states:
        if state == STATE_BOUND_MISMATCH:
            todos.append({
                "kind": TODO_RETAKE,
                "target": path,
                "detail": "这个文件的内容已经变了，但记录里的摘要还是旧的——"
                          "重新取一次证，让记录跟上现状，这条判定才能复算。",
            })
        elif state == STATE_PATH_ONLY:
            todos.append({
                "kind": TODO_BIND_DIGEST,
                "target": path,
                "detail": "这条证据只记了文件路径，没有记内容摘要——"
                          "补上摘要绑定，才能证明「现在的文件」和「当初判定时的文件」是同一个。",
            })
        elif state == STATE_MISSING:
            todos.append({
                "kind": TODO_ADD_FILE,
                "target": path,
                "detail": "这个证据文件现在找不到，这条判定没法复算——"
                          "要么把文件补回来，要么确认它作废并从证据里去掉。",
            })

    cap = cap if isinstance(cap, dict) else {}
    has_impl_evidence = any(
        isinstance(item, dict) and item.get("kind") == "impl"
        for item in cap.get("evidence") or []
    )
    if not components or not has_impl_evidence:
        reason = ("图纸里找不到这条能力落在哪个实现文件上"
                  if not components else
                  "证据里没有指向实现代码的那一条")
        todos.append({
            "kind": TODO_CONFIRM_OWNER,
            "target": code,
            "detail": f"{reason}——先人工确认它归在哪些文件上，"
                      "否则真要动手时没有落点，容易改错地方。",
        })
    return todos


# --------------------------------------------------------------------------- #
# 波及范围
# --------------------------------------------------------------------------- #
def _capability_components(graph: dict, codes: list[str]) -> list[str]:
    """能力码 → 它在图纸里的实现组件（capability → component 的 contains 边）。"""
    wanted = {c for c in codes}
    out: set[str] = set()
    for edge in graph.get("edges", []) or []:
        if not isinstance(edge, dict) or edge.get("kind") != "contains":
            continue
        frm, to = str(edge.get("from") or ""), str(edge.get("to") or "")
        if not frm.startswith("capability:") or not to.startswith("component:"):
            continue
        if frm[len("capability:"):] in wanted:
            out.add(to)
    return sorted(out)


def capability_dependencies(graph: dict) -> dict[str, set[str]]:
    """能力级依赖：A 依赖 B ⇔ A 的实现文件 import 了 B 的实现文件。"""
    cap_of_component: dict[str, set[str]] = {}
    for edge in graph.get("edges", []) or []:
        if not isinstance(edge, dict) or edge.get("kind") != "contains":
            continue
        frm, to = str(edge.get("from") or ""), str(edge.get("to") or "")
        if frm.startswith("capability:") and to.startswith("component:"):
            cap_of_component.setdefault(to, set()).add(frm[len("capability:"):])

    deps: dict[str, set[str]] = {}
    for edge in graph.get("edges", []) or []:
        if not isinstance(edge, dict) or edge.get("kind") != "depends":
            continue
        for a in cap_of_component.get(str(edge.get("from") or ""), ()):
            for b in cap_of_component.get(str(edge.get("to") or ""), ()):
                if a != b:
                    deps.setdefault(a, set()).add(b)
    return deps


def _depth(code: str, deps: dict[str, set[str]], seen: frozenset[str] = frozenset()) -> int:
    """依赖链深度：这条能力压在多少层别的能力之上。带环保护。"""
    if code in seen:
        return 0
    best = 0
    for dep in deps.get(code, ()):  # noqa: B007
        best = max(best, 1 + _depth(dep, deps, seen | {code}))
    return best


def compute_impact(graph: dict, target_codes: list[str]) -> dict:
    """算「改了这些能力会连带影响谁」。

    波及来源两类，输出里分开说：
    * ``depends``——别人依赖它，改了要连带回归；
    * ``contains``——别人也用同一个实现文件，改的时候要一起对齐。
    """
    components = _capability_components(graph, target_codes)
    if not components:
        return {"components": [], "modules": [], "capabilities": [], "detail": {
            "components": [], "modules": [], "capabilities": [],
        }}

    impact = impact_up(graph, components)
    by_level = impact.get("by_level") or {}

    nodes = {n["id"]: n for n in graph.get("nodes", []) or []
             if isinstance(n, dict) and isinstance(n.get("id"), str)}

    def node_path(nid: str) -> str:
        node = nodes.get(nid, {})
        return str(node.get("path") or node.get("label") or nid)

    def node_label(nid: str) -> str:
        node = nodes.get(nid, {})
        return str(node.get("label") or nid)

    detail_components = [
        {"id": item["id"], "path": node_path(item["id"]),
         "label": item["label"], "via": item.get("via", [])}
        for item in by_level.get("component", [])
    ]
    detail_modules = [
        {"id": item["id"], "path": node_path(item["id"]),
         "label": item["label"], "via": item.get("via", [])}
        for item in by_level.get("module", [])
    ]
    detail_capabilities = [
        {"id": item["id"], "code": item["id"][len("capability:"):]
            if item["id"].startswith("capability:") else item["id"],
         "name": item["label"], "via": item.get("via", [])}
        for item in by_level.get("capability", [])
        if item["id"] not in {f"capability:{c}" for c in target_codes}
    ]

    return {
        "components": sorted({d["path"] for d in detail_components}),
        "modules": sorted({d["path"] for d in detail_modules}),
        "capabilities": sorted({d["name"] for d in detail_capabilities}),
        "detail": {
            "components": detail_components,
            "modules": detail_modules,
            "capabilities": detail_capabilities,
            "seeds": components,
        },
    }


# --------------------------------------------------------------------------- #
# 建议顺序
# --------------------------------------------------------------------------- #
def order_targets(graph: dict, targets: list[dict],
                  names: dict[str, str] | None = None) -> list[dict]:
    """给出建议执行顺序。

    规则：**先做没被依赖的**——没人依赖的能力改起来不牵动别人，先动；
    被别的能力依赖的放后面，改完要连带回归那些依赖方。
    同一批（同样「有无被依赖」）里按依赖链深度排：压着的东西少的先做。

    「有没有被依赖」看的是**全图**的依赖关系，不是只看这次要改的几个——
    一个能力即使这次只改它一个，只要仓库里还有别的东西依赖它，改动就会外溢。
    """
    if not targets:
        return []
    deps = capability_dependencies(graph)
    names = names or {}
    rdeps: dict[str, set[str]] = {}
    for a, bs in deps.items():
        for b in bs:
            rdeps.setdefault(b, set()).add(a)

    def name_of(code: str) -> str:
        return short_name(names.get(code) or code)

    def sort_key(target: dict) -> tuple:
        code = target["code"]
        return (1 if rdeps.get(code) else 0, _depth(code, deps), code)

    ordered = sorted(targets, key=sort_key)
    steps: list[dict] = []
    for index, target in enumerate(ordered, 1):
        code = target["code"]
        dependents = sorted(rdeps.get(code, set()))
        own_dependencies = sorted(deps.get(code, set()))
        parts: list[str] = []
        if dependents:
            shown = "、".join(name_of(d) for d in dependents[:3])
            if len(dependents) > 3:
                shown += f" 等 {len(dependents)} 个"
            parts.append(f"「{shown}」依赖它，改完要连带回归这几处")
        else:
            parts.append("没有别的能力依赖它，改它不会连锁影响别人，可以先动手")
        if own_dependencies:
            shown = "、".join(name_of(d) for d in own_dependencies[:3])
            if len(own_dependencies) > 3:
                shown += f" 等 {len(own_dependencies)} 个"
            parts.append(f"它自己压在「{shown}」之上")
        gap = sum(target.get("evidence", {}).get(k, 0) for k in GAP_COUNT_KEYS)
        if gap:
            parts.append(f"证据还有 {gap} 处缺口，先补上再动手")
        steps.append({
            "step": index,
            "code": code,
            "name": target["name"],
            "because": "；".join(parts),
        })
    return steps


# --------------------------------------------------------------------------- #
# 相邻建议
# --------------------------------------------------------------------------- #
def _candidate_reason(candidate: dict, threshold: float) -> str:
    """为什么这个候选只是「沾边」而不是命中。"""
    reasons = candidate.get("reasons") or []
    if reasons and all(r.get("weak") for r in reasons):
        terms = "、".join(f"「{r['term']}」" for r in reasons)
        return f"只和{terms}一个字相同，参考价值低，不能当作你要改的地方"
    if not candidate.get("reliable"):
        terms = "、".join(f"「{r['term']}」" for r in reasons)
        return (f"有 {terms} 这类词沾边，但只有 {candidate['score']} 分、"
                f"没到可靠命中的门槛，只能当参考")
    return f"得分 {candidate['score']} 分，未达命中线 {threshold}"


def _module_suggestions(graph: dict, match: dict, limit: int = 3) -> list[dict]:
    """从图纸的模块层找沾边的模块（意图词出现在模块名 / 目录名里）。"""
    terms = [t for t in match.get("terms", []) if t.get("term")]
    out: list[dict] = []
    seen: set[str] = set()
    for node in graph.get("nodes", []) or []:
        if not isinstance(node, dict) or node.get("type") != "module":
            continue
        label = str(node.get("label") or "")
        path = str(node.get("path") or "")
        for term in terms:
            needle = term["term"].lower() if term["kind"] == "latin" else term["term"]
            haystack = path.lower() if term["kind"] == "latin" else path
            if not needle or needle not in haystack:
                continue
            if path in seen:
                break
            seen.add(path)
            out.append({
                "kind": "相关模块",
                "label": path or label,
                "reason": f"意图里的「{term['term']}」出现在这个模块的目录名里",
            })
            break
        if len(out) >= limit:
            break
    return out


# --------------------------------------------------------------------------- #
# 主入口
# --------------------------------------------------------------------------- #
def capability_names(graph: dict, evidence: dict) -> dict[str, str]:
    """能力码 → 中文名（证据账本口径优先，图纸节点标签兜底）。"""
    names: dict[str, str] = {}
    for node in graph.get("nodes", []) or []:
        if not isinstance(node, dict) or node.get("type") != "capability":
            continue
        meta = node.get("meta") or {}
        code = str(meta.get("code") or str(node.get("id", ""))[len("capability:"):])
        label = str(node.get("label") or "")
        if code and label:
            names[code] = label
    ev_caps = evidence.get("capabilities") if isinstance(evidence.get("capabilities"), dict) else {}
    for code, cap in ev_caps.items():
        if isinstance(cap, dict) and cap.get("name"):
            names[str(code)] = str(cap["name"])
    return names


def build_plan(intent: str, graph: dict, evidence: dict) -> dict:
    """把一句意图变成可执行的规划清单。"""
    graph = graph if isinstance(graph, dict) else {}
    evidence = evidence if isinstance(evidence, dict) else {}

    match = match_capabilities(intent, graph, evidence)
    sources = evidence.get("sources") if isinstance(evidence.get("sources"), dict) else {}
    ev_caps = evidence.get("capabilities") if isinstance(evidence.get("capabilities"), dict) else {}

    targets: list[dict] = []
    for candidate in match.get("candidates", []):
        if not candidate.get("hit"):
            continue
        code = candidate["code"]
        cap = ev_caps.get(code) if isinstance(ev_caps.get(code), dict) else {}
        counts, states = check_evidence(cap, sources)
        components = _capability_components(graph, [code])
        targets.append({
            "code": code,
            "name": candidate["name"],
            "why": candidate.get("why", ""),
            "files": candidate.get("paths", []),
            "evidence": counts,
            "evidence_state_source": evidence_state_source(cap),
            "todos": build_todos(code, cap, states, components),
        })

    suggestions: list[dict] = []
    if not targets:
        for candidate in match.get("candidates", [])[:5]:
            suggestions.append({
                "kind": "相关能力",
                "label": candidate["name"],
                "reason": _candidate_reason(candidate, match.get("threshold", 0)),
            })
        suggestions.extend(_module_suggestions(graph, match))

    impact = compute_impact(graph, [t["code"] for t in targets])

    return {
        "schema": SCHEMA,
        "intent": str(intent or ""),
        "matched": bool(targets),
        "confidence": match.get("confidence", "none"),
        "targets": targets,
        "suggestions": suggestions,
        "impact": impact,
        "order": order_targets(graph, targets, capability_names(graph, evidence)),
        "match": match,
    }


# --------------------------------------------------------------------------- #
# 人话输出
# --------------------------------------------------------------------------- #
GLOSSARY = [
    ("能力点", "仓库里一块已经存在、有名字、有验收标准的功能。"),
    ("证据", "证明这块功能真的存在、并且没变坏的文件（代码、测试、测试记录）。"),
    ("波及", "改了这里，还有哪些地方会被连带影响。"),
    ("命中", "你这句话和仓库里某个能力点确实对得上，而且能说清为什么对得上。"),
]


def short_name(name: str) -> str:
    """人话输出里的短名：能力中文名常带版本与补充说明，先取主名。

    「看板体验契约（v2.8.0）：语义结构 + …」→「看板体验契约」。
    机器可读输出（``targets[].name``）仍保留全名，不丢信息。
    """
    text = str(name or "").strip()
    for sep in ("（", "(", "：", ":"):
        index = text.find(sep)
        if index > 0:
            text = text[:index]
    return text.strip() or str(name or "").strip()


def render_explain(plan: dict) -> str:
    """把规划清单讲给不懂技术的人听。

    每条建议都带「为什么」和「最坏后果」；术语当场解释。
    """
    plan = plan if isinstance(plan, dict) else {}
    intent = plan.get("intent", "")
    targets = plan.get("targets") or []
    impact = plan.get("impact") or {}
    lines: list[str] = []

    lines.append(f"我理解你要做的是：{intent}")
    lines.append("")

    if not targets:
        lines.append("没找到直接相关的现有能力。")
        lines.append("意思是：这件事在当前仓库里还没有对应的能力点，属于要做的新功能，"
                     "不是「改现成的地方」。")
        suggestions = plan.get("suggestions") or []
        if suggestions:
            lines.append("")
            lines.append("相邻建议（仅供参考，不能当作你要改的地方）：")
            for item in suggestions:
                lines.append(f"  - {item.get('label')}：{item.get('reason')}")
                lines.append("    最坏后果：把沾边的地方当成目标去改——"
                             "改完看着像解决了需求，其实动的是别的东西，"
                             "真正要做的事一个字没碰。")
        else:
            lines.append("")
            lines.append("相邻建议：连沾边的模块都没找到，"
                         "说明这是全新的方向，需要先立项再动手。")
        lines.append("")
        lines.append("下一步建议：先把这件事写进 registry（能力清单），"
                     "再决定落在哪些文件上。")
        lines.append("")
        lines.extend(_glossary_lines())
        return "\n".join(lines) + "\n"

    lines.append(f"要动的地方（{len(targets)} 个）：")
    for index, target in enumerate(targets, 1):
        counts = target.get("evidence") or {}
        lines.append(f"  {index}. {short_name(target.get('name'))}（{target.get('code')}）")
        lines.append(f"     为什么：{target.get('why')}")
        lines.append(f"     实现文件：{'、'.join(target.get('files') or []) or '（图纸里没找到）'}")
        lines.append("     最坏后果：改错地方——"
                     "这次改动落到别的能力上，问题看着解决了，"
                     "但真正该改的地方没动，下次还会犯。")
        lines.append(f"     证据现状：{STATE_LABEL[STATE_BOUND_MATCH]} "
                     f"{counts.get(PLAN_COUNT_KEY[STATE_BOUND_MATCH], 0)} / "
                     f"{STATE_LABEL[STATE_BOUND_MISMATCH]} "
                     f"{counts.get(PLAN_COUNT_KEY[STATE_BOUND_MISMATCH], 0)} / "
                     f"{STATE_LABEL[STATE_PATH_ONLY]} "
                     f"{counts.get(PLAN_COUNT_KEY[STATE_PATH_ONLY], 0)} / "
                     f"{STATE_LABEL[STATE_MISSING]} "
                     f"{counts.get(PLAN_COUNT_KEY[STATE_MISSING], 0)}")
    lines.append("")

    todos = [(target, todo) for target in targets for todo in target.get("todos") or []]
    lines.append("还缺什么：")
    if not todos:
        lines.append("  - 没有缺口，证据齐全，可以直接动手。")
    for target, todo in todos:
        lines.append(f"  - [{todo.get('kind')}] {todo.get('target')}"
                     f"（{short_name(target.get('name'))}）")
        lines.append(f"      缺什么：{todo.get('detail')}")
        lines.append("      为什么需要：证据链断了的话，这次改动做完也没法证明它做对了；"
                     "补上以后，任何人都能重新算一遍得出同样结论。")
    lines.append("")

    lines.append("改这里会波及：")
    components = impact.get("components") or []
    modules = impact.get("modules") or []
    detail = impact.get("detail") or {}
    dependent_caps = [c for c in detail.get("capabilities", []) if "depends" in c.get("via", [])]
    shared_caps = [c for c in detail.get("capabilities", []) if "depends" not in c.get("via", [])]
    if not (components or modules or dependent_caps or shared_caps):
        lines.append("  - 没有连带影响，改动范围就局限在上面那几个文件里。")
    if components:
        lines.append(f"  - 文件（{len(components)} 个）：{'、'.join(components)}")
        lines.append("    为什么：这些文件要么依赖上面的实现文件，要么和它共用同一套逻辑，"
                     "改了要一起回归。")
        lines.append("    最坏后果：只改了主文件、忘了连带的那几个，"
                     "表面上功能好了，实际留下了不一致。")
    if modules:
        lines.append(f"  - 模块：{'、'.join(modules)}")
    if dependent_caps:
        names = "、".join(short_name(c.get("name")) for c in dependent_caps)
        lines.append(f"  - 依赖它的能力：{names}")
        lines.append("    为什么：它们直接依赖上面改的实现，不一起回归就会坏。")
        lines.append("    最坏后果：别人依赖它的地方悄悄坏掉，"
                     "而且往往是在别的功能上暴露，排查成本很高。")
    if shared_caps:
        names = "、".join(short_name(c.get("name")) for c in shared_caps)
        lines.append(f"  - 也用同一个文件的能力：{names}")
        lines.append("    为什么：它们共用改动的那个实现文件，行为要一起对齐。")
    lines.append("")

    lines.append("建议顺序：")
    for step in plan.get("order") or []:
        lines.append(f"  第 {step.get('step')} 步：{short_name(step.get('name'))}"
                     f"（{step.get('code')}）")
        lines.append(f"      因为：{step.get('because')}")
    lines.append("")

    lines.extend(_glossary_lines())
    return "\n".join(lines) + "\n"


def _glossary_lines() -> list[str]:
    lines = ["术语解释："]
    for term, meaning in GLOSSARY:
        lines.append(f"  - {term}：{meaning}")
    return lines
