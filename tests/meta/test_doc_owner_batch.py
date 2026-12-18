"""方案 A：按目录批次批准 owner/role 的执行链与 fail-closed 契约。"""
MODULE_ID = "meta"
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT

SCRIPTS = ROOT / "scripts"
_KEEP: list[tempfile.TemporaryDirectory] = []


def sha16(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def run(script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, text=True)


def tiny() -> Path:
    td = tempfile.TemporaryDirectory()
    root = Path(td.name)
    (root / "governance").mkdir()
    (root / "docs" / "plans").mkdir(parents=True)
    (root / "governance" / "DECISION_LEDGER.json").write_text(json.dumps({
        "ledger_version": "1", "last_updated": "2026-12-03 00:00 HKT",
        "capability_model": {"projects": [], "next_queue": [], "history": {"events": []}},
        "entries": [],
    }), encoding="utf-8")
    (root / "docs" / "plans" / "T_PLAN.md").write_text("# 计划：T\n\n真人在写。\n", encoding="utf-8")
    _KEEP.append(td)
    return root


def derived_tiny() -> Path:
    root = tiny()
    (root / "docs" / "test_records").mkdir()
    p = root / "docs" / "test_records" / "METHOD.TEST.01_TEST_RECORD.md"
    p.write_text("# 测试记录\n\n生成器产物。\n", encoding="utf-8")
    return root


def spec(root: Path, entries: list[dict], batch: str = "A1",
         schema: str = "doc-owner-batch/1") -> Path:
    p = root / "batch.json"
    p.write_text(json.dumps({"schema": schema, "batch": batch, "scope": entries},
                            ensure_ascii=False), encoding="utf-8")
    return p


def approve(root: Path, sp: Path, **kw) -> subprocess.CompletedProcess:
    args = ["batch-owner", "--target", str(root), "--spec-file", str(sp),
            "--signed-by", kw.get("signed_by", "iczrac"),
            "--approved-by", kw.get("approved_by", "iczrac"),
            "--reason", kw.get("reason", "方案 A 人工批准")]
    if kw.get("dry_run"):
        args.append("--dry-run")
    return run("doc_lifecycle.py", *args)


def cover_spec(root: Path, entries: list[dict], batch: str = "C1") -> Path:
    p = root / "cover.json"
    p.write_text(json.dumps({"schema": "doc-cover-batch/1", "batch": batch,
                             "scope": entries}, ensure_ascii=False), encoding="utf-8")
    return p


def cover(root: Path, sp: Path, **kw) -> subprocess.CompletedProcess:
    args = ["batch-cover", "--target", str(root), "--spec-file", str(sp),
            "--signed-by", kw.get("signed_by", "iczrac"),
            "--approved-by", kw.get("approved_by", "iczrac"),
            "--reason", kw.get("reason", "方案 C′ 人工批准覆盖契约")]
    if kw.get("dry_run"):
        args.append("--dry-run")
    return run("doc_lifecycle.py", *args)


def refresh_spec(root: Path, paths: list[str], batch: str = "C1") -> Path:
    p = root / "refresh.json"
    p.write_text(json.dumps({"schema": "doc-derived-refresh/1", "batch": batch,
                             "scope": [{"path": path} for path in paths]},
                            ensure_ascii=False), encoding="utf-8")
    return p


def refresh(root: Path, sp: Path, **kw) -> subprocess.CompletedProcess:
    args = ["batch-refresh", "--target", str(root), "--spec-file", str(sp),
            "--signed-by", kw.get("signed_by", "iczrac"),
            "--approved-by", kw.get("approved_by", "iczrac"),
            "--reason", kw.get("reason", "生成器已重跑，刷新派生摘要")]
    if kw.get("dry_run"):
        args.append("--dry-run")
    return run("doc_lifecycle.py", *args)


def rebind_spec(root: Path, entries: list[dict], batch: str = "A1-rebind") -> Path:
    p = root / "rebind.json"
    p.write_text(json.dumps({"schema": "doc-sourcehash-rebind/1", "batch": batch,
                             "scope": entries}, ensure_ascii=False), encoding="utf-8")
    return p


def rebind(root: Path, sp: Path, **kw) -> subprocess.CompletedProcess:
    args = ["batch-rebind", "--target", str(root), "--spec-file", str(sp),
            "--signed-by", kw.get("signed_by", "iczrac"),
            "--approved-by", kw.get("approved_by", "iczrac"),
            "--reason", kw.get("reason", "已批准正文摘要重绑")]
    if kw.get("dry_run"):
        args.append("--dry-run")
    return run("doc_lifecycle.py", *args)


def ledger(root: Path) -> dict:
    return json.loads((root / "governance" / "DECISION_LEDGER.json").read_text(encoding="utf-8"))


def now_at(path: str) -> str:
    """批次规格是历史批准记录，不改写；旧编号文档已归档时解析到归档位置。"""
    moved = "docs/archive/" + path.removeprefix("docs/")
    return moved if not (ROOT / path).exists() and (ROOT / moved).is_file() else path


class DocOwnerBatchTest(unittest.TestCase):
    ENTRY = {"path": "docs/plans/T_PLAN.md", "owner": "iczrac",
             "role": "writer", "stale_after": "2027-06-03"}

    def test_missing_signature_reason_or_approver_is_rejected(self):
        root = tiny()
        sp = spec(root, [dict(self.ENTRY)])
        for kw in ({"signed_by": ""}, {"approved_by": ""}, {"reason": ""}):
            proc = approve(root, sp, **kw)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(json.loads(proc.stdout)["status"], "error")

    def test_bad_schema_and_trust_fields_fail_closed(self):
        root = tiny()
        bad = spec(root, [dict(self.ENTRY)], schema="doc-owner-batch/9")
        self.assertEqual(json.loads(approve(root, bad).stdout)["status"], "error")
        for field in ("status", "verified", "source_hash", "covers", "generated_from"):
            entry = dict(self.ENTRY, **{field: "current"})
            proc = approve(root, spec(root, [entry]))
            self.assertEqual(json.loads(proc.stdout)["status"], error_status := "error", field)

    def test_placeholder_owner_role_and_date_are_rejected(self):
        root = tiny()
        for field, value in (("owner", "<!-- 待人工填写 -->"), ("role", "  "),
                             ("stale_after", "not-a-date")):
            proc = approve(root, spec(root, [dict(self.ENTRY, **{field: value})]))
            self.assertNotEqual(proc.returncode, 0)

    def test_registers_unregistered_doc_as_draft_only(self):
        root = tiny()
        proc = approve(root, spec(root, [dict(self.ENTRY)]))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        meta = ledger(root)["docs"]["registry"]["docs/plans/T_PLAN.md"]
        self.assertEqual(meta["status"], "draft")
        self.assertEqual(meta["owner"], "iczrac")
        self.assertFalse(meta["verified"])
        self.assertTrue(meta["source_hash"])

    def test_never_writes_current_or_recomputes_source_hash(self):
        root = tiny()
        run("doc_lifecycle.py", "seed", "--target", str(root),
            "--approved-by", "tester", "--json")
        before = ledger(root)["docs"]["registry"]["docs/plans/T_PLAN.md"]
        # 正文手改 → suspect；批次批准必须原样保留 suspect 与登记 hash。
        p = root / "docs" / "plans" / "T_PLAN.md"
        p.write_text(p.read_text(encoding="utf-8") + "手改\n", encoding="utf-8")
        proc = approve(root, spec(root, [dict(self.ENTRY)]))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        meta = ledger(root)["docs"]["registry"]["docs/plans/T_PLAN.md"]
        self.assertEqual(meta["status"], before["status"])
        self.assertEqual(meta["source_hash"], before["source_hash"])
        self.assertEqual(meta["verified"], before["verified"])
        self.assertEqual(meta["owner"], "iczrac")
        check = json.loads(run("doc_lifecycle.py", "check", "--target", str(root),
                               "--json").stdout)
        self.assertTrue(any(i["status"] == "suspect" for i in check["issues"]))

    def test_keeps_covers_already_set_on_registered_doc(self):
        """covers 只由 batch-cover 写：正文提到别的编码，也不得盖掉已定的覆盖契约。"""
        root = tiny()
        run("doc_lifecycle.py", "seed", "--target", str(root),
            "--approved-by", "tester", "--json")
        chosen = {"codes": ["METHOD.GOV.LAYOUT.04"], "decisions": ["D-001"]}
        data = ledger(root)
        data["docs"]["registry"]["docs/plans/T_PLAN.md"]["covers"] = chosen
        (root / "governance" / "DECISION_LEDGER.json").write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8")
        p = root / "docs" / "plans" / "T_PLAN.md"
        p.write_text(p.read_text(encoding="utf-8") + "METHOD.GOV.PANEL.03 D-002\n",
                     encoding="utf-8")
        proc = approve(root, spec(root, [dict(self.ENTRY)]))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        meta = ledger(root)["docs"]["registry"]["docs/plans/T_PLAN.md"]
        self.assertEqual(meta["owner"], "iczrac")
        self.assertEqual(meta["covers"], chosen)

    def test_new_doc_is_registered_with_empty_covers(self):
        """covers 只由 batch-cover 写：新登记的文档即使正文带编码，covers 也为空。"""
        root = tiny()
        p = root / "docs" / "plans" / "T_PLAN.md"
        p.write_text(p.read_text(encoding="utf-8") + "METHOD.GOV.PANEL.03 D-002\n",
                     encoding="utf-8")
        proc = approve(root, spec(root, [dict(self.ENTRY)]))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        meta = ledger(root)["docs"]["registry"][self.ENTRY["path"]]
        self.assertEqual(meta["covers"], {"codes": [], "decisions": []})

    def test_history_event_carries_scope_and_signature(self):
        root = tiny()
        proc = approve(root, spec(root, [dict(self.ENTRY)]))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        events = ledger(root)["history"]["events"]
        ev = events[-1]
        self.assertEqual(ev["type"], "doc_registry_owner_batch")
        self.assertEqual(ev["changes"]["batch"], "A1")
        self.assertEqual(ev["changes"]["signed_by"], "iczrac")
        self.assertEqual(len(ev["changes"]["scope"]), 1)
        self.assertEqual(ev["changes"]["scope"][0]["path"], self.ENTRY["path"])
        self.assertIn("reason", ev["changes"])
        self.assertEqual(ev["changes"]["current_count"], 0)

    def test_dry_run_writes_nothing_and_repeat_is_noop(self):
        root = tiny()
        sp = spec(root, [dict(self.ENTRY)])
        dry = approve(root, sp, dry_run=True)
        self.assertEqual(json.loads(dry.stdout)["status"], "dry-run")
        self.assertNotIn("docs", ledger(root))
        self.assertEqual(approve(root, sp).returncode, 0)
        again = approve(root, sp)
        self.assertEqual(json.loads(again.stdout)["status"], "noop")
        self.assertEqual(len(ledger(root)["history"]["events"]), 1)

    def test_real_repo_batches_are_registered_and_idempotent(self):
        for bid in ("A1-docs-root", "A2-generated", "A3-footprints"):
            sp = ROOT / "tests" / "fixtures" / f"doc-owner-batch-{bid}.json"
            self.assertTrue(sp.is_file(), f"缺少批次规格 {sp}")
            data = json.loads(sp.read_text(encoding="utf-8"))
            self.assertEqual(data["schema"], "doc-owner-batch/1")
            self.assertTrue(data["scope"])
            for item in data["scope"]:
                src = ROOT / now_at(item["path"])
                self.assertTrue(src.is_file(), item["path"])


class DocOwnerBatchV2Test(unittest.TestCase):
    DERIVED = {
        "path": "docs/test_records/METHOD.TEST.01_TEST_RECORD.md",
        "owner": "iczrac", "role": "reader",
        "kind": "derived", "staleness_policy": "source_hash",
    }

    def test_source_hash_policy_fail_closed(self):
        root = derived_tiny()
        bad_entries = (
            dict(self.DERIVED, path="docs/plans/T_PLAN.md", kind="plan"),
            dict(self.DERIVED, stale_after="2027-06-03"),
            dict(self.DERIVED, staleness_policy="calendar"),
        )
        for entry in bad_entries:
            proc = approve(root, spec(root, [entry], schema="doc-owner-batch/2"))
            self.assertNotEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(json.loads(proc.stdout)["status"], "error")

    def test_source_hash_policy_writes_no_date_and_clears_obligation(self):
        root = derived_tiny()
        proc = approve(root, spec(root, [dict(self.DERIVED)], schema="doc-owner-batch/2"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        meta = ledger(root)["docs"]["registry"][self.DERIVED["path"]]
        self.assertEqual(meta["staleness_policy"], "source_hash")
        self.assertIsNone(meta["stale_after"])
        self.assertEqual(meta["status"], "draft")
        check = json.loads(run("doc_lifecycle.py", "check", "--target", str(root),
                               "--json").stdout)
        statuses = {i["status"] for i in check["issues"]
                    if i["path"] == self.DERIVED["path"]}
        self.assertNotIn("obligation_missing", statuses)
        self.assertNotIn("stale_unknown", statuses)

    def test_dry_run_projects_gate_without_writing_ledger(self):
        root = derived_tiny()
        before = json.loads(run("doc_lifecycle.py", "gate", "--target", str(root),
                                "--json").stdout)
        proc = approve(root, spec(root, [dict(self.DERIVED)], schema="doc-owner-batch/2"),
                       dry_run=True)
        out = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(out["status"], "dry-run")
        self.assertNotIn("docs", ledger(root))
        self.assertEqual(before["counts"]["orphan"], 2)
        projected = out["projected_gate"]["counts"]
        self.assertEqual(projected["orphan"], 1)  # 只剩计划文档，派生文档已登记
        self.assertEqual(projected["obligation_missing"], 1)
        self.assertEqual(projected.get("stale_unknown", 0), 0)
        self.assertEqual(len(out["scope_digests"]), 1)
        self.assertTrue(out["scope_digests"][0]["source_hash"])

    def test_real_c1_spec_is_v2_derived_only(self):
        sp = ROOT / "tests" / "fixtures" / "doc-owner-batch-C1-derived.json"
        self.assertTrue(sp.is_file(), f"缺少批次规格 {sp}")
        data = json.loads(sp.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], "doc-owner-batch/2")
        self.assertTrue(data["scope"])
        for item in data["scope"]:
            src = ROOT / item["path"]
            self.assertTrue(src.is_file(), item["path"])
            self.assertEqual(item["kind"], "derived")
            self.assertEqual(item["staleness_policy"], "source_hash")
            self.assertNotIn("stale_after", item)
            self.assertTrue(item["owner"].strip())
            self.assertTrue(item["role"].strip())


class DocCoverBatchTest(unittest.TestCase):
    PATH = "docs/plans/T_PLAN.md"
    ENTRY = {"path": PATH, "codes": ["METHOD.GOV.LAYOUT.04"], "decisions": []}

    def registered(self) -> Path:
        root = tiny()
        proc = run("doc_lifecycle.py", "seed", "--target", str(root),
                   "--approved-by", "tester", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return root

    def test_fail_closed_on_unregistered_bad_code_forbidden_field_and_empty(self):
        root = tiny()
        proc = cover(root, cover_spec(root, [dict(self.ENTRY)]))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("未登记", json.loads(proc.stdout)["reason"])
        registered = self.registered()
        bad_entries = (
            dict(self.ENTRY, codes=["bad-code"]),
            dict(self.ENTRY, owner="iczrac"),
            dict(self.ENTRY, codes=[], decisions=[]),
        )
        for entry in bad_entries:
            proc = cover(registered, cover_spec(registered, [entry]))
            self.assertNotEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(json.loads(proc.stdout)["status"], "error")

    def test_writes_covers_only_and_clears_uncovered(self):
        root = self.registered()
        before = ledger(root)["docs"]["registry"][self.PATH]
        proc = cover(root, cover_spec(root, [dict(self.ENTRY)]))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        meta = ledger(root)["docs"]["registry"][self.PATH]
        self.assertEqual(meta["covers"]["codes"], ["METHOD.GOV.LAYOUT.04"])
        for key in ("owner", "role", "status", "source_hash", "stale_after"):
            self.assertEqual(meta[key], before[key], key)
        check = json.loads(run("doc_lifecycle.py", "check", "--target", str(root),
                               "--json").stdout)
        statuses = {i["status"] for i in check["issues"] if i["path"] == self.PATH}
        self.assertNotIn("uncovered", statuses)

    def test_dry_run_projects_gate_without_writing_ledger(self):
        root = self.registered()
        proc = cover(root, cover_spec(root, [dict(self.ENTRY)]), dry_run=True)
        out = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(out["status"], "dry-run")
        self.assertNotIn("doc_registry_cover_batch",
                         [e["type"] for e in ledger(root)["history"]["events"]])
        self.assertEqual(out["projected_gate"]["counts"].get("uncovered", 0), 0)
        self.assertEqual(len(out["scope_digests"]), 1)

    def test_real_cover_spec_is_four_generated_docs(self):
        sp = ROOT / "tests" / "fixtures" / "doc-cover-batch-C1-generated.json"
        self.assertTrue(sp.is_file(), f"缺少批次规格 {sp}")
        data = json.loads(sp.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], "doc-cover-batch/1")
        self.assertEqual(len(data["scope"]), 4)
        for item in data["scope"]:
            self.assertTrue((ROOT / item["path"]).is_file(), item["path"])
            self.assertTrue(item["path"].startswith(("docs/generated/", "verification/generated/")))
            self.assertTrue(item["codes"] or item["decisions"])

    def test_real_cover_spec_matches_suspect_uncovered_nine(self):
        sp = ROOT / "tests" / "fixtures" / "doc-cover-batch-A1-suspect-uncovered9.json"
        self.assertTrue(sp.is_file(), f"缺少批次规格 {sp}")
        data = json.loads(sp.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], "doc-cover-batch/1")
        self.assertEqual(len(data["scope"]), 9)
        for item in data["scope"]:
            self.assertTrue((ROOT / now_at(item["path"])).is_file(), item["path"])
            self.assertFalse(item["path"].startswith(("docs/generated/", "verification/generated/")))
            self.assertTrue(item["codes"] or item["decisions"])

    def test_real_cover_spec_removes_placeholder_codes(self):
        sp = ROOT / "tests" / "fixtures" / "doc-cover-batch-A1-placeholder10.json"
        self.assertTrue(sp.is_file(), f"缺少批次规格 {sp}")
        data = json.loads(sp.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], "doc-cover-batch/1")
        self.assertEqual(len(data["scope"]), 10)
        prefixes = ("DEMO.", "X.Y.Z.", "MYPROJ.", "NOT.", "FAKE.")
        for item in data["scope"]:
            self.assertTrue((ROOT / now_at(item["path"])).is_file(), item["path"])
            self.assertTrue(item["codes"])
            for code in item["codes"]:
                self.assertTrue(code.startswith("METHOD.GOV."), code)
                self.assertFalse(code.startswith(prefixes), code)
        led = json.loads((ROOT / "governance" / "DECISION_LEDGER.json").read_text(
            encoding="utf-8"))
        reg = led["docs"]["registry"]
        for item in data["scope"]:
            covers = reg[now_at(item["path"])]["covers"]
            self.assertEqual(sorted(covers["codes"]), sorted(item["codes"]), item["path"])
            self.assertEqual(sorted(covers["decisions"]), sorted(item["decisions"]),
                             item["path"])


class DocDerivedRefreshTest(unittest.TestCase):
    PATH = "docs/test_records/METHOD.TEST.01_TEST_RECORD.md"

    def registered_derived(self) -> Path:
        root = derived_tiny()
        entry = {"path": self.PATH, "owner": "iczrac",
                 "role": "reader", "kind": "derived",
                 "staleness_policy": "source_hash"}
        proc = approve(root, spec(root, [entry], schema="doc-owner-batch/2"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return root

    def test_refreshes_only_source_hash_without_suspect_noise(self):
        root = self.registered_derived()
        before = ledger(root)["docs"]["registry"][self.PATH]
        p = root / self.PATH
        p.write_text(p.read_text(encoding="utf-8") + "\n生成器重跑\n", encoding="utf-8")
        # source_hash 型派生文档的漂移归生成器判据，文档门禁不重复报人工 suspect。
        suspicious = json.loads(run("doc_lifecycle.py", "check", "--target", str(root),
                                    "--json").stdout)
        self.assertNotIn("suspect", {i["status"] for i in suspicious["issues"]
                                     if i["path"] == self.PATH})
        proc = refresh(root, refresh_spec(root, [self.PATH]))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        after = ledger(root)["docs"]["registry"][self.PATH]
        self.assertNotEqual(after["source_hash"], before["source_hash"])
        for key in before:
            if key != "source_hash":
                self.assertEqual(after[key], before[key], key)
        checked = json.loads(run("doc_lifecycle.py", "check", "--target", str(root),
                                 "--json").stdout)
        self.assertNotIn("suspect", {i["status"] for i in checked["issues"]
                                     if i["path"] == self.PATH})

    def test_fail_closed_on_non_derived_doc(self):
        root = tiny()
        run("doc_lifecycle.py", "seed", "--target", str(root),
            "--approved-by", "tester", "--json")
        proc = refresh(root, refresh_spec(root, ["docs/plans/T_PLAN.md"]))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("只允许", json.loads(proc.stdout)["reason"])

    def test_real_refresh_spec_matches_c1_derived_scope(self):
        sp = ROOT / "tests" / "fixtures" / "doc-derived-refresh-C1.json"
        owner = ROOT / "tests" / "fixtures" / "doc-owner-batch-C1-derived.json"
        self.assertTrue(sp.is_file(), f"缺少批次规格 {sp}")
        data = json.loads(sp.read_text(encoding="utf-8"))
        expected = json.loads(owner.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], "doc-derived-refresh/1")
        self.assertEqual([i["path"] for i in data["scope"]],
                         [i["path"] for i in expected["scope"]])
        for item in data["scope"]:
            self.assertTrue((ROOT / item["path"]).is_file(), item["path"])


class DocSourceHashRebindTest(unittest.TestCase):
    PATH = "docs/plans/T_PLAN.md"

    def save(self, root: Path, data: dict) -> None:
        (root / "governance" / "DECISION_LEDGER.json").write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def approved_tiny(self) -> Path:
        root = tiny()
        run("doc_lifecycle.py", "seed", "--target", str(root),
            "--approved-by", "tester", "--json")
        entry = {"path": self.PATH, "owner": "iczrac",
                 "role": "writer", "stale_after": "2027-06-03"}
        proc = approve(root, spec(root, [entry]))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = ledger(root)
        data["docs"]["registry"][self.PATH]["source_hash"] = "0000000000000000"
        self.save(root, data)
        return root

    def current_hash(self, root: Path) -> str:
        return sha16((root / self.PATH).read_text(encoding="utf-8"))

    def test_rebinds_only_source_hash_with_approval_proof(self):
        root = self.approved_tiny()
        before = ledger(root)["docs"]["registry"][self.PATH]
        proc = rebind(root, rebind_spec(root, [{"path": self.PATH,
                                                "source_hash": self.current_hash(root)}]))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["status"], "approved")
        after = ledger(root)["docs"]["registry"][self.PATH]
        self.assertEqual(after["source_hash"], self.current_hash(root))
        for key in before:
            if key != "source_hash":
                self.assertEqual(after[key], before[key], key)
        checked = json.loads(run("doc_lifecycle.py", "check", "--target", str(root),
                                 "--json").stdout)
        self.assertNotIn("suspect", {i["status"] for i in checked["issues"]
                                     if i["path"] == self.PATH})

    def test_missing_approval_proof_fails_closed(self):
        root = tiny()
        run("doc_lifecycle.py", "seed", "--target", str(root),
            "--approved-by", "tester", "--json")
        data = ledger(root)
        data["docs"]["registry"][self.PATH]["source_hash"] = "0000000000000000"
        self.save(root, data)
        proc = rebind(root, rebind_spec(root, [{"path": self.PATH,
                                                "source_hash": self.current_hash(root)}]))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("缺少已签名人工批准", json.loads(proc.stdout)["reason"])

    def test_wrong_hash_and_forbidden_fields_fail_closed(self):
        root = self.approved_tiny()
        bad = rebind(root, rebind_spec(root, [{"path": self.PATH,
                                               "source_hash": "1111111111111111"}]))
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("期望摘要与当前正文不一致", json.loads(bad.stdout)["reason"])
        polluted = rebind(root, rebind_spec(root, [
            {"path": self.PATH, "source_hash": self.current_hash(root),
             "status": "current"}]))
        self.assertNotEqual(polluted.returncode, 0)
        self.assertIn("不得携带非重绑字段", json.loads(polluted.stdout)["reason"])

    def test_derived_document_rejected(self):
        root = derived_tiny()
        run("doc_lifecycle.py", "seed", "--target", str(root),
            "--approved-by", "tester", "--json")
        path = "docs/test_records/METHOD.TEST.01_TEST_RECORD.md"
        entry = {"path": path, "owner": "iczrac",
                 "role": "reader", "kind": "derived",
                 "staleness_policy": "source_hash"}
        proc = approve(root, spec(root, [entry], schema="doc-owner-batch/2"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = ledger(root)
        data["docs"]["registry"][path]["source_hash"] = "0000000000000000"
        self.save(root, data)
        digest = sha16((root / path).read_text(encoding="utf-8"))
        proc = rebind(root, rebind_spec(root, [{"path": path, "source_hash": digest}]))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("派生文档请用 batch-refresh", json.loads(proc.stdout)["reason"])

    def test_dry_run_is_read_only_and_second_run_is_noop(self):
        root = self.approved_tiny()
        ledger_path = root / "governance" / "DECISION_LEDGER.json"
        before = ledger_path.read_bytes()
        sp = rebind_spec(root, [{"path": self.PATH,
                                 "source_hash": self.current_hash(root)}])
        dry = rebind(root, sp, dry_run=True)
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        data = json.loads(dry.stdout)
        self.assertEqual(data["status"], "dry-run")
        self.assertEqual(data["projected_gate"]["counts"].get("suspect", 0), 0)
        self.assertEqual(ledger_path.read_bytes(), before)
        first = rebind(root, sp)
        self.assertEqual(json.loads(first.stdout)["status"], "approved")
        again = rebind(root, sp)
        self.assertEqual(json.loads(again.stdout)["status"], "noop")

    def test_real_rebind_spec_matches_approved_a1_scope(self):
        sp = ROOT / "tests" / "fixtures" / "doc-sourcehash-rebind-A1-suspect19.json"
        self.assertTrue(sp.is_file(), f"缺少批次规格 {sp}")
        data = json.loads(sp.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], "doc-sourcehash-rebind/1")
        self.assertEqual(len(data["scope"]), 19)
        led = json.loads((ROOT / "governance" / "DECISION_LEDGER.json").read_text(
            encoding="utf-8"))
        approved = set()
        for event in led["history"]["events"]:
            if event.get("type") != "doc_registry_owner_batch":
                continue
            for item in (event.get("changes") or {}).get("scope") or []:
                if isinstance(item, dict) and item.get("path") and item.get("source_hash"):
                    approved.add((item["path"], item["source_hash"]))
        # 2026-12-17：本規格是一次性重綁定的執行紀錄，只驗「每一筆都在帳本歷史裡被批准過」。
        # 不再要求現行文件內容永遠等於當時的雜湊——那會把文件凍結成不可改，
        # 文件的新鮮度由文件生命週期（source_hash／suspect）負責，不由本測試負責。
        for item in data["scope"]:
            self.assertIn((item["path"], item["source_hash"]), approved, item["path"])


if __name__ == "__main__":
    unittest.main()
