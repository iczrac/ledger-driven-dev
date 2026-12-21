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


if __name__ == "__main__":
    unittest.main()
