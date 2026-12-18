#!/usr/bin/env python3
"""复述门（intent-restate）：把人话意图变成结构化声明，再用真实 registry/账本校验。

为什么需要这一层
----------------
下游编排会把「让专家团接管全流程」这类编排指令判成 intents=[]，
然后照常往下走——意图没被听懂，机器却往下走了。复述门补上「人话 → 复述
确认 → 意图 → 执行」之间缺的一环：Agent 先用结构化 JSON 声明它理解的
目标、涉及能力与写入范围，机器再校验这些声明能否锚定回真实证据。

设计原则（对齐项目第一性原理）：
- 声明权 ≠ 伪造权：Agent 的复述只是「声明」，必须机器校验能映射回真实
  证据才放行；幻觉能力码、只读意图越权写入都会被拒。
- 可复算：gate 结论 = f(intent.json, registry, ledger)；同输入必得同输出。
- fail-closed：任何字段无法锚定到真实条目 -> need_clarification / reject，
  不让执行继续。
- 不写盘：本脚本纯只读，不修改 registry/账本/源码。

接入方式
--------
1. 独立 CLI：python3 scripts/intent_restate.py --target P --intent-file I --json
2. 动手前置：编排层（如 goal_loop.py）在执行前先跑本门，非 allow 即
   停并把结论抛回人，不让模糊意图静默进入执行。

退出码：0=allow（可进入执行） 1=need_clarification（复述不清，抛回人）
        2=reject（锚定失败/幻觉） 3=用法错误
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
import json
import sys
from pathlib import Path

from contract_files import contract_surface as _contract_surface

SCHEMA = "intent-restate/0"

# 合法意图分类（编排层按此分派下一步）
VALID_INTENTS = {
    "new", "adopt", "verify", "plan", "code", "lesson", "route",
    "archive", "migrate", "access", "retire", "resume", "doc",
    "meta",  # 编排类元指令：不指向具体能力，如"让专家团接管全流程"
}

# 合法写入范围（对齐 EXPERT_CARDS.writes 的并集 + 只读）
VALID_SCOPES = {
    "none", "entries", "agent_notes", "src/**", "tests/**",
    "docs/test_records/**", "governance/registry.json",
    "governance/DECISION_LEDGER.json", "lifecycle", "retired_caps",
    "governance_meta", "access", "docs.registry", "docs.obligations",
}


def load_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def collect_cap_codes(registry: dict, ledger: dict) -> set[str]:
    """从 registry 与账本 capability_model 收集全部真实能力 code。"""
    codes: set[str] = set()
    # capability_model.projects[].modules[].caps[].code
    cm = ledger.get("capability_model", {})
    for proj in cm.get("projects", []):
        for mod in proj.get("modules", []):
            for cap in mod.get("caps", []):
                if cap.get("code"):
                    codes.add(cap["code"])
    # next_queue 也是真实能力引用
    for item in cm.get("next_queue", []):
        if item.get("code"):
            codes.add(item["code"])
    # work_items 的 scope 引用
    for wi in ledger.get("work_items", []):
        sc = wi.get("scope")
        if sc:
            codes.add(sc)
    return codes


def validate(intent: dict, registry: dict, ledger: dict) -> dict:
    """纯函数：intent + 真实证据 -> 复述门结论。"""
    checks: list[dict] = []

    def add(cid: str, status: str, reason: str, fix: str = "") -> None:
        checks.append({"id": cid, "status": status, "reason": reason, "fix": fix})

    # 1. schema 契约
    if intent.get("schema") != SCHEMA:
        add("schema", "reject", f"schema 应为 {SCHEMA}，实为 {intent.get('schema')!r}",
            "按模板重生成 intent.json")
    else:
        add("schema", "pass", "schema 合规")

    # 2. 复述不是原话照抄，且非空
    raw = (intent.get("raw_intent") or "").strip()
    restate = (intent.get("restatement") or "").strip()
    if not raw or not restate:
        add("restate_nonempty", "reject", "raw_intent 或 restatement 为空", "补齐两字段")
    elif restate == raw:
        add("restate_nonempty", "need_clarification", "复述与原话逐字相同，未产生理解增量",
            "用自己的话复述底层目标，不要复制原话")
    else:
        add("restate_nonempty", "pass", "复述有理解增量")

    # 3. 意图分类合法
    intents = intent.get("intents") or []
    if not isinstance(intents, list) or not intents:
        add("intent_valid", "need_clarification", "intents 为空，无法判断本轮目标",
            "从合法集合中选一个或多个意图")
    else:
        bad = [i for i in intents if i not in VALID_INTENTS]
        if bad:
            add("intent_valid", "reject", f"非法意图 {bad}", f"合法集合：{sorted(VALID_INTENTS)}")
        else:
            add("intent_valid", "pass", f"意图合法：{intents}")

    # 4. 能力 code 必须锚定到真实条目（防幻觉核心）
    codes = collect_cap_codes(registry, ledger)
    claimed = intent.get("capabilities") or []
    hallucinated = [c for c in claimed if c not in codes]
    if hallucinated:
        add("cap_anchored", "reject",
            f"能力 code 无法在 registry/账本中锚定：{hallucinated}",
            "改用真实存在的 code，或先经网关由 writer 角色建立能力")
    else:
        add("cap_anchored", "pass", f"{len(claimed)} 个能力 code 均已锚定")

    # 5. 写入范围必须是合法权限子集
    scopes = intent.get("write_scope") or ["none"]
    bad_scope = [s for s in scopes if s not in VALID_SCOPES]
    if bad_scope:
        add("scope_valid", "reject", f"非法写入范围 {bad_scope}",
            f"合法集合：{sorted(VALID_SCOPES)}")
    else:
        add("scope_valid", "pass", f"写入范围合法：{scopes}")

    # 5b. 只读意图不得声明任何写入（修复压测暴露的越权漏洞）
    READ_ONLY_INTENTS = {"verify", "route", "meta"}
    effective_write = [s for s in scopes if s != "none"]
    if any(i in READ_ONLY_INTENTS for i in intents) and effective_write:
        add("readonly_no_write", "reject",
            f"只读意图 {[i for i in intents if i in READ_ONLY_INTENTS]} 却声明写入 {effective_write}",
            "只读意图的 write_scope 必须为 ['none']")
    else:
        add("readonly_no_write", "pass", "只读意图未声明写入")

    # 5c. 多业务意图竞争必须让人确认（无唯一解，fail-closed）
    business = [i for i in intents if i not in ("route", "meta")]
    if len(business) > 1:
        add("intent_unambiguous", "need_clarification",
            f"检测到多个竞争业务意图 {business}，不能静默选一个执行",
            "请人明确本轮唯一目标，或确认优先级")
    else:
        add("intent_unambiguous", "pass", "业务意图唯一")

    # 6. 元指令必须显式标注，且必须带开放问题（不能静默当业务任务）
    is_meta = "meta" in intents
    open_q = intent.get("open_questions") or []
    if is_meta and not open_q:
        add("meta_disclosed", "need_clarification",
            "检测到编排类元指令但未提供开放问题，不能静默路由",
            "补充 open_questions：要治理哪个目标项目？是否涉及写操作？")
    elif is_meta:
        add("meta_disclosed", "need_clarification",
            f"元指令需人确认（{len(open_q)} 个开放问题）",
            "请人逐条回答后重新提交")
    else:
        add("meta_disclosed", "pass", "非元指令，无额外披露要求")

    # 汇总结论：任一 reject -> reject；否则任一 need_clarification -> need_clarification；否则 allow
    statuses = [c["status"] for c in checks]
    if "reject" in statuses:
        verdict = "reject"
    elif "need_clarification" in statuses:
        verdict = "need_clarification"
    else:
        verdict = "allow"

    return {
        "schema": SCHEMA,
        "verdict": verdict,
        "checks": checks,
        "evidence": {
            "registry_codes": len(codes),
            "claimed_codes": len(claimed),
        },
        "recomputed": True,
    }


def attach_contract_surface(result: dict, target: Path, intent: dict) -> dict:
    """把 T2-a 机械判准挂到复述门结论上（不写盘、不改既有 checks）。

    - ``contract_surface`` 是顶层证据块，不进 checks、不影响 verdict；
    - 只有 intent **显式声明** ``requires_architecture`` 时才比对：声明与
      机械重算不一致 -> need_clarification（tampering 防护，对齐原方案）。
      旧 schema/0 的 intent 没有该字段 -> 结论与退出码完全不变。
    """
    surface = _contract_surface(Path(target), intent.get("write_scope") or [])
    result["contract_surface"] = surface
    declared = intent.get("requires_architecture")
    if isinstance(declared, bool) and declared != surface["touches"]:
        result["checks"].append({
            "id": "architecture_recomputed",
            "status": "need_clarification",
            "reason": (f"requires_architecture={declared} 与 T2-a 机械重算="
                       f"{surface['touches']} 不一致（命中 {surface['contract_hits']}）"),
            "fix": "以 contract_files.expand_scopes() 的重算结果为准，修正声明后重跑",
        })
        if result["verdict"] == "allow":
            result["verdict"] = "need_clarification"
    return result


def gate(target: Path, intent_file: Path) -> dict:
    """供 goal_loop 等编排层调用的便捷入口：读三份 JSON -> validate 结论。

    纯只读；缺文件时返回 reject 结论而非抛异常，保持 fail-closed。
    """
    rp = Path(target) / "governance" / "registry.json"
    lp = Path(target) / "governance" / "DECISION_LEDGER.json"
    ip = Path(intent_file)
    missing = [str(p) for p in (rp, lp, ip) if not p.exists()]
    if missing:
        return {"schema": SCHEMA, "verdict": "reject", "checks": [
            {"id": "inputs_exist", "status": "reject",
             "reason": "缺少输入文件：" + ", ".join(missing), "fix": "补齐后重试"}],
            "evidence": {}, "recomputed": True}
    intent = load_json(ip)
    result = validate(intent, load_json(rp), load_json(lp))
    return attach_contract_surface(result, Path(target), intent)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="复述门（只读结构化意图校验）")
    ap.add_argument("--target", required=True, help="项目根（含 governance/）")
    ap.add_argument("--intent-file", required=True, help="intent.json 路径")
    ap.add_argument("--json", action="store_true", help="机器可读输出")
    args = ap.parse_args(argv)

    target = Path(args.target)
    registry_path = target / "governance" / "registry.json"
    ledger_path = target / "governance" / "DECISION_LEDGER.json"
    for p in (registry_path, ledger_path, Path(args.intent_file)):
        if not p.exists():
            print(f"missing: {p}", file=sys.stderr)
            return 3

    intent = load_json(Path(args.intent_file))
    registry = load_json(registry_path)
    ledger = load_json(ledger_path)
    result = attach_contract_surface(validate(intent, registry, ledger), target, intent)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"verdict: {result['verdict']}")
        surface = result["contract_surface"]
        print(f"  T2-a: {'命中' if surface['touches'] else '未命中'}"
              f"（{', '.join(surface['contract_hits']) or '无契约档'}）")
        for c in result["checks"]:
            mark = {"pass": "OK", "need_clarification": "ASK", "reject": "REJ"}[c["status"]]
            print(f"  [{mark}] {c['id']}: {c['reason']}")
            if c.get("fix"):
                print(f"         fix: {c['fix']}")

    return {"allow": 0, "need_clarification": 1, "reject": 2}[result["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main())
