"""本体投影专项：可复算 / 三类漂移 / 第七轴 / 先失败后通过。"""
from __future__ import annotations
MODULE_ID = "meta"

import ast
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT, sample_copy

sys.path.insert(0, str(ROOT / "scripts"))
import ontology  # noqa: E402
from ledger_feedback import check_rows  # noqa: E402
from ontology import (OUT_JSON, OUT_MD, build, check, domain_projection,  # noqa: E402
                      emit_md, expected_digest, observations_for, source_refs,
                      target_violations)


def declared_invariant_count() -> int:
    """不变量条数从权威源派生，测试不再手抄 32/34。"""
    tree = ast.parse((ROOT / "templates" / "verify_ledger.py").read_text(encoding="utf-8"))
    fn = next(n for n in tree.body
              if isinstance(n, ast.FunctionDef) and n.name == "verify")
    return len({c.args[0].value for c in ast.walk(fn)
                if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
                and c.func.id == "add" and c.args
                and isinstance(c.args[0], ast.Constant)
                and isinstance(c.args[0].value, str)})


def inject(ledger_path: Path, mutate) -> Path:
    d = json.loads(ledger_path.read_text(encoding="utf-8"))
    mutate(d)
    ledger_path.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return ledger_path.parent.parent


class OntologyTest(unittest.TestCase):

    def test_build_is_deterministic(self):
        a, b = build(ROOT), build(ROOT)
        self.assertEqual(a, b)
        self.assertEqual(a["ontology_digest"], expected_digest(ROOT))
        self.assertEqual(len(a["ontology_digest"]), 64)

    def test_generated_projection_is_read_only_and_synced(self):
        onto = build(ROOT)
        stored = json.loads((ROOT / OUT_JSON).read_text(encoding="utf-8"))
        self.assertEqual(stored, onto)
        self.assertEqual((ROOT / OUT_MD).read_text(encoding="utf-8"), emit_md(onto))
        self.assertTrue(check(ROOT)["ok"])

    def test_invariant_ids_follow_verifier_edits_within_one_process(self):
        """解析结果按源码内容缓存：文件一改必须跟着变，不能给旧清单。"""
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "templates" / "verify_ledger.py"
            path.parent.mkdir()
            path.write_text('add("one")\n', encoding="utf-8")
            self.assertEqual(ontology.invariant_ids(Path(td)), ["one"])
            path.write_text('add("two")\n', encoding="utf-8")
            self.assertEqual(ontology.invariant_ids(Path(td)), ["two"])

    def test_value_domains_match_real_code_enums(self):
        onto = build(ROOT)
        self.assertEqual(onto["drift"], [])
        self.assertEqual(onto["summary"]["drift_count"], 0)
        self.assertEqual(onto["summary"]["value_domains"], 18)
        for d in onto["value_domains"]:
            if d["observed_ref"]:
                self.assertEqual(d["observed_values"], d["values"], d["id"])
        self.assertEqual(len(onto["invariant_ids"]), declared_invariant_count())

    def test_polyseme_is_disambiguated_not_unified(self):
        onto = build(ROOT)
        polys = [x for x in onto["ubiquitous_language"] if x["polyseme"]]
        self.assertEqual(sorted(x["term"] for x in polys), ["kind", "severity", "status"])
        for x in polys:
            self.assertTrue(x["qualified_form"].startswith("<Type>."))
        for d in onto["value_domains"]:
            self.assertIn(".", d["id"])

    def test_no_orphan_source_refs_and_relations(self):
        onto = build(ROOT)
        for ref in source_refs(ROOT):
            self.assertFalse(Path(ref["path"]).is_absolute())
            self.assertTrue((ROOT / ref["path"]).is_file())
        for rel in onto["relations"]:
            self.assertTrue(rel["derivation"])
            src = rel["source_ref"].split("#")[0]
            self.assertTrue((ROOT / src).is_file(), src)

    def test_check_catches_illegal_status_and_recovers(self):
        with sample_copy() as (tmp, ledger_path, _reg, _board):
            proj = tmp / "projects" / "sample-project"
            inject(ledger_path, lambda d: d["entries"][0].update(status="rogue-status"))
            bad = check(ROOT, proj)
            self.assertFalse(bad["ok"])
            self.assertIn("undeclared_value",
                          [v["kind"] for v in bad["target"]["violations"]])
            # 修复后必须重新通过：先失败后通过，而不是永远报警。
            inject(ledger_path, lambda d: d["entries"][0].update(status="decided"))
            self.assertTrue(check(ROOT, proj)["ok"])

    def test_check_catches_cardinality_contradiction(self):
        with sample_copy() as (tmp, ledger_path, _reg, _board):
            proj = tmp / "projects" / "sample-project"

            def duplicate(d):
                first = d["capability_model"]["projects"][0]
                d["capability_model"]["projects"] = [first, json.loads(json.dumps(first))]

            inject(ledger_path, duplicate)
            bad = check(ROOT, proj)
            self.assertFalse(bad["ok"])
            kinds = [v["kind"] for v in bad["target"]["violations"]]
            self.assertIn("cardinality_contradiction", kinds)
            self.assertIn("本体基数违例", " ".join(bad["errors"]))

    def test_check_catches_polyseme_and_undeclared_entity(self):
        with sample_copy() as (tmp, ledger_path, _reg, _board):
            proj = tmp / "projects" / "sample-project"

            def mutate(d):
                d["status"] = "bare"
                d["rogue_top"] = {"x": 1}

            inject(ledger_path, mutate)
            kinds = [v["kind"] for v in check(ROOT, proj)["target"]["violations"]]
            self.assertIn("polyseme_violation", kinds)
            self.assertIn("undeclared_entity", kinds)
            # 裸 status 只被 polyseme 命名一次，不重复计入未声明实体。
            self.assertEqual(kinds.count("undeclared_entity"), 1)

    def test_diff_emits_valid_ontology_observations(self):
        with sample_copy() as (tmp, ledger_path, _reg, _board):
            proj = tmp / "projects" / "sample-project"
            inject(ledger_path, lambda d: d["entries"][0].update(status="rogue-status"))
            tv = target_violations(ROOT, proj, build(ROOT))
            rows = observations_for(tv)
            self.assertTrue(rows)
            self.assertTrue(all(o["affected_axis"] == "ontology" for o in rows))
            self.assertTrue(check_rows(rows)["ok"])
            self.assertEqual(observations_for(tv), rows)

    def test_unupgraded_project_reports_binding_as_na(self):
        with sample_copy() as (tmp, _ledger, _reg, _board):
            proj = tmp / "projects" / "sample-project"
            result = check(ROOT, proj)
            self.assertTrue(result["ok"])
            self.assertEqual(result["target"]["binding"], "na")

    def test_upgrade_binds_seventh_axis(self):
        with sample_copy() as (tmp, ledger_path, _reg, _board):
            proj = tmp / "projects" / "sample-project"
            cmd = [sys.executable, str(ROOT / "scripts" / "upgrade.py"),
                   "--target", str(proj), "apply", "--approved-by", "gate-bot"]
            self.assertEqual(subprocess.run(cmd, capture_output=True, text=True).returncode, 0)
            d = json.loads(ledger_path.read_text(encoding="utf-8"))
            self.assertEqual(d["governance_meta"]["ontology_digest"], expected_digest(ROOT))
            self.assertEqual(check(ROOT, proj)["target"]["binding"], "pass")

    def test_domain_projection_names_gaps_without_writing_ledger(self):
        self.assertEqual(domain_projection(ROOT)["status"], "absent")
        self.assertNotIn("domain_projection", build(ROOT))
        with sample_copy() as (tmp, ledger_path, _reg, _board):
            proj = tmp / "projects" / "sample-project"
            before = ledger_path.read_bytes()
            view = domain_projection(proj)
            self.assertEqual(view["status"], "ok")
            self.assertEqual(
                {gap["name"] for gap in view["gaps"]},
                {"READY", "QUERY"},
            )
            self.assertTrue(all(gap["kind"] == "unrealized_capability_domain"
                                for gap in view["gaps"]))
            result = check(ROOT, proj)
            self.assertTrue(result["ok"])
            self.assertEqual(result["domain_projection"]["status"], "ok")
            self.assertEqual(ledger_path.read_bytes(), before)

    def test_domain_collision_is_named(self):
        with sample_copy() as (tmp, ledger_path, _reg, _board):
            proj = tmp / "projects" / "sample-project"
            model_path = proj / "domain" / "DOMAIN_MODEL.json"
            model = json.loads(model_path.read_text(encoding="utf-8"))
            model["entities"].append({
                "id": "Capability",
                "realized_by": ["NOPE"],
                "attributes": [{"name": "name", "type": "string", "required": True}],
            })
            model_path.write_text(json.dumps(model), encoding="utf-8")
            before = ledger_path.read_bytes()
            view = domain_projection(proj)
            kinds = {item["kind"] for item in view["conflicts"]}
            self.assertEqual(view["status"], "conflict")
            self.assertIn("entity_type_collision", kinds)
            self.assertIn("unknown_realized_by", kinds)
            self.assertFalse(check(ROOT, proj)["ok"])
            self.assertEqual(ledger_path.read_bytes(), before)

    def test_write_requires_human_approval(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "ontology.py"),
               "build", "--apply", "--json"]
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(r.returncode, 2)
        self.assertIn("approved-by", r.stderr)


if __name__ == "__main__":
    unittest.main()
