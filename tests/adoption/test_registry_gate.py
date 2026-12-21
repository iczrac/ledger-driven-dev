"""R2 工作单 4b（2a）：图纸产生 registry 之后的 export-registry 与漂移闸。

下游项目用 init_project 现造；资料虚构、最小。编号对应设计 v2 的攻击案例。
"""
MODULE_ID = "adoption"

import atexit
import contextlib
import fcntl
import io
import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

import _downstream as dn

sys.path.insert(0, str(dn.ROOT / "templates"))
sys.path.insert(0, str(dn.ROOT / "scripts"))
import _model_migrate as migrate  # noqa: E402
import registry_codec as codec  # noqa: E402

CORE = dn.script("model_core.py")
GEN = dn.script("gen_test_records.py")
FINISH = dn.script("ledger_finish.py")
DECIDE = dn.script("ledger_decide.py")
CODE = "NOTES.CORE.STORE.01"
RECORD = f"docs/test_records/{CODE}_TEST_RECORD.md"
_PREPARED: list[Path] = []


def reg_path(root: Path) -> Path:
    return root / "governance" / "registry.json"


def bp_path(root: Path) -> Path:
    return root / "governance" / "model" / "blueprint.json"


def led_path(root: Path) -> Path:
    return root / "governance" / "DECISION_LEDGER.json"


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def edit(path: Path, change) -> None:
    doc = read(path)
    change(doc)
    write(path, doc)


def export(root: Path, *args):
    return dn.run(CORE, "export-registry", "--root", root, *args)


def build(root: Path, *args):
    return dn.gov_run(root, "build_capability_model.py", "--root", ".", *args)


def records(root: Path) -> list[str]:
    folder = root / "docs" / "test_records"
    return sorted(p.name for p in folder.glob("*.md")) if folder.is_dir() else []


def managed_project() -> Path:
    """一个图纸管理、registry 已由 export 产生且提交过的下游项目。"""
    if not _PREPARED:
        base = dn.planned_project(sources=True)
        blueprint = {"schema": "model-blueprint/1",
                     **migrate.fields_from_registry(read(reg_path(base)))}
        write(bp_path(base), blueprint)
        res = export(base)
        assert res.returncode == 0, res.stdout + res.stderr
        dn.git(base, "add", "-A")
        dn.git(base, "commit", "-qm", "managed")
        _PREPARED.append(base)
    root = dn.tmpdir() / "notes-cli"
    shutil.copytree(_PREPARED[0], root, symlinks=True)
    return root


def finish(root: Path):
    return dn.run(FINISH, "--root", root, "--approved-by", "t")


class Managed(unittest.TestCase):

    def setUp(self):
        self.root = managed_project()
        self.reg = reg_path(self.root)

    def assert_gate_blocks(self):
        ledger = led_path(self.root).read_bytes()
        registry = self.reg.read_bytes() if self.reg.is_file() else None
        res = build(self.root)
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertIn("漂移", res.stderr + res.stdout)
        self.assertEqual(led_path(self.root).read_bytes(), ledger)
        self.assertEqual(self.reg.read_bytes() if self.reg.is_file() else None, registry)
        rc, fails, out = dn.verify(self.root)
        self.assertEqual(rc, 1, out)
        self.assertIn("registry_impls_exist", fails)
        res = export(self.root, "--check")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)

    def assert_export_refused(self, needle: str):
        before = self.reg.read_bytes() if self.reg.is_file() else None
        res = export(self.root)
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn(needle, res.stderr)
        self.assertEqual(self.reg.read_bytes() if self.reg.is_file() else None, before)


class DriftGateTest(Managed):

    def test_clean_project_passes_every_gate(self):
        self.assertEqual(build(self.root).returncode, 0)
        rc, fails, out = dn.verify(self.root)
        self.assertEqual((rc, fails), (0, []), out)
        self.assertEqual(export(self.root, "--check").returncode, 0)

    def test_a1_hand_edit(self):
        edit(self.reg, lambda r: r["modules"][0]["caps"][0]["tests"].append(
            "tests/unit/test_search.py"))
        self.assert_gate_blocks()

    def test_a2_removing_the_marker_does_not_escape(self):
        def strip(reg):
            del reg["_generated"]
            reg["modules"][0]["caps"][0]["name"] = "偷改"
        edit(self.reg, strip)
        self.assert_gate_blocks()

    def test_a3_reformatting_only_is_not_drift(self):
        self.reg.write_text(json.dumps(read(self.reg), ensure_ascii=False), encoding="utf-8")
        self.assertEqual(build(self.root).returncode, 0)

    def test_a4_duplicate_keys(self):
        text = self.reg.read_text(encoding="utf-8")
        self.reg.write_text('{"modules": [],' + text.lstrip()[1:], encoding="utf-8")
        self.assert_gate_blocks()

    def test_bad_json(self):
        self.reg.write_text("{", encoding="utf-8")
        self.assertEqual(build(self.root).returncode, 2)
        self.assert_export_refused("读不了")

    def test_a5_done_is_refused_and_writes_nothing(self):
        self.assertEqual(build(self.root).returncode, 0)  # 立项要有 next_queue
        res = dn.run(DECIDE, "--ledger", led_path(self.root), "--code", CODE,
                     "--title", "NOTES · 能力建设 · 实现存储", "--rationale", "r",
                     "--approved-by", "t", "--reason", "r", "--target-level", "L5")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        edit(self.reg, lambda r: r["modules"][0]["caps"][0].update(name="偷改"))
        before = led_path(self.root).read_bytes()
        entry = read(led_path(self.root))["entries"][-1]["id"]
        res = dn.run(DECIDE, "done", "--root", self.root, "--id", entry,
                     "--approved-by", "t", "--reason", "r", "--target-level", "L1")
        self.assertNotEqual(res.returncode, 0, res.stdout)
        self.assertIn("漂移", res.stdout + res.stderr)
        self.assertEqual(led_path(self.root).read_bytes(), before)

    def test_a12_missing_registry(self):
        original = self.reg.read_bytes()
        self.reg.unlink()
        self.assert_gate_blocks()
        res = export(self.root)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(self.reg.read_bytes(), original)

    def test_b4_other_registry_file_is_rejected(self):
        other = self.root / "other.json"
        shutil.copy(self.reg, other)
        ledger = led_path(self.root).read_bytes()
        self.assertEqual(build(self.root, "--registry", "other.json").returncode, 2)
        self.assertEqual(build(self.root, "--registry", str(other)).returncode, 2)
        self.assertEqual(led_path(self.root).read_bytes(), ledger)
        res = dn.gov_run(self.root, "verify_ledger.py", "--root", ".", "--registry", str(other))
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        res = dn.run(GEN, "--root", self.root, "--registry", other)
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertEqual(records(self.root), [])

    def test_gen_test_records_stops_before_writing(self):
        edit(self.reg, lambda r: r["modules"][0]["caps"][0]["tests"].append("tests/x.py"))
        before = self.reg.read_bytes()
        res = dn.run(GEN, "--root", self.root, "--update-registry")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("漂移", res.stderr)
        self.assertEqual(self.reg.read_bytes(), before)
        self.assertEqual(records(self.root), [])

    def test_hand_added_test_record_declaration_is_drift(self):
        edit(self.reg, lambda r: r["modules"][0]["caps"][0].update(test_records=["README.md"]))
        self.assert_gate_blocks()
        self.assertEqual(dn.run(GEN, "--root", self.root).returncode, 1)


class RecordTest(Managed):

    def declared(self) -> dict:
        return read(self.reg)["_generated"]["records"]

    def test_b2_handwritten_or_blank_record_is_not_declared(self):
        for text in ("", "# 手写的记录\n"):
            with self.subTest(text=text):
                path = self.root / RECORD
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
                res = export(self.root)
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                self.assertIn(RECORD, res.stderr)
                self.assertEqual(self.declared(), {})
                self.assertNotIn("test_records", read(self.reg)["modules"][0]["caps"][0])

    def test_a22_finish_keeps_blueprint_and_stays_in_step(self):
        blueprint = bp_path(self.root).read_bytes()
        res = finish(self.root)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIsNone(codec.registry_drift(self.root))
        self.assertIn(RECORD, self.declared())
        first = self.declared()[RECORD]
        # 换一份新报告（源码变了），旧记录过期也不得卡住
        source = self.root / "notes" / "store.py"
        source.write_text(source.read_text(encoding="utf-8") + "\n# v2\n", encoding="utf-8")
        dn.git(self.root, "add", "-A")
        dn.git(self.root, "commit", "-qm", "v2")
        res = finish(self.root)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIsNone(codec.registry_drift(self.root))
        self.assertNotEqual(self.declared()[RECORD], first)
        self.assertEqual(bp_path(self.root).read_bytes(), blueprint)

    def test_old_verified_record_survives_a_new_report(self):
        self.assertEqual(finish(self.root).returncode, 0)
        declared = self.declared()
        report = self.root / "governance" / "test_report.json"
        edit(report, lambda r: r.update(generated_at="2099-01-01T00:00:00+00:00"))
        self.assertEqual(export(self.root).returncode, 0)
        self.assertEqual(self.declared(), declared)
        self.assertIsNone(codec.registry_drift(self.root))

    def test_a31_tampered_record_is_drift(self):
        self.assertEqual(finish(self.root).returncode, 0)
        path = self.root / RECORD
        path.write_text(path.read_text(encoding="utf-8") + "改过\n", encoding="utf-8")
        self.assert_gate_blocks()
        self.assertEqual(export(self.root).returncode, 0)
        self.assertNotIn(RECORD, self.declared())

    def test_b1_finish_stops_on_hand_edit_and_keeps_it(self):
        edit(self.reg, lambda r: r["modules"][0]["caps"][0]["tests"].append(
            "tests/unit/test_search.py"))
        before = self.reg.read_bytes()
        res = finish(self.root)
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("漂移", res.stdout)
        self.assertEqual(self.reg.read_bytes(), before)
        self.assertEqual(records(self.root), [])


class WriteTest(Managed):

    def test_failed_replace_leaves_registry_and_no_temp_file(self):
        import _model_export
        from gen_test_records import build_plan
        edit(bp_path(self.root), lambda b: b["capabilities"][0].update(name="改名"))
        before = self.reg.read_bytes()
        with mock.patch.object(_model_export.os, "replace", side_effect=OSError("注入的故障")):
            with self.assertRaises(OSError):
                _model_export.export(self.root, build_plan)
        self.assertEqual(self.reg.read_bytes(), before)
        self.assertEqual(list(self.reg.parent.glob(".registry.json*")), [])

    def test_gen_recovers_when_records_were_rewritten_but_not_exported(self):
        """上一次写完纪录档、还没重新产生 registry 就中断：gen 自己要能补上。"""
        self.assertEqual(finish(self.root).returncode, 0)
        path = self.root / RECORD
        path.write_text(path.read_text(encoding="utf-8") + "半截\n", encoding="utf-8")
        self.assertIsNotNone(codec.registry_drift(self.root))
        res = dn.run(GEN, "--root", self.root)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIsNone(codec.registry_drift(self.root))


class CodeStabilityTest(Managed):

    def caps(self, blueprint: dict) -> list[dict]:
        return blueprint["capabilities"]

    def test_b3_swapped_codes(self):
        def swap(b):
            first, second = self.caps(b)
            first["code"], second["code"] = second["code"], first["code"]
        edit(bp_path(self.root), swap)
        self.assert_export_refused("id")
        self.assert_gate_blocks()

    def test_changed_id_group_or_dropped_code(self):
        original = bp_path(self.root).read_bytes()

        def regroup(b):
            b["code_groups"].append({"code": "NEW", "name": "new"})
            self.caps(b)[0]["group"] = "NEW"
        for needle, change in (
                ("id", lambda b: self.caps(b)[0].update(id="CAP-RENAMED")),
                ("group", regroup),
                ("消失", lambda b: self.caps(b).pop(0))):
            with self.subTest(needle=needle):
                bp_path(self.root).write_bytes(original)
                edit(bp_path(self.root), change)
                self.assert_export_refused(needle)

    def test_retired_code_may_disappear(self):
        edit(led_path(self.root), lambda d: d.update(retired_caps=[{"code": CODE}]))
        edit(bp_path(self.root), lambda b: self.caps(b).pop(0))
        res = export(self.root)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_hand_added_capability_is_not_silently_dropped(self):
        edit(self.reg, lambda r: r["modules"][0]["caps"].append(
            {"name": "偷加", "domain": "X", "code": "NOTES.CORE.X.09"}))
        self.assert_export_refused("NOTES.CORE.X.09")

    def test_missing_registry_falls_back_to_the_ledger(self):
        self.assertEqual(build(self.root).returncode, 0)  # 账本里要有 capability_model
        self.reg.unlink()
        edit(bp_path(self.root), lambda b: self.caps(b)[0].update(code="NOTES.CORE.STORE.09"))
        self.assert_export_refused("消失")

    def test_signed_codes_may_not_move(self):
        def sign(ledger):
            ledger.setdefault("history", {}).setdefault("events", []).append({
                "type": "model_sign", "changes": {
                    "target": "blueprint",
                    "capabilities": [{"id": "CAP-NOTES-CORE-STORE-01",
                                      "code": "NOTES.CORE.OLD.01"}]}})
        edit(led_path(self.root), sign)
        self.assert_export_refused("code 永不改")
        self.assertEqual(export(self.root, "--check").returncode, 1)
        self.assertIsNotNone(codec.registry_drift(self.root))


class ExportScopeTest(Managed):

    def test_b7_only_registry_related_problems_block_export(self):
        """state 过期、落点缺、charter_ref 不符、没有规则与立项书，都照常产生。"""
        write(self.root / "governance" / "model" / "state.json", {"schema": "stale"})
        edit(bp_path(self.root), lambda b: b.update(
            charter_ref={"id": "X", "digest": "sha256:0"},
            rules=[{"id": "R1", "title": "t", "checked_by": [{"ref": "test:no/such.py"}]}]))
        res = export(self.root)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(build(self.root).returncode, 0)

    def test_hand_written_test_records_in_blueprint_are_refused(self):
        edit(bp_path(self.root),
             lambda b: b["capabilities"][0].update(test_records=["README.md"]))
        self.assert_export_refused("test_records")

    def test_unmanaged_project_is_refused_and_untouched(self):
        edit(bp_path(self.root), lambda b: b.pop("project"))
        self.assert_export_refused("project")


def drop_project(root):
    edit(bp_path(root), lambda b: b.pop("project"))


def delete_blueprint(root):
    bp_path(root).unlink()


def list_blueprint(root):
    bp_path(root).write_text("[]\n", encoding="utf-8")


class EscapeTest(Managed):
    """复核 1：拿掉 project、删图纸或把图纸写成 []，不能让闸关掉。"""

    def test_marked_registry_without_its_source_is_drift(self):
        for escape in (drop_project, delete_blueprint, list_blueprint):
            with self.subTest(escape=escape.__name__):
                self.setUp()
                edit(self.reg, lambda r: r["modules"][0]["caps"][0]["tests"].append(
                    "tests/unit/test_search.py"))
                escape(self.root)
                self.assert_gate_blocks()
                before = self.reg.read_bytes()
                res = dn.run(GEN, "--root", self.root, "--update-registry")
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                res = finish(self.root)
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                self.assertIn("[FAIL] precheck", res.stdout)  # 任何写入之前就停
                self.assertIn("漂移", res.stdout)
                self.assertEqual(self.reg.read_bytes(), before)
                self.assertEqual(records(self.root), [])

    def test_other_registry_file_is_still_rejected(self):
        drop_project(self.root)
        other = self.root / "other.json"
        doc = read(self.reg)
        del doc["_generated"]
        write(other, doc)
        self.assertEqual(build(self.root, "--registry", "other.json").returncode, 2)
        self.assertEqual(dn.run(GEN, "--root", self.root, "--registry", other).returncode, 1)

    def test_unreadable_marked_registry_fails_closed(self):
        drop_project(self.root)
        text = self.reg.read_text(encoding="utf-8")
        self.reg.write_text('{"_generated": null,' + text.lstrip()[1:], encoding="utf-8")
        self.assertIsNotNone(codec.registry_drift(self.root))
        self.assertEqual(build(self.root).returncode, 2)

    def test_m10_leaves_a_marked_registry_alone(self):
        from upgrade import _test_record_alias_changes
        drop_project(self.root)
        edit(self.reg, lambda r: r["modules"][0]["caps"][0].update(test_records=["README.md"]))
        (self.root / "README.md").write_text("x\n", encoding="utf-8")
        (self.root / RECORD).parent.mkdir(parents=True, exist_ok=True)
        (self.root / RECORD).write_text("x\n", encoding="utf-8")
        self.assertEqual(_test_record_alias_changes(self.root), [])


class DetachTest(Managed):
    """退出图纸管理只有一条路：export-registry --detach，记一笔决策事件。"""

    def detach(self, *args):
        return export(self.root, "--detach", *args)

    def snapshot(self):
        return [p.read_bytes() for p in (self.reg, bp_path(self.root), led_path(self.root))]

    def test_needs_approver_and_reference(self):
        before = self.snapshot()
        for args in ((), ("--approved-by", "owner"), ("--approval-ref", "item:1#e2")):
            with self.subTest(args=args):
                res = self.detach(*args)
                self.assertEqual(res.returncode, 2)
                self.assertIn("要同时给 --approved-by 与 --approval-ref", res.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_refused_while_drifted(self):
        edit(self.reg, lambda r: r["modules"][0]["caps"][0].update(name="偷改"))
        before = self.snapshot()
        res = self.detach("--approved-by", "owner", "--approval-ref", "item:1#e2")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_detach_records_the_decision_and_opens_the_gate(self):
        self.assertEqual(build(self.root).returncode, 0)
        events = len(read(led_path(self.root))["history"]["events"])
        res = self.detach("--approved-by", "owner", "--approval-ref", "item:1#e2")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertNotIn("_generated", read(self.reg))
        self.assertNotIn("project", read(bp_path(self.root)))
        history = read(led_path(self.root))["history"]["events"]
        self.assertEqual(len(history), events + 1)
        self.assertEqual(history[-1]["type"], "registry_detach")
        self.assertEqual(history[-1]["changes"]["approved_by"], "owner")
        self.assertEqual(history[-1]["changes"]["approval_ref"], "item:1#e2")
        self.assertIsNone(codec.registry_drift(self.root))
        edit(self.reg, lambda r: r["modules"][0]["caps"][0].update(name="手写改名"))
        self.assertEqual(build(self.root).returncode, 0)
        rc, fails, out = dn.verify(self.root)
        self.assertEqual((rc, fails), (0, []), out)

    def test_failed_detach_changes_nothing(self):
        import _model_export
        self.assertEqual(build(self.root).returncode, 0)
        before = self.snapshot()
        with mock.patch("ledger_io.sync_board", side_effect=RuntimeError("看板坏了")):
            with self.assertRaises(Exception):
                _model_export.detach(self.root, "owner", "item:1#e2")
        self.assertEqual(self.snapshot(), before)


class NameGuardTest(Managed):
    """复核 2：没有 id_map 可比时，code 与名称的对应不得改。"""

    def swap(self):
        def change(b):
            first, second = b["capabilities"]
            first["code"], second["code"] = second["code"], first["code"]
        edit(bp_path(self.root), change)

    def test_swap_after_deleting_registry(self):
        self.assertEqual(build(self.root).returncode, 0)
        self.reg.unlink()
        self.swap()
        self.assert_export_refused("名称")

    def test_swap_after_removing_marker(self):
        edit(self.reg, lambda r: r.pop("_generated"))
        self.swap()
        self.assert_export_refused("名称")

    def test_rename_with_id_map_is_allowed(self):
        edit(bp_path(self.root), lambda b: b["capabilities"][0].update(name="正常改名"))
        res = export(self.root)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


class RetiredCodeTest(Managed):
    """复核 3：退役的 code 永不再用。"""

    def test_retired_code_cannot_be_given_to_a_new_capability(self):
        edit(led_path(self.root), lambda d: d.update(retired_caps=[{"code": CODE}]))
        edit(bp_path(self.root), lambda b: b["capabilities"].pop(0))
        self.assertEqual(export(self.root).returncode, 0)
        edit(bp_path(self.root), lambda b: b["capabilities"].append(
            {"id": "CAP-NEW", "code": CODE, "group": "CORE", "domain": "STORE",
             "name": "新能力", "source_ref": "unsourced"}))
        self.assert_export_refused("退役")

    def test_gate_blocks_a_present_retired_code(self):
        edit(led_path(self.root), lambda d: d.update(retired_caps=[{"code": CODE}]))
        self.assertEqual(build(self.root).returncode, 2)


class ExportLockTest(Managed):
    """复核 4：export 与 sign、ledger_decide、upgrade 用同一把写入锁。"""

    def held(self):
        handle = (self.root / ".ledger-write.lock").open("a+")
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        self.addCleanup(handle.close)

    def test_export_and_gen_refuse_while_locked(self):
        edit(bp_path(self.root), lambda b: b["capabilities"][0].update(name="改名"))
        before = self.reg.read_bytes()
        self.held()
        self.assertEqual(export(self.root).returncode, 3)
        self.assertEqual(self.reg.read_bytes(), before)

    def test_gen_write_refuses_while_locked_but_check_does_not(self):
        self.held()
        res = dn.run(GEN, "--root", self.root)
        self.assertEqual(res.returncode, 3, res.stdout + res.stderr)
        self.assertEqual(records(self.root), [])
        self.assertNotEqual(dn.run(GEN, "--root", self.root, "--check").returncode, 3)


class SeparateNameSourceTest(Managed):
    """2c-3：账本与旧 registry 分开比，任一边不符就拒绝。"""

    def test_editing_the_old_registry_does_not_launder_a_swap(self):
        self.assertEqual(build(self.root).returncode, 0)

        def swap(doc, caps):
            first, second = caps(doc)
            first["code"], second["code"] = second["code"], first["code"]
        edit(bp_path(self.root), lambda b: swap(b, lambda d: d["capabilities"]))

        def strip_and_swap(r):
            r.pop("_generated")
            swap(r, lambda d: d["modules"][0]["caps"])
        edit(self.reg, strip_and_swap)
        self.assert_export_refused("名称")


def lifecycle(root: Path, action: str, code: str):
    return dn.run(dn.script("lifecycle.py"), "--target", root, action, "--code", code,
                  "--reason", "r")


class RetireHistoryTest(Managed):
    """2c-4：retire 过的 code 不得再用；restore 只允许原 id 回来。"""

    def retire_and_remove(self):
        self.assertEqual(lifecycle(self.root, "retire", CODE).returncode, 0)
        self.original = read(bp_path(self.root))["capabilities"][0]
        edit(bp_path(self.root), lambda b: b["capabilities"].pop(0))
        res = export(self.root)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def add(self, cap: dict):
        edit(bp_path(self.root), lambda b: b["capabilities"].insert(0, cap))

    def newcomer(self):
        return {**self.original, "id": "CAP-NEW", "name": "新能力", "tests": []}

    def test_restore_does_not_free_the_code_for_someone_else(self):
        self.retire_and_remove()
        self.assertEqual(lifecycle(self.root, "restore", CODE).returncode, 0)
        self.add(self.newcomer())
        self.assert_export_refused("退役")
        self.assertEqual(build(self.root).returncode, 2)

    def test_original_capability_may_come_back(self):
        self.retire_and_remove()
        self.assertEqual(lifecycle(self.root, "restore", CODE).returncode, 0)
        self.add(self.original)
        res = export(self.root)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(build(self.root).returncode, 0)

    def test_emptying_retired_caps_by_hand_does_not_unretire(self):
        self.retire_and_remove()
        edit(led_path(self.root), lambda d: d.update(retired_caps=[]))
        self.add(self.newcomer())
        self.assert_export_refused("退役")

    def test_without_restore_even_the_original_stays_retired(self):
        self.retire_and_remove()
        edit(led_path(self.root), lambda d: d.update(retired_caps=[]))
        self.add(self.original)
        self.assert_export_refused("已登记退役")

    def test_old_log_without_id_still_blocks_reuse(self):
        self.retire_and_remove()
        self.assertEqual(lifecycle(self.root, "restore", CODE).returncode, 0)

        def legacy(d):
            for row in d["lifecycle"]["log"]:
                row.pop("code", None)
                row.pop("capability_id", None)
        edit(led_path(self.root), legacy)
        self.add(self.newcomer())
        self.assert_export_refused("退役")


class DetachFlagTest(Managed):
    """2c-5／2c-7：--detach 与 --check 不得同用；detach 取写入锁。"""

    ARGS = ("--detach", "--approved-by", "owner", "--approval-ref", "item:1#e2")

    def snapshot(self):
        return [p.read_bytes() for p in (self.reg, bp_path(self.root), led_path(self.root))]

    def test_detach_with_check_is_a_usage_error(self):
        before = self.snapshot()
        res = export(self.root, "--check", *self.ARGS)
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_detach_refuses_while_locked(self):
        before = self.snapshot()
        with (self.root / ".ledger-write.lock").open("a+") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            res = export(self.root, *self.ARGS)
        self.assertEqual(res.returncode, 3, res.stdout + res.stderr)
        self.assertEqual(self.snapshot(), before)


class FailClosedTest(Managed):
    """复核 6：两处原本没有测试守住的判断。"""

    def test_unreadable_blueprint_counts_as_managed(self):
        bp_path(self.root).write_text("{", encoding="utf-8")
        self.assertTrue(codec.managed_by_blueprint(self.root))

    def test_gen_reports_an_export_refusal(self):
        import _model_export
        import gen_test_records
        self.assertEqual(finish(self.root).returncode, 0)  # 先有测试报告
        refused = _model_export.Refused(["故意拒绝"])
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(_model_export, "export", side_effect=refused), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = gen_test_records.main(["--root", str(self.root)])
        self.assertEqual(rc, 1, out.getvalue() + err.getvalue())
        self.assertIn("故意拒绝", out.getvalue())


class FormatTest(unittest.TestCase):
    """_model_format 认得新字段，圖紙有 project 时能力必须有 code／group／domain。"""

    def errors(self, mutate=lambda b: None) -> str:
        import _model_base
        import _model_format as fmt
        charter = {"schema": "model-charter/1", "id": "G", "title": "t", "problem": "p",
                   "scope": {"in": ["a"], "out": ["b"]},
                   "success_criteria": [{"id": "C1", "metric": "m", "target": "1",
                                         "how_to_measure": "h"}],
                   "abandon_condition": ["x"]}
        blueprint = {
            "schema": "model-blueprint/1", "id": "B", "version": 1,
            "charter_ref": {"id": "G", "digest": _model_base.digest(charter)},
            "project": {"code": "DEMO", "slug": "demo", "governance_gate": False},
            "code_groups": [{"code": "CORE", "name": "核心", "src": ["src/"],
                             "extra": {"owner": "甲"}}],
            "capabilities": [{
                "id": "CAP-A", "code": "DEMO.CORE.A.01", "group": "CORE", "domain": "A",
                "name": "圖紙名", "registry_name": "清单名", "source_ref": "unsourced",
                "hints": ["a"], "committed": True, "target_level": "L3",
                "depends_on": ["DEMO.CORE.B.02"], "extra": {"contract": ["x"]}}],
            "modules": [{"id": "M", "name": "m", "realizes": ["CAP-A"]}],
            "rules": [{"id": "R", "title": "t", "checked_by": [{"ref": "script:x.py"}]}],
        }
        mutate(blueprint)
        return "\n".join(fmt.blueprint_errors(charter, blueprint)[0])

    def test_new_fields_are_accepted(self):
        self.assertEqual(self.errors(), "")

    def test_code_group_domain_required_with_project(self):
        for key in ("code", "group", "domain"):
            with self.subTest(key=key):
                self.assertIn(f"缺 {key}", self.errors(lambda b: b["capabilities"][0].pop(key)))

    def test_not_required_without_project(self):
        def plain(b):
            del b["project"], b["code_groups"]
            for key in ("group", "domain", "code"):
                del b["capabilities"][0][key]
        self.assertEqual(self.errors(plain), "")


class CoreCheckTest(Managed):

    def test_model_core_check_reports_drift(self):
        import _model_base
        model = self.root / "governance" / "model"
        charter = {"schema": "model-charter/1", "id": "G", "title": "t", "problem": "p",
                   "scope": {"in": ["a"], "out": ["b"]},
                   "success_criteria": [{"id": "C1", "metric": "m", "target": "1",
                                         "how_to_measure": "h"}],
                   "abandon_condition": ["x"]}
        write(model / "charter.json", charter)

        def complete(b):
            b.update(id="B", version=1,
                     charter_ref={"id": "G", "digest": _model_base.digest(charter)},
                     modules=[{"id": "M", "name": "m"}],
                     rules=[{"id": "R", "title": "t",
                             "checked_by": [{"ref": "script:notes/store.py"}]}])
        edit(bp_path(self.root), complete)
        self.assertEqual(export(self.root).returncode, 0)
        res = dn.run(CORE, "check", "--root", self.root)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        edit(self.reg, lambda r: r["modules"][0]["caps"][0].update(name="偷改"))
        res = dn.run(CORE, "check", "--root", self.root)
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("漂移", res.stdout)


class UpgradeAliasTest(Managed):

    def test_m10_does_not_rewrite_a_generated_registry(self):
        from upgrade import _test_record_alias_changes
        edit(self.reg, lambda r: r["modules"][0]["caps"][0].update(test_records=["README.md"]))
        record = self.root / RECORD
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text("x\n", encoding="utf-8")
        (self.root / "README.md").write_text("旧记录\n", encoding="utf-8")
        self.assertEqual(_test_record_alias_changes(self.root), [])
        bp_path(self.root).unlink()
        self.assertEqual(_test_record_alias_changes(self.root), [])  # 标记还在就不动
        edit(self.reg, lambda r: r.pop("_generated"))
        self.assertTrue(_test_record_alias_changes(self.root))


if __name__ == "__main__":
    unittest.main()
