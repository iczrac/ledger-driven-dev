"""簽立項、簽定版、被拒絕不寫入（R2 工作單 3）的契約測試。

簽字只在暫存專案裡做；資料一律虛構。
"""
MODULE_ID = "tooling"

import contextlib
import fcntl
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock

import _downstream as dn
from tooling.test_model_format import (BLUEPRINT, CHARTER, PLANNED, STATE, _blueprint, _charter,
                                       SCRIPT, _Project)
from system_model import digest

LEDGER = "governance/DECISION_LEDGER.json"
APPEND_ONLY = dn.script("ledger_append_only.py")


def _ledger() -> dict:
    return {"ledger_version": "1.0", "entries": [], "history": {"events": []}}


class _Signing(_Project):

    def setUp(self):
        super().setUp()
        self.put(LEDGER, _ledger())
        self.put(CHARTER, _charter())

    def blueprint(self, mutate=None) -> None:
        """寫圖紙並綁定目前的立項摘要。"""
        doc = _blueprint()
        if mutate:
            mutate(doc)
        doc["charter_ref"]["digest"] = digest(self.read(CHARTER))
        self.put(BLUEPRINT, doc)

    def sign(self, target: str, who: str = "owner-x", ref: str = "item:1#e2") -> tuple[int, str]:
        return self.core_sign(target, "--approved-by", who, "--approval-ref", ref)

    def core_sign(self, target: str, *args: str) -> tuple[int, str]:
        res = subprocess.run([sys.executable, str(SCRIPT), "sign", target, "--root",
                              str(self.project), *args], capture_output=True, text=True,
                             cwd=self.project)
        self.assertNotIn("Traceback", res.stdout + res.stderr)
        return res.returncode, res.stdout + res.stderr

    def signed(self, target: str) -> None:
        rc, out = self.sign(target)
        self.assertEqual(rc, 0, out)

    def events(self) -> list:
        return [e for e in self.read(LEDGER)["history"]["events"] if e["type"] == "model_sign"]

    def status(self, *args: str) -> tuple[int, dict, str]:
        rc, report, out = self.report(*args)
        self.assertIn("signatures", report, out)
        return rc, report["signatures"], out

    def snapshot(self) -> dict:
        """帳本與模型檔的 sha256；沒有的檔記 None。"""
        found = {}
        for rel in (LEDGER, CHARTER, BLUEPRINT, STATE):
            path = self.project / rel
            found[rel] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        return found

    def assert_refused(self, result: tuple[int, str], before: dict, *parts: str) -> None:
        rc, out = result
        self.assertNotEqual(rc, 0, out)
        for part in parts:
            self.assertIn(part, out)
        self.assertEqual(self.snapshot(), before, out)

    def approved_version(self):
        rc, out = self.core("state", "--write")
        self.assertEqual(rc, 0, out)
        return self.read(STATE)["approved_version"]


class CharterSignTest(_Signing):

    def test_waiting_then_signed_then_invalidated_then_signed_again(self):
        rc, sig, out = self.status("--stage", "charter")
        self.assertEqual((rc, sig["charter"]["status"]), (0, "待簽"), out)
        self.assertIsNone(sig["charter"]["invalid"])

        self.signed("charter")
        self.assertEqual(len(self.read(LEDGER)["history"]["events"]), 1)
        event = self.events()[0]
        changes = event["changes"]
        self.assertEqual((changes["target"], changes["digest"], changes["approved_by"],
                          changes["approval_ref"]),
                         ("charter", digest(_charter()), "owner-x", "item:1#e2"))
        self.assertTrue(event["ts"])
        self.assertIsNone(event["fingerprint_before"])  # verify 規定首事件沒有前指紋
        rc, sig, out = self.status("--stage", "charter")
        self.assertEqual(sig["charter"]["status"], "已簽", out)
        self.assertEqual(sig["charter"]["digest"], digest(_charter()))

        changed = _charter()
        changed["title"] = "改過"
        self.put(CHARTER, changed)
        rc, sig, out = self.status("--stage", "charter")
        self.assertEqual((rc, sig["charter"]["status"]), (0, "待簽"), out)
        for part in ("立項簽字失效", "owner-x", "item:1#e2", digest(_charter()), digest(changed)):
            self.assertIn(part, sig["charter"]["invalid"])
        rc, text = self.core("check", "--stage", "charter")
        self.assertIn("立項簽字失效", text)

        self.signed("charter")
        rc, sig, out = self.status("--stage", "charter")
        self.assertEqual(sig["charter"]["status"], "已簽", out)
        self.assertEqual(len(self.events()), 2)

    def test_signing_the_same_digest_again_writes_nothing(self):
        self.signed("charter")
        before = self.snapshot()
        rc, out = self.sign("charter", "someone-else", "item:9#e9")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.snapshot(), before)

    def test_going_back_to_an_earlier_signed_content_needs_a_new_signature(self):
        self.signed("charter")
        changed = _charter()
        changed["title"] = "改過"
        self.put(CHARTER, changed)
        self.signed("charter")
        self.put(CHARTER, _charter())
        _, sig, out = self.status("--stage", "charter")
        self.assertEqual(sig["charter"]["status"], "待簽", out)
        self.signed("charter")
        self.assertEqual(len(self.events()), 3)

    def test_an_incomplete_event_is_not_a_signature(self):
        self.signed("charter")
        for key in ("approved_by", "approval_ref"):
            with self.subTest(key=key):
                ledger = self.read(LEDGER)
                saved = ledger["history"]["events"][0]["changes"][key]
                ledger["history"]["events"][0]["changes"][key] = ""
                self.put(LEDGER, ledger)
                _, sig, out = self.status("--stage", "charter")
                self.assertEqual(sig["charter"]["status"], "待簽", out)
                ledger["history"]["events"][0]["changes"][key] = saved
                self.put(LEDGER, ledger)

    def test_a_failing_charter_is_a_draft(self):
        charter = _charter()
        del charter["success_criteria"]
        self.put(CHARTER, charter)
        _, sig, out = self.status("--stage", "charter")
        self.assertEqual(sig["charter"]["status"], "草稿", out)

    def test_handwritten_signature_fields_are_errors(self):
        for key in ("signed", "signed_by", "approval", "approved_by", "approval_ref",
                    "approved_version"):
            for rel in (CHARTER, BLUEPRINT):
                with self.subTest(key=key, rel=rel):
                    self.put(CHARTER, _charter())
                    self.blueprint()
                    doc = self.read(rel)
                    doc[key] = "owner"
                    self.put(rel, doc)
                    if rel == CHARTER:
                        self.blueprint()
                    self.assert_error(self.report(), rel, key, "簽字只認決策帳本")


class BlueprintSignTest(_Signing):

    def test_needs_a_signed_charter_and_counts_versions(self):
        self.blueprint()
        before = self.snapshot()
        self.assert_refused(self.sign("blueprint"), before, "立項", "未簽")

        self.signed("charter")
        _, sig, out = self.status()
        self.assertEqual(sig["blueprint"]["status"], "待簽", out)
        self.assertIsNone(self.approved_version())
        self.signed("blueprint")
        _, sig, out = self.status()
        self.assertEqual((sig["blueprint"]["status"], sig["blueprint"]["version"]),
                         ("已簽", 1), out)
        self.assertEqual(self.approved_version(), 1)

        self.blueprint(lambda b: b["rules"][0].update(title="改過"))
        rc, sig, out = self.status()
        self.assertEqual(sig["blueprint"]["status"], "待簽", out)
        for part in ("定版簽字 v1 失效", "owner-x", "圖紙摘要", sig["blueprint"]["digest"]):
            self.assertIn(part, sig["blueprint"]["invalid"])
        self.assertIsNone(self.approved_version())

        self.signed("blueprint")
        self.assertEqual(self.approved_version(), 2)
        self.assertEqual([e["changes"].get("version") for e in self.events()], [None, 1, 2])

    def test_editing_the_charter_invalidates_the_blueprint_signature(self):
        self.signed("charter")
        self.blueprint()
        self.signed("blueprint")
        changed = _charter()
        changed["title"] = "改過"
        self.put(CHARTER, changed)
        _, sig, out = self.status()
        self.assertNotEqual(sig["blueprint"]["status"], "已簽", out)
        self.assertIn("定版簽字 v1 失效", sig["blueprint"]["invalid"])

    def test_blueprint_cannot_stay_signed_when_the_charter_signature_moved_on(self):
        self.signed("charter")
        self.blueprint()
        self.signed("blueprint")
        changed = _charter()
        changed["title"] = "改過"
        self.put(CHARTER, changed)
        self.signed("charter")
        self.put(CHARTER, _charter())
        self.blueprint()
        _, sig, out = self.status()
        self.assertEqual(sig["blueprint"]["status"], "待簽", out)
        self.assertIn("立項", sig["blueprint"]["invalid"])

    def test_signing_refreshes_a_state_file_that_was_in_step(self):
        self.signed("charter")
        self.blueprint()
        self.assertIsNone(self.approved_version())
        self.signed("blueprint")
        self.assertEqual(self.read(STATE)["approved_version"], 1)
        self.assertEqual(self.report()[0], 0)

    def test_signing_does_not_launder_a_hand_edited_state_file(self):
        self.signed("charter")
        self.blueprint()
        self.approved_version()
        state = self.read(STATE)
        state["capabilities"][0]["progress"] = "已有證據"
        self.put(STATE, state)
        self.signed("blueprint")
        self.assertEqual(self.read(STATE), state)
        self.assert_error(self.report(), STATE, "不一致")


class RefusalWritesNothingTest(_Signing):

    def setUp(self):
        super().setUp()
        self.blueprint()

    def test_missing_approver_or_reference(self):
        self.signed("charter")
        before = self.snapshot()
        for target in ("charter", "blueprint"):
            for who, ref, flag in (("", "item:1", "--approved-by"), ("  ", "item:1", "--approved-by"),
                                   ("me", "", "--approval-ref"), ("me", " ", "--approval-ref")):
                with self.subTest(target=target, who=who, ref=ref):
                    self.assert_refused(self.sign(target, who, ref), before, flag)
            with self.subTest(target=target, omitted="both"):
                self.assert_refused(self.core_sign(target), before, "--approved-by")

    def test_check_failing(self):
        self.signed("charter")
        self.blueprint(lambda b: b["rules"][0].pop("checked_by"))
        before = self.snapshot()
        self.assert_refused(self.sign("blueprint"), before, "checked_by")
        charter = _charter()
        del charter["success_criteria"]
        self.put(CHARTER, charter)
        before = self.snapshot()
        self.assert_refused(self.sign("charter"), before, "success_criteria")

    def test_planned_landing_that_already_exists(self):
        self.signed("charter")
        self.write(PLANNED, "P = 1\n")
        rc, report, out = self.report()
        self.assertEqual(rc, 0, out)
        self.assertTrue(any("早已存在" in w and PLANNED in w for w in report["warnings"]), out)
        before = self.snapshot()
        self.assert_refused(self.sign("blueprint"), before, PLANNED, "RUL-PRICE", "取消 planned")

    def test_no_ledger(self):
        (self.project / LEDGER).unlink()
        before = self.snapshot()
        self.assert_refused(self.sign("charter"), before, "帳本")

    def test_old_format_cannot_be_signed(self):
        (self.project / CHARTER).unlink()
        (self.project / BLUEPRINT).unlink()
        before = self.snapshot()
        self.assert_refused(self.sign("charter"), before, "簽字只用於新格式", "governance/model")


class PlannedAcrossVersionsTest(_Signing):

    def setUp(self):
        super().setUp()
        self.signed("charter")
        self.blueprint()

    def test_landing_built_after_v1_does_not_block_v2(self):
        self.signed("blueprint")
        self.assertEqual(self.events()[-1]["changes"]["planned_landings"], [
            {"rule": "RUL-PRICE", "ref": f"test:{PLANNED}",
             "for": [{"id": "CAP-PRICE", "code": "DEMO.ORDER.PRICE.01"}], "present": False}])
        self.write(PLANNED, "P = 1\n")
        _, report, out = self.report()
        self.assertFalse(any("早已存在" in w for w in report["warnings"]), out)
        self.blueprint(lambda b: b["rules"][0].update(title="改過"))
        _, report, out = self.report()
        self.assertFalse(any("早已存在" in w for w in report["warnings"]), out)
        self.signed("blueprint")
        self.assertIs(self.events()[-1]["changes"]["planned_landings"][0]["present"], True)
        self.blueprint(lambda b: b["rules"][0].update(title="再改"))
        self.signed("blueprint")

    def test_widening_for_on_a_landed_planned_landing_is_refused(self):
        self.signed("blueprint")
        self.write(PLANNED, "P = 1\n")
        self.blueprint(lambda b: b["rules"][1].update({"for": ["CAP-PRICE", "CAP-ORDER"]}))
        before = self.snapshot()
        self.assert_refused(self.sign("blueprint"), before, "RUL-PRICE", "CAP-ORDER", "新檔")

    def test_narrowing_for_is_allowed(self):
        self.blueprint(lambda b: b["rules"][1].update({"for": ["CAP-PRICE", "CAP-ORDER"]}))
        self.signed("blueprint")
        self.write(PLANNED, "P = 1\n")
        self.blueprint()
        self.signed("blueprint")

    def test_a_record_of_another_rule_does_not_release(self):
        self.signed("blueprint")
        self.write(PLANNED, "P = 1\n")
        self.blueprint(lambda b: b["rules"][1].update(id="RUL-OTHER"))
        before = self.snapshot()
        self.assert_refused(self.sign("blueprint"), before, "RUL-OTHER", PLANNED)


class AtomicSignTest(_Signing):
    """寫入鎖內任何一步失敗：帳本、看板、state.json 回到動作前的位元組。"""

    GOOD = "<script>\nconst EMBED = {};\nlet DATA = null;\n</script>\n"

    def setUp(self):
        super().setUp()
        self.blueprint()
        self.signed("charter")
        self.approved_version()
        import board_path
        self.board = board_path.resolve(self.project / "governance")
        self.board.write_text(self.GOOD, encoding="utf-8")

    def everything(self) -> dict:
        """governance/ 下每個檔的 sha256（帳本、看板、模型檔、任何殘留暫存檔）。"""
        return {p.relative_to(self.project).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted((self.project / "governance").rglob("*")) if p.is_file()}

    def assert_nothing_written(self, step: str) -> None:
        before = self.everything()
        rc, out = self.sign("blueprint")
        self.assertEqual(rc, 2, out)
        for part in (step, "沒有寫入任何東西"):
            self.assertIn(part, out)
        self.assertEqual(len(out.strip().splitlines()), 1, out)
        self.assertEqual(self.everything(), before, out)

    def test_board_without_embed_marker(self):
        self.board.write_text("<html></html>\n", encoding="utf-8")
        self.assert_nothing_written("同步看板")

    def test_board_that_is_not_utf8(self):
        self.board.write_bytes(b"\xff\xfe not utf-8")
        self.assert_nothing_written("同步看板")

    def test_read_only_board(self):
        self.board.chmod(0o444)
        self.addCleanup(self.board.chmod, 0o644)
        self.assert_nothing_written("同步看板")

    def test_read_only_model_directory(self):
        model = self.project / "governance" / "model"
        model.chmod(0o555)
        self.addCleanup(model.chmod, 0o755)
        self.assert_nothing_written("state.json")

    def test_replacing_state_json_fails_after_ledger_and_board_were_written(self):
        import _model_signcmd
        real = os.replace
        seen = []

        def replace(src, dst):
            if str(dst).endswith("state.json"):
                seen.append(self.everything())
                raise OSError("disk full")
            return real(src, dst)

        before = self.everything()
        err = io.StringIO()
        with mock.patch("os.replace", replace), contextlib.redirect_stderr(err):
            rc = _model_signcmd.sign(self.project, "blueprint", "owner-x", "item:1")
        self.assertEqual(rc, 2, err.getvalue())
        self.assertNotEqual(seen[0][LEDGER], before[LEDGER])  # 失敗時帳本確實已經寫過
        self.assertEqual(self.everything(), before, err.getvalue())

    def test_a_good_board_and_state_are_both_updated(self):
        self.signed("blueprint")
        self.assertIn("model_sign", self.board.read_text(encoding="utf-8"))
        self.assertEqual(self.read(STATE)["approved_version"], 1)
        self.assertEqual([p for p in self.everything() if p.endswith(".tmp")], [])


class LockTest(_Signing):

    def setUp(self):
        super().setUp()
        self.blueprint()
        self.signed("charter")

    def test_a_held_lock_refuses_with_3_and_writes_nothing(self):
        lock = (self.project / ".ledger-write.lock").open("a+")
        self.addCleanup(lock.close)
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        before = self.snapshot()
        rc, out = self.sign("blueprint")
        self.assertEqual(rc, 3, out)
        self.assertEqual(self.snapshot(), before, out)

    def test_the_gate_is_judged_again_after_the_lock_is_taken(self):
        import _model_signcmd
        import ledger_decide
        real = ledger_decide._acquire
        after_hook = {}

        def acquire(root):  # 預判通過之後、取得鎖之前，模型檔被改掉
            self.blueprint(lambda b: b["rules"][0].pop("checked_by"))
            after_hook.update(self.snapshot())
            return real(root)

        err = io.StringIO()
        with mock.patch.object(ledger_decide, "_acquire", acquire), contextlib.redirect_stderr(err):
            rc = _model_signcmd.sign(self.project, "blueprint", "owner-x", "item:1")
        self.assertEqual(rc, 1, err.getvalue())
        self.assertIn("checked_by", err.getvalue())
        self.assertEqual(self.snapshot(), after_hook)


class CodeIdentityTest(_Signing):
    """code 永不改、永不重用；放行也要比對 code。"""

    CODE = "DEMO.PRICE.01"

    def setUp(self):
        super().setUp()
        self.signed("charter")

    def versioned(self, mutate=None, code: str | None = CODE) -> None:
        def apply(doc):
            if code:
                doc["capabilities"][1]["code"] = code
            else:
                del doc["capabilities"][1]["code"]
            if mutate:
                mutate(doc)
        self.blueprint(apply)

    def sign_v1(self) -> None:
        self.versioned()
        self.signed("blueprint")
        self.write(PLANNED, "P = 1\n")

    def refused(self, *parts: str) -> None:
        before = self.snapshot()
        self.assert_refused(self.sign("blueprint"), before, *parts)

    @staticmethod
    def rename(doc: dict, old: str, new: str) -> None:
        text = json.dumps(doc).replace(f'"{old}"', f'"{new}"')
        doc.clear()
        doc.update(json.loads(text))

    def test_the_event_records_id_and_code(self):
        self.sign_v1()
        changes = self.events()[-1]["changes"]
        self.assertEqual(changes["planned_landings"][0]["for"],
                         [{"id": "CAP-PRICE", "code": self.CODE}])
        self.assertIn({"id": "CAP-PRICE", "code": self.CODE}, changes["capabilities"])

    def test_keeping_the_id_and_swapping_the_code_is_refused(self):
        self.sign_v1()
        self.versioned(lambda b: b["capabilities"][1].update(name="別的能力"), "DEMO.OTHER.01")
        self.refused("CAP-PRICE", self.CODE, "DEMO.OTHER.01")

    def test_renaming_the_old_capability_and_taking_its_id_is_refused(self):
        self.sign_v1()

        def swap(doc):
            old = dict(doc["capabilities"][1], id="CAP-PRICE-OLD")
            doc["capabilities"][1].update(name="別的能力", code="DEMO.OTHER.01")
            doc["capabilities"].append(old)
        self.versioned(swap)
        self.refused("CAP-PRICE", self.CODE)

    def test_a_code_may_not_be_dropped(self):
        self.sign_v1()
        self.versioned(code=None)
        self.refused("缺 code", "CAP-PRICE")

    def test_a_capability_without_planned_landings_keeps_its_code_too(self):
        self.sign_v1()
        self.versioned(lambda b: b["capabilities"][0].update(code="DEMO.ORDER.NEW.02"))
        self.refused("CAP-ORDER", "DEMO.ORDER.NEW.02")

    def test_a_code_may_not_move_to_another_id(self):
        self.sign_v1()
        self.versioned(lambda b: self.rename(b, "CAP-PRICE", "CAP-PRICE-2"))
        self.refused(self.CODE, "CAP-PRICE-2", "不得改給")

    def test_every_signed_version_counts_not_only_the_latest(self):
        self.sign_v1()

        def drop(doc):
            doc["capabilities"].pop(1)
            doc["rules"].pop(1)
            doc["modules"][0]["realizes"] = ["CAP-ORDER"]
        self.versioned(drop, None)
        self.signed("blueprint")
        self.versioned(code="DEMO.OTHER.01")
        self.refused("CAP-PRICE", self.CODE)

    def test_without_a_code_even_v1_is_refused_and_every_missing_one_is_listed(self):
        def strip(doc):
            for cap in doc["capabilities"]:
                del cap["code"]
        self.blueprint(strip)
        self.refused("缺 code", "CAP-ORDER", "CAP-PRICE", "工作單 4", "對照表")
        self.versioned(code=None)  # 複核者的原始攻擊起點：只有 CAP-PRICE 沒有 code
        self.refused("缺 code", "CAP-PRICE")
        self.assertEqual([e for e in self.events() if e["changes"]["target"] == "blueprint"], [])

    def test_check_and_state_still_accept_a_missing_code(self):
        self.versioned(code=None)
        rc, _, out = self.report()
        self.assertEqual(rc, 0, out)
        rc, out = self.core("state")
        self.assertEqual(rc, 0, out)

    def test_same_code_may_be_renamed_after_the_planned_file_lands(self):
        self.sign_v1()
        self.versioned(lambda b: b["capabilities"][1].update(name="改過的名稱"))
        self.signed("blueprint")
        self.assertEqual(self.events()[-1]["changes"]["version"], 2)


class ReleaseCodeTest(unittest.TestCase):

    def test_release_needs_exactly_the_recorded_code(self):
        import _model_sign
        checks = [{"rule": "R", "ref": "test:t.py", "planned": True, "present": True}]
        for recorded, now, blocked in (("X", "X", 0), (None, "Y", 1), ("X", "Y", 1),
                                       ("X", None, 1)):
            with self.subTest(recorded=recorded, now=now):
                blueprint = {"rules": [{"id": "R", "for": ["A"]}],
                             "capabilities": [{"id": "A", **({"code": now} if now else {})}]}
                history = [{"planned_landings": [{"rule": "R", "ref": "test:t.py", "present": False,
                                                  "for": [{"id": "A", "code": recorded}]}]}]
                self.assertEqual(
                    len(_model_sign.blocked_planned(blueprint, checks, history)), blocked)


class SameRefTest(_Signing):

    def test_moving_a_planned_landing_to_another_existing_file_is_refused(self):
        self.signed("charter")
        self.blueprint()
        self.signed("blueprint")
        self.write("tests/test_other.py", "O = 1\n")
        self.blueprint(lambda b: b["rules"][1]["checked_by"][0].update(ref="test:tests/test_other.py"))
        before = self.snapshot()
        self.assert_refused(self.sign("blueprint"), before, "RUL-PRICE", "tests/test_other.py")


class ReleaseRecordTest(unittest.TestCase):
    """放行只看「當時不存在」的那筆記錄；檔案已在時寫下的記錄不能當依據。"""

    def test_a_record_made_while_the_file_existed_does_not_release(self):
        import _model_sign
        blueprint = {"rules": [{"id": "R", "for": ["A"]}], "capabilities": [{"id": "A", "code": "X"}]}
        checks = [{"rule": "R", "ref": "test:t.py", "planned": True, "present": True}]
        for present, blocked in ((True, 1), (False, 0)):
            history = [{"planned_landings": [
                {"rule": "R", "ref": "test:t.py", "for": [{"id": "A", "code": "X"}],
                 "present": present}]}]
            self.assertEqual(len(_model_sign.blocked_planned(blueprint, checks, history)), blocked)


class ShippedExampleSigningTest(_Signing):
    """驗收 A：附的範例（複製到暫存專案）可以一路簽到定版。"""

    def test_the_example_can_be_signed_to_v1(self):
        for rel in ("tests/test_order.py", "src/order.py"):  # 驗收 A 是全新專案
            (self.project / rel).unlink()
        shutil.copytree(dn.ROOT / "examples" / "r2-demo", self.project, dirs_exist_ok=True)
        self.put(LEDGER, _ledger())
        self.signed("charter")
        self.signed("blueprint")
        _, sig, out = self.status()
        self.assertEqual((sig["blueprint"]["status"], sig["blueprint"]["version"]), ("已簽", 1), out)


class AppendOnlyTest(_Signing):

    def setUp(self):
        super().setUp()
        self.blueprint()
        dn.git(self.project, "init", "-q")
        self.commit("base")

    def commit(self, message: str) -> None:
        dn.git(self.project, "add", "-A")
        dn.git(self.project, "commit", "-qm", message)

    def guard(self) -> tuple[int, str]:
        res = dn.run(APPEND_ONLY, "--root", self.project)
        return res.returncode, res.stdout + res.stderr

    def sign_both(self) -> None:
        self.signed("charter")
        self.signed("blueprint")

    def edit(self, mutate) -> None:
        ledger = self.read(LEDGER)
        mutate(ledger["history"]["events"])
        self.put(LEDGER, ledger)

    def test_signing_passes_before_and_after_commit(self):
        self.sign_both()
        rc, out = self.guard()
        self.assertEqual(rc, 0, out)
        self.commit("signed")
        rc, out = self.guard()
        self.assertEqual(rc, 0, out)

    def test_editing_a_committed_signature_is_caught(self):
        self.sign_both()
        self.commit("signed")
        original = self.read(LEDGER)
        for key, value in (("digest", "sha256:" + "0" * 64), ("approved_by", "intruder"),
                           ("approval_ref", "item:404"), ("version", 7),
                           ("planned_landings", [])):
            with self.subTest(key=key):
                self.edit(lambda events: events[-1]["changes"].update({key: value}))
                rc, out = self.guard()
                self.assertEqual(rc, 1, out)
                self.assertIn("被改写", out)
                self.put(LEDGER, original)

    def test_malformed_new_signature_events_are_caught(self):
        self.sign_both()
        original = self.read(LEDGER)
        for key, value in (("approved_by", ""), ("approval_ref", " "), ("digest", "x"),
                           ("target", "other"), ("version", 0), ("planned_landings", None),
                           ("capabilities", None)):
            with self.subTest(key=key):
                self.edit(lambda events: events[-1]["changes"].update({key: value}))
                rc, out = self.guard()
                self.assertEqual(rc, 1, out)
                self.assertIn("签字事件", out)
                self.put(LEDGER, original)

    def test_a_new_blueprint_version_must_go_up(self):
        self.sign_both()
        self.commit("v1")
        self.blueprint(lambda b: b["rules"][0].update(title="改過"))
        self.signed("blueprint")
        self.assertEqual(self.guard()[0], 0)
        self.edit(lambda events: events[-1]["changes"].update(version=1))
        rc, out = self.guard()
        self.assertEqual(rc, 1, out)
        self.assertIn("须大于 1", out)

    def test_a_merge_tells_signatures_apart_by_digest(self):
        import ledger_append_only as guard
        self.signed("charter")
        first = self.read(LEDGER)
        changed = _charter()
        changed["title"] = "另一邊"
        self.put(CHARTER, changed)
        self.put(LEDGER, _ledger())
        self.signed("charter")
        second = self.read(LEDGER)
        problems = guard.compare_merge(_ledger(), [first, second], first, None, None, label="合并")
        self.assertTrue(any(digest(changed) in p for p in problems), problems)

    def test_a_merge_may_not_drop_a_signature(self):
        import ledger_append_only as guard
        self.signed("charter")
        signed = self.read(LEDGER)
        base, other = _ledger(), _ledger()
        problems = guard.compare_merge(base, [other, signed], other, None, None, label="合并")
        self.assertTrue(any("sign" in p for p in problems), problems)
        twice = guard.compare_merge(base, [signed, signed], signed, None, None, label="合并")
        self.assertEqual(twice, [])


class VerifyAfterSigningTest(unittest.TestCase):
    """真正 init 出來的下游：簽字後 verify --strict 仍全綠，生成器也能繼續跑。"""

    def test_verify_stays_green_after_signing(self):
        root = dn.planned_project()
        self.assertEqual(dn.generate(root).returncode, 0)
        model = root / "governance" / "model"
        model.mkdir(parents=True)
        (model / "charter.json").write_text(json.dumps(_charter()), encoding="utf-8")
        res = dn.run(dn.script("model_core.py"), "sign", "charter", "--root", root,
                     "--approved-by", "owner-x", "--approval-ref", "item:1")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        code, fails, out = dn.verify(root)
        self.assertEqual((code, fails), (0, []), out)
        self.assertEqual(dn.generate(root).returncode, 0)
        code, fails, out = dn.verify(root)
        self.assertEqual((code, fails), (0, []), out)


if __name__ == "__main__":
    unittest.main()
