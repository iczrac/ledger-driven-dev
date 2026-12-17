"""领域模型只读校验：sample-project 通过，缺文件不算失败，坏模型失败。"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT, sample_project

MODULE_ID = "meta"

SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from domain_check import check_model, check_target  # noqa: E402


def _order() -> dict:
    return {
        "schema": "domain-model/1",
        "entities": [{
            "id": "Order",
            "attributes": [{"name": "amount", "type": "number", "required": True}],
        }],
        "relations": [],
        "constraints": [],
        "rules": [],
        "events": [],
    }


class DomainCheckTest(unittest.TestCase):
    def test_demo_shop_ok(self) -> None:
        report = check_target(sample_project())
        self.assertEqual(report["status"], "ok", report["errors"])
        self.assertEqual(report["errors"], [])

    def test_absent_is_not_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = check_target(Path(tmp))
        self.assertEqual(report["status"], "absent")
        self.assertEqual(report["errors"], [])

    def test_realized_by_must_be_domain_code(self) -> None:
        model = _order()
        model["entities"][0]["realized_by"] = ["order"]
        errors = check_model(model)
        self.assertTrue(any("realized_by" in err for err in errors))

    def test_unknown_field_and_dangling_relation(self) -> None:
        model = _order()
        model["note"] = "手写旁注"
        model["relations"] = [{
            "id": "pays",
            "from": "Order",
            "to": "Missing",
            "cardinality": "one_to_one",
        }]
        errors = check_model(model)
        self.assertTrue(any("未声明字段" in e for e in errors))
        self.assertTrue(any("Missing" in e for e in errors))

    def test_cli_demo_exits_zero(self) -> None:
        import subprocess
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS / "domain_check.py"),
             "--target", str(sample_project()), "--json"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], "ok")


if __name__ == "__main__":
    unittest.main()
