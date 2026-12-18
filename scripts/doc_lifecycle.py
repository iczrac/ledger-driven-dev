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
信任来源是 git 历史与 CI，不是账本：`live` 只读、**阻断**，比对 base..HEAD 的范围——
范围内某篇活文档监看的文件有改动、而该文档正文没有实质变化（先拿掉空白、HTML 注释、
生成区块再比）、且范围内的提交信息里没有覆盖这些文件的 `Doc-Ack` trailer，就判红。
改了又还原的文件不算改动；没有监看文件改动时，文档怎么改都不挡。文档按 NN- 编号与
base 里的旧版配对（改名不洗白），base 里没有同编号的才算新文档。

监看清单自动从正文抽取，不靠 owner 批准的 covers：covers 能力的 impl ∪ 正文提到的
scripts/、templates/、governance/（仅 .py）路径（含 ./、$ROOT/ 前缀、glob、目录、
裸文件名）∪ 生成区块来源 ∪ 锚点测试文件；展不开的提及在输出里警告，不会默默丢掉。

base 的取法：`--base`；环境变量 LDD_DOC_BASE（CI 填 github.event.before 或 PR 的
merge-base，LDD_DOC_BASE_SOURCE 写来源）；否则 origin/main 的 merge-base。设了 CI
环境变量时，找不到 base、退回后范围为空、或在默认分支上退回，一律 exit 1；本机只警告。

`Doc-Ack` trailer 写在提交信息里：`Doc-Ack: <文档> | <文件, …> | <理由>`，范围内每个
改动的监看文件都要列，理由至少 12 个字符；只写文件名时该名称在这篇文档的监看清单里
要唯一，否则写全路径；ack 必须在「该文件最后一次改动的提交」或其后的提交里。`ack`
命令只打印该贴的 trailer；`--worktree` 才把未提交的改动与本机待贴的 trailer
（.git/doc-ack-pending，绑定当下 HEAD 与文件内容，HEAD 变了或文件又改了即失效）算进范围。
`sync` 已停用。

    python3 scripts/doc_lifecycle.py live --target P [--base REV] [--worktree] [--json]
    python3 scripts/doc_lifecycle.py ack --target P --doc D --reason <r> [--base REV] [--worktree]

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
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from doc_blocks_syntax import BLOCK as GENERATED_BLOCK  # noqa: E402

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
LIVE_RE = re.compile(r"^docs/\d\d-[^/]+\.md$")
HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
BLOCK_NAME = re.compile(r"<!-- gen:([\w-]+) -->")
ANCHOR_FILE = re.compile(r"<!--\s*claim:\s*(tests/[\w./-]+\.py)::")
PATH_MENTION = re.compile(
    r"(?<![\w./$-])(?:\./|\$\{?ROOT\}?/)?((?:scripts|templates|governance)/[^\s`'\"()（）,;，；、。：！？|\u3000-\u303f\uff00-\uffef]*)")
BARE_MENTION = re.compile(r"(?<![\w./-])([A-Za-z][\w-]*\.(?:py|sh))\b")
CODE_SUFFIXES = (".py", ".sh", ".template", ".html", ".js")
TOP_DIRS = ("scripts/", "templates/", "governance/")
LIVE_BLOCKING = ("orphan", "uncovered", "obligation_missing", "stale", "stale_unknown",
                 "incomplete", "unreadable")
ACK_TRAILER = re.compile(r"^Doc-Ack:\s*(?P<doc>[^|]+?)\s*\|\s*(?P<files>[^|]+?)\s*\|\s*(?P<why>.+?)\s*$", re.M)
ACK_MIN_REASON = 12
ZERO_SHA = re.compile(r"^0+$")


def body_digest(text: str) -> str:
    """正文指纹：不含生成区块与 HTML 注释（含 claim 锚点），且忽略全部空白。"""
    stripped = HTML_COMMENT.sub("", GENERATED_BLOCK.sub("", text))
    return _sha(re.sub(r"\s+", "", stripped))


def _git(root: Path, *args: str, binary: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          text=not binary, timeout=120)


def _is_commit(root: Path, rev: str) -> bool:
    return bool(rev) and not ZERO_SHA.match(rev) and \
        _git(root, "cat-file", "-e", f"{rev}^{{commit}}").returncode == 0


def resolve_base(root: Path, explicit: str = "") -> tuple[str | None, str]:
    """检查范围的起点（与 HEAD 的 merge-base）。

    顺序：--base → 环境变量 LDD_DOC_BASE（CI 填 github.event.before 或 PR 的 merge-base）
    → origin/main（或 origin/master）与 HEAD 的 merge-base。全零、不存在或被强推掉的
    提交都退到最后一项。返回 (sha, 来源说明)；没有可用起点返回 (None, 原因)。
    """
    def merge_base(rev: str) -> str:
        proc = _git(root, "merge-base", rev, "HEAD")
        return proc.stdout.strip() if proc.returncode == 0 else ""

    if explicit:
        if not _is_commit(root, explicit):
            raise ValueError(f"--base {explicit!r} 不是本仓的提交")
        return merge_base(explicit) or explicit, "--base"
    env = os.environ.get("LDD_DOC_BASE", "").strip()
    note = ""
    if env:
        if _is_commit(root, env) and merge_base(env):
            return merge_base(env), os.environ.get("LDD_DOC_BASE_SOURCE") or "LDD_DOC_BASE"
        note = f"（LDD_DOC_BASE={env[:12]} 无效，已退回）"
    for ref in ("origin/main", "origin/master"):
        if _is_commit(root, ref) and merge_base(ref):
            return merge_base(ref), f"merge-base({ref}, HEAD){note}"
    return None, "没有可用的起点（无 --base、无有效 LDD_DOC_BASE、无 origin/main）"


class _Side:
    """比较的一侧：某个提交，或工作树（含未提交与未跟踪文件）。"""

    def __init__(self, root: Path, rev: str | None):
        self.root, self.rev = root, rev
        if rev is None:
            listed = _git(root, "ls-files", "-z", "-c", "-o", "--exclude-standard").stdout
            self.files = {f for f in listed.split("\0") if f and (root / f).is_file()}
        else:
            self.files = {f for f in _git(root, "ls-tree", "-r", "--name-only", "-z", rev).stdout.split("\0") if f}

    def text(self, path: str) -> str | None:
        if path not in self.files:
            return None
        if self.rev is None:
            return (self.root / path).read_text(encoding="utf-8", errors="replace")
        proc = _git(self.root, "show", f"{self.rev}:{path}", binary=True)
        return proc.stdout.decode("utf-8", "replace") if proc.returncode == 0 else None


def _changed_files(root: Path, base: str, worktree: bool) -> set[str]:
    args = ["diff", "--name-only", "-z", "--no-renames", base] + ([] if worktree else ["HEAD"])
    names = {f for f in _git(root, *args).stdout.split("\0") if f}
    if worktree:
        names |= {f for f in _git(root, "ls-files", "-z", "-o", "--exclude-standard").stdout.split("\0") if f}
    return names


def extract_mentions(text: str, universe: set[str]) -> tuple[set[str], list[dict]]:
    """正文提到的程序文件：显式路径（含 ./、$ROOT/ 前缀）、glob、目录、裸文件名。

    展不开的提及（占位符、找不到、过宽的顶层目录）不会默默丢掉，返回成警告。
    """
    found: set[str] = set()
    warns: list[dict] = []

    def allowed(path: str) -> bool:
        if path.startswith("governance/"):
            return path.endswith(".py")
        return path.endswith(CODE_SUFFIXES)

    for raw in PATH_MENTION.findall(text):
        mention = re.sub(r"[.:]+$", "", raw)
        if not mention or mention in TOP_DIRS or mention.rstrip("/") + "/" in TOP_DIRS:
            warns.append({"status": "unexpanded_mention", "mention": mention or raw,
                          "reason": "顶层目录过宽，未展开"})
        elif re.search(r"[<>{}$]", mention):
            warns.append({"status": "unexpanded_mention", "mention": mention,
                          "reason": "含占位符，无法展开"})
        elif any(ch in mention for ch in "*?["):
            hits = {f for f in universe if fnmatch.fnmatchcase(f, mention) and allowed(f)}
            (found.update(hits) if hits else warns.append(
                {"status": "unexpanded_mention", "mention": mention, "reason": "glob 没有匹配到文件"}))
        elif mention.endswith("/") or not Path(mention).suffix:
            prefix = mention.rstrip("/") + "/"
            hits = {f for f in universe if f.startswith(prefix) and allowed(f)}
            (found.update(hits) if hits else warns.append(
                {"status": "unexpanded_mention", "mention": mention, "reason": "目录下没有可监看的代码文件"}))
        elif allowed(mention):
            (found.add(mention) if mention in universe else warns.append(
                {"status": "unexpanded_mention", "mention": mention, "reason": "路径不存在"}))
    for name in BARE_MENTION.findall(text):
        found |= {f"{d}/{name}" for d in ("scripts", "templates") if f"{d}/{name}" in universe}
    return found, warns


def _covered_impl(registry_text: str | None, codes: list[str], universe: set[str]) -> set[str]:
    if not codes or not registry_text:
        return set()
    try:
        registry = json.loads(registry_text)
    except ValueError:
        return set()
    projects = registry.get("projects") or [{"root": ".", "modules": registry.get("modules") or []}]
    found: set[str] = set()
    for project in projects:
        base = str(project.get("root") or ".").strip("./")
        for module in project.get("modules") or []:
            for cap in module.get("caps") or []:
                if cap.get("code") in codes:
                    for pattern in cap.get("impl") or []:
                        full = f"{base}/{pattern}" if base else pattern
                        found |= {f for f in universe if fnmatch.fnmatchcase(f, full)
                                  and "__pycache__" not in f}
    return found


def watched_for(texts: list[str], codes: list[str], registry_text: str | None,
                universe: set[str]) -> tuple[set[str], list[dict]]:
    """监看清单（自动从正文抽，不需人签）：covers 的 impl ∪ 正文提到的程序文件
    ∪ 生成区块来源 ∪ 锚点测试文件。活文档自身不计。texts 是范围两端的正文，取并集。"""
    paths = _covered_impl(registry_text, codes, universe)
    warns: list[dict] = []
    for text in texts:
        found, w = extract_mentions(text, universe)
        paths |= found
        warns += [x for x in w if x not in warns]
        paths |= {m for m in ANCHOR_FILE.findall(text) if m in universe}
        names = BLOCK_NAME.findall(text)
        if names:
            try:
                import gen_doc_blocks
            except ImportError:
                gen_doc_blocks = None
            if gen_doc_blocks is not None:
                paths |= {f for f in ("scripts/gen_doc_blocks.py",) if f in universe}
                for name in names:
                    for pattern in gen_doc_blocks.SOURCES.get(name, ()):
                        paths |= {f for f in universe if fnmatch.fnmatchcase(f, pattern)}
    return {p for p in paths if not LIVE_RE.match(p)}, warns


def _commits(root: Path, base: str) -> list[str]:
    return _git(root, "rev-list", "--reverse", f"{base}..HEAD").stdout.split()


def _file_sha(root: Path, rel: str) -> str:
    path = root / rel
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.is_file() else "deleted"


def _pending_path(root: Path) -> Path:
    git_dir = _git(root, "rev-parse", "--absolute-git-dir").stdout.strip()
    return Path(git_dir) / "doc-ack-pending"


def _read_pending(root: Path) -> list[dict]:
    """本机待贴的 ack：只认绑定当下 HEAD、且被 ack 的文件内容没再变过的条目。"""
    path = _pending_path(root)
    if not path.is_file():
        return []
    head = _git(root, "rev-parse", "HEAD").stdout.strip()
    valid = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if entry.get("head") == head and all(
                _file_sha(root, f) == h for f, h in (entry.get("hashes") or {}).items()):
            valid.append(entry)
    return valid


def _acks(root: Path, base: str, worktree: bool) -> list[dict]:
    """范围内提交信息里的 Doc-Ack trailer，带上所在提交的序号（旧→新）。

    --worktree 才加上本机待贴的 trailer，序号排在所有提交之后。
    """
    commits = _commits(root, base)
    sources = [(i, _git(root, "show", "-s", "--format=%B", sha).stdout) for i, sha in enumerate(commits)]
    if worktree:
        sources += [(len(commits), e["trailer"]) for e in _read_pending(root)]
    found = []
    for index, text in sources:
        for m in ACK_TRAILER.finditer(text):
            found.append({"doc": m["doc"].strip(), "why": m["why"].strip(), "index": index,
                          "files": [x.strip() for x in re.split(r"[,、，]", m["files"]) if x.strip()]})
    return found


def _last_change_index(root: Path, base: str, commits: list[str], file: str,
                       dirty: set[str]) -> int:
    """该文件在范围内最后一次被改动的提交序号；工作树里还有未提交改动则排在所有提交之后。"""
    if file in dirty:
        return len(commits)
    last = _git(root, "log", "-1", "--format=%H", "--no-renames", f"{base}..HEAD", "--", file).stdout.strip()
    return commits.index(last) if last in commits else 0


def _acked(file: str, acks: list[dict], doc: str, watched: set[str], since: int) -> bool:
    """ack 要写在「该文件最后一次改动的提交」或其后；只写文件名时，名称在这篇文档的
    监看清单里要唯一，否则要写全路径。"""
    unique = sum(1 for w in watched if Path(w).name == Path(file).name) == 1
    return any(a["doc"] == doc and len(a["why"]) >= ACK_MIN_REASON and a["index"] >= since
               and any(t == file or (unique and t == Path(file).name) for t in a["files"])
               for a in acks)


def _range(root: Path, base: str, worktree: bool) -> dict:
    head = _Side(root, None if worktree else "HEAD")
    old = _Side(root, base)
    changed = _changed_files(root, base, worktree)
    ledger_text = head.text("governance/DECISION_LEDGER.json")
    registry = (json.loads(ledger_text).get("docs") or {}).get("registry") or {} if ledger_text else {}
    universe = head.files | old.files
    acks = _acks(root, base, worktree)
    commits = _commits(root, base)
    dirty: set[str] = set()
    if worktree:
        dirty = {f for f in _git(root, "diff", "--name-only", "-z", "--no-renames", "HEAD").stdout.split("\0") if f}
        dirty |= {f for f in _git(root, "ls-files", "-z", "-o", "--exclude-standard").stdout.split("\0") if f}
    old_by_number = {m.group(1): f for f in old.files if (m := re.match(r"^docs/(\d\d)-[^/]+\.md$", f))}
    docs = {}
    for rel in sorted(f for f in head.files if LIVE_RE.match(f)):
        counterpart = rel if rel in old.files else old_by_number.get(rel.split("/")[1][:2])
        text_now, text_old = head.text(rel) or "", (old.text(counterpart) if counterpart else None)
        codes = ((registry.get(rel) or {}).get("covers") or {}).get("codes") or []
        reg_text = head.text("governance/registry.json") or old.text("governance/registry.json")
        watched, warns = watched_for([t for t in (text_now, text_old) if t], codes, reg_text, universe)
        hit = sorted(watched & changed)
        body_changed = text_old is None or body_digest(text_now) != body_digest(text_old)
        unacked = [f for f in hit if not _acked(
            f, acks, rel, watched, _last_change_index(root, base, commits, f, dirty))]
        docs[rel] = {"watched": watched, "warnings": warns, "changed": hit,
                     "body_changed": body_changed, "unacked": unacked}
    return {"docs": docs, "acks": acks, "changed": changed}


def _doc_issue(rel: str, item: dict, acks: list[dict]) -> dict | None:
    if not item["changed"] or item["body_changed"] or not item["unacked"]:
        return None
    short = [a for a in acks if a["doc"] == rel and len(a["why"]) < ACK_MIN_REASON]
    reason = ("范围内监看的文件已改，而正文没有实质变化（空白、HTML 注释、生成区块不算）："
              "改本文档正文，或在提交信息里加 Doc-Ack trailer 列全这些文件")
    if short:
        reason += f"；已有的 ack 理由不足 {ACK_MIN_REASON} 个字符"
    return {"path": rel, "status": "code_changed", "files": item["unacked"], "reason": reason}


def live(root: Path, as_of: object = None, base: str = "", worktree: bool = False) -> dict:
    """活文档的阻断门禁，只读；信任来源是 git 范围，不是账本。"""
    sha, source = resolve_base(root, base)
    out = {"schema": SCHEMA, "command": "live", "base": sha, "base_source": source,
           "worktree": worktree}
    print(f"[doc-gate] base={(sha or 'none')[:12]} source={source}"
          f"{' worktree' if worktree else ''}", file=sys.stderr)
    ledger = _load_ledger(root)
    registry = (ledger.get("docs") or {}).get("registry") or {}
    issues: list[dict] = []
    warnings: list[dict] = []
    ci = bool(os.environ.get("CI", "").strip())
    if sha is None:
        (issues if ci else warnings).append({"path": "", "status": "no_base", "reason": source})
        state = {rel: None for rel in sorted(p.relative_to(root).as_posix() for p in root.glob(LIVE_GLOB))}
    else:
        head_sha = _git(root, "rev-parse", "HEAD").stdout.strip()
        if "merge-base(" in source:
            branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
            default_branch = branch in ("main", "master") or any(
                _git(root, "rev-parse", "--verify", "-q", f"origin/{n}").stdout.strip() == head_sha
                for n in ("main", "master"))
            if sha == head_sha or (ci and default_branch):  # 本机只在范围为空时才算数
                row = {"path": "", "status": "base_fallback" if ci else "empty_range",
                       "reason": f"起点退回到 {source}，范围为空或位于默认分支，什么也没比对；"
                                 "CI 里要由工作流给出 LDD_DOC_BASE（push 用 github.event.before）"}
                (issues if ci else warnings).append(row)
        rng = _range(root, sha, worktree)
        state = rng["docs"]
        for rel, item in state.items():
            issue = _doc_issue(rel, item, rng["acks"])
            if issue:
                issues.append(issue)
            warnings += [{"path": rel, **w} for w in item["warnings"]]
        out["files_changed"] = len(rng["changed"])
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
    return {**out, "status": "fail" if issues else "ok", "checked": len(state),
            "issues": issues, "warnings": warnings}


def sync(root: Path) -> dict:
    """已停用：基线不再放在账本里（推送的账本不能当信任来源）。保留命令只为兼容旧脚本。"""
    return {"schema": SCHEMA, "command": "sync", "status": "disabled",
            "reason": "活文档门禁改为比对 git 范围（base..HEAD）与提交信息里的 Doc-Ack trailer；"
                      "不再有基线可落。账本里的旧事件原样保留，不再被读取。"}


def ack(root: Path, doc: str, reason: str, base: str = "", worktree: bool = False) -> dict:
    """只打印要贴进提交信息的 Doc-Ack trailer，不写账本。"""
    def error(why: str) -> dict:
        return {"schema": SCHEMA, "command": "ack", "status": "error", "reason": why}

    if len(reason.strip()) < ACK_MIN_REASON:
        return error(f"理由至少 {ACK_MIN_REASON} 个字符")
    if not LIVE_RE.match(doc):
        return error("只有活文档（docs/NN-*.md）可以 ack")
    sha, source = resolve_base(root, base)
    if sha is None:
        return error(source)
    item = _range(root, sha, worktree)["docs"].get(doc)
    if item is None:
        return error("该活文档不存在")
    if not item["changed"]:
        return error("该文档在范围内没有监看文件改动，不需要 ack")
    names = [Path(f).name for f in item["changed"]]
    files = names if len(set(names)) == len(names) else item["changed"]
    trailer = f"Doc-Ack: {doc} | {', '.join(files)} | {reason.strip()}"
    if worktree:  # 本机提交前自检用；CI 只认已提交的提交信息
        head = _git(root, "rev-parse", "HEAD").stdout.strip()
        path = _pending_path(root)
        kept = []
        for ln in (path.read_text(encoding="utf-8").splitlines() if path.is_file() else []):
            try:  # 清掉 HEAD 已变的旧条目；旧格式或损坏的行一并丢弃
                if json.loads(ln).get("head") == head:
                    kept.append(ln)
            except (ValueError, AttributeError):
                continue
        kept.append(json.dumps({"head": head, "trailer": trailer,
                                "hashes": {f: _file_sha(root, f) for f in item["changed"]}},
                               ensure_ascii=False))
        path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    return {"schema": SCHEMA, "command": "ack", "status": "trailer", "path": doc,
            "files": item["changed"], "trailer": trailer,
            "note": "把 trailer 原样贴进提交信息的末尾；提交后不能再事后补"}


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
    ap.add_argument("--base", default="", help="live / ack 的范围起点（提交）；缺省按 LDD_DOC_BASE、origin/main 的 merge-base")
    ap.add_argument("--worktree", action="store_true", help="live / ack 把未提交的工作树也算进范围（本机提交前自检）")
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
        "live": lambda: live(root, as_of=args.as_of or None, base=args.base, worktree=args.worktree),
        "sync": lambda: sync(root),
        "ack": lambda: ack(root, args.doc or "", args.reason, args.base, args.worktree),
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
    try:
        result = fn()
    except ValueError as exc:
        print(f"doc-lifecycle: {exc}", file=sys.stderr)
        return 2
    if args.command == "ack" and result.get("status") == "trailer" and not args.json:
        print(result["note"], file=sys.stderr)
        print(result["trailer"])
        return 0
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
