#!/usr/bin/env python3
"""文档生命周期工具：scaffold / lint / mark-stale / clear-suspect / check。

第一性原理
----------
文档的"信任"不能靠人写"已核验"三个字：它必须能从上游指纹、生成时间与
状态词复算。本工具只读账本与文档，产出三类可复算结论：
  - incomplete：骨架未人工填写（含 `<!-- 待人工填写 -->`）；
  - suspect：上游 source_hash 变化后未 clear；
  - stale：stale_after 已过期或未复核的 plan 文档。
骨架永不判 compliant：AI 生成结构不等于人工确认语义。

纪律
----
1. 不制造第二事实源：状态写在账本内 `docs.registry`（由 writer 角色经人批准裁决）；
   `seed` / `approve` 是唯一经人批准写该账本字段的入口，其余命令只读；
2. 零第三方依赖；只认 UTF-8 文本；遇到不可读文件 fail-closed 标 unreadable；
3. 不自动撰写"为什么"类正文，不覆盖既有正文；`seed` 初判一律 draft/verified 为空，
   绝不批量标 current；
4. clear-suspect 与 `approve --status current` 必须有人工签名与理由，且后者还要
   有可复算 source_hash，否则拒绝。

用法
----
    python3 scripts/doc_lifecycle.py scaffold --target P --doc docs/plans/x_PLAN.md --kind plan [--json]
    python3 scripts/doc_lifecycle.py lint --target P [--json]
    python3 scripts/doc_lifecycle.py mark-stale --target P --doc docs/plans/x_PLAN.md --reason <r> [--json]
    python3 scripts/doc_lifecycle.py clear-suspect --target P --doc docs/plans/x_PLAN.md --signed-by <人> --reason <r> [--json]
    python3 scripts/doc_lifecycle.py check --target P [--json]
    python3 scripts/doc_lifecycle.py gate --target P [--strict] [--json]
    python3 scripts/doc_lifecycle.py seed --target P --approved-by <人> [--json]
    python3 scripts/doc_lifecycle.py approve --target P --doc D --status current --signed-by <人> --reason <r> [--json]
    python3 scripts/doc_lifecycle.py batch-owner --target P --spec-file F --signed-by <人> --approved-by <人> --reason <r> [--dry-run] [--json]
    python3 scripts/doc_lifecycle.py batch-cover --target P --spec-file F --signed-by <人> --approved-by <人> --reason <r> [--dry-run] [--json]
    python3 scripts/doc_lifecycle.py batch-refresh --target P --spec-file F --signed-by <人> --approved-by <人> --reason <r> [--dry-run] [--json]
    python3 scripts/doc_lifecycle.py batch-rebind --target P --spec-file F --signed-by <人> --approved-by <人> --reason <r> [--dry-run] [--json]

退出码：0 全部通过；1 存在 suspect/stale/incomplete/unreadable；2 输入错误。
活文档门禁（`docs/NN-*.md`）
--------------------------
`live` 只读、**阻断**：监看的文件或文档正文相对基线有变化即退出 1。监看清单自动从
正文抽取（不靠 owner 批准的 covers）：covers 能力的 impl ∪ 正文提到的 scripts/、
templates/ 路径（含裸文件名）∪ 生成区块来源 ∪ 锚点测试文件。orphan / uncovered /
obligation_missing / stale / stale_unknown / incomplete / 信任告警同样阻断；正文
source_hash 的人工签名复核仍只告警（只有人能清）。

`sync` 落基线（finalize 调用），参照 git 已提交的基线：监看文件变了而正文没有实质
更新（只差空白、或回到已提交内容、或没有新内容）拒绝落账并把基线退回已提交值。
每次基线移动都写历史事件；基线与最后一条事件的摘要不符即 baseline_tampered。
`ack` 记录「本次改动不影响该文档」：理由至少 12 个字符且提到受影响文件名，事件记
acked_by 与当下时间，不改 status / verified / owner / covers；写入持 .ledger-write.lock，
`--expect-sha` 做 CAS。生成区块的内容不算正文改动。

    python3 scripts/doc_lifecycle.py live --target P [--json]
    python3 scripts/doc_lifecycle.py sync --target P [--expect-sha S] [--json]
    python3 scripts/doc_lifecycle.py ack --target P --doc D --agent <名> --reason <r> [--expect-sha S] [--json]

其余文档与归档仍是 shadow：`gate` 默认只告警（exit 0），`--strict` 才阻断；`seed` / `approve` / `batch-owner` / `batch-cover` / `batch-refresh` / `batch-rebind` 写入账本并进历史链。

`batch-owner` 是第一性原理下的**按目录批次人工批准**：只写 owner / role 与过期语义字段
（date 型写真实 stale_after，source_hash 型写 staleness_policy），结构性地不写 status /
verified / source_hash / covers；未登记的文档按 draft 登记（不 current），已登记文档的
suspect 状态原样保留。批准事件带签名、逐篇 sha256 的范围与理由，额外字段一律 fail-closed。

`doc-owner-batch/2` 额外支持 `staleness_policy=source_hash`：仅 `kind=derived` 可用，
表示日期型 stale_after 不适用，派生物随 source_hash / 生成器漂移失效；这不是批量置
current，也不是免人工签名。

`batch-cover` 是覆盖契约的独立人工批准入口：只写 `covers.codes` / `covers.decisions`，
结构性地不碰 owner / role / 过期语义 / 信任字段；未登记文档一律拒绝，必须先走 seed
或 batch-owner。批准事件带签名、逐篇 sha256 范围与理由。

`batch-refresh` 只面向 `staleness_policy=source_hash` 的派生文档：生成器重跑后，把
registry 的 `source_hash` 刷新到新的可复算正文摘要；不改 status / verified / covers /
owner / role / 过期语义。签名理由是「生成器已重跑」的转录，不是把人写文档批量 clear。

`batch-rebind` 面向手写文档：当当前正文 sha256 与既有人工批准事件 scope 完全一致、
但 registry 仍留着旧摘要时，只重绑 source_hash 以消除机械 suspect；不改 status /
verified / covers / owner / role / 过期语义。它不能把未获人工背书的正文洗成已核验。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ledger_io import write_ledger  # noqa: E402

SCHEMA = "doc-lifecycle/1"
BATCH_SPEC_SCHEMA = "doc-owner-batch/1"
BATCH_SPEC_SCHEMA_V2 = "doc-owner-batch/2"
COVER_BATCH_SPEC_SCHEMA = "doc-cover-batch/1"
REFRESH_BATCH_SPEC_SCHEMA = "doc-derived-refresh/1"
REBIND_BATCH_SPEC_SCHEMA = "doc-sourcehash-rebind/1"
VALID_BATCH_SCHEMAS = {BATCH_SPEC_SCHEMA, BATCH_SPEC_SCHEMA_V2}
VALID_STALENESS_POLICIES = {"date", "source_hash"}
PLACEHOLDER = "<!-- 待人工填写 -->"
VALID_KINDS = {"plan", "rationale", "reference", "record", "derived"}
VALID_STATUS = {"draft", "incomplete", "suspect", "stale", "verified", "unbound"}
# 状态词来自既有 ontology 词表（此处为白名单，不新增第二词表）
STATUS_WORDS = ("draft", "incomplete", "suspect", "stale", "verified", "unbound")
# 规划语义：仓库没有单独的 PLAN_RE 常量，这里以既有路径/标题口径作确定性初判。
PLAN_HINTS = ("/plans/", "_PLAN.md", "计划：")
CODE_RE = re.compile(r"\b[A-Z][A-Z0-9]*\.[A-Z][A-Z0-9]*\.[A-Z][A-Z0-9]*\.\d{2}\b")
DECISION_RE = re.compile(r"\bD-\d+\b")
CONTRACT_OBLIGATION = "obligation"
CONTRACT_COVERAGE = "coverage"
DEFAULT_CONTRACTS = frozenset({CONTRACT_OBLIGATION, CONTRACT_COVERAGE})

TEMPLATES = {
    "plan": "# 计划：<标题>\n\n" + PLACEHOLDER + "\n\n## 目标\n\n" + PLACEHOLDER +
            "\n\n## 义务\n\n- owner: " + PLACEHOLDER + "\n- stale_after: " + PLACEHOLDER + "\n",
    "rationale": "# 设计理由：<标题>\n\n" + PLACEHOLDER +
                 "\n\n## 为什么\n\n" + PLACEHOLDER + "\n",
    "reference": "# 参考：<标题>\n\n" + PLACEHOLDER + "\n",
    "record": "# 记录：<标题>\n\n" + PLACEHOLDER + "\n",
}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def active_contracts(contracts: set[str] | frozenset[str] | None) -> set[str]:
    """默认启用全部文档判据；显式传空集仅用于对照测试，不供 CLI 缩范围。"""
    return set(DEFAULT_CONTRACTS) if contracts is None else set(contracts)


def is_blank_meta(value: object) -> bool:
    """占位符、空白与非字符串都视为元数据缺失，不得被当作已填写。"""
    if not isinstance(value, str) or not value.strip():
        return True
    return PLACEHOLDER in value


def has_covers(meta: object) -> bool:
    if not isinstance(meta, dict):
        return False
    covers = meta.get("covers") or {}
    if not isinstance(covers, dict):
        return False
    return bool(covers.get("codes")) or bool(covers.get("decisions"))


def _parse_day(value: object) -> date | None:
    if is_blank_meta(value):
        return None
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        return None


def as_of_date(root: Path | None = None, ledger: dict | None = None,
               as_of: object = None) -> date | None:
    """过期判定的基准日：显式 as_of 优先，否则从账本 last_updated 派生。

    永不回落到机器当前时间，保证同一账本重算结果一致。
    """
    explicit = _parse_day(as_of)
    if explicit is not None:
        return explicit
    if ledger is None and root is not None:
        try:
            ledger = _load_ledger(root)
        except (OSError, ValueError):
            ledger = {}
    raw = (ledger or {}).get("last_updated")
    return _parse_day(raw)


def _registry_path(root: Path) -> Path:
    return root / "governance" / "DECISION_LEDGER.json"


def _load_registry(root: Path) -> dict:
    p = _registry_path(root)
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data.get("docs", {}).get("registry", {})


def _load_ledger(root: Path) -> dict:
    data = json.loads(_registry_path(root).read_text(encoding="utf-8"))
    return data


def _history_append(ledger: dict, kind: str, detail: dict) -> None:
    """只追加事件，不改能力模型状态：沿用末事件 state_digest 与指纹。"""
    hist = ledger.setdefault("history", {})
    events = hist.setdefault("events", [])
    last = events[-1] if events else {}
    fp = last.get("fingerprint_after") or "0000000000000000"
    events.append({
        "seq": int(last.get("seq", 0)) + 1,
        "ts": str(ledger.get("last_updated") or last.get("ts") or "1970-01-01T00:00:00Z"),
        "type": kind,
        "fingerprint_before": fp,
        "fingerprint_after": fp,
        "changes": detail,
        "state_digest": json.loads(json.dumps(last.get("state_digest") or {})),
        "trigger": detail.get("approved_by", "doc-lifecycle"),
        "note": "文档生命周期写入：能力模型未变，指纹与末事件保持一致",
    })


def _save_ledger(root: Path, ledger: dict) -> None:
    _registry_path(root).write_text(
        json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _classify(path: str, text: str) -> str:
    # 两类机器派生文档：生成器落盘的投影 + 测试记录。两者都没有独立的人工审阅日期。
    if path.startswith("docs/generated/") or (
            path.startswith("docs/test_records/") and path.endswith("_TEST_RECORD.md")):
        return "derived"
    # 归档文档是历史记录；须先于 plan 关键词判断。
    if path.startswith("docs/archive/"):
        return "record"
    if any(h in path or h in text[:400] for h in PLAN_HINTS):
        return "plan"
    if path.endswith("STANDARD.md") or re.match(r"docs/\d\d-", path):
        return "rationale"
    return "reference"


def seed(root: Path, approved_by: str) -> dict:
    """确定性初判并写入账本 docs.registry；不写 current、不新建第二登记表。"""
    if not approved_by.strip():
        return {"schema": SCHEMA, "command": "seed", "status": "error",
                "reason": "seed 必须给出批准人（--approved-by），禁止匿名播种"}
    docs = _scan(root)
    ledger = _load_ledger(root)
    existing = (ledger.get("docs", {}) or {}).get("registry", {}) or {}
    wanted: dict[str, dict] = {}
    for doc in docs:
        path = doc["path"]
        text = (root / path).read_text(encoding="utf-8")
        wanted[path] = {
            "kind": _classify(path, text),
            "status": "draft",
            "source_hash": doc.get("source_hash", ""),
            "generated_from": None,
            "verified": [],
            "covers": {"codes": sorted(set(CODE_RE.findall(text))),
                       "decisions": sorted(set(DECISION_RE.findall(text)))},
            "owner": None,
            "role": None,
            "stale_after": None,
            "approved_by": approved_by,
        }
    if existing == wanted:
        return {"schema": SCHEMA, "command": "seed", "status": "noop", "draft": len(wanted),
                "reason": "登记已一致，未写账本、未追加事件"}
    added = sorted(set(wanted) - set(existing))
    removed = sorted(set(existing) - set(wanted))
    modified = sorted(p for p in set(wanted) & set(existing) if wanted[p] != existing[p])
    ledger.setdefault("docs", {})["registry"] = wanted
    _history_append(ledger, "doc_registry_seed", {
        "approved_by": approved_by, "role": "writer",
        "added": added, "removed": removed, "modified": modified,
        "initial_status": "draft", "current_count": 0,
    })
    _save_ledger(root, ledger)
    return {"schema": SCHEMA, "command": "seed", "status": "seeded",
            "draft": len(wanted), "added": len(added), "removed": len(removed),
            "modified": len(modified),
            "approved_by": approved_by, "registry": "governance/DECISION_LEDGER.json#docs.registry"}


def approve(root: Path, doc: str, status: str, signed_by: str,
            reason: str, source_hash: str = "") -> dict:
    """把登记状态改为 current 必须同时有人工签名与可复算 source_hash。"""
    if status != "current":
        return {"schema": SCHEMA, "command": "approve", "status": "error",
                "reason": "仅允许人工把 draft/suspect 升为 current；不得直接写 verified"}
    if not signed_by.strip() or not reason.strip():
        return {"schema": SCHEMA, "command": "approve", "status": "error",
                "reason": "升 current 必须同时给出签名与理由，无签名一律拒绝"}
    ledger = _load_ledger(root)
    reg = (ledger.get("docs", {}) or {}).get("registry", {}) or {}
    meta = reg.get(doc)
    if not isinstance(meta, dict):
        return {"schema": SCHEMA, "command": "approve", "status": "error",
                "reason": "文档未登记于 docs.registry，请先 seed"}
    p = root / doc
    if not p.exists():
        return {"schema": SCHEMA, "command": "approve", "status": "error",
                "reason": "文档不存在"}
    actual = _sha(p.read_text(encoding="utf-8"))
    if source_hash and source_hash != actual:
        return {"schema": SCHEMA, "command": "approve", "status": "error",
                "reason": "source_hash 与当前正文不一致，禁止凭空批准"}
    meta["status"] = "current"
    meta["source_hash"] = actual
    meta["generated_from"] = meta.get("generated_from") or "人工复核正文（签名背书）"
    meta["verified"] = {"signed_by": signed_by, "reason": reason, "at": _now(),
                        "source_hash": actual}
    _history_append(ledger, "doc_registry_approve", {
        "approved_by": signed_by, "role": "writer",
        "doc": doc, "status": "current", "reason": reason,
    })
    _save_ledger(root, ledger)
    return {"schema": SCHEMA, "command": "approve", "status": "current",
            "path": doc, "signed_by": signed_by, "source_hash": actual}


def batch_owner(root: Path, spec_path: str, signed_by: str, approved_by: str,
                reason: str, dry_run: bool = False) -> dict:
    """按目录批次人工批准 owner/role：签名 + 逐篇 sha256 范围 + 理由，缺一 fail-closed。

    第一性原理：owner 是「谁负责」的声明，不是「已核验」的背书。因此本命令
    *只* 写 owner / role（stale_after 只在规格显式给出真实日期时写），结构性地
    不写 status / verified / source_hash / covers / generated_from：
      - 已登记文档保留 status（含 suspect）与登记 source_hash，绝不自动 clear；
      - 未登记文档按 draft 登记并带入 live source_hash，绝不 current；
    批准事件单独进入历史链，带签名、批准人、逐篇 sha256 范围与理由。
    """
    cmd = {"schema": SCHEMA, "command": "batch-owner"}
    if not signed_by.strip() or not approved_by.strip() or not reason.strip():
        return {**cmd, "status": "error",
                "reason": "批次批准必须同时给出 --signed-by / --approved-by / --reason"}
    try:
        spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {**cmd, "status": "error", "reason": f"规格文件不可读：{exc}"}
    if not isinstance(spec, dict) or spec.get("schema") not in VALID_BATCH_SCHEMAS:
        return {**cmd, "status": "error",
                "reason": f"规格 schema 必须为 {sorted(VALID_BATCH_SCHEMAS)}"}
    spec_v2 = spec.get("schema") == BATCH_SPEC_SCHEMA_V2
    batch = str(spec.get("batch") or "").strip()
    scope = spec.get("scope")
    if not batch or not isinstance(scope, list) or not scope:
        return {**cmd, "status": "error", "reason": "规格必须给出非空 batch 与 scope[]"}
    forbidden = {"status", "verified", "source_hash", "covers", "generated_from"}
    seen: set[str] = set()
    resolved: list[dict] = []
    for item in scope:
        if not isinstance(item, dict):
            return {**cmd, "status": "error", "reason": "scope 条目必须是对象"}
        bad = forbidden & set(item)
        if bad:
            return {**cmd, "status": "error",
                    "reason": f"scope 条目不得携带信任字段：{sorted(bad)}"}
        path = str(item.get("path") or "")
        if not path.startswith("docs/") or ".." in Path(path).parts or path in seen:
            return {**cmd, "status": "error",
                    "reason": f"非法或重复 scope 路径：{path or '<空>'}"}
        seen.add(path)
        p = root / path
        if not p.is_file():
            return {**cmd, "status": "error", "reason": f"文档不存在：{path}"}
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return {**cmd, "status": "error", "reason": f"文档不可读：{path}"}
        owner, role = str(item.get("owner") or ""), str(item.get("role") or "")
        if any(is_blank_meta(v) for v in (owner, role)):
            return {**cmd, "status": "error", "reason": f"owner/role 不得占位：{path}"}
        date = item.get("stale_after")
        if date is not None and _parse_day(date) is None:
            return {**cmd, "status": "error", "reason": f"stale_after 必须为真实日期：{path}"}
        policy = item.get("staleness_policy")
        if policy is not None and policy not in VALID_STALENESS_POLICIES:
            return {**cmd, "status": "error",
                    "reason": f"staleness_policy 非法：{path} -> {policy}"}
        kind = item.get("kind") or _classify(path, "")
        if policy == "source_hash":
            if not spec_v2:
                return {**cmd, "status": "error",
                        "reason": f"staleness_policy=source_hash 需要 schema {BATCH_SPEC_SCHEMA_V2}"}
            if kind != "derived":
                return {**cmd, "status": "error",
                        "reason": f"source_hash 型过期语义仅允许 derived：{path}"}
            if date is not None:
                return {**cmd, "status": "error",
                        "reason": f"source_hash 型不得同时给日期型 stale_after：{path}"}
        if policy == "date" and date is None:
            return {**cmd, "status": "error",
                    "reason": f"staleness_policy=date 必须给真实 stale_after：{path}"}
        resolved.append({"path": path, "owner": owner, "role": role,
                         "stale_after": date, "kind": kind,
                         "staleness_policy": policy,
                         "source_hash": _sha(text)})

    ledger = _load_ledger(root)
    reg = (ledger.get("docs", {}) or {}).get("registry", {}) or {}
    added: list[str] = []
    modified: list[str] = []
    for entry in resolved:
        path = entry["path"]
        meta = reg.get(path)
        if isinstance(meta, dict):
            new = dict(meta)
            # 结构性白名单：只更新声明字段，其余原样保留。
            new["owner"] = entry["owner"]
            new["role"] = entry["role"]
            if entry["staleness_policy"] == "source_hash":
                new["stale_after"] = None
                new["staleness_policy"] = "source_hash"
            else:
                if entry["stale_after"] is not None:
                    new["stale_after"] = entry["stale_after"]
                if spec_v2 and entry["staleness_policy"] == "date":
                    new["staleness_policy"] = "date"
            if new != meta:
                modified.append(path)
            reg[path] = new
        else:
            kind = entry["kind"]
            if kind not in VALID_KINDS:
                return {**cmd, "status": "error",
                        "reason": f"非法 kind：{path} -> {kind}"}
            new_entry = {
                "kind": kind, "status": "draft", "source_hash": entry["source_hash"],
                "generated_from": None, "verified": [],
                "covers": {"codes": [], "decisions": []},
                "owner": entry["owner"], "role": entry["role"],
                "stale_after": entry["stale_after"], "approved_by": approved_by,
            }
            if entry["staleness_policy"] == "source_hash":
                new_entry["stale_after"] = None
                new_entry["staleness_policy"] = "source_hash"
            elif spec_v2 and entry["staleness_policy"] == "date":
                new_entry["staleness_policy"] = "date"
            reg[path] = new_entry
            added.append(path)
    ledger.setdefault("docs", {})["registry"] = reg
    scope_digests = [{"path": e["path"], "source_hash": e["source_hash"]}
                     for e in resolved]
    if not added and not modified:
        return {**cmd, "status": "noop", "batch": batch, "scope": len(resolved),
                "scope_digests": scope_digests,
                "reason": "声明字段已一致，未写账本、未追加历史事件"}
    if dry_run:
        projected = gate(root, registry=reg)
        return {**cmd, "status": "dry-run", "batch": batch, "scope": len(resolved),
                "scope_digests": scope_digests, "added": len(added),
                "modified": len(modified), "signed_by": signed_by,
                "approved_by": approved_by, "reason": reason,
                "projected_gate": {
                    "status": projected["status"], "counts": projected["counts"],
                    "metrics": projected["metrics"],
                }}
    writable = ["owner", "role"]
    if any(e["staleness_policy"] == "source_hash" for e in resolved):
        writable.append("staleness_policy")
    if any(e["stale_after"] is not None for e in resolved):
        writable.append("stale_after")
    _history_append(ledger, "doc_registry_owner_batch", {
        "approved_by": approved_by, "signed_by": signed_by,
        "role": "writer", "batch": batch, "reason": reason,
        "scope": scope_digests, "writable_fields": writable,
        "added": added, "modified": modified, "current_count": 0,
        "note": "批次只声明 owner/role 与过期语义，不写 current/verified/source_hash；suspect 原样保留",
    })
    _save_ledger(root, ledger)
    return {**cmd, "status": "approved", "batch": batch,
            "scope": len(resolved), "scope_digests": scope_digests,
            "added": len(added), "modified": len(modified),
            "signed_by": signed_by, "approved_by": approved_by, "reason": reason}


def batch_cover(root: Path, spec_path: str, signed_by: str, approved_by: str,
                reason: str, dry_run: bool = False) -> dict:
    """人工批准 covers.codes / covers.decisions：签名 + 逐篇 sha256 范围 + 理由。

    第一性原理：覆盖关系是语义判断，不能由门禁自动补写，也不能借批次顺手改信任。
    本命令只写 registry 的 `covers` 字段；未登记文档一律 fail-closed。
    """
    cmd = {"schema": SCHEMA, "command": "batch-cover"}
    if not signed_by.strip() or not approved_by.strip() or not reason.strip():
        return {**cmd, "status": "error",
                "reason": "批次批准必须同时给出 --signed-by / --approved-by / --reason"}
    try:
        spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {**cmd, "status": "error", "reason": f"规格文件不可读：{exc}"}
    if not isinstance(spec, dict) or spec.get("schema") != COVER_BATCH_SPEC_SCHEMA:
        return {**cmd, "status": "error",
                "reason": f"规格 schema 必须为 {COVER_BATCH_SPEC_SCHEMA}"}
    batch = str(spec.get("batch") or "").strip()
    scope = spec.get("scope")
    if not batch or not isinstance(scope, list) or not scope:
        return {**cmd, "status": "error", "reason": "规格必须给出非空 batch 与 scope[]"}
    forbidden = {"status", "verified", "source_hash", "owner", "role",
                 "stale_after", "staleness_policy", "generated_from"}
    seen: set[str] = set()
    resolved: list[dict] = []
    decision_re = re.compile(r"^D-\d+$")
    for item in scope:
        if not isinstance(item, dict):
            return {**cmd, "status": "error", "reason": "scope 条目必须是对象"}
        bad = forbidden & set(item)
        if bad:
            return {**cmd, "status": "error",
                    "reason": f"scope 条目不得携带非覆盖字段：{sorted(bad)}"}
        path = str(item.get("path") or "")
        if not path.startswith("docs/") or ".." in Path(path).parts or path in seen:
            return {**cmd, "status": "error",
                    "reason": f"非法或重复 scope 路径：{path or '<空>'}"}
        seen.add(path)
        p = root / path
        if not p.is_file():
            return {**cmd, "status": "error", "reason": f"文档不存在：{path}"}
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return {**cmd, "status": "error", "reason": f"文档不可读：{path}"}
        codes = item.get("codes") or []
        decisions = item.get("decisions") or []
        if not isinstance(codes, list) or not isinstance(decisions, list):
            return {**cmd, "status": "error", "reason": f"codes/decisions 必须是数组：{path}"}
        if not codes and not decisions:
            return {**cmd, "status": "error", "reason": f"覆盖契约不得同时为空：{path}"}
        for code in codes:
            if not isinstance(code, str) or not CODE_RE.fullmatch(code.strip()):
                return {**cmd, "status": "error", "reason": f"非法能力编码：{path} -> {code}"}
        for decision in decisions:
            if not isinstance(decision, str) or not decision_re.fullmatch(decision.strip()):
                return {**cmd, "status": "error",
                        "reason": f"非法决策编号：{path} -> {decision}"}
        resolved.append({
            "path": path,
            "codes": sorted({c.strip() for c in codes}),
            "decisions": sorted({d.strip() for d in decisions}),
            "source_hash": _sha(text),
        })

    ledger = _load_ledger(root)
    reg = (ledger.get("docs", {}) or {}).get("registry", {}) or {}
    modified: list[str] = []
    for entry in resolved:
        meta = reg.get(entry["path"])
        if not isinstance(meta, dict):
            return {**cmd, "status": "error",
                    "reason": f"文档未登记，不能只补覆盖契约：{entry['path']}"}
        new = dict(meta)
        new["covers"] = {"codes": entry["codes"], "decisions": entry["decisions"]}
        if new != meta:
            modified.append(entry["path"])
            reg[entry["path"]] = new
    scope_digests = [{"path": e["path"], "source_hash": e["source_hash"]}
                     for e in resolved]
    if not modified:
        return {**cmd, "status": "noop", "batch": batch, "scope": len(resolved),
                "scope_digests": scope_digests,
                "reason": "覆盖契约已一致，未写账本、未追加历史事件"}
    ledger.setdefault("docs", {})["registry"] = reg
    if dry_run:
        projected = gate(root, registry=reg)
        return {**cmd, "status": "dry-run", "batch": batch, "scope": len(resolved),
                "scope_digests": scope_digests, "modified": len(modified),
                "signed_by": signed_by, "approved_by": approved_by, "reason": reason,
                "projected_gate": {
                    "status": projected["status"], "counts": projected["counts"],
                    "metrics": projected["metrics"],
                }}
    _history_append(ledger, "doc_registry_cover_batch", {
        "approved_by": approved_by, "signed_by": signed_by,
        "role": "writer", "batch": batch, "reason": reason,
        "scope": scope_digests, "writable_fields": ["covers"],
        "modified": modified, "current_count": 0,
        "note": "批次只声明覆盖契约，不写 owner/role/过期语义/信任字段",
    })
    _save_ledger(root, ledger)
    return {**cmd, "status": "approved", "batch": batch, "scope": len(resolved),
            "scope_digests": scope_digests, "modified": len(modified),
            "signed_by": signed_by, "approved_by": approved_by, "reason": reason}


def batch_refresh(root: Path, spec_path: str, signed_by: str, approved_by: str,
                  reason: str, dry_run: bool = False) -> dict:
    """刷新派生文档的 source_hash：仅面向 source_hash 型派生文档，签名入历史链。

    生成器重跑会让派生正文与登记摘要不一致；这是机器副本的重新绑定，不是人工复核。
    因此只写 source_hash，绝不写 status / verified / covers / owner / role / 过期语义。
    """
    cmd = {"schema": SCHEMA, "command": "batch-refresh"}
    if not signed_by.strip() or not approved_by.strip() or not reason.strip():
        return {**cmd, "status": "error",
                "reason": "批次批准必须同时给出 --signed-by / --approved-by / --reason"}
    try:
        spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {**cmd, "status": "error", "reason": f"规格文件不可读：{exc}"}
    if not isinstance(spec, dict) or spec.get("schema") != REFRESH_BATCH_SPEC_SCHEMA:
        return {**cmd, "status": "error",
                "reason": f"规格 schema 必须为 {REFRESH_BATCH_SPEC_SCHEMA}"}
    batch = str(spec.get("batch") or "").strip()
    scope = spec.get("scope")
    if not batch or not isinstance(scope, list) or not scope:
        return {**cmd, "status": "error", "reason": "规格必须给出非空 batch 与 scope[]"}
    forbidden = {"status", "verified", "covers", "owner", "role",
                 "stale_after", "staleness_policy", "generated_from"}
    seen: set[str] = set()
    resolved: list[dict] = []
    for item in scope:
        if not isinstance(item, dict):
            return {**cmd, "status": "error", "reason": "scope 条目必须是对象"}
        bad = forbidden & set(item)
        if bad:
            return {**cmd, "status": "error",
                    "reason": f"scope 条目不得携带非刷新字段：{sorted(bad)}"}
        path = str(item.get("path") or "")
        if not path.startswith("docs/") or ".." in Path(path).parts or path in seen:
            return {**cmd, "status": "error",
                    "reason": f"非法或重复 scope 路径：{path or '<空>'}"}
        seen.add(path)
        p = root / path
        if not p.is_file():
            return {**cmd, "status": "error", "reason": f"文档不存在：{path}"}
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return {**cmd, "status": "error", "reason": f"文档不可读：{path}"}
        resolved.append({"path": path, "source_hash": _sha(text)})

    ledger = _load_ledger(root)
    reg = (ledger.get("docs", {}) or {}).get("registry", {}) or {}
    modified: list[str] = []
    for entry in resolved:
        meta = reg.get(entry["path"])
        if not isinstance(meta, dict):
            return {**cmd, "status": "error",
                    "reason": f"文档未登记，不能刷新摘要：{entry['path']}"}
        if (str(meta.get("kind", "")).lower() != "derived" or
                str(meta.get("staleness_policy") or "") != "source_hash"):
            return {**cmd, "status": "error",
                    "reason": f"只允许 source_hash 型派生文档刷新：{entry['path']}"}
        new = dict(meta)
        new["source_hash"] = entry["source_hash"]
        if new != meta:
            modified.append(entry["path"])
            reg[entry["path"]] = new
    scope_digests = [{"path": e["path"], "source_hash": e["source_hash"]}
                     for e in resolved]
    if not modified:
        return {**cmd, "status": "noop", "batch": batch, "scope": len(resolved),
                "scope_digests": scope_digests,
                "reason": "派生摘要已一致，未写账本、未追加历史事件"}
    ledger.setdefault("docs", {})["registry"] = reg
    if dry_run:
        projected = gate(root, registry=reg)
        return {**cmd, "status": "dry-run", "batch": batch, "scope": len(resolved),
                "scope_digests": scope_digests, "modified": len(modified),
                "signed_by": signed_by, "approved_by": approved_by, "reason": reason,
                "projected_gate": {
                    "status": projected["status"], "counts": projected["counts"],
                    "metrics": projected["metrics"],
                }}
    _history_append(ledger, "doc_registry_derived_refresh", {
        "approved_by": approved_by, "signed_by": signed_by,
        "role": "writer", "batch": batch, "reason": reason,
        "scope": scope_digests, "writable_fields": ["source_hash"],
        "modified": modified, "current_count": 0,
        "note": "生成器重跑后的派生摘要重绑；不改状态、信任、覆盖与人工义务",
    })
    _save_ledger(root, ledger)
    return {**cmd, "status": "approved", "batch": batch, "scope": len(resolved),
            "scope_digests": scope_digests, "modified": len(modified),
            "signed_by": signed_by, "approved_by": approved_by, "reason": reason}


def batch_rebind(root: Path, spec_path: str, signed_by: str, approved_by: str,
                 reason: str, dry_run: bool = False) -> dict:
    """手写文档的摘要重绑：必须有既有人工批准事件证明当前正文已被背书。

    只写 source_hash；结构性地不碰 status / verified / covers / owner / role /
    过期语义。与 batch-refresh 的区别是：后者面向生成器副本，前者面向人写正文，
    且必须逐篇证明「当前正文 hash」曾出现在带签名的人工批准 scope 中。
    """
    cmd = {"schema": SCHEMA, "command": "batch-rebind"}
    if not signed_by.strip() or not approved_by.strip() or not reason.strip():
        return {**cmd, "status": "error",
                "reason": "批次批准必须同时给出 --signed-by / --approved-by / --reason"}
    try:
        spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {**cmd, "status": "error", "reason": f"规格文件不可读：{exc}"}
    if not isinstance(spec, dict) or spec.get("schema") != REBIND_BATCH_SPEC_SCHEMA:
        return {**cmd, "status": "error",
                "reason": f"规格 schema 必须为 {REBIND_BATCH_SPEC_SCHEMA}"}
    batch = str(spec.get("batch") or "").strip()
    scope = spec.get("scope")
    if not batch or not isinstance(scope, list) or not scope:
        return {**cmd, "status": "error", "reason": "规格必须给出非空 batch 与 scope[]"}
    forbidden = {"status", "verified", "covers", "owner", "role",
                 "stale_after", "staleness_policy", "generated_from"}
    hash_re = re.compile(r"^[0-9a-f]{16}$")
    seen: set[str] = set()
    resolved: list[dict] = []
    for item in scope:
        if not isinstance(item, dict):
            return {**cmd, "status": "error", "reason": "scope 条目必须是对象"}
        bad = forbidden & set(item)
        if bad:
            return {**cmd, "status": "error",
                    "reason": f"scope 条目不得携带非重绑字段：{sorted(bad)}"}
        path = str(item.get("path") or "")
        if not path.startswith("docs/") or ".." in Path(path).parts or path in seen:
            return {**cmd, "status": "error",
                    "reason": f"非法或重复 scope 路径：{path or '<空>'}"}
        seen.add(path)
        p = root / path
        if not p.is_file():
            return {**cmd, "status": "error", "reason": f"文档不存在：{path}"}
        expected = str(item.get("source_hash") or "").strip()
        if not hash_re.fullmatch(expected):
            return {**cmd, "status": "error",
                    "reason": f"source_hash 必须为 16 位小写 sha256：{path}"}
        try:
            actual = _sha(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            return {**cmd, "status": "error", "reason": f"文档不可读：{path}"}
        if actual != expected:
            return {**cmd, "status": "error",
                    "reason": f"期望摘要与当前正文不一致：{path} -> {actual}"}
        resolved.append({"path": path, "source_hash": actual})

    ledger = _load_ledger(root)
    reg = (ledger.get("docs", {}) or {}).get("registry", {}) or {}
    approved: set[tuple[str, str]] = set()
    for event in (ledger.get("history", {}) or {}).get("events", []):
        if event.get("type") != "doc_registry_owner_batch":
            continue
        changes = event.get("changes") or {}
        if not changes.get("signed_by") or not changes.get("approved_by"):
            continue
        for item in changes.get("scope") or []:
            if isinstance(item, dict) and item.get("path") and item.get("source_hash"):
                approved.add((str(item["path"]), str(item["source_hash"])))

    modified: list[str] = []
    for entry in resolved:
        meta = reg.get(entry["path"])
        if not isinstance(meta, dict):
            return {**cmd, "status": "error",
                    "reason": f"文档未登记，不能只重绑摘要：{entry['path']}"}
        if str(meta.get("kind", "")).lower() == "derived":
            return {**cmd, "status": "error",
                    "reason": f"派生文档请用 batch-refresh：{entry['path']}"}
        if (entry["path"], entry["source_hash"]) not in approved:
            return {**cmd, "status": "error",
                    "reason": f"当前正文缺少已签名人工批准 scope 证明：{entry['path']}"}
        new = dict(meta)
        new["source_hash"] = entry["source_hash"]
        if new != meta:
            modified.append(entry["path"])
            reg[entry["path"]] = new
    if not modified:
        return {**cmd, "status": "noop", "batch": batch, "scope": len(resolved),
                "reason": "摘要已一致，未写账本、未追加历史事件"}

    ledger.setdefault("docs", {})["registry"] = reg
    if dry_run:
        projected = gate(root, registry=reg)
        return {**cmd, "status": "dry-run", "batch": batch, "scope": len(resolved),
                "modified": len(modified), "signed_by": signed_by,
                "approved_by": approved_by, "reason": reason,
                "projected_gate": {
                    "status": projected["status"], "counts": projected["counts"],
                    "metrics": projected["metrics"],
                }}
    _history_append(ledger, "doc_registry_sourcehash_rebind", {
        "approved_by": approved_by, "signed_by": signed_by,
        "role": "writer", "batch": batch, "reason": reason,
        "scope": [{"path": e["path"], "source_hash": e["source_hash"]} for e in resolved],
        "writable_fields": ["source_hash"], "modified": modified, "current_count": 0,
        "note": "手写正文的已批准摘要重绑；不改状态、信任、覆盖与人工义务",
    })
    _save_ledger(root, ledger)
    return {**cmd, "status": "approved", "batch": batch, "scope": len(resolved),
            "modified": len(modified), "signed_by": signed_by,
            "approved_by": approved_by, "reason": reason}


def gate(root: Path, strict: bool = False, as_of: object = None,
         registry: dict | None = None) -> dict:
    """统一门禁节：默认 warn 不阻断；--strict 才让退出码非 0。"""
    report = check(root, as_of=as_of, registry=registry)
    issues = report["issues"]
    counts: dict[str, int] = {}
    for item in issues:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    counts["trust"] = sum(1 for c in report["checks"]
                          if c["id"] in ("doc_trust", "doc_coverage", "doc_obligation")
                          and c["status"] == "warn")
    has_problem = bool(issues) or counts["trust"] > 0
    return {"schema": SCHEMA, "command": "gate", "mode": "strict" if strict else "shadow",
            "status": "fail" if (strict and has_problem) else ("warn" if has_problem else "ok"),
            "counts": counts, "metrics": report["metrics"], "as_of": report["as_of"],
            "issues": [{"path": i.get("path", ""), "status": i["status"],
                        "reason": i.get("reason", "")} for i in issues],
            "trust_warnings": [c for c in report["checks"]
                               if c["status"] == "warn" and c["id"] in
                               ("doc_trust", "doc_coverage", "doc_obligation")]}


LIVE_GLOB = "docs/[0-9][0-9]-*.md"
GENERATED_BLOCK = re.compile(r"(<!-- gen:[\w-]+ -->).*?(<!-- /gen -->)", re.S)
BLOCK_NAME = re.compile(r"<!-- gen:([\w-]+) -->")
ANCHOR_FILE = re.compile(r"<!--\s*claim:\s*(tests/[\w./-]+\.py)::")
PATH_MENTION = re.compile(r"(?<![\w./-])((?:scripts|templates)/[\w./-]*\w)")
BARE_MENTION = re.compile(r"(?<![\w./-])([A-Za-z][\w-]*\.(?:py|sh))\b")
LIVE_BLOCKING = ("orphan", "uncovered", "obligation_missing", "stale", "stale_unknown",
                 "incomplete", "unreadable")
BASELINE_EVENTS = ("doc_sync_init", "doc_baseline_move", "doc_baseline_reset", "doc_impact_ack")
BASELINE_VERSION = 2
LOCK_NAME = ".ledger-write.lock"


def _file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _body_digest(text: str) -> str:
    """正文指纹：不含生成区块，且忽略全部空白，所以只差空白不算更新。"""
    return _sha(re.sub(r"\s+", "", GENERATED_BLOCK.sub(r"\1\2", text)))


def _block_sources(root: Path, names: list[str]) -> list[str]:
    """生成区块的来源文件（来自 gen_doc_blocks.SOURCES；目标项目没有该脚本则为空）。"""
    if not names:
        return []
    try:
        import gen_doc_blocks
    except ImportError:
        return []
    found = ["scripts/gen_doc_blocks.py"] if (root / "scripts/gen_doc_blocks.py").is_file() else []
    for name in names:
        for pattern in gen_doc_blocks.SOURCES.get(name, ()):
            found += [f.relative_to(root).as_posix() for f in root.glob(pattern) if f.is_file()]
    return found


def watched_files(root: Path, text: str, codes: list[str]) -> dict[str, str]:
    """监看清单（自动从正文抽，不需人签）：

    covers 能力的 impl ∪ 正文提到的 scripts/、templates/ 路径（含裸文件名）
    ∪ 生成区块的来源 ∪ 锚点测试文件。活文档自身不计。
    """
    live = {p.relative_to(root).as_posix() for p in root.glob(LIVE_GLOB)}
    paths = set(_covered_impl(root, codes))
    paths |= {m for m in PATH_MENTION.findall(text) if (root / m).is_file()}
    for name in BARE_MENTION.findall(text):
        paths |= {f"{d}/{name}" for d in ("scripts", "templates") if (root / d / name).is_file()}
    paths |= set(_block_sources(root, BLOCK_NAME.findall(text)))
    paths |= {m for m in ANCHOR_FILE.findall(text) if (root / m).is_file()}
    return {rel: _file_sha(root / rel) for rel in sorted(paths - live)}


def _covered_impl(root: Path, codes: list[str]) -> list[str]:
    path = root / "governance" / "registry.json"
    if not codes or not path.is_file():
        return []
    registry = json.loads(path.read_text(encoding="utf-8"))
    projects = registry.get("projects") or [
        {"root": ".", "modules": registry.get("modules") or []}]
    found = []
    for project in projects:
        base = root / str(project.get("root") or ".")
        for module in project.get("modules") or []:
            for cap in module.get("caps") or []:
                if cap.get("code") in codes:
                    for pattern in cap.get("impl") or []:
                        found += [f.relative_to(root).as_posix() for f in base.glob(pattern)
                                  if f.is_file() and "__pycache__" not in f.parts]
    return found


def _baseline_digest(baseline: dict) -> str:
    keep = {k: baseline.get(k) for k in ("body", "files")}
    return _sha(json.dumps(keep, sort_keys=True, ensure_ascii=False))


def _committed_baselines(root: Path) -> dict | None:
    """git HEAD 里账本的基线；非 git 或还没提交过账本返回 None。"""
    import subprocess
    try:
        proc = subprocess.run(["git", "-C", str(root), "show",
                               "HEAD:governance/DECISION_LEDGER.json"],
                              capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            return None
        return (json.loads(proc.stdout).get("docs") or {}).get("sync") or {}
    except (OSError, ValueError):
        return None


def _live_state(root: Path, ledger: dict) -> dict[str, dict]:
    """每篇活文档的当前指纹，以及相对工作账本基线的变化。"""
    docs = ledger.get("docs") or {}
    registry, baselines = docs.get("registry") or {}, docs.get("sync") or {}
    state = {}
    for path in sorted(root.glob(LIVE_GLOB)):
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8")
        covers = (registry.get(rel) or {}).get("covers") or {}
        now = {"body": _body_digest(text),
               "files": watched_files(root, text, covers.get("codes") or [])}
        base = baselines.get(rel)
        if base is not None and base.get("v") != BASELINE_VERSION:
            base = None
        changed = [] if base is None else sorted(
            f for f in set(now["files"]) | set(base["files"])
            if now["files"].get(f) != base["files"].get(f))
        state[rel] = {"now": now, "base": base, "changed": changed,
                      "body_changed": base is not None and now["body"] != base["body"]}
    return state


def _last_baseline_event(ledger: dict, doc: str) -> dict | None:
    for event in reversed((ledger.get("history") or {}).get("events") or []):
        changes = event.get("changes") or {}
        if event.get("type") in BASELINE_EVENTS and changes.get("doc") == doc:
            return event
    return None


def _sync_issue(rel: str, item: dict, ledger: dict | None = None) -> dict | None:
    if item["base"] is None:
        return {"path": rel, "status": "no_baseline", "reason": "尚无基线：运行 sync（finalize 会做）"}
    if ledger is not None:
        last = _last_baseline_event(ledger, rel)
        if last is None or last["changes"].get("baseline_digest") != _baseline_digest(item["base"]):
            return {"path": rel, "status": "baseline_tampered",
                    "reason": "基线与历史里最后一次移动记录不符：基线只能经 sync / ack 移动"}
    if item["changed"] and not item["body_changed"]:
        return {"path": rel, "status": "code_changed", "files": item["changed"],
                "reason": "监看的文件已改：同一提交改本文档正文，或运行 ack 记录理由"}
    if item["changed"] or item["body_changed"]:
        return {"path": rel, "status": "unsynced", "files": item["changed"],
                "reason": "正文已改但基线未落账：运行 sync（finalize 会做）"}
    return None


def live(root: Path, as_of: object = None) -> dict:
    """活文档的阻断门禁，只读。"""
    ledger = _load_ledger(root)
    state = _live_state(root, ledger)
    registry = (ledger.get("docs") or {}).get("registry") or {}
    issues = [i for i in (_sync_issue(rel, item, ledger) for rel, item in state.items()) if i]
    warnings = []
    for item in check(root, as_of=as_of)["issues"]:
        if item.get("path") not in state:
            continue
        row = {"path": item["path"], "status": item["status"], "reason": item.get("reason", "")}
        (issues if item["status"] in LIVE_BLOCKING else warnings).append(row)
    for rel in state:
        meta = registry.get(rel) or {}
        if meta.get("verified") and not (meta.get("source_hash") and meta.get("generated_from")):
            issues.append({"path": rel, "status": "trust",
                           "reason": "有 verified 但缺 source_hash / generated_from"})
    return {"schema": SCHEMA, "command": "live", "status": "fail" if issues else "ok",
            "checked": len(state), "issues": issues, "warnings": warnings}


def _event(ledger: dict, kind: str, detail: dict, who: str) -> None:
    """基线移动记录：时间取当下，不是账本日期；detail 用 acked_by / synced_by，不冒充批准。"""
    events = ledger.setdefault("history", {}).setdefault("events", [])
    last = events[-1] if events else {}
    fp = last.get("fingerprint_after") or "0000000000000000"
    now = _now()
    events.append({
        "seq": int(last.get("seq", 0)) + 1, "ts": now, "at": now, "type": kind,
        "fingerprint_before": fp, "fingerprint_after": fp, "changes": detail,
        "state_digest": json.loads(json.dumps(last.get("state_digest") or {})),
        "trigger": who,
        "note": "活文档基线移动：能力模型未变，指纹与末事件保持一致",
    })


@contextmanager
def _write_lock(root: Path):
    """与网关同一把锁（.ledger-write.lock）；没有 fcntl 的平台降级为无锁。"""
    try:
        import fcntl
    except ImportError:
        yield
        return
    lock = root / LOCK_NAME
    lock.touch(exist_ok=True)
    with lock.open("r+") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _ledger_sha(root: Path) -> str:
    return _file_sha(_registry_path(root))


def _acked(ledger: dict) -> dict[tuple[str, str], str]:
    """ack 过的 (文档, 文件) → 当时的内容摘要。"""
    found = {}
    for event in (ledger.get("history") or {}).get("events") or []:
        if event.get("type") == "doc_impact_ack":
            c = event.get("changes") or {}
            for f, digest in (c.get("files") or {}).items():
                found[(c.get("doc"), f)] = digest
    return found


def sync(root: Path, expect_sha: str = "") -> dict:
    """落基线。参照点是 git 已提交的基线：反复 sync、改了又还原都洗不白。"""
    with _write_lock(root):
        if expect_sha and expect_sha != _ledger_sha(root):
            return {"schema": SCHEMA, "command": "sync", "status": "error",
                    "reason": "账本在读取后被改过（CAS 不一致）"}
        ledger = _load_ledger(root)
        committed = _committed_baselines(root)
        state = _live_state(root, ledger)
        baselines = ledger.setdefault("docs", {}).setdefault("sync", {})
        acked = _acked(ledger)
        blocked, moved = [], False
        for rel, item in state.items():
            working = baselines.get(rel) if (baselines.get(rel) or {}).get("v") == BASELINE_VERSION else None
            ref = (committed or {}).get(rel) if committed is not None else working
            if ref is not None and ref.get("v") != BASELINE_VERSION:
                ref = None
            now = item["now"]
            if ref is None:
                new, kind, why = {**now, "v": BASELINE_VERSION, "seen": []}, "doc_sync_init", "首次落基线"
            else:
                changed = [f for f in set(now["files"]) | set(ref["files"])
                           if now["files"].get(f) != ref["files"].get(f)]
                unacked = sorted(f for f in changed
                                 if acked.get((rel, f)) != now["files"].get(f, "deleted"))
                body_new = now["body"] != ref["body"] and now["body"] not in ref.get("seen", [])
                if unacked and not body_new:
                    blocked.append({"path": rel, "status": "code_changed", "files": unacked,
                                    "reason": "监看的文件已改：同一提交改本文档正文（空白与还原不算），或运行 ack"})
                    new, kind, why = ref, "doc_baseline_reset", "代码已改而正文没有实质更新，基线回到已提交值"
                elif now["body"] == ref["body"] or not body_new:
                    new, kind, why = {**ref, "files": now["files"]}, "", ""
                else:
                    seen = (list(ref.get("seen", [])) + [ref["body"]])[-20:]
                    new = {"v": BASELINE_VERSION, "body": now["body"], "files": now["files"],
                           "seen": seen}
                    kind, why = "doc_baseline_move", "正文已更新，基线随之移动"
            if new == working:
                continue
            baselines[rel] = new
            moved = True
            if kind:
                _event(ledger, kind, {"doc": rel, "reason": why, "synced_by": "doc-lifecycle sync",
                                      "baseline_digest": _baseline_digest(new),
                                      "body": new["body"],
                                      "files": {f: h for f, h in new["files"].items()
                                                if (working or {}).get("files", {}).get(f) != h}},
                       "doc-lifecycle")
            else:  # 只差 ack 过的文件：基线跟随，摘要对应 ack 事件
                last = _last_baseline_event(ledger, rel)
                if last is None or last["changes"].get("baseline_digest") != _baseline_digest(new):
                    _event(ledger, "doc_baseline_move",
                           {"doc": rel, "reason": "跟随已 ack 的文件", "synced_by": "doc-lifecycle sync",
                            "baseline_digest": _baseline_digest(new), "body": new["body"], "files": {}},
                           "doc-lifecycle")
        for rel in set(baselines) - set(state):
            del baselines[rel]
            moved = True
        if moved:
            write_ledger(root / "governance", ledger)
    return {"schema": SCHEMA, "command": "sync", "status": "fail" if blocked else "ok",
            "written": moved, "issues": blocked}


def ack(root: Path, doc: str, agent: str, reason: str, expect_sha: str = "") -> dict:
    """agent 记录「本次代码改动不影响该文档」；只推进该文档的代码基线。"""
    def error(why: str) -> dict:
        return {"schema": SCHEMA, "command": "ack", "status": "error", "reason": why}

    if not agent.strip() or not reason.strip():
        return error("ack 必须同时给出 --agent 与 --reason")
    with _write_lock(root):
        if expect_sha and expect_sha != _ledger_sha(root):
            return error("账本在读取后被改过（CAS 不一致）")
        ledger = _load_ledger(root)
        item = _live_state(root, ledger).get(doc)
        if item is None or item["base"] is None:
            return error("只有已落基线的活文档（docs/NN-*.md）可以 ack")
        if not item["changed"]:
            return error("该文档没有待处理的代码改动")
        names = [Path(f).name for f in item["changed"]] + item["changed"]
        if len(reason.strip()) < 12 or not any(n in reason for n in names):
            return error("理由至少 12 个字符，且要提到受影响的文件名：" + "、".join(
                Path(f).name for f in item["changed"][:5]))
        files = {f: item["now"]["files"].get(f, "deleted") for f in item["changed"]}
        base = {**item["base"], "files": item["now"]["files"]}
        ledger["docs"]["sync"][doc] = base
        _event(ledger, "doc_impact_ack",
               {"doc": doc, "files": files, "reason": reason, "acked_by": agent,
                "baseline_digest": _baseline_digest(base)}, agent)
        write_ledger(root / "governance", ledger)
    return {"schema": SCHEMA, "command": "ack", "status": "acked", "path": doc,
            "files": files, "acked_by": agent, "reason": reason}


def _scan(root: Path) -> list[dict]:
    docs = []
    for p in sorted((root / "docs").rglob("*.md")) if (root / "docs").exists() else []:
        rel = p.relative_to(root).as_posix()
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            docs.append({"path": rel, "status": "unreadable", "reason": "文件不可读"})
            continue
        status = "draft"
        if PLACEHOLDER in text:
            status = "incomplete"
        found = [w for w in STATUS_WORDS if re.search(rf"(?m)^\s*status:\s*{w}\b", text)]
        if found:
            status = found[-1]
        docs.append({"path": rel, "status": status,
                     "source_hash": _sha(text), "generated_at": _now()})
    return docs


def scaffold(root: Path, doc: str, kind: str) -> dict:
    if kind not in VALID_KINDS:
        return {"schema": SCHEMA, "command": "scaffold", "status": "error",
                "reason": f"非法 kind {kind!r}，合法：{sorted(VALID_KINDS)}"}
    target = (root / doc).resolve()
    if not str(target).startswith(str(root.resolve())):
        return {"schema": SCHEMA, "command": "scaffold", "status": "error",
                "reason": "文档路径越出目标目录"}
    if target.exists():
        return {"schema": SCHEMA, "command": "scaffold", "status": "error",
                "reason": "骨架已存在，禁止覆盖既有正文"}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(TEMPLATES[kind], encoding="utf-8")
    return {"schema": SCHEMA, "command": "scaffold", "status": "incomplete",
            "path": doc, "kind": kind,
            "reason": "骨架含待人工填写标记，不得判 compliant"}


def lint(root: Path, contracts: set[str] | frozenset[str] | None = None,
         registry: dict | None = None) -> dict:
    active = active_contracts(contracts)
    docs = _scan(root)
    reg = registry if registry is not None else _load_registry(root)
    issues = []
    covered = 0
    obligation_complete = 0
    obligation_checked = 0
    for d in docs:
        if d["status"] in ("incomplete", "unreadable", "suspect", "stale"):
            issues.append({"path": d["path"], "status": d["status"],
                           "reason": d.get("reason", f"状态词={d['status']}")})
        meta = reg.get(d["path"]) if isinstance(reg.get(d["path"]), dict) else {}
        kind = str(meta.get("kind", "")).lower()
        if d["path"] not in reg and d["status"] != "incomplete":
            issues.append({"path": d["path"], "status": "orphan",
                           "reason": "未登记于 docs.registry"})
        if has_covers(meta):
            covered += 1
        elif CONTRACT_COVERAGE in active:
            issues.append({"path": d["path"], "status": "uncovered",
                           "reason": "covers.codes 与 covers.decisions 均为空"})
        is_skeleton = d["status"] == "incomplete" or kind == "scaffold"
        if not is_skeleton:
            obligation_checked += 1
            # 派生文档的过期语义是 source_hash / 生成器漂移，不是人工审阅日期；
            # 只有显式声明 staleness_policy=source_hash 才豁免日期型字段。
            required = ["owner", "role"]
            if not (kind == "derived" and
                    str(meta.get("staleness_policy") or "") == "source_hash"):
                required.append("stale_after")
            missing = [k for k in required if is_blank_meta(meta.get(k))]
            if missing:
                if CONTRACT_OBLIGATION in active:
                    issues.append({"path": d["path"], "status": "obligation_missing",
                                   "reason": "义务字段缺失：" + ", ".join(missing)})
            else:
                obligation_complete += 1
    ok = not issues
    metrics = {
        "coverage": {
            "id": "covers.codes / covers.decisions",
            "checked": len(docs), "covered": covered,
            "count": len(docs) - covered,
            "ratio": f"{covered}/{len(docs)}",
            "status": "n/a" if not docs else ("pass" if covered == len(docs) else "warn"),
        },
        "obligation": {
            "id": "owner / role / stale_after",
            "checked": obligation_checked, "complete": obligation_complete,
            "count": obligation_checked - obligation_complete,
            "status": ("n/a" if not obligation_checked else
                       ("pass" if obligation_complete == obligation_checked else "warn")),
        },
        "orphan": {
            "id": "docs.registry 登记",
            "checked": len(docs),
            "count": sum(1 for i in issues if i["status"] == "orphan"),
        },
        "incomplete": {
            "id": "_scan 占位符 / 状态词",
            "checked": len(docs),
            "count": sum(1 for d in docs
                         if d["status"] in ("incomplete", "unreadable", "suspect", "stale")),
        },
    }
    return {"schema": SCHEMA, "command": "lint", "docs": docs, "issues": issues,
            "status": "ok" if ok else "incomplete", "metrics": metrics,
            "summary": {"total": len(docs), "issues": len(issues)}}


def mark_stale(root: Path, doc: str, reason: str) -> dict:
    if not reason.strip():
        return {"schema": SCHEMA, "command": "mark-stale", "status": "error",
                "reason": "mark-stale 必须给出原因"}
    p = root / doc
    if not p.exists():
        return {"schema": SCHEMA, "command": "mark-stale", "status": "error",
                "reason": "文档不存在"}
    return {"schema": SCHEMA, "command": "mark-stale", "status": "suspect",
            "path": doc, "reason": reason, "at": _now(),
            "hint": "状态裁决须由 writer 角色经网关写入 docs.registry；本工具不写账本"}


def clear_suspect(root: Path, doc: str, signed_by: str, reason: str) -> dict:
    if not signed_by.strip() or not reason.strip():
        return {"schema": SCHEMA, "command": "clear-suspect", "status": "error",
                "reason": "clear-suspect 必须同时给出签名与理由"}
    p = root / doc
    if not p.exists():
        return {"schema": SCHEMA, "command": "clear-suspect", "status": "error",
                "reason": "文档不存在"}
    return {"schema": SCHEMA, "command": "clear-suspect", "status": "cleared",
            "path": doc, "signed_by": signed_by, "reason": reason, "at": _now(),
            "hint": "清除结果须由 writer 角色经网关写回 docs.registry；本工具不写账本"}


def _stale_after_expired(value: object, as_of: date | None = None) -> str:
    """三态：expired / fresh / unknown；缺值、占位符与非法值一律 unknown。"""
    day = _parse_day(value)
    if day is None or as_of is None:
        return "unknown"
    return "expired" if day < as_of else "fresh"


def check(root: Path, as_of: object = None,
          contracts: set[str] | frozenset[str] | None = None,
          registry: dict | None = None) -> dict:
    """文档不变量的只读投影；新判据先 shadow：只告警不改状态。"""
    report = lint(root, contracts=contracts, registry=registry)
    docs = report["docs"]
    reg = registry if registry is not None else _load_registry(root)
    issues = list(report["issues"])
    metrics = dict(report["metrics"])
    try:
        ledger = _load_ledger(root)
    except (OSError, ValueError):
        ledger = {}
    base = as_of_date(root=root, ledger=ledger, as_of=as_of)
    # 登记后正文被手改：source_hash 不再复算得出，标 suspect（不改账本状态）。
    hash_checked = 0
    for path, meta in reg.items():
        if not isinstance(meta, dict) or not meta.get("source_hash"):
            continue
        # source_hash 型派生文档的“漂移”由生成器可复算判据负责（rebuild_docs /
        # gen_test_records / rebuild_all S4/S8），不在文档门禁里重复报人工 suspect；
        # 否则生成器重跑→看板重嵌→账本再变，会形成永不收敛的假红。
        if (str(meta.get("kind", "")).lower() == "derived" and
                str(meta.get("staleness_policy") or "") == "source_hash"):
            continue
        hash_checked += 1
        live = next((d for d in docs if d["path"] == path), None)
        if live and live.get("source_hash") != meta["source_hash"]:
            issues.append({"path": path, "status": "suspect",
                           "reason": "正文与登记 source_hash 不一致，需人工复核"})
    suspect_count = sum(1 for i in issues if i["status"] == "suspect")
    metrics["suspect"] = {
        "id": "source_hash 复算", "checked": hash_checked, "count": suspect_count,
        "n_a": not hash_checked,
        "status": "n/a" if not hash_checked else ("pass" if not suspect_count else "warn"),
    }
    checks = []
    # 1 覆盖完整：registry 声明存在 + 每篇文档有真实 covers。
    missing = [p for p in reg if not (root / p).exists()]
    uncovered = [i["path"] for i in issues if i["status"] == "uncovered"]
    coverage_bad = sorted(set(missing) | set(uncovered))
    cover_detail = f"，真实覆盖 {metrics['coverage']['ratio']}"
    checks.append({"id": "doc_coverage", "status": "pass" if not coverage_bad else "warn",
                   "detail": ("覆盖完整" + cover_detail) if not coverage_bad
                             else f"未覆盖：{coverage_bad}{cover_detail}"})
    # 2 派生可复算：骨架/状态词可从文件复算（_scan 已复算）。
    recomputable = all("status" in d and "source_hash" in d for d in docs)
    checks.append({"id": "doc_derived", "status": "pass" if recomputable else "warn",
                   "detail": "派生可复算"})
    # 3 信任一致：verified 必须同时具备 source_hash 与 generated_from。
    bad_trust = [d["path"] for d in docs if d["status"] == "verified"
                 and not (d.get("source_hash") and d.get("generated_at"))]
    for path, meta in reg.items():
        v = meta.get("verified") if isinstance(meta, dict) else None
        if v and not (meta.get("source_hash") and meta.get("generated_from")):
            bad_trust.append(path)
    checks.append({"id": "doc_trust", "status": "pass" if not bad_trust else "warn",
                   "detail": "信任一致" if not bad_trust else f"异常：{bad_trust}"})
    # 4 义务已声明：非骨架文档必须给出 owner / role / stale_after。
    undeclared = [i["path"] for i in issues if i["status"] == "obligation_missing"]
    undeclared += [d["path"] for d in docs
                   if d["status"] not in ("incomplete", "draft") and d["path"] not in reg]
    undeclared = sorted(set(undeclared))
    checks.append({"id": "doc_obligation", "status": "pass" if not undeclared else "warn",
                   "detail": "义务已声明" if not undeclared else f"缺失：{undeclared}"})
    # 5 无孤儿：孤儿文档即未登记的文档。
    orphans = [i["path"] for i in issues if i["status"] == "orphan"]
    checks.append({"id": "doc_no_orphan", "status": "pass" if not orphans else "warn",
                   "detail": "无孤儿" if not orphans else f"孤儿：{orphans}"})
    # 时间语义：缺值 / 占位符 / 非法值 = unknown，单列告警且不计入 stale。
    # source_hash 型派生文档不看日历：日期型判据对它们 n/a，漂移仍由 source_hash 复算。
    stale_states = {"expired": 0, "fresh": 0, "unknown": 0, "n_a": 0}
    for path, meta in reg.items():
        if not isinstance(meta, dict):
            continue
        derived_hash = (str(meta.get("kind", "")).lower() == "derived" and
                        str(meta.get("staleness_policy") or "") == "source_hash")
        if derived_hash:
            stale_states["n_a"] += 1
            continue
        state = _stale_after_expired(meta.get("stale_after"), base)
        stale_states[state] += 1
        verified = str(meta.get("status", "")) in ("verified", "compliant")
        if state == "expired" and not verified:
            issues.append({"path": path, "status": "stale",
                           "reason": f"stale_after={meta['stale_after']} 已过期且未复核"})
        elif state == "unknown":
            issues.append({"path": path, "status": "stale_unknown",
                           "reason": "stale_after 缺失/非法/占位符，无法判断是否过期"})
    known = stale_states["expired"] + stale_states["fresh"]
    metrics["stale"] = {
        "id": "_stale_after_expired(value, as_of)", "checked": known,
        "count": stale_states["expired"], "fresh": stale_states["fresh"],
        "n_a": stale_states["n_a"],
        "status": "n/a" if not known else ("pass" if not stale_states["expired"] else "warn"),
    }
    metrics["stale_unknown"] = {
        "id": "_stale_after_expired(...) == unknown",
        "checked": stale_states["expired"] + stale_states["fresh"] + stale_states["unknown"],
        "count": stale_states["unknown"],
        "status": "pass" if not stale_states["unknown"] else "warn",
    }
    metrics["trust"] = {
        "id": "doc_trust / doc_coverage / doc_obligation",
        "checked": len(checks),
        "count": sum(1 for c in checks if c["id"] in
                     ("doc_trust", "doc_coverage", "doc_obligation") and c["status"] == "warn"),
    }
    ok = all(c["status"] == "pass" for c in checks) and not issues
    return {"schema": SCHEMA, "command": "check", "mode": "shadow",
            "status": "ok" if ok else "warn", "checks": checks,
            "docs": docs, "issues": issues, "metrics": metrics,
            "as_of": base.isoformat() if base else "n/a",
            "note": "新判据先 shadow：只告警不改状态；升硬门须人批准"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["scaffold", "lint", "mark-stale",
                                        "clear-suspect", "check", "gate", "seed", "approve",
                                        "batch-owner", "batch-cover", "batch-refresh",
                                        "batch-rebind", "live", "sync", "ack"])
    ap.add_argument("--target", default=".", help="项目根目录")
    ap.add_argument("--doc", help="文档相对路径")
    ap.add_argument("--kind", help="骨架类型：plan/rationale/reference/record")
    ap.add_argument("--reason", default="", help="原因")
    ap.add_argument("--agent", default="", help="ack 的执行 agent")
    ap.add_argument("--expect-sha", default="", help="sync / ack 的 CAS：读取时账本文件的 sha256 前 16 位")
    ap.add_argument("--signed-by", default="", help="清除 suspect / 批准 current 的签名人")
    ap.add_argument("--approved-by", default="", help="人工批准人")
    ap.add_argument("--status", default="", help="approve 的目标状态（仅 current）")
    ap.add_argument("--source-hash", default="", help="批准 current 时可复算的正文摘要")
    ap.add_argument("--spec-file", default="", help="batch-owner / batch-cover / batch-refresh / batch-rebind 的规格文件路径")
    ap.add_argument("--dry-run", action="store_true", help="批次命令只预演不写账本")
    ap.add_argument("--as-of", default="", help="过期判定基准日 YYYY-MM-DD；缺省从账本 last_updated 派生")
    ap.add_argument("--strict", action="store_true", help="gate 遇告警时阻断（默认只告警）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args(argv)
    root = Path(args.target).resolve()
    if args.command in ("scaffold", "mark-stale", "clear-suspect", "approve") and not args.doc:
        print("doc-lifecycle: --doc 必填", file=sys.stderr)
        return 2
    fn = {
        "scaffold": lambda: scaffold(root, args.doc, args.kind or "plan"),
        "lint": lambda: lint(root),
        "live": lambda: live(root, as_of=args.as_of or None),
        "sync": lambda: sync(root, args.expect_sha),
        "ack": lambda: ack(root, args.doc or "", args.agent, args.reason, args.expect_sha),
        "mark-stale": lambda: mark_stale(root, args.doc, args.reason),
        "clear-suspect": lambda: clear_suspect(root, args.doc, args.signed_by, args.reason),
        "check": lambda: check(root, as_of=args.as_of or None),
        "gate": lambda: gate(root, strict=args.strict, as_of=args.as_of or None),
        "seed": lambda: seed(root, args.approved_by),
        "approve": lambda: approve(root, args.doc, args.status, args.signed_by,
                                   args.reason, args.source_hash),
        "batch-owner": lambda: batch_owner(root, args.spec_file, args.signed_by,
                                           args.approved_by, args.reason, args.dry_run),
        "batch-cover": lambda: batch_cover(root, args.spec_file, args.signed_by,
                                           args.approved_by, args.reason, args.dry_run),
        "batch-refresh": lambda: batch_refresh(root, args.spec_file, args.signed_by,
                                               args.approved_by, args.reason, args.dry_run),
        "batch-rebind": lambda: batch_rebind(root, args.spec_file, args.signed_by,
                                             args.approved_by, args.reason, args.dry_run),
    }[args.command]
    result = fn()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(result, ensure_ascii=False))
    if result.get("status") == "error":
        return 2
    if args.command in ("live", "sync"):
        return 1 if result.get("status") == "fail" else 0
    if args.command == "gate":
        return 1 if result.get("status") == "fail" else 0
    if args.command in ("lint", "check") and result.get("issues"):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
