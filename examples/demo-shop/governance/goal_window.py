#!/usr/bin/env python3
"""目标对齐窗口的数据投影：多源只读汇总，不新增事实源。

为什么需要它
------------
用户要回顾的是「当初为什么做这个项目、目标后来怎么调整」。这些信息今天散在
``intent.json``、设计基线文档、``DECISION_LEDGER.json`` 的 goals/entries、
``CHANGELOG.md`` 里；任何单一文件都回答不了完整问题。

本模块把上述权威源投影成一份确定性 JSON 数据段（``GOAL_WINDOW``），由
``board_contract.normalize_board`` 注入看板。纪律：

* 只读权威源，不写账本、不改文档；
* 不含生成时刻，重复执行逐字节一致；
* 每个来源带路径与 sha256，界面可追溯；
* 派生判断（方向锁/描述/判据是否与 intent 对齐）只比较已有事实，不造新结论；
* 缺文件时如实标记 ``exists=false``，不静默补内容。

输出 schema: goal-window/1。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

SCHEMA = "goal-window/1"
INTENT_REL = "intent.json"
BASELINE_REL = "feedback/DESIGN-FIRST-PRINCIPLES-2026-11-27.md"
CHANGELOG_REL = "CHANGELOG.md"
LEDGER_REL = "governance/DECISION_LEDGER.json"

# 这组决策是目标编排/意图复述/体验目标的历史锚点；其余目标相关决策按关键词纳入。
# 显式 id 不是新事实源，只是「哪些既有决策属于目标线」的筛选口径。
GOAL_DECISION_IDS = frozenset({"D-002", "D-007", "D-010", "D-011", "D-014"})
KEYWORDS = (
    "目标", "目標", "意图", "意圖", "intent", "对齐", "對齊",
    "goal", "看板", "工作台", "blueprint", "图系", "圖系",
)

GOAL_WINDOW_RE = re.compile(
    r"const GOAL_WINDOW = \{.*?\};\nlet GOAL_DATA = GOAL_WINDOW;", re.S)
GOAL_PLACEHOLDER = "const GOAL_WINDOW = /*GOAL*/;\nlet GOAL_DATA = GOAL_WINDOW;"
_VERSION_RE = re.compile(r"^## \[([^\]]+)\]\s*-\s*(\d{4}-\d{2}-\d{2})\s*$")


def _semver_key(version: str):
    """版本号语义序 key：2.9.0 < 2.10.0 < 2.13.0，且 2.10.0-rc.1 < 2.10.0。

    SemVer 纪律：带预发布段（-rc / -beta 等）的版本排在同名正式版之前；
    核心号按数字逐段比较；非数字段降级为字符串比较，任意版本号都可排序、不抛错。
    这是排序规则修正，不引入新事实：输入仍是 CHANGELOG 已有版本号。
    """
    raw = str(version or "").strip()
    core = re.split(r"[-+]", raw, maxsplit=1)[0]
    pre = re.search(r"-([0-9A-Za-z][0-9A-Za-z.\-]*)", raw)
    nums = tuple(int(p) if p.isdigit() else 0 for p in re.split(r"\.", core)[:3])
    nums = nums + (0,) * (3 - len(nums))
    pre_key = tuple((0, int(x), "") if x.isdigit() else (1, 0, x)
                    for x in re.split(r"[.\-]", pre.group(1)) if x) if pre else ()
    # 第二维：正式版=1、预发布=0，保证 rc 排在同名正式版之前。
    return (nums, 0 if pre else 1, pre_key)


def _seq_num(value) -> int:
    """审计 seq 容错：非数字/缺省归零，不因脏数据让整段投影抛 ValueError。"""
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0

# v2.33.0：审计事件按动作类型下钻到既有卡片；这只是导航映射，不是新事实。
_EVENT_ANCHORS = {
    "create": "gw-origin",
    "propose": "gw-decisions",
    "approve-change": "gw-decisions",
    "advance": "gw-goal",
    "achieve": "gw-goal",
}

# v2.35.0：系统实有图的稳定显示名。这些只是「给文件名配一个可读标签」的
# 展示口径，不是事实源；事实是 docs/generated/ 里真实存在的 .html 文件。
# 不嵌图内容 sha256：图在 S8 生成、看板 GOAL_WINDOW 在 S5 注入，嵌内容摘要会
# 造成「摘要→重嵌→账本再变→生成器再跑」永不收敛的漂移（与既有纪律一致）。
_VIEWS_DIR = "docs/generated"
_VIEW_LABELS = {
    "ARCHITECTURE_MAP": "架构地图",
    "BLUEPRINT_INDEX": "图系总览",
    "CLI_GUIDE": "CLI 上手指南",
    "DATA_FLOW": "数据流",
    "EVIDENCE_MAP": "证据图",
    "GOAL_SNAPSHOT": "目标快照",
    "MODULE_ROW": "模块图",
    "ONTOLOGY_MAP": "本体图",
}


def dumps_for_script(data: dict) -> str:
    """JSON 内联到 <script> 的安全写法：避免文本里的 `</script>` 截断脚本。"""
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return raw.replace("</", "<\\/")


def _sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source(label: str, path: Path, root: Path) -> dict:
    try:
        rel = path.relative_to(root).as_posix()
    except ValueError:
        rel = path.as_posix()
    return {"label": label, "path": rel, "exists": path.is_file(),
            "sha256": _sha256(path)}


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _clip(text: str, limit: int = 280) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    return s if len(s) <= limit else s[:limit] + "…"


def _baseline_date_from_name(path: Path) -> str:
    m = re.search(r"(\d{4}-\d{2}-\d{2})", path.name)
    return m.group(1) if m else ""


def baseline_projection(path: Path) -> dict:
    """设计基线只投影标题、日期与各节首句；完整正文仍留在原文件。"""
    out: dict = {"title": "", "date": "", "sections": []}
    if not path.is_file():
        return out
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    for line in lines:
        if line.startswith("# "):
            out["title"] = line[2:].strip()
            break
    m = re.search(r"(?:產出時間|产出时间)[：:]\s*(\d{4}-\d{2}-\d{2})", text)
    out["date"] = m.group(1) if m else _baseline_date_from_name(path)
    for i, line in enumerate(lines):
        if not line.startswith("## "):
            continue
        heading = line[3:].strip()
        summary = ""
        for nxt in lines[i + 1:]:
            if nxt.startswith("#"):
                break
            s = nxt.strip()
            if not s or s.startswith((">", "|", "---")):
                continue
            s = re.sub(r"^[-*]\s+", "", s)
            s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
            s = re.sub(r"`([^`]+)`", r"\1", s)
            if len(s) >= 12:
                summary = _clip(s)
                break
        out["sections"].append({"heading": heading, "summary": summary})
    return out


def _is_goal_related(text: str) -> bool:
    low = str(text or "").lower()
    return any(k.lower() in low for k in KEYWORDS)


def decisions_projection(ledger: dict) -> list[dict]:
    entries = ledger.get("entries") or []
    by_id = {e.get("id"): e for e in entries if isinstance(e, dict)}
    picked: dict[str, dict] = {}
    for e in entries:
        if not isinstance(e, dict):
            continue
        eid = e.get("id")
        if not eid:
            continue
        blob = json.dumps(e, ensure_ascii=False)
        if eid in GOAL_DECISION_IDS or _is_goal_related(blob):
            picked[eid] = e
    # supersedes 指向的决策也属于同一条目标演进链，即使自身不含关键词。
    for e in list(picked.values()):
        sup = e.get("supersedes")
        ids = sup if isinstance(sup, list) else ([sup] if sup else [])
        for sid in ids:
            if sid in by_id:
                picked[sid] = by_id[sid]

    def sort_key(e: dict):
        return (str(e.get("date") or ""), str(e.get("id") or ""))

    out = []
    for e in sorted(picked.values(), key=sort_key):
        out.append({
            "id": e.get("id"), "date": e.get("date"), "title": e.get("title"),
            "category": e.get("category"), "scope": e.get("scope"),
            "status": e.get("status"), "supersedes": e.get("supersedes"),
            "decision": e.get("decision"), "rationale": e.get("rationale"),
            "impact": e.get("impact"), "evidence": e.get("evidence"),
            "confidence": e.get("confidence"),
        })
    return out


def versions_projection(path: Path) -> list[dict]:
    """CHANGELOG 只投影版本号/日期/首句，并标注是否与目标线相关。"""
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    marks = [(i, m.group(1), m.group(2))
             for i, line in enumerate(lines)
             for m in [_VERSION_RE.match(line)] if m]
    out = []
    for n, (start, version, date) in enumerate(marks):
        end = marks[n + 1][0] if n + 1 < len(marks) else len(lines)
        block = lines[start + 1:end]
        summary = ""
        for line in block:
            s = line.strip()
            if not s:
                continue
            s = re.sub(r"^[-*]\s+", "", s)
            s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
            s = re.sub(r"`([^`]+)`", r"\1", s)
            if len(s) >= 12:
                summary = _clip(s, 220)
                break
        blob = "\n".join(block)
        out.append({"version": version, "date": date, "summary": summary,
                    "relevant": _is_goal_related(blob)})
    return out


def views_projection(root: Path) -> list[dict]:
    """系统实有视图：扫描 docs/generated/*.html 的实有文件清单（只读）。

    纪律：
    * 事实是文件的真实存在与路径，显示名是可复算的固定映射（_VIEW_LABELS）；
    * 不读图内容、不嵌 sha256——图在 S8 才生成，看板 GOAL_WINDOW 在 S5 注入，
      嵌内容摘要会引入「摘要→重嵌→生成器再跑」的永不收敛漂移；
    * 文件名排序确定，重复执行逐字节一致；缺目录时如实返回空列表，不造数据。
    """
    folder = Path(root) / _VIEWS_DIR
    if not folder.is_dir():
        return []
    out = []
    for path in sorted(folder.glob("*.html"), key=lambda p: p.name):
        stem = path.stem
        out.append({
            "id": stem,
            "label": _VIEW_LABELS.get(stem, stem.replace("_", " ").title()),
            "path": (_VIEWS_DIR + "/" + path.name),
            "exists": path.is_file(),
        })
    return out


def timeline_projection(goals: list, versions: list, decisions: list | None = None) -> dict:
    """把目标审计事件按时间戳就近贴到 CHANGELOG 版本轴（只读派生）。

    纪律：
    * 事件来自 goals[].audit（账本事实），版本来自 CHANGELOG（已有投影）；
    * 「就近贴轴」只是按 ``event.at`` 日期落段，不推断因果、不改账本；
    * 配图节点也只引用已有的 intent / 目标 / 判据 id，不生成新结论。
    """
    axis = sorted(
        ({"version": v.get("version") or "", "date": v.get("date") or "",
          "summary": v.get("summary") or "", "relevant": bool(v.get("relevant"))}
         for v in versions if isinstance(v, dict)),
        key=lambda v: (v["date"], _semver_key(v["version"])),
    )
    events: list[dict] = []
    for g in goals:
        if not isinstance(g, dict):
            continue
        gid = g.get("goal_id") or ""
        for a in g.get("audit") or []:
            if not isinstance(a, dict):
                continue
            at = str(a.get("at") or "")
            day = at[:10]
            hit = ""
            for v in axis:
                if v["date"] and v["date"] <= day:
                    hit = v["version"]
                else:
                    break
            action = str(a.get("action") or "")
            events.append({
                "goal_id": gid, "seq": a.get("seq"), "at": at,
                "action": action, "actor": a.get("actor") or "",
                "detail": _clip(a.get("detail", "")),
                "version": hit,
                "anchor": _EVENT_ANCHORS.get(action, "gw-goal"),
            })
    events.sort(key=lambda e: (e["at"], _seq_num(e["seq"])))
    decs = [{"id": d.get("id"), "date": d.get("date"),
             "title": d.get("title") or ""}
            for d in (decisions or []) if isinstance(d, dict)]
    return {
        "axis": axis,
        "events": events,
        "decisions": decs,
        "policy": "事件按时间戳就近贴轴；时间相邻不等于因果断言。",
    }


def alignment_checks(intent: dict, goals: dict) -> list[dict]:
    """比较已有事实，输出「意图 ↔ 目标」的对齐状态；不写账本。"""
    items = goals.get("items") or []
    goal = items[0] if items and isinstance(items[0], dict) else {}
    intent_goal = intent.get("goal") if isinstance(intent.get("goal"), dict) else {}
    conf = intent.get("confirmation") if isinstance(intent.get("confirmation"), dict) else {}
    checks = [
        {"id": "description", "label": "目标描述与 intent 原文一致",
         "ok": bool(goal) and goal.get("description") == intent_goal.get("description")},
        {"id": "criteria", "label": "判据与 intent 原文一致",
         "ok": bool(goal) and goal.get("success_criteria") == intent_goal.get("success_criteria")},
        {"id": "direction_lock", "label": "方向锁绑定 intent.goal_sha256",
         "ok": bool(goal) and bool(conf.get("goal_sha256")) and
              goal.get("direction_lock") == conf.get("goal_sha256")},
        {"id": "confirmation", "label": "原始意图已经人确认",
         "ok": bool(conf.get("approved_by")) and bool(conf.get("at"))},
    ]
    return checks


def build_goal_window(target_root: Path, ledger: dict) -> dict:
    """从目标项目根目录与账本派生目标对齐窗口数据（纯函数、无写盘）。"""
    root = Path(target_root).resolve()
    intent_path = root / INTENT_REL
    baseline_path = root / BASELINE_REL
    if not baseline_path.is_file():
        cands = sorted((root / "feedback").glob("DESIGN-FIRST-PRINCIPLES-*.md")) \
            if (root / "feedback").is_dir() else []
        baseline_path = cands[0] if cands else baseline_path
    changelog_path = root / CHANGELOG_REL
    ledger_path = root / LEDGER_REL

    intent = _read_json(intent_path)
    goals = ledger.get("goals") if isinstance(ledger.get("goals"), dict) else {}
    intent_payload = {
        "schema": intent.get("schema"),
        "raw_intent": intent.get("raw_intent", ""),
        "restatement": intent.get("restatement", ""),
        "goal": intent.get("goal") or {},
        "blueprints": intent.get("blueprints") or [],
        "confirmation": intent.get("confirmation") or {},
    }
    versions = versions_projection(changelog_path)
    goal_items = goals.get("items") or []
    decisions = decisions_projection(ledger)
    return {
        "schema": SCHEMA,
        "sources": [
            _source("原始意图", intent_path, root),
            _source("设计基线", baseline_path, root),
            _source("决策与账本", ledger_path, root),
            _source("版本轨迹", changelog_path, root),
        ],
        "alignment": alignment_checks(intent, goals),
        "intent": intent_payload,
        "baseline": baseline_projection(baseline_path),
        "goals": goal_items,
        "decisions": decisions,
        "versions": versions,
        "views": views_projection(root),
        "timeline": timeline_projection(goal_items, versions, decisions),
        "ledger_last_updated": ledger.get("last_updated", ""),
        "method_version": (ledger.get("governance_meta") or {}).get("method_version", ""),
    }


def inject(html: str, data: dict) -> str:
    """把 GOAL_WINDOW 数据段注入看板骨架；缺标记时 fail-closed。"""
    if not GOAL_WINDOW_RE.search(html):
        raise ValueError("看板模板缺少 GOAL_WINDOW 注入标记")
    payload = "const GOAL_WINDOW = " + dumps_for_script(data) + ";\nlet GOAL_DATA = GOAL_WINDOW;"
    return GOAL_WINDOW_RE.sub(lambda _m: payload, html, count=1)
