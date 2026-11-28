"""证据账本核心：把主账本的能力—证据映射与测试报告绑定冻结成可复算快照。

设计原则：
- 纯函数、零第三方依赖；
- 路径一律相对 root，root 恒为 "."，不落绝对路径；
- 机器记录事实（摘要、存在性、绑定、新鲜度），人赋予意义（见 ``cli.explain``）。

schema ``evidence-ledger/1``：见模块末尾 ``SCHEMA_DOC``。
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

SCHEMA = "evidence-ledger/1"
DIFF_SCHEMA = "evidence-diff/1"

# 主账本用 governance 表示看板/账本等文档类证据，schema 统一收敛为 doc。
KIND_MAP: dict[str, str] = {
    "impl": "impl",
    "unit_test": "unit_test",
    "test_record": "test_record",
    "contract": "contract",
    "governance": "doc",
}
ALLOWED_KINDS = frozenset({"impl", "unit_test", "test_record", "contract", "doc"})

KIND_LABEL: dict[str, str] = {
    "impl": "实现代码",
    "unit_test": "单元测试",
    "test_record": "测试记录",
    "contract": "契约文件",
    "doc": "文档与治理证据",
}

# --------------------------------------------------------------------------- #
# 证据四态——**唯一的定义处，也是唯一的判定处**
# --------------------------------------------------------------------------- #
# 历史上四态被实现了两遍：本模块 build() 只算一个 fresh 布尔，
# ``planner/plan.py`` 又按自己的口径算一遍四态，两边靠一条测试防漂移。
# 那是「防漂移」，不是「消除重复」——任何一边改语义，另一边都得跟着改。
# 现在：语义只在这里定义一次，判定只在这里实现一次，
# ``evidence.cli`` 与 ``planner.plan`` 都引用本模块。
STATE_BOUND_MATCH = "bound_match"
STATE_BOUND_MISMATCH = "bound_mismatch"
STATE_PATH_ONLY = "path_only"
STATE_MISSING = "missing"
ALL_STATES: tuple[str, ...] = (
    STATE_BOUND_MATCH, STATE_BOUND_MISMATCH, STATE_PATH_ONLY, STATE_MISSING,
)

# 人话标签：长标签用于计数行，短标签用于每条证据的行前缀。
# 两处消费方（evidence.cli / planner.plan）共用，避免同一句话写两遍。
STATE_LABEL: dict[str, str] = {
    STATE_BOUND_MATCH: "有摘要且匹配",
    STATE_BOUND_MISMATCH: "摘要不符",
    STATE_PATH_ONLY: "仅路径",
    STATE_MISSING: "缺失",
}
STATE_TAG: dict[str, str] = {
    STATE_BOUND_MATCH: "有",
    STATE_BOUND_MISMATCH: "过期",
    STATE_PATH_ONLY: "仅路径",
    STATE_MISSING: "缺",
}

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_TEST_RECORD_RE = re.compile(r"docs/test_records/[^/]+_TEST_RECORD\.md$")
_SOURCE_DIGEST_RE = re.compile(r"^\s*-\s*source_digest:\s*(\S+)\s*$", re.MULTILINE)


def _norm_path(raw: object) -> str:
    """统一相对路径写法：反斜杠转正斜杠，剥掉开头的 ``./``。"""
    text = str(raw).replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def _is_absolute(raw: object) -> bool:
    """判定绝对路径（POSIX 根、Windows 盘符、UNC）。"""
    if not isinstance(raw, str) or not raw:
        return False
    text = raw.replace("\\", "/")
    return text.startswith("/") or bool(re.match(r"^[A-Za-z]:/", text))


def _rel_to_root(raw: object, root: Path) -> str:
    """把传入路径转成相对 root 的写法，杜绝绝对路径落盘。"""
    path = Path(str(raw))
    if path.is_absolute():
        try:
            return _norm_path(path.resolve().relative_to(root.resolve()).as_posix())
        except (ValueError, OSError):
            return _norm_path(path)
    return _norm_path(path)


def _read_json(path: Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} 顶层必须是对象")
    return data


def _sha256_file(path: Path) -> str | None:
    """当前字节摘要；读不到返回 None，与主账本「存在性」分开表达。"""
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except (OSError, ValueError):
        return None


def _tracked_set(root: Path) -> set[str]:
    """从 git index 取已跟踪路径；非 git 仓库或 git 不可用时返回空集。"""
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return set()
    if proc.returncode != 0:
        return set()
    return {
        _norm_path(chunk.decode("utf-8", "replace"))
        for chunk in proc.stdout.split(b"\0")
        if chunk
    }


def _iter_caps(ledger: dict) -> list[dict]:
    """遍历 projects[].modules[].caps[]，容错缺失层级。"""
    out: list[dict] = []
    model = ledger.get("capability_model") or {}
    projects = model.get("projects") or [] if isinstance(model, dict) else []
    for project in projects:
        if not isinstance(project, dict):
            continue
        for module in project.get("modules") or []:
            if not isinstance(module, dict):
                continue
            for cap in module.get("caps") or []:
                if isinstance(cap, dict):
                    out.append(cap)
    return out


def classify_state(item: object, source: object) -> str:
    """判一条证据处于四态中的哪一态——**四态判定的唯一实现**。

    口径（自上而下，命中即止）：

    1. 文件当前不存在 → ``missing``；
    2. 报告没绑定内容摘要（只有路径） → ``path_only``；
    3. 有摘要绑定但当前不匹配（``fresh`` 为 False） → ``bound_mismatch``；
    4. 其余（有摘要绑定且当前匹配） → ``bound_match``。

    「当前不匹配」以账本里的 ``fresh`` 为准：它同时覆盖「文件字节摘要与报告
    绑定不一致」与「测试记录锚定的报告摘要与本次报告不一致」两种情况。

    ``source`` 取 ``sources[path]``；传 None 或缺 ``exists`` 一律按缺失处理。
    """
    if not isinstance(item, dict):
        return STATE_MISSING
    if not isinstance(source, dict) or not source.get("exists"):
        return STATE_MISSING
    if item.get("sha256") is None:
        return STATE_PATH_ONLY
    if item.get("fresh") is False:
        return STATE_BOUND_MISMATCH
    return STATE_BOUND_MATCH


def resolve_state(item: object, sources: object) -> str:
    """取一条证据的四态：优先用账本里**已冻结**的 ``state``。

    旧账本（``evidence-ledger/1`` 早期版本）没有 ``state`` 字段，
    这时退回 :func:`classify_state`——**同一套判定**，不在调用方另写一遍。
    """
    if isinstance(item, dict):
        state = item.get("state")
        if isinstance(state, str) and state in ALL_STATES:
            return state
    path = item.get("path", "") if isinstance(item, dict) else ""
    source = sources.get(path) if isinstance(sources, dict) else None
    return classify_state(item, source)


def build(ledger_path: Path, report_path: Path, root: Path) -> dict:
    """从主账本与测试报告构造证据账本快照。

    - 证据路径规范化后按 root 解析，剥掉 ``./`` 前缀；
    - ``sources[].sha256`` 是取数当刻的文件字节摘要；
    - ``capabilities[].evidence[].sha256`` 只记录报告绑定过的摘要（报告跑测试
      那一刻）；报告未绑定时为 null——这是「只有路径无摘要」的事实，绝不拿
      当前文件摘要伪造；
    - 新鲜度逐条判定：文件缺失、报告摘要与当前不符、L4 记录 ``source_digest``
      与报告锚点不符，任一命中即为过期；
    - ``capabilities[].evidence[].state`` 是**四态的冻结结论**（取值见
      ``ALL_STATES``），由 :func:`classify_state` 判定。消费方（``evidence.cli``
      ``planner.plan``）直接读这个字段，不再各自判断一遍。
    """
    ledger = _read_json(Path(ledger_path))
    report = _read_json(Path(report_path))
    root = Path(root)

    binding = report.get("evidence_binding") or {}
    report_inputs: dict[str, str] = {}
    for item in binding.get("inputs") or []:
        if not isinstance(item, dict):
            continue
        path = _norm_path(item.get("path", ""))
        sha = item.get("sha256")
        if path and isinstance(sha, str):
            report_inputs[path] = sha.lower()
    report_digest = binding.get("source_digest")
    if not isinstance(report_digest, str):
        report_digest = None

    tracked = _tracked_set(root)
    sources: dict[str, dict] = {}

    def register(raw_path: object) -> tuple[str, str | None, bool]:
        path = _norm_path(raw_path)
        if path not in sources:
            current = _sha256_file(root / path)
            exists = current is not None
            record_digest = None
            if exists and _TEST_RECORD_RE.search(path):
                try:
                    text = (root / path).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    text = ""
                match = _SOURCE_DIGEST_RE.search(text)
                if match:
                    record_digest = match.group(1)
            sources[path] = {
                "sha256": current,
                "exists": exists,
                "tracked": path in tracked,
                "report_bound": path in report_inputs,
                "record_source_digest": record_digest,
            }
        rec = sources[path]
        return path, rec["sha256"], bool(rec["exists"])

    capabilities: dict[str, dict] = {}
    for cap in _iter_caps(ledger):
        code = str(cap.get("code", ""))
        if not code:
            continue
        evidence: list[dict] = []
        missing: list[str] = []
        all_fresh = True
        raw_evidence = cap.get("evidence") or {}
        if not isinstance(raw_evidence, dict):
            raw_evidence = {}

        for raw_kind, paths in raw_evidence.items():
            kind = KIND_MAP.get(str(raw_kind).lower(), "doc")
            for raw_path in paths or []:
                path, current, exists = register(raw_path)
                # 记录时摘要只认报告绑定。未绑定路径不填当前文件摘要，
                # 否则「只有路径、无摘要绑定」会被误读成「有摘要且匹配」。
                recorded = report_inputs.get(path)
                fresh = exists
                if exists:
                    bound = report_inputs.get(path)
                    if bound is not None and current != bound:
                        fresh = False
                    record_digest = sources[path].get("record_source_digest")
                    if (record_digest is not None and report_digest is not None
                            and record_digest != report_digest):
                        fresh = False
                if not exists and path not in missing:
                    missing.append(path)
                all_fresh = all_fresh and fresh
                item = {
                    "path": path,
                    "sha256": recorded,
                    "kind": kind,
                    "fresh": fresh,
                }
                # 四态在这里冻结：判定只此一处，消费方只读不算。
                item["state"] = classify_state(item, sources[path])
                evidence.append(item)

        capabilities[code] = {
            "name": str(cap.get("name", "")),
            "level": cap.get("level"),
            "tier": cap.get("evidence_tier") or cap.get("tier"),
            "evidence": evidence,
            "evidence_fresh": all_fresh,
            "missing": missing,
        }

    summary = {
        "capabilities": len(capabilities),
        "sources": len(sources),
        "stale": sum(1 for cap in capabilities.values() if not cap["evidence_fresh"]),
        "missing": sum(1 for src in sources.values() if not src["exists"]),
    }
    return {
        "schema": SCHEMA,
        "root": ".",
        "built_from": {
            "ledger": _rel_to_root(ledger_path, root),
            "report": _rel_to_root(report_path, root),
            "source_digest": report_digest,
        },
        "sources": sources,
        "capabilities": capabilities,
        "summary": summary,
    }


def diff(before: dict, after: dict) -> dict:
    """对比两份证据账本，回答「某个能力的判定为什么变了」。"""
    before_caps = before.get("capabilities") or {}
    after_caps = after.get("capabilities") or {}
    before_sources = before.get("sources") or {}
    after_sources = after.get("sources") or {}

    def by_path(cap: dict) -> dict[str, dict]:
        return {
            item["path"]: item
            for item in (cap.get("evidence") or [])
            if isinstance(item, dict) and isinstance(item.get("path"), str)
        }

    caps_added = sorted(set(after_caps) - set(before_caps))
    caps_removed = sorted(set(before_caps) - set(after_caps))
    evidence_added: list[dict] = []
    evidence_removed: list[dict] = []
    digest_changed: list[dict] = []
    item_fresh_changed: list[dict] = []
    freshness_changed: list[dict] = []
    level_changed: list[dict] = []
    tier_changed: list[dict] = []
    changed_caps: set[str] = set(caps_added) | set(caps_removed)

    for code in sorted(set(before_caps) & set(after_caps)):
        old_cap, new_cap = before_caps[code], after_caps[code]
        old_ev, new_ev = by_path(old_cap), by_path(new_cap)
        if old_ev != new_ev:
            changed_caps.add(code)
        for path in sorted(set(new_ev) - set(old_ev)):
            evidence_added.append(
                {"cap": code, "path": path, "kind": new_ev[path].get("kind")}
            )
        for path in sorted(set(old_ev) - set(new_ev)):
            evidence_removed.append(
                {"cap": code, "path": path, "kind": old_ev[path].get("kind")}
            )
        for path in sorted(set(old_ev) & set(new_ev)):
            old_sha = old_ev[path].get("sha256")
            new_sha = new_ev[path].get("sha256")
            if old_sha != new_sha:
                digest_changed.append(
                    {"cap": code, "path": path, "before": old_sha, "after": new_sha}
                )
            old_fresh = bool(old_ev[path].get("fresh"))
            new_fresh = bool(new_ev[path].get("fresh"))
            if old_fresh != new_fresh:
                item_fresh_changed.append(
                    {"cap": code, "path": path, "before": old_fresh, "after": new_fresh}
                )
        if bool(old_cap.get("evidence_fresh")) != bool(new_cap.get("evidence_fresh")):
            freshness_changed.append({
                "cap": code,
                "before": bool(old_cap.get("evidence_fresh")),
                "after": bool(new_cap.get("evidence_fresh")),
            })
        if old_cap.get("level") != new_cap.get("level"):
            level_changed.append(
                {"cap": code, "before": old_cap.get("level"), "after": new_cap.get("level")}
            )
        if old_cap.get("tier") != new_cap.get("tier"):
            tier_changed.append(
                {"cap": code, "before": old_cap.get("tier"), "after": new_cap.get("tier")}
            )

    sources_added = sorted(set(after_sources) - set(before_sources))
    sources_removed = sorted(set(before_sources) - set(after_sources))
    sources_digest_changed = [
        {"path": path, "before": before_sources[path].get("sha256"),
         "after": after_sources[path].get("sha256")}
        for path in sorted(set(before_sources) & set(after_sources))
        if before_sources[path].get("sha256") != after_sources[path].get("sha256")
    ]

    total = sum(len(x) for x in (
        caps_added, caps_removed, evidence_added, evidence_removed, digest_changed,
        item_fresh_changed, freshness_changed, level_changed, tier_changed,
        sources_added, sources_removed, sources_digest_changed,
    ))
    return {
        "schema": DIFF_SCHEMA,
        "capabilities": {
            "added": caps_added,
            "removed": caps_removed,
            "level_changed": level_changed,
            "tier_changed": tier_changed,
        },
        "evidence": {
            "added": evidence_added,
            "removed": evidence_removed,
            "digest_changed": digest_changed,
            "freshness_changed": item_fresh_changed,
        },
        "freshness_changed": freshness_changed,
        "sources": {
            "added": sources_added,
            "removed": sources_removed,
            "digest_changed": sources_digest_changed,
        },
        "changed_capabilities": sorted(changed_caps),
        "summary": {
            "capabilities_added": len(caps_added),
            "capabilities_removed": len(caps_removed),
            "evidence_added": len(evidence_added),
            "evidence_removed": len(evidence_removed),
            "digest_changed": len(digest_changed),
            "evidence_freshness_changed": len(item_fresh_changed),
            "capability_freshness_changed": len(freshness_changed),
            "level_changed": len(level_changed),
            "tier_changed": len(tier_changed),
            "sources_added": len(sources_added),
            "sources_removed": len(sources_removed),
            "sources_digest_changed": len(sources_digest_changed),
            "total_changes": total,
        },
    }


def check(ev: dict) -> dict:
    """自检：schema、无绝对路径、摘要格式、summary 与实际条数一致。"""
    errors: list[str] = []
    if not isinstance(ev, dict):
        return {"ok": False, "errors": ["顶层必须是对象"]}

    if ev.get("schema") != SCHEMA:
        errors.append(f"schema 应为 {SCHEMA}，实际 {ev.get('schema')!r}")
    if ev.get("root") != ".":
        errors.append(f"root 应为 '.'，实际 {ev.get('root')!r}")

    built_from = ev.get("built_from")
    if not isinstance(built_from, dict):
        errors.append("built_from 必须是对象")
        built_from = {}
    for key in ("ledger", "report"):
        value = built_from.get(key)
        if not isinstance(value, str) or not value:
            errors.append(f"built_from.{key} 缺失或非字符串")
        elif _is_absolute(value):
            errors.append(f"built_from.{key} 是绝对路径: {value}")

    sources = ev.get("sources")
    if not isinstance(sources, dict):
        errors.append("sources 必须是对象")
        sources = {}
    for path, src in sources.items():
        if _is_absolute(path):
            errors.append(f"sources 含绝对路径: {path}")
        if not isinstance(src, dict):
            errors.append(f"sources[{path}] 必须是对象")
            continue
        sha = src.get("sha256")
        if src.get("exists") is True:
            if not isinstance(sha, str) or not _SHA256_RE.match(sha):
                errors.append(f"sources[{path}].sha256 格式错误: {sha!r}")
        elif src.get("exists") is False:
            if sha is not None:
                errors.append(f"sources[{path}] 不存在但 sha256 非 null: {sha!r}")
        else:
            errors.append(f"sources[{path}].exists 必须是布尔")
        for key in ("tracked", "report_bound"):
            if not isinstance(src.get(key), bool):
                errors.append(f"sources[{path}].{key} 必须是布尔")
        record_digest = src.get("record_source_digest")
        if record_digest is not None and not isinstance(record_digest, str):
            errors.append(f"sources[{path}].record_source_digest 非字符串")

    capabilities = ev.get("capabilities")
    if not isinstance(capabilities, dict):
        errors.append("capabilities 必须是对象")
        capabilities = {}
    for code, cap in capabilities.items():
        if not isinstance(cap, dict):
            errors.append(f"capabilities[{code}] 必须是对象")
            continue
        if not isinstance(cap.get("level"), int):
            errors.append(f"capabilities[{code}].level 必须是整数")
        if not isinstance(cap.get("evidence_fresh"), bool):
            errors.append(f"capabilities[{code}].evidence_fresh 必须是布尔")
        if not isinstance(cap.get("missing"), list):
            errors.append(f"capabilities[{code}].missing 必须是列表")
        evidence = cap.get("evidence")
        if not isinstance(evidence, list):
            errors.append(f"capabilities[{code}].evidence 必须是列表")
            continue
        for index, item in enumerate(evidence):
            if not isinstance(item, dict):
                errors.append(f"capabilities[{code}].evidence[{index}] 必须是对象")
                continue
            path = item.get("path")
            if not isinstance(path, str) or not path:
                errors.append(f"capabilities[{code}].evidence[{index}].path 无效")
            elif _is_absolute(path):
                errors.append(f"capabilities[{code}] 含绝对路径: {path}")
            if item.get("kind") not in ALLOWED_KINDS:
                errors.append(
                    f"capabilities[{code}].evidence[{index}].kind 非法: {item.get('kind')!r}"
                )
            sha = item.get("sha256")
            if sha is not None and (
                not isinstance(sha, str) or not _SHA256_RE.match(sha)
            ):
                errors.append(
                    f"capabilities[{code}].evidence[{index}].sha256 格式错误: {sha!r}"
                )
            if not isinstance(item.get("fresh"), bool):
                errors.append(f"capabilities[{code}].evidence[{index}].fresh 必须是布尔")
            state = item.get("state")
            if state is not None:
                if state not in ALL_STATES:
                    errors.append(
                        f"capabilities[{code}].evidence[{index}].state 非法: {state!r}"
                    )
                else:
                    # 冻结的结论必须与同一套判定一致——账本被手改过要看得出来。
                    expect = classify_state(
                        item, sources.get(path) if isinstance(sources, dict) else None)
                    if state != expect:
                        errors.append(
                            f"capabilities[{code}].evidence[{index}].state "
                            f"与实际判定不符: {state!r} ≠ {expect!r}"
                        )

    summary = ev.get("summary")
    if not isinstance(summary, dict):
        errors.append("summary 必须是对象")
        summary = {}
    expected = {
        "capabilities": len(capabilities),
        "sources": len(sources),
        "stale": sum(
            1 for cap in capabilities.values()
            if isinstance(cap, dict) and cap.get("evidence_fresh") is False
        ),
        "missing": sum(
            1 for src in sources.values()
            if isinstance(src, dict) and src.get("exists") is False
        ),
    }
    for key, value in expected.items():
        if summary.get(key) != value:
            errors.append(f"summary.{key}={summary.get(key)!r}，实际应为 {value}")

    return {"ok": not errors, "errors": errors}


SCHEMA_DOC = """\
evidence-ledger/1
  schema: "evidence-ledger/1"
  root: "."（恒定）
  built_from: {ledger, report, source_digest}
  sources: {<相对路径>: {sha256, exists, tracked, report_bound, record_source_digest}}
  capabilities: {<能力码>: {name, level, tier, evidence[{path,sha256,kind,fresh,state}],
                             evidence_fresh, missing[]}}
  summary: {capabilities, sources, stale, missing}
  kind 取值: impl|unit_test|test_record|contract|doc（主账本 governance 映射为 doc）
  evidence.sha256 为 null 表示报告未绑定该路径（只有路径、无内容摘要绑定）
  evidence.state 为冻结的四态结论，取值:
      bound_match     有内容摘要绑定且当前匹配
      bound_mismatch  有内容摘要绑定但当前不匹配
      path_only       只有路径、无内容摘要绑定
      missing         文件当前不存在
  四态的语义定义与判定只有一处（evidence/ledger.py 的 ALL_STATES / classify_state）；
  旧账本没有 state 字段时，消费方按同一套判定补齐，不得各自实现。
"""
