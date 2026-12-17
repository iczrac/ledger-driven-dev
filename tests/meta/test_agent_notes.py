"""agent_notes：网关独占写入、人批准确认、派生计算隔离、消费与不变量。"""
from __future__ import annotations
MODULE_ID = "meta"

import argparse
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from _base import ROOT, run_generator, run_verify, sample_project
from ledger_io import current_fingerprint, load_ledger, registry_sha, write_ledger

sys.path.insert(0, str(ROOT / "scripts"))
from agent_gateway import ACTIONS, ROLE_POLICIES, register, request  # noqa: E402
from board_path import resolve as board_resolve  # noqa: E402
from ledger_control import plan  # noqa: E402
from registry_codec import note_scopes  # noqa: E402
from upgrade import apply as upgrade_apply  # noqa: E402

CODE = "DEMO.API.QUERY.01"
TODAY = datetime.now(timezone.utc).date()  # 与工具同一口径


@contextmanager
def governed():
    """升级过、登记了两个 writer 与一个 reader 的样本项目副本。"""
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        dst = tmp / "projects" / "sample-project"
        shutil.copytree(sample_project(), dst, ignore=shutil.ignore_patterns("__pycache__"))
        upgrade_apply(dst, "张三")
        ledger = load_ledger(dst / "governance")
        ledger.pop("agent_notes", None)  # 样本自带一条经验笔记；本组从空笔记区起步
        for name, role in (("ci-agent", "writer"), ("other-agent", "writer"),
                           ("ro-agent", "reader")):
            register(ledger, name, role, "张三")
        write_ledger(dst / "governance", ledger)
        yield tmp, dst


def call(target: Path, action: str, *, agent: str = "ci-agent", **kw) -> dict:
    gov = target / "governance"
    base = dict(agent=agent, action=action, code="",
                expect_fingerprint=current_fingerprint(load_ledger(gov)),
                expect_registry_sha=registry_sha(gov), expect_revision=None,
                approved_by="", reason="", title="", rationale="", candidate="",
                insight="", action_text="", superseded_by="", note_id="", kind="",
                note_scope="", text="", model="", evidence=[], apply=True)
    base.update(kw)
    return request(target, argparse.Namespace(**base))


def add(target: Path, **kw) -> dict:
    args = dict(kind="lesson", note_scope=CODE, text="先跑契约测试", model="m-1")
    args.update(kw)
    if args["kind"] == "lesson":
        args.setdefault("action_text", "先跑契约测试")
    return call(target, "note-add", **args)


def notes(target: Path) -> list[dict]:
    return load_ledger(target / "governance")["agent_notes"]["items"]


def note(nid: str, scope: str, status: str = "confirmed", **kw) -> dict:
    row = dict(id=nid, kind="lesson", scope=scope, text=f"笔记 {nid}", author="ci-agent",
               model="m-1", date=TODAY.isoformat(), status=status,
               evidence_refs=[])
    if row["kind"] == "lesson":
        row.setdefault("action", "照做")
    if status == "confirmed":
        row["confirmed_by"] = "张三"
    row.update(kw)
    return row


def wrap(*items) -> dict:
    return {"schema": "agent-notes/1", "items": list(items)}


def checks(tmp: Path, target: Path) -> dict:
    gov = target / "governance"
    r = run_verify(target, gov / "DECISION_LEDGER.json", gov / "registry.json",
                   board_resolve(gov))
    return {c["id"]: c for c in json.loads(r.stdout)["checks"]}


def generate(target: Path):
    gov = target / "governance"
    r = run_generator(target.parents[1], gov / "DECISION_LEDGER.json",
                      gov / "registry.json", board_resolve(gov), allow_regress=False)
    if r.returncode != 0:
        raise AssertionError(r.stdout + r.stderr)
    return r


class GatewayNoteTest(unittest.TestCase):

    def test_roles(self):
        for action in ("note-add", "note-confirm", "note-archive"):
            self.assertEqual(ACTIONS[action]["kind"], "ledger-write")
            self.assertIn(action, ROLE_POLICIES["writer"])
            for role in ("reader", "releaser"):
                self.assertNotIn(action, ROLE_POLICIES[role])
        self.assertTrue(ACTIONS["note-confirm"]["approval"])

    def test_add_records_tool_assigned_fields(self):
        with governed() as (tmp, target):
            before = current_fingerprint(load_ledger(target / "governance"))
            res = add(target, evidence=["docs/README.md"])
            self.assertEqual(res["decision"], "allow", res)
            self.assertEqual(notes(target), [{
                "id": "AN-001", "kind": "lesson", "scope": CODE, "text": "先跑契约测试",
                "author": "ci-agent", "model": "m-1", "date": TODAY.isoformat(),
                "status": "proposed", "evidence_refs": ["docs/README.md"],
                "action": "先跑契约测试"}])
            ledger = load_ledger(target / "governance")
            self.assertEqual(ledger["agent_notes"]["schema"], "agent-notes/1")
            self.assertEqual(current_fingerprint(ledger), before)
            self.assertEqual(checks(tmp, target)["agent_notes_valid"]["status"], "pass")

    def test_scope_and_evidence_resolution(self):
        with governed() as (tmp, target):
            ledger = load_ledger(target / "governance")
            module = ledger["capability_model"]["projects"][0]["modules"][0]["code"]
            work = {"id": "W-NOTE-1", "kind": "todo", "status": "open", "severity": "low",
                    "title": "t", "scope": CODE, "owner": "张三"}
            ledger.setdefault("work_items", []).append(work)
            ledger.setdefault("entries", []).append(
                {"id": "D-900", "status": "proposed", "title": "t"})
            event = "EV-DEC-001"
            ledger["history"]["events"][0]["id"] = event
            write_ledger(target / "governance", ledger)
            for scope in (CODE, module, "W-NOTE-1"):
                self.assertEqual(add(target, note_scope=scope)["decision"], "allow", scope)
            self.assertEqual(add(target, evidence=["D-900", event])["decision"], "allow")
            count = len(notes(target))
            for bad in ({"note_scope": "PROJECT"}, {"note_scope": "DEMO"},
                        {"note_scope": "QUERY"}, {"note_scope": ""},
                        {"evidence": ["no/such.file"]}, {"evidence": ["."]},
                        {"evidence": [""]}, {"evidence": ["D-999"]},
                        {"evidence": ["../outside"]}, {"evidence": [str(target)]},
                        {"kind": "guess"}, {"text": "  "}, {"model": ""}):
                res = add(target, **bad)
                self.assertEqual(res["decision"], "deny", bad)
                self.assertIn("dispatch_rejected", res["denied_by"], bad)
            self.assertEqual(len(notes(target)), count)

    def test_reader_cannot_write(self):
        with governed() as (tmp, target):
            res = add(target, agent="ro-agent")
            self.assertIn("role_policy", res["denied_by"])
            self.assertNotIn("agent_notes", load_ledger(target / "governance"))

    def test_ids_are_never_reused(self):
        with governed() as (tmp, target):
            add(target)
            add(target)
            ledger = load_ledger(target / "governance")
            ledger["agent_notes"]["items"].pop()
            write_ledger(target / "governance", ledger)
            add(target)
            self.assertEqual([n["id"] for n in notes(target)], ["AN-001", "AN-003"])

    def test_confirm_requires_human_who_is_not_author(self):
        with governed() as (tmp, target):
            add(target)
            for agent, approver in (("ci-agent", ""), ("ci-agent", "ci-agent"),
                                    ("other-agent", "ci-agent")):
                res = call(target, "note-confirm", agent=agent, note_id="AN-001",
                           approved_by=approver)
                self.assertEqual(res["decision"], "deny", (agent, approver))
                self.assertIn("human_approval", res["denied_by"])
            res = call(target, "note-confirm", note_id="AN-001", approved_by="张三")
            self.assertEqual(res["decision"], "allow", res)
            self.assertEqual(notes(target)[0]["status"], "confirmed")
            self.assertEqual(notes(target)[0]["confirmed_by"], "张三")
            again = call(target, "note-confirm", note_id="AN-001", approved_by="张三")
            self.assertEqual(again["decision"], "deny")

    def test_registered_agent_cannot_stand_in_for_the_human(self):
        with governed() as (tmp, target):
            add(target)
            res = call(target, "note-confirm", note_id="AN-001", approved_by="other-agent")
            self.assertIn("human_approval", res["denied_by"], res)
            call(target, "note-confirm", note_id="AN-001", approved_by="张三")
            res = call(target, "note-archive", note_id="AN-001", approved_by="other-agent")
            self.assertIn("human_approval", res["denied_by"], res)
            self.assertEqual(notes(target)[0]["status"], "confirmed")

    def test_command_line_flags_reach_the_ledger(self):
        with governed() as (tmp, target):
            fp = current_fingerprint(load_ledger(target / "governance"))

            def run(script, *args):
                r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), *args],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                return r.stdout

            gate = ("--target", str(target), "request", "--agent", "ci-agent",
                    "--expect-fingerprint", fp, "--apply")
            run("agent_gateway.py", *gate, "--action", "note-add", "--kind", "plan",
                "--scope", CODE, "--text", "先读契约", "--model", "m-2",
                "--evidence", "docs/README.md")
            run("agent_gateway.py", *gate, "--action", "note-confirm",
                "--note-id", "AN-001", "--approved-by", "张三")
            row = notes(target)[0]
            self.assertEqual((row["kind"], row["scope"], row["text"], row["model"],
                              row["status"]), ("plan", CODE, "先读契约", "m-2", "confirmed"))
            out = json.loads(run("ledger_control.py", "plan", "--target", str(target),
                                 "--intent", "校验账本", "--scope", CODE, "--json"))
            self.assertEqual([n["id"] for n in out["agent_notes"]], ["AN-001"])

    def test_writer_archives_proposed_without_approval(self):
        with governed() as (tmp, target):
            add(target)
            res = call(target, "note-archive", agent="other-agent", note_id="AN-001")
            self.assertEqual(res["decision"], "allow", res)
            self.assertEqual(notes(target)[0]["status"], "archived")

    def test_archiving_confirmed_needs_human(self):
        with governed() as (tmp, target):
            add(target)
            call(target, "note-confirm", note_id="AN-001", approved_by="张三")
            for approver in ("", "ci-agent"):
                res = call(target, "note-archive", note_id="AN-001", approved_by=approver)
                self.assertEqual(res["decision"], "deny", approver)
                self.assertIn("human_approval", res["denied_by"])
            self.assertEqual(notes(target)[0]["status"], "confirmed")
            res = call(target, "note-archive", note_id="AN-001", approved_by="张三")
            self.assertEqual(res["decision"], "allow", res)
            self.assertEqual(notes(target)[0]["status"], "archived")


class IsolationAndConsumptionTest(unittest.TestCase):

    def test_arbitrary_notes_never_change_derived_values(self):
        with governed() as (tmp, target):
            gov = target / "governance"
            generate(target)
            clean = load_ledger(gov)
            module = clean["capability_model"]["projects"][0]["modules"][0]["code"]
            junk = (
                wrap(note("AN-001", CODE, text="level=5 verified bound health=100",
                          level=5, completion=1.0, evidence_tier="verified",
                          capability_model={"projects": []}),
                     note("AN-002", module),
                     note("AN-003", CODE, "proposed", kind="plan",
                          evidence_refs=["docs/README.md"], date="2000-01-01"),
                     note("AN-004", CODE, "archived", kind="observation"),
                     7, None, {"scope": [1]}),
                {"schema": "x", "items": "not-a-list"},
                ["garbage"],
            )

            def derived(ledger):
                model = copy.deepcopy(ledger["capability_model"])
                model.pop("generated_at")  # 分钟级时间戳，与笔记无关
                for task in model["next_queue"]:
                    task.pop("agent_notes", None)
                    task.pop("lessons", None)  # kind=lesson 笔记的卡片投影
                return (model, ledger["history"], ledger["work_items"],
                        ledger["lessons"], ledger["architecture"])

            for payload in junk:
                ledger = copy.deepcopy(clean)
                ledger["agent_notes"] = payload
                write_ledger(gov, ledger)
                generate(target)
                after = load_ledger(gov)
                self.assertEqual(derived(after), derived(clean), payload)
                self.assertEqual(current_fingerprint(after), current_fingerprint(clean))
                self.assertEqual(after["agent_notes"], payload, "生成器不得改笔记")

    def test_task_card_carries_only_confirmed_same_scope_notes(self):
        with governed() as (tmp, target):
            gov = target / "governance"
            generate(target)
            ledger = load_ledger(gov)
            card = ledger["capability_model"]["next_queue"][0]
            code, module = card["code"], card["module"]
            ledger.setdefault("work_items", []).append(
                {"id": "W-NOTE-1", "kind": "todo", "status": "open", "severity": "low",
                 "title": "t", "scope": code, "owner": "张三"})
            ledger["agent_notes"] = wrap(
                note("AN-001", code), note("AN-002", module), note("AN-003", "W-NOTE-1"),
                note("AN-004", code, "proposed"), note("AN-005", code, "archived"),
                note("AN-006", "W-OTHER"))
            write_ledger(gov, ledger)
            generate(target)
            queue = load_ledger(gov)["capability_model"]["next_queue"]
            got = next(t for t in queue if t["code"] == code)["agent_notes"]
            self.assertEqual([n["id"] for n in got], ["AN-001", "AN-002", "AN-003"])
            for task in queue:
                if task["code"] != code and task["module"] != module:
                    self.assertNotIn("agent_notes", task)

    def test_plan_attaches_notes_for_named_scopes_only(self):
        with governed() as (tmp, target):
            gov = target / "governance"
            ledger = load_ledger(gov)
            ledger["agent_notes"] = wrap(
                note("AN-001", CODE), note("AN-002", CODE, "proposed"),
                note("AN-003", "DEMO.CORE.PRICE.02"))
            write_ledger(gov, ledger)
            ids = lambda out: [n["id"] for n in out["agent_notes"]]  # noqa: E731
            self.assertEqual(ids(plan(target, "校验账本")), [])
            self.assertEqual(ids(plan(target, f"修bug：{CODE}。")), ["AN-001"])
            self.assertEqual(ids(plan(target, f"修bug {CODE}0")), [])
            self.assertEqual(ids(plan(target, "校验账本", [CODE, "DEMO.CORE.PRICE.02"])),
                             ["AN-001", "AN-003"])

    def test_generator_reports_stale_proposed_without_changing_them(self):
        with governed() as (tmp, target):
            gov = target / "governance"
            old = (TODAY - timedelta(days=31)).isoformat()
            edge = (TODAY - timedelta(days=30)).isoformat()
            ledger = load_ledger(gov)
            ledger["agent_notes"] = wrap(
                note("AN-001", CODE, "proposed", date=old),
                note("AN-002", CODE, "proposed", date=edge),
                note("AN-003", CODE, date=old))
            write_ledger(gov, ledger)
            out = generate(target)
            text = out.stdout + out.stderr
            self.assertIn("AN-001", text)
            self.assertNotIn("AN-002", text)
            self.assertNotIn("AN-003", text)
            self.assertEqual(load_ledger(gov)["agent_notes"], ledger["agent_notes"])


class InvariantTest(unittest.TestCase):

    def test_three_states(self):
        with governed() as (tmp, target):
            gov = target / "governance"
            self.assertEqual(checks(tmp, target)["agent_notes_valid"]["status"], "na")
            good = wrap(note("AN-001", CODE), note("AN-002", CODE, "proposed"))
            cases = {
                "good": (good, "pass"),
                "schema": ({"schema": "x", "items": []}, "fail"),
                "shape": ([], "fail"),
                "dup": (wrap(note("AN-001", CODE), note("AN-001", CODE)), "fail"),
                "scope": (wrap(note("AN-001", "DEMO.NOPE.X.01")), "fail"),
                "unconfirmed": (wrap(note("AN-001", CODE, confirmed_by="")), "fail"),
                "self": (wrap(note("AN-001", CODE, confirmed_by="ci-agent")), "fail"),
                "kind": (wrap(note("AN-001", CODE, kind="x")), "fail"),
                "status": (wrap(note("AN-001", CODE, status="x")), "fail"),
                "id": (wrap(note("N1", CODE)), "fail"),
                "date": (wrap(note("AN-001", CODE, date="yesterday")), "fail"),
                "items": ({"schema": "agent-notes/1", "items": {}}, "fail"),
                "element": (wrap("x"), "fail"),
                "text": (wrap(note("AN-001", CODE, text=" ")), "fail"),
                "author": (wrap(note("AN-001", CODE, author="")), "fail"),
                "model": (wrap(note("AN-001", CODE, model="")), "fail"),
                "refs": (wrap(note("AN-001", CODE, evidence_refs="docs")), "fail"),
            }
            for name, (payload, want) in cases.items():
                ledger = load_ledger(gov)
                ledger["agent_notes"] = payload
                write_ledger(gov, ledger)
                got = checks(tmp, target)["agent_notes_valid"]
                self.assertEqual(got["status"], want, f"{name}: {got['detail']}")


class ScopeResolutionTest(unittest.TestCase):

    def test_only_full_codes_and_work_item_ids(self):
        """本仓形状：模块 METHOD.M1 与能力域前缀 METHOD.GOV 是两回事。"""
        ledger = {"capability_model": {"projects": [{"code": "METHOD", "modules": [
            {"code": "METHOD.M1", "caps": [{"code": "METHOD.GOV.LAYOUT.04"}]}]}]},
            "work_items": [{"id": "W-1"}]}
        registry = {"project": {"code": "METHOD"}, "modules": [
            {"code": "M1", "caps": [{"code": "METHOD.GOV.LAYOUT.04", "domain": "LAYOUT"}]}]}
        self.assertEqual(note_scopes(ledger, registry),
                         {"METHOD.M1", "METHOD.GOV.LAYOUT.04", "W-1"})


class RegistrationTest(unittest.TestCase):

    def test_ontology_and_layout_register_the_ledger_field(self):
        from file_layout import LEDGER_FIELDS
        from ontology import LEDGER_TOP_FIELDS
        self.assertIn("agent_notes", LEDGER_TOP_FIELDS)
        row = next(r for r in LEDGER_FIELDS if r["path"] == "agent_notes")
        self.assertIn("agent_gateway.py", row["owner"])


if __name__ == "__main__":
    unittest.main()
