"""L-6 机械判准：同源候选唯一性 + 可执行性，含三态（pass / fail / na）。"""
MODULE_ID = "core"
import ast
import json
import subprocess
import sys
import unittest

from _base import ROOT, sample_copy

VERIFIER = ROOT / "governance" / "verify_ledger.py"


def declared_check_count() -> int:
    tree = ast.parse(VERIFIER.read_text(encoding="utf-8"))
    fn = next(n for n in tree.body
              if isinstance(n, ast.FunctionDef) and n.name == "verify")
    return len({c.args[0].value for c in ast.walk(fn)
                if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
                and c.func.id == "add" and c.args
                and isinstance(c.args[0], ast.Constant)
                and isinstance(c.args[0].value, str)})


class LessonInvariantTest(unittest.TestCase):
    def _run(self, root, ledger, reg, board):
        return subprocess.run(
            [sys.executable, str(VERIFIER), "--root", str(root),
             "--registry", str(reg), "--ledger", str(ledger),
             "--board", str(board), "--json"],
            capture_output=True, text=True)

    def _rows(self, ctx, mutate=None):
        root, ledger, reg, board = ctx
        d = json.loads(ledger.read_text())
        # demo 是历史快照，其 superseded_decision 候选仍带旧的空 source_events。
        # 这里补真实 seq 只为隔离 L-6 判定；生产端反查另由合成夹具测试覆盖。
        seq = d["history"]["events"][0]["seq"]
        for c in d["lessons"]["candidates"]:
            if not c.get("source_events"):
                c["source_events"] = [seq]
        if mutate:
            mutate(d)
        ledger.write_text(json.dumps(d, ensure_ascii=False))
        out = self._run(root, ledger, reg, board)
        self.assertEqual(out.returncode, 0, out.stderr)
        payload = json.loads(out.stdout)
        return {c["id"]: c for c in payload["checks"]}, payload

    def test_superseded_candidate_points_to_real_event(self):
        """L-5 缺口已补：生产端从 state_digest 反查真实 seq，不靠夹具补。"""
        import importlib.util
        spec = importlib.util.spec_from_file_location("bcm", ROOT / "governance" / "build_capability_model.py")
        bcm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bcm)

        def state(decisions):
            return {"C.ONE": {"dec": list(decisions)}}

        events = [
            {"seq": 1, "state_digest": state(["D-001"])},
            {"seq": 2, "state_digest": state(["D-001"])},
            {"seq": 3, "state_digest": state(["D-001", "D-002"])},
            {"seq": 4, "state_digest": state(["D-001", "D-002"])},
        ]
        ledger = {"entries": [
            {"id": "D-002", "supersedes": "D-001"},
            {"id": "D-009", "supersedes": "D-008"},
        ]}
        cands = bcm.build_lesson_candidates(ledger, events, {"projects": []})
        by_kind = [c for c in cands if c["kind"] == "superseded_decision"]
        self.assertEqual(len(by_kind), 2)
        found = [c for c in by_kind if "D-002" in c["reason"]][0]
        missing = [c for c in by_kind if "D-009" in c["reason"]][0]
        self.assertEqual(found["source_events"], [3], "应指向 D-002 首次入账事件")
        self.assertEqual(missing["source_events"], [],
                         "查无真实事件时留空，由 L-6 判 na，不编造")

    def test_l5_fix_keeps_stable_candidate_id(self):
        """补 source_events 不改 cid：稳定 id 只由 (kind, sig) 决定。"""
        import hashlib
        cid = "LC-" + hashlib.sha1(
            ("superseded_decision" + ":" + "D-002").encode("utf-8")).hexdigest()[:6].upper()
        import importlib.util
        spec = importlib.util.spec_from_file_location("bcm2", ROOT / "governance" / "build_capability_model.py")
        bcm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bcm)
        events = [{"seq": 3, "state_digest": {"C.ONE": {"dec": ["D-002"]}}}]
        cands = bcm.build_lesson_candidates(
            {"entries": [{"id": "D-002", "supersedes": "D-001"}]}, events, {"projects": []})
        self.assertEqual(cands[0]["id"], cid)

    def test_present_candidates_pass_both(self):
        with sample_copy() as ctx:
            rows, payload = self._rows(ctx)
        self.assertEqual(rows["lesson_candidates_distinct"]["status"], "pass")
        self.assertEqual(rows["lesson_actionable"]["status"], "pass")
        self.assertEqual(len(payload["checks"]), declared_check_count())

    def test_same_source_candidate_is_rejected(self):
        def mutate(d):
            cands = d["lessons"]["candidates"]
            twin = json.loads(json.dumps(cands[0]))
            twin["id"] = "LC-TWIN-TEST"
            cands.append(twin)
        with sample_copy() as ctx:
            rows, _ = self._rows(ctx, mutate)
        row = rows["lesson_candidates_distinct"]
        self.assertEqual(row["status"], "fail", row)
        self.assertIn("同源重复", row["detail"])

    def test_candidate_without_next_action_is_rejected(self):
        def mutate(d):
            d["lessons"]["candidates"][0].pop("next_action", None)
        with sample_copy() as ctx:
            rows, _ = self._rows(ctx, mutate)
        row = rows["lesson_actionable"]
        self.assertEqual(row["status"], "fail", row)
        self.assertIn("缺 next_action", row["detail"])

    def test_candidates_without_source_events_are_na(self):
        """L-5 的生产端缺口不由 L-6 代判 fail：全无可判定字段 → na。"""
        def mutate(d):
            for c in d["lessons"]["candidates"]:
                c["source_events"] = []
        with sample_copy() as ctx:
            rows, _ = self._rows(ctx, mutate)
        row = rows["lesson_candidates_distinct"]
        self.assertEqual(row["status"], "na", row)
        self.assertFalse(row["ok"])

    def test_partial_source_events_are_skipped_not_failed(self):
        def mutate(d):
            d["lessons"]["candidates"][0]["source_events"] = []
        with sample_copy() as ctx:
            rows, _ = self._rows(ctx, mutate)
        row = rows["lesson_candidates_distinct"]
        self.assertEqual(row["status"], "pass", row)
        self.assertIn("跳过", row["detail"])

    def test_absent_candidates_are_na_not_pass(self):
        def mutate(d):
            d["lessons"]["candidates"] = []
        with sample_copy() as ctx:
            rows, payload = self._rows(ctx, mutate)
        for cid in ("lesson_candidates_distinct", "lesson_actionable"):
            self.assertEqual(rows[cid]["status"], "na")
            self.assertFalse(rows[cid]["ok"])
        na_ids = [c["id"] for c in payload["checks"] if c["status"] == "na"]
        self.assertIn("lesson_candidates_distinct", na_ids)
        self.assertIn("lesson_actionable", na_ids)


if __name__ == "__main__":
    unittest.main()
