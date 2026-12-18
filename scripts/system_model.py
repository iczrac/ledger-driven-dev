#!/usr/bin/env python3
"""system_model — 全域系統模型 M0/M1（只讀檢查＋單檔視圖生成）。

範圍（owner 2026-12-12 拍板）：ledger 自身切片，**先做立項與圖紙兩階段**，
不重構既有 22 能力／8 模組宣告，不做壓力模擬，不寫帳本。

命令：
    python3 scripts/system_model.py check --json
    python3 scripts/system_model.py diagnose --json
    python3 scripts/system_model.py bind --apply --approved-by iczrac
    python3 scripts/system_model.py review --apply --approved-by <人>
    python3 scripts/system_model.py views --apply --approved-by <人>
    python3 scripts/system_model.py build --apply --approved-by <人>
    python3 scripts/system_model.py accept --apply --approved-by <人>

模型檔：
    governance/system-model/goal_charter.json     （人批准）
    governance/system-model/blueprint_design.json （AI 起草，待人人審）

視圖：
    verification/generated/GOAL_CHARTER.html
    verification/generated/BLUEPRINT_DESIGN.html
    verification/generated/V1_CAPABILITY_COMPOSITION.html
    verification/generated/V5_DATA_FLOW.html
    verification/generated/V7_STATE.html
五張圖共用同一 model_digest（charter 與 design 的雙重摘要）；單檔、無外部依賴；手改即漂移。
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
import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ontology import invariant_ids  # noqa: E402
CHARTER = Path("governance/system-model/goal_charter.json")
DESIGN = Path("governance/system-model/blueprint_design.json")
VIEW_CHARTER = Path("verification/generated/GOAL_CHARTER.html")
VIEW_DESIGN = Path("verification/generated/BLUEPRINT_DESIGN.html")
V1_CAPABILITIES = Path("verification/generated/V1_CAPABILITY_COMPOSITION.html")
V5_FLOW = Path("verification/generated/V5_DATA_FLOW.html")
V7_STATE = Path("verification/generated/V7_STATE.html")
V6_REGISTRY = Path("verification/generated/V6_REGISTRY_BRIDGE.html")
V9_ONTOLOGY = Path("verification/generated/V9_ONTOLOGY.html")
VIEWS = (VIEW_CHARTER, VIEW_DESIGN, V1_CAPABILITIES, V5_FLOW, V7_STATE,
         V6_REGISTRY, V9_ONTOLOGY)
DEDICATED_VIEWS = (V1_CAPABILITIES, V5_FLOW, V7_STATE)
REGISTRY = Path("governance/registry.json")
REGISTRY_BRIDGE = Path("governance/system-model/registry_bridge.json")
ONTOLOGY = Path("verification/generated/ONTOLOGY.json")
ONTO_PROJECTION = Path("governance/system-model/ontology_projection.json")
ONTO_SOURCES = Path("governance/system-model/ontology_sources.json")
GOVERNANCE_EDGES = Path("governance/system-model/governance_edges.json")
EXECUTION_OVERLAYS = Path("governance/system-model/execution_overlays.json")
EXECUTION_INPUTS = Path("governance/system-model/execution_inputs.json")
CAPACITY_UNIT = "model_nodes（模型節點數）"
EXECUTION_VALIDATION = Path("verification/generated/EXECUTION_VALIDATION.md")
EDGES_HTML = Path("verification/generated/GOVERNANCE_EDGES.html")
PRODUCT_VIEW_FILES = {
    "P06": Path("verification/generated/CONTRACT_VIEW.json"),
    "P08": Path("verification/generated/RULE_VIEW.json"),
    "P15": Path("verification/generated/REVIEW_REPORT.json"),
    "P16": Path("verification/generated/PROPOSALS.json"),
    "P17": Path("verification/generated/TASK_CARDS.json"),
    "P18": Path("verification/generated/AUDIT_STATUS.json"),
}
PRODUCTS_HTML = Path("verification/generated/PRODUCT_VIEWS.html")
CAPACITY_DECLARATIONS = Path("governance/system-model/capacity_declarations.json")
CAPACITY_PROFILE = Path("governance/system-model/capacity_profile.json")
CAPACITY_SIMULATION = Path("verification/generated/CAPACITY_SIMULATION.json")
FOREIGN_SOURCE = "foreign:docs/ledger/02-終態設計.md"
EXECUTION_SLOTS = (
    ("lifecycle", "enum", "1", "build_loop", "execution"),
    ("issue_refs", "id[]", "0..n", "DECISION_LEDGER.work_items", "execution"),
    ("phase_goals", "object[]", "0..n", "goal_charter.success_criteria", "human"),
    ("work_item_refs", "id[]", "0..n", "DECISION_LEDGER.work_items", "execution"),
    ("evidence_refs", "id[]", "0..n", "build_loop.evidence", "execution"),
    ("owner_approval", "object", "0..1", "goal_charter.approval / build_loop", "human"),
    ("capacity", "number|unknown", "0..1", "capacity_declarations", "human"),
    ("health", "enum", "0..1", "diagnose", "execution"),
    ("last_event_ref", "id", "0..1", "DECISION_LEDGER.history", "execution"),
)
BUILD_LOOP = Path("governance/system-model/build_loop.json")
BUILD_TEST = Path("tests/tooling/test_system_model.py")
SCENE_MANIFEST = Path("verification/generated/scene.manifest.json")
SCENE_PREVIEW = Path("verification/generated/SPATIAL_PREVIEW.html")
DIAG_SNAPSHOT = Path("verification/generated/DIAG_SNAPSHOT.json")
TI_EVIDENCE = {"TI-01": "TI-EV-01", "TI-02": "TI-EV-02",
               "TI-03": "TI-EV-03", "TI-04": "TI-EV-04"}
CHAIN_KINDS = (("goal", "EV-GOAL"), ("capability", "EV-CAP"),
               ("module", "EV-MOD"), ("test_intent", "EV-TEST"),
               ("evidence", "EV-VIEW"))
CHAIN_ITEM_IDS = {"goal": "TASK-GOAL", "capability": "TASK-CAP-VIEW",
                  "module": "TASK-MOD-VIEW", "test_intent": "TI-03",
                  "evidence": "EV-VIEW"}


def canonical(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(obj: dict) -> str:
    payload = {k: v for k, v in obj.items() if k != "model_digest"}
    return "sha256:" + hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()


def model_digest(charter: dict, design: dict) -> str:
    """兩份模型的共同摘要；任一模型改動都會讓五張視圖漂移。"""
    return digest({"charter": digest(charter), "design": digest(design)})


def load(rel: Path) -> dict:
    p = ROOT / rel
    if not p.is_file():
        raise SystemExit(f"缺少模型檔：{rel}")
    return json.loads(p.read_text(encoding="utf-8"))


def iter_nodes(design: dict):
    """所有可檢查的圖節點：能力／模組／端口／規則／測試意圖。"""
    for c in design.get("capabilities") or []:
        yield "capability", c
    for g in design.get("module_groups") or []:
        yield "module_group", g
        for p in g.get("ports") or []:
            yield "port", p
    for r in design.get("rules") or []:
        yield "rule", r
    for t in design.get("test_intents") or []:
        yield "test_intent", t


def build_registry_bridge(reg: dict, md: str) -> dict:
    """把 registry 的 8 模組／22 能力投影成模型可查的只讀節點。"""
    modules, caps = [], []
    for m in reg.get("modules") or []:
        code = m.get("code")
        modules.append({"id": code, "name": m.get("name", code),
                        "state": "derived",
                        "source_ref": f"{REGISTRY.as_posix()}#modules.{code}"})
        for c in m.get("caps") or []:
            ccode = c.get("code")
            caps.append({"id": ccode, "name": c.get("name", ccode),
                         "module": code, "state": "derived",
                         "impl": list(c.get("impl") or []),
                         "tests": list(c.get("tests") or []),
                         "test_records": list(c.get("test_records") or []),
                         "serves": list(c.get("serves") or []),
                         "source_ref": f"{REGISTRY.as_posix()}#modules.{code}.caps.{ccode}"})
    return {"schema": "registry-bridge/1", "model_digest": md,
            "registry_digest": digest(reg), "source": REGISTRY.as_posix(),
            "read_only": True, "modules": modules, "caps": caps}


def registry_bridge_report(md: str) -> dict:
    p = ROOT / REGISTRY_BRIDGE
    if not p.is_file():
        return {"exists": False, "ok": False, "errors": ["registry_bridge 尚未建立"]}
    try:
        disk = json.loads(p.read_text(encoding="utf-8"))
        reg = load(REGISTRY)
    except (OSError, json.JSONDecodeError) as exc:
        return {"exists": True, "ok": False, "errors": [f"registry_bridge 無效：{exc}"]}
    want = build_registry_bridge(reg, md)
    errors = []
    if disk != want:
        errors.append("registry_bridge 與 registry／model 不同代")
    mods, caps = want["modules"], want["caps"]
    reg_modules = len(reg.get("modules") or [])
    reg_caps = sum(len(m.get("caps") or []) for m in reg.get("modules") or [])
    if (len(mods) != reg_modules or len(caps) != reg_caps or
            reg_modules != 8 or reg_caps < 22):
        errors.append(f"registry_bridge 覆蓋不足：modules={len(mods)}/{reg_modules} "
                      f"caps={len(caps)}/{reg_caps}（至少 22）")
    return {"exists": True, "ok": not errors, "errors": errors,
            "modules": len(mods), "caps": len(caps),
            "exit_met": not errors and reg_modules == 8 and reg_caps >= 22}


def _resolve_pointer(obj: object, pointer: str) -> object:
    """點路徑解析：dict 取鍵、list 可用索引或元素的 id 欄位取值；解析不到回 None。"""
    cur: object = obj
    for part in pointer.split("."):
        if isinstance(cur, list):
            if part.isdigit() and int(part) < len(cur):
                cur = cur[int(part)]
            else:
                cur = next((x for x in cur if isinstance(x, dict) and x.get("id") == part),
                           None)
        elif isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
        if cur is None:
            return None
    return cur


def verify_source(path: str, field: str, spec: dict) -> tuple[bool, str]:
    """機械核實一個本地來源：檔案存在＋欄位解析成功＋元素欄位／取值域齊備。

    回 (是否通過, 失敗原因)。核實不過不代表要放寬——呼叫端會退回 fallback 狀態
    並把原因寫進投影，讓「來源不見了」與「來源還在」在派生檔裡看得出來。
    """
    p = ROOT / path
    if not p.is_file():
        return False, f"來源檔不存在：{path}"
    kind = spec.get("kind", "json")
    if kind == "text":
        token = str(spec.get("token") or "")
        text = p.read_text(encoding="utf-8")
        if token and token not in text:
            return False, f"{path} 內找不到 {token}"
        return True, ""
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return False, f"{path} 不是合法 JSON：{exc}"
    pointer = spec.get("pointer") or field
    value = _resolve_pointer(obj, pointer)
    if value is None:
        return False, f"{path}#{pointer} 解析不到"
    if spec.get("require", "non_empty") == "non_empty" and not value:
        return False, f"{path}#{pointer} 為空"
    if isinstance(value, dict):
        for key in spec.get("element_fields") or []:
            if key not in value:
                return False, f"{path}#{pointer} 缺欄位 {key}"
    if isinstance(value, list):
        for key in spec.get("element_fields") or []:
            bad = next((i for i, x in enumerate(value)
                        if not (isinstance(x, dict) and key in x)), None)
            if bad is not None:
                return False, f"{path}#{pointer}[{bad}] 缺欄位 {key}"
        for key, allowed in (spec.get("element_values") or {}).items():
            bad = next((x.get(key) for x in value
                        if isinstance(x, dict) and x.get(key) not in allowed), None)
            if bad is not None:
                return False, f"{path}#{pointer} 的 {key} 出現非法值：{bad}"
        for key, rules in (spec.get("element_list_fields") or {}).items():
            for i, x in enumerate(value):
                items = x.get(key) if isinstance(x, dict) else None
                if not isinstance(items, list) or not items:
                    return False, f"{path}#{pointer}[{i}].{key} 不是非空清單"
                for it in items:
                    if not isinstance(it, dict):
                        return False, f"{path}#{pointer}[{i}].{key} 元素不是物件"
                    for need in rules.get("required") or []:
                        if need not in it:
                            return False, f"{path}#{pointer}[{i}].{key} 元素缺 {need}"
                    any_of = rules.get("any_of") or []
                    if any_of and not any(k in it for k in any_of):
                        return False, (f"{path}#{pointer}[{i}].{key} 元素缺 "
                                       f"{'/'.join(any_of)} 之一")
    return True, ""


def build_ontology_projection(md: str) -> dict:
    """型別只登記在 ONTOLOGY.json；這裡只放執行槽位與來源核實，不另抄型別清單。

    來源登錄檔（ontology_sources.json）逐項宣告 repo 內可核實的來源；這裡做
    機械核實，不把 foreign 內容當本地事實：型別未登記、登記的 source_ref 不符或
    核實不過，就退回 fallback 狀態。
    """
    onto = load(ONTOLOGY)
    sources = load(ONTO_SOURCES)
    catalogue = sources.get("sources") or {}
    registered = {t["id"]: t for t in onto.get("entity_types") or []}
    total = len(registered) + len(onto.get("relations") or [])
    source_checks = []
    for entry in sources.get("types") or []:
        src = catalogue.get(entry.get("source")) or {}
        path, field = src.get("path", ""), src.get("field", "")
        ref = f"{path}#{field}" if path else "unknown"
        ok, err = (verify_source(path, field, src.get("verify") or {})
                   if path else (False, f"來源登錄缺 {entry.get('source')}"))
        also_refs = []
        for extra in entry.get("also") or []:
            esrc = catalogue.get(extra) or {}
            epath, efield = esrc.get("path", ""), esrc.get("field", "")
            eok, eerr = (verify_source(epath, efield, esrc.get("verify") or {})
                         if epath else (False, f"來源登錄缺 {extra}"))
            if not eok:
                ok, err = False, eerr
            also_refs.append(f"{epath}#{efield}")
        declared = registered.get(entry["id"])
        if declared is None:
            ok, err = False, f"ONTOLOGY 未登記型別 {entry['id']}"
        elif ok and declared.get("source_ref") != ref:
            ok, err = False, f"來源與 ONTOLOGY 的 source_ref 不符：{ref}"
        item = {"id": entry["id"], "kind": entry.get("kind", "type"),
                "state": entry["state"] if ok else entry.get("fallback_state",
                                                            "requires_local_source"),
                "source_ref": ref if ok else entry.get("fallback_ref", "unknown"),
                "verified": ok, "also_source_refs": also_refs,
                "provenance": entry.get("provenance") or {},
                "unknowns": entry.get("unknowns") or []}
        if not ok:
            item["verify_error"] = err
        source_checks.append(item)
    missing_types = [c for c in source_checks if not c["verified"]]
    missing_count = len(missing_types)
    ratio = missing_count / total if total else 1.0
    slots = [{"id": sid, "type": typ, "cardinality": card,
              "authority": authority, "filled_by": filled_by}
             for sid, typ, card, authority, filled_by in EXECUTION_SLOTS]
    return {"schema": "ontology-projection/2", "model_digest": md,
            "source": ONTOLOGY.as_posix(), "read_only": True,
            "sources": ONTO_SOURCES.as_posix(), "sources_digest": digest(sources),
            "sources_note": sources.get("note", ""),
            "ontology_digest": onto.get("ontology_digest"),
            "source_checks": source_checks,
            "missing_types": missing_types,
            "execution_slots": slots,
            "coverage": {"defined_types": total - missing_count,
                          "verified_sources": len(source_checks) - missing_count,
                          "missing_types": missing_count,
                          "unsourced_ratio": round(ratio, 3), "stop": ratio > 0.5}}


def ontology_report(md: str) -> dict:
    p = ROOT / ONTO_PROJECTION
    if not p.is_file():
        return {"exists": False, "ok": False, "errors": ["ontology_projection 尚未建立"]}
    try:
        disk = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {"exists": True, "ok": False, "errors": [f"ontology_projection 無效：{exc}"]}
    want = build_ontology_projection(md)
    errors = []
    if disk != want:
        errors.append("ontology_projection 與 ONTOLOGY／model／ontology_sources 不同代")
    if want["coverage"]["stop"]:
        errors.append("ontology 未來源型別過半，依文件 stop 條件停止擴充")
    return {"exists": True, "ok": not errors, "errors": errors,
            "defined": want["coverage"]["defined_types"],
            "sourced": want["coverage"]["verified_sources"],
            "missing": want["coverage"]["missing_types"],
            "unsourced_ratio": want["coverage"]["unsourced_ratio"],
            "exit_met": not errors}


# 唯一机械规则集是账本不变量与既有检查。R1–R13 只是索引：id＋标题＋checked_by，
# 不带自己的陈述与判定。落点写法：invariant:<id> · stage:<check.sh 阶段函数> ·
# test:<测试文件> · script:<脚本>。test: 落点只在重跑测试时阻断（check.sh 复用已提交
# 报告，CI 主作业先 rebuild_all 重跑）。圖紙的 RUL-* 用同一写法，索引在 blueprint_design.rules[]。
_SM_TEST = "test:tests/tooling/test_system_model.py"
RULE_INDEX = {
    "R1": ("單一權威源", ["stage:stage_spec", "stage:stage_sync", "invariant:board_embed_synced"]),
    "R2": ("派生必須同代", ["stage:stage_idempotence", "stage:stage_rebuild_all"]),
    "R3": ("視圖不得手繪", [_SM_TEST, "invariant:board_embed_synced"]),
    "R4": ("本體是唯一詞彙", ["stage:stage_ontology"]),
    "R5": ("追溯必連", ["invariant:decision_refs_valid", "invariant:work_item_refs_valid",
                    "invariant:analytics_d3_projection_valid"]),
    "R6": ("證據分層", ["invariant:evidence_tier_valid", "invariant:verified_tier_traceable",
                    "invariant:verified_tier_not_premature",
                    "invariant:test_record_evidence_valid"]),
    "R7": ("記憶只追加", ["invariant:history_chain_consistent",
                     "invariant:history_event_fingerprints",
                     "invariant:history_state_encoding", "invariant:history_current_matches",
                     "invariant:supersede_chain_consistent"]),
    "R8": ("經驗必須被消費", ["invariant:queue_lessons_confirmed", "invariant:lesson_actionable",
                        "test:tests/core/test_lesson_handoff.py"]),
    "R9": ("機械才擋門禁", ["script:scripts/check.sh", "test:tests/meta/test_check_gate.py"]),
    "R10": ("人拍板不可逆", ["invariant:agent_notes_valid", "stage:stage_upgrade_access",
                     "test:tests/meta/test_agent_gateway.py"]),
    "R11": ("觀察必分流", ["stage:stage_feedback"]),
    "R12": ("消費端唯讀", ["invariant:installed_assets_binding",
                      "test:tests/meta/test_agent_gateway.py"]),
    "R13": ("覆蓋圖必須誠實", ["test:tests/tooling/test_coverage_map.py"]),
}
# 落点是本方法仓自己的门禁与测试；被检查的模型根（ROOT）换成副本时不跟着换。
CODE_ROOT = Path(__file__).resolve().parents[1]
CHECK_STAGE_ROW = re.compile(r'^\s*"([^"|]+)\|(stage_\w+)\|', re.M)


def resolve_check(ref: str) -> dict:
    """落点机械核实：是否存在、失败时是否阻断门禁（名称带 shadow 的阶段不阻断）。"""
    kind, _, name = str(ref).partition(":")
    present, blocking = False, False
    if kind == "invariant":
        present = blocking = name in invariant_ids(CODE_ROOT)
    elif kind == "stage":
        table = {fn: label for label, fn in CHECK_STAGE_ROW.findall(
            (CODE_ROOT / "scripts/check.sh").read_text(encoding="utf-8"))}
        present = name in table
        blocking = present and "shadow" not in table[name]
    elif kind in ("test", "script"):
        present = (CODE_ROOT / name).is_file()
        # 测试文件由门禁测试阶段执行；脚本本身是否阻断取决于调用它的阶段。
        blocking = present and (kind == "test" or name == "scripts/check.sh")
    return {"ref": ref, "present": present, "blocking": blocking}


def all_rule_checks() -> dict[str, list[str]]:
    out = {rid: list(checked_by) for rid, (_, checked_by) in RULE_INDEX.items()}
    for r in load(DESIGN).get("rules") or []:
        out[r.get("id")] = list(r.get("checked_by") or [])
    return out


def unmapped_rules() -> list[str]:
    """没有落点、或任一落点不存在的规则 id。"""
    return [rid for rid, refs in all_rule_checks().items()
            if not refs or not all(resolve_check(r)["present"] for r in refs)]


RULE_SPECIFIC_CAPS = {
    "R4": ["METHOD.GOV.ONTOLOGY.23"],
    "R6": ["METHOD.GOV.EVIDENCE.20"],
    "R7": ["METHOD.GOV.FEEDBACK.01"],
    "R8": ["METHOD.GOV.FEEDBACK.01"],
    "R11": ["METHOD.GOV.FEEDBACK.01"],
}
PRODUCT_ROWS = (
    ("P01", "需求與目標", "governance/system-model/goal_charter.json"),
    ("P02", "詞彙表", "verification/generated/ONTOLOGY.json"),
    ("P03", "本體", "verification/generated/ONTOLOGY.json"),
    ("P04", "領域模型", None),
    ("P05", "架構視圖", "docs/generated/ARCHITECTURE_MAP.html"),
    ("P06", "契約視圖", "verification/generated/CONTRACT_VIEW.json"),
    ("P07", "行為視圖", None),
    ("P08", "規則視圖", "verification/generated/RULE_VIEW.json"),
    ("P09", "實現視圖", "docs/generated/MODULE_MAP.md"),
    ("P10", "追溯圖", "verification/generated/EVIDENCE_CHAIN.md"),
    ("P11", "證據帳", "governance/test_report.json"),
    ("P12", "覆蓋圖", "verification/generated/COVERAGE_MAP.json"),
    ("P13", "迭代視圖", "governance/DECISION_LEDGER.json"),
    ("P14", "記憶", "governance/DECISION_LEDGER.json"),
    ("P15", "複核報告", "verification/generated/REVIEW_REPORT.json"),
    ("P16", "提案", "verification/generated/PROPOSALS.json"),
    ("P17", "任務卡", "verification/generated/TASK_CARDS.json"),
    ("P18", "審計", "verification/generated/AUDIT_STATUS.json"),
    ("P19", "註冊表", "governance/registry.json"),
    ("P20", "總覽圖", "docs/generated/PROJECT_BRIEF.md"),
)


def build_governance_edges(md: str) -> dict:
    """把 R1–R13 與 20 項產物投影成 governs／checked_by／covers 邊；無依據者標 missing。"""
    reg = load(REGISTRY)
    all_caps = [c.get("code") for m in reg.get("modules") or []
                for c in (m.get("caps") or []) if c.get("code")]
    rules = []
    for rid, (title, checked_by) in sorted(RULE_INDEX.items()):
        rules.append({"id": rid, "title": title, "source_ref": f"{FOREIGN_SOURCE}#5",
                      "governs": RULE_SPECIFIC_CAPS.get(rid, all_caps),
                      "checked_by": [resolve_check(ref) for ref in checked_by]})
    products = [{"id": pid, "name": name,
                 "state": "present" if rel and (ROOT / rel).is_file() else "missing",
                 "source_ref": rel or "missing"} for pid, name, rel in PRODUCT_ROWS]
    gaps = {"unmapped_rules": unmapped_rules(),
            "missing_products": [p["id"] for p in products if p["state"] == "missing"]}
    return {"schema": "governance-edges/1", "model_digest": md, "read_only": True,
            "sources": [FOREIGN_SOURCE, REGISTRY.as_posix(), ONTO_PROJECTION.as_posix()],
            "note": "原文件標 19 項產物，表格實際 20 列；如實列 P01–P20 供人裁決。",
            "rules": rules, "products": products, "gaps": gaps}


def edges_report(md: str) -> dict:
    p = ROOT / GOVERNANCE_EDGES
    if not p.is_file():
        return {"exists": False, "ok": False, "errors": ["governance_edges 尚未建立"]}
    try:
        disk = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {"exists": True, "ok": False, "errors": [f"governance_edges 無效：{exc}"]}
    want = build_governance_edges(md)
    errors = []
    if disk != want:
        errors.append("governance_edges 與項目／模型不同代")
    return {"exists": True, "ok": not errors, "errors": errors,
            "rules": len(want["rules"]), "products": len(want["products"]),
            "unmapped_rules": len(want["gaps"]["unmapped_rules"]),
            "missing_products": len(want["gaps"]["missing_products"]),
            "exit_met": not errors}


def render_governance_edges(edges: dict, md: str) -> str:
    rows = [box(80, 120, 1440, 60,
                f"R1–R13 rules={len(edges['rules'])} · products={len(edges['products'])} · "
                f"missing={len(edges['gaps']['missing_products'])}", "goal", "derived")]
    for i, r in enumerate(edges["rules"]):
        rows.append(box(80 + (i % 5) * 290, 200 + (i // 5) * 62, 270, 52,
                        f"{r['id']} · {r['title']}", "cap", "external"))
    for i, p in enumerate(edges["products"]):
        rows.append(box(80 + (i % 5) * 290, 400 + (i // 5) * 62, 270, 52,
                        f"{p['id']} · {p['name']}", "mod", p["state"]))
    return page("治理邊投影 · R1–R13／產物", md, "\n".join(rows))


def _payload_digest(payload: object) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _strip_envelope(payload: dict) -> dict:
    keys = {"schema", "authority", "supersedes", "generated_by", "generated_at",
            "inputs", "source_digest", "digest_alg", "content_digest", "evidence_ref", "status"}
    return {k: v for k, v in payload.items() if k not in keys}


def build_product_views(md: str) -> tuple[dict, str]:
    """把 6 個 missing 產物投影為可重算 JSON；沒來源的如實標缺口。"""
    design = load(DESIGN)
    reg = load(REGISTRY)
    edges = build_governance_edges(md)
    caps = {c.get("code"): c for m in reg.get("modules") or []
            for c in (m.get("caps") or []) if c.get("code")}
    contracts = []
    for g in design.get("module_groups") or []:
        for p in g.get("ports") or []:
            cap_id = p.get("provides") or p.get("requires")
            c = caps.get(cap_id)
            contracts.append({"id": p.get("id"), "module": g.get("id"),
                              "direction": p.get("direction"), "type": p.get("type"),
                              "capability": cap_id,
                              "related_impl": list((c or {}).get("impl") or []),
                              "related_tests": list((c or {}).get("tests") or []),
                              "state": "bound" if c else "slice_only",
                              "source_ref": DESIGN.as_posix()})
    contract_view = {"schema": "contract-view/1", "model_digest": md, "read_only": True,
                     "scope": "blueprint slice + registry caps", "contracts": contracts}
    rule_view = {"schema": "rule-view/1", "model_digest": md, "read_only": True,
                 "source_ref": FOREIGN_SOURCE,
                 "rules": [{"id": r["id"], "title": r["title"], "governs": r["governs"],
                             "checked_by": r["checked_by"]} for r in edges["rules"]]}
    desc_path = ROOT / "governance/artifact_envelopes.json"
    descriptor = json.loads(desc_path.read_text(encoding="utf-8")) if desc_path.is_file() else {}
    env_rows = []
    for path, env in sorted((descriptor.get("artifacts") or {}).items()):
        f = ROOT / path
        if not f.is_file():
            env_rows.append({"path": path, "verdict": "missing"})
            continue
        try:
            actual = _payload_digest(_strip_envelope(json.loads(f.read_text(encoding="utf-8"))))
            verdict = "pass" if actual == env.get("content_digest") else "fail"
        except json.JSONDecodeError:
            verdict = "fail"
        env_rows.append({"path": path, "verdict": verdict})
    cov_path = ROOT / "verification/generated/COVERAGE_MAP.json"
    coverage = json.loads(cov_path.read_text(encoding="utf-8")) if cov_path.is_file() else {}
    review_report = {"schema": "review-report/1", "model_digest": md, "read_only": True,
                     "findings": [
                         {"id": "F-ENV", "severity": "high" if any(r["verdict"] != "pass" for r in env_rows) else "info",
                          "detail": env_rows},
                         {"id": "F-COVERAGE",
                          "severity": "high" if (coverage.get("counts") or {}).get("unowned") else "info",
                          "detail": (coverage.get("counts") or {}).get("unowned")},
                         {"id": "F-RULES", "severity": "medium",
                          "detail": edges["gaps"]["unmapped_rules"]},
                         {"id": "F-PRODUCTS", "severity": "medium",
                          "detail": edges["gaps"]["missing_products"]}]}
    proposal_paths = sorted(p.relative_to(ROOT).as_posix() for pat in
                            ("docs/plans/*.md", "docs/revision-proposals/*.md")
                            for p in ROOT.glob(pat) if p.is_file())
    proposals = {"schema": "proposals-index/1", "model_digest": md, "read_only": True,
                 "files": proposal_paths,
                 "note": "僅索引本倉既有提案／計畫；不建立新提案，也不冒充 Julia 側文件。"}
    ledger = {}
    if (ROOT / "governance/DECISION_LEDGER.json").is_file():
        ledger = json.loads((ROOT / "governance/DECISION_LEDGER.json").read_text(encoding="utf-8"))
    work_items = ledger.get("work_items") or []
    loop = {}
    if (ROOT / BUILD_LOOP).is_file():
        loop = json.loads((ROOT / BUILD_LOOP).read_text(encoding="utf-8"))
    tasks = [{"id": w.get("id"), "state": w.get("status"), "scope": w.get("scope"),
              "source": "decision_ledger.work_items"} for w in work_items]
    tasks += [{"id": i.get("id"), "state": i.get("state"), "scope": i.get("node"),
               "source": "build_loop.items"} for i in (loop.get("items") or [])]
    tasks += [{"id": i.get("id"), "state": i.get("state"), "scope": i.get("node"),
               "source": "build_loop.test_intents"} for i in (loop.get("test_intents") or [])]
    task_cards = {"schema": "task-cards/1", "model_digest": md, "read_only": True,
                  "items": tasks}
    history = ledger.get("history") or {}
    audit_status = {"schema": "audit-status/1", "model_digest": md, "read_only": True,
                    "entries": len(ledger.get("entries") or []),
                    "history_events": len(history) if hasattr(history, "__len__") else 0,
                    "gaps": ["ledger_decide bypass: approved_by/audit/board-sync/atomic 未強制"],
                    "source_refs": ["governance/DECISION_LEDGER.json",
                                     "scripts/write_gate_shadow.py"]}
    artifacts = {PRODUCT_VIEW_FILES["P06"]: contract_view,
                 PRODUCT_VIEW_FILES["P08"]: rule_view,
                 PRODUCT_VIEW_FILES["P15"]: review_report,
                 PRODUCT_VIEW_FILES["P16"]: proposals,
                 PRODUCT_VIEW_FILES["P17"]: task_cards,
                 PRODUCT_VIEW_FILES["P18"]: audit_status}
    rows = "".join(
        box(80 + (i % 3) * 480, 140 + (i // 3) * 250, 460, 220,
            f"{pid} · {PRODUCT_VIEW_FILES[pid].name}", "mod", "present")
        for i, pid in enumerate(sorted(PRODUCT_VIEW_FILES)))
    html = page("P06/P08/P15/P16/P17/P18 產物投影", md, rows)
    return artifacts, html


def products_report(md: str) -> dict:
    artifacts, html = build_product_views(md)
    missing = [rel.as_posix() for rel, obj in artifacts.items()
               if not (ROOT / rel).is_file() or
               (ROOT / rel).read_text(encoding="utf-8") !=
               json.dumps(obj, ensure_ascii=False, indent=2) + "\n"]
    if (ROOT / PRODUCTS_HTML).read_text(encoding="utf-8") != html if (ROOT / PRODUCTS_HTML).is_file() else True:
        missing.append(PRODUCTS_HTML.as_posix())
    errors = [f"產物投影缺失／漂移：{p}" for p in missing]
    return {"exists": not missing, "ok": not errors, "errors": errors,
            "files": len(artifacts) + 1, "drifted": missing,
            "exit_met": not errors}


def _numeric(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0


def _load_build_loop() -> dict:
    p = ROOT / BUILD_LOOP
    if not p.is_file():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


STAMP_KEYS = ("accepted_by", "accepted_at",
              "accepted_model_digest", "accepted_evidence_digest")


def apply_stamp(row: dict, md: str, evidence_digest: str, by: str, at: str) -> None:
    """驗收章只在蓋章當時的模型與證據沒變時有效；變了就重蓋，舊章進歷史。

    沒記摘要的舊章無從證明「沒變」，同樣按變了處理。
    """
    if (row.get("accepted_by") and row.get("accepted_model_digest") == md
            and row.get("accepted_evidence_digest") == evidence_digest):
        return
    if row.get("accepted_by"):
        row.setdefault("previous_acceptances", []).append(
            {k: row[k] for k in STAMP_KEYS if k in row})
    row.update(accepted_by=by, accepted_at=at, accepted_model_digest=md,
               accepted_evidence_digest=evidence_digest)


def _module_owned_nodes(group: dict) -> list:
    """模組在圖紙上宣告持有的模型節點：realizes 的能力 + 自己的端口。"""
    owned = [c for c in (group.get("realizes") or []) if c]
    owned += [p.get("id") for p in (group.get("ports") or []) if p.get("id")]
    return owned


def _accepted_nodes(loop: dict) -> set:
    return {i.get("node") for i in (loop.get("items") or []) + (loop.get("test_intents") or [])
            if i.get("state") == "accepted" and i.get("node")}


def compute_capacity_declarations(design: dict, loop: dict, md: str) -> dict:
    """capacity/load 由本 repo 可核實來源實算，不接受人填常數。

    capacity＝圖紙宣告由該模組持有的模型節點數（realizes + ports）。
    load＝這些節點中，build_loop 記錄 state=accepted 的節點數。
    兩者量綱相同（model_nodes），所以 utilization＝load/capacity 有意義；
    這是「宣告節點的驗收進度」結構量，不是執行期吞吐量，note 內明講。
    """
    accepted = _accepted_nodes(loop)
    items = {}
    for g in design.get("module_groups") or []:
        mid = g.get("id")
        owned = _module_owned_nodes(g)
        load = sum(1 for n in owned if n in accepted)
        items[mid] = {
            "capacity": len(owned), "load": load, "unit": CAPACITY_UNIT,
            "source_ref": f"{DESIGN.as_posix()}#module_groups.{mid}",
            "state": "computed",
            "provenance": {
                "capacity": {
                    "source_ref": f"{DESIGN.as_posix()}#module_groups.{mid}",
                    "field_semantics": "module_groups[].realizes[] ＋ module_groups[].ports[].id",
                    "algorithm": "len(realizes) + len(ports)：圖紙宣告由該模組持有的模型節點數",
                    "computed_by": "scripts/system_model.py capacity --apply",
                    "unit": CAPACITY_UNIT,
                },
                "load": {
                    "source_ref": f"{BUILD_LOOP.as_posix()}#items/test_intents",
                    "field_semantics": "items[].node / items[].state、test_intents[].node / state",
                    "algorithm": "自有節點中 build_loop 記錄 state=accepted 的節點數（未出現在 build_loop 者不計入，非把 unknown 當 0 的容量值）",
                    "computed_by": "scripts/system_model.py capacity --apply",
                    "unit": CAPACITY_UNIT,
                },
            },
        }
    return {"schema": "capacity-declarations/1", "model_digest": md,
            "human_owned": True, "state": "draft", "unit": CAPACITY_UNIT,
            "note": "capacity/load 由 scripts/system_model.py 依 provenance 實算，**非人填值**；"
                    "human_owned=true 指最終簽核權在人，state=draft 指尚未經人簽核。"
                    "量綱是模型節點數（宣告節點的驗收進度），不是執行期吞吐量；"
                    "沒有可核實來源時保持 unknown，不得填假值。",
            "items": items}


def capacity_template(design: dict, md: str) -> dict:
    items = {}
    for g in design.get("module_groups") or []:
        items[g.get("id")] = {"capacity": "unknown", "load": "unknown",
                               "unit": "unknown", "source_ref": "missing",
                               "state": "unknown"}
    return {"schema": "capacity-declarations/1", "model_digest": md,
            "human_owned": True, "state": "draft",
            "note": "人填 capacity/load 與 source_ref；沒有真實值就保持 unknown。",
            "items": items}


def load_capacity_declarations(design: dict, md: str, create: bool = False) -> dict:
    p = ROOT / CAPACITY_DECLARATIONS
    if not p.is_file():
        if not create:
            return capacity_template(design, md)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(capacity_template(design, md), ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
    return json.loads(p.read_text(encoding="utf-8"))


def build_capacity_profile(design: dict, decl: dict, md: str) -> dict:
    declared = decl.get("items") or {}
    items = []
    for g in design.get("module_groups") or []:
        mid = g.get("id")
        d = declared.get(mid) or {}
        items.append({"module": mid, "capacity": d.get("capacity", "unknown"),
                      "load": d.get("load", "unknown"),
                      "unit": d.get("unit", "unknown"),
                      "source_ref": d.get("source_ref", "missing"),
                      "provenance": d.get("provenance"),
                      "state": "declared" if _numeric(d.get("capacity")) and
                                _numeric(d.get("load")) else "unknown"})
    return {"schema": "capacity-profile/1", "model_digest": md, "read_only": True,
            "declarations": CAPACITY_DECLARATIONS.as_posix(), "items": items}


def simulate_capacity(design: dict, profile: dict, md: str) -> dict:
    modules = {g.get("id"): g for g in design.get("module_groups") or []}
    items = []
    for row in profile.get("items") or []:
        cap, load = row.get("capacity"), row.get("load")
        if _numeric(cap) and _numeric(load) and cap > 0:
            util = round(load / cap, 3)
            state = "over" if util >= 1 else "near" if util >= 0.8 else "ok"
        else:
            util, state = "unknown", "unknown"
        items.append({"module": row.get("module"), "capacity": cap, "load": load,
                      "unit": row.get("unit", "unknown"), "utilization": util,
                      "state": state, "source_ref": row.get("source_ref", "missing"),
                      "provenance": row.get("provenance")})
    edges = []
    for src_id, src in modules.items():
        src_types = {p.get("type") for p in (src.get("ports") or [])
                     if p.get("direction") == "out"}
        for dst_id, dst in modules.items():
            if src_id == dst_id:
                continue
            if any(p.get("type") in src_types for p in (dst.get("ports") or [])
                   if p.get("direction") == "in"):
                edges.append({"from": src_id, "to": dst_id, "kind": "flow"})
    by_module = {i["module"]: i for i in items}
    for e in edges:
        s = by_module.get(e["from"])
        d = by_module.get(e["to"])
        if s and d and s["state"] in ("over", "upstream_pressure") and d["state"] in ("ok", "near"):
            d["state"] = "upstream_pressure"
    ranked = sorted(items, key=lambda i: (i["utilization"] == "unknown",
                                          -(i["utilization"] if isinstance(i["utilization"], (int, float)) else 0)))
    numeric = [i for i in items if isinstance(i["utilization"], (int, float))]
    return {"schema": "capacity-simulation/1", "model_digest": md,
            "pressure_result": "computed" if numeric else "not_run",
            "capacity": "declared" if numeric else "unknown",
            "load": "declared" if numeric else "unknown",
            "items": items, "edges": edges,
            "ranking": [i["module"] for i in ranked],
            "first_to_saturate": ranked[0]["module"] if numeric and ranked else "unknown",
            "unknowns": [i["module"] for i in items if i["state"] == "unknown"],
            "note": "沒有真實 capacity/load 就不標綠；注入數值才可模擬。"}


def capacity_report(md: str) -> dict:
    design = load(DESIGN)
    decl = load_capacity_declarations(design, md)
    want_decl = compute_capacity_declarations(design, _load_build_loop(), md)
    want_profile = build_capacity_profile(design, decl, md)
    want_sim = simulate_capacity(design, want_profile, md)
    errors = []
    p_decl = ROOT / CAPACITY_DECLARATIONS
    if p_decl.is_file() and json.loads(p_decl.read_text(encoding="utf-8")) != want_decl:
        errors.append("容量宣告與可核實來源不同代（capacity/load 必須由 "
                      "capacity --apply 實算，不得手填）")
    for rel, obj in ((CAPACITY_PROFILE, want_profile), (CAPACITY_SIMULATION, want_sim)):
        p = ROOT / rel
        if not p.is_file():
            errors.append(f"容量投影缺失：{rel.as_posix()}")
        elif json.loads(p.read_text(encoding="utf-8")) != obj:
            errors.append(f"容量投影漂移：{rel.as_posix()}")
    return {"exists": not errors, "ok": not errors, "errors": errors,
            "pressure_result": want_sim["pressure_result"],
            "unknowns": len(want_sim["unknowns"])}


def load_execution_inputs() -> dict:
    """投影規則檔（只宣告來源與規則，不存值）；缺檔時回空字典，由 execution_report 報錯。"""
    p = ROOT / EXECUTION_INPUTS
    if not p.is_file():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def design_source_refs(design: dict) -> dict:
    refs = {}
    for key in ("capabilities", "module_groups", "rules", "test_intents"):
        for x in design.get(key) or []:
            if x.get("id"):
                refs[x["id"]] = x.get("source_ref") or ""
    return refs


def project_phase_goals(nid: str, source_ref: str, charter: dict, inputs: dict) -> list:
    """依 execution_inputs.phase_goals 的規則，把 success_criteria 投影成 phase_goals。"""
    spec = inputs.get("phase_goals") or {}
    fields = [f for f in (spec.get("fields") or
                          ["id", "metric", "target", "how_to_measure", "source_ref"])
              if f != "source_ref"]
    criteria = {c.get("id"): c for c in (charter.get("success_criteria") or []) if c.get("id")}
    selected: list = []
    if nid == charter.get("id"):
        selected = list(criteria.values())                      # PG-1
    elif nid in criteria:
        selected = [criteria[nid]]                              # PG-2
    else:                                                       # PG-3
        path, sep, frag = str(source_ref or "").partition("#")
        if sep and path == CHARTER.as_posix() and frag.startswith("success_criteria."):
            cid = frag.split(".", 1)[1]
            if cid in criteria:
                selected = [criteria[cid]]
    rows = []
    for c in selected:
        row = {f: c.get(f) for f in fields}
        row["source_ref"] = f"{CHARTER.as_posix()}#success_criteria.{c.get('id')}"
        rows.append(row)
    return rows


def project_issue_refs(nid: str, inputs: dict, work_items: list) -> list:
    """只認 execution_inputs.issue_bindings 裡「存在於帳本 work_items」的 id；湊數的不算。"""
    known = {w.get("id") for w in work_items if w.get("id")}
    out = []
    for b in (inputs.get("issue_bindings") or {}).get("bindings") or []:
        if isinstance(b, dict) and b.get("node_id") == nid and b.get("issue_id") in known:
            out.append(b["issue_id"])
    return out


HEALTH_NOTE = ("health 由證據派生，不手填；目前用整份 project 測試報告的結論，"
               "尚無節點級用例映射（見 health_basis）。")


def report_overall() -> str | None:
    p = ROOT / "governance/test_report.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("overall")
    except (OSError, json.JSONDecodeError):
        return None


def stale_evidence(loop: dict) -> set[str]:
    """build_loop 記的摘要與現行檔案不符（或無法重算）的證據 id。"""
    known = evidence_artifacts()
    recorded = loop.get("evidence") or {}
    stale = set()
    for ev_id in set(known) | set(recorded):
        want = {a.as_posix(): sha256_file(a) for a in known.get(ev_id, ())}
        if not want or (recorded.get(ev_id) or {}).get("artifacts") != want:
            stale.add(ev_id)
    return stale


def node_health(lifecycle: str, refs: list, overall: str | None, stale: set,
                tier: str | None) -> tuple[str, str]:
    """單一節點的 (health, health_basis)；health ∈ ok／warn／fail／unknown。"""
    if refs:
        if stale & set(refs):
            return "fail", "stale-evidence"
        if overall != "pass":
            return "fail", "project-report"
        if lifecycle == "accepted":
            return "ok", "project-report"
        return "warn", "unaccepted-evidence"
    if tier == "declared":
        return "warn", "declared-only"
    return "unknown", "no-evidence"


def build_execution_overlays(md: str) -> dict:
    """本體只宣告槽位；此檔由執行模型持有值，用 ID 指回權威源。"""
    design = load(DESIGN)
    charter = load(CHARTER)
    loop = _load_build_loop()
    ledger = {}
    if (ROOT / "governance/DECISION_LEDGER.json").is_file():
        ledger = json.loads((ROOT / "governance/DECISION_LEDGER.json").read_text(encoding="utf-8"))
    work_items = ledger.get("work_items") or []
    cap_decl = load_capacity_declarations(design, md)
    inputs = load_execution_inputs()
    src_refs = design_source_refs(design)
    node_ids = [charter.get("id")] + [charter_sc.get("id") for charter_sc in
                                       (charter.get("success_criteria") or [])]
    for kind, key in (("capability", "capabilities"), ("module", "module_groups"),
                      ("rule", "rules"), ("test_intent", "test_intents")):
        node_ids += [x.get("id") for x in (design.get(key) or []) if x.get("id")]
    node_ids = [n for n in node_ids if n]
    overall, stale = report_overall(), stale_evidence(loop)
    tiers = {c.get("id"): c.get("evidence_tier") for c in design.get("capabilities") or []}
    rows = []
    for nid in node_ids:
        lifecycle, evidence = "unknown", []
        for item in (loop.get("items") or []) + (loop.get("test_intents") or []):
            if item.get("node") == nid:
                lifecycle = item.get("state", "unknown")
                if item.get("evidence"):
                    evidence.append(item["evidence"])
        refs = [w.get("id") for w in work_items
                if w.get("scope") == nid or
                nid in [r.get("value") for r in (w.get("refs") or []) if isinstance(r, dict)]]
        issue_refs = project_issue_refs(nid, inputs, work_items)
        health, basis = node_health(lifecycle, evidence, overall, stale, tiers.get(nid))
        rows.append({"node_id": nid, "lifecycle": lifecycle, "issue_refs": issue_refs,
                     "phase_goals": project_phase_goals(nid, src_refs.get(nid, ""),
                                                        charter, inputs),
                     "work_item_refs": refs, "evidence_refs": evidence,
                     "owner_approval": None,
                     "capacity": (cap_decl.get("items") or {}).get(nid, {}).get("capacity", "unknown"),
                     "health": health, "health_basis": basis,
                     "last_event_ref": None,
                     "source_refs": {"lifecycle": BUILD_LOOP.as_posix(),
                                      "issues": "governance/DECISION_LEDGER.json#work_items",
                                      "issue_bindings": f"{EXECUTION_INPUTS.as_posix()}#issue_bindings",
                                      "work_items": "governance/DECISION_LEDGER.json#work_items",
                                      "phase_goals": f"{EXECUTION_INPUTS.as_posix()}#phase_goals",
                                      "capacity": CAPACITY_DECLARATIONS.as_posix(),
                                      "health": "governance/test_report.json#overall＋"
                                                f"{BUILD_LOOP.as_posix()}#evidence"}})
    return {"schema": "execution-overlays/1", "model_digest": md,
            "execution_digest": digest({"loop": loop, "work_items": work_items,
                                         "capacity": cap_decl.get("items") or {},
                                         "execution_inputs": inputs,
                                         "health_inputs": {"report_overall": overall,
                                                           "stale": sorted(stale)}}),
            "health_note": HEALTH_NOTE,
            "human_owned": True, "state": "draft", "read_only": False,
            "slot_ref": f"{ONTO_PROJECTION.as_posix()}#execution_slots",
            "last_decision": next(
                ({"event_ref": e.get("id"), "approved_by": (e.get("changes") or {}).get("approved_by"),
                  "reason": (e.get("changes") or {}).get("reason")}
                 for e in reversed((ledger.get("history") or {}).get("events") or [])
                 if e.get("type") == "decision_write"), None),
            "items": rows}


def render_execution_validation(projection: dict, overlay: dict, md: str) -> str:
    """給人做使用驗證的清單：只列可親自試的點，不代替人簽核。"""
    unfilled = [i["node_id"] for i in overlay["items"] if i["lifecycle"] == "unknown"]
    with_issues = [i["node_id"] for i in overlay["items"] if i["issue_refs"]]
    no_goals = [i["node_id"] for i in overlay["items"] if not i["phase_goals"]]
    return (f"# 執行覆蓋層使用驗證清單\n\n"
            f"> model_digest `{md}`；本清單由模型生成，验证結果由人填，不由工具代簽。\n\n"
            f"1. 生命週期：`{', '.join(unfilled[:6]) or '無'}` 仍 unknown——是否與你認知一致？\n"
            f"2. 議題綁定：`{', '.join(with_issues[:6]) or '無'}` 有 issue_refs——點開是否真能到工作項？\n"
            f"3. 階段目標：`{', '.join(no_goals[:6]) or '無'}` 無 phase_goals——應掛哪一條判準？\n"
            f"4. 容量：`python3 scripts/system_model.py simulate --json` 是否仍 not_run？\n"
            f"5. 人讀摘要：`python3 scripts/system_model.py diagnose --summary` 8 行是否夠判輕重？\n"
            f"6. 覽圖：`verification/generated/V9_ONTOLOGY.html` 是否看得懂槽位與值？\n")


def execution_report(md: str) -> dict:
    p = ROOT / EXECUTION_OVERLAYS
    if not p.is_file():
        return {"exists": False, "ok": False, "errors": ["execution_overlays 尚未建立"]}
    try:
        disk = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {"exists": True, "ok": False, "errors": [f"execution_overlays 無效：{exc}"]}
    want = build_execution_overlays(md)
    errors = []
    if not (ROOT / EXECUTION_INPUTS).is_file():
        errors.append(f"執行輸入規則檔缺失：{EXECUTION_INPUTS.as_posix()}")
    if disk != want:
        # 兩種不同代要分開講：節點值真的變了（要人重看），還是只有 execution_digest
        # 漂移（執行源改了覆蓋層沒用到的欄位，例如 work_items.closed_at）。後者仍是
        # 不同代——覆蓋層必須由正規流程重生成，不得手改——但訊息要讓人知道值沒變。
        values_same = (disk.get("items") == want["items"]
                       and disk.get("model_digest") == want["model_digest"])
        errors.append("execution_overlays 與模型／執行源不同代"
                      + ("（節點值未變，僅 execution_digest 漂移："
                         "執行源有覆蓋層未使用的欄位變更）" if values_same else ""))
    return {"exists": True, "ok": not errors, "errors": errors,
            "nodes": len(want["items"]),
            "unfilled": sum(1 for i in want["items"] if i["lifecycle"] == "unknown"),
            "exit_met": not errors}


def sha256_file(rel: Path) -> str:
    p = ROOT / rel
    if not p.is_file():
        return "missing"
    return "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest()


def chain_nodes(design: dict) -> dict:
    """M2 的真實鏈：目標→能力→模組→測試意圖→證據。"""
    caps = {c.get("id") for c in design.get("capabilities") or []}
    mods = {g.get("id") for g in design.get("module_groups") or []}
    tests = {t.get("id") for t in design.get("test_intents") or []}
    return {"goal": design.get("goal_ref", {}).get("id"),
            "capability": "CAP-VIEW-GEN" if "CAP-VIEW-GEN" in caps else None,
            "module": "MOD-VIEW" if "MOD-VIEW" in mods else None,
            "test_intent": "TI-03" if "TI-03" in tests else None,
            "evidence": "EV-VIEW"}


def evidence_artifacts() -> dict:
    """證據只認可重算的檔案摘要，不存第二次事實。"""
    return {
        "EV-GOAL": (CHARTER,),
        "EV-CAP": (DESIGN,),
        "EV-MOD": (V1_CAPABILITIES, V5_FLOW, V7_STATE),
        "EV-TEST": (V5_FLOW, BUILD_TEST),
        "EV-VIEW": (V7_STATE,),
        "TI-EV-01": (CHARTER, V1_CAPABILITIES),
        "TI-EV-02": (DESIGN, V5_FLOW),
        "TI-EV-03": (V5_FLOW, BUILD_TEST),
        "TI-EV-04": (DIAG_SNAPSHOT,),
    }


def build_loop_report(charter: dict, design: dict, md: str) -> dict:
    """唯讀核對施工閉環：摘要可重算、狀態不可自封、accept 需批准人。"""
    errors: list[str] = []
    p = ROOT / BUILD_LOOP
    if not p.is_file():
        return {"exists": False, "ok": False, "errors": ["build_loop 尚未建立"]}
    try:
        loop = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"exists": True, "ok": False, "errors": [f"build_loop 無效：{exc}"]}
    if loop.get("schema") != "system-model-build-loop/1":
        errors.append("build_loop.schema 非 system-model-build-loop/1")
    if loop.get("model_digest") != md:
        errors.append("build_loop.model_digest 與模型不同代")
    nodes = chain_nodes(design)
    if loop.get("chain") != nodes:
        errors.append("build_loop.chain 與圖紙節點不符")
    items = loop.get("items") or []
    if {i.get("id") for i in items} != set(CHAIN_ITEM_IDS.values()):
        errors.append("build_loop.items 不是五節點真實鏈")
    evidence = loop.get("evidence") or {}
    for ev_id, artifacts in evidence_artifacts().items():
        want = {a.as_posix(): sha256_file(a) for a in artifacts}
        got = evidence.get(ev_id, {}).get("artifacts") if isinstance(evidence.get(ev_id), dict) else None
        if got != want:
            errors.append(f"build_loop 證據摘要失配：{ev_id}")
    for item in items:
        iid, state = item.get("id"), item.get("state")
        if state not in ("planned", "executed", "accepted"):
            errors.append(f"build_loop {iid} state 非法：{state}")
        if state == "accepted" and (not item.get("accepted_by") or not item.get("accepted_at")):
            errors.append(f"build_loop {iid} accepted 缺批准人／時間")
    accepted = sum(1 for i in items if i.get("state") == "accepted")

    all_ti = {t.get("id") for t in design.get("test_intents") or []}
    tis = loop.get("test_intents") or []
    if {t.get("id") for t in tis} != all_ti:
        errors.append("build_loop.test_intents 未覆蓋全部測試意圖")
    for ti in tis:
        tid, state = ti.get("id"), ti.get("state")
        if state not in ("planned", "executed", "accepted"):
            errors.append(f"build_loop {tid} state 非法：{state}")
        if state == "accepted" and (not ti.get("accepted_by") or not ti.get("accepted_at")):
            errors.append(f"build_loop {tid} accepted 缺批准人／時間")
        if ti.get("evidence") != TI_EVIDENCE.get(tid):
            errors.append(f"build_loop {tid} evidence 綁定錯：{ti.get('evidence')}")
    tests_accepted = sum(1 for t in tis if t.get("state") == "accepted")
    return {"exists": True, "ok": not errors, "errors": errors,
            "accepted": accepted, "total": len(items),
            "tests_accepted": tests_accepted, "tests_total": len(all_ti),
            "all_tests_accepted": tests_accepted == len(all_ti) == 4,
            "exit_met": (not errors and accepted == len(items) == 5 and
                         tests_accepted == len(all_ti) == 4)}


def diagnose() -> dict:
    """M3 診斷：可達性／孤端口／覆蓋缺口；缺容量資料就標 unknown，不加壓。"""
    charter, design = load(CHARTER), load(DESIGN)
    report = check()
    md = report["model_digest"]
    caps = design.get("capabilities") or []
    groups = design.get("module_groups") or []
    tests = design.get("test_intents") or []
    cap_ids = {c.get("id") for c in caps}
    out_ports = [p for g in groups for p in (g.get("ports") or []) if p.get("direction") == "out"]
    in_ports = [p for g in groups for p in (g.get("ports") or []) if p.get("direction") == "in"]

    reachable_caps = {c.get("id") for c in caps
                      if source_ref_ok(c.get("source_ref"), charter)}
    reachable = {g.get("id") for g in groups
                 if any(cid in reachable_caps for cid in (g.get("realizes") or []))}
    changed = True
    while changed:
        changed = False
        for g in groups:
            if g.get("id") in reachable:
                continue
            types = {p.get("type") for p in (g.get("ports") or [])}
            for rid in list(reachable):
                rg = next((x for x in groups if x.get("id") == rid), None)
                if rg and any(p.get("type") in types for p in (rg.get("ports") or [])):
                    reachable.add(g.get("id"))
                    changed = True
                    break
    reachable_mods = reachable
    reachable_tests = {t.get("id") for t in tests if t.get("for") in reachable_caps}
    loop_path = ROOT / BUILD_LOOP
    loop = json.loads(loop_path.read_text(encoding="utf-8")) if loop_path.is_file() else {}
    chain = loop.get("chain") or chain_nodes(design)
    evidence_reachable = bool(chain.get("evidence")) and all(
        (chain.get(k) in reachable_caps or chain.get(k) in reachable_mods or
         chain.get(k) in reachable_tests or chain.get(k) == chain.get("goal"))
        for k in ("goal", "capability", "module", "test_intent"))

    orphan_out = [p.get("id") for p in out_ports
                  if not any(i.get("type") == p.get("type") for i in in_ports)]
    orphan_in = [p.get("id") for p in in_ports
                 if not any(o.get("type") == p.get("type") for o in out_ports)]
    dangling_realizes = [f"{g.get('id')}→{cid}" for g in groups
                         for cid in (g.get("realizes") or []) if cid not in cap_ids]
    dangling_tests = [t.get("id") for t in tests if t.get("for") not in cap_ids]
    terminal = [g.get("id") for g in groups
                if not any(p.get("direction") == "out" for p in (g.get("ports") or []))]
    caps_without_module = sorted(cap_ids - {cid for g in groups for cid in (g.get("realizes") or [])})
    caps_without_test = sorted(cap_ids - {t.get("for") for t in tests})
    modules_without_port = [g.get("id") for g in groups if not (g.get("ports") or [])]
    gaps = {"orphan_out": orphan_out, "orphan_in": orphan_in,
            "dangling_realizes": dangling_realizes, "dangling_tests": dangling_tests,
            "terminal_modules": terminal, "caps_without_module": caps_without_module,
            "caps_without_test": caps_without_test,
            "modules_without_port": modules_without_port,
            "unmapped_rules": unmapped_rules()}
    capacity_profile = (json.loads((ROOT / CAPACITY_PROFILE).read_text(encoding="utf-8"))
                        if (ROOT / CAPACITY_PROFILE).is_file() else
                        build_capacity_profile(design, load_capacity_declarations(design, md), md))
    sim = simulate_capacity(design, capacity_profile, md)
    gaps["capacity_unknown_modules"] = sim["unknowns"]
    rb = registry_bridge_report(report["model_digest"])
    if rb["exists"]:
        reg = load(REGISTRY)
        bridge_expected = build_registry_bridge(reg, report["model_digest"])
        gaps["registry_modules_without_caps"] = [
            m["id"] for m in bridge_expected["modules"]
            if not any(c.get("module") == m["id"] for c in bridge_expected["caps"])]
        gaps["registry_caps_without_impl_or_tests"] = [
            c["id"] for c in bridge_expected["caps"]
            if not c.get("impl") or not c.get("tests")]
    onto_r = ontology_report(report["model_digest"])
    if onto_r["exists"]:
        proj = build_ontology_projection(report["model_digest"])
        gaps["ontology_missing_types"] = [t["id"] for t in proj["missing_types"]]
    ge_r = edges_report(report["model_digest"])
    if ge_r["exists"]:
        edges_expected = build_governance_edges(report["model_digest"])
        gaps["missing_products"] = edges_expected["gaps"]["missing_products"]
    ex_r = execution_report(md)
    if ex_r["exists"]:
        overlay_expected = build_execution_overlays(md)
        gaps["execution_unfilled_nodes"] = [i["node_id"] for i in overlay_expected["items"]
                                             if i["lifecycle"] == "unknown"]
    return {
        "schema": "system-model-diagnose/1",
        "model_digest": report["model_digest"],
        "reachability": {"goal": chain_nodes(design).get("goal"),
                          "capabilities": sorted(reachable_caps),
                          "modules": sorted(reachable),
                          "test_intents": sorted(reachable_tests),
                          "evidence_reachable": evidence_reachable},
        "orphan_ports": orphan_out + orphan_in,
        "dangling": dangling_realizes + dangling_tests,
        "registry_bridge": {k: rb.get(k) for k in ("exists", "ok", "modules", "caps", "exit_met")},
        "ontology_projection": {k: onto_r.get(k) for k in ("exists", "ok", "defined", "sourced",
                                                             "missing", "unsourced_ratio",
                                                             "exit_met")},
        "governance_edges": {k: ge_r.get(k) for k in ("exists", "ok", "rules", "products",
                                                      "unmapped_rules", "missing_products", "exit_met")},
        # 不记覆盖层的 ok／exit_met：本快照的哈希是证据 TI-EV-04，覆盖层又依赖证据是否过期，
        # 记了就自指——绑定的是过渡态，下一次重写即失配。同代与否只由 check() 判。
        "execution_overlays": {k: ex_r.get(k) for k in ("exists", "nodes", "unfilled")},
        "gaps": gaps,
        "unknowns": {"capacity": sim["capacity"], "load": sim["load"],
                      "pressure_result": sim["pressure_result"],
                      "reason": "RUL-NO-PRESSURE：缺 capacity/load 資料就不標綠；有宣告才模擬",
                      "first_to_saturate": sim["first_to_saturate"]},
        "status": "gaps_found" if any(gaps.values()) else "clear",
        "ok": True,  # 工具執行成功；不代表系統無缺口
    }


def write_diag_snapshot(diag: dict) -> None:
    """固化診斷快照。它是證據 TI-EV-04，所以不收由驗收結果推得的值。

    first_to_saturate 依容量負載排序，負載＝已驗收節點數：留著的話，驗收本身就會
    改掉被驗收的證據。即時的 diagnose 輸出仍有這一欄。
    """
    kept = {**diag, "unknowns": {k: v for k, v in diag["unknowns"].items()
                                 if k != "first_to_saturate"}}
    (ROOT / DIAG_SNAPSHOT).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / DIAG_SNAPSHOT).write_text(json.dumps(kept, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")


def source_ref_ok(ref: object, charter: dict) -> bool:
    """source_ref 只能指向人批准的 charter 內部路徑，或明確 unsourced。"""
    if ref == "unsourced" or (isinstance(ref, str) and ref.startswith("unsourced:")):
        return True
    if not isinstance(ref, str):
        return False
    path, sep, frag = ref.partition("#")
    if not sep or path != CHARTER.as_posix() or not frag:
        return False
    obj: object = charter
    for part in frag.split("."):
        if isinstance(obj, list):
            obj = next((x for x in obj if isinstance(x, dict) and x.get("id") == part), None)
        elif isinstance(obj, dict):
            obj = obj.get(part)
        else:
            return False
        if obj is None:
            return False
    return True


def check() -> dict:
    charter, design = load(CHARTER), load(DESIGN)
    errors: list[str] = []
    warnings: list[str] = []

    # 立項：必填與可量測判準
    for key in ("schema", "id", "title", "problem", "scope", "assumptions",
                "success_criteria", "abandon_condition", "approval"):
        if not charter.get(key):
            errors.append(f"charter 缺 {key}")
    if charter.get("state") not in ("signed", "approved"):
        errors.append(f"charter.state 非 signed/approved：{charter.get('state')}")
    for key in ("in", "out"):
        if not (charter.get("scope") or {}).get(key):
            errors.append(f"charter.scope.{key} 為空")
    sc = charter.get("success_criteria") or []
    if not sc:
        errors.append("charter.success_criteria 為空")
    for c in sc:
        if not c.get("metric") or not c.get("target") or not c.get("how_to_measure"):
            errors.append(f"charter 判準 {c.get('id')} 缺 metric/target/how_to_measure")

    # 圖紙：綁定、ID 唯一、source_ref、端口配對
    cd = digest(charter)
    md = model_digest(charter, design)
    ref = design.get("goal_ref") or {}
    if ref.get("digest") != cd:
        errors.append(f"blueprint.goal_ref.digest 未綁定：{ref.get('digest')} != {cd}")
    if ref.get("id") != charter.get("id"):
        errors.append("blueprint.goal_ref.id 與 charter.id 不符")
    if design.get("state") == "approved" and design.get("provenance") == "ai-inferred":
        errors.append("RUL-HUMAN-REVIEW：ai-inferred 圖紙不得直接 approved")
    if design.get("state") == "reviewed":
        rv = design.get("review") or {}
        if design.get("provenance") == "ai-inferred":
            errors.append("RUL-HUMAN-REVIEW：reviewed 圖紙不得仍標 ai-inferred")
        for key in ("reviewed_by", "at", "findings"):
            if not rv.get(key):
                errors.append(f"reviewed 圖紙缺 review.{key}")

    ids: set[str] = set()
    groups = design.get("module_groups") or []

    def uniq(item: dict, kind: str):
        i = item.get("id")
        if not i:
            errors.append(f"{kind} 缺 id")
        elif i in ids:
            errors.append(f"{kind} id 重複：{i}")
        else:
            ids.add(i)

    for c in design.get("capabilities") or []:
        uniq(c, "capability")
    for g in groups:
        uniq(g, "module_group")
        for port in g.get("ports") or []:
            if port.get("id") not in ids:
                ids.add(port["id"])
            if port.get("direction") not in ("in", "out"):
                errors.append(f"port {port.get('id')} direction 非法")
            if not port.get("type"):
                errors.append(f"port {port.get('id')} 缺 type")
            if not (port.get("provides") or port.get("requires")):
                warnings.append(f"port {port.get('id')} 未綁 capability")

    # M0 出口：每個節點都能答「型別／狀態／source_ref／指標（或 unknown）」
    for kind, item in iter_nodes(design):
        who = f"{kind} {item.get('id')}"
        for field in ("state", "source_ref", "metric"):
            if not item.get(field):
                errors.append(f"{who} 缺 {field}（應填值、unknown 或 unsourced）")
        sr = item.get("source_ref")
        if sr and (sr == DESIGN.as_posix() or sr == DESIGN.name):
            errors.append(f"{who} 的 source_ref 自指圖紙，無上游背書")
        elif sr and not source_ref_ok(sr, charter):
            errors.append(f"{who} 的 source_ref 無法解析到 charter：{sr}")

    caps = {c.get("id") for c in design.get("capabilities") or []}
    provides = [p for g in groups for p in (g.get("ports") or []) if p.get("direction") == "out"]
    requires = [p for g in groups for p in (g.get("ports") or []) if p.get("direction") == "in"]
    for p in provides:
        match = [r for r in requires if r.get("type") == p.get("type")]
        if not match:
            errors.append(f"孤端口（out 無 in 配對）：{p.get('id')} type={p.get('type')}")
        elif p.get("provides") not in caps:
            errors.append(f"端口 {p.get('id')} provides 未宣告能力：{p.get('provides')}")
        elif any(r.get("requires") != p.get("provides") for r in match):
            errors.append(f"端口語意錯配：{p.get('id')} provides={p.get('provides')} "
                          f"但 {match[0].get('id')} requires={match[0].get('requires')}")
    for r in requires:
        if not any(p.get("type") == r.get("type") for p in provides):
            errors.append(f"孤端口（in 無 out 配對）：{r.get('id')} type={r.get('type')}")
        elif r.get("requires") not in caps:
            errors.append(f"端口 {r.get('id')} requires 未宣告能力：{r.get('requires')}")

    # 可達性：所有 module 的 realizes 必須指向已宣告能力
    for g in groups:
        for cap_id in g.get("realizes") or []:
            if cap_id not in caps:
                errors.append(f"{g.get('id')} realizes 懸空：{cap_id}")
    for ti in design.get("test_intents") or []:
        if ti.get("for") not in caps:
            errors.append(f"test_intent {ti.get('id')} 指向不存在能力 {ti.get('for')}")

    for r in design.get("rules") or []:
        if not r.get("title"):
            errors.append(f"rule {r.get('id')} 缺 title")
    for rid in unmapped_rules():
        errors.append(f"規則 {rid} 的 checked_by 落點缺失或不存在")

    model_ok = not errors
    # M1 出口：五張圖必須由同一 model_digest 重生成；手改或模型變動即漂移。
    for path, content in rendered_views(charter, design, md, list(errors)):
        p = ROOT / path
        if not p.is_file():
            errors.append(f"視圖缺失：{path.as_posix()}")
        elif p.read_text(encoding="utf-8") != content:
            errors.append(f"視圖漂移（手改或模型已變）：{path.as_posix()}")

    bl = build_loop_report(charter, design, md)
    if bl["exists"]:
        errors.extend(bl["errors"])
    else:
        warnings.append("build_loop 尚未建立（M2 未開始）")

    sc = scene_report(charter, design, md)
    if sc["exists"]:
        errors.extend(sc["errors"])
    else:
        warnings.append("scene 尚未建立（M4 未開始）")

    rb = registry_bridge_report(md)
    if rb["exists"]:
        errors.extend(rb["errors"])
    else:
        warnings.append("registry_bridge 尚未建立（既有 22 能力未接入）")

    onto = ontology_report(md)
    if onto["exists"]:
        errors.extend(onto["errors"])
    else:
        warnings.append("ontology_projection 尚未建立（本體型別未接入）")

    ge = edges_report(md)
    if ge["exists"]:
        errors.extend(ge["errors"])
    else:
        warnings.append("governance_edges 尚未建立（R1–R13／19 產物未綁）")

    ex = execution_report(md)
    if ex["exists"]:
        errors.extend(ex["errors"])
    else:
        warnings.append("execution_overlays 尚未建立（執行槽位未填）")

    pv = products_report(md)
    if not pv["exists"]:
        warnings.append("六項缺失產物投影尚未建立")
    else:
        errors.extend(pv["errors"])

    cap_r = capacity_report(md)
    if not cap_r["exists"]:
        errors.extend(cap_r["errors"])

    return {
        "schema": "system-model-check/1",
        "charter_digest": cd,
        "design_digest": digest(design),
        "model_digest": md,
        "model_ok": model_ok,
        "views_checked": len(VIEWS),
        "dedicated_views": [p.as_posix() for p in DEDICATED_VIEWS],
        "build_loop": {k: bl.get(k) for k in ("exists", "ok", "accepted", "total",
                                               "tests_accepted", "tests_total",
                                               "all_tests_accepted", "exit_met")},
        "scene": {k: sc.get(k) for k in ("exists", "ok", "nodes", "edges", "exit_met")},
        "registry_bridge": {k: rb.get(k) for k in ("exists", "ok", "modules", "caps", "exit_met")},
        "ontology_projection": {k: onto.get(k) for k in ("exists", "ok", "defined", "sourced",
                                                          "missing", "unsourced_ratio",
                                                          "exit_met")},
        "governance_edges": {k: ge.get(k) for k in ("exists", "ok", "rules", "products",
                                                    "unmapped_rules", "missing_products", "exit_met")},
        "execution_overlays": {k: ex.get(k) for k in ("exists", "ok", "nodes", "unfilled", "exit_met")},
        "product_views": {k: pv.get(k) for k in ("exists", "ok", "files", "drifted", "exit_met")},
        "capacity": {k: cap_r.get(k) for k in ("exists", "ok", "pressure_result", "unknowns")},
        "counts": {
            "capabilities": len(design.get("capabilities") or []),
            "module_groups": len(groups),
            "ports": len(provides) + len(requires),
            "rules": len(design.get("rules") or []),
            "test_intents": len(design.get("test_intents") or []),
        },
        "errors": errors,
        "warnings": warnings,
        "ok": not errors,
    }


def esc(v: object) -> str:
    return html.escape(str(v), quote=True)


def page(title: str, model_digest: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<title>{esc(title)}</title>
<style>
:root {{ --ink:#1b1f24; --muted:#5b6570; --goal:#2f6f9f; --cap:#3a8f6b; --mod:#8a6bb0; --port:#c98a2b; --bad:#c0392b; }}
body {{ margin:0; background:#f6f8fa; color:var(--ink); font-family:system-ui,-apple-system,"Noto Sans TC",sans-serif; }}
.canvas {{ width:1600px; height:900px; margin:24px auto; background:#fff; border:1px solid #d7dde3; position:relative; box-shadow:0 2px 10px #0001; }}
h1 {{ font-size:24px; margin:18px 24px 4px; }}
.meta {{ margin:0 24px 12px; color:var(--muted); font-size:13px; }}
.legend {{ position:absolute; left:24px; bottom:18px; font-size:13px; color:var(--muted); }}
.legend span {{ display:inline-block; width:12px; height:12px; margin:0 4px 0 14px; border-radius:2px; }}
</style></head><body>
<div class="canvas"><h1>{esc(title)}</h1>
<p class="meta">model_digest <code>{esc(model_digest)}</code> · 本檔由模型生成，禁止手改 · 單檔無外部依賴</p>
{body}
<div class="legend">圖例 <span style="background:var(--goal)"></span>目標 <span style="background:var(--cap)"></span>能力 <span style="background:var(--mod)"></span>模組 <span style="background:var(--port)"></span>端口 <span style="background:var(--bad)"></span>異常<br>
形狀：矩形＝功能元件／圓角＝有狀態／菱形＝判斷；實線＝資料流，虛線＝依賴／控制。</div>
</div></body></html>
"""


def box(x: int, y: int, w: int, h: int, label: str, kind: str, state: str = "") -> str:
    color = {"goal": "#2f6f9f", "cap": "#3a8f6b", "mod": "#8a6bb0",
             "port": "#c98a2b", "bad": "#c0392b"}.get(kind, "#5b6570")
    radius = "10px" if state else "2px"
    return (f'<div style="position:absolute;left:{x}px;top:{y}px;width:{w}px;height:{h}px;'
            f'border:2px solid {color};border-radius:{radius};background:#fff;padding:8px;'
            f'box-sizing:border-box;font-size:13px;overflow:hidden"><b>{esc(label)}</b>'
            + (f'<div style="color:{color};font-size:11px">{esc(state)}</div>' if state else "")
            + "</div>")


def render_charter(c: dict, md: str) -> str:
    rows = []
    rows.append(box(620, 180, 360, 110, c["title"], "goal", c.get("state", "")))
    for i, s in enumerate((c.get("scope") or {}).get("in") or []):
        rows.append(box(80, 160 + i * 58, 430, 48, "IN · " + s, "cap"))
    for i, s in enumerate((c.get("scope") or {}).get("out") or []):
        rows.append(box(1090, 160 + i * 58, 430, 48, "OUT · " + s, "bad"))
    for i, sc in enumerate(c.get("success_criteria") or []):
        rows.append(box(80, 500 + i * 58, 680, 48,
                        f"{sc.get('id')} · {sc.get('metric')} → {sc.get('target')}", "cap"))
    for i, a in enumerate(c.get("assumptions") or []):
        rows.append(box(820, 500 + i * 58, 700, 48, "假設 · " + a, "port"))
    rows.append(box(820, 760, 700, 60, "放棄條件 · " + c.get("abandon_condition", ""), "bad"))
    return page("立項圖 · " + c.get("title", ""), md, "\n".join(rows))


def render_design(d: dict, md: str, errors: list[str]) -> str:
    rows = []
    caps = d.get("capabilities") or []
    for i, c in enumerate(caps):
        rows.append(box(80, 150 + i * 74, 380, 62, f"{c.get('id')} · {c.get('name')}",
                        "cap", c.get("state", "")))
    for i, g in enumerate(d.get("module_groups") or []):
        y = 150 + i * 120
        rows.append(box(560, y, 420, 100,
                        f"{g.get('id')} · {g.get('name')} → {','.join(g.get('realizes') or [])}",
                        "mod", "designed"))
        for j, p in enumerate(g.get("ports") or []):
            rows.append(box(1040, y + j * 46, 480, 40,
                            f"{p.get('id')} [{p.get('direction')}] {p.get('type')}", "port"))
    for i, r in enumerate(d.get("rules") or []):
        rows.append(box(80, 500 + i * 52, 700, 44,
                        f"{r.get('id')} · {r.get('title')}", "goal"))
    for i, e in enumerate(errors[:4]):
        rows.append(box(820, 600 + i * 52, 700, 44, "診斷 · " + e, "bad"))
    return page("圖紙設計圖 · " + d.get("id", ""), md, "\n".join(rows))


def svg_wires(lines) -> str:
    """Inline SVG：無外部依賴；實線＝資料流、虛線＝依賴。"""
    parts = []
    for x1, y1, x2, y2, color, label, dashed in lines:
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        parts.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
                     f'stroke="{color}" stroke-width="2"{dash}/>')
        if label:
            parts.append(f'<text x="{(x1 + x2) / 2:.0f}" y="{(y1 + y2) / 2 - 7:.0f}" '
                         f'fill="{color}" font-size="11">{esc(label)}</text>')
    return ('<svg width="1600" height="900" style="position:absolute;left:0;top:0;'
            'pointer-events:none">' + "".join(parts) + "</svg>")


def render_capabilities(d: dict, md: str) -> str:
    caps = d.get("capabilities") or []
    groups = d.get("module_groups") or []
    rows = [box(80, 120, 330, 90, "GOAL · " + str(d.get("goal_ref", {}).get("id", "")),
                "goal", "signed")]
    wires = []
    for i, c in enumerate(caps):
        y = 120 + i * 96
        rows.append(box(470, y, 390, 76, f"{c.get('id')} · {c.get('name')}",
                        "cap", c.get("state", "unknown")))
        wires.append((410, 165, 470, y + 38, "#3a8f6b", "", False))
    for i, g in enumerate(groups):
        y = 120 + i * 116
        rows.append(box(940, y, 560, 96,
                        f"{g.get('id')} · realizes={','.join(g.get('realizes') or [])}",
                        "mod", g.get("state", "unknown")))
        for j, cap_id in enumerate(g.get("realizes") or []):
            idx = next((k for k, c in enumerate(caps) if c.get("id") == cap_id), None)
            if idx is not None:
                wires.append((860, 120 + idx * 96 + 38, 940, y + 26 + j * 22,
                              "#8a6bb0", cap_id, True))
    rows.append(box(940, 560, 560, 88,
                    "診斷：能力→模組認領 " +
                    f"{sum(1 for c in caps if any(c.get('id') in (g.get('realizes') or []) for g in groups))}/{len(caps)}",
                    "goal", ""))
    return page("V1 · 能力組合圖 · " + str(d.get("id", "")), md,
                svg_wires(wires) + "\n".join(rows))


def render_flow(d: dict, md: str) -> str:
    groups = d.get("module_groups") or []
    ports = [(g.get("id"), p) for g in groups for p in (g.get("ports") or [])]
    outs = [(g, p) for g, p in ports if p.get("direction") == "out"]
    ins = [(g, p) for g, p in ports if p.get("direction") == "in"]
    rows, wires = [], []
    for i, (gid, p) in enumerate(outs):
        rows.append(box(80, 140 + i * 78, 530, 62,
                        f"{p.get('id')} [out] {p.get('type')} · {p.get('provides')}",
                        "port", p.get("state", "unknown")))
    for i, (gid, p) in enumerate(ins):
        rows.append(box(990, 140 + i * 78, 530, 62,
                        f"{p.get('id')} [in] {p.get('type')} · {p.get('requires')}",
                        "port", p.get("state", "unknown")))
    for oi, (_, op) in enumerate(outs):
        for ii, (_, ip) in enumerate(ins):
            if op.get("type") == ip.get("type"):
                wires.append((610, 140 + oi * 78 + 31, 990, 140 + ii * 78 + 31,
                              "#c98a2b", op.get("type", ""), False))
    orphan = sum(1 for _, p in outs if not any(i.get("type") == p.get("type") for _, i in ins))
    orphan += sum(1 for _, p in ins if not any(o.get("type") == p.get("type") for _, o in outs))
    terminal = [g.get("id") for g in groups
                if not any(p.get("direction") == "out" for p in (g.get("ports") or []))]
    evidence_ports = [p.get("id") for _, p in ports
                      if re.search("evidence|artifact", str(p.get("type")), re.I)]
    rows.append(box(80, 500, 1440, 76,
                    f"診斷：孤端口={orphan}；終點模組={','.join(terminal) or '無'}；"
                    f"證據／產物端口={len(evidence_ports)}", "bad", ""))
    rows.append(box(80, 596, 1440, 76,
                    "容量／負載=unknown：不輸出加壓結論（RUL-NO-PRESSURE）", "port", ""))
    return page("V5 · 數據流圖 · " + str(d.get("id", "")), md,
                svg_wires(wires) + "\n".join(rows))


def render_state(d: dict, md: str) -> str:
    rows = []
    for i, (kind, item) in enumerate(iter_nodes(d)):
        x = 70 + (i // 12) * 760
        y = 120 + (i % 12) * 54
        state = (f"生命={item.get('state', 'unknown')} · 健康=unknown · "
                 f"證據={item.get('evidence_tier', 'unknown')} · 指標={item.get('metric', 'unknown')}")
        rows.append(box(x, y, 730, 46, f"{kind} · {item.get('id')}", "mod", state))
    return page("V7 · 狀態圖 · " + str(d.get("id", "")), md, "\n".join(rows))


def render_registry_bridge(bridge: dict, md: str) -> str:
    caps = bridge.get("caps") or []
    mods = bridge.get("modules") or []
    rows = [box(80, 120, 1440, 60,
                f"registry · modules={len(mods)} caps={len(caps)} · 只讀投影", "goal", "derived")]
    for i, m in enumerate(mods):
        y = 200 + i * 72
        rows.append(box(80, y, 420, 62, f"{m['id']} · {m['name']}", "mod", m.get("state", "derived")))
        own = [c for c in caps if c.get("module") == m["id"]]
        rows.append(box(520, y, 1000, 62,
                        "、".join(c["id"] for c in own) if own else "（無能力）", "cap", ""))
    return page("V6 · 既有能力註冊橋接", md, "\n".join(rows))


def render_ontology_projection(projection: dict, md: str) -> str:
    onto = load(ONTOLOGY)
    defined = [{"id": x["id"], "kind": kind, "state": "defined"}
               for key, kind in (("entity_types", "entity"), ("relations", "relation"))
               for x in onto.get(key) or []]
    sourced = [c for c in projection["source_checks"] if c["verified"]]
    missing = projection["missing_types"]
    cov = projection["coverage"]
    rows = [box(80, 120, 1440, 60,
                f"本體投影 · defined={len(defined)} · sourced_local={len(sourced)} · "
                f"requires_local_source={len(missing)} · "
                f"unsourced_ratio={cov['unsourced_ratio']}", "goal", "derived")]
    for i, item in enumerate(defined):
        x = 80 + (i % 5) * 290
        y = 200 + (i // 5) * 62
        rows.append(box(x, y, 270, 52, f"{item['kind']} · {item['id']}", "cap", item["state"]))
    for i, item in enumerate(sourced):
        y = 560 + i * 46
        rows.append(box(80, y, 700, 40,
                        f"本地來源 · {item['id']} · {item['source_ref']}", "cap",
                        item["state"]))
    for i, item in enumerate(missing):
        y = 560 + i * 46
        rows.append(box(820, y, 700, 40, f"缺本地來源 · {item['id']}", "bad", item["state"]))
    rows.append(box(80, 760, 1440, 60, "stop 條件：unsourced>1/2", "port", ""))
    return page("V9 · 本體投影", md, "\n".join(rows))


def rendered_views(charter: dict, design: dict, md: str, errors: list[str]):
    bridge = build_registry_bridge(load(REGISTRY), md)
    projection = build_ontology_projection(md)
    return ((VIEW_CHARTER, render_charter(charter, md)),
            (VIEW_DESIGN, render_design(design, md, errors)),
            (V1_CAPABILITIES, render_capabilities(design, md)),
            (V5_FLOW, render_flow(design, md)),
            (V7_STATE, render_state(design, md)),
            (V6_REGISTRY, render_registry_bridge(bridge, md)),
            (V9_ONTOLOGY, render_ontology_projection(projection, md)))


def build_scene_manifest(charter: dict, design: dict, md: str) -> dict:
    """M4：從 2D 模型投影出唯讀 3D scene；節點 id 與模型逐字相同。"""
    layers = {"goal": 0, "criterion": 1, "capability": 2, "module_group": 3,
              "port": 4, "rule": 5, "test_intent": 6, "evidence": 7}
    nodes: list[dict] = []
    counts: dict[str, int] = {}

    def add(nid: str, kind: str, label: str, state: str):
        i = counts.get(kind, 0)
        counts[kind] = i + 1
        z = layers[kind]
        nodes.append({"id": nid, "kind": kind, "label": label[:80],
                      "state": state, "position": {"x": (i % 6) * 230,
                                                     "y": (i // 6) * 120, "z": z * 40}})

    add(charter["id"], "goal", charter.get("title", charter["id"]), charter.get("state", "unknown"))
    for c in charter.get("success_criteria") or []:
        add(c.get("id"), "criterion", f"{c.get('id')} · {c.get('metric')}", charter.get("state", "unknown"))
    for kind, item in iter_nodes(design):
        label = str(item.get("name") or item.get("text") or item.get("what") or item.get("id"))
        add(item.get("id"), kind, label, str(item.get("state") or item.get("status") or "unknown"))
    nodes.append({"id": "EV-VIEW", "kind": "evidence", "label": "可重算證據摘要",
                  "state": "accepted", "position": {"x": 0, "y": 360, "z": 280}})

    ids = {n["id"] for n in nodes}
    edges: list[dict] = []

    def edge(src: str, dst: str, kind: str):
        if src in ids and dst in ids:
            edges.append({"from": src, "to": dst, "kind": kind})

    for c in design.get("capabilities") or []:
        frag = str(c.get("source_ref") or "").rsplit(".", 1)[-1]
        edge(c["id"], frag, "source_ref")
    for g in design.get("module_groups") or []:
        for cid in g.get("realizes") or []:
            edge(g["id"], cid, "realizes")
    outs = [p for g in design.get("module_groups") or [] for p in (g.get("ports") or [])
            if p.get("direction") == "out"]
    ins = [p for g in design.get("module_groups") or [] for p in (g.get("ports") or [])
           if p.get("direction") == "in"]
    for o in outs:
        for i in ins:
            if o.get("type") == i.get("type"):
                edge(o["id"], i["id"], "flow")
    for t in design.get("test_intents") or []:
        edge(t["id"], t.get("for"), "verifies")
    edge("EV-VIEW", "TI-03", "evidence_of")
    return {"schema": "scene-manifest/1", "model_digest": md,
            "source": [CHARTER.as_posix(), DESIGN.as_posix(), BUILD_LOOP.as_posix()],
            "read_only": True, "writer": "scripts/system_model.py scene --apply",
            "note": "App 不寫 JSON；由模型投影，手改即漂移。",
            "unknowns": {"capacity": "unknown", "load": "unknown", "pressure": "not_run"},
            "nodes": nodes, "edges": edges}


def render_scene(manifest: dict, md: str) -> str:
    def project(n: dict):
        p = n["position"]
        return 80 + p["x"] + p["z"] * 30, 90 + p["y"] - p["z"] * 20

    pos = {n["id"]: project(n) for n in manifest["nodes"]}
    wires = []
    for e in manifest["edges"]:
        if e["from"] in pos and e["to"] in pos:
            x1, y1 = pos[e["from"]]
            x2, y2 = pos[e["to"]]
            wires.append((x1 + 72, y1 + 18, x2 + 72, y2 + 18, "#8a6bb0", "", e["kind"] == "source_ref"))
    boxes = []
    for n in manifest["nodes"]:
        x, y = pos[n["id"]]
        boxes.append(box(int(x), int(y), 150, 38, f"{n['kind']} · {n['id']}", "mod", n["state"]))
    body = svg_wires(wires) + "\n".join(boxes)
    body += ('<div style="position:absolute;left:80px;top:760px;font-size:13px;color:#5b6570">'
             'z 軸＝模型層級；此投影只讀，App 不寫 JSON；容量／負載 unknown，不加壓。</div>')
    return page("M4 · 空間投影預覽 · " + md[7:19], md, body)


def scene_report(charter: dict, design: dict, md: str) -> dict:
    manifest = build_scene_manifest(charter, design, md)
    expected = {SCENE_MANIFEST: json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                SCENE_PREVIEW: render_scene(manifest, md)}
    present = any((ROOT / p).is_file() for p in expected)
    errors: list[str] = []
    if present:
        for path, content in expected.items():
            p = ROOT / path
            if not p.is_file():
                errors.append(f"scene 產物缺失：{path.as_posix()}")
            elif p.read_text(encoding="utf-8") != content:
                errors.append(f"scene 漂移（手改或模型已變）：{path.as_posix()}")
        p = ROOT / SCENE_MANIFEST
        if p.is_file():
            try:
                disk = json.loads(p.read_text(encoding="utf-8"))
                if disk.get("read_only") is not True:
                    errors.append("scene.read_only 必須為 true（App 不寫 JSON）")
                if {n.get("id") for n in disk.get("nodes") or []} != {n["id"] for n in manifest["nodes"]}:
                    errors.append("scene 節點 id 與模型不一致")
            except json.JSONDecodeError as exc:
                errors.append(f"scene.manifest.json 無效：{exc}")
    return {"exists": present, "ok": not errors, "errors": errors,
            "nodes": len(manifest["nodes"]), "edges": len(manifest["edges"]),
            "exit_met": present and not errors}


def render_diagnose_summary(diag: dict) -> str:
    """≤10 行人讀摘要；JSON 輸出保持不變，供人快速判輕重。"""
    gaps = diag.get("gaps") or {}
    u = diag.get("unknowns") or {}
    lines = [f"[M3] status={diag.get('status')} ok={diag.get('ok')}"]
    high = (("terminal_modules", gaps.get("terminal_modules")),
            ("unmapped_rules", gaps.get("unmapped_rules")),
            ("capacity_unknown", gaps.get("capacity_unknown_modules")))
    medium = (("ontology_missing_types", gaps.get("ontology_missing_types")),
              ("registry_modules_without_caps", gaps.get("registry_modules_without_caps")),
              ("missing_products", gaps.get("missing_products")))
    for name, value in high:
        if value:
            lines.append(f"[HIGH] {name}={len(value) if isinstance(value, list) else value}")
    for name, value in medium:
        if value:
            lines.append(f"[MED] {name}={len(value) if isinstance(value, list) else value}")
    lines.append(f"[OK] orphan={len(diag.get('orphan_ports') or [])} "
                 f"dangling={len(diag.get('dangling') or [])}")
    lines.append(f"[PRESSURE] {u.get('pressure_result')} "
                 f"first_to_saturate={u.get('first_to_saturate')}")
    return "\n".join(lines[:10])


def main() -> int:
    ap = argparse.ArgumentParser(description="全域系統模型 M0/M1（立項＋圖紙）")
    ap.add_argument("--json", action="store_true")
    ap.set_defaults(cmd="check")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("check", help="只讀檢查模型")
    sub.add_parser("projections", help="只讀：已提交的各投影是否同代，不同代退出 1（CI 換報告之前先跑）")
    dg = sub.add_parser("diagnose", help="M3 唯讀診斷：可達性／孤端口／覆蓋缺口")
    dg.add_argument("--json", action="store_true", dest="json_flag",
                    help="輸出 JSON（也可把全域 --json 放在子命令前）")
    dg.add_argument("--summary", action="store_true",
                    help="人讀摘要：≤10 行，分 high/medium/ok/pressure")
    dg.add_argument("--apply", action="store_true", dest="apply_diag",
                    help="把本次診斷快照寫為 evidence 產物")
    dg.add_argument("--approved-by", default="")
    b = sub.add_parser("bind", help="把 charter digest 寫入 blueprint.goal_ref")
    b.add_argument("--apply", action="store_true")
    b.add_argument("--approved-by", default="")
    rv = sub.add_parser("review", help="人審圖紙：ai-inferred/draft → human-reviewed/reviewed")
    rv.add_argument("--apply", action="store_true")
    rv.add_argument("--approved-by", default="")
    rv.add_argument("--note", action="append", default=[], help="審查發現，可重複")
    v = sub.add_parser("views",
                       help=f"生成 {len(VIEWS)} 張單檔 HTML 視圖（含 V1/V5/V6/V7/V9）")
    v.add_argument("--apply", action="store_true")
    v.add_argument("--approved-by", default="")
    bd = sub.add_parser("build", help="AI 按節點施工：建立 build_loop，狀態 executed")
    bd.add_argument("--apply", action="store_true")
    bd.add_argument("--approved-by", default="")
    ac = sub.add_parser("accept", help="人審後驗收：五節點轉 accepted")
    ac.add_argument("--apply", action="store_true")
    ac.add_argument("--approved-by", default="")
    sp = sub.add_parser("scene", help="M4：生成唯讀 scene.manifest.json 與單檔桌面預覽")
    sp.add_argument("--apply", action="store_true")
    sp.add_argument("--approved-by", default="")
    rg = sub.add_parser("registry", help="接入既有 registry：8 模組／22 能力投影＋V6 視圖")
    rg.add_argument("--apply", action="store_true")
    rg.add_argument("--approved-by", default="")
    og = sub.add_parser("ontology", help="本體投影：18 型別＋本地來源型別＋13 外部規則＋V9 視圖")
    og.add_argument("--apply", action="store_true")
    og.add_argument("--approved-by", default="")
    eg = sub.add_parser("edges", help="治理邊：R1–R13 governs/verifies＋20 項產物 covers")
    eg.add_argument("--apply", action="store_true")
    eg.add_argument("--approved-by", default="")
    xe = sub.add_parser("execution", help="執行槽位與覆蓋層（本體只宣告，執行模型填值）")
    xe.add_argument("--apply", action="store_true")
    xe.add_argument("--approved-by", default="")
    pg = sub.add_parser("products", help="投影 P06/P08/P15/P16/P17/P18 六項缺失產物")
    pg.add_argument("--apply", action="store_true")
    pg.add_argument("--approved-by", default="")
    cp = sub.add_parser("capacity", help="建立／綁定容量宣告模板與模擬投影")
    cp.add_argument("--apply", action="store_true")
    cp.add_argument("--approved-by", default="")
    sm = sub.add_parser("simulate", help="唯讀加壓模擬：缺值 unknown，不標綠")
    sm.add_argument("--json", action="store_true", dest="json_flag",
                    help="模擬固定輸出 JSON；此旗標只為與其他命令一致")
    args = ap.parse_args()

    report = check()
    md = report["model_digest"]
    if args.cmd == "projections":
        drifted = sorted(k for k, v in report.items()
                         if isinstance(v, dict) and v.get("exit_met") is False)
        print(json.dumps({"schema": "projections-check/1", "ok": not drifted,
                          "drifted": drifted}, ensure_ascii=False, indent=2))
        return 1 if drifted else 0
    if args.cmd == "simulate":
        design = load(DESIGN)
        profile = (json.loads((ROOT / CAPACITY_PROFILE).read_text(encoding="utf-8"))
                   if (ROOT / CAPACITY_PROFILE).is_file() else
                   build_capacity_profile(design, load_capacity_declarations(design, md), md))
        sim = simulate_capacity(design, profile, md)
        print(json.dumps(sim, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "capacity" and args.apply:
        if not report["model_ok"]:
            raise SystemExit("模型檢查未過，不綁定容量：" + "; ".join(report["errors"][:5]))
        if not args.approved_by:
            raise SystemExit("capacity 需要 --approved-by")
        design = load(DESIGN)
        decl = compute_capacity_declarations(design, _load_build_loop(), md)
        (ROOT / CAPACITY_DECLARATIONS).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / CAPACITY_DECLARATIONS).write_text(
            json.dumps(decl, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        profile = build_capacity_profile(design, decl, md)
        sim = simulate_capacity(design, profile, md)
        for rel, obj in ((CAPACITY_PROFILE, profile), (CAPACITY_SIMULATION, sim)):
            (ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / rel).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n",
                                    encoding="utf-8")
        if (ROOT / EXECUTION_OVERLAYS).is_file():
            (ROOT / EXECUTION_OVERLAYS).write_text(
                json.dumps(build_execution_overlays(md), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8")
        print(json.dumps({"capacity": True, "pressure_result": sim["pressure_result"],
                          "unknowns": len(sim["unknowns"]),
                          "approved_by": args.approved_by}, ensure_ascii=False, indent=2)
              if args.json else f"已綁定容量宣告；pressure={sim['pressure_result']}、"
                                f"unknown={len(sim['unknowns'])}")
        return 0

    if args.cmd == "products" and args.apply:
        if not report["model_ok"]:
            raise SystemExit("模型檢查未過，不生成產物投影：" + "; ".join(report["errors"][:5]))
        if not args.approved_by:
            raise SystemExit("products 需要 --approved-by")
        artifacts, html = build_product_views(report["model_digest"])
        for rel, obj in artifacts.items():
            (ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / rel).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n",
                                    encoding="utf-8")
        (ROOT / PRODUCTS_HTML).write_text(html, encoding="utf-8")
        print(json.dumps({"products": True, "files": len(artifacts) + 1,
                          "approved_by": args.approved_by}, ensure_ascii=False, indent=2)
              if args.json else f"已投影 {len(artifacts)} 項缺失產物＋1 張彙總視圖")
        return 0

    if args.cmd == "execution" and args.apply:
        if not report["model_ok"]:
            raise SystemExit("模型檢查未過，不建立執行覆蓋層：" + "; ".join(report["errors"][:5]))
        if not args.approved_by:
            raise SystemExit("execution 需要 --approved-by")
        projection = build_ontology_projection(md)
        overlay = build_execution_overlays(md)
        (ROOT / ONTO_PROJECTION).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / ONTO_PROJECTION).write_text(
            json.dumps(projection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (ROOT / EXECUTION_OVERLAYS).write_text(
            json.dumps(overlay, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        c, d = load(CHARTER), load(DESIGN)
        for path, content in rendered_views(c, d, md, []):
            (ROOT / path).write_text(content, encoding="utf-8")
        diag = diagnose()
        write_diag_snapshot(diag)
        (ROOT / EXECUTION_VALIDATION).write_text(
            render_execution_validation(projection, overlay, md), encoding="utf-8")
        print(json.dumps({"execution": True, "slots": len(projection["execution_slots"]),
                          "nodes": len(overlay["items"]),
                          "unfilled": sum(1 for i in overlay["items"] if i["lifecycle"] == "unknown")},
                         ensure_ascii=False, indent=2) if args.json else
              f"已建立 {len(projection['execution_slots'])} 個槽位／{len(overlay['items'])} 個節點覆蓋")
        return 0

    if args.cmd == "edges" and args.apply:
        if not report["model_ok"]:
            raise SystemExit("模型檢查未過，不生成治理邊：" + "; ".join(report["errors"][:5]))
        if not args.approved_by:
            raise SystemExit("edges 需要 --approved-by")
        edges = build_governance_edges(report["model_digest"])
        (ROOT / GOVERNANCE_EDGES).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / GOVERNANCE_EDGES).write_text(
            json.dumps(edges, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (ROOT / EDGES_HTML).write_text(render_governance_edges(edges, report["model_digest"]),
                                        encoding="utf-8")
        print(json.dumps({"edges": True, "rules": len(edges["rules"]),
                          "products": len(edges["products"]),
                          "missing_products": len(edges["gaps"]["missing_products"]),
                          "approved_by": args.approved_by}, ensure_ascii=False, indent=2)
              if args.json else f"已生成治理邊：{len(edges['rules'])} 規則／"
                                f"{len(edges['products'])} 產物")
        return 0

    if args.cmd == "ontology" and args.apply:
        if not report["model_ok"]:
            raise SystemExit("模型檢查未過，不生成本體投影：" + "; ".join(report["errors"][:5]))
        if not args.approved_by:
            raise SystemExit("ontology 需要 --approved-by")
        projection = build_ontology_projection(report["model_digest"])
        (ROOT / ONTO_PROJECTION).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / ONTO_PROJECTION).write_text(
            json.dumps(projection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        c, d = load(CHARTER), load(DESIGN)
        for path, content in rendered_views(c, d, report["model_digest"], []):
            (ROOT / path).write_text(content, encoding="utf-8")
        cov = projection["coverage"]
        print(json.dumps({"ontology": True, "defined": cov["defined_types"],
                          "sourced": cov["verified_sources"],
                          "missing": len(projection["missing_types"]),
                          "model_digest": report["model_digest"],
                          "approved_by": args.approved_by}, ensure_ascii=False, indent=2)
              if args.json else f"已生成本體投影：{cov['defined_types']} 型別／"
                                f"{cov['verified_sources']} 本地來源／"
                                f"{len(projection['missing_types'])} 缺源")
        return 0

    if args.cmd == "registry" and args.apply:
        if not report["model_ok"]:
            raise SystemExit("模型檢查未過，不接入 registry：" + "; ".join(report["errors"][:5]))
        if not args.approved_by:
            raise SystemExit("registry 需要 --approved-by")
        bridge = build_registry_bridge(load(REGISTRY), report["model_digest"])
        (ROOT / REGISTRY_BRIDGE).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / REGISTRY_BRIDGE).write_text(
            json.dumps(bridge, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        c, d = load(CHARTER), load(DESIGN)
        for path, content in rendered_views(c, d, report["model_digest"], []):
            (ROOT / path).write_text(content, encoding="utf-8")
        print(json.dumps({"registry": True, "modules": len(bridge["modules"]),
                          "caps": len(bridge["caps"]),
                          "model_digest": report["model_digest"],
                          "approved_by": args.approved_by}, ensure_ascii=False, indent=2)
              if args.json else f"已接入 registry：{len(bridge['modules'])} 模組／{len(bridge['caps'])} 能力")
        return 0

    if args.cmd == "scene" and args.apply:
        if not report["model_ok"]:
            raise SystemExit("模型檢查未過，不生成空間投影：" + "; ".join(report["errors"][:5]))
        if not args.approved_by:
            raise SystemExit("scene 需要 --approved-by（投影授權人）")
        c, d = load(CHARTER), load(DESIGN)
        manifest = build_scene_manifest(c, d, report["model_digest"])
        outs = ((SCENE_MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"),
                (SCENE_PREVIEW, render_scene(manifest, report["model_digest"])))
        for path, content in outs:
            (ROOT / path).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / path).write_text(content, encoding="utf-8")
        print(json.dumps({"scene": True, "nodes": len(manifest["nodes"]),
                          "edges": len(manifest["edges"]),
                          "model_digest": report["model_digest"],
                          "approved_by": args.approved_by}, ensure_ascii=False, indent=2)
              if args.json else f"已生成唯讀空間投影：{len(manifest['nodes'])} 節點／{len(manifest['edges'])} 邊")
        return 0

    if args.cmd == "diagnose":
        diag = diagnose()
        if getattr(args, "apply_diag", False):
            if not args.approved_by:
                raise SystemExit("diagnose --apply 需要 --approved-by")
            write_diag_snapshot(diag)
            print(json.dumps({"snapshot": DIAG_SNAPSHOT.as_posix(),
                              "status": diag["status"],
                              "approved_by": args.approved_by}, ensure_ascii=False, indent=2)
                  if args.json else f"已固化診斷快照：{DIAG_SNAPSHOT.as_posix()}")
            return 0
        if getattr(args, "summary", False):
            print(render_diagnose_summary(diag))
        else:
            print(json.dumps(diag, ensure_ascii=False, indent=2))
        return 0  # shadow：有缺口也不阻斷，缺口在報告里如實列出

    if args.cmd == "bind" and args.apply:
        if not args.approved_by:
            raise SystemExit("bind 需要 --approved-by")
        d = load(DESIGN)
        d["goal_ref"]["digest"] = report["charter_digest"]
        (ROOT / DESIGN).write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"bound": True, "digest": report["charter_digest"],
                          "approved_by": args.approved_by}, ensure_ascii=False, indent=2)
              if args.json else f"已綁定 goal_ref.digest = {report['charter_digest']}")
        return 0

    if args.cmd == "review" and args.apply:
        if not args.approved_by:
            raise SystemExit("review 需要 --approved-by <人>")
        if not report["model_ok"]:
            raise SystemExit("模型檢查未過，不可送審：" + "; ".join(report["errors"][:5]))
        d = load(DESIGN)
        if d.get("state") == "reviewed":
            raise SystemExit("圖紙已是 reviewed，不重複審核")
        d["state"] = "reviewed"
        d["provenance"] = "human-reviewed"
        d["review"] = {
            "reviewed_by": args.approved_by,
            "at": __import__("datetime").date.today().isoformat(),
            "findings": args.note or ["無額外發現"],
            "charter_digest": report["charter_digest"],
        }
        (ROOT / DESIGN).write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8")
        print(json.dumps({"reviewed": True, "by": args.approved_by,
                          "findings": d["review"]["findings"]}, ensure_ascii=False, indent=2)
              if args.json else f"圖紙已審：reviewed by {args.approved_by}")
        return 0

    if args.cmd == "views" and args.apply:
        if not report["model_ok"]:
            raise SystemExit("模型檢查未過，不生成視圖：" + "; ".join(report["errors"][:5]))
        if not args.approved_by:
            raise SystemExit("views 需要 --approved-by")
        c, d = load(CHARTER), load(DESIGN)
        md = report["model_digest"]
        outs = rendered_views(c, d, md, [])
        for path, content in outs:
            (ROOT / path).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / path).write_text(content, encoding="utf-8")
        print(json.dumps({"generated": [p.as_posix() for p, _ in outs],
                          "model_digest": md, "approved_by": args.approved_by},
                         ensure_ascii=False, indent=2) if args.json else
              f"已生成 {len(outs)} 張視圖，model_digest={md}")
        return 0

    if args.cmd == "build" and args.apply:
        if not report["model_ok"]:
            raise SystemExit("模型檢查未過，不施工：" + "; ".join(report["errors"][:5]))
        if not args.approved_by:
            raise SystemExit("build 需要 --approved-by（施工授權人）")
        md = report["model_digest"]
        c, d = load(CHARTER), load(DESIGN)
        built_views = []
        for path, content in rendered_views(c, d, md, []):
            (ROOT / path).write_text(content, encoding="utf-8")
            built_views.append(path.as_posix())
        diag = diagnose()
        write_diag_snapshot(diag)
        nodes = chain_nodes(d)
        evidence = {ev: {"artifacts": {a.as_posix(): sha256_file(a) for a in arts},
                         "computed_by": "ai",
                         "built_views": built_views if ev == "EV-MOD" else []}
                    for ev, arts in evidence_artifacts().items()}
        items = [{"id": CHAIN_ITEM_IDS[kind], "kind": kind, "node": nodes.get(kind),
                  "state": "executed", "evidence": ev}
                 for kind, ev in CHAIN_KINDS]
        tis = [{"id": t["id"], "kind": "test_intent", "node": t["id"],
                "state": "executed", "evidence": TI_EVIDENCE[t["id"]]}
               for t in d.get("test_intents") or []]
        # 重 bind 只把舊章與歷史帶過來；章是否仍有效由 accept 比對摘要決定。
        keep = (*STAMP_KEYS, "previous_acceptances")
        old = _load_build_loop()
        stamps = {(r.get("id"), r.get("node")): r for r in
                  (old.get("items") or []) + (old.get("test_intents") or [])}
        for row in items + tis:
            prior = stamps.get((row["id"], row["node"])) or {}
            row.update({k: prior[k] for k in keep if k in prior})
        loop = {"schema": "system-model-build-loop/1", "model_digest": md,
                "chain": nodes, "items": items, "test_intents": tis,
                "evidence": evidence,
                "built_at": __import__("datetime").date.today().isoformat(),
                "built_by": "ai", "authorized_by": args.approved_by}
        loop.update({k: old[k] for k in keep if k in old})
        (ROOT / BUILD_LOOP).write_text(json.dumps(loop, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
        print(json.dumps({"built": True, "items": len(items),
                          "test_intents": len(tis),
                          "model_digest": md, "authorized_by": args.approved_by},
                         ensure_ascii=False, indent=2) if args.json else
              f"已按五節點＋{len(tis)} 個測試意圖施工，build_loop 狀態 executed")
        return 0

    if args.cmd == "accept" and args.apply:
        if not args.approved_by:
            raise SystemExit("accept 需要 --approved-by <人>")
        if not report["model_ok"]:
            raise SystemExit("模型檢查未過，不可驗收：" + "; ".join(report["errors"][:5]))
        bl = build_loop_report(load(CHARTER), load(DESIGN), report["model_digest"])
        if not bl["exists"] or bl.get("accepted") not in (0, None):
            raise SystemExit("build_loop 不存在或已驗收，拒絕重複 accept")
        if not bl["ok"]:
            raise SystemExit("build_loop 核對未過，不可驗收：" + "; ".join(bl["errors"][:3]))
        p = ROOT / BUILD_LOOP
        loop = json.loads(p.read_text(encoding="utf-8"))
        if any(i.get("state") != "executed" for i in loop.get("items") or []):
            raise SystemExit("尚有節點未 executed，不可驗收")
        if any(t.get("state") != "executed" for t in loop.get("test_intents") or []):
            raise SystemExit("尚有測試意圖未 executed，不可驗收")
        today = __import__("datetime").date.today().isoformat()
        bound = loop.get("evidence") or {}
        for item in loop["items"] + (loop.get("test_intents") or []):
            item["state"] = "accepted"
            apply_stamp(item, report["model_digest"],
                        digest((bound.get(item.get("evidence")) or {}).get("artifacts")),
                        args.approved_by, today)
        apply_stamp(loop, report["model_digest"],
                    digest({k: v.get("artifacts") for k, v in bound.items()}),
                    args.approved_by, today)
        p.write_text(json.dumps(loop, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"accepted": True, "by": args.approved_by,
                          "nodes": len(loop["items"])}, ensure_ascii=False, indent=2)
              if args.json else f"五節點已驗收：accepted_by={args.approved_by}")
        return 0

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[system-model] ok={report['ok']} charter={report['charter_digest'][:20]}")
        for e in report["errors"]:
            print("  ✗ " + e)
        for w in report["warnings"]:
            print("  ! " + w)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
