"""升级的原子性、写入锁与回滚防护（R2 工作单 4a）。

apply 要么整批写成、要么项目回到原来的字节；rollback 不得盖掉备份之后写进账本的内容。
"""
from __future__ import annotations
MODULE_ID = "meta"

import fcntl
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from _base import ROOT, sample_project

sys.path.insert(0, str(ROOT / "scripts"))
import ledger_io  # noqa: E402
import upgrade  # noqa: E402
from upgrade import apply, rollback  # noqa: E402

LOCK = ".ledger-write.lock"


@contextmanager
def project_copy():
    with tempfile.TemporaryDirectory() as td:
        dst = Path(td) / "projects" / "sample-project"
        shutil.copytree(sample_project(), dst, ignore=shutil.ignore_patterns("__pycache__"))
        yield Path(td), dst


def ledger_of(target: Path) -> dict:
    return ledger_io.load_ledger(target / "governance")


def snapshot(root: Path) -> tuple[dict, set]:
    """项目里的文件字节与目录集合；备份区与锁文件是运行时层，不算。"""
    files, dirs = {}, set()
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if rel.startswith(".ledger-upgrade") or rel == LOCK or "__pycache__" in rel:
            continue
        if p.is_dir():
            dirs.add(rel)
        else:
            files[rel] = p.read_bytes()
    return files, dirs


def write(target: Path, ledger: dict) -> None:
    (target / "governance" / "DECISION_LEDGER.json").write_text(
        json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")


def manifest_path(target: Path, backup: str) -> Path:
    return target / ".ledger-upgrade" / "backups" / backup / "manifest.json"


@contextmanager
def held_lock(target: Path):
    with (target / LOCK).open("a+") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        yield


def cli(*argv: str) -> tuple[int, str]:
    err = StringIO()
    with redirect_stdout(StringIO()), redirect_stderr(err):
        rc = upgrade.main(list(argv))
    return rc, err.getvalue()


def after_call(real, when=lambda *a, **k: True):
    """先照常执行，再抛异常：模拟「写了一部分之后失败」。"""
    def fake(*args, **kwargs):
        out = real(*args, **kwargs)
        if when(*args, **kwargs):
            raise OSError("注入的故障")
        return out
    return fake


class AtomicApplyTest(unittest.TestCase):

    def assert_untouched_after_failure(self, patcher, prepare=None):
        with project_copy() as (tmp, target):
            if prepare:
                prepare(target)
            before = snapshot(target)
            with patcher:
                rc, err = cli("--target", str(target), "apply", "--approved-by", "张三")
            self.assertEqual(rc, 2, err)
            after = snapshot(target)
            self.assertEqual(sorted(set(after[0]) ^ set(before[0])), [])
            self.assertEqual(sorted(k for k in before[0] if before[0][k] != after[0][k]), [])
            self.assertEqual(after[1], before[1])
            self.assertIn("备份", err)

    def test_failure_after_tool_copy(self):
        def is_tool(src, dst):
            return ".ledger-upgrade" not in str(dst)
        self.assert_untouched_after_failure(mock.patch.object(
            upgrade.shutil, "copyfile", after_call(upgrade.shutil.copyfile, is_tool)))

    def test_failure_after_board_skeleton(self):
        def drift(target):
            board = target / "governance" / "sample-project.html"
            board.write_text(board.read_text(encoding="utf-8") + "<!-- 项目私改 -->\n",
                             encoding="utf-8")
            self.assertIn("M6-board-skeleton",
                          [m["id"] for m in upgrade.plan(target)["migrations"]])
        self.assert_untouched_after_failure(mock.patch.object(
            upgrade, "normalize_board", after_call(upgrade.normalize_board)), drift)

    def test_failure_after_asset_install(self):
        """技能安装还会写 .gitignore 与 .ledger-method-repo，两者都不在备份清单里。"""
        def unignore(target):
            (target / ".gitignore").write_text("*.tmp\n", encoding="utf-8")
        self.assert_untouched_after_failure(mock.patch.object(
            upgrade, "install_assets", after_call(upgrade.install_assets)), unignore)

    def test_failure_after_pruning_retired_copy(self):
        rel = ".workbuddy/skills/zz-retired/SKILL.md"

        def retire(target):
            apply(target, "张三")
            (target / rel).parent.mkdir(parents=True)
            (target / rel).write_text("旧技能\n", encoding="utf-8")
            manifest = target / "governance" / "ASSET_MANIFEST.json"
            doc = json.loads(manifest.read_text(encoding="utf-8"))
            doc["files"].append({"path": rel, "sha256": ledger_io.sha256_file(target / rel)})
            manifest.write_text(json.dumps(doc), encoding="utf-8")
            tool = target / "governance" / "verify_ledger.py"
            tool.write_text(tool.read_text(encoding="utf-8") + "# drift\n", encoding="utf-8")
            skill = target / ".workbuddy" / "skills" / "execution" / "SKILL.md"
            skill.write_text(skill.read_text(encoding="utf-8") + "drift\n", encoding="utf-8")
            p = upgrade.plan(target)
            self.assertIn(rel, [r["path"] for r in p["installed"]["retired"]])
            self.assertIn("M7-asset-install", [m["id"] for m in p["migrations"]])

        with project_copy() as (tmp, target):
            retire(target)
            before = snapshot(target)
            with mock.patch.object(upgrade, "write_ledger", side_effect=OSError("注入的故障")):
                rc, err = cli("--target", str(target), "apply", "--approved-by", "张三",
                              "--prune-retired")
            self.assertEqual(rc, 2, err)
            self.assertEqual(snapshot(target), before)

    def test_failure_after_ledger_write(self):
        self.assert_untouched_after_failure(mock.patch.object(
            upgrade, "write_ledger", after_call(upgrade.write_ledger)))

    def test_failure_in_board_sync(self):
        self.assert_untouched_after_failure(mock.patch.object(
            ledger_io, "sync_board", side_effect=RuntimeError("看板同步失败")))

    def test_failure_writing_after_record(self):
        self.assert_untouched_after_failure(mock.patch.object(
            upgrade, "_record_after", side_effect=OSError("磁盘满")))

    def test_failure_during_noop_rebind(self):
        def prepare(target):
            apply(target, "张三")
            d = ledger_of(target)
            d["governance_meta"]["ontology_digest"] = "stale"
            upgrade.write_ledger(target / "governance", d)

        real = upgrade.plan

        def noop(*args, **kwargs):
            return {**real(*args, **kwargs), "noop": True}

        @contextmanager
        def rebind_then_fail():  # 在 prepare 之后才打补丁
            with mock.patch.object(upgrade, "plan", noop), mock.patch.object(
                    upgrade, "write_ledger", after_call(upgrade.write_ledger)):
                yield
        self.assert_untouched_after_failure(rebind_then_fail(), prepare)


class LockTest(unittest.TestCase):

    def test_apply_and_rollback_refuse_while_locked(self):
        with project_copy() as (tmp, target):
            before = snapshot(target)
            with held_lock(target), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    apply(target, "张三")
            self.assertEqual(ctx.exception.code, 3)
            self.assertEqual(snapshot(target), before)
            self.assertFalse((target / ".ledger-upgrade").exists())

            bid = apply(target, "张三")["backup"]
            before = snapshot(target)
            with held_lock(target), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    rollback(target, bid, "李四")
            self.assertEqual(ctx.exception.code, 3)
            self.assertEqual(snapshot(target), before)


    def test_lock_is_held_while_writing(self):
        held = []

        def probe(real):
            def fake(*args, **kwargs):
                with (target / LOCK).open("a+") as fh:
                    try:
                        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        held.append(False)
                    except BlockingIOError:
                        held.append(True)
                return real(*args, **kwargs)
            return fake

        with project_copy() as (tmp, target):
            with mock.patch.object(upgrade, "write_ledger", probe(upgrade.write_ledger)):
                bid = apply(target, "张三")["backup"]
            with mock.patch.object(upgrade.shutil, "copyfile", probe(upgrade.shutil.copyfile)):
                rollback(target, bid, "李四")
            self.assertTrue(held)
            self.assertTrue(all(held))


class RollbackGuardTest(unittest.TestCase):

    def assert_refused(self, mutate, needle: str, drop_after: bool = False):
        with project_copy() as (tmp, target):
            bid = apply(target, "张三")["backup"]
            if drop_after:
                path = manifest_path(target, bid)
                doc = json.loads(path.read_text(encoding="utf-8"))
                doc.pop("after", None)
                path.write_text(json.dumps(doc), encoding="utf-8")
            mutate(target)
            before = snapshot(target)
            with self.assertRaises(ValueError) as ctx:
                rollback(target, bid, "李四")
            self.assertIn(needle, str(ctx.exception))
            self.assertEqual(snapshot(target), before)
            self.assertFalse((manifest_path(target, bid).parent / "rollback-receipt.json").exists())

    @staticmethod
    def edit(change):
        def mutate(target):
            d = ledger_of(target)
            change(d)
            write(target, d)
        return mutate

    def test_refused_after_new_event(self):
        self.assert_refused(self.edit(lambda d: d["history"]["events"].append(
            {"seq": 999, "type": "change"})), "history")

    def test_refused_after_new_entry(self):
        self.assert_refused(self.edit(lambda d: d["entries"].append({"id": "D-999"})), "entries")

    def test_refused_after_agent_note(self):
        self.assert_refused(self.edit(lambda d: d.setdefault(
            "agent_notes", {"items": []})["items"].append({"id": "AN-001"})), "agent_notes")

    def test_refused_after_lesson(self):
        self.assert_refused(self.edit(lambda d: d.setdefault(
            "lessons", {}).setdefault("candidates", []).append({"id": "LC-1"})), "lessons")

    def test_refused_after_work_item(self):
        self.assert_refused(self.edit(lambda d: d.setdefault("work_items", []).append(
            {"id": "WI-1"})), "work_items")

    def test_refused_after_unknown_key(self):
        self.assert_refused(self.edit(lambda d: d.update(brand_new={"a": 1})), "brand_new")

    def test_refused_after_registry_edit(self):
        def mutate(target):
            path = target / "governance" / "registry.json"
            path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        self.assert_refused(mutate, "registry.json")

    def test_refused_when_ledger_unreadable(self):
        def mutate(target):
            (target / "governance" / "DECISION_LEDGER.json").write_text("{", encoding="utf-8")
        self.assert_refused(mutate, "账本")

    def test_refused_when_ledger_has_duplicate_keys(self):
        def mutate(target):
            path = target / "governance" / "DECISION_LEDGER.json"
            text = path.read_text(encoding="utf-8")
            path.write_text('{"entries": [{"id": "D-X"}],' + text.lstrip()[1:], encoding="utf-8")
        self.assert_refused(mutate, "账本")

    def test_without_after_record_compares_with_backup_ledger(self):
        """缺 after 时拿备份账本比；apply 写过账本就一定不同。"""
        self.assert_refused(lambda target: None, "governance_meta", drop_after=True)

    def test_without_after_record_allows_unwritten_ledger(self):
        """apply 中途被杀、账本还没写：和备份一致，仍可回滚。"""
        with project_copy() as (tmp, target):
            path = target / "governance" / "DECISION_LEDGER.json"
            original = path.read_bytes()
            bid = apply(target, "张三")["backup"]
            doc = json.loads(manifest_path(target, bid).read_text(encoding="utf-8"))
            doc.pop("after", None)
            manifest_path(target, bid).write_text(json.dumps(doc), encoding="utf-8")
            path.write_bytes(original)
            rollback(target, bid, "李四")
            self.assertEqual(path.read_bytes(), original)

    def test_derived_keys_do_not_block(self):
        with project_copy() as (tmp, target):
            path = target / "governance" / "DECISION_LEDGER.json"
            original = path.read_bytes()
            bid = apply(target, "张三")["backup"]
            d = ledger_of(target)
            d["last_updated"] = "2099-01-01"
            d["capability_model"]["generated_at"] = "2099-01-01"
            d["test_results"] = {"schema": "x"}
            write(target, d)
            rollback(target, bid, "李四")
            self.assertEqual(path.read_bytes(), original)

    def test_noop_rebind_backup_is_guarded_too(self):
        with project_copy() as (tmp, target):
            apply(target, "张三")
            d = ledger_of(target)
            d["governance_meta"]["ontology_digest"] = "stale"
            upgrade.write_ledger(target / "governance", d)
            p = {**upgrade.plan(target), "noop": True}
            bid = apply(target, "张三", p=p)["backup"]
            doc = json.loads(manifest_path(target, bid).read_text(encoding="utf-8"))
            self.assertIn("after", doc)
            d = ledger_of(target)
            d["entries"].append({"id": "D-999"})
            write(target, d)
            with self.assertRaises(ValueError):
                rollback(target, bid, "李四")

    def test_failed_rollback_restores_everything(self):
        with project_copy() as (tmp, target):
            bid = apply(target, "张三")["backup"]
            before = snapshot(target)
            real, calls = upgrade.shutil.copyfile, []

            def flaky(src, dst):
                calls.append(dst)
                if len(calls) == 3:
                    raise OSError("注入的故障")
                return real(src, dst)
            with mock.patch.object(upgrade.shutil, "copyfile", flaky):
                rc, err = cli("--target", str(target), "rollback", "--backup-id", bid,
                              "--approved-by", "李四")
            self.assertEqual(rc, 2, err)
            self.assertEqual(snapshot(target), before)


def apply_twice(target: Path) -> str:
    """第二次升级的备份账本带 governance_meta，回滚时才会补记日志（写账本）。"""
    apply(target, "张三")
    tool = target / "governance" / "verify_ledger.py"
    tool.write_text(tool.read_text(encoding="utf-8") + "# drift\n", encoding="utf-8")
    return apply(target, "张三")["backup"]


class GapTest(unittest.TestCase):
    """4a 复核指出的缺口：改坏对应实现时这些用例要红。"""

    def test_each_protected_key_blocks_rollback(self):
        for key in ("execution", "access", "goals", "docs", "retired_caps", "lifecycle"):
            with self.subTest(key=key), project_copy() as (tmp, target):
                bid = apply(target, "张三")["backup"]
                d = ledger_of(target)
                d[key] = {"probe": key}
                write(target, d)
                before = snapshot(target)
                with self.assertRaises(ValueError) as ctx:
                    rollback(target, bid, "李四")
                self.assertIn(key, str(ctx.exception))
                self.assertEqual(snapshot(target), before)

    def assert_rollback_restored(self, make_patch):
        with project_copy() as (tmp, target):
            bid = apply_twice(target)
            receipt = manifest_path(target, bid).parent / "rollback-receipt.json"
            before = snapshot(target)
            hit = []
            with make_patch(hit):
                rc, err = cli("--target", str(target), "rollback", "--backup-id", bid,
                              "--approved-by", "李四")
            self.assertTrue(hit, "故障没有被触发")
            self.assertEqual(rc, 2, err)
            self.assertEqual(snapshot(target), before)
            self.assertFalse(receipt.exists())

    def test_rollback_failure_while_removing_created_files(self):
        with project_copy() as (tmp, target):
            bid = apply(target, "张三")["backup"]
            doc = json.loads(manifest_path(target, bid).read_text(encoding="utf-8"))
            self.assertTrue([r for r in doc["created"] if r.startswith(".workbuddy/")
                             or r.endswith("ASSET_MANIFEST.json")])
            before = snapshot(target)
            real, hit = Path.unlink, []

            def flaky(path, *args, **kwargs):
                real(path, *args, **kwargs)
                if not hit:
                    hit.append(path)
                    raise OSError("注入的故障")
            with mock.patch.object(Path, "unlink", flaky):
                rc, err = cli("--target", str(target), "rollback", "--backup-id", bid,
                              "--approved-by", "李四")
            self.assertTrue(hit)
            self.assertEqual(rc, 2, err)
            self.assertEqual(snapshot(target), before)

    def test_rollback_failure_after_ledger_log(self):
        def make(hit):
            return mock.patch.object(upgrade, "write_ledger", after_call(
                upgrade.write_ledger, lambda *a: hit.append(1) or True))
        self.assert_rollback_restored(make)

    def test_rollback_failure_after_receipt(self):
        def make(hit):
            real = Path.write_text

            def flaky(path, *args, **kwargs):
                out = real(path, *args, **kwargs)
                if path.name == "rollback-receipt.json":
                    hit.append(1)
                    raise OSError("注入的故障")
                return out
            return mock.patch.object(Path, "write_text", flaky)
        self.assert_rollback_restored(make)

    def test_rollback_board_sync_value_error_is_not_swallowed(self):
        def make(hit):
            def boom(*args, **kwargs):
                hit.append(1)
                raise ValueError("看板写入失败")
            return mock.patch.object(ledger_io, "sync_board", boom)
        self.assert_rollback_restored(make)

    def test_manifest_is_restored_with_the_batch(self):
        with project_copy() as (tmp, target):
            with mock.patch.object(upgrade, "_record_after",
                                   after_call(upgrade._record_after)):
                rc, err = cli("--target", str(target), "apply", "--approved-by", "张三")
            self.assertEqual(rc, 2, err)
            backups = list((target / ".ledger-upgrade" / "backups").glob("*/manifest.json"))
            self.assertEqual(len(backups), 1)
            self.assertNotIn("after", json.loads(backups[0].read_text(encoding="utf-8")))

    def test_noop_rebind_manifest_is_restored_too(self):
        with project_copy() as (tmp, target):
            apply(target, "张三")
            d = ledger_of(target)
            d["governance_meta"]["ontology_digest"] = "stale"
            upgrade.write_ledger(target / "governance", d)
            p = {**upgrade.plan(target), "noop": True}
            backups = target / ".ledger-upgrade" / "backups"
            old = {m.parent.name for m in backups.glob("*/manifest.json")}
            with mock.patch.object(upgrade, "_record_after",
                                   after_call(upgrade._record_after)), \
                    mock.patch.object(upgrade, "_now", return_value="2099-01-01T00:00:00Z"):
                with self.assertRaises(ledger_io.WriteAborted):
                    apply(target, "张三", p=p)
            (new,) = [m for m in backups.glob("*/manifest.json") if m.parent.name not in old]
            self.assertNotIn("after", json.loads(new.read_text(encoding="utf-8")))

    def test_plan_is_computed_under_the_lock(self):
        held = []
        with project_copy() as (tmp, target):
            real = upgrade.plan

            def probe(*args, **kwargs):
                with (target / LOCK).open("a+") as fh:
                    try:
                        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        held.append(False)
                    except BlockingIOError:
                        held.append(True)
                return real(*args, **kwargs)
            with mock.patch.object(upgrade, "plan", probe):
                apply(target, "张三")
            self.assertEqual(held, [True])

    def test_missing_backup_file_refuses_before_writing(self):
        with project_copy() as (tmp, target):
            bid = apply(target, "张三")["backup"]
            doc = json.loads(manifest_path(target, bid).read_text(encoding="utf-8"))
            (manifest_path(target, bid).parent / doc["files"][-1]["path"]).unlink()
            before = snapshot(target)
            rc, err = cli("--target", str(target), "rollback", "--backup-id", bid,
                          "--approved-by", "李四")
            self.assertEqual(rc, 1, err)
            self.assertIn("备份缺文件", err)
            self.assertEqual(snapshot(target), before)


class ToolErrorTest(unittest.TestCase):

    def assert_one_line(self, argv):
        try:
            rc, err = cli(*argv)
        except Exception as exc:  # 堆栈冒出 main 就是缺口
            self.fail(f"main 没有接住 {type(exc).__name__}: {exc}")
        self.assertEqual(rc, 2, err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)

    def test_os_error_outside_atomic_block(self):
        with project_copy() as (tmp, target):
            with mock.patch.object(upgrade, "_snapshot",
                                   side_effect=PermissionError("没有权限")):
                self.assert_one_line(("--target", str(target), "apply", "--approved-by", "张三"))

    def test_key_error_from_broken_manifest(self):
        with project_copy() as (tmp, target):
            bid = apply(target, "张三")["backup"]
            path = manifest_path(target, bid)
            doc = json.loads(path.read_text(encoding="utf-8"))
            doc["after"] = {}
            path.write_text(json.dumps(doc), encoding="utf-8")
            before = snapshot(target)
            self.assert_one_line(("--target", str(target), "rollback", "--backup-id", bid,
                                  "--approved-by", "李四"))
            self.assertEqual(snapshot(target), before)


if __name__ == "__main__":
    unittest.main()
