#!/usr/bin/env python3
"""T2-a 契约面机械判准：契约档集合的**唯一宣告点**。

为什么需要这一层
----------------
原方案对 T2-a 的修正只有一句话：必须 glob 展开后求交，不能用字串前缀比对。
反例是改名任务 ``write_scope = ["src/**", "governance_meta", "lifecycle"]``：
字串前缀比对会因为 ``src/**`` 看起来覆盖 ``src/contracts/*`` 而误判 T2-a 命中，
即便目标仓里根本没有那个契约档案；而真正让 T2-a 命中的是后两个语义 token
（它们都写进 ``governance/DECISION_LEDGER.json``）。

本模块把两件事固定成机器规则：
1. ``CONTRACT_GLOBS``：哪些档案算契约档，全项目只在这里宣告；
2. ``expand_scopes()``：把写入范围展开成**真实档案路径**——语义 token 映射到
   其实际写入档案，glob token 用 glob 展开到磁盘上存在的档案，字面路径保留
   声明本身。``touches_contract()`` 只做集合求交，不做任何字串前缀推断。

设计约束（对齐第一性原理）：
- 纯只读：不修改任何档案；
- 零第三方依赖：只用标准库；
- 可复算：同 target + 同 scopes 必得同结果，输出恒排序；
- 不制造第二事实源：期望值不再散落在脚本字面量里，消费方只 import 本模块。

CLI（调试用）：
    python3 scripts/contract_files.py --target . --scopes governance_meta lifecycle --json
    python3 scripts/contract_files.py --target .        # 读 intent.json 的 write_scope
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
import glob
import json
import sys
from pathlib import Path

# 契约档集合：唯一宣告点。固定路径即使当前不存在也保留（声明即意图），
# 通配路径展开到磁盘上真实存在的档案。
CONTRACT_GLOBS = (
    "governance/registry.json",
    "governance/DECISION_LEDGER.json",
    "governance/ASSET_MANIFEST.json",
    "intent.json",
    "src/contracts/*",
    "templates/*",
    "skills/*/SKILL.md",
)

LEDGER_FILE = "governance/DECISION_LEDGER.json"

# 语义 scope token → 实际写入档案。
# 依据：entries / agent_notes / governance_meta / lifecycle / docs.registry /
# docs.obligations 都是 DECISION_LEDGER.json 内的字段（doc_lifecycle.py:222
# 明写 "registry": "governance/DECISION_LEDGER.json#docs.registry"）；
# access / retired_caps 同为账本内字段，一并映射，避免集合漏列造成假阴性。
SEMANTIC_SCOPE_FILES: dict[str, tuple[str, ...]] = {
    "entries": (LEDGER_FILE,),
    "agent_notes": (LEDGER_FILE,),
    "governance_meta": (LEDGER_FILE,),
    "lifecycle": (LEDGER_FILE,),
    "docs.registry": (LEDGER_FILE,),
    "docs.obligations": (LEDGER_FILE,),
    "access": (LEDGER_FILE,),
    "retired_caps": (LEDGER_FILE,),
}

# 已知的字面写入范围（非语义 token）；保留声明本身即可。
LITERAL_SCOPES = frozenset({
    "governance/registry.json", "governance/DECISION_LEDGER.json",
    "src/**", "tests/**", "docs/test_records/**",
})


def _norm(pattern: str) -> str:
    """统一分隔符，避免 Windows 路径把契约集合拆成两套口径。"""
    return pattern.replace("\\", "/").lstrip("./")


def _has_glob(pattern: str) -> bool:
    return any(ch in pattern for ch in "*?[")


def contract_paths(target: Path) -> list[str]:
    """展开契约档集合为相对 target 的档案路径（恒排序、去重）。"""
    root = Path(target).resolve()
    found: set[str] = set()
    for raw in CONTRACT_GLOBS:
        pattern = _norm(raw)
        if not _has_glob(pattern):
            # 固定路径：不因当前不存在而从集合中消失，否则会漏判。
            found.add(pattern)
            continue
        for hit in glob.glob(str(root / pattern), recursive=True):
            p = Path(hit)
            if p.is_file():
                found.add(p.relative_to(root).as_posix())
    return sorted(found)


def expand_scopes(target: Path, scopes) -> list[str]:
    """把写入范围展开成实际档案路径。

    - 语义 token：按 ``SEMANTIC_SCOPE_FILES`` 映射到实际写入档案；
    - glob token：glob 展开到磁盘上真实存在的档案（``src/**`` 不会凭空
      变出 ``src/contracts/*``）；
    - 字面路径：保留声明本身（写入意图不因档案尚未创建而消失）；
    - ``none``：不写入任何档案。

    返回恒排序、去重的相对路径列表。
    """
    root = Path(target).resolve()
    found: set[str] = set()
    for scope in scopes or []:
        if not isinstance(scope, str):
            continue
        token = _norm(scope)
        if token == "none":
            continue
        if token in SEMANTIC_SCOPE_FILES:
            found.update(SEMANTIC_SCOPE_FILES[token])
            continue
        if not _has_glob(token):
            found.add(token)
            continue
        for hit in glob.glob(str(root / token), recursive=True):
            p = Path(hit)
            if p.is_file():
                found.add(p.relative_to(root).as_posix())
    return sorted(found)


def touches_contract(target: Path, scopes) -> list[str]:
    """T2-a 命中判定：返回展开范围 ∩ 契约档集合；非空即命中。"""
    expanded = set(expand_scopes(target, scopes))
    return sorted(expanded & set(contract_paths(target)))


def contract_surface(target: Path, scopes) -> dict:
    """给上层（复述门 / S2）消费的结构化判准，不携带 verdict。"""
    expanded = expand_scopes(target, scopes)
    hits = sorted(set(expanded) & set(contract_paths(target)))
    return {
        "expanded": expanded,
        "contract_hits": hits,
        "touches": bool(hits),
        "basis": "contract_files.CONTRACT_GLOBS",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="T2-a 契约面机械判准（只读）")
    ap.add_argument("--target", default=".", help="项目根（默认当前目录）")
    ap.add_argument("--scopes", nargs="*", help="写入范围；省略时读 intent.json 的 write_scope")
    ap.add_argument("--json", action="store_true", help="机器可读输出")
    args = ap.parse_args(argv)

    root = Path(args.target).resolve()
    scopes = args.scopes
    if scopes is None:
        intent_path = root / "intent.json"
        if not intent_path.is_file():
            print("missing: intent.json（或改用 --scopes）", file=sys.stderr)
            return 3
        scopes = json.loads(intent_path.read_text(encoding="utf-8")).get("write_scope") or []
    result = contract_surface(root, scopes)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"T2-a {'命中' if result['touches'] else '未命中'}")
        print("  展开：" + (", ".join(result["expanded"]) or "（空）"))
        print("  契约：" + (", ".join(result["contract_hits"]) or "（空）"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
