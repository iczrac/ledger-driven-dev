#!/usr/bin/env python3
"""write_gate_shadow — 只讀陰影探針：找出繞過單一寫入閘門的帳本寫入路徑。

v2.42.0 · A1 shadow：依 owner 2026-12-12 決定「先 shadow 觀察一陣」，
本命令**只報告、不阻擋**（退出碼恆為 0）， therefore 不接入 build gate。

判準（heuristic，需人工覆核）：
  - gated   ：經 ledger_io.write_ledger / 明確 _sync_board + 審計事件 / 原子 tmp+os.replace+board sync
  - bypass  ：直接 write_text/json.dump 寫 DECISION_LEDGER.json 且未見同步或審計
  - gate-impl：ledger_io.py 自身的寫入實作（不算繞過）

用法：
    python3 scripts/write_gate_shadow.py --json
    python3 scripts/write_gate_shadow.py            # 人讀表格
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
import re
import sys
from pathlib import Path

SCAN_DIRS = ("scripts", "governance", "planner", "blueprint", "ledger_cli", "evidence", "templates")
LEDGER_PAT = re.compile(r"DECISION_LEDGER\.json|ledger_path|ledger\.json|_registry_path\(root\)")
# 寫入目標變數：accounts ledger / new_ledger / ledger 本體；排除一般 out/report/plan 檔案
LEDGER_WRITE_TARGET = re.compile(r"(new_ledger|ledger|reg|DECISION_LEDGER|_registry_path|data)", re.I)
WRITE_PAT = re.compile(r"\.write_text\(|json\.dump\(|\.write_bytes\(")
GATE_PAT = re.compile(r"write_ledger\s*\(|sync_board_embed|from board_embed|_save_ledger")
AUDIT_PAT = re.compile(r"history.*events|append.*event|doc_registry_|audit")
ATOMIC_PAT = re.compile(r"os\.replace\(|\.tmp-workitems|NamedTemporaryFile")


def scan(root: Path) -> dict:
    hits = []
    for d in SCAN_DIRS:
        base = root / d
        if not base.is_dir():
            continue
        for f in sorted(base.rglob("*.py")):
            if "__pycache__" in f.parts:
                continue
            text = f.read_text(encoding="utf-8", errors="ignore")
            lines = text.splitlines()
            # 只算「寫入對象就是帳本」的行：write 呼叫那一行必須出現 ledger 識別字。
            writes = [i + 1 for i, ln in enumerate(lines)
                      if WRITE_PAT.search(ln) and LEDGER_WRITE_TARGET.search(ln)]
            if not writes:
                continue
            rel = f.relative_to(root).as_posix()
            if rel == "scripts/ledger_io.py":
                kind = "gate-impl"
            else:
                atomic = bool(ATOMIC_PAT.search(text))
                sync = bool(GATE_PAT.search(text))
                audit = bool(AUDIT_PAT.search(text))
                if atomic and sync and audit:
                    kind = "gated"
                elif sync and audit:
                    kind = "gated"
                else:
                    kind = "bypass"
            hits.append({
                "path": rel,
                "write_lines": writes,
                "classification": kind,
                "has_atomic_write": bool(ATOMIC_PAT.search(text)),
                "has_board_sync": bool(GATE_PAT.search(text)),
                "has_audit_event": bool(AUDIT_PAT.search(text)),
            })
    counts = {k: sum(1 for h in hits if h["classification"] == k)
              for k in ("gated", "bypass", "gate-impl")}
    return {
        "schema": "write-gate-shadow/1",
        "mode": "shadow",
        "blocking": False,
        "scanned_dirs": list(SCAN_DIRS),
        "counts": counts,
        "bypass_paths": [h["path"] for h in hits if h["classification"] == "bypass"],
        "hits": hits,
        "note": "heuristic 判讀；命中不代表已證實寫入，也不代表唯一寫入路徑。需人工覆核。",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="只讀陰影探針：找出繞過單一寫入閘門的帳本寫入路徑（不阻擋）")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    report = scan(Path(args.root).resolve())
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[write-gate-shadow] mode=shadow blocking=False scanned={len(report['scanned_dirs'])} dirs")
        print(f"  gated={report['counts']['gated']} bypass={report['counts']['bypass']} gate-impl={report['counts']['gate-impl']}")
        for h in report["hits"]:
            print(f"  {h['classification']:9s} {h['path']:42s} lines={h['write_lines'][:4]}")
        print(report["note"])
    return 0  # shadow：永不阻擋


if __name__ == "__main__":
    sys.exit(main())
