#!/usr/bin/env python3
"""coverage_map — R13 覆蓋圖：逐檔標出管轄歸屬，未歸屬的明確列出。

唯讀掃描工作樹，按規則把每個檔案歸到 model / code / config / tests /
docs / derived / ci / unowned；不猜未歸屬檔案的用途，也不把手改檔案當成已建模。

用法：
    python3 scripts/coverage_map.py --apply            # 生成 JSON＋HTML
    python3 scripts/coverage_map.py --check            # 逐位元組核對，漂移 exit 1
    python3 scripts/coverage_map.py --json             # 只讀摘要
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
import subprocess
import sys
from pathlib import Path

SCHEMA = "coverage-map/1"
JSON_OUT = Path("verification/generated/COVERAGE_MAP.json")
HTML_OUT = Path("verification/generated/COVERAGE_MAP.html")
OWNERS = ("model", "code", "config", "tests", "docs", "derived", "ci", "unowned")
EXCLUDE_PARTS = {".git", ".ledger-upgrade", "__pycache__", "node_modules", "dist",
                 ".codegraph"}
EXCLUDE_NAMES = {".ledger-write.lock"}


def classify(rel: str) -> tuple[str, str]:
    p = rel.replace("\\", "/")
    if p.startswith("verification/generated/"):
        return "derived", "method-repo self-evaluation artifacts"
    if p.startswith("verification/") and p.endswith((".py", ".sh")):
        return "code", "verification tool"
    if p.startswith("docs/generated/") or p.startswith("docs/test_records/"):
        return "derived", "generated/test-record artifacts"
    if p in {"governance/test_report.json", "cli_manifest.json", "governance/ledger-driven-dev.html",
             "evidence/EVIDENCE_LEDGER.json"}:
        return "derived", "explicit derived artifact"
    if p.startswith("governance/system-model/"):
        return "model", "system-model projection"
    if p in {"governance/registry.json", "governance/DECISION_LEDGER.json", "spec_check.json"} or \
            p.startswith("governance/onto/") or p.startswith("governance/vendor/"):
        return "config", "authority/config artifact"
    if p == "intent.json":
        return "config", "authoritative intent"
    if p == "ledger":
        return "code", "CLI launcher"
    if p in {".gitignore", ".gitattributes", "LICENSE", "requirements-dev.txt"}:
        return "config", "repository-level config/license"
    if p.startswith("examples/") and not p.endswith(".py"):
        return "model", "example domain/model artifact"
    if p.startswith("feedback/"):
        return ("code", "feedback generator") if p.endswith(".py") else \
               ("derived", "feedback visual artifact")
    if p.startswith("scripts/") or p.startswith("governance/") or p.startswith("blueprint/") or \
            p.startswith("planner/") or p.startswith("ledger_cli/") or p.startswith("templates/") or \
            p.startswith("skills/") or p.startswith("evidence/") or \
            (p.startswith("examples/") and p.endswith(".py")):
        return "code", "implementation source"
    if p.startswith("tests/"):
        return "tests", "test source"
    if p.startswith(".github/"):
        return "ci", "CI configuration"
    if p.endswith(".md"):
        return "docs", "methodology document"
    return "unowned", "no rule matched"


def candidate_paths(root: Path) -> list[str]:
    """要归属的路径全集：git 已跟踪 + 未跟踪但未被忽略；非 git 环境退回遍历工作树。

    被 .gitignore 的文件（本机才有的 .workbuddy/ 安装副本、ASSET_MANIFEST.json 等）
    不属于提交状态，算进来会让干净 clone 重算出另一份地图。
    """
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others",
             "--exclude-standard"], capture_output=True, check=True)
        names = [n for n in proc.stdout.decode("utf-8", "replace").split("\0") if n]
        if names:
            return sorted({n for n in names if (root / n).is_file()})
    except (OSError, subprocess.SubprocessError):
        pass
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def scan(root: Path) -> dict:
    files = []
    for rel in candidate_paths(root):
        parts = set(Path(rel).parts)
        if rel in {JSON_OUT.as_posix(), HTML_OUT.as_posix()}:
            continue  # 映射不統計自己，避免 apply 後自我漂移
        if parts & EXCLUDE_PARTS or Path(rel).name in EXCLUDE_NAMES or rel.endswith(".pyc"):
            continue
        owner, rule = classify(rel)
        files.append({"path": rel, "owner": owner, "rule": rule})
    counts = {o: sum(1 for f in files if f["owner"] == o) for o in OWNERS}
    return {"schema": SCHEMA, "source": "git 跟踪与未忽略的工作树文件", "counts": counts,
            "total": len(files), "files": files,
            "unowned": [f["path"] for f in files if f["owner"] == "unowned"]}


def render(report: dict) -> str:
    counts = report["counts"]
    rows = "".join(
        f"<tr><td>{o}</td><td>{counts[o]}</td></tr>" for o in OWNERS)
    unowned = "".join(f"<li>{p}</li>" for p in report["unowned"]) or "<li>無</li>"
    return f"""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8"><title>R13 覆蓋圖</title>
<style>body{{font-family:system-ui;margin:24px;color:#1b1f24}}table{{border-collapse:collapse}}
td,th{{border:1px solid #ccd;padding:6px 12px}}li{{font-size:13px}}</style></head>
<body><h1>R13 覆蓋圖（逐檔歸屬）</h1><p>總檔數 {report['total']}；未歸屬 {counts['unowned']}。本檔由模型生成，禁止手改。</p>
<table><tr><th>歸屬</th><th>檔案數</th></tr>{rows}</table>
<h2>未歸屬</h2><ul>{unowned}</ul></body></html>
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--json", action="store_true", help="輸出 JSON 摘要")
    ap.add_argument("--apply", action="store_true", help="生成 JSON＋HTML")
    ap.add_argument("--check", action="store_true", help="核對產物是否同代")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    report = scan(root)
    if args.apply:
        for rel, text in ((JSON_OUT, json.dumps(report, ensure_ascii=False, indent=2) + "\n"),
                          (HTML_OUT, render(report))):
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        print(json.dumps({"applied": True, "total": report["total"],
                          "counts": report["counts"]}, ensure_ascii=False, indent=2))
        return 0
    if args.check:
        jp, hp = root / JSON_OUT, root / HTML_OUT
        want_j = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        want_h = render(report)
        if not jp.is_file() or not hp.is_file() or \
                jp.read_text(encoding="utf-8") != want_j or \
                hp.read_text(encoding="utf-8") != want_h:
            print("[coverage-map] DRIFT：請跑 --apply 重算", file=sys.stderr)
            return 1
        print("[coverage-map] OK")
        return 0
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[coverage-map] total={report['total']} unowned={report['counts']['unowned']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
