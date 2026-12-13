"""coverage_map 的 R13 契約測試：逐檔歸屬，未歸屬明確可數。"""
MODULE_ID = "tooling"

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT

SCRIPT = ROOT / "scripts" / "coverage_map.py"


def _load():
    spec = importlib.util.spec_from_file_location("coverage_map", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = _load()


class CoverageMapTest(unittest.TestCase):
    def _fixture(self, root: Path):
        for rel in ("scripts/a.py", "docs/a.md", "tests/test_a.py", "mystery.bin",
                    "verification/generated/COVERAGE_MAP.json", "verification/generated/COVERAGE_MAP.html"):
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("x\n", encoding="utf-8")

    def test_classification_and_unowned_count(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._fixture(root)
            report = M.scan(root)
            self.assertEqual(report["counts"]["code"], 1)
            self.assertEqual(report["counts"]["docs"], 1)
            self.assertEqual(report["counts"]["tests"], 1)
            self.assertEqual(report["counts"]["unowned"], 1)
            self.assertEqual(report["unowned"], ["mystery.bin"])

    def test_check_detects_drift_and_apply_fixes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._fixture(root)
            bad = subprocess.run([sys.executable, str(SCRIPT), "--root", str(root), "--check"],
                                 capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0)
            ok = subprocess.run([sys.executable, str(SCRIPT), "--root", str(root), "--apply"],
                                capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            clean = subprocess.run([sys.executable, str(SCRIPT), "--root", str(root), "--check"],
                                   capture_output=True, text=True)
            self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
            data = json.loads((root / M.JSON_OUT).read_text(encoding="utf-8"))
            self.assertEqual(data["schema"], M.SCHEMA)


if __name__ == "__main__":
    unittest.main()
