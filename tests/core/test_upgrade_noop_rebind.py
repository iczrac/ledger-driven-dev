"""tests/core/test_upgrade_noop_rebind.py — noop 升级必须重绑定本体摘要。

背景（2026-11-29 本体收编 system/component/depends 后实测踩到的真缺陷）
--------------------------------------------------------------------
账本 ``governance_meta.ontology_digest`` 由 ``upgrade.py apply``（M5 路径）
写入，但 apply 在 ``plan.noop=true`` 时**直接 return 不写盘**。于是
「只改本体权威源、无需迁移」的场景下：

* rebuild_all S1 的 ``ledger_digest_match`` 判据**永久判红**（假漂移）；
* ``upgrade.py verify`` 的 ``ontology_binding`` 永远 warn。

与 S2 注释里 full_digest 同类：判据在结构上无法被满足。修法是 noop 时
若摘要漂移，仍做一次**最小重绑定**：先备份、append-only 日志、只碰
``ontology_digest`` 一个字段。本文件钉住这个行为：

1. noop + 摘要漂移 → 重绑定（账本 digest 更新、日志落痕、有备份）；
2. noop + 摘要一致 → 纯 noop，不写盘、不留新备份；
3. 缺 --approved-by → 拒绝（AI 不得自行升级治理骨架）。

MODULE_ID = "core"
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for extra in (_ROOT / "scripts",):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from upgrade import (                     # noqa: E402
    BACKUP_ROOT,
    METHOD_VERSION,
    apply,
    expected_digest,
)
from ledger_io import load_ledger         # noqa: E402

MODULE_ID = "core"

STALE = "0" * 64                          # 必然与真实 digest 不同的占位


def _noop_plan() -> dict:
    """手工构造一份最小 noop plan：无迁移、无 blocks、无工具同步。"""
    return {
        "schema": "upgrade-plan/1",
        "noop": True,
        "blocks": [],
        "migrations": [],
        "tools": [],
        "from_method": METHOD_VERSION,
        "to_method": METHOD_VERSION,
        "risk": "none",
        "backup": {"files": ["governance/DECISION_LEDGER.json"]},
    }


def _make_target(td: Path, digest: str = STALE) -> Path:
    gov = td / "governance"
    gov.mkdir(parents=True, exist_ok=True)
    ledger = {"ledger_version": 7,
              "governance_meta": {"method_version": METHOD_VERSION,
                                  "ontology_digest": digest}}
    (gov / "DECISION_LEDGER.json").write_text(
        json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return td


class NoopRebindTest(unittest.TestCase):
    """noop apply 的本体摘要重绑定纪律。"""

    def test_stale_digest_gets_rebound(self):
        want = expected_digest()            # 真实权威源的可复算摘要
        self.assertNotEqual(STALE, want)    # 前提：占位摘要必然漂移
        with tempfile.TemporaryDirectory() as td:
            target = _make_target(Path(td), digest=STALE)
            result = apply(target, "iczrac", p=_noop_plan())
            self.assertTrue(result.get("noop"))
            self.assertTrue(result.get("ontology_rebound"))
            ledger = load_ledger(target / "governance")
            meta = ledger["governance_meta"]
            self.assertEqual(meta["ontology_digest"], want)   # 已绑定新摘要
            log = meta["upgrade_log"]
            self.assertEqual(log[-1]["action"], "rebind-ontology")
            self.assertEqual(log[-1]["approved_by"], "iczrac")
            self.assertEqual(len(log), 1)                     # 只追加这一条
            # 备份真实落盘且带 manifest
            backup = target / BACKUP_ROOT / result["backup"]
            self.assertTrue((backup / "manifest.json").is_file())
            # 除 ontology_digest / upgrade_log 外其他 meta 字段原样保留
            self.assertEqual(meta["method_version"], METHOD_VERSION)

    def test_fresh_digest_stays_pure_noop(self):
        want = expected_digest()
        with tempfile.TemporaryDirectory() as td:
            target = _make_target(Path(td), digest=want)      # 已一致
            before = (target / "governance" / "DECISION_LEDGER.json").read_bytes()
            result = apply(target, "iczrac", p=_noop_plan())
            self.assertTrue(result.get("noop"))
            self.assertNotIn("ontology_rebound", result)      # 没有重绑定
            after = (target / "governance" / "DECISION_LEDGER.json").read_bytes()
            self.assertEqual(before, after)                   # 一个字节都没动
            self.assertFalse((target / BACKUP_ROOT).exists()) # 没留新备份

    def test_missing_approved_by_is_refused(self):
        with tempfile.TemporaryDirectory() as td:
            target = _make_target(Path(td))
            with self.assertRaises(ValueError):
                apply(target, "", p=_noop_plan())

    def test_only_touches_ontology_digest(self):
        """重绑定只许碰 ontology_digest + upgrade_log，不得顺手改别的字段。"""
        with tempfile.TemporaryDirectory() as td:
            target = _make_target(Path(td))
            before = load_ledger(target / "governance")
            apply(target, "iczrac", p=_noop_plan())
            after = load_ledger(target / "governance")
            b_meta = dict(before["governance_meta"])
            a_meta = dict(after["governance_meta"])
            a_log = a_meta.pop("upgrade_log", None)
            b_meta.pop("upgrade_log", None)
            self.assertEqual(a_log[-1]["action"], "rebind-ontology")
            a_meta["ontology_digest"] = b_meta["ontology_digest"]  # 差异只在摘要
            self.assertEqual(a_meta, b_meta)
            self.assertEqual(len(after["governance_meta"]["upgrade_log"]), 1)


if __name__ == "__main__":
    unittest.main()
