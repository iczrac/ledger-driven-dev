"""接口行与行为行只来自事实源；缺档失败，没有规划态就不写规则行。"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

MODULE_ID = "tooling"

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from _base import sample_project  # noqa: E402
sys.path.insert(0, str(ROOT))

from blueprint.rows import build_rows, check_rows, write_rows  # noqa: E402



class BlueprintRowsTest(unittest.TestCase):
    def test_demo_rows_and_rules_stay_missing(self) -> None:
        rows = build_rows(sample_project())
        self.assertEqual(rows["interface"]["contracts"][0]["id"], "order_query")
        self.assertEqual(rows["behavior"]["state_machines"][0]["id"], "order_lifecycle")
        self.assertEqual(rows["behavior"]["sequences"][0]["id"], "pay_order")
        self.assertEqual(rows["rules"]["status"], "missing")

    def test_missing_contracts_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "domain").mkdir()
            shutil.copy(sample_project() / "domain" / "DOMAIN_MODEL.json", root / "domain" / "DOMAIN_MODEL.json")
            with self.assertRaises(ValueError) as caught:
                build_rows(root)
            self.assertIn("contracts", str(caught.exception))

    def test_unknown_event_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ("domain/DOMAIN_MODEL.json", "contracts/order_query.json"):
                dest = root / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(sample_project() / rel, dest)
            machine = root / "behavior" / "state_machines"
            machine.mkdir(parents=True)
            (root / "behavior" / "sequences").mkdir()
            shutil.copy(sample_project() / "behavior" / "sequences" / "pay_order.json",
                        root / "behavior" / "sequences" / "pay_order.json")
            bad = {
                "schema": "state-machine/1",
                "id": "order_lifecycle",
                "entity": "Order",
                "initial": "created",
                "states": ["created", "paid"],
                "transitions": [
                    {"id": "pay", "from": "created", "to": "paid", "event": "not_an_event"}
                ],
            }
            (machine / "order.json").write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                build_rows(root)
            self.assertIn("not_an_event", str(caught.exception))

    def test_hand_edit_and_fake_rules_file_are_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            write_rows(sample_project(), out)
            self.assertFalse((out / "rules.json").exists())
            self.assertEqual(check_rows(sample_project(), out), [])
            path = out / "interface.json"
            doc = json.loads(path.read_text(encoding="utf-8"))
            doc["contracts"][0]["operation"] = "手改"
            path.write_text(json.dumps(doc), encoding="utf-8")
            self.assertTrue(any("interface.json" in err for err in check_rows(sample_project(), out)))
            write_rows(sample_project(), out)
            (out / "rules.json").write_text("{}\n", encoding="utf-8")
            self.assertTrue(any("rules.json" in err for err in check_rows(sample_project(), out)))


if __name__ == "__main__":
    unittest.main()
