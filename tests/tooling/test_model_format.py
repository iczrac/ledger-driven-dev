"""新圖紙格式（governance/model/）、狀態層、「已規劃」落點與舊格式轉換的契約測試。

資料一律虛構、最小；每個用例用自己的暫存專案。
"""
MODULE_ID = "tooling"

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

from _base import ROOT
from system_model import digest

SCRIPT = ROOT / "scripts" / "model_core.py"
CHARTER = "governance/model/charter.json"
BLUEPRINT = "governance/model/blueprint.json"
STATE = "governance/model/state.json"
OLD_CHARTER = "governance/system-model/goal_charter.json"
OLD_DESIGN = "governance/system-model/blueprint_design.json"
LANDING = "tests/test_order.py"
PLANNED = "tests/test_price.py"
CODE = "DEMO.ORDER.PLACE.01"


def _charter() -> dict:
    return {
        "schema": "model-charter/1", "id": "GOAL-DEMO", "title": "示範",
        "problem": "要一個能下單的小工具",
        "scope": {"in": ["下單"], "out": ["退款"]},
        "success_criteria": [{"id": "C1", "metric": "order.ok", "target": "能下單",
                              "baseline": "無", "how_to_measure": "跑測試"}],
        "principles": [{"id": "P1", "text": "金額不得為負"}],
        "assumptions": ["單人使用"], "abandon_condition": ["沒人用就停"], "versions": [],
    }


def _blueprint() -> dict:
    """一個模組、兩個能力；含資料欄位、介面參數、門檻值、寫入範圍。"""
    return {
        "schema": "model-blueprint/1", "id": "BP-DEMO", "version": 1,
        "charter_ref": {"id": "GOAL-DEMO", "digest": digest(_charter())},
        "capabilities": [
            {"id": "CAP-ORDER", "code": CODE, "name": "下單", "change": "extend",
             "source_ref": f"{CHARTER}#success_criteria.C1", "impl": ["src/order.py"],
             "tests": [LANDING], "test_records": [], "serves": []},
            {"id": "CAP-PRICE", "code": "DEMO.ORDER.PRICE.01", "name": "算價", "change": "new",
             "source_ref": "unsourced"},
        ],
        "modules": [{
            "id": "MOD-ORDER", "name": "訂單", "realizes": ["CAP-ORDER", "CAP-PRICE"],
            "depends_on": [], "files": [{"path": "src/order.py", "change": "extend"}],
            "write_scope": ["src/", LANDING],
            "ports": [{"id": "P-IN", "direction": "in", "type": "order-request/1",
                       "requires": "CAP-ORDER", "external": True}]}],
        "data": [{"id": "DATA-ORDER", "name": "訂單", "storage": "orders.jsonl",
                  "fields": [{"name": "status", "type": "str", "required": True,
                              "note": "欄位名叫 status 是資料，不是圖紙狀態"}]}],
        "interfaces": [{"id": "IF-ORDER", "kind": "cli", "signature": "order add <item>",
                        "params": [{"name": "item", "type": "str", "required": True}],
                        "outputs": {"status": "ok"},
                        "exit_codes": [{"code": 0, "meaning": "成功"}],
                        "owner_module": "MOD-ORDER"}],
        "rules": [
            {"id": "RUL-ORDER", "title": "下單要有品項", "for": ["CAP-ORDER"],
             "checked_by": [{"ref": f"test:{LANDING}"}]},
            {"id": "RUL-PRICE", "title": "價格不得為負", "for": ["CAP-PRICE"],
             "thresholds": [{"name": "min_price", "value": 0}],
             "checked_by": [{"ref": f"test:{PLANNED}", "planned": True}]},
        ],
        "test_intents": [{"id": "TI-1", "for": "CAP-ORDER", "what": "下單成功"}],
        "dependencies": [{"name": "stdlib", "version": "3.10"}],
    }


def _progress_warnings(warnings: list[str]) -> list[str]:
    """去掉簽字前的「planned 指向早已存在的檔」警告（那條由 test_model_sign 覆蓋）。"""
    return [w for w in warnings if "早已存在" not in w]


class _Project(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="ldd-model-")
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        self.write(LANDING, "def test_order():\n    pass\n")
        self.write("src/order.py", "X = 1\n")

    def write(self, rel: str, text: str) -> None:
        path = self.project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def put(self, rel: str, doc: object) -> None:
        self.write(rel, json.dumps(doc, ensure_ascii=False))

    def read(self, rel: str) -> dict:
        return json.loads((self.project / rel).read_text(encoding="utf-8"))

    def core(self, command: str, *args: str) -> tuple[int, str]:
        res = subprocess.run(
            [sys.executable, str(SCRIPT), command, "--root", str(self.project), *args],
            capture_output=True, text=True, cwd=self.project)
        self.assertNotIn("Traceback", res.stdout + res.stderr)
        return res.returncode, res.stdout + res.stderr

    def check(self, charter: dict | None = None, blueprint: dict | None = None,
              *args: str) -> tuple[int, dict, str]:
        charter = charter or _charter()
        blueprint = blueprint or _blueprint()
        if isinstance(blueprint.get("charter_ref"), dict):
            blueprint["charter_ref"]["digest"] = digest(charter)
        self.put(CHARTER, charter)
        self.put(BLUEPRINT, blueprint)
        return self.report(*args)

    def report(self, *args: str) -> tuple[int, dict, str]:
        rc, out = self.core("check", "--json", *args)
        try:
            return rc, json.loads(out), out
        except json.JSONDecodeError:
            return rc, {}, out

    def assert_error(self, result: tuple[int, dict, str], *parts: str) -> None:
        rc, report, out = result
        self.assertEqual(rc, 1, out)
        self.assertTrue(any(all(p in e for p in parts) for e in report.get("errors", [])),
                        f"找不到含 {parts} 的錯誤：\n{out}")


class CharterAndShapeTest(_Project):

    def test_the_minimal_new_model_passes(self):
        rc, report, out = self.check()
        self.assertEqual(rc, 0, out)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["format"], "model/1")
        self.assertFalse((self.project / STATE).exists(), "check 不得寫檔")

    def test_charter_without_criteria_or_non_goals_fails_s1_and_names_the_field(self):
        for field, mutate in (
                ("success_criteria", lambda c: c.pop("success_criteria")),
                ("success_criteria", lambda c: c.__setitem__("success_criteria", [])),
                ("success_criteria[0].how_to_measure",
                 lambda c: c["success_criteria"][0].pop("how_to_measure")),
                ("scope.out", lambda c: c["scope"].pop("out")),
                ("scope.out", lambda c: c["scope"].__setitem__("out", []))):
            with self.subTest(field=field):
                charter = _charter()
                mutate(charter)
                self.put(CHARTER, charter)
                self.assert_error(self.report("--stage", "charter"),
                                  CHARTER, f"欄位 {field}：", "期望", "實際")
        self.put(CHARTER, _charter())
        rc, _, out = self.report("--stage", "charter")
        self.assertEqual(rc, 0, out)

    def test_handwritten_state_or_status_is_an_error_anywhere(self):
        for which, path in (("charter", ()), ("blueprint", ()), ("blueprint", ("capabilities", 0)),
                            ("blueprint", ("modules", 0)), ("blueprint", ("modules", 0, "ports", 0)),
                            ("blueprint", ("rules", 0)), ("blueprint", ("test_intents", 0)),
                            ("blueprint", ("data", 0))):
            for key in ("state", "status"):
                with self.subTest(which=which, path=path, key=key):
                    docs = {"charter": _charter(), "blueprint": _blueprint()}
                    node = docs[which]
                    for step in path:
                        node = node[step]
                    node[key] = "designed"
                    self.assert_error(self.check(docs["charter"], docs["blueprint"]),
                                      key, "狀態層", "state.json")

    def test_type_and_unknown_field_errors_name_file_field_expected_actual(self):
        blueprint = _blueprint()
        blueprint["rules"][1]["checked_by"][0]["planned"] = "yes"
        blueprint["rules"][1]["treshold"] = 1
        result = self.check(blueprint=blueprint)
        self.assert_error(result, BLUEPRINT, "rules[1].checked_by[0].planned", "布林", "字串")
        self.assert_error(result, BLUEPRINT, "rules[1].treshold", "不認得")

    def test_broken_references_are_errors(self):
        rows = (
            (lambda b: b["rules"][0].__setitem__("for", ["CAP-GONE"]), "CAP-GONE"),
            (lambda b: b["modules"][0].__setitem__("depends_on", ["MOD-GONE"]), "MOD-GONE"),
            (lambda b: b["interfaces"][0].__setitem__("owner_module", "MOD-GONE"), "MOD-GONE"),
            (lambda b: b["capabilities"][0].__setitem__("source_ref", f"{CHARTER}#nope"), "nope"),
            (lambda b: b["capabilities"][1].__setitem__("code", CODE), CODE),
            (lambda b: b["modules"][0]["write_scope"].append("../x"), "../x"),
        )
        for mutate, word in rows:
            with self.subTest(word=word):
                blueprint = _blueprint()
                mutate(blueprint)
                self.assert_error(self.check(blueprint=blueprint), word)

    def test_editing_the_charter_breaks_the_binding(self):
        self.assertEqual(self.check()[0], 0)
        charter = _charter()
        charter["title"] = "改過"
        self.put(CHARTER, charter)
        self.assert_error(self.report(), "charter_ref.digest", digest(charter))

    def test_missing_blueprint_is_said_plainly(self):
        self.put(CHARTER, _charter())
        rc, out = self.core("check")
        self.assertEqual(rc, 1, out)
        self.assertIn(BLUEPRINT, out)


class LandingTest(_Project):

    def test_a_rule_without_landing_fails(self):
        for value in ([], None):
            with self.subTest(value=value):
                blueprint = _blueprint()
                if value is None:
                    del blueprint["rules"][0]["checked_by"]
                else:
                    blueprint["rules"][0]["checked_by"] = value
                self.assert_error(self.check(blueprint=blueprint), "checked_by")

    def test_planned_and_missing_passes_and_is_listed(self):
        rc, report, out = self.check()
        self.assertEqual(rc, 0, out)
        self.assertEqual(report["planned_missing"],
                         [{"rule": "RUL-PRICE", "ref": f"test:{PLANNED}"}])
        rc, out = self.core("check")
        self.assertEqual(rc, 0, out)
        self.assertIn(f"test:{PLANNED}", out)

    def test_unplanned_and_missing_fails(self):
        blueprint = _blueprint()
        blueprint["rules"][1]["checked_by"][0]["planned"] = False
        self.assert_error(self.check(blueprint=blueprint), "RUL-PRICE", PLANNED)

    def test_planned_becomes_present_when_the_file_appears(self):
        self.write(PLANNED, "def test_price():\n    pass\n")
        rc, report, out = self.check()
        self.assertEqual(rc, 0, out)
        self.assertEqual(report["planned_missing"], [])
        rc, out = self.core("state")
        self.assertEqual(rc, 0, out)
        self.assertIn({"rule": "RUL-PRICE", "ref": f"test:{PLANNED}", "planned": True,
                       "present": True}, json.loads(out)["checks"])

    def test_planned_does_not_excuse_a_wrong_or_impossible_landing(self):
        for ref in ("test:Tests/test_new.py", "test:tests", "lint:tests/x.py", "test:../x.py",
                    "test:src/order.py/test_x.py"):
            with self.subTest(ref=ref):
                blueprint = _blueprint()
                blueprint["rules"][1]["checked_by"][0]["ref"] = ref
                self.assert_error(self.check(blueprint=blueprint), "RUL-PRICE", ref)


class StateTest(_Project):

    def ledger(self, level: str, tier: str) -> None:
        self.put("governance/DECISION_LEDGER.json", {"capability_model": {"projects": [
            {"modules": [{"caps": [{"code": CODE, "level_code": level,
                                    "evidence_tier": tier}]}]}]}})

    def state(self) -> dict:
        rc, out = self.core("state", "--write")
        self.assertEqual(rc, 0, out)
        return self.read(STATE)

    def caps(self) -> dict:
        return {c["id"]: c for c in self.state()["capabilities"]}

    def test_level_comes_from_the_capability_model_by_code_or_is_unknown(self):
        self.assertEqual(self.check()[0], 0)
        caps = self.caps()
        self.assertEqual((caps["CAP-ORDER"]["level"], caps["CAP-ORDER"]["evidence_tier"]),
                         ("未知", "未知"))
        self.ledger("L3", "verified")
        caps = self.caps()
        self.assertEqual((caps["CAP-ORDER"]["level"], caps["CAP-ORDER"]["evidence_tier"]),
                         ("L3", "verified"))
        self.assertEqual(caps["CAP-PRICE"]["level"], "未知")

    def test_progress_is_computed_and_independent_of_level(self):
        blueprint = _blueprint()
        blueprint["rules"][0]["checked_by"].append({"ref": "test:tests/test_b.py",
                                                    "planned": True})
        blueprint["rules"][0]["checked_by"].append({"ref": "test:tests/test_c.py",
                                                    "planned": True})
        self.assertEqual(self.check(blueprint=blueprint)[0], 0)
        self.ledger("L3", "declared")
        caps = self.caps()
        self.assertEqual((caps["CAP-ORDER"]["level"], caps["CAP-ORDER"]["progress"]),
                         ("L3", "已規劃"))
        self.write("tests/test_b.py", "B = 1\n")
        self.assertEqual(self.caps()["CAP-ORDER"]["progress"], "施工中")
        self.write("tests/test_c.py", "C = 1\n")
        self.assertEqual(self.caps()["CAP-ORDER"]["progress"], "已有證據")

    def test_extend_without_anything_planned_never_claims_evidence(self):
        rc, report, out = self.check()
        self.assertEqual(rc, 0, out)
        self.assertTrue(any("CAP-ORDER" in w for w in report["warnings"]), out)
        self.assertEqual(self.caps()["CAP-ORDER"]["progress"], "已規劃")

    def test_state_changes_do_not_change_digests(self):
        rc, before, out = self.check()
        self.assertEqual(rc, 0, out)
        first = self.state()
        self.write(PLANNED, "P = 1\n")
        self.ledger("L2", "declared")
        second = self.state()
        self.assertNotEqual(first, second)
        rc, after, out = self.report()
        self.assertEqual(rc, 0, out)
        for key in ("charter_digest", "blueprint_digest", "model_digest"):
            self.assertEqual(before[key], after[key], key)
        for key in ("charter_digest", "blueprint_digest"):
            self.assertEqual((first[key], second[key]), (before[key], before[key]))

    def test_hand_edited_state_is_drift(self):
        self.assertEqual(self.check()[0], 0)
        state = self.state()
        self.assertEqual(self.report()[0], 0)
        state["capabilities"][1]["progress"] = "已有證據"
        self.put(STATE, state)
        self.assert_error(self.report(), STATE, "不一致")
        self.write(STATE, "{")
        self.assert_error(self.report(), STATE)
        self.state()
        self.assertEqual(self.report()[0], 0)

    def test_state_is_not_written_for_a_failing_model(self):
        blueprint = _blueprint()
        del blueprint["rules"][0]["checked_by"]
        self.check(blueprint=blueprint)
        rc, out = self.core("state", "--write")
        self.assertEqual(rc, 1, out)
        self.assertFalse((self.project / STATE).exists())


class LeftoversTest(_Project):
    """工作單 1 留下的問題；舊格式與新格式都要擋。"""

    def old(self, mutate=None) -> tuple[int, dict, str]:
        source = f"{OLD_CHARTER}#success_criteria.C1"

        def node(**extra):
            return {"state": "designed", "metric": "unknown", "source_ref": source, **extra}

        charter = {
            "schema": "goal-charter/1", "id": "GOAL-DEMO", "title": "示範", "state": "signed",
            "problem": "p", "scope": {"in": ["a"], "out": ["b"]}, "assumptions": ["x"],
            "success_criteria": [{"id": "C1", "metric": "m", "target": "t",
                                  "how_to_measure": "h"}],
            "abandon_condition": "停", "approval": {"approved_by": "owner"}}
        design = {
            "schema": "blueprint-design/1", "id": "BP", "state": "draft",
            "provenance": "ai-inferred",
            "goal_ref": {"id": "GOAL-DEMO", "digest": digest(charter)},
            "capabilities": [node(id="CAP-A", name="a")],
            "module_groups": [node(id="MOD-A", name="a", realizes=["CAP-A"], ports=[])],
            "rules": [node(id="RUL-A", title="a", checked_by=[f"test:{LANDING}"])],
            "test_intents": [node(id="TI-A", **{"for": "CAP-A"})]}
        if mutate:
            mutate(design, node)
        shutil.rmtree(self.project / "governance" / "model", ignore_errors=True)
        self.put(OLD_CHARTER, charter)
        self.put(OLD_DESIGN, design)
        return self.report()

    def test_an_empty_blueprint_fails(self):
        for old, new in (("capabilities", "capabilities"), ("module_groups", "modules"),
                         ("rules", "rules")):
            with self.subTest(field=old):
                self.assert_error(self.old(lambda d, n: d.__setitem__(old, [])), old)
                blueprint = _blueprint()
                blueprint[new] = []
                self.assert_error(self.check(blueprint=blueprint), new)

    def test_duplicate_rule_test_intent_and_port_ids_fail(self):
        def twice_port(design, node):
            design["module_groups"][0]["ports"] = [
                node(id="P-1", direction="out", type="x/1", provides="CAP-A"),
                node(id="P-1", direction="in", type="x/1", requires="CAP-A")]

        for name, mutate in (
                ("RUL-A", lambda d, n: d["rules"].append(copy.deepcopy(d["rules"][0]))),
                ("TI-A", lambda d, n: d["test_intents"].append(
                    copy.deepcopy(d["test_intents"][0]))),
                ("P-1", twice_port)):
            with self.subTest(name=name):
                self.assert_error(self.old(mutate), "重複", name)
        for key, index in (("rules", 0), ("test_intents", 0)):
            blueprint = _blueprint()
            blueprint[key].append(copy.deepcopy(blueprint[key][index]))
            self.assert_error(self.check(blueprint=blueprint), "重複", blueprint[key][-1]["id"])
        blueprint = _blueprint()
        blueprint["modules"][0]["ports"].append(copy.deepcopy(blueprint["modules"][0]["ports"][0]))
        self.assert_error(self.check(blueprint=blueprint), "重複", "P-IN")

    def test_an_external_port_of_a_single_module_project_is_not_orphan(self):
        def external(design, node):
            design["module_groups"][0]["ports"] = [
                node(id="P-1", direction="in", type="x/1", requires="CAP-A", external=True)]

        rc, report, out = self.old(external)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.check()[0], 0)
        blueprint = _blueprint()
        blueprint["modules"][0]["ports"][0]["external"] = False
        self.assert_error(self.check(blueprint=blueprint), "孤端口", "P-IN")
        blueprint = _blueprint()
        blueprint["modules"][0]["ports"][0]["requires"] = "CAP-GONE"
        self.assert_error(self.check(blueprint=blueprint), "P-IN", "CAP-GONE")

    def test_unicode_normalization_of_a_landing_must_match(self):
        name = "test_caf\u00e9.py"
        nfc, nfd = unicodedata.normalize("NFC", name), unicodedata.normalize("NFD", name)
        self.write(f"tests/{nfc}", "X = 1\n")
        blueprint = _blueprint()
        blueprint["rules"][0]["checked_by"] = [{"ref": f"test:tests/{nfd}"}]
        self.assert_error(self.check(blueprint=blueprint), "正規化", f"tests/{nfc}")
        blueprint = _blueprint()
        blueprint["rules"][0]["checked_by"] = [{"ref": f"test:tests/{nfc}"}]
        rc, _, out = self.check(blueprint=blueprint)
        self.assertEqual(rc, 0, out)

    def test_every_wrong_segment_is_corrected_at_once(self):
        blueprint = _blueprint()
        self.write("Lib/Deep/Test_Thing.py", "X = 1\n")
        blueprint["rules"][0]["checked_by"] = [{"ref": "test:lib/deep/test_thing.py"}]
        self.assert_error(self.check(blueprint=blueprint), "大小寫",
                          "正確寫法是 Lib/Deep/Test_Thing.py")


class ProgressRulesTest(_Project):
    """進度定義五條：沒做完的能力絕對不能算「已有證據」。"""

    def one_cap(self, change="keep", files=({"path": "src/order.py"},), checked_by=None,
                rule_for=("CAP-X",), **cap) -> dict:
        blueprint = _blueprint()
        for key in ("data", "interfaces", "test_intents", "dependencies"):
            del blueprint[key]
        entry = {"id": "CAP-X", "name": "x", "source_ref": "unsourced", **cap}
        if change:
            entry["change"] = change
        rule = {"id": "RUL-X", "title": "x",
                "checked_by": checked_by or [{"ref": f"test:{LANDING}"}]}
        if rule_for is not None:
            rule["for"] = list(rule_for)
        blueprint.update(capabilities=[entry], rules=[rule], modules=[
            {"id": "MOD-X", "name": "x", "realizes": ["CAP-X"], "files": list(files)}])
        return blueprint

    def progress(self, blueprint: dict) -> tuple[str, list[str]]:
        rc, report, out = self.check(blueprint=blueprint)
        self.assertEqual(rc, 0, out)
        rc, out = self.core("state")
        self.assertEqual(rc, 0, out)
        return (json.loads(out)["capabilities"][0]["progress"],
                _progress_warnings(report["warnings"]))

    def assert_unprovable(self, blueprint: dict, *words: str) -> None:
        progress, warnings = self.progress(blueprint)
        self.assertEqual(progress, "已規劃")
        self.assertTrue(any(all(w in line for w in ("CAP-X", "planned", *words))
                            for line in warnings), warnings)

    def test_rule1_planned_landing_needs_for(self):
        for rule_for in (None, ()):
            with self.subTest(rule_for=rule_for):
                blueprint = self.one_cap(rule_for=rule_for, checked_by=[
                    {"ref": "test:tests/t.py", "planned": True}])
                self.assert_error(self.check(blueprint=blueprint), "RUL-X", "for", "planned")
                rc, out = self.core("state")
                self.assertEqual(rc, 1, out)
                self.assertNotIn("已有證據", out)

    def test_rule2_new_with_only_old_files_is_not_proven(self):
        self.assert_unprovable(self.one_cap(change="new"), "new")

    def test_rule2_extend_file_without_capability_change_is_not_proven(self):
        self.assert_unprovable(self.one_cap(
            change=None, files=[{"path": "src/order.py", "change": "extend"}]), "src/order.py")

    def test_rule2_extend_capability_without_todo_is_not_proven(self):
        self.assert_unprovable(self.one_cap(change="extend"), "extend")

    def test_rule3_nothing_of_the_todo_appeared(self):
        blueprint = self.one_cap(change="extend", checked_by=[
            {"ref": "test:tests/test_new.py", "planned": True}])
        self.assertEqual(self.progress(blueprint), ("已規劃", []))

    def test_rule4_everything_is_there(self):
        self.assertEqual(self.progress(self.one_cap()), ("已有證據", []))
        blueprint = self.one_cap(change="extend", checked_by=[
            {"ref": f"test:{LANDING}", "planned": True}])
        self.assertEqual(self.progress(blueprint), ("已有證據", []))

    def test_rule5_partly_there_or_no_items(self):
        blueprint = self.one_cap(files=[{"path": "src/order.py"}, {"path": "src/gone.py"}])
        self.assertEqual(self.progress(blueprint)[0], "施工中")
        blueprint = self.one_cap(files=[], rule_for=())
        self.assertEqual(self.progress(blueprint)[0], "已規劃")

    def test_todo_done_but_an_old_file_missing_is_not_proven(self):
        blueprint = self.one_cap(change="extend", files=[{"path": "src/gone.py"}], checked_by=[
            {"ref": f"test:{LANDING}", "planned": True}])
        self.assertEqual(self.progress(blueprint)[0], "施工中")


class ExtendNeedsOwnPlannedTest(_Project):
    """有 extend 的能力，沒有屬於自己的 planned 落點就不能算「已有證據」。"""

    NEW, OLD = "src/n.py", "src/old.py"

    def states(self, caps, modules, rules=None, exist=(NEW, OLD)) -> tuple[dict, list[str]]:
        """caps: [(id, change)]；modules: [(realizes, [(path, change)])]。"""
        blueprint = _blueprint()
        for key in ("data", "interfaces", "test_intents", "dependencies"):
            del blueprint[key]
        blueprint["capabilities"] = [
            {"id": i, "name": i, "source_ref": "unsourced", **({"change": c} if c else {})}
            for i, c in caps]
        blueprint["modules"] = [
            {"id": f"MOD-{n}", "name": "m", "realizes": realizes,
             "files": [{"path": p, **({"change": c} if c else {})} for p, c in files]}
            for n, (realizes, files) in enumerate(modules)]
        blueprint["rules"] = rules or [
            {"id": "RUL-ALL", "title": "t", "for": [i for i, _ in caps],
             "checked_by": [{"ref": f"test:{LANDING}"}]}]
        for rel in exist:
            self.write(rel, "X = 1\n")
        rc, report, out = self.check(blueprint=blueprint)
        self.assertEqual(rc, 0, out)
        rc, out = self.core("state")
        self.assertEqual(rc, 0, out)
        return ({c["id"]: c["progress"] for c in json.loads(out)["capabilities"]},
                _progress_warnings(report["warnings"]))

    def assert_warned(self, warnings: list[str], *words: str) -> None:
        self.assertTrue(any(all(w in line for w in words) for line in warnings), warnings)

    def planned(self, rule: str, cap: str, ref: str = f"test:{LANDING}") -> dict:
        return {"id": rule, "title": "t", "for": [cap],
                "checked_by": [{"ref": ref, "planned": True}]}

    def test_n1_untouched_extend_file_is_not_covered_by_a_new_file(self):
        for change, modules in (
                ("extend", [(["A"], [(self.NEW, "new"), (self.OLD, "extend")])]),
                (None, [(["A"], [(self.NEW, "new")]), (["A"], [(self.OLD, "extend")])])):
            with self.subTest(change=change):
                progress, warnings = self.states([("A", change)], modules)
                self.assertNotEqual(progress["A"], "已有證據")
                self.assert_warned(warnings, "A", "extend", "planned", "for")

    def test_n2_shared_module_does_not_lend_another_capabilitys_new_file(self):
        progress, warnings = self.states(
            [("A", "new"), ("B", "extend")], [(["A", "B"], [(self.NEW, "new"), (self.OLD, None)])])
        self.assertEqual(progress["A"], "已有證據")
        self.assertNotEqual(progress["B"], "已有證據")
        self.assert_warned(warnings, "B", "planned", "for")

    def test_borrowed_new_file_is_not_even_progress(self):
        progress, _ = self.states(
            [("A", "new"), ("B", "extend")], [(["A", "B"], [(self.NEW, "new")])],
            rules=[self.planned("RUL-B", "B", "test:tests/test_later.py")])
        self.assertEqual(progress["B"], "已規劃")

    def test_new_capability_that_also_extends_a_file_is_capped(self):
        progress, warnings = self.states(
            [("A", "new")], [(["A"], [(self.NEW, "new"), (self.OLD, "extend")])])
        self.assertEqual(progress["A"], "施工中")
        self.assert_warned(warnings, "能力 A 有擴充", self.OLD, "planned", "for 寫 A")

    def test_own_planned_landing_that_exists_allows_proven(self):
        for change in ("extend", "new"):
            with self.subTest(change=change):
                progress, warnings = self.states(
                    [("A", change)], [(["A"], [(self.NEW, "new"), (self.OLD, "extend")])],
                    rules=[self.planned("RUL-A", "A")])
                self.assertEqual((progress["A"], warnings), ("已有證據", []))

    def test_planned_landing_of_another_capability_does_not_count(self):
        for change in ("extend", "new"):
            with self.subTest(change=change):
                progress, warnings = self.states(
                    [("A", change), ("Y", None)],
                    [(["A"], [(self.NEW, "new"), (self.OLD, "extend")])],
                    rules=[self.planned("RUL-Y", "Y"),
                           {"id": "RUL-A", "title": "t", "for": ["A"],
                            "checked_by": [{"ref": f"test:{LANDING}"}]}])
                self.assertNotEqual(progress["A"], "已有證據")
                self.assert_warned(warnings, "A", "planned")

    def test_keep_capability_with_every_old_file_gone_is_warned(self):
        progress, warnings = self.states(
            [("A", "keep")], [(["A"], [("src/gone.py", None)])],
            rules=[{"id": "RUL-X", "title": "t",
                    "checked_by": [{"ref": f"test:{LANDING}"}]}])
        self.assertEqual(progress["A"], "施工中")
        self.assert_warned(warnings, "A", "被刪", "new")


class StrictFilesTest(_Project):

    def stored(self) -> dict:
        (self.project / STATE).unlink(missing_ok=True)
        self.assertEqual(self.check()[0], 0)
        rc, out = self.core("state", "--write")
        self.assertEqual(rc, 0, out)
        return self.read(STATE)

    def test_every_part_of_state_json_takes_part_in_drift(self):
        for name, mutate in (
                ("checks", lambda s: s["checks"][0].__setitem__("present", False)),
                ("digest", lambda s: s.__setitem__("blueprint_digest", "sha256:0")),
                ("extra top", lambda s: s.__setitem__("signed", True)),
                ("extra inner", lambda s: s["capabilities"][0].__setitem__("note", "x"))):
            with self.subTest(name=name):
                state = self.stored()
                mutate(state)
                self.put(STATE, state)
                self.assert_error(self.report(), STATE, "不一致")

    def test_state_json_alone_still_means_the_new_format(self):
        self.put(STATE, {})
        rc, out = self.core("check")
        self.assertEqual(rc, 1, out)
        self.assertIn(CHARTER, out)
        self.assertNotIn("system-model", out)

    def test_duplicate_keys_in_handwritten_files_are_rejected(self):
        for rel, key in ((CHARTER, "title"), (BLUEPRINT, "rules")):
            with self.subTest(rel=rel):
                self.assertEqual(self.check()[0], 0)
                text = (self.project / rel).read_text(encoding="utf-8")
                self.write(rel, text.replace(f'"{key}": ', f'"{key}": null, "{key}": ', 1))
                rc, out = self.core("check")
                self.assertEqual(rc, 1, out)
                for part in (rel, "重複", key):
                    self.assertIn(part, out)

    def test_a_duplicate_key_in_state_json_is_drift(self):
        self.stored()
        text = (self.project / STATE).read_text(encoding="utf-8")
        self.write(STATE, text.replace('"progress": ', '"progress": "已有證據", "progress": ', 1))
        self.assert_error(self.report(), STATE, "不一致", "progress")

    def test_versions_have_fixed_fields(self):
        charter = _charter()
        charter["versions"] = [{"version": 1, "date": "2026-12-21", "note": "初版"}]
        rc, _, out = self.check(charter=charter)
        self.assertEqual(rc, 0, out)
        for item, parts in (({"state": "approved"}, ("versions[0].state", "不可手寫")),
                            ({"version": 1, "date": "d", "status": "x"}, ("status", "不可手寫")),
                            ({"version": 1, "date": "d", "by": "x"}, ("by", "不認得")),
                            ({"version": 1}, ("versions[0].date", "缺少")),
                            ("v1", ("versions[0]", "物件"))):
            with self.subTest(item=item):
                charter["versions"] = [item]
                self.assert_error(self.check(charter=charter), CHARTER, *parts)


class ConvertTest(_Project):

    def old_docs(self) -> tuple[dict, dict]:
        source = f"{OLD_CHARTER}#success_criteria.C1"

        def node(**extra):
            return {"state": "designed", "metric": "unknown", "source_ref": source, **extra}

        charter = {
            "schema": "goal-charter/1", "id": "GOAL-DEMO", "title": "示範", "stage": "goal",
            "state": "signed", "problem": "p", "scope": {"in": ["a"], "out": ["b"]},
            "assumptions": ["x"], "principles": [{"id": "P1", "text": "t"}],
            "success_criteria": [{"id": "C1", "metric": "m", "target": "t", "baseline": "b",
                                  "how_to_measure": "h"}],
            "abandon_condition": "停", "approval": {"approved_by": "owner", "at": "2026-01-01"}}
        design = {
            "schema": "blueprint-design/1", "id": "BP", "state": "draft", "stage": "design",
            "provenance": "ai-inferred", "mystery": {"keep": "me"},
            "goal_ref": {"id": "GOAL-DEMO", "digest": digest(charter)},
            "capabilities": [node(id="CAP-A", name="a", evidence_tier="declared",
                                  rationale="因為")],
            "module_groups": [node(id="MOD-A", name="a", realizes=["CAP-A"], composes=[
                "src/order.py（擴充）", "手動排程（不寫程式）"], ports=[
                node(id="P-1", direction="out", type="x/1", provides="CAP-A"),
                node(id="P-2", direction="in", type="x/1", requires="CAP-A")])],
            "rules": [node(id="RUL-A", title="a", phase="design",
                           checked_by=[f"test:{LANDING}"])],
            "test_intents": [node(id="TI-A", status="planned", what="w", **{"for": "CAP-A"})]}
        self.put(OLD_CHARTER, charter)
        self.put(OLD_DESIGN, design)
        return charter, design

    def test_convert_writes_a_model_that_passes_and_lists_what_it_left_out(self):
        self.old_docs()
        before = [(self.project / r).read_bytes() for r in (OLD_CHARTER, OLD_DESIGN)]
        rc, out = self.core("convert", "--out", str(self.project / "governance" / "model"))
        self.assertEqual(rc, 0, out)
        for word in ("approval", "mystery", "evidence_tier", "state", "status", "phase",
                     "手動排程"):
            self.assertIn(word, out)
        self.assertEqual([(self.project / r).read_bytes() for r in (OLD_CHARTER, OLD_DESIGN)],
                         before)
        rc, report, out = self.report()
        self.assertEqual(rc, 0, out)
        blueprint = self.read(BLUEPRINT)
        self.assertEqual(blueprint["modules"][0]["files"],
                         [{"path": "src/order.py", "change": "extend", "note": "擴充"}])
        self.assertEqual(blueprint["capabilities"][0]["source_ref"],
                         f"{CHARTER}#success_criteria.C1")
        self.assertNotIn('"state"', json.dumps(blueprint))
        rc, out = self.core("convert", "--out", str(self.project / "governance" / "model"))
        self.assertEqual(rc, 2, out)

    def test_convert_out_keeps_the_full_list_in_a_file(self):
        charter, _ = self.old_docs()
        reason = "owner 同意立項，" + "理由很長" * 100 + "結尾"
        charter["approval"]["reason"] = reason
        charter["versions"] = [{"version": 1, "date": "d", "author": "a"}, "v0 初稿"]
        self.put(OLD_CHARTER, charter)
        out_dir = self.project / "governance" / "model"
        rc, out = self.core("convert", "--out", str(out_dir))
        self.assertEqual(rc, 0, out)
        self.assertNotIn(reason, out)
        self.assertIn("not_converted.json", out)
        left = {x["path"]: x["value"]
                for x in self.read("governance/model/not_converted.json")["not_converted"]}
        self.assertEqual(left["approval"]["reason"], reason)
        listed = json.dumps(self.read("governance/model/not_converted.json"), ensure_ascii=False)
        self.assertIn("model_core sign charter", listed)
        self.assertNotIn("尚未提供", listed + out)
        self.assertEqual((left["versions[0].author"], left["versions[1]"]), ("a", "v0 初稿"))
        self.assertEqual(self.read(CHARTER)["versions"], [{"version": 1, "date": "d"}])
        # check 不把清單當模型檔；只剩清單時也照樣不覆蓋
        (self.project / CHARTER).unlink()
        (self.project / BLUEPRINT).unlink()
        rc, out = self.core("check")
        self.assertNotIn("governance/model/", out)
        rc, out = self.core("convert", "--out", str(out_dir))
        self.assertEqual(rc, 2, out)
        self.assertFalse((self.project / CHARTER).exists())

    def test_convert_to_stdout_writes_nothing(self):
        self.old_docs()
        res = subprocess.run([sys.executable, str(SCRIPT), "convert", "--root",
                              str(self.project)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        bundle = json.loads(res.stdout)
        self.assertEqual(sorted(bundle), ["blueprint", "charter", "not_converted"])
        self.assertIn("mystery", [x["path"] for x in bundle["not_converted"]])
        self.assertFalse((self.project / "governance" / "model").exists())

    def test_convert_does_not_silently_rebind_a_stale_charter(self):
        charter, design = self.old_docs()
        charter["title"] = "簽後改過"
        self.put(OLD_CHARTER, charter)
        rc, out = self.core("convert", "--out", str(self.project / "out"))
        self.assertEqual(rc, 0, out)
        self.assertIn("goal_ref.digest", out)


class ExampleTest(unittest.TestCase):

    def test_the_shipped_example_passes(self):
        res = subprocess.run([sys.executable, str(SCRIPT), "check", "--root",
                              str(ROOT / "examples" / "r2-demo")], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


if __name__ == "__main__":
    unittest.main()
