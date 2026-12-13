"""artifact_envelope 描述檔同步的契約測試（唯讀工作樹，temp 隔離）。"""
MODULE_ID = "tooling"

import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from _base import ROOT

SCRIPT = ROOT / "scripts" / "artifact_envelope.py"


def _load():
    spec = importlib.util.spec_from_file_location("artifact_envelope", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = _load()


class ArtifactEnvelopeTest(__import__("unittest").TestCase):
    def _fixture(self, tmp: Path):
        (tmp / "governance").mkdir(parents=True, exist_ok=True)
        (tmp / "docs/generated").mkdir(parents=True, exist_ok=True)
        payload = {"schema": "x/1", "value": 1}
        p = tmp / "docs/generated/ONE.json"
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        desc = {"schema": "artifact-envelopes/1", "mode": "shadow", "blocking": False,
                "artifacts": {"docs/generated/ONE.json": {
                    "authority": "derived", "status": "missing",
                    "content_digest": "sha256:" + "0" * 64}}}
        d = tmp / "governance/artifact_envelopes.json"
        d.write_text(json.dumps(desc, ensure_ascii=False, indent=2), encoding="utf-8")
        return p, d

    def test_sync_updates_digest_and_check_passes(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _p, d = self._fixture(tmp)
            bad = subprocess.run([sys.executable, str(SCRIPT), "--root", str(tmp), "check"],
                                 capture_output=True, text=True)
            self.assertIn("DRIFT", bad.stdout)
            ok = subprocess.run([sys.executable, str(SCRIPT), "--root", str(tmp), "sync",
                                 "--apply", "--approved-by", "iczrac"],
                                capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            after = json.loads(d.read_text(encoding="utf-8"))
            self.assertNotEqual(after["artifacts"]["docs/generated/ONE.json"]["content_digest"],
                                "sha256:" + "0" * 64)
            clean = subprocess.run([sys.executable, str(SCRIPT), "--root", str(tmp), "check"],
                                   capture_output=True, text=True)
            self.assertIn("OK", clean.stdout)
            self.assertNotIn("DRIFT", clean.stdout)

    def test_m5_status_uses_link_fields(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "governance").mkdir()
            (root / "a.json").write_text('{"a": 1}\n', encoding="utf-8")
            desc = {"schema": "artifact-envelopes/1", "mode": "shadow",
                    "blocking": False, "artifacts": {"a.json": {
                        "authority": "derived",
                        "content_digest": M.content_digest({"a": 1})}}}
            (root / "governance/artifact_envelopes.json").write_text(
                json.dumps(desc, ensure_ascii=False, indent=2), encoding="utf-8")
            result = M.compute_status(root, desc)
            self.assertEqual(result["rows"][0]["status"], "declared")
            self.assertIn("generated_by", result["rows"][0]["reason"])
            desc["artifacts"]["a.json"].update({
                "generated_by": "scripts/x.py", "inputs": ["src/x.py"],
                "source_digest": "sha256:abc"})
            verified = M.compute_status(root, desc)
            self.assertEqual(verified["rows"][0]["status"], "verified")

    def test_status_apply_requires_approver(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "governance").mkdir()
            desc = {"schema": "artifact-envelopes/1", "mode": "shadow",
                    "blocking": False, "artifacts": {}}
            (root / "governance/artifact_envelopes.json").write_text(
                json.dumps(desc, ensure_ascii=False, indent=2), encoding="utf-8")
            bad = subprocess.run([sys.executable, str(SCRIPT), "--root", str(root),
                                  "status", "--apply"], capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0)
            ok = subprocess.run([sys.executable, str(SCRIPT), "--root", str(root),
                                 "status", "--apply", "--approved-by", "test"],
                                capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertTrue((root / M.STATUS_OUT).is_file())

    def test_sync_requires_approver(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _p, _d = self._fixture(tmp)
            bad = subprocess.run([sys.executable, str(SCRIPT), "--root", str(tmp), "sync", "--apply"],
                                 capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0)


if __name__ == "__main__":
    __import__("unittest").main()
