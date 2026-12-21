"""由圖紙產生 registry（R2 工作單 4b 第一段）：往返不失真、A/B 比得出差異。

資料一律虛構、最小，另用倉內的範例專案；每個用例用自己的暫存目錄。
"""
MODULE_ID = "tooling"

import copy
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT, sample_project

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "templates"))
import _model_base  # noqa: E402
import _model_migrate as migrate  # noqa: E402
import registry_codec as codec  # noqa: E402

RECORD = "docs/test_records/DEMO.CORE.STORE.01_TEST_RECORD.md"


def registry() -> dict:
    """每種容易失真的寫法各一個：缺席／空清單、只有 hints、顯式 code、額外鍵、空模組。"""
    return {
        "_comment": "手寫清單",
        "project": {"code": "DEMO", "name": "示範", "slug": "demo", "root": ".",
                    "test_record_dir": "docs/test_records"},
        "modules": [
            {"code": "core", "name": "核心", "src": ["src/"], "owner": "甲", "caps": [
                {"name": "存儲", "domain": "STORE", "impl": ["src/store.py"],
                 "tests": ["tests/test_store.py"], "test_records": [RECORD],
                 "contract": ["docs/x.md#a"], "critical_rules": ["不得丟資料"]},
                {"name": "搜尋", "domain": "search", "impl": ["src/search.py"],
                 "hints": ["search"]},
                {"name": "標籤", "domain": "TAG", "impl": [], "tests": [], "hints": ["tag"],
                 "committed": True, "target_level": "L3", "depends_on": ["DEMO.CORE.STORE.01"],
                 "serves": []},
            ]},
            {"code": "CLI", "name": "指令", "caps": [
                {"code": "DEMO.CLI.CMD.07", "name": "指令列", "domain": "CMD"}]},
            {"code": "EMPTY", "name": "還沒有能力", "src": [], "caps": []},
        ],
    }


def write_project(root: Path) -> None:
    files = {
        "src/store.py": "def save():\n    return 1\n",
        "src/search.py": "def find():\n    return 2\n",
        "tests/test_store.py": "def test_store():\n    pass\n",
        # hints 命中的測試檔：tests 缺席的能力會認它，tests 是 [] 的不認。
        "tests/unit/test_search.py": "def test_search():\n    pass\n",
        "tests/unit/test_tag.py": "def test_tag():\n    pass\n",
        RECORD: "# 記錄\n",
        "governance/DECISION_LEDGER.json": "{}\n",
    }
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)


def blueprint_of(reg: dict) -> dict:
    return {"schema": "model-blueprint/1", **migrate.fields_from_registry(reg)}


def records_of(root: Path, reg: dict) -> dict:
    return migrate.declared_record_digests(root, reg)


def tree(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(root).parts
            and "__pycache__" not in p.parts}


def strip(reg: dict) -> dict:
    """往返允許的唯二差異：`_` 開頭的說明鍵，與產生的顯式 code。"""
    out = {k: copy.deepcopy(v) for k, v in reg.items() if not k.startswith("_")}
    for module in out["modules"]:
        for cap in module["caps"]:
            cap.pop("code", None)
    return out


class RoundTripTest(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        write_project(self.root)
        self.old = registry()
        self.records = records_of(self.root, self.old)
        self.new = codec.registry_from_blueprint(blueprint_of(self.old), self.records)

    def test_fields_order_absent_and_empty_survive(self):
        self.assertEqual(strip(self.new), strip(self.old))
        caps = self.new["modules"][0]["caps"]
        self.assertNotIn("tests", caps[1])
        self.assertEqual(caps[2]["tests"], [])
        self.assertEqual(caps[2]["serves"], [])
        self.assertNotIn("src", self.new["modules"][1])
        self.assertEqual(self.new["modules"][2]["src"], [])

    def test_codes_are_frozen_from_the_old_registry(self):
        self.assertEqual([c["code"] for c in codec.iter_caps(self.new)],
                         [c["code"] for c in codec.iter_caps(self.old)])
        self.assertEqual([c["code"] for m in self.new["modules"] for c in m["caps"]],
                         ["DEMO.CORE.STORE.01", "DEMO.CORE.SEARCH.02", "DEMO.CORE.TAG.03",
                          "DEMO.CLI.CMD.07"])

    def test_codes_do_not_follow_position(self):
        blueprint = blueprint_of(self.old)
        blueprint["capabilities"].reverse()
        new = codec.registry_from_blueprint(blueprint, {})
        self.assertEqual([c["code"] for c in new["modules"][0]["caps"]],
                         ["DEMO.CORE.TAG.03", "DEMO.CORE.SEARCH.02", "DEMO.CORE.STORE.01"])

    def test_generated_marker(self):
        blueprint = blueprint_of(self.old)
        marker = self.new["_generated"]
        self.assertEqual(marker["schema"], "registry-generated/1")
        self.assertEqual(marker["source"], "governance/model/blueprint.json")
        self.assertEqual(marker["blueprint_digest"], _model_base.digest(blueprint))
        self.assertEqual(marker["id_map"]["DEMO.CLI.CMD.07"],
                         {"id": "CAP-DEMO-CLI-CMD-07", "group": "CLI"})
        self.assertEqual(len(marker["id_map"]), 4)
        sha = hashlib.sha256((self.root / RECORD).read_bytes()).hexdigest()
        self.assertEqual(marker["records"], {RECORD: sha})

    def test_records_are_declared_only_when_verified(self):
        new = codec.registry_from_blueprint(blueprint_of(self.old), {})
        self.assertNotIn("test_records", new["modules"][0]["caps"][0])
        self.assertEqual(new["_generated"]["records"], {})
        stray = {"docs/test_records/OTHER.md": "0" * 64}
        new = codec.registry_from_blueprint(blueprint_of(self.old), stray)
        self.assertEqual(new["_generated"]["records"], {})

    def test_registry_name_wins_over_blueprint_name(self):
        blueprint = blueprint_of(self.old)
        blueprint["capabilities"][0].update(name="圖紙上的名字", registry_name="存儲")
        new = codec.registry_from_blueprint(blueprint, self.records)
        self.assertEqual(new["modules"][0]["caps"][0]["name"], "存儲")

    def test_inputs_are_not_mutated(self):
        blueprint = blueprint_of(self.old)
        before = copy.deepcopy((blueprint, self.records))
        new = codec.registry_from_blueprint(blueprint, self.records)
        new["project"]["name"] = "改掉"
        new["modules"][0]["caps"][0]["impl"].append("x")
        self.assertEqual((blueprint, self.records), before)

    def test_ab_is_equal_and_writes_nothing(self):
        before = tree(self.root)
        self.assertEqual(migrate.ab_compare(self.root, self.old, self.new), [])
        self.assertEqual(tree(self.root), before)

    def test_ab_reports_each_kind_of_loss(self):
        def turn(mutate):
            new = copy.deepcopy(self.new)
            mutate(new["modules"])
            return "\n".join(migrate.ab_compare(self.root, self.old, new))

        self.assertIn("DEMO.CORE.SEARCH.02 level", turn(lambda m: m[0]["caps"][1].pop("hints")))
        self.assertIn("DEMO.CORE.TAG.03 level", turn(lambda m: m[0]["caps"][2].pop("tests")))
        self.assertIn("DEMO.CORE.STORE.01 name",
                      turn(lambda m: m[0]["caps"][0].update(name="別名")))
        self.assertIn("DEMO.CORE.STORE.01 evidence",
                      turn(lambda m: m[0]["caps"][0].pop("test_records")))
        self.assertIn("能力顺序", turn(lambda m: m[0]["caps"].reverse()))
        self.assertIn("模块", turn(lambda m: m[1].update(name="改名")))
        self.assertIn("component_tree", turn(lambda m: m[0].update(src=["tests/"])))


class SampleProjectRoundTripTest(unittest.TestCase):

    def test_sample_project_round_trips(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "p"
            shutil.copytree(sample_project(), root, ignore=shutil.ignore_patterns("__pycache__"))
            old = json.loads((root / "governance" / "registry.json").read_text(encoding="utf-8"))
            new = codec.registry_from_blueprint(blueprint_of(old), records_of(root, old))
            self.assertEqual(strip(new), strip(old))
            self.assertEqual(migrate.ab_compare(root, old, new), [])


class RefusalTest(unittest.TestCase):

    def assert_refused(self, mutate, needle: str):
        blueprint = blueprint_of(registry())
        mutate(blueprint)
        with self.assertRaises(ValueError) as ctx:
            codec.registry_from_blueprint(blueprint, {})
        self.assertIn(needle, str(ctx.exception))

    def test_blueprint_problems_that_concern_the_registry(self):
        def cap(key, value):
            return lambda b: b["capabilities"][0].update({key: value})

        def drop(key):
            return lambda b: b["capabilities"][0].pop(key)

        cases = [
            (lambda b: b.pop("project"), "project"),
            (lambda b: b.pop("code_groups"), "code_groups"),
            (lambda b: b["code_groups"].append(dict(b["code_groups"][0])), "重复"),
            (drop("code"), "code"), (drop("group"), "group"), (drop("domain"), "domain"),
            (cap("code", "bad"), "code"), (cap("group", "NOPE"), "group"),
            (cap("code", "DEMO.CLI.CMD.07"), "重复"), (cap("id", "CAP-DEMO-CLI-CMD-07"), "重复"),
            (cap("impl", "src/store.py"), "impl"), (cap("impl", ["../x"]), "impl"),
            (cap("tests", ["/etc/passwd"]), "tests"), (cap("test_records", [RECORD]), "test_records"),
            (cap("extra", {"impl": ["src/other.py"]}), "extra"),
            (cap("hints", 5), "hints"), (cap("hints", [1]), "hints"),
            (cap("serves", "abc"), "serves"), (cap("depends_on", [None]), "depends_on"),
            (lambda b: b.update(project={}), "project.code"),
            (lambda b: b["project"].update(root=".."), "root"),
            (lambda b: b["project"].update(root="/tmp"), "root"),
            (lambda b: b["project"].update(root=5), "root"),
            (lambda b: b["project"].update(test_record_dir="../x"), "test_record_dir"),
        ]
        for i, (mutate, needle) in enumerate(cases):
            with self.subTest(i=i, needle=needle):
                self.assert_refused(mutate, needle)

    def test_registry_shapes_that_cannot_be_converted(self):
        def multi(reg):
            reg["schema"] = "registry/2"
            reg["projects"] = [{**reg.pop("project"), "modules": reg.pop("modules")}]

        cases = [
            (multi, "registry/2"),
            (lambda r: r.update(extra_top=1), "extra_top"),
            (lambda r: r["modules"][0]["caps"].append("x"), "能力"),
            (lambda r: r["modules"][1]["caps"][0].update(code="DEMO.CORE.STORE.01"), "重复"),
        ]
        for i, (mutate, needle) in enumerate(cases):
            with self.subTest(i=i):
                reg = registry()
                mutate(reg)
                with self.assertRaises(ValueError) as ctx:
                    migrate.fields_from_registry(reg)
                self.assertIn(needle, str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
