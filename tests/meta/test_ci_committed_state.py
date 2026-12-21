"""CI 要验的是实际提交的状态：重产证之前，先唯读核对已提交的投影同代。"""
MODULE_ID = "meta"
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT, private_repo

CI = ROOT / ".github" / "workflows" / "ci.yml"


def projections(root):
    return subprocess.run([sys.executable, str(root / "scripts/system_model.py"), "--json",
                           "projections"], cwd=root, capture_output=True, text=True)


class CommittedProjectionsTest(unittest.TestCase):
    def test_committed_projections_are_same_generation(self):
        """验的是提交进来的那一版：CI 在这之前会重算报告，工作树本来就不同代。"""
        with tempfile.TemporaryDirectory() as td:
            clone = Path(td) / ROOT.name
            subprocess.run(["git", "clone", "-q", str(ROOT), str(clone)], check=True)
            proc = projections(clone)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["drifted"], [])

    def test_drift_after_a_report_change_is_red_and_named(self):
        root = private_repo()
        report = root / "governance/test_report.json"
        original = report.read_text(encoding="utf-8")
        self.addCleanup(report.write_text, original, encoding="utf-8")
        data = json.loads(original)
        data["summary"]["total"] = int(data["summary"]["total"]) + 1
        report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        proc = projections(root)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("product_views", json.loads(proc.stdout)["drifted"])

    @staticmethod
    def steps(job: str) -> list[dict]:
        """解析 ci.yml 某个 job 的步骤：[{name, run}]（不依赖 PyYAML）。"""
        text = CI.read_text(encoding="utf-8")
        start = text.index(f"\n  {job}:")
        rest = text[start + 1:]
        end = re.search(r"^  \S", rest[rest.index("\n") :], re.M)
        block = rest[: rest.index("\n") + end.start()] if end else rest
        steps: list[dict] = []
        lines = block.splitlines()
        for i, line in enumerate(lines):
            m = re.match(r"^      - name:\s*(.+)$", line)
            if m:
                steps.append({"name": m.group(1).strip(), "run": ""})
            elif steps and re.match(r"^        run:\s*(.*)$", line):
                inline = re.match(r"^        run:\s*(.*)$", line).group(1).strip()
                if inline in ("|", ">"):
                    body = []
                    for nxt in lines[i + 1:]:
                        if nxt.strip() and not nxt.startswith("          "):
                            break
                        body.append(nxt.strip())
                    steps[-1]["run"] = "\n".join(body)
                else:
                    steps[-1]["run"] = inline
        return steps

    def index_of(self, steps: list[dict], needle: str) -> int:
        hits = [i for i, st in enumerate(steps) if needle in st["run"]]
        self.assertTrue(hits, f"{needle} 不在任何步骤里")
        return hits[0]

    def test_ci_checks_before_it_regenerates_the_report(self):
        steps = self.steps("evidence")
        base = self.index_of(steps, "LDD_DOC_BASE=")
        committed = self.index_of(steps, "system_model.py --json projections")
        rebuild = self.index_of(steps, "rebuild_all.py --target . --approved-by ci --force")
        gate = self.index_of(steps, "bash scripts/check.sh")
        self.assertLess(base, committed)
        self.assertLess(committed, rebuild, "要先核对已提交状态，再换报告")
        self.assertLess(rebuild, gate)

    def committed_commands(self) -> list[list[str]]:
        steps = self.steps("evidence")
        run = steps[self.index_of(steps, "system_model.py --json projections")]["run"]
        cmds = []
        for line in run.splitlines():
            line = line.strip()
            if line.startswith("python3 "):
                cmds.append([sys.executable, *line.split()[1:]])
        self.assertGreaterEqual(len(cmds), 3)
        return cmds

    def run_all(self, root) -> tuple[list[int], str]:
        out, codes = "", []
        for cmd in self.committed_commands():
            proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=600)
            codes.append(proc.returncode)
            out += proc.stdout + proc.stderr
        return codes, out

    def test_each_listed_derived_file_is_caught_when_it_drifts(self):
        """在已提交状态（git HEAD 的干净 clone，基线必然全过）上逐个制造漂移，这一步要判红。"""
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        clone = Path(td.name) / ROOT.name
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(ROOT), str(clone)], check=True)
        codes, out = self.run_all(clone)
        self.assertEqual(codes, [0] * len(codes), out[-1500:])
        drifts = {
            "governance/ledger-driven-dev.html": lambda raw: raw.replace(
                b"const EMBED = {", b'const EMBED = {"drift":1,', 1),
            "docs/generated/ARCHITECTURE_MAP.html": lambda raw: raw + b"\n<!-- drift -->\n",
            "verification/generated/REVIEW_REPORT.json": lambda raw: raw.replace(
                b"{", b'{"drift": 1,', 1),
        }
        for rel, mutate in drifts.items():
            with self.subTest(file=rel):
                path = clone / rel
                original = path.read_bytes()
                path.write_bytes(mutate(original))
                codes, _ = self.run_all(clone)
                path.write_bytes(original)
                self.assertTrue(any(codes), f"{rel} 漂移后这一步仍全部通过")

    def test_formerly_uncheckable_files_are_now_in_the_step_and_documented(self):
        """COVERAGE_MAP.json / DATA_FLOW.html（goal-snapshot）/ S2 原先依赖本机安装副本，现已纳入先验。"""
        text = CI.read_text(encoding="utf-8")
        docs = (ROOT / "docs/03-证据与可信.md").read_text(encoding="utf-8")
        self.assertIn("--stages S1,S2,S4,S5,S6,S8", text)
        self.assertIn("coverage_map.py --check", text)
        for name in ("COVERAGE_MAP.json", "DATA_FLOW.html"):
            self.assertIn(name, docs, f"docs/03 要写明 {name} 的检查口径")

    def test_ci_passes_the_push_base_to_the_doc_gate(self):
        text = CI.read_text(encoding="utf-8")
        self.assertRegex(text, r'github\.event\.before')
        self.assertRegex(text, r"LDD_DOC_BASE_SOURCE")
        self.assertRegex(text, r"merge-base .*github\.base_ref|github\.base_ref.*merge-base")
        for job in ("evidence", "matrix"):
            block = text[text.index(f"  {job}:"):]
            self.assertIn("LDD_DOC_BASE", block.split("\n  matrix:")[0] if job == "evidence" else block)


if __name__ == "__main__":
    unittest.main()
