#!/usr/bin/env python3
"""artifact_envelope — 統一信封 ledger-artifact/1（A2，2026-12-12）。

現況（v2.42.0）：四個代表性產物都沒有 §4.5 定義的信封欄位。本命令先以
**旁掛描述檔** `governance/artifact_envelopes.json` 補上 `authority`／
`content_digest`／`status` 三個欄位；缺的欄位如實標 `"missing"`，不假造。

三條計算規則（終態 §4.5）：
  1. content_digest 只涵蓋 payload，且**不含 generated_at**；
  2. status 由 M5 複核器計算，產生者不得自填 → 本描述檔一律寫 `"missing"`；
  3. authority 區分 authoritative／derived。

本版是**陰影描述層**：`check` 退出碼恆 0、不接門禁；產物本身尚未內嵌信封。
下一步才把信封寫進各生成器。

用法：
    python3 scripts/artifact_envelope.py emit --json          # 重算 content_digest（不落盤）
    python3 scripts/artifact_envelope.py check --json         # 只讀核對，exit 0（shadow）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

SCHEMA = "ledger-artifact/1"
DESCRIPTOR = "governance/artifact_envelopes.json"
FIELDS = ("authority", "content_digest", "status")


def content_digest(payload: object) -> str:
    """正規化 JSON（鍵排序、無空白、UTF-8）的 sha256；呼叫方保證 payload 不含 generated_at。"""
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def strip_envelope(payload: dict) -> dict:
    """若產物已內嵌信封，回傳純 payload（信封欄位不參與 content_digest）。"""
    keys = {"schema", "authority", "supersedes", "generated_by", "generated_at",
            "inputs", "source_digest", "digest_alg", "content_digest", "evidence_ref", "status"}
    return {k: v for k, v in payload.items() if k not in keys}


def load(root: Path) -> tuple[dict, dict]:
    dpath = root / DESCRIPTOR
    if not dpath.is_file():
        raise SystemExit(f"缺少描述檔：{dpath}")
    descriptor = json.loads(dpath.read_text(encoding="utf-8"))
    return descriptor, dpath


def recompute(root: Path, descriptor: dict) -> dict:
    rows = []
    for path, env in sorted((descriptor.get("artifacts") or {}).items()):
        f = root / path
        if not f.is_file():
            rows.append({"path": path, "error": "檔案不存在", "status": "missing"})
            continue
        payload = json.loads(f.read_text(encoding="utf-8"))
        actual = content_digest(strip_envelope(payload))
        declared = env.get("content_digest")
        rows.append({
            "path": path,
            "authority": env.get("authority", "missing"),
            "declared": declared,
            "actual": actual,
            "match": declared == actual,
            "status": env.get("status", "missing"),
            "missing_fields": [k for k in FIELDS if env.get(k) in (None, "", "missing")],
        })
    return {"schema": SCHEMA, "mode": descriptor.get("mode", "shadow"),
            "blocking": False, "rows": rows,
            "note": "status 由 M5 計算；本描述檔不代替複核器判定。"}


def main() -> int:
    ap = argparse.ArgumentParser(description="統一信封ledger-artifact/1：補 authority/content_digest/status（陰影、不阻擋）")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--json", action="store_true")
    ap.set_defaults(cmd="check")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("check", help="只讀核對（exit 0）")
    sub.add_parser("emit", help="列出重算值（不落盤）")
    sy = sub.add_parser("sync", help="把重算 content_digest 寫回描述檔（需批准人）")
    sy.add_argument("--apply", action="store_true")
    sy.add_argument("--approved-by", default="")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    descriptor, dpath = load(root)

    if args.cmd == "sync" and args.apply:
        if not args.approved_by:
            raise SystemExit("sync 需要 --approved-by（描述檔同步授權人）")
        report = recompute(root, descriptor)
        updated = 0
        for row in report["rows"]:
            if "actual" not in row:
                continue
            entry = descriptor["artifacts"][row["path"]]
            if entry.get("content_digest") != row["actual"]:
                entry["content_digest"] = row["actual"]
                updated += 1
        dpath.write_text(json.dumps(descriptor, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
        print(json.dumps({"synced": True, "updated": updated,
                          "approved_by": args.approved_by}, ensure_ascii=False, indent=2)
              if args.json else f"已同步描述檔摘要：{updated} 筆更新")
        return 0

    report = recompute(root, descriptor)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[artifact-envelope] schema={SCHEMA} mode={report['mode']} blocking=False")
        for r in report["rows"]:
            if "error" in r:
                print(f"  missing  {r['path']} ← {r['error']}")
                continue
            flag = "OK" if r["match"] else "DRIFT"
            print(f"  {flag:5s} {r['path']:42s} authority={r['authority']:12s} status={r['status']}")
        print(report["note"])
    return 0  # shadow：永不阻擋


if __name__ == "__main__":
    sys.exit(main())
