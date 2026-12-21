"""R2 工作单 4b（2b）：M13 把手写 registry 转成图纸；进度要有测试；定版待签要警告。

旧图纸与对照表都是虚构的最小资料。
"""
MODULE_ID = "adoption"

import copy
import hashlib
import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

import _downstream as dn

sys.path.insert(0, str(dn.ROOT / "templates"))
sys.path.insert(0, str(dn.ROOT / "scripts"))
import _model_base  # noqa: E402
import _model_format as fmt  # noqa: E402
import registry_codec as codec  # noqa: E402
import upgrade  # noqa: E402

UP = dn.script("upgrade.py")
CORE = dn.script("model_core.py")
STORE, SEARCH, UI = "NOTES.CORE.STORE.01", "NOTES.CORE.SEARCH.02", "NOTES.CORE.UI.03"
OLD = "governance/system-model/goal_charter.json"
_PREPARED: list[Path] = []


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def edit(path: Path, change) -> None:
    doc = read(path)
    change(doc)
    write(path, doc)


def old_drawing(root: Path) -> None:
    ref = f"{OLD}#success_criteria.C1"
    node = {"state": "designed", "source_ref": ref, "metric": "unknown"}
    charter = {"schema": "goal-charter/1", "id": "G", "title": "示范", "problem": "p",
               "state": "signed", "scope": {"in": ["a"], "out": ["b"]}, "assumptions": ["x"],
               "success_criteria": [{"id": "C1", "metric": "m", "target": "1",
                                     "how_to_measure": "h"}],
               "abandon_condition": "停", "approval": {"approved_by": "owner"}}
    design = {"schema": "blueprint-design/1", "id": "BP", "state": "draft",
              "goal_ref": {"id": "G", "digest": _model_base.digest(charter)},
              "capabilities": [{"id": "CAP-SAVE", "name": "图纸上的存储", **node},
                               {"id": "CAP-UI", "name": "界面", **node}],
              "module_groups": [{"id": "MOD", "name": "模块", "realizes": ["CAP-SAVE", "CAP-UI"],
                                 "composes": ["notes/store.py"], **node}],
              "rules": [{"id": "R1", "title": "规则", "checked_by": ["script:notes/store.py"], **node}],
              "test_intents": [{"id": "T1", "for": "CAP-SAVE", "what": "存得进", **node}]}
    write(root / OLD, charter)
    write(root / "governance/system-model/blueprint_design.json", design)


def project() -> Path:
    """有手写 registry（两个能力、已算过等级）与旧图纸的下游。"""
    if not _PREPARED:
        base = dn.planned_project(sources=True)
        old_drawing(base)
        assert dn.generate(base).returncode == 0
        dn.git(base, "add", "-A")
        dn.git(base, "commit", "-qm", "drawing")
        _PREPARED.append(base)
    root = dn.tmpdir() / "notes-cli"
    shutil.copytree(_PREPARED[0], root, symlinks=True)
    return root


def up(root: Path, *args):
    return dn.run(UP, "--target", root, *args)


def code_map(root: Path, change=lambda m: None) -> dict:
    """按骨架填：CAP-SAVE 绑 STORE，SEARCH 清单独有保留，CAP-UI 新编。"""
    res = up(root, "code-map")
    assert res.returncode == 0, res.stdout + res.stderr
    doc = json.loads(res.stdout)
    del doc["unassigned_capabilities"], doc["unassigned_codes"]
    doc.update(bind=[{"capability": "CAP-SAVE", "code": STORE}],
               keep=[{"code": SEARCH, "id": "CAP-SEARCH"}],
               new=[{"capability": "CAP-UI", "code": UI, "group": "CORE", "domain": "UI",
                     "impl": [], "tests": []}],
               shared_tests=[], change={}, rules_for={})
    change(doc)
    write(root / "governance/model/code_map.json", doc)
    return doc


def files(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and ".git" not in p.relative_to(root).parts
            and not p.relative_to(root).as_posix().startswith((".ledger-upgrade", ".ledger-write"))
            and "__pycache__" not in p.parts}


def levels(root: Path) -> dict:
    model = read(root / "governance/DECISION_LEDGER.json")["capability_model"]
    return {c["code"]: (c["level"], c["evidence_tier"]) for p in model["projects"]
            for m in p["modules"] for c in m["caps"]}


class M13(unittest.TestCase):

    def setUp(self):
        self.root = project()
        self.reg = self.root / "governance" / "registry.json"

    def apply(self, *args):
        return up(self.root, "apply", "--with-model", "--approved-by", "owner", *args)

    def plan(self):
        res = up(self.root, "plan", "--with-model", "--json")
        return res.returncode, json.loads(res.stdout)


class PlanTest(M13):

    def test_without_flag_it_is_only_deferred(self):
        code_map(self.root)
        before = files(self.root)
        doc = json.loads(up(self.root, "plan", "--json").stdout)
        self.assertNotIn("M13-model-blueprint", [m["id"] for m in doc["migrations"]])
        self.assertEqual([d["id"] for d in doc["deferred"]], ["M13-model-blueprint"])
        self.assertEqual(files(self.root), before)

    def test_plan_lists_both_sides_and_writes_nothing(self):
        code_map(self.root)
        before = files(self.root)
        rc, doc = self.plan()
        self.assertEqual(rc, 0, doc["blocks"])
        self.assertIn("M13-model-blueprint", [m["id"] for m in doc["migrations"]])
        rows = {r["code"]: r for r in doc["model"]["rows"]}
        self.assertEqual((rows[STORE]["kind"], rows[STORE]["capability"],
                          rows[STORE]["design_name"], rows[STORE]["registry_name"]),
                         ("bind", "CAP-SAVE", "图纸上的存储", "存储"))
        self.assertEqual(rows[SEARCH]["kind"], "keep")
        self.assertEqual((rows[UI]["kind"], rows[UI]["level"], rows[UI]["overlap"]), ("new", "L0", []))
        self.assertEqual(files(self.root), before)
        self.assertEqual(self.plan()[1], doc)
        text = up(self.root, "plan", "--with-model").stdout
        self.assertIn(f"CAP-SAVE 图纸上的存储 ↔ {STORE} 存储", text)

    def test_skeleton_lists_what_to_assign(self):
        doc = json.loads(up(self.root, "code-map").stdout)
        self.assertEqual(doc["unassigned_capabilities"], ["CAP-SAVE", "CAP-UI"])
        self.assertEqual(doc["unassigned_codes"], [STORE, SEARCH])
        self.assertEqual(doc["source"]["registry_sha256"],
                         hashlib.sha256(self.reg.read_bytes()).hexdigest())
        self.assertEqual(doc["bind"], [])

    def test_no_drawing_is_deferred_not_blocked(self):
        shutil.rmtree(self.root / "governance" / "system-model")
        rc, doc = self.plan()
        self.assertEqual(rc, 0, doc["blocks"])
        self.assertNotIn("M13-model-blueprint", [m["id"] for m in doc["migrations"]])
        self.assertEqual([d["id"] for d in doc["deferred"]], ["M13-model-blueprint"])

    def test_half_a_drawing_blocks(self):
        (self.root / OLD).unlink()
        rc, doc = self.plan()
        self.assertEqual(rc, 2)
        self.assertIn("model_migration", [b["id"] for b in doc["blocks"]])


class MapValidationTest(M13):

    def assert_refused(self, needle: str, change=lambda m: None, prepare=lambda root: None):
        code_map(self.root, change)
        prepare(self.root)
        before = files(self.root)
        res = self.apply()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn(needle, res.stderr)
        self.assertEqual(files(self.root), before)
        self.assertFalse((self.root / ".ledger-upgrade").exists())

    def test_bad_maps(self):
        def extra_bind(m):
            m["bind"].append({"capability": "CAP-NOPE", "code": "NOTES.CORE.X.09"})

        cases = [
            ("图纸能力 CAP-UI 要在 bind 或 new 里恰好出现一次", lambda m: m.update(new=[])),
            (f"registry code {SEARCH} 要在 bind 或 keep 里恰好出现一次", lambda m: m.update(keep=[])),
            ("CAP-NOPE", extra_bind),
            (f"新编的 code {STORE} 已经用过", lambda m: m["new"][0].update(code=STORE)),
            ("new 的 group 不在", lambda m: m["new"][0].update(group="NOPE")),
            ("source", lambda m: m["source"].update(registry_sha256="0" * 64)),
            ("unassigned", lambda m: m.update(unassigned_codes=[STORE])),
            ("surprise", lambda m: m.update(surprise=1)),
            ("change 不合法", lambda m: m.update(change={"CAP-SAVE": "maybe"})),
            ("R9", lambda m: m.update(rules_for={"R9": ["CAP-SAVE"]})),
        ]
        for needle, change in cases:
            with self.subTest(needle=needle):
                self.setUp()
                self.assert_refused(needle, change)

    def test_retired_code_is_not_reused(self):
        def retire(root):
            edit(root / "governance/DECISION_LEDGER.json",
                 lambda d: d.update(retired_caps=[{"code": UI}]))
        self.assert_refused(f"新编的 code {UI} 已经用过", prepare=retire)

    def test_new_tests_may_not_overlap_without_a_reason(self):
        overlap = lambda m: m["new"][0].update(tests=["tests/unit/test_store.py"])
        self.assert_refused("tests/unit/test_store.py", overlap)

        def blank_reason(m):
            overlap(m)
            m["shared_tests"] = [{"path": "tests/unit/test_store.py", "reason": "  "}]
        self.setUp()
        self.assert_refused("与 " + STORE + " 重叠", blank_reason)
        self.setUp()

        def explained(m):
            overlap(m)
            m["shared_tests"] = [{"path": "tests/unit/test_store.py", "reason": "界面走同一条"}]
        code_map(self.root, explained)
        rc, doc = self.plan()
        self.assertEqual(rc, 0, doc["blocks"])
        self.assertEqual(doc["model"]["shared_tests"][0]["reason"], "界面走同一条")
        row = next(r for r in doc["model"]["rows"] if r["code"] == UI)
        self.assertEqual(row["overlap"], [f"tests/unit/test_store.py ↔ {STORE}"])

    def test_swapped_binds_are_visible(self):
        def swap(m):
            m["bind"] = [{"capability": "CAP-SAVE", "code": SEARCH}]
            m["keep"] = [{"code": STORE, "id": "CAP-SEARCH"}]
        code_map(self.root, swap)
        text = up(self.root, "plan", "--with-model").stdout
        self.assertIn(f"CAP-SAVE 图纸上的存储 ↔ {SEARCH} 搜索", text)

    def test_explicit_empty_test_records_is_a_difference(self):
        edit(self.reg, lambda r: r["modules"][0]["caps"][0].update(test_records=[]))
        self.assert_refused("test_records")

    def test_undeclarable_record_stops_the_migration(self):
        record = f"docs/test_records/{STORE}_TEST_RECORD.md"

        def declare(root):
            (root / record).parent.mkdir(parents=True, exist_ok=True)
            (root / record).write_text("手写\n", encoding="utf-8")
        edit(self.reg, lambda r: r["modules"][0]["caps"][0].update(test_records=[record]))
        self.assert_refused("gen_test_records", prepare=declare)


class GateTest(M13):
    """A/B 与逐欄比对：产生器漏了东西时一个字节都不写。"""

    def assert_lossy_generator_is_refused(self, mutate, needle):
        import _model_migrate as migrate
        code_map(self.root)
        real = codec.registry_from_blueprint

        def lossy(blueprint, records):
            out = real(blueprint, records)
            for module in out["modules"]:
                for cap in module["caps"]:
                    mutate(cap)
            return out
        with mock.patch.object(codec, "registry_from_blueprint", lossy):
            with self.assertRaises(migrate.Refused) as ctx:
                migrate.prepare(self.root)
        self.assertIn(needle, "\n".join(ctx.exception.lines))

    def test_field_diff_catches_what_levels_cannot(self):
        def add_serves(cap):
            cap["serves"] = []
        self.assert_lossy_generator_is_refused(add_serves, "serves")

    def test_ab_catches_a_level_change(self):
        import _model_migrate as migrate
        code_map(self.root)
        with mock.patch.object(migrate, "registry_diff", return_value=[]):
            real = codec.registry_from_blueprint

            def lossy(blueprint, records):
                out = real(blueprint, records)
                out["modules"][0]["caps"][0].pop("tests", None)
                return out
            with mock.patch.object(codec, "registry_from_blueprint", lossy):
                with self.assertRaises(migrate.Refused) as ctx:
                    migrate.prepare(self.root)
        self.assertIn("A/B", ctx.exception.lines[0])


class ApplyTest(M13):

    def test_apply_keeps_codes_levels_and_history(self):
        tool = self.root / "governance" / "build_capability_model.py"
        tool.write_text(tool.read_text(encoding="utf-8") + "# 旧副本\n", encoding="utf-8")
        ledger = read(self.root / "governance/DECISION_LEDGER.json")
        before = levels(self.root)
        code_map(self.root)
        res = self.apply()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        after = read(self.root / "governance/DECISION_LEDGER.json")
        self.assertEqual((after["entries"], after["history"]["events"]),
                         (ledger["entries"], ledger["history"]["events"]))
        registry = read(self.reg)
        self.assertEqual([c["code"] for c in registry["modules"][0]["caps"]], [STORE, SEARCH, UI])
        self.assertIsNone(codec.registry_drift(self.root))
        self.assertTrue((self.root / "governance/model/not_converted.json").is_file())
        # 同一次 apply 里工具副本已同步，闸立刻有效
        self.assertEqual(tool.read_bytes(),
                         (dn.ROOT / "templates/build_capability_model.py").read_bytes())
        self.assertEqual(dn.generate(self.root).returncode, 0)
        self.assertEqual({k: v for k, v in levels(self.root).items() if k != UI}, before)
        rc, doc = self.plan()
        self.assertNotIn("M13-model-blueprint", [m["id"] for m in doc["migrations"]])
        edit(self.reg, lambda r: r["modules"][0]["caps"][0].update(name="偷改"))
        self.assertEqual(dn.generate(self.root).returncode, 2)

    def test_rollback_restores_and_guards_the_model(self):
        code_map(self.root)
        before = files(self.root)
        bid = json.loads(self.apply("--json").stdout)["backup"]
        blueprint = self.root / "governance/model/blueprint.json"
        saved = blueprint.read_bytes()
        edit(blueprint, lambda b: b.update(version=2))
        res = up(self.root, "rollback", "--backup-id", bid, "--approved-by", "owner")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("blueprint.json", res.stderr)
        blueprint.write_bytes(saved)
        res = up(self.root, "rollback", "--backup-id", bid, "--approved-by", "owner")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        after = files(self.root)
        self.assertEqual(after["governance/registry.json"], before["governance/registry.json"])
        for rel in ("charter", "blueprint", "not_converted"):
            self.assertNotIn(f"governance/model/{rel}.json", after)
        self.assertIn("governance/model/code_map.json", after)

    def test_failure_midway_restores_everything(self):
        code_map(self.root)
        before = files(self.root)
        with mock.patch.object(upgrade, "write_ledger", side_effect=OSError("注入的故障")):
            with self.assertRaises(Exception):
                upgrade.apply(self.root, "owner", with_model=True)
        self.assertEqual(files(self.root), before)

    def test_new_format_drawing_without_project(self):
        """C 情形：已有新格式图纸。"""
        res = dn.run(CORE, "convert", "--root", self.root, "--out", self.root / "governance/model")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        shutil.rmtree(self.root / "governance" / "system-model")
        code_map(self.root)
        res = self.apply()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIsNone(codec.registry_drift(self.root))


def c_case(root: Path, change) -> None:
    """转成新格式图纸（无 project），拿掉旧图纸，再按 change 改能力。"""
    res = dn.run(CORE, "convert", "--root", root, "--out", root / "governance/model")
    assert res.returncode == 0, res.stdout + res.stderr
    shutil.rmtree(root / "governance" / "system-model")
    edit(root / "governance/model/blueprint.json",
         lambda b: change({c["id"]: c for c in b["capabilities"]}, b))


class DrawingConflictTest(M13):
    """2c-1：图纸有值而 registry／对照列没有或不同时拒绝，不静默取一边。"""

    def refused(self, change, *needles, mapping=lambda m: None):
        c_case(self.root, change)
        code_map(self.root, mapping)
        before = files(self.root)
        rc, doc = self.plan()
        self.assertEqual(rc, 2, doc)
        res = up(self.root, "plan", "--with-model")
        for needle in needles:
            self.assertIn(needle, res.stdout)
        self.assertEqual(self.apply().returncode, 1)
        self.assertEqual(files(self.root), before)
        return doc

    def test_bound_capability_values_are_not_dropped(self):
        for key, value in (("serves", ["C1"]), ("target_level", "L4"), ("committed", True),
                           ("depends_on", ["CAP-UI"]), ("code", "NOTES.CORE.OTHER.07"),
                           ("domain", "OTHER"), ("group", "ELSE"), ("registry_name", "别名"),
                           ("impl", ["notes/x.py"]), ("tests", [])):
            with self.subTest(key=key):
                self.setUp()
                doc = self.refused(lambda caps, b: caps["CAP-SAVE"].update({key: value}), key)
                row = next(r for r in doc["model"]["rows"] if r["capability"] == "CAP-SAVE")
                self.assertEqual(row["code"], STORE)
                self.assertIn(key, " ".join(row["conflicts"]))

    def test_new_capability_row_does_not_overwrite_the_drawing(self):
        for key, value in (("impl", ["notes/store.py"]), ("tests", ["tests/unit/test_store.py"]),
                           ("domain", "SCREEN"), ("group", "ELSE"), ("code", "NOTES.CORE.UI.09")):
            with self.subTest(key=key):
                self.setUp()
                self.refused(lambda caps, b: caps["CAP-UI"].update({key: value}), "CAP-UI", key)

    def test_change_and_rule_for_are_not_overridden(self):
        self.refused(lambda caps, b: caps["CAP-SAVE"].update(change="new"), "change",
                     mapping=lambda m: m.update(change={"CAP-SAVE": "keep"}))
        self.setUp()
        self.refused(lambda caps, b: b["rules"][0].update({"for": ["CAP-SAVE"]}), "R1",
                     mapping=lambda m: m.update(rules_for={"R1": ["CAP-UI"]}))

    def test_equal_values_pass(self):
        def same(caps, b):
            caps["CAP-SAVE"].update(code=STORE, impl=["notes/store.py"])
            caps["CAP-UI"].update(domain="UI", impl=[])
        c_case(self.root, same)
        code_map(self.root)
        rc, doc = self.plan()
        self.assertEqual(rc, 0, doc["blocks"])


class OverlapSpellingTest(M13):
    """2c-2：换个写法不能绕过 new.tests 重叠检查。"""

    def test_every_spelling_is_the_same_file(self):
        real = "tests/unit/test_store.py"
        spellings = ("./" + real, "tests/unit//test_store.py", "tests/unit", "tests/unit/*.py",
                     real + "::T::test_add", "tests/**/test_store.py")
        for spelling in spellings:
            with self.subTest(spelling=spelling):
                self.setUp()
                code_map(self.root, lambda m: m["new"][0].update(tests=[spelling]))
                rc, doc = self.plan()
                self.assertEqual(rc, 2, doc.get("model"))
                self.assertIn("重叠", doc["blocks"][0]["reason"])

    def test_spelling_of_a_file_that_does_not_exist_yet(self):
        planned = "tests/unit/test_planned.py"
        edit(self.reg, lambda r: r["modules"][0]["caps"][0]["tests"].append(planned))
        code_map(self.root, lambda m: m["new"][0].update(tests=["./tests/unit//test_planned.py"]))
        rc, doc = self.plan()
        self.assertEqual(rc, 2, doc.get("model"))
        self.assertIn("重叠", doc["blocks"][0]["reason"])

    def test_explanation_matches_any_spelling(self):
        def explained(m):
            m["new"][0].update(tests=["./tests/unit/test_store.py"])
            m["shared_tests"] = [{"path": "tests/unit//test_store.py", "reason": "同一条"}]
        code_map(self.root, explained)
        rc, doc = self.plan()
        self.assertEqual(rc, 0, doc["blocks"])
        row = next(r for r in doc["model"]["rows"] if r["code"] == UI)
        self.assertEqual(row["overlap"], [f"tests/unit/test_store.py ↔ {STORE}"])


class SharedPathTest(M13):
    """2d：shared_tests 只能指单一档案；项目外的样式要正常拒绝。"""

    def refused(self, change, needle: str):
        self.setUp()
        code_map(self.root, change)
        before = files(self.root)
        res = up(self.root, "plan", "--with-model", "--json")
        self.assertNotIn("Traceback", res.stderr)
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertIn(needle, json.loads(res.stdout)["blocks"][0]["reason"])
        res = self.apply()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertEqual(files(self.root), before)

    def test_shared_path_must_be_one_file(self):
        for path in (".", "", "tests", "tests/unit/", "**/*", "tests/unit/*.py",
                     "tests/unit/test_stor?.py"):
            with self.subTest(path=path):
                def change(m):
                    m["new"][0].update(tests=["tests/unit/test_store.py"])
                    m["shared_tests"] = [{"path": path, "reason": "all"}]
                self.refused(change, "只能写单一档案")

    def test_shared_path_outside_the_project_is_refused(self):
        for path in ("/etc/*", "/etc/hosts", "../**/*", "tests/../../x.py"):
            with self.subTest(path=path):
                self.refused(lambda m: m.update(
                    shared_tests=[{"path": path, "reason": "r"}]), "只能写单一档案")

    def test_bad_test_paths_stop_before_the_overlap_scan(self):
        self.setUp()
        for path in (f"{self.root}/tests/unit/*.py", "../**/*.py", "/etc/*"):
            with self.subTest(path=path):
                self.refused(lambda m: m["new"][0].update(tests=[path]), "项目内")

    def test_no_overlap_report_once_a_path_is_bad(self):
        self.setUp()
        code_map(self.root, lambda m: m["new"][0].update(
            tests=["../x.py", "tests/unit/test_store.py"]))
        rc, doc = self.plan()
        self.assertEqual(rc, 2, doc)
        self.assertNotIn("重叠", doc["blocks"][0]["reason"])

    def test_nothing_outside_the_root_is_scanned(self):
        self.setUp()
        outside = self.root.parent / "outside.py"
        outside.write_text("x\n", encoding="utf-8")
        for path in (str(outside), f"{self.root.parent}/*.py", "../*.py", "../outside.py"):
            with self.subTest(path=path):
                self.assertEqual(fmt.files_at(self.root, path), [])


class UnguardedGateTest(M13):
    """2c-7：复核改坏后仍全绿的几道关卡。"""

    def test_stale_ledger_name_stops_the_migration(self):
        edit(self.reg, lambda r: r["modules"][0]["caps"][0].update(name="手改过的名字"))
        code_map(self.root)
        res = self.apply()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("code 不稳定", res.stderr)

    def test_missing_landing_stops_the_migration(self):
        edit(self.root / "governance/system-model/blueprint_design.json",
             lambda d: d["rules"][0].update(checked_by=["script:notes/missing.py"]))
        code_map(self.root)
        res = self.apply()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("notes/missing.py", res.stderr)

    def test_registry_diff_compares_modules_and_project(self):
        import _model_migrate as migrate
        old = read(self.reg)
        for needle, change in (
                ("project 区块不同", lambda r: r["project"].update(name="别的")),
                ("模块的 code／name／src 不同", lambda r: r["modules"][0].update(name="别的")),
                ("模块的 code／name／src 不同", lambda r: r["modules"][0].update(src=["x/"]))):
            with self.subTest(needle=needle):
                new = copy.deepcopy(old)
                change(new)
                self.assertIn(needle, migrate.registry_diff(old, new, set()))


class ProgressTest(unittest.TestCase):

    def progress(self, cap: dict, checks=(), rules=()) -> tuple[str, str]:
        with __import__("tempfile").TemporaryDirectory() as td:
            root = Path(td)
            (root / "src").mkdir()
            (root / "src" / "a.py").write_text("x\n", encoding="utf-8")
            (root / "src" / "t.py").write_text("x\n", encoding="utf-8")
            return fmt._progress(root, {"id": "C", **cap}, {"rules": list(rules), "modules": []},
                                 list(checks))

    def test_no_test_item_is_never_proven(self):
        state, warning = self.progress({"impl": ["src/a.py"], "change": "keep"})
        self.assertEqual(state, fmt.BUILDING)
        self.assertIn("没有任何测试项目", warning)
        self.assertEqual(self.progress({"impl": ["src/a.py"], "tests": []})[0], fmt.BUILDING)

    def test_tests_or_a_present_test_landing_count(self):
        self.assertEqual(self.progress({"impl": ["src/a.py"], "tests": ["src/t.py"]}),
                         (fmt.PROVEN, ""))
        rule = {"id": "R", "for": ["C"]}
        check = {"rule": "R", "ref": "test:src/t.py", "planned": False, "present": True}
        self.assertEqual(self.progress({"impl": ["src/a.py"]}, [check], [rule]), (fmt.PROVEN, ""))
        script = {**check, "ref": "script:src/t.py"}
        self.assertEqual(self.progress({"impl": ["src/a.py"]}, [script], [rule])[0], fmt.BUILDING)

    def test_glob_and_directory_impl_are_not_missing_files(self):
        for impl in ("src/*.py", "src"):
            with self.subTest(impl=impl):
                self.assertEqual(self.progress({"impl": [impl], "tests": ["src/t.py"]})[0],
                                 fmt.PROVEN)

    def test_empty_directory_or_glob_is_not_evidence(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for rel in ("empty", "emptytests/__pycache__"):
                (root / rel).mkdir(parents=True)
            (root / "emptytests" / ".gitkeep").write_text("", encoding="utf-8")
            (root / "emptytests" / "__pycache__" / "a.pyc").write_bytes(b"x")
            (root / "src").mkdir()
            (root / "src" / "a.py").write_text("x\n", encoding="utf-8")
            for impl, tests in ((["empty"], ["emptytests"]), (["src/a.py"], ["emptytests"]),
                                (["src/a.py"], ["empty*"]), (["empty"], ["src/a.py"])):
                with self.subTest(impl=impl, tests=tests):
                    state, _ = fmt._progress(root, {"id": "C", "impl": impl, "tests": tests},
                                             {"rules": [], "modules": []}, [])
                    self.assertNotEqual(state, fmt.PROVEN)

    def test_dot_segments_written_in_the_path_count(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for rel in (".github/workflows/ci.yml", "cfg/.env.sample", ".ci/check.py",
                        "a/.hooks/run.py", "tests/t.py"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("x\n", encoding="utf-8")
            for impl in (".github/workflows/*.yml", "cfg/.env*", ".ci/*.py", "**/.hooks/*.py",
                         "cfg/.*", ".github"):
                with self.subTest(impl=impl):
                    state, _ = fmt._progress(root, {"id": "C", "impl": [impl],
                                                    "tests": ["tests/t.py"]},
                                             {"rules": [], "modules": []}, [])
                    self.assertEqual(state, fmt.PROVEN)
            # 展开时多出来的点档与 __pycache__ 仍不算
            (root / "cfg" / "__pycache__").mkdir()
            (root / "cfg" / "__pycache__" / "a.pyc").write_bytes(b"x")
            for path in ("cfg", "cfg/*", "c*"):
                with self.subTest(path=path):
                    self.assertEqual(fmt.files_at(root, path), [])


class UnsignedWarningTest(M13):
    """D5：定版待签时结案与收口印警告，不改退出码。"""

    def setUp(self):
        super().setUp()
        code_map(self.root)
        self.assertEqual(self.apply().returncode, 0)
        dn.git(self.root, "add", "-A")
        self.assertEqual(dn.generate(self.root).returncode, 0)  # 新能力要先进 next_queue
        dn.git(self.root, "commit", "-qm", "migrated")
        res = dn.run(dn.script("ledger_decide.py"), "--ledger",
                     self.root / "governance/DECISION_LEDGER.json", "--code", UI,
                     "--title", "NOTES · 能力建设 · 界面", "--rationale", "r",
                     "--approved-by", "t", "--reason", "r", "--target-level", "L1")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def done(self):
        entry = read(self.root / "governance/DECISION_LEDGER.json")["entries"][-1]["id"]
        return dn.run(dn.script("ledger_decide.py"), "done", "--root", self.root, "--id", entry,
                      "--approved-by", "t", "--reason", "r")

    def finish(self):
        return dn.run(dn.script("ledger_finish.py"), "--root", self.root, "--approved-by", "t")

    def test_warns_while_unsigned_and_stops_after_signing(self):
        res = self.done()
        self.assertEqual(res.returncode, 5, res.stdout + res.stderr)  # 退出码照旧
        self.assertIn("定版簽字", res.stderr)
        res = self.finish()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("定版簽字", res.stdout)
        dn.git(self.root, "add", "-A")
        dn.git(self.root, "commit", "-qm", "finish")
        for target in ("charter", "blueprint"):
            res = dn.run(CORE, "sign", target, "--root", self.root, "--approved-by", "owner",
                         "--approval-ref", "item:1#e1")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertNotIn("定版簽字", self.finish().stdout)


if __name__ == "__main__":
    unittest.main()
