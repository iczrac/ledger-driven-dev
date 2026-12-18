#!/usr/bin/env python3
"""账本控制入口（只读）：把一句人话意图投影成「下一步用哪个技能、谁批准、写到哪」。

第一性原理
----------
真正卡住人的往往是一问：
**我现在到底该用哪个技能、这件事要不要人批、写入只能走哪里**。这三个答案散在
技能封面与网关文档里，没有一份机器可读、只读、可复算的投影。

本入口只做投影，不做判断、更不执行：

  1. **只读**：不写任何文件、不调用任何写工具、不建自动化、不代签；
  2. **来源固定**：只读仓库内既有权威档（账本 / registry），缺档标 `missing`，不猜；
  3. **技能不凭造**：`next_skills` 只能指向权威源里真实存在的技能目录，
     命中但不存在的一律剔除并写进 `stop_conditions`；
  4. **未知即停**：意图未命中固定关键词表时明说 `unknown`，`next_skills` 为空。

写入口固定为 `scripts/agent_gateway.py`；本入口**不**提供 run / apply 一类动作。

用法
----
    python3 scripts/ledger_control.py plan --target <repo> --intent '<人话>' [--json]
    python3 scripts/ledger_control.py status --target <repo> [--json]

输出 schema: ledger-control/1。
退出码：0 投影完成且权威档齐备；1 有权威档缺失（输出仍完整，缺档标 missing）；
2 用法错误（未知子命令 / 缺 --intent / target 不是目录）。
"""
from __future__ import annotations

import sys as _sys  # ldd-pycheck：入口版本检查（tests/adoption 逐脚本核对）
if _sys.version_info < (3, 10):
    import os as _os
    _found = {}
    for _d in _os.environ.get("PATH", "").split(_os.pathsep):
        try:
            _names = _os.listdir(_d)
        except OSError:
            continue
        for _f in _names:
            _v = _f[8:]
            if (_f.startswith("python3.") and _v.isdigit() and int(_v) >= 10
                    and _os.access(_os.path.join(_d, _f), _os.X_OK)):
                _found.setdefault(int(_v), _os.path.join(_d, _f))
    _alts = [_found[_k] for _k in sorted(_found, reverse=True)]
    _sys.stderr.write(
        "[python] FAIL: 需要 Python ≥ 3.10，当前 %d.%d（%s）。%s用环境变量指定解释器："
        "PYTHON=<解释器路径>，并用它运行本脚本（例如 $PYTHON %s ...）。\n"
        % (_sys.version_info[0], _sys.version_info[1], _sys.executable,
           ("本机找得到：" + "、".join(_alts) + "。") if _alts else "", __file__))
    raise SystemExit(2)

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "templates"))
from registry_codec import confirmed_notes, note_scopes  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _cmdline import method_cmd  # noqa: E402

SCHEMA = "ledger-control/1"
ROOT = Path(__file__).resolve().parents[1]
WRITE_ENTRY = "scripts/agent_gateway.py"
LEDGER_REL = "governance/DECISION_LEDGER.json"
REGISTRY_REL = "governance/registry.json"
NOTE = ("规则投影，不代人判断：本入口只读，不执行任何写工具、不代签、"
        "不建自动化；写入一律经 scripts/agent_gateway.py。")

# 固定关键词表：顺序即匹配顺序，命中即并入（不猜、不排序、不去重语义）。
# phase 取值域：observe / decide / guard / act / verify / record。
INTENT_RULES: tuple[dict, ...] = (
    {
        "id": "verify",
        "keywords": ("校验", "校驗", "检查", "檢查", "验证", "驗證", "门禁", "門禁",
                     "不变量", "不變量", "假绿灯", "verify", "check", "audit",
                     "guard", "quality gate"),
        "skills": ("ledger-guard", "ledger-verify"),
        "phase": "verify",
    },
    {
        "id": "bootstrap",
        "keywords": ("初始化", "初始化的", "新建", "新项目", "从零", "立项", "白纸",
                     "bootstrap", "scaffold", "init project", "greenfield"),
        "skills": ("project-bootstrap",),
        "phase": "act",
    },
    {
        "id": "discover",
        "keywords": ("存量", "接手", "历史项目", "已有项目", "接入", "盘点", "考古",
                     "brownfield", "adopt", "discover", "legacy"),
        "skills": ("project-discover",),
        "phase": "observe",
    },
    {
        "id": "lifecycle",
        "keywords": ("冻结", "凍結", "解冻", "解凍", "归档", "歸檔", "退役", "下线",
                     "移交", "发布窗口", "freeze", "unfreeze", "archive", "retire",
                     "restore"),
        "skills": ("lifecycle",),
        "phase": "guard",
    },
    {
        "id": "decide",
        "keywords": ("下一轮", "下一輪", "决策", "決策", "裁决", "立项决策",
                     "next_queue", "decide"),
        "skills": ("ledger-decide",),
        "phase": "decide",
    },
    {
        "id": "execution",
        "keywords": ("写码", "寫碼", "写代码", "修 bug", "修bug", "实现", "实现这个",
                     "补单测", "补测试", "开发", "按任务卡", "implement", "code",
                     "fix", "write test"),
        "skills": ("execution",),
        "phase": "act",
    },
    {
        "id": "upgrade",
        "keywords": ("升级", "升級", "治理骨架", "方法论升级", "工具副本", "upgrade"),
        "skills": ("ledger-upgrade",),
        "phase": "act",
    },
    {
        "id": "lesson",
        "keywords": ("经验", "經驗", "复盘", "踩坑", "沉淀", "lesson", "retrospective"),
        "skills": ("ledger-lesson",),
        "phase": "record",
    },
    {
        "id": "scan",
        "keywords": ("扫描", "掃描", "scan"),
        "skills": ("ledger-scan",),
        "phase": "observe",
    },
)

# 需要人批准的动作词（archive / unfreeze / retire / ledger-decide 等）。
APPROVAL_KEYWORDS: tuple[str, ...] = (
    "归档", "歸檔", "解冻", "解凍", "退役", "下线", "决策", "決策",
    "archive", "unfreeze", "retire", "decide",
)
# 命中即需人批准的规则（决策类动作本身就要人拍板）。
APPROVAL_RULES: frozenset[str] = frozenset({"decide"})
APPROVAL_WHO = "人（--approved-by；批准人不得等于执行 Agent）"
PHASES = ("observe", "decide", "guard", "act", "verify", "record")


def _sha16(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    except OSError:
        return None


def _read_json(path: Path) -> tuple[str, dict | None]:
    """返回 (status, data)。status ∈ present / missing / unreadable；绝不猜测内容。"""
    if not path.is_file():
        return "missing", None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "unreadable", None
    if not isinstance(data, dict):
        return "unreadable", None
    return "present", data


def _evidence(target: Path) -> list[dict]:
    """权威档取证：source_ref + sha16；缺档标 missing，摘要留空而不是编造。"""
    rows: list[dict] = []
    for rel in (LEDGER_REL, REGISTRY_REL):
        path = target / rel
        status = "present" if path.is_file() else "missing"
        rows.append({
            "source_ref": rel,
            "status": status,
            "sha16": _sha16(path) if status == "present" else None,
        })
    return rows


def _available_skills(target: Path) -> tuple[list[str], str]:
    """可指向的技能集合：方法仓权威源 + 目标项目已安装副本（只读枚举）。"""
    found: set[str] = set()
    sources: list[str] = []
    for base, label in ((ROOT / "skills", "skills/"),
                        (target / ".workbuddy" / "skills", ".workbuddy/skills/")):
        if not base.is_dir():
            continue
        sources.append(label)
        for child in sorted(base.iterdir()):
            if child.is_dir() and (child / "SKILL.md").is_file():
                found.add(child.name)
    return sorted(found), "+".join(sources) if sources else "none"


def _field(data: dict | None, key: str) -> dict:
    """账本字段三态：present 带值；missing 表示字段不存在或为 null（不猜默认值）。"""
    if not isinstance(data, dict) or data.get(key) is None:
        return {"status": "missing", "value": None}
    return {"status": "present", "value": data.get(key)}


def _match(intent: str) -> list[dict]:
    low = intent.lower()
    hits: list[dict] = []
    for rule in INTENT_RULES:
        matched = [k for k in rule["keywords"] if k.lower() in low]
        if matched:
            hits.append({"id": rule["id"], "keywords": matched,
                         "skills": list(rule["skills"]), "phase": rule["phase"]})
    return hits


def _approvers(ledger: dict | None) -> list[str]:
    """账本里出现过的人工批准人（只读枚举；没有就空列表，不编造）。"""
    if not isinstance(ledger, dict):
        return []
    access = ledger.get("access")
    if not isinstance(access, dict):
        return []
    seen: set[str] = set()
    for agent in access.get("agents") or []:
        if isinstance(agent, dict) and agent.get("approved_by"):
            seen.add(str(agent["approved_by"]))
    for row in access.get("audit") or []:
        if isinstance(row, dict) and str(row.get("agent", "")).startswith("human:"):
            seen.add(str(row["agent"])[len("human:"):])
    return sorted(seen)


def _named_scopes(intent: str, known: set[str]) -> set[str]:
    """intent 里字面出现的完整 scope id（前后不得再接编码字符）。"""
    return {s for s in known if re.search(
        rf"(?<![A-Za-z0-9.\-]){re.escape(s)}(?![A-Za-z0-9\-]|\.[A-Za-z0-9])", intent)}


def plan(target: Path, intent: str, scopes: list[str] | None = None) -> dict:
    hits = _match(intent)
    available, source = _available_skills(target)
    wanted: list[str] = []
    for hit in hits:
        for skill in hit["skills"]:
            if skill not in wanted:
                wanted.append(skill)
    next_skills = [s for s in wanted if s in available]
    unavailable = [s for s in wanted if s not in available]

    ledger_status, ledger = _read_json(target / LEDGER_REL)
    registry_status, registry = _read_json(target / REGISTRY_REL)
    evidence = _evidence(target)
    wanted_scopes = set(scopes or [])
    if ledger is not None:
        wanted_scopes |= _named_scopes(intent, note_scopes(ledger, registry))
    notes = confirmed_notes(ledger or {}, wanted_scopes)

    phases = [h["phase"] for h in hits]
    phase = phases[0] if phases else "observe"
    if phase not in PHASES:  # 防御：表写错时也不产出域外值
        phase = "observe"

    low = intent.lower()
    approval_required = bool(hits) and (
        any(r["id"] in APPROVAL_RULES for r in hits)
        or any(k.lower() in low for k in APPROVAL_KEYWORDS)
    )
    intent_status = "matched" if hits else "unknown"

    stops: list[str] = []
    if ledger_status != "present":
        stops.append(f"{LEDGER_REL} {ledger_status}：不猜账本状态，先补治理骨架或接入盘点")
    if registry_status != "present":
        stops.append(f"{REGISTRY_REL} {registry_status}：能力声明不可核对，不做能力级建议")
    if intent_status == "unknown":
        stops.append("意图未命中固定关键词表：next_skills 为空，不猜下一步；"
                     "请补充意图，或直接点名要用的技能")
    if unavailable:
        stops.append("命中的技能在权威源不存在，已剔除：" + ", ".join(unavailable))
    if approval_required:
        stops.append("需要人批准：由人提供 --approved-by，批准人不得等于执行 Agent")
    stops.append("本入口只读：不执行写工具、不代签、不建自动化")

    return {
        "schema": SCHEMA,
        "command": "plan",
        "target": str(target),
        "intent": intent,
        "intent_status": intent_status,
        "matched_rules": [{"id": h["id"], "keywords": h["keywords"]} for h in hits],
        "phase": phase,
        "next_skills": next_skills,
        "unavailable_skills": unavailable,
        "skills_source": source,
        "write_entry": WRITE_ENTRY,
        "approval_required": approval_required,
        "approval_who": APPROVAL_WHO if approval_required else "",
        "approvers_seen": _approvers(ledger),
        "agent_notes": notes,
        "evidence_refs": evidence,
        "stop_conditions": stops,
        "readonly": True,
        "note": NOTE,
    }


def status(target: Path) -> dict:
    ledger_status, ledger = _read_json(target / LEDGER_REL)
    registry_status, _registry = _read_json(target / REGISTRY_REL)
    evidence = _evidence(target)

    queue: dict
    model = ledger.get("capability_model") if isinstance(ledger, dict) else None
    raw_queue = model.get("next_queue") if isinstance(model, dict) else None
    if isinstance(raw_queue, list):
        queue = {"status": "present", "source": "capability_model.next_queue",
                 "count": len(raw_queue)}
    else:
        queue = {"status": "missing", "source": "capability_model.next_queue",
                 "count": None}

    capabilities = _capabilities(ledger)
    meta = ledger.get("governance_meta") if isinstance(ledger, dict) else None
    assets = meta.get("installed_assets") if isinstance(meta, dict) else None
    if isinstance(assets, dict) and assets.get("digest"):
        installed = {"status": "present", "digest": assets.get("digest"),
                     "file_count": assets.get("file_count"),
                     "counts": assets.get("counts")}
    else:
        installed = {"status": "missing", "digest": None, "file_count": None,
                     "counts": None}

    access = ledger.get("access") if isinstance(ledger, dict) else None
    if isinstance(access, dict):
        access_info = {"status": "present",
                       "agents": len(access.get("agents") or []),
                       "revision": access.get("revision")}
    else:
        access_info = {"status": "missing", "agents": None, "revision": None}

    stops: list[str] = []
    if ledger_status != "present":
        stops.append(f"{LEDGER_REL} {ledger_status}：状态不可读，不猜")
    if registry_status != "present":
        stops.append(f"{REGISTRY_REL} {registry_status}：能力声明不可核对")
    if queue["status"] != "present":
        stops.append("next_queue 缺失：队列笔数记为 missing，不把 n/a 当成 0")
    if installed["status"] != "present":
        stops.append("installed_assets 未绑定：资产摘要记为 missing，不猜")
    stops.append("本入口只读：status 不写任何文件")

    return {
        "schema": SCHEMA,
        "command": "status",
        "target": str(target),
        "ledger": {"source_ref": LEDGER_REL, "status": ledger_status,
                   "state": _field(ledger, "state"),
                   "lifecycle": _field(ledger, "lifecycle"),
                   "retired_caps": _field(ledger, "retired_caps"),
                   "access": access_info},
        "registry": {"source_ref": REGISTRY_REL, "status": registry_status},
        "next_queue": queue,
        "capabilities": capabilities,
        "installed_assets": installed,
        "evidence_refs": evidence,
        "stop_conditions": stops,
        "readonly": True,
        "note": NOTE,
    }


def _capabilities(ledger: dict | None) -> dict:
    """能力数、等级分布、verified 覆盖与健康度：全部取自账本现有字段，缺则标 missing，不猜。"""
    model = ledger.get("capability_model") if isinstance(ledger, dict) else None
    projects = model.get("projects") if isinstance(model, dict) else None
    if not isinstance(projects, list):
        return {"status": "missing", "count": None, "level_distribution": {},
                "verified": None, "health": None}
    caps = [c for p in projects for m in (p.get("modules") or [])
            for c in (m.get("caps") or []) if isinstance(c, dict)]
    dist: dict[str, int] = {}
    for c in caps:
        key = f"L{c.get('level', 0)}"
        dist[key] = dist.get(key, 0) + 1
    verified = sum(1 for c in caps if c.get("evidence_tier") == "verified")
    analytics = model.get("analytics") if isinstance(model.get("analytics"), dict) else {}
    health = (analytics.get("health_overall")
              if analytics.get("health_overall") is not None
              else (model.get("summary") or {}).get("health_overall"))
    return {"status": "present", "count": len(caps),
            "level_distribution": dict(sorted(dist.items())),
            "verified": {"count": verified,
                         "ratio": round(verified / len(caps), 2) if caps else None},
            "health": health}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command")
    for name in ("plan", "status"):
        p = sub.add_parser(name)
        p.add_argument("--target", default=".", help="被治理项目根目录")
        p.add_argument("--json", action="store_true", help="以 JSON 输出")
        if name == "plan":
            p.add_argument("--intent", default="", help="人话意图，例如「校验账本」")
            p.add_argument("--scope", action="append", default=[],
                           help="附带该 scope 的已确认笔记（能力码/模块码/工作项 id，可重复）")
    args = ap.parse_args(argv)
    if args.command not in ("plan", "status"):
        print("用法：ledger_control.py plan|status --target <repo> [--json]",
              file=sys.stderr)
        return 2
    target = Path(args.target).expanduser().resolve()
    if not target.is_dir():
        print(f"目标不是目录：{target}；新项目先初始化（会自动建目录、git init）：\n"
              "  " + method_cmd("init_project", "--target", target, "--code", "<项目码>",
                             "--name", "<名称>"), file=sys.stderr)
        return 2
    if args.command == "plan":
        if not args.intent.strip():
            print("plan 需要 --intent '<人话>'", file=sys.stderr)
            return 2
        out = plan(target, args.intent, args.scope)
    else:
        out = status(target)

    print(json.dumps(out, ensure_ascii=False, indent=2, sort_keys=True)
          if args.json else _human(out))
    missing = [r["source_ref"] for r in out["evidence_refs"] if r["status"] != "present"]
    return 1 if missing else 0


def _human(out: dict) -> str:
    if out["command"] == "status":
        ledger = out["ledger"]
        caps = out["capabilities"]
        cap_line = ("  能力 缺失（账本里没有 capability_model）\n" if caps["status"] != "present" else
                    f"  能力 {caps['count']} 个 · 等级 "
                    + " ".join(f"{k}×{v}" for k, v in caps["level_distribution"].items())
                    + f" · verified {caps['verified']['count']}/{caps['count']}"
                    + f" · 健康度 {caps['health']}\n")
        return (f"ledger-control · status · {out['target']}\n" + cap_line +
                f"  账本 {ledger['status']} · state {ledger['state']['status']}"
                f" · lifecycle {ledger['lifecycle']['status']}"
                f" · next_queue {out['next_queue']['status']}"
                f"（{out['next_queue']['count']}）"
                f" · installed_assets {out['installed_assets']['status']}"
                f"（{out['installed_assets']['digest']}）")
    return (f"ledger-control · plan · {out['target']}\n"
            f"  意图 {out['intent_status']} · phase {out['phase']}"
            f" · next_skills {out['next_skills']}"
            f" · approval_required {out['approval_required']}"
            f" · write_entry {out['write_entry']}"
            + "".join(f"\n  笔记 {n['id']} [{n.get('kind')}] {n.get('scope')}：{n.get('text')}"
                      for n in out["agent_notes"]))


if __name__ == "__main__":
    raise SystemExit(main())
