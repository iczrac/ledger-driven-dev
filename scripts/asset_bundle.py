#!/usr/bin/env python3
"""把技能从「仓库里的文本」升级成「目标项目里可直接加载的资产」。

第一性原理
----------
v1.1.0 只把技能、模板、文档压缩成一个 sha256 摘要写进账本。
摘要能证明「资产变没变」，但不能回答「Agent 现在能不能用」：
  - 目标项目里根本没有 SKILL.md，只有一份 digest；
  - 用旧技能纪律指挥新骨架，verify 依然全绿。

v1.2.0 的结论：**摘要绑定 + 只读安装 + 内容校验，三者缺一不可**。
安装产物不是第二事实源，而是方法论仓库 tag 的**只读部署副本**：
  1. 唯一权威源仍是方法论仓库；目标项目里的副本逐字节相同、禁止手改；
  2. 每次安装写 `governance/ASSET_MANIFEST.json`（逐文件 sha256 + 整包 digest）；
  3. 账本 `governance_meta.installed_assets` 绑定同一个 digest；
  4. 任一副本被改、被删、多出旧版本，verify 立刻判漂移，必须重新批准安装；
  5. 安装位置就是平台的项目级技能目录 `.workbuddy/skills/`，
     SKILL.md 的 frontmatter 可被 Agent 平台直接加载。

纪律
----
- `install` 默认 dry-run；写盘必须 `--apply --approved-by <人>`；
- 幂等：内容一致的文件不重写；旧版本文件只在「未被手改」时才移除；
- 不含时间戳，manifest 与账本字段都是确定性输出；
- 清单外的 `.workbuddy/` 文件不动，避免误删用户自己的技能。

用法
----
    python3 scripts/asset_bundle.py --check
    python3 scripts/asset_bundle.py manifest --json
    python3 scripts/asset_bundle.py install --target P --json
    python3 scripts/asset_bundle.py install --target P --apply --approved-by 张三 --json
    python3 scripts/asset_bundle.py verify --target P --json

退出码：0 成功；1 被拒绝 / 漂移；2 定义自检失败 / 输入错误。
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
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _skill_scope import DOWNSTREAM, skill_scope  # noqa: E402
from _cmdline import method_cmd  # noqa: E402
from ledger_io import load_ledger, write_ledger  # noqa: E402
from spec_check import check_executable_claims  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC_CONFIG_REL = "spec_check.json"
SCHEMA_BUNDLE = "asset-bundle/1"
SCHEMA_MANIFEST = "installed-assets/1"
SCHEMA_INSTALL = "asset-install/1"
SCHEMA_VERIFY = "asset-install-verify/1"
SCHEMA_CHECK = "asset-install-check/1"
ALGORITHM = "sha256-files-v1"
INSTALL_ROOT = ".workbuddy"
MANIFEST_REL = "governance/ASSET_MANIFEST.json"
NAME_RE = re.compile(r"^name:\s*([A-Za-z0-9._-]+)\s*$", re.M)

# group → (权威源 glob, 目标安装目录)
ASSET_GROUPS: dict[str, tuple[str, str]] = {
    "skills": ("skills/*/SKILL.md", "skills"),
}
MIN_COUNTS = {"skills": 10}


def _sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _frontmatter_name(text: str) -> str:
    head = text.split("---", 2)
    block = head[1] if len(head) >= 3 else ""
    m = NAME_RE.search(block)
    return m.group(1) if m else ""


def bundle_rows(source_root: Path = ROOT) -> list[dict]:
    """权威源 → 安装路径的确定性清单（按路径排序，无时间戳）。"""
    source_root = Path(source_root)
    rows: list[dict] = []
    for group, (pattern, sub) in ASSET_GROUPS.items():
        for p in sorted(source_root.glob(pattern)):
            if not p.is_file() or "__pycache__" in p.parts:
                continue
            name = p.parent.name
            # 只下发下游项目跑得起来的核心技能（metadata.scope: downstream）；
            # 其余留在方法仓，不进可安装清单。
            if group == "skills" and skill_scope(p.read_text(encoding="utf-8")) != DOWNSTREAM:
                continue
            rows.append({
                "group": group,
                "name": name,
                "source": p.relative_to(source_root).as_posix(),
                "path": f"{INSTALL_ROOT}/{sub}/{name}/{p.name}",
                "sha256": _sha256_file(p),
            })
    return sorted(rows, key=lambda r: r["path"])


def bundle(source_root: Path = ROOT) -> dict:
    """整包摘要：与 method_assets.py 同源同算法，但只覆盖可安装资产。"""
    rows = bundle_rows(source_root)
    payload = "".join(f"{r['path']}:{r['sha256']}\n" for r in rows)
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["group"]] = counts.get(r["group"], 0) + 1
    return {
        "schema": SCHEMA_BUNDLE,
        "algorithm": ALGORITHM,
        "digest": _sha256_bytes(payload.encode("utf-8")),
        "file_count": len(rows),
        "counts": counts,
        "install_root": INSTALL_ROOT,
        "manifest": MANIFEST_REL,
        "files": rows,
        "note": "只读部署副本；权威源是方法论仓库 tag，禁止在项目内编辑 SKILL.md",
    }


def ledger_binding(source_root: Path = ROOT) -> dict:
    """写进 governance_meta.installed_assets 的最小绑定（不含逐文件内容）。"""
    b = bundle(source_root)
    return {
        "schema": "installed-assets-binding/1",
        "digest": b["digest"],
        "file_count": b["file_count"],
        "counts": b["counts"],
        "install_root": INSTALL_ROOT,
        "manifest": MANIFEST_REL,
        "source": "方法论仓库 tag（只读副本，禁止在目标项目内编辑）",
    }


def read_manifest(target: Path) -> dict:
    p = Path(target) / MANIFEST_REL
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def repo_only_skills(source_root: Path = ROOT) -> dict[str, str]:
    """方法仓里留在仓内的技能 → 其权威源 sha256（用来认出下游里遗留的旧副本）。"""
    out: dict[str, str] = {}
    for p in sorted(Path(source_root).glob("skills/*/SKILL.md")):
        if skill_scope(p.read_text(encoding="utf-8")) != DOWNSTREAM:
            out[p.parent.name] = _sha256_file(p)
    return out


def retired_copies(target: Path, source_root: Path, old_rows: dict[str, str],
                   wanted: set[str]) -> list[dict]:
    """下游里「不再下发」的旧技能副本：来自旧清单、或名字属于现在留在方法仓的技能。

    state=unmodified（与旧清单记录或方法仓现有正文一致，可由 --prune-retired 移除）/
    modified（被人改过，只报警、绝不删）。
    """
    repo_only = repo_only_skills(source_root)
    found: dict[str, dict] = {}
    for rel, sha in old_rows.items():
        if rel in wanted or not rel.startswith(f"{INSTALL_ROOT}/skills/"):
            continue
        p = Path(target) / rel
        if p.is_file():
            found[rel] = {"path": rel, "name": Path(rel).parts[-2],
                          "state": "unmodified" if _sha256_file(p) == sha else "modified"}
    for name, src_sha in repo_only.items():
        rel = f"{INSTALL_ROOT}/skills/{name}/SKILL.md"
        p = Path(target) / rel
        if p.is_file() and rel not in found:
            cur = _sha256_file(p)
            known = {src_sha, old_rows.get(rel, "")}
            found[rel] = {"path": rel, "name": name,
                          "state": "unmodified" if cur in known else "modified"}
    return sorted(found.values(), key=lambda r: r["path"])


def install_plan(target: Path, source_root: Path = ROOT) -> dict:
    """只读预演：哪些文件缺失、漂移、一致、需要清理。"""
    target, source_root = Path(target), Path(source_root)
    b = bundle(source_root)
    old = read_manifest(target)
    old_rows = {r["path"]: r.get("sha256", "")
                for r in old.get("files", []) if isinstance(r, dict)}
    wanted = {r["path"]: r["sha256"] for r in b["files"]}
    missing, drifted, ok = [], [], []
    for r in b["files"]:
        p = target / r["path"]
        if not p.is_file():
            missing.append(r["path"])
        elif _sha256_file(p) != r["sha256"]:
            drifted.append(r["path"])
        else:
            ok.append(r["path"])
    retired = retired_copies(target, source_root, old_rows, set(wanted))
    removable = [r["path"] for r in retired if r["state"] == "unmodified"]
    protected = [r["path"] for r in retired if r["state"] == "modified"]
    # 不再下发的旧副本只列出，不算「待安装的变更」：升级不会静默删除它们。
    changes = missing + drifted
    claims = check_claims(source_root)
    return {
        "schema": SCHEMA_INSTALL, "target": ".", "mode": "plan",
        "digest": b["digest"], "file_count": b["file_count"],
        "counts": b["counts"], "missing": missing, "drifted": drifted,
        "unchanged": ok, "stale_removable": removable,
        "stale_protected": protected, "retired": retired, "changes": changes,
        "claim_hits": claims["hits"], "claims_checked": claims["checked"],
        "noop": not changes and old.get("digest") == b["digest"],
        "writes": sorted(set(missing + drifted + [MANIFEST_REL])),
        "approval_required": True,
    }


def install(target: Path, *, approved_by: str = "", apply: bool = False,
            source_root: Path = ROOT, bind_ledger: bool = True,
            prune_retired: bool = False) -> dict:
    """默认 dry-run；--apply 才写盘，且必须人批准。"""
    target, source_root = Path(target), Path(source_root)
    plan = install_plan(target, source_root)
    if not apply:
        return {**plan, "mode": "dry-run", "applied": False,
                "message": "只读预演；写盘需 --apply --approved-by <人>"}
    if not approved_by:
        raise ValueError("资产安装必须提供 --approved-by（人工批准）；AI 不得自行改写可用资产")
    if not target.is_dir():
        raise ValueError("目标目录不存在")
    claims = check_claims(source_root)
    if claims["hits"]:
        sample = "; ".join(f"{h.get('file')}:{h.get('line')} {h.get('command')}"
                           for h in claims["detail"][:3])
        raise ValueError(f"权威源存在 {claims['hits']} 条未解析命令主张，拒绝安装：{sample}")

    b = bundle(source_root)
    for r in b["files"]:
        if r["path"] in plan["unchanged"]:
            continue
        dst = target / r["path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes((source_root / r["source"]).read_bytes())
    removed: list[str] = []
    if prune_retired:  # 明确旗标才移除；被人改过的永远保留
        for rel in plan["stale_removable"]:
            p = target / rel
            if p.is_file():
                p.unlink()
                removed.append(rel)

    manifest = {
        "schema": SCHEMA_MANIFEST,
        "algorithm": ALGORITHM,
        "digest": b["digest"],
        "file_count": b["file_count"],
        "counts": b["counts"],
        "install_root": INSTALL_ROOT,
        "files": [{"path": r["path"], "sha256": r["sha256"]} for r in b["files"]],
        "note": "由 asset_bundle.py 生成的只读副本清单；手改副本会被 verify 判漂移",
    }
    mp = target / MANIFEST_REL
    mp.parent.mkdir(parents=True, exist_ok=True)
    mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    write_method_repo_pointer(target, source_root)

    bound = False
    if bind_ledger and (target / "governance" / "DECISION_LEDGER.json").is_file():
        gov = target / "governance"
        ledger = load_ledger(gov)
        meta = ledger.get("governance_meta")
        if not isinstance(meta, dict):
            # 独立安装（未经 upgrade）也要能自证版本：只新增字段，不动既有状态
            meta = {}
            ledger["governance_meta"] = meta
        meta["installed_assets"] = ledger_binding(source_root)
        write_ledger(gov, ledger)
        bound = True
    return {**plan, "mode": "apply", "applied": True, "approved_by": approved_by,
            "installed": plan["missing"] + plan["drifted"],
            "removed": removed, "ledger_bound": bound,
            "message": "资产已可用；请跑 verify 与 post_upgrade 复验"
                       + retired_note(plan["retired"], prune_retired)}


METHOD_REPO_FILE = ".ledger-method-repo"


def write_method_repo_pointer(target: Path, source_root: Path) -> None:
    """技能里的 <方法仓>/scripts/xxx.py 指向的本机路径。放在项目根的 .ledger-method-repo，
    并确保它被 .gitignore——绝对路径只属于这台机器，不进任何提交的产物。"""
    target = Path(target)
    (target / METHOD_REPO_FILE).write_text(str(Path(source_root).resolve()) + "\n", encoding="utf-8")
    ignore = target / ".gitignore"
    have = ignore.read_text(encoding="utf-8").splitlines() if ignore.is_file() else []
    if METHOD_REPO_FILE not in have:
        ignore.write_text(("\n".join(have) + "\n" if have else "") + METHOD_REPO_FILE + "\n",
                          encoding="utf-8")


def repair_command(target: Path, source_root: Path) -> str:
    return method_cmd("asset_bundle", "install", "--target", Path(target).resolve(), "--apply",
                      "--approved-by", "<人>", method_repo=source_root)


def retired_note(retired: list[dict], pruned: bool) -> str:
    if not retired:
        return ""
    names = "、".join(f"{r['name']}（{'未改动' if r['state'] == 'unmodified' else '已被改动，保留'}）"
                      for r in retired)
    if pruned:
        return f"；不再下发的旧技能：{names}；未改动的已按 --prune-retired 移除"
    return (f"；不再下发的旧技能仍留在 .workbuddy/skills/：{names}；"
            "要移除未改动的请加 --prune-retired（被改动的不会删）")


def verify(target: Path, source_root: Path = ROOT) -> dict:
    """只读复验：副本内容、清单、账本绑定三者是否一致。"""
    target, source_root = Path(target), Path(source_root)
    b = bundle(source_root)
    errors: list[dict] = []
    for r in b["files"]:
        p = target / r["path"]
        if not p.is_file():
            errors.append({"id": "missing", "path": r["path"], "reason": "资产副本缺失"})
        elif _sha256_file(p) != r["sha256"]:
            errors.append({"id": "drift", "path": r["path"], "reason": "副本内容与权威源不一致"})

    pointer = target / METHOD_REPO_FILE
    recorded = pointer.read_text(encoding="utf-8").strip() if pointer.is_file() else ""
    if not recorded or not (Path(recorded) / "scripts" / "asset_bundle.py").is_file():
        errors.append({
            "id": "method_repo", "path": METHOD_REPO_FILE,
            "reason": ("本机没有记录方法仓路径" if not recorded else
                       f"记录的方法仓路径 {recorded} 在这台机器上不存在")
                      + "（换机器、换用户后需要重新记录）；技能里的 <方法仓>/scripts/ 调用会失败。"
                      f"修复：{repair_command(target, source_root)}"})

    manifest = read_manifest(target)
    if not manifest:
        errors.append({"id": "manifest_missing", "path": MANIFEST_REL,
                       "reason": "缺少安装清单"})
    else:
        if manifest.get("digest") != b["digest"]:
            errors.append({"id": "manifest_digest", "path": MANIFEST_REL,
                           "reason": "清单整包摘要与权威源不一致"})
        recorded = {r.get("path"): r.get("sha256")
                    for r in manifest.get("files", []) if isinstance(r, dict)}
        if set(recorded) != {r["path"] for r in b["files"]}:
            errors.append({"id": "manifest_files", "path": MANIFEST_REL,
                           "reason": "清单文件集合与权威源不一致"})
        for rel, sha in recorded.items():
            p = target / str(rel)
            if not p.is_file() or _sha256_file(p) != sha:
                errors.append({"id": "manifest_hash", "path": str(rel),
                               "reason": "清单记录的文件哈希与实际不符"})

    bound_digest = None
    ledger_path = target / "governance" / "DECISION_LEDGER.json"
    if ledger_path.is_file():
        try:
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            meta = ledger.get("governance_meta") or {}
            rec = meta.get("installed_assets") or {}
            bound_digest = rec.get("digest")
            if bound_digest != b["digest"]:
                errors.append({"id": "ledger_binding", "path": "governance_meta.installed_assets",
                               "reason": "账本未绑定当前资产摘要或摘要漂移"})
        except (OSError, json.JSONDecodeError):
            errors.append({"id": "ledger_unreadable", "path": "DECISION_LEDGER.json",
                           "reason": "账本不可解析"})
    return {"schema": SCHEMA_VERIFY, "target": ".", "ok": not errors,
            "digest": b["digest"], "file_count": b["file_count"],
            "counts": b["counts"], "bound_digest": bound_digest,
            "errors": errors,
            "hint": "" if not errors else
                    repair_command(target, source_root)}


def check_claims(source_root: Path = ROOT) -> dict:
    """复用 spec_check 的 executable_claims 判据，只扫将被安装的权威源文件。

    安装边界不复制第二份扫描器：范围取 bundle_rows 的 source，配置取同一份
    spec_check.json 的 claims 节（external / exceptions 单一登记点）。缺配置、
    配置非法一律 fail-closed，不把「无从判定」当成零命中。
    """
    source_root = Path(source_root)
    cfg_path = source_root / SPEC_CONFIG_REL
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"applicable": True, "hits": 1, "checked": 0,
                "detail": [{"reason": "spec_config_unreadable", "error": str(exc)}]}
    claims = cfg.get("claims") if isinstance(cfg, dict) else None
    if not isinstance(claims, dict):
        return {"applicable": True, "hits": 1, "checked": 0,
                "detail": [{"reason": "claims_config_missing"}]}
    scoped = {**claims, "docs": [r["source"] for r in bundle_rows(source_root)]}
    report = check_executable_claims(source_root, {"claims": scoped})
    return {"applicable": bool(report.get("applicable")), "hits": report["hits"],
            "checked": report.get("commands_checked", 0),
            "detail": report.get("detail", [])}


def check_definitions(source_root: Path = ROOT) -> list[str]:
    """定义自检：数量下限、frontmatter、路径安全、可执行主张。"""
    source_root = Path(source_root)
    b = bundle(source_root)
    errs: list[str] = []
    for group, low in MIN_COUNTS.items():
        if b["counts"].get(group, 0) < low:
            errs.append(f"可安装资产组 {group} 只有 {b['counts'].get(group, 0)} 个，少于下限 {low}")
    if b["digest"] != bundle(source_root)["digest"]:
        errs.append("同一仓库连续两次摘要不一致：存在时间戳或不确定遍历")
    seen: set[str] = set()
    for r in b["files"]:
        if Path(r["path"]).is_absolute() or ".." in Path(r["path"]).parts:
            errs.append(f"安装路径非法：{r['path']}")
        key = (r["group"], r["name"])
        if key in seen:
            errs.append(f"资产名重复：{r['group']}/{r['name']}")
        seen.add(key)
        text = (source_root / r["source"]).read_text(encoding="utf-8")
        if _frontmatter_name(text) != r["name"]:
            errs.append(f"frontmatter name 与目录名不一致：{r['source']}")
        if "description:" not in text:
            errs.append(f"缺少 description frontmatter：{r['source']}")
    claims = check_claims(source_root)
    if claims["applicable"] and claims["hits"]:
        for hit in claims["detail"][:10]:
            errs.append(f"资产内未解析命令：{hit.get('file')}:{hit.get('line')} "
                        f"{hit.get('command')}（{hit.get('reason')}）")
        if claims["hits"] > 10:
            errs.append(f"资产内未解析命令另有 {claims['hits'] - 10} 条")
    return errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="自检资产定义")
    ap.add_argument("--target", default=".", help="被治理项目根目录")
    ap.add_argument("--source-root", default=str(ROOT), help="方法论仓库根")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--apply", action="store_true", help="install 写盘")
    ap.add_argument("--approved-by", default="", help="人工批准人")
    ap.add_argument("--prune-retired", action="store_true",
                    help="install 时移除不再下发且未被改动的旧技能副本（默认只列出）")
    sub = ap.add_subparsers(dest="command")
    def common(p):
        p.add_argument("--target", default=argparse.SUPPRESS, help="被治理项目根目录")
        p.add_argument("--source-root", default=argparse.SUPPRESS, help="方法论仓库根")
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
        p.add_argument("--apply", action="store_true", default=argparse.SUPPRESS)
        p.add_argument("--approved-by", default=argparse.SUPPRESS)
        p.add_argument("--prune-retired", action="store_true", default=argparse.SUPPRESS)
        return p
    for name in ("manifest", "install", "verify"):
        common(sub.add_parser(name))
    args = ap.parse_args(argv)
    source_root = Path(args.source_root).expanduser().resolve()

    if args.check:
        errs = check_definitions(source_root)
        if errs:
            print("\n".join(errs), file=sys.stderr)
            return 2
        b = bundle(source_root)
        print(f"可安装资产自检通过：{b['file_count']} 个文件 · {b['counts']} · "
              f"摘要 {b['digest'][:12]}")
        return 0

    command = args.command or "manifest"
    try:
        if command == "manifest":
            b = bundle(source_root)
            out = {k: v for k, v in b.items() if k != "files"} if not args.json else b
            if args.json:
                print(json.dumps(out, ensure_ascii=False, indent=2, sort_keys=True))
            else:
                print(f"可安装资产 {b['file_count']} 个 · {b['counts']} · "
                      f"安装根 {b['install_root']} · 摘要 {b['digest']}")
            return 0
        if command == "install":
            result = install(Path(args.target).expanduser().resolve(),
                             approved_by=args.approved_by, apply=args.apply,
                             source_root=source_root,
                             prune_retired=bool(getattr(args, "prune_retired", False)))
            rc = 0
        else:
            result = verify(Path(args.target).expanduser().resolve(), source_root)
            rc = 0 if result["ok"] else 1
    except ValueError as exc:
        print(f"拒绝：{exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)
          if args.json else result.get("message", json.dumps(result, ensure_ascii=False)))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
