"""全域系統模型 M0/M1 的契約測試（立項＋圖紙兩階段）。

邊界：只測模型檢查與視圖生成，不碰既有 registry／帳本。
"""
MODULE_ID = "tooling"

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from _base import ROOT

SCRIPT = ROOT / "scripts" / "system_model.py"
CHARTER = "governance/system-model/goal_charter.json"
DESIGN = "governance/system-model/blueprint_design.json"


def _load():
    spec = importlib.util.spec_from_file_location("system_model", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = _load()


class SystemModelTest(__import__("unittest").TestCase):
    # 任何 --apply 測試都不能把 repo-owned 產物留在測試狀態。
    # 2026-12-14 的 execution_overlays 不同代就是 build/accept/execution 測試
    # 只還原 build_loop、沒還原覆蓋層造成的。這裡在每個測試前後做全量快照。
    MUTABLE_PATHS = (
        M.CHARTER, M.DESIGN, M.BUILD_LOOP, M.REGISTRY_BRIDGE,
        M.ONTO_PROJECTION, M.ONTO_SOURCES, M.GOVERNANCE_EDGES, M.EXECUTION_OVERLAYS,
        M.EXECUTION_INPUTS,
        M.CAPACITY_DECLARATIONS, M.CAPACITY_PROFILE, M.CAPACITY_SIMULATION,
        M.DIAG_SNAPSHOT, M.EXECUTION_VALIDATION, M.ONTOLOGY,
        M.EDGES_HTML, M.PRODUCTS_HTML, M.SCENE_MANIFEST, M.SCENE_PREVIEW,
        *M.VIEWS, *M.PRODUCT_VIEW_FILES.values(),
    )

    def setUp(self):
        self._mutable_backup = {}
        for rel in self.MUTABLE_PATHS:
            p = ROOT / rel
            self._mutable_backup[rel] = p.read_bytes() if p.is_file() else None

    def tearDown(self):
        M.ROOT = ROOT
        for rel, data in self._mutable_backup.items():
            p = ROOT / rel
            if data is None:
                if p.is_file():
                    p.unlink()
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)

    def test_check_ok_on_committed_model(self):
        r = M.check()
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(r["counts"]["capabilities"], 4)
        self.assertEqual(r["counts"]["module_groups"], 3)

    def test_broken_goal_binding_is_detected(self):
        d = M.load(M.DESIGN)
        d["goal_ref"]["digest"] = "sha256:" + "0" * 64
        original = (ROOT / DESIGN).read_text(encoding="utf-8")
        try:
            (ROOT / DESIGN).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
            r = M.check()
            self.assertFalse(r["ok"])
            self.assertTrue(any("goal_ref.digest" in e for e in r["errors"]))
        finally:
            (ROOT / DESIGN).write_text(original, encoding="utf-8")

    def test_orphan_port_is_detected(self):
        d = M.load(M.DESIGN)
        d["module_groups"][2]["ports"] = []
        original = (ROOT / DESIGN).read_text(encoding="utf-8")
        try:
            (ROOT / DESIGN).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
            r = M.check()
            self.assertFalse(r["ok"])
            self.assertTrue(any("孤端口" in e for e in r["errors"]))
        finally:
            (ROOT / DESIGN).write_text(original, encoding="utf-8")

    def test_ai_inferred_cannot_be_approved(self):
        d = M.load(M.DESIGN)
        d["state"] = "approved"
        d["provenance"] = "ai-inferred"
        original = (ROOT / DESIGN).read_text(encoding="utf-8")
        try:
            (ROOT / DESIGN).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
            r = M.check()
            self.assertTrue(any("RUL-HUMAN-REVIEW" in e for e in r["errors"]))
        finally:
            (ROOT / DESIGN).write_text(original, encoding="utf-8")

    def test_port_semantic_mismatch_is_detected(self):
        d = M.load(M.DESIGN)
        for g in d["module_groups"]:
            for port in g.get("ports") or []:
                if port["id"] == "P-BP-OUT":
                    port["provides"] = "CAP-VIEW-GEN"
        original = (ROOT / M.DESIGN).read_text(encoding="utf-8")
        try:
            (ROOT / M.DESIGN).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
            r = M.check()
            self.assertFalse(r["ok"])
            self.assertTrue(any("端口語意錯配" in e for e in r["errors"]))
        finally:
            (ROOT / M.DESIGN).write_text(original, encoding="utf-8")

    def test_self_source_ref_is_detected(self):
        d = M.load(M.DESIGN)
        d["capabilities"][1]["source_ref"] = M.DESIGN.as_posix()
        original = (ROOT / M.DESIGN).read_text(encoding="utf-8")
        try:
            (ROOT / M.DESIGN).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
            r = M.check()
            self.assertTrue(any("自指" in e for e in r["errors"]))
        finally:
            (ROOT / M.DESIGN).write_text(original, encoding="utf-8")

    def test_review_requires_approval_and_records_findings(self):
        bad = subprocess.run([sys.executable, str(SCRIPT), "review", "--apply"],
                             capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        original = (ROOT / M.DESIGN).read_text(encoding="utf-8")
        staged = json.loads(original)
        staged["state"] = "draft"
        staged["provenance"] = "ai-inferred"
        staged.pop("review", None)
        (ROOT / M.DESIGN).write_text(json.dumps(staged, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            ok = subprocess.run([sys.executable, str(SCRIPT), "review", "--apply",
                                 "--approved-by", "iczrac", "--note", "測試用審查"],
                                capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            d = M.load(M.DESIGN)
            self.assertEqual(d["state"], "reviewed")
            self.assertEqual(d["provenance"], "human-reviewed")
            self.assertEqual(d["review"]["reviewed_by"], "iczrac")
        finally:
            (ROOT / M.DESIGN).write_text(original, encoding="utf-8")

    def test_views_are_single_file_and_digest_bearing(self):
        r = subprocess.run([sys.executable, str(SCRIPT), "views", "--apply",
                            "--approved-by", "test"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = M.check()
        md = report["model_digest"]
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual(report["views_checked"], 7)
        for rel in M.VIEWS:
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(md, text, rel.as_posix())
            self.assertNotIn("http://", text)
            self.assertNotIn("https://", text)
            self.assertNotIn("//cdn", text)
            self.assertLess(len(text), 20000)
        for rel, tag in zip(M.DEDICATED_VIEWS, ("V1", "V5", "V7")):
            self.assertIn(tag, (ROOT / rel).read_text(encoding="utf-8").split("</title>")[0])

    def test_hand_edited_view_is_detected(self):
        subprocess.run([sys.executable, str(SCRIPT), "views", "--apply",
                        "--approved-by", "test"], capture_output=True, text=True, check=True)
        path = ROOT / M.V7_STATE
        original = path.read_text(encoding="utf-8")
        try:
            path.write_text(original + "\n<!-- hand edit -->\n", encoding="utf-8")
            r = M.check()
            self.assertFalse(r["ok"])
            self.assertTrue(any("視圖漂移" in e and "V7_STATE" in e for e in r["errors"]))
        finally:
            path.write_text(original, encoding="utf-8")

    def test_missing_node_fields_are_detected(self):
        d = M.load(M.DESIGN)
        d["module_groups"][0].pop("state", None)
        d["module_groups"][1]["ports"][0].pop("source_ref", None)
        d["rules"][0].pop("metric", None)
        d["test_intents"][0].pop("source_ref", None)
        original = (ROOT / M.DESIGN).read_text(encoding="utf-8")
        try:
            (ROOT / M.DESIGN).write_text(json.dumps(d, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
            r = M.check()
            self.assertFalse(r["model_ok"])
            for needle in ("MOD-GOAL 缺 state", "P-GOAL-IN 缺 source_ref",
                           "RUL-SOURCED 缺 metric", "TI-01 缺 source_ref"):
                self.assertTrue(any(needle in e for e in r["errors"]), needle)
        finally:
            (ROOT / M.DESIGN).write_text(original, encoding="utf-8")

    def test_self_source_ref_on_module_is_detected(self):
        d = M.load(M.DESIGN)
        d["module_groups"][0]["source_ref"] = M.DESIGN.as_posix()
        original = (ROOT / M.DESIGN).read_text(encoding="utf-8")
        try:
            (ROOT / M.DESIGN).write_text(json.dumps(d, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
            r = M.check()
            self.assertTrue(any("MOD-GOAL" in e and "自指" in e for e in r["errors"]))
        finally:
            (ROOT / M.DESIGN).write_text(original, encoding="utf-8")

    def _backup_loop(self):
        p = ROOT / M.BUILD_LOOP
        return p.read_bytes() if p.is_file() else None

    def _restore_loop(self, data):
        p = ROOT / M.BUILD_LOOP
        if data is None:
            p.unlink(missing_ok=True)
        else:
            p.write_bytes(data)

    def test_build_accept_chain_is_mechanical(self):
        backup = self._backup_loop()
        try:
            b = subprocess.run([sys.executable, str(SCRIPT), "build", "--apply",
                                "--approved-by", "test"], capture_output=True, text=True)
            self.assertEqual(b.returncode, 0, b.stdout + b.stderr)
            loop = json.loads((ROOT / M.BUILD_LOOP).read_text(encoding="utf-8"))
            self.assertEqual(len(loop["items"]), 5)
            self.assertTrue(all(i["state"] == "executed" for i in loop["items"]))
            a = subprocess.run([sys.executable, str(SCRIPT), "accept", "--apply",
                                "--approved-by", "iczrac"], capture_output=True, text=True)
            self.assertEqual(a.returncode, 0, a.stdout + a.stderr)
            ex = subprocess.run([sys.executable, str(SCRIPT), "execution", "--apply",
                                 "--approved-by", "test"], capture_output=True, text=True)
            self.assertEqual(ex.returncode, 0, ex.stdout + ex.stderr)
            r = M.check()
            self.assertTrue(r["ok"], r["errors"])
            self.assertTrue(r["build_loop"]["exit_met"])
            dup = subprocess.run([sys.executable, str(SCRIPT), "accept", "--apply",
                                  "--approved-by", "iczrac"], capture_output=True, text=True)
            self.assertNotEqual(dup.returncode, 0)
        finally:
            self._restore_loop(backup)

    def test_all_test_intents_are_accepted(self):
        backup = self._backup_loop()
        try:
            subprocess.run([sys.executable, str(SCRIPT), "build", "--apply",
                            "--approved-by", "test"], capture_output=True, text=True, check=True)
            subprocess.run([sys.executable, str(SCRIPT), "accept", "--apply",
                            "--approved-by", "iczrac"], capture_output=True, text=True, check=True)
            loop = json.loads((ROOT / M.BUILD_LOOP).read_text(encoding="utf-8"))
            self.assertEqual(len(loop["test_intents"]), 4)
            self.assertTrue(all(t["state"] == "accepted" and t.get("accepted_by")
                                for t in loop["test_intents"]))
            r = M.check()
            self.assertEqual(r["build_loop"]["tests_accepted"], 4)
            self.assertTrue(r["build_loop"]["all_tests_accepted"])
        finally:
            self._restore_loop(backup)

    def test_test_intent_evidence_drift_blocks_acceptance(self):
        backup = self._backup_loop()
        try:
            subprocess.run([sys.executable, str(SCRIPT), "build", "--apply",
                            "--approved-by", "test"], capture_output=True, text=True, check=True)
            path = ROOT / M.BUILD_LOOP
            loop = json.loads(path.read_text(encoding="utf-8"))
            key = M.DIAG_SNAPSHOT.as_posix()
            loop["evidence"]["TI-EV-04"]["artifacts"][key] = "sha256:" + "0" * 64
            path.write_text(json.dumps(loop, ensure_ascii=False, indent=2), encoding="utf-8")
            bad = subprocess.run([sys.executable, str(SCRIPT), "accept", "--apply",
                                  "--approved-by", "iczrac"], capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0)
            self.assertTrue(any("TI-EV-04" in e for e in M.check()["errors"]))
        finally:
            self._restore_loop(backup)

    def test_evidence_digest_drift_blocks_acceptance(self):
        backup = self._backup_loop()
        try:
            subprocess.run([sys.executable, str(SCRIPT), "build", "--apply",
                            "--approved-by", "test"], capture_output=True, text=True, check=True)
            path = ROOT / M.BUILD_LOOP
            loop = json.loads(path.read_text(encoding="utf-8"))
            key = M.V7_STATE.as_posix()
            loop["evidence"]["EV-VIEW"]["artifacts"][key] = "sha256:" + "0" * 64
            path.write_text(json.dumps(loop, ensure_ascii=False, indent=2), encoding="utf-8")
            bad = subprocess.run([sys.executable, str(SCRIPT), "accept", "--apply",
                                  "--approved-by", "iczrac"], capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0)
            self.assertTrue(any("證據摘要失配" in e for e in M.check()["errors"]))
        finally:
            self._restore_loop(backup)

    def test_accept_requires_human_approval(self):
        backup = self._backup_loop()
        try:
            subprocess.run([sys.executable, str(SCRIPT), "build", "--apply",
                            "--approved-by", "test"], capture_output=True, text=True, check=True)
            bad = subprocess.run([sys.executable, str(SCRIPT), "accept", "--apply"],
                                 capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0)
        finally:
            self._restore_loop(backup)

    def test_diagnose_reports_gaps_without_pressure(self):
        d = M.diagnose()
        self.assertEqual(d["schema"], "system-model-diagnose/1")
        self.assertTrue(d["ok"])  # 工具跑成功，不是系統無缺口
        self.assertEqual(d["status"], "gaps_found")
        self.assertIn("MOD-VIEW", d["gaps"]["terminal_modules"])
        # 2026-12-14 容量改由本 repo 證據實算（blueprint_design 宣告節點數／build_loop
        # accepted 節點數），非改診斷放水：診斷仍 gaps_found，只是容量缺口真的下降。
        self.assertEqual(d["unknowns"]["capacity"], "declared")
        self.assertEqual(d["unknowns"]["pressure_result"], "computed")

    def test_diagnose_catches_injected_faults(self):
        tmp = Path(tempfile.mkdtemp(prefix="m3-diagnose-"))
        original_root = M.ROOT
        try:
            shutil.copytree(ROOT / "governance/system-model", tmp / "governance/system-model")
            shutil.copy2(ROOT / "governance/registry.json", tmp / "governance/registry.json")
            shutil.copytree(ROOT / "verification/generated", tmp / "verification/generated")
            p = tmp / M.DESIGN
            d = json.loads(p.read_text(encoding="utf-8"))
            d["module_groups"][0].setdefault("ports", []).append(
                {"id": "P-GHOST", "direction": "out", "type": "ghost/1",
                 "provides": "CAP-GOAL-MODEL"})
            d["module_groups"][0]["realizes"] = ["CAP-NOPE"]
            p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
            M.ROOT = tmp
            diag = M.diagnose()
            self.assertIn("P-GHOST", diag["orphan_ports"])
            self.assertTrue(any("CAP-NOPE" in x for x in diag["dangling"]))
            # 容量已改由可核實來源實算，負載不再是 unknown（見 test_diagnose_reports_gaps_without_pressure）。
            self.assertEqual(diag["unknowns"]["load"], "declared")
        finally:
            M.ROOT = original_root
            shutil.rmtree(tmp, ignore_errors=True)

    def test_diagnose_summary_is_concise_and_actionable(self):
        r = subprocess.run([sys.executable, str(SCRIPT), "diagnose", "--summary"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lines = r.stdout.strip().splitlines()
        self.assertLessEqual(len(lines), 10)
        self.assertTrue(any("[M3] status=" in x for x in lines))
        self.assertTrue(any("[HIGH]" in x for x in lines))
        self.assertTrue(any("[PRESSURE]" in x for x in lines))

    def test_views_help_matches_view_count(self):
        r = subprocess.run([sys.executable, str(SCRIPT), "--help"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"生成 {len(M.VIEWS)} 張單檔 HTML 視圖", r.stdout)

    def test_execution_slots_and_overlays_are_aligned(self):
        r = subprocess.run([sys.executable, str(SCRIPT), "execution", "--apply",
                            "--approved-by", "test"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = M.check()
        self.assertTrue(report["ok"], report["errors"])
        self.assertTrue(report["execution_overlays"]["exit_met"])
        projection = json.loads((ROOT / M.ONTO_PROJECTION).read_text(encoding="utf-8"))
        overlay = json.loads((ROOT / M.EXECUTION_OVERLAYS).read_text(encoding="utf-8"))
        self.assertEqual(len(projection["execution_slots"]), len(M.EXECUTION_SLOTS))
        self.assertTrue(overlay["human_owned"])
        self.assertTrue(all("node_id" in i for i in overlay["items"]))

    def test_execution_overlay_drift_is_detected(self):
        p = ROOT / M.EXECUTION_OVERLAYS
        original = p.read_bytes()
        try:
            obj = json.loads(original.decode("utf-8"))
            obj["items"] = obj["items"][:-1]
            p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
            r = M.check()
            self.assertFalse(r["ok"])
            self.assertTrue(any("execution_overlays" in e for e in r["errors"]))
        finally:
            p.write_bytes(original)

    def test_capacity_profile_and_simulation_are_aligned(self):
        r = subprocess.run([sys.executable, str(SCRIPT), "capacity", "--apply",
                            "--approved-by", "test"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = M.check()
        self.assertTrue(report["ok"], report["errors"])
        cap = report["capacity"]
        self.assertTrue(cap["ok"])
        # 容量改由本 repo 證據實算後，模擬不再 not_run（宣告值來自 provenance，非人填）。
        self.assertEqual(cap["pressure_result"], "computed")
        self.assertTrue((ROOT / M.CAPACITY_DECLARATIONS).is_file())

    def test_capacity_simulation_computes_overload_and_propagation(self):
        design = M.load(M.DESIGN)
        profile = {"items": [
            {"module": "MOD-GOAL", "capacity": 10, "load": 12,
             "unit": "req/s", "source_ref": "fixture"},
            {"module": "MOD-BLUEPRINT", "capacity": 100, "load": 20,
             "unit": "req/s", "source_ref": "fixture"},
            {"module": "MOD-VIEW", "capacity": "unknown", "load": "unknown",
             "unit": "unknown", "source_ref": "missing"},
        ]}
        sim = M.simulate_capacity(design, profile, "sha256:test")
        self.assertEqual(sim["pressure_result"], "computed")
        by = {i["module"]: i for i in sim["items"]}
        self.assertEqual(by["MOD-GOAL"]["state"], "over")
        self.assertEqual(by["MOD-BLUEPRINT"]["state"], "upstream_pressure")
        self.assertEqual(by["MOD-VIEW"]["state"], "unknown")
        self.assertEqual(sim["first_to_saturate"], "MOD-GOAL")

    def test_capacity_drift_is_detected(self):
        p = ROOT / M.CAPACITY_PROFILE
        original = p.read_bytes()
        try:
            obj = json.loads(original.decode("utf-8"))
            obj["items"] = obj["items"][:-1]
            p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
            r = M.check()
            self.assertFalse(r["ok"])
            self.assertTrue(any("容量投影漂移" in e for e in r["errors"]))
        finally:
            p.write_bytes(original)

    def test_product_views_cover_six_missing_artifacts(self):
        r = subprocess.run([sys.executable, str(SCRIPT), "products", "--apply",
                            "--approved-by", "test"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = M.check()
        self.assertTrue(report["ok"], report["errors"])
        pv = report["product_views"]
        self.assertTrue(pv["exit_met"])
        self.assertEqual(pv["files"], 7)
        for pid, rel in M.PRODUCT_VIEW_FILES.items():
            obj = json.loads((ROOT / rel).read_text(encoding="utf-8"))
            self.assertTrue(obj["schema"].endswith("/1"), pid)

    def test_governance_edges_are_aligned_and_missing_products_visible(self):
        r = subprocess.run([sys.executable, str(SCRIPT), "edges", "--apply",
                            "--approved-by", "test"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = M.check()
        self.assertTrue(report["ok"], report["errors"])
        ge = report["governance_edges"]
        self.assertTrue(ge["exit_met"])
        self.assertEqual(ge["rules"], 13)
        self.assertEqual(ge["products"], 20)
        edges = json.loads((ROOT / M.GOVERNANCE_EDGES).read_text(encoding="utf-8"))
        # P04/P07 过去由 demo-shop 充数，2026-12-17 起如实标 missing；补上任一项须同步改这里。
        self.assertEqual(edges["gaps"]["missing_products"], ["P04", "P07"])
        self.assertTrue(report["product_views"]["exit_met"])
        self.assertFalse(any(r["id"] in edges["gaps"]["unbound_rules"]
                             for r in edges["rules"]))

    def test_governance_edges_drift_is_detected(self):
        p = ROOT / M.GOVERNANCE_EDGES
        original = p.read_bytes()
        try:
            edges = json.loads(original.decode("utf-8"))
            edges["rules"] = edges["rules"][:-1]
            p.write_text(json.dumps(edges, ensure_ascii=False, indent=2), encoding="utf-8")
            r = M.check()
            self.assertFalse(r["ok"])
            self.assertTrue(any("governance_edges" in e for e in r["errors"]))
        finally:
            p.write_bytes(original)

    def test_ontology_projection_marks_missing_types_and_external_rules(self):
        # 2026-12-15 需求變更：四個型別改由 ontology_sources.json 登錄的本地來源投影，
        # 不再硬編碼 foreign 指標；因此 missing 由 4 降為 0、sourced_types 為 4。
        # R1–R13 的權威陳述仍在外部設計檔，狀態維持 external（13 條不變）。
        r = subprocess.run([sys.executable, str(SCRIPT), "ontology", "--apply",
                            "--approved-by", "test"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = M.check()
        self.assertTrue(report["ok"], report["errors"])
        op = report["ontology_projection"]
        self.assertTrue(op["exit_met"])
        self.assertEqual(op["missing"], 0)
        self.assertEqual(op["sourced"], 4)
        self.assertLess(op["unsourced_ratio"], 0.5)
        proj = json.loads((ROOT / M.ONTO_PROJECTION).read_text(encoding="utf-8"))
        self.assertEqual([t["id"] for t in proj["sourced_types"]],
                         ["Event", "StateMachine", "Rule", "Contract"])
        self.assertEqual(proj["missing_types"], [])
        self.assertEqual(len(proj["rules"]), 13)
        self.assertTrue(all(r["state"] == "external" for r in proj["rules"]))

    def test_ontology_sources_reference_existing_repo_files(self):
        sources = json.loads((ROOT / M.ONTO_SOURCES).read_text(encoding="utf-8"))
        for key in ("schema", "sources", "types", "rules", "note"):
            self.assertIn(key, sources)
        for name, src in sources["sources"].items():
            self.assertTrue((ROOT / src["path"]).is_file(), f"{name} → {src['path']}")
            self.assertTrue(src["field"], name)
            self.assertTrue(src["semantics"], name)
        md = M.check()["model_digest"]
        proj = M.build_ontology_projection(md)
        for item in proj["sourced_types"] + proj["missing_types"]:
            path = item["source_ref"].split("#")[0]
            self.assertTrue((ROOT / path).is_file(), item["id"])
            for extra in item.get("also_source_refs") or []:
                self.assertTrue((ROOT / extra.split("#")[0]).is_file(), extra)
        for item in proj["rules"]:
            self.assertTrue((ROOT / item["local_ref"].split("#")[0]).is_file(), item["id"])
            self.assertTrue(item["local_verified"], item.get("verify_error"))
            # 規則的權威陳述仍是 foreign；本地只有綁定，不得冒充本地本體
            self.assertEqual(item["authority"], "foreign")
            self.assertTrue(item["source_ref"].startswith("foreign:"))
            self.assertTrue(item["unknown"])

    def test_ontology_projection_is_same_generation_with_sources_file(self):
        md = M.check()["model_digest"]
        want = M.build_ontology_projection(md)
        disk = json.loads((ROOT / M.ONTO_PROJECTION).read_text(encoding="utf-8"))
        self.assertEqual(disk, want)
        sources = json.loads((ROOT / M.ONTO_SOURCES).read_text(encoding="utf-8"))
        self.assertEqual(want["sources_digest"], M.digest(sources))
        self.assertEqual(want["sources"], M.ONTO_SOURCES.as_posix())

    def test_ontology_gaps_drop_but_status_stays_gaps_found(self):
        d = M.diagnose()
        self.assertEqual(d["status"], "gaps_found")
        # 真下降：四個型別已有本地來源，缺口由 4 降為 0
        self.assertEqual(d["gaps"]["ontology_missing_types"], [])
        # 結構性仍在：R1–R13 的權威陳述仍在外部，13 條不降
        self.assertEqual(len(d["gaps"]["ontology_external_rules"]), 13)
        self.assertTrue(d["gaps"]["terminal_modules"])

    def test_ontology_coverage_ratio_and_stop_rule_are_computed(self):
        md = M.check()["model_digest"]
        proj = M.build_ontology_projection(md)
        cov = proj["coverage"]
        total = cov["defined_types"] + cov["missing_types"]
        self.assertEqual(cov["unsourced_ratio"], round(cov["missing_types"] / total, 3))
        self.assertEqual(cov["stop"], cov["missing_types"] / total > 0.5)
        self.assertFalse(cov["stop"])
        # 來源不見了：型別必須退回 requires_local_source，比例與 stop 仍由實算產生
        p = ROOT / M.ONTO_SOURCES
        original = p.read_text(encoding="utf-8")
        try:
            broken = json.loads(original)
            for entry in broken["types"]:
                entry["source"] = "missing_source"
            p.write_text(json.dumps(broken, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
            degraded = M.build_ontology_projection(md)
            self.assertEqual([t["id"] for t in degraded["missing_types"]],
                             ["Event", "StateMachine", "Rule", "Contract"])
            self.assertTrue(all(t["state"] == "requires_local_source"
                                for t in degraded["missing_types"]))
            self.assertTrue(all(t["verify_error"] for t in degraded["missing_types"]))
            self.assertEqual(degraded["coverage"]["missing_types"], 4)
            self.assertEqual(degraded["coverage"]["unsourced_ratio"], 0.133)
            self.assertFalse(degraded["coverage"]["stop"])
        finally:
            p.write_text(original, encoding="utf-8")

    def test_ontology_projection_drift_is_detected(self):
        p = ROOT / M.ONTO_PROJECTION
        original = p.read_bytes()
        try:
            proj = json.loads(original.decode("utf-8"))
            proj["defined"] = proj["defined"][:-1]
            p.write_text(json.dumps(proj, ensure_ascii=False, indent=2), encoding="utf-8")
            r = M.check()
            self.assertFalse(r["ok"])
            self.assertTrue(any("ontology_projection" in e for e in r["errors"]))
        finally:
            p.write_bytes(original)

    def test_registry_bridge_covers_eight_modules_and_all_registry_caps(self):
        r = subprocess.run([sys.executable, str(SCRIPT), "registry", "--apply",
                            "--approved-by", "test"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = M.check()
        self.assertTrue(report["ok"], report["errors"])
        rb = report["registry_bridge"]
        self.assertTrue(rb["exit_met"])
        self.assertEqual(rb["modules"], 8)
        self.assertEqual(rb["caps"], 23)
        bridge = json.loads((ROOT / M.REGISTRY_BRIDGE).read_text(encoding="utf-8"))
        self.assertTrue(bridge["read_only"])
        self.assertTrue({m["id"] for m in bridge["modules"]} >= {"M1", "M8"})

    def test_registry_bridge_drift_is_detected(self):
        p = ROOT / M.REGISTRY_BRIDGE
        original = p.read_bytes()
        try:
            bridge = json.loads(original.decode("utf-8"))
            bridge["caps"] = bridge["caps"][:-1]
            p.write_text(json.dumps(bridge, ensure_ascii=False, indent=2), encoding="utf-8")
            r = M.check()
            self.assertFalse(r["ok"])
            self.assertTrue(any("registry_bridge" in e for e in r["errors"]))
        finally:
            p.write_bytes(original)

    def test_scene_is_read_only_and_aligned_with_model(self):
        r = subprocess.run([sys.executable, str(SCRIPT), "scene", "--apply",
                            "--approved-by", "test"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = M.check()
        self.assertTrue(report["ok"], report["errors"])
        self.assertTrue(report["scene"]["exit_met"])
        p = ROOT / M.SCENE_MANIFEST
        manifest = json.loads(p.read_text(encoding="utf-8"))
        self.assertTrue(manifest["read_only"])
        self.assertEqual(manifest["model_digest"], report["model_digest"])
        ids = {n["id"] for n in manifest["nodes"]}
        for nid in ("GOAL-LEDGER-SYSTEM-TWIN-01", "CAP-VIEW-GEN", "MOD-VIEW",
                    "TI-03", "EV-VIEW"):
            self.assertIn(nid, ids)
        self.assertEqual(manifest["unknowns"]["pressure"], "not_run")

    def test_hand_edited_scene_manifest_is_detected(self):
        p = ROOT / M.SCENE_MANIFEST
        original = p.read_bytes()
        try:
            p.write_bytes(original + b"\n// hand edit\n")
            r = M.check()
            self.assertFalse(r["ok"])
            self.assertTrue(any("scene 漂移" in e for e in r["errors"]))
        finally:
            p.write_bytes(original)

    def test_capacity_declarations_are_computed_with_provenance(self):
        decl = json.loads((ROOT / M.CAPACITY_DECLARATIONS).read_text(encoding="utf-8"))
        design = M.load(M.DESIGN)
        loop = json.loads((ROOT / M.BUILD_LOOP).read_text(encoding="utf-8"))
        want = M.compute_capacity_declarations(design, loop, decl["model_digest"])
        self.assertEqual(decl, want)
        self.assertTrue(decl["human_owned"])
        self.assertEqual(decl["state"], "draft")
        self.assertIn("非人填值", decl["note"])
        for mid, item in decl["items"].items():
            self.assertTrue((ROOT / item["source_ref"].split("#")[0]).is_file(), mid)
            self.assertNotEqual(item["unit"], "unknown")
            for key in ("capacity", "load"):
                prov = item["provenance"][key]
                self.assertTrue((ROOT / prov["source_ref"].split("#")[0]).is_file(), mid)
                self.assertTrue(prov["algorithm"])
                self.assertTrue(prov["computed_by"])
                self.assertEqual(prov["unit"], item["unit"])
            # 值必須等於實算，不是手填常數
            group = next(g for g in design["module_groups"] if g["id"] == mid)
            self.assertEqual(item["capacity"], len(M._module_owned_nodes(group)))
            accepted = {i["node"] for i in loop["items"] + loop["test_intents"]
                        if i.get("state") == "accepted"}
            self.assertEqual(item["load"],
                             sum(1 for n in M._module_owned_nodes(group) if n in accepted))

    def test_capacity_provenance_is_projected_into_profile_and_simulation(self):
        profile = json.loads((ROOT / M.CAPACITY_PROFILE).read_text(encoding="utf-8"))
        sim = json.loads((ROOT / M.CAPACITY_SIMULATION).read_text(encoding="utf-8"))
        for row in profile["items"]:
            self.assertIsNotNone(row["provenance"], row["module"])
        for row in sim["items"]:
            self.assertIsNotNone(row["provenance"], row["module"])
        self.assertEqual(sim["pressure_result"], "computed")
        self.assertEqual(sim["unknowns"], [])
        self.assertNotEqual(sim["first_to_saturate"], "unknown")

    def test_simulate_command_reports_computed_pressure(self):
        r = subprocess.run([sys.executable, str(SCRIPT), "simulate", "--json"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        sim = json.loads(r.stdout)
        self.assertEqual(sim["pressure_result"], "computed")
        self.assertEqual(sim["unknowns"], [])
        self.assertIn(sim["first_to_saturate"],
                      {i["module"] for i in sim["items"]})

    def test_capacity_unknown_modules_gap_is_gone_but_status_stays_gaps_found(self):
        d = M.diagnose()
        self.assertEqual(d["status"], "gaps_found")
        self.assertEqual(d["gaps"]["capacity_unknown_modules"], [])
        self.assertTrue(d["gaps"]["terminal_modules"])

    def test_phase_goals_are_projected_from_charter_not_hardcoded(self):
        overlay = M.build_execution_overlays(M.check()["model_digest"])
        charter = M.load(M.CHARTER)
        criteria = {c["id"]: c for c in charter["success_criteria"]}
        by_node = {i["node_id"]: i for i in overlay["items"]}
        self.assertTrue(any(i["phase_goals"] for i in overlay["items"]))
        for nid, item in by_node.items():
            for goal in item["phase_goals"]:
                cid = goal["source_ref"].rsplit(".", 1)[-1]
                self.assertIn(cid, criteria)
                self.assertEqual(goal["metric"], criteria[cid]["metric"])
                self.assertEqual(goal["target"], criteria[cid]["target"])
        self.assertEqual({g["id"] for g in by_node[charter["id"]]["phase_goals"]},
                         set(criteria))
        for cid in criteria:
            self.assertEqual([g["id"] for g in by_node[cid]["phase_goals"]], [cid])
        # source_ref 指向 approval／scope 的節點沒有對應判準，必須誠實留空
        self.assertEqual(by_node["RUL-HUMAN-REVIEW"]["phase_goals"], [])
        self.assertEqual(by_node["RUL-NO-PRESSURE"]["phase_goals"], [])
        self.assertEqual(by_node["CAP-VIEW-GEN"]["phase_goals"][0]["source_ref"],
                         M.CHARTER.as_posix() + "#success_criteria.C3")

    def test_issue_refs_stay_empty_without_ledger_match(self):
        overlay = M.build_execution_overlays(M.check()["model_digest"])
        inputs = json.loads((ROOT / M.EXECUTION_INPUTS).read_text(encoding="utf-8"))
        ledger = json.loads((ROOT / "governance/DECISION_LEDGER.json").read_text(encoding="utf-8"))
        node_ids = {i["node_id"] for i in overlay["items"]}
        scopes = {w.get("scope") for w in ledger["work_items"]}
        self.assertFalse(node_ids & scopes)  # 零命中是事實，不得造假 id
        self.assertEqual(inputs["issue_bindings"]["bindings"], [])
        for item in overlay["items"]:
            self.assertEqual(item["issue_refs"], [])
            self.assertEqual(item["work_item_refs"], [])
            self.assertNotIn("TASK-GOAL", item["issue_refs"])
        self.assertEqual(overlay["items"][0]["source_refs"]["phase_goals"],
                         M.EXECUTION_INPUTS.as_posix() + "#phase_goals")

    def test_execution_digest_tracks_execution_inputs(self):
        md = M.check()["model_digest"]
        before = M.build_execution_overlays(md)["execution_digest"]
        p = ROOT / M.EXECUTION_INPUTS
        original = p.read_text(encoding="utf-8")
        try:
            obj = json.loads(original)
            obj["issue_bindings"]["note"] += "（測試用變更）"
            p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
            after = M.build_execution_overlays(md)["execution_digest"]
            self.assertNotEqual(before, after)
        finally:
            p.write_text(original, encoding="utf-8")

    def test_overlay_keeps_human_ownership_and_null_owner_approval(self):
        overlay = json.loads((ROOT / M.EXECUTION_OVERLAYS).read_text(encoding="utf-8"))
        self.assertTrue(overlay["human_owned"])
        self.assertEqual(overlay["state"], "draft")
        for item in overlay["items"]:
            self.assertIsNone(item["owner_approval"])

    def test_model_digest_covers_both_models(self):
        baseline = M.check()["model_digest"]
        d = M.load(M.DESIGN)
        d["capabilities"][0]["name"] += "（變體）"
        original = (ROOT / M.DESIGN).read_text(encoding="utf-8")
        try:
            (ROOT / M.DESIGN).write_text(json.dumps(d, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
            r = M.check()
            self.assertNotEqual(r["model_digest"], baseline)
            self.assertTrue(any("視圖漂移" in e for e in r["errors"]))
        finally:
            (ROOT / M.DESIGN).write_text(original, encoding="utf-8")


if __name__ == "__main__":
    __import__("unittest").main()
