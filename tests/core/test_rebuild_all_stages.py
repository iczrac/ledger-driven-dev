"""全链重算入口（``scripts/rebuild_all.py``）的阶段判据与**负向**测试。

为什么负向路径才是重点
----------------------
这个入口的价值不在「跑通」，而在「**该跳过的跳过、该重跑的重跑、该作废的作废、
红也要如实落盘**」。一条只测 happy path 的测试会把这四条纪律全部放过：
入口安静地判错 → 报告重新开始撒谎 → 没有任何门禁会发现。

所以本文件刻意覆盖这些**必须会红**的路径：

1.  跳過判據：報告綁定映射 == 實算映射 → 跳過；篡改任一 sha256 → 重跑且點名文件；
2.  產證自證：產證期間源碼變了 → **作廢、不落盤、報出差異文件清單**；
3.  「紅也要落盤」：``overall=fail`` 的報告照實落盤（不撒謊），但退出碼是 2；
4.  順序固化：S4 的 ``sync-tests`` 必須早於 S5 的生成器（否則護欄 24/31 必紅）；
5.  失敗狀態表：六個鍵（stage / stage_state / repo_state / stale_artifacts /
    resume_from / human_next）齊全；
6.  退出碼 0/1/2/3/4 各自可達（成功 / 前置不滿足 / 判紅 / 工具報錯 / 鎖衝突）；
7.  冪等：連跑兩次 ``--check``，第二次零寫入；
8.  邊界：空目錄、缺檔、缺報告都不崩。

所有子命令都用**假執行器**（``FakeRunner``）回放，不碰真實工具鏈、不寫真實倉；
產證的臨時報告由假執行器寫入臨時目錄，落盤只發生在臨時倉裡。
"""
from __future__ import annotations
MODULE_ID = "core"

import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _base import ROOT  # noqa: E402,F401  确保 sys.path 指向 templates/

sys.path.insert(0, str(ROOT / "scripts"))
import rebuild_all  # noqa: E402

try:
    import fcntl
except ImportError:  # pragma: no cover - 非 POSIX 平台
    fcntl = None


# --------------------------------------------------------------------------
# 夹具：最小可用的「方法论仓」替身
# --------------------------------------------------------------------------

def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _make_report(root: Path, *, overall: str = "pass", total: int = 1,
                 passed: int = 1, failed: int = 0, errors: int = 0,
                 skipped: int = 0) -> dict:
    """造一份「綁定當前 tests/」的證據報告。"""
    rows = rebuild_all.compute_binding_map(root)
    return {
        "schema": "ledger-test-report/1",
        "generated_at": "2026-01-01 00:00 HKT",
        "label": "project",
        "test_dir": "tests",
        "command": "unittest load from tests",
        "load_errors": [],
        "summary": {"total": total, "passed": passed, "failed": failed,
                    "errors": errors, "skipped": skipped},
        "cases": [],
        "overall": overall,
        "raw_tail": [],
        "evidence_binding": {
            "algorithm": "sha256-files-v1",
            "inputs": rows,
            "source_digest": rebuild_all.aggregate_digest(rows),
        },
    }


class FakeRepo:
    """最小可用的方法论仓替身：每個階段的判据都能被真實地算一遍。"""

    ONTOLOGY_DIGEST = "a" * 64
    ASSETS_DIGEST = "b" * 64
    INSTALLABLE_DIGEST = "c" * 64

    def __init__(self, root: Path) -> None:
        self.root = root
        self.build()

    # ---- 构造 ----
    def build(self) -> None:
        root = self.root
        (root / ".git").mkdir(parents=True, exist_ok=True)
        _write(root / "tests" / "test_alpha.py",
               "import unittest\n\n\nclass T(unittest.TestCase):\n"
               "    def test_ok(self):\n        self.assertTrue(True)\n")
        for rel in ("scripts/ontology.py", "scripts/upgrade.py", "scripts/run_tests.py",
                    "scripts/gen_test_records.py", "scripts/work_panel.py",
                    "governance/build_capability_model.py", "governance/verify_ledger.py"):
            _write(root / rel, "# stub\n")
        # method_assets 桩：让 S2 的摘要判据可算（真实实现只读、无副作用）。
        _write(root / "scripts" / "method_assets.py", textwrap.dedent(f"""
            def manifest(root=None):
                return {{"algorithm": "sha256-files-v1",
                         "digest": "{self.ASSETS_DIGEST}",
                         "installable_digest": "{self.INSTALLABLE_DIGEST}",
                         "installable_groups": ["experts"], "file_count": 1,
                         "counts": {{"scripts": 1}}}}
        """))
        registry = {
            "project": {"code": "FAKE"},
            "modules": [{
                "code": "GOV", "name": "治理主链工具", "src": ["scripts"],
                "caps": [{
                    "name": "样例能力", "domain": "D", "impl": ["scripts/x.py"],
                    "tests": ["tests/test_alpha.py"],
                    "test_records": ["docs/test_records/FAKE.GOV.D.01_TEST_RECORD.md"],
                }],
            }],
        }
        _write(root / "governance" / "registry.json",
               json.dumps(registry, ensure_ascii=False, indent=2))
        report = _make_report(root)
        _write(root / "governance" / "test_report.json",
               json.dumps(report, ensure_ascii=False, indent=2))
        _write(root / "docs" / "test_records" / "FAKE.GOV.D.01_TEST_RECORD.md",
               "# 样例记录\n\n"
               f"- source_digest: {report['evidence_binding']['source_digest']}\n")
        # 证据账本包（相对导入 → 只能按模块跑）+ 与报告同代的快照。
        _write(root / "evidence" / "__init__.py", "")
        _write(root / "evidence" / "cli.py", "# stub\n")
        _write(root / "evidence" / "EVIDENCE_LEDGER.json", json.dumps({
            "schema": "evidence-ledger/1", "root": ".",
            "built_from": {"ledger": "governance/DECISION_LEDGER.json",
                           "report": "governance/test_report.json",
                           "source_digest": report["evidence_binding"]["source_digest"]},
            "capabilities": {},
            "summary": {"capabilities": 1, "sources": 1, "stale": 0, "missing": 0},
        }, ensure_ascii=False, indent=2))
        report_sha = rebuild_all.sha256_file(root / "governance" / "test_report.json")
        ledger = {
            "governance_meta": {
                "method_version": "2.29.0",
                "method_assets": {"digest": self.ASSETS_DIGEST,
                                  "installable_digest": self.INSTALLABLE_DIGEST},
                "ontology_digest": self.ONTOLOGY_DIGEST,
                "tools": {},
            },
            "test_results": {"source_sha256": report_sha,
                             "summary": {"total": report["summary"]["total"]}},
            "capability_model": {"summary": {"capabilities": 1}},
        }
        _write(root / "governance" / "DECISION_LEDGER.json",
               json.dumps(ledger, ensure_ascii=False, indent=2))
        _write(root / "governance" / "fake.html",
               "const EMBED = " + json.dumps(ledger, ensure_ascii=False)
               + ";\nlet DATA = null;\n")

    # ---- 假命令回放 ----
    def responses(self) -> dict:
        return {
            "git -C": (0, ""),
            "ontology.py check": (0, json.dumps({
                "ok": True, "generated_synced": True, "errors": [],
                "ontology_digest": self.ONTOLOGY_DIGEST}, ensure_ascii=False)),
            "upgrade.py": (0, json.dumps({
                "noop": True, "blocks": [], "risk": "none", "to_method": "2.29.0",
                "tools": [{"path": "governance/verify_ledger.py", "state": "in-sync",
                           "current_sha256": "x", "expected_sha256": "x"}],
                "assets": {"digest": self.ASSETS_DIGEST,
                           "recorded_digest": self.ASSETS_DIGEST},
            }, ensure_ascii=False)),
            "gen_test_records.py": (0, "核对 1 份 L4 测试记录\n"),
            "work_panel.py": (0, "{}\n"),
            "build_capability_model.py": (
                0, "[OK] 账本 = f(registry, 仓库, 报告)：可复算（含派生 issue）\n"),
            "verify_ledger.py": (0, json.dumps({
                "passed": 3, "failed": 0, "na": 0, "all_ok": True,
                "checks": [{"id": "a", "status": "pass"},
                           {"id": "b", "status": "pass"},
                           {"id": "c", "status": "pass"}],
            }, ensure_ascii=False)),
            "evidence.cli build": (0, "已生成 evidence/EVIDENCE_LEDGER.json · 能力 1\n"),
            "evidence.cli check": (0, "校验通过 · schema evidence-ledger/1 · 1 个能力\n"),
        }

    # ---- 篡改助手 ----
    def tamper_report_digest(self) -> None:
        """把報告裡某個文件的 sha256 改掉（模擬「報告不是當前源碼那一版」）。"""
        path = self.root / "governance" / "test_report.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["evidence_binding"]["inputs"][0]["sha256"] = "0" * 64
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                        encoding="utf-8")

    def drop_record(self) -> None:
        (self.root / "docs" / "test_records" / "FAKE.GOV.D.01_TEST_RECORD.md").unlink()

    def stale_evidence_ledger(self) -> None:
        """把证据账本快照的摘要改成旧值（模拟「产物比报告旧一个产证周期」）。"""
        path = self.root / "evidence" / "EVIDENCE_LEDGER.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["built_from"]["source_digest"] = "0" * 16
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                        encoding="utf-8")


class FakeRunner(rebuild_all.CommandRunner):
    """假執行器：按命令內容回放預先備好的輸出，並記錄調用序列。"""

    def __init__(self, cwd: Path, responses: dict | None = None,
                 report_builder=None, on_run_tests=None, on_command=None) -> None:
        super().__init__(cwd)
        self.responses = responses or {}
        self.report_builder = report_builder
        self.on_run_tests = on_run_tests
        # on_command(joined, argv)：模擬「子命令把事實源改歪」（QA 注入
        # work_panel.py 投影 bug 的最小複刻）。
        self.on_command = on_command
        self.calls: list[list[str]] = []

    def run(self, argv, cwd=None, timeout=None):
        argv = [str(a) for a in argv]
        self.calls.append(list(argv))
        joined = " ".join(argv)
        if self.on_command is not None:
            self.on_command(joined, argv)
        if "run_tests.py" in joined:
            if self.on_run_tests is not None:
                self.on_run_tests()
            if self.report_builder is not None:
                out = Path(argv[argv.index("--out") + 1])
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps(self.report_builder(), ensure_ascii=False),
                               encoding="utf-8")
            return rebuild_all.CommandResult(argv, 0, "[PASS] 1/1 passed")
        for key, (rc, out) in self.responses.items():
            if key in joined:
                return rebuild_all.CommandResult(argv, rc, out)
        return rebuild_all.CommandResult(argv, 0)


def _snapshot(root: Path) -> dict:
    """仓库内容快照（路径 → sha256 + mtime_ns），用于「零写入」断言。

    刻意**不含** ``.git/``：入口的 flock 锁文件住在 ``<target>/.git/`` 里，
    它不进 git index、不改 .gitignore，本就不算「对仓库的写入」。

    同样排除 ``__pycache__`` / ``.pytest_cache`` / ``*.pyc``：那是 Python
    导入副产物，不是被测入口的写入。干净 clone 首次导入会在两次快照之间
    生成它们，旧口径把 12 个「零写入」用例误判成红（与生产端
    ``rebuild_all.snapshot_tree`` 的排除口径对齐）。
    """
    out: dict = {}
    for path in sorted(root.rglob("*"), key=lambda p: tuple(p.parts)):
        if not path.is_file() or ".git" in path.parts:
            continue
        if "__pycache__" in path.parts or ".pytest_cache" in path.parts \
                or path.suffix == ".pyc":
            continue
        stat = path.stat()
        out[path.relative_to(root).as_posix()] = (
            rebuild_all.sha256_file(path), stat.st_mtime_ns)
    return out


# --------------------------------------------------------------------------
# 测试
# --------------------------------------------------------------------------

class RebuildAllStagesTest(unittest.TestCase):

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve() / "repo"
        self.root.mkdir(parents=True)
        self.repo = FakeRepo(self.root)

    # ---- 夹具助手 ----
    def _options(self, **opts):
        parser = rebuild_all.build_parser()
        args = parser.parse_args(["--target", str(self.root)])
        args.check = bool(opts.pop("check", False))
        args.approved_by = opts.pop("approved_by", "tester")
        for key, value in opts.items():
            setattr(args, key, value)
        return args

    def _runner(self, **kwargs) -> FakeRunner:
        return FakeRunner(self.root, responses=self.repo.responses(), **kwargs)

    def _context(self, runner=None, **opts):
        options = self._options(**opts)
        return rebuild_all.Context(self.root, options.approved_by,
                                   runner or self._runner(), options)

    def _rebuild(self, runner=None, **opts) -> rebuild_all.RebuildAll:
        options = self._options(**opts)
        return rebuild_all.RebuildAll(options, runner=runner or self._runner())

    @staticmethod
    def _run_quiet(runner_obj) -> int:
        """跑一次全鏈，把入口的人讀輸出收進緩衝（測試輸出保持乾淨）。"""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            return runner_obj.run()

    # ---- 1. 跳过判据 ----
    def test_s3_skips_when_report_binding_matches_live_files(self):
        """報告綁定映射 == 實算映射 → S3 判跳過，並給出證據數值。"""
        result = rebuild_all.S3Evidence().evaluate(self._context())
        self.assertEqual(result["status"], "skipped")
        self.assertTrue(result["criteria_ok"])
        self.assertTrue(result["evidence"]["file_map_equal"])
        self.assertEqual(result["evidence"]["live_digest"],
                         result["evidence"]["report_digest"])
        self.assertIn("摘要未变", result["reason"])

    def test_s3_reruns_and_names_the_changed_file_when_digest_tampered(self):
        """篡改報告裡某個 sha256 → S3 判應重跑，且點名是哪個文件變了。"""
        self.repo.tamper_report_digest()
        result = rebuild_all.S3Evidence().evaluate(self._context())
        self.assertEqual(result["status"], "needs_run")
        self.assertFalse(result["criteria_ok"])
        self.assertEqual(result["evidence"]["changed"], ["tests/test_alpha.py"])
        self.assertFalse(result["evidence"]["checks"]["file_map_equal"])

    def test_s3_reruns_when_a_new_test_file_appears(self):
        """新增測試文件 → 映射集合不再相等 → 應重跑。"""
        _write(self.root / "tests" / "test_new.py", "import unittest\n")
        result = rebuild_all.S3Evidence().evaluate(self._context())
        self.assertEqual(result["status"], "needs_run")
        self.assertEqual(result["evidence"]["added"], ["tests/test_new.py"])

    # ---- 1b. 跨仓脚本布局 ----
    def test_s0_accepts_governance_run_tests_layout(self):
        """下游项目仓的产证脚本在 governance/ → S0 前置必须齐备。"""
        script = self.root / "scripts" / "run_tests.py"
        target = self.root / "governance" / "run_tests.py"
        target.write_text(script.read_text(encoding="utf-8"), encoding="utf-8")
        script.unlink()

        result = rebuild_all.S0Precheck().evaluate(self._context())
        self.assertEqual(result["status"], "ran")
        self.assertEqual(result["evidence"]["run_tests"], "governance/run_tests.py")
        self.assertNotIn("缺少必需脚本", result["reason"])

    def test_s0_prefers_scripts_layout_when_both_exist(self):
        """两种布局并存 → 取方法论仓路径，主仓行为不变。"""
        _write(self.root / "governance" / "run_tests.py", "# stub\n")
        result = rebuild_all.S0Precheck().evaluate(self._context())
        self.assertEqual(result["status"], "ran")
        self.assertEqual(result["evidence"]["run_tests"], "scripts/run_tests.py")

    def test_s0_names_both_candidates_when_script_missing(self):
        """两个候选都不存在 → 前置原因必须点名两种布局，不能只报旧路径。"""
        (self.root / "scripts" / "run_tests.py").unlink()
        result = rebuild_all.S0Precheck().evaluate(self._context())
        self.assertEqual(result["status"], "precondition")
        self.assertIn("scripts/run_tests.py", result["reason"])
        self.assertIn("governance/run_tests.py", result["reason"])

    def test_s3_executes_resolved_governance_run_tests(self):
        """产证实际执行的必须是解析后的 governance/run_tests.py。"""
        script = self.root / "scripts" / "run_tests.py"
        target = self.root / "governance" / "run_tests.py"
        target.write_text(script.read_text(encoding="utf-8"), encoding="utf-8")
        script.unlink()
        self.repo.tamper_report_digest()  # 强制 S3 真正执行而不是跳过

        runner = self._runner(report_builder=lambda: _make_report(self.root))
        result = rebuild_all.S3Evidence().execute(self._context(runner=runner))
        calls = [c for c in runner.calls if "run_tests.py" in " ".join(c)]
        self.assertTrue(calls, "产证没有执行 run_tests.py")
        self.assertIn(str(target), calls[0])
        self.assertEqual(result["status"], "ran")

    # ---- 2. 产证自证 ----
    def test_s3_invalidates_when_source_changes_during_evidence(self):
        """產證期間源碼變了 → 作廢、不落盤、報出差異文件清單。"""
        before = (self.root / "governance" / "test_report.json").read_text(encoding="utf-8")
        counter = {"n": 0}

        def mutate():
            counter["n"] += 1
            _write(self.root / "tests" / "test_beta.py",
                   f"# 第 {counter['n']} 次改动\nimport unittest\n")

        runner = self._runner(report_builder=lambda: _make_report(self.root),
                              on_run_tests=mutate)
        context = self._context(runner=runner, max_retries=1)
        result = rebuild_all.S3Evidence().execute(context)

        self.assertEqual(result["status"], "invalid")
        self.assertIn("请勿采用", result["reason"])
        # 差異文件被點名（第一次是「新增」，重試後是「內容變更」——都要點名）。
        named = result["evidence"]["added"] + result["evidence"]["changed"]
        self.assertIn("tests/test_beta.py", named)
        self.assertEqual(result["evidence"]["attempt"], 2)  # 重試到上限仍作廢
        # 線上報告未被覆蓋（絕不落盤一份可能撒謊的報告）。
        self.assertEqual(
            (self.root / "governance" / "test_report.json").read_text(encoding="utf-8"),
            before)

    def test_s3_invalidates_when_governance_is_rewritten_during_evidence(self):
        """產證期間 governance/ 被改寫 → 作廢（撕裂賬本的權威檢測）。"""
        def mutate():
            _write(self.root / "governance" / "DECISION_LEDGER.json",
                   json.dumps({"tampered": True}, ensure_ascii=False))

        runner = self._runner(report_builder=lambda: _make_report(self.root),
                              on_run_tests=mutate)
        context = self._context(runner=runner, max_retries=0)
        result = rebuild_all.S3Evidence().execute(context)

        self.assertEqual(result["status"], "invalid")
        self.assertIn("governance/", result["reason"])
        self.assertTrue(result["evidence"]["changed"])

    # ---- 3. 红也要落盘 ----
    def test_red_report_is_still_written_to_disk(self):
        """overall=fail 的報告照實落盤（不撒謊），但完成判據不成立 → 判紅。"""
        def red_report():
            report = _make_report(self.root, overall="fail", passed=0, failed=1)
            return report

        runner = self._runner(report_builder=red_report)
        context = self._context(runner=runner)
        result = rebuild_all.S3Evidence().execute(context)

        self.assertEqual(result["status"], "ran")
        self.assertFalse(result["criteria_ok"])
        on_disk = json.loads((self.root / "governance" / "test_report.json")
                             .read_text(encoding="utf-8"))
        self.assertEqual(on_disk["overall"], "fail")

    # ---- 4. 顺序固化 ----
    def test_sync_tests_runs_before_the_generator(self):
        """S4 的 sync-tests 必須早於 S5 的生成器（否則護欄 24/31 必紅）。"""
        self.repo.drop_record()  # 让 S4 判「需要重跑」，真的會調用 sync-tests
        responses = self.repo.responses()
        # 让 S5 也真的執行（護欄有 fail → 完成判据不成立 → 需要重算）。
        responses["verify_ledger.py"] = (0, json.dumps({
            "passed": 2, "failed": 1, "na": 0, "all_ok": False,
            "checks": [{"id": "a", "status": "fail"}]}, ensure_ascii=False))
        runner = FakeRunner(self.root, responses=responses)
        rebuild = self._rebuild(runner=runner)
        self._run_quiet(rebuild)

        joined = [" ".join(call) for call in runner.calls]
        sync_index = next(i for i, c in enumerate(joined) if "sync-tests" in c)
        gen_index = next(i for i, c in enumerate(joined)
                         if "build_capability_model.py" in c)
        self.assertLess(sync_index, gen_index)
        # 生成器（寫盤模式）在 sync-tests 之後 —— 順序固化成代碼，不靠人記。
        write_index = next(i for i, c in enumerate(joined)
                            if "build_capability_model.py" in c
                            and "--strict-evidence" in c and "--check" not in c)
        self.assertLess(sync_index, write_index)

    # ---- 5. 失败状态表 ----
    def test_failure_state_table_has_all_six_keys(self):
        """判據不成立時輸出六鍵狀態表。"""
        self.repo.tamper_report_digest()
        rebuild = self._rebuild(check=True)
        code = self._run_quiet(rebuild)
        self.assertEqual(code, rebuild_all.EXIT_DRIFT)

        state = rebuild.payload["failure_state"]
        for key in ("stage", "stage_state", "repo_state", "stale_artifacts",
                    "resume_from", "human_next"):
            self.assertIn(key, state)
        self.assertEqual(state["stage"], "S3")
        self.assertIn("file_map_equal", state["stage_state"])
        self.assertIn("ledger_matches", state["repo_state"])
        self.assertEqual(state["resume_from"], "S3")
        self.assertTrue(state["human_next"])

    # ---- 6. 退出码 ----
    def test_exit_0_when_every_stage_criterion_holds(self):
        """全鏈一致 → 0。"""
        rebuild = self._rebuild(check=True)
        self.assertEqual(self._run_quiet(rebuild), rebuild_all.EXIT_OK)
        statuses = [s["status"] for s in rebuild.payload["stages"]]
        self.assertEqual(statuses.count("skipped"), 6)  # S1..S6
        self.assertEqual(statuses[0], "ran")            # S0 恆跑

    def test_exit_1_when_precondition_missing(self):
        """前置不滿足 → 1（不是 3：這是「世界不對」，不是「流程壞了」）。"""
        (self.root / "governance" / "registry.json").unlink()
        rebuild = self._rebuild(check=True)
        self.assertEqual(self._run_quiet(rebuild), rebuild_all.EXIT_USAGE)
        self.assertEqual(rebuild.payload["stages"][0]["status"], "precondition")

    def test_exit_1_when_target_is_not_a_repo(self):
        """target 不存在 → 1。"""
        self.assertEqual(
            rebuild_all.main(["--target", str(self.root / "nope"), "--check"]),
            rebuild_all.EXIT_USAGE)

    def test_exit_1_when_approved_by_missing(self):
        """要寫盤卻缺 --approved-by → 1（不擅自代批）。"""
        rebuild = self._rebuild(approved_by="")
        self.assertEqual(self._run_quiet(rebuild), rebuild_all.EXIT_USAGE)

    def test_exit_2_when_criteria_do_not_hold(self):
        """狀態判紅 → 2（與「工具報錯」的 3 分開）。"""
        self.repo.tamper_report_digest()
        rebuild = self._rebuild(check=True)
        self.assertEqual(self._run_quiet(rebuild), rebuild_all.EXIT_DRIFT)

    def test_exit_3_when_managed_command_crashes(self):
        """受管子命令非 0 退出 → 3。"""
        self.repo.drop_record()  # 让 S4 真的會執行
        responses = self.repo.responses()
        responses["work_panel.py"] = (1, "boom\n")
        runner = FakeRunner(self.root, responses=responses)
        rebuild = self._rebuild(runner=runner)
        self.assertEqual(self._run_quiet(rebuild), rebuild_all.EXIT_TOOL)

    @unittest.skipIf(fcntl is None, "本平台無 fcntl，鎖降級為事後比對")
    def test_exit_4_when_another_instance_holds_the_lock(self):
        """另一實例持鎖 → 4（與真失敗分開，讓 CI 能快速重試）。

        2026-11-28 語義變更：**只讀模式（--check）不再搶鎖** —— 它不寫任何
        東西，「產證期間想看一眼鏈的狀態」不該被擋在門外。因此這裡必須用
        **寫盤模式**測鎖衝突；只讀模式的行為見同檔案裡另一條回歸測試。
        """
        lock_path = self.root / ".git" / "rebuild_all.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            rebuild = self._rebuild(check=False)
            self.assertEqual(self._run_quiet(rebuild), rebuild_all.EXIT_LOCK)
        finally:
            os.close(fd)

    # ---- 7. 幂等 ----
    def test_two_check_runs_write_nothing(self):
        """連跑兩次 --check：零寫入、零狀態變化（天然可續跑）。"""
        before = _snapshot(self.root)
        first = self._rebuild(check=True)
        code1 = self._run_quiet(first)
        after_first = _snapshot(self.root)
        second = self._rebuild(check=True)
        code2 = self._run_quiet(second)
        after_second = _snapshot(self.root)

        self.assertEqual(code1, code2)
        self.assertEqual(before, after_first)
        self.assertEqual(before, after_second)
        self.assertEqual(first.payload["summary"]["writes"], [])

    def test_dry_run_prints_plan_and_writes_nothing(self):
        """--dry-run 只打印計劃，零寫盤。"""
        before = _snapshot(self.root)
        rebuild = self._rebuild()
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = rebuild.run()
        self.assertEqual(code, rebuild_all.EXIT_OK)
        self.assertEqual(before, _snapshot(self.root))
        self.assertIn("S3", buffer.getvalue())

    # ---- 8. 边界 ----
    def test_missing_report_is_a_drift_not_a_crash(self):
        """報告缺失 → 判「需要重跑」，不崩。"""
        (self.root / "governance" / "test_report.json").unlink()
        result = rebuild_all.S3Evidence().evaluate(self._context())
        self.assertEqual(result["status"], "needs_run")
        self.assertFalse(result["criteria_ok"])

    def test_empty_tests_directory_fails_precondition(self):
        """tests/ 裡沒有 test_*.py → 前置不滿足 → 1。"""
        for path in (self.root / "tests").glob("test_*.py"):
            path.unlink()
        rebuild = self._rebuild(check=True)
        self.assertEqual(self._run_quiet(rebuild), rebuild_all.EXIT_USAGE)

    def test_empty_graph_helpers_do_not_crash(self):
        """空圖 / 缺檔：純函數必須給出可判定結果而不是拋異常。"""
        empty_root = Path(self._tmp.name).resolve() / "empty"
        (empty_root / "tests").mkdir(parents=True)
        self.assertEqual(rebuild_all.compute_binding_map(empty_root), [])
        self.assertEqual(rebuild_all.snapshot_tree(empty_root, "governance"), {})
        result = rebuild_all.verify_report_binding(None, empty_root)
        self.assertFalse(result["ok"])
        self.assertEqual(result["live_files"], 0)
        diff = rebuild_all.diff_file_maps({}, {})
        self.assertEqual(diff, {"added": [], "removed": [], "changed": []})

    def test_unknown_stage_name_is_rejected(self):
        """未知階段名 → 1（CLI 用法錯）。"""
        rebuild = self._rebuild(stages="S9")
        self.assertEqual(self._run_quiet(rebuild), rebuild_all.EXIT_USAGE)



class EvidenceLedgerStageTest(RebuildAllStagesTest):
    """S6 证据账本：链的下游派生物也必须被重算，且**红要 fail-closed**。

    为什么多一个阶段：证据账本的输入（账本 + 测试报告）都是链的产物，它却是
    唯一没人重算的派生物——实测它的快照比报告摘要旧了一整个产证周期。
    挂在链上，「过期检测」才从人工变成自动。

    三条判据（内容相等，不认 mtime）：
      ① 产物 built_from.source_digest == 报告 source_digest；
      ② 产物能力数 == registry 声明数；
      ③ evidence cli check 退出 0。
    """

    def test_s6_skips_when_artifact_is_same_generation_as_report(self):
        """产物与报告同代 → 跳过，并给出三条判据的证据数值。"""
        result = rebuild_all.S6EvidenceLedger().evaluate(self._context())
        self.assertEqual(result["status"], "skipped")
        self.assertTrue(result["criteria_ok"])
        checks = result["evidence"]["checks"]
        self.assertTrue(checks["source_digest_match"])
        self.assertTrue(checks["capability_count_matches"])
        self.assertTrue(checks["evidence_check_exit_0"])
        self.assertEqual(result["evidence"]["artifact_digest"],
                         result["evidence"]["report_digest"])

    def test_s6_reruns_when_artifact_digest_is_stale(self):
        """产物摘要比报告旧 → 判「需要重算」，并点名是哪条判据不成立。"""
        self.repo.stale_evidence_ledger()
        result = rebuild_all.S6EvidenceLedger().evaluate(self._context())
        self.assertEqual(result["status"], "needs_run")
        self.assertFalse(result["criteria_ok"])
        self.assertFalse(result["evidence"]["checks"]["source_digest_match"])
        self.assertIn("source_digest_match", result["reason"])

    def test_s6_reruns_when_capability_count_drifts(self):
        """产物能力数与 registry 声明数不一致 → 也要重算（产物少了一代能力）。"""
        path = self.root / "evidence" / "EVIDENCE_LEDGER.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["summary"]["capabilities"] = 99
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                        encoding="utf-8")
        result = rebuild_all.S6EvidenceLedger().evaluate(self._context())
        self.assertEqual(result["status"], "needs_run")
        self.assertFalse(result["evidence"]["checks"]["capability_count_matches"])

    def test_s6_fails_closed_when_evidence_check_is_red(self):
        """check 红 → **failed**（不是 needs_run）。

        磁盘上的产物与事实不符是硬事实，必须报出来让人处理；
        「重算一次大概就好了」不能把坏掉的产物悄悄盖过去。
        """
        responses = self.repo.responses()
        responses["evidence.cli check"] = (2, "[FAIL] summary.stale=0，实际应为 1\n")
        runner = FakeRunner(self.root, responses=responses)
        result = rebuild_all.S6EvidenceLedger().evaluate(self._context(runner=runner))
        self.assertEqual(result["status"], "failed")
        self.assertFalse(result["criteria_ok"])
        self.assertEqual(result["evidence"]["check_rc"], 2)

    def test_s6_executes_build_and_reports_the_artifact_it_writes(self):
        """执行 = build + 复评；写盘位置必须被如实声明。"""
        runner = self._runner()
        result = rebuild_all.S6EvidenceLedger().execute(self._context(runner=runner))
        joined = [" ".join(call) for call in runner.calls]
        self.assertTrue(any("evidence.cli build" in c for c in joined),
                        "阶段必须真的调用 evidence cli build")
        self.assertTrue(any("evidence.cli check" in c for c in joined),
                        "阶段必须真的调用 evidence cli check 复评")
        self.assertEqual(result["status"], "ran")
        self.assertIn("evidence/EVIDENCE_LEDGER.json", result["writes"])

    def test_s6_is_ordered_after_s5_and_downstream_becomes_s7(self):
        """新阶段必须排在 S5（重算账本）之后；跨仓升级顺延为 S7。"""
        stages = rebuild_all.build_stages()
        ids = [s.id for s in stages]
        names = [s.name for s in stages]
        self.assertLess(ids.index("S5"), ids.index("S6"),
                        "证据账本的输入是账本 + 报告，必须在 S5 之后")
        self.assertLess(ids.index("S6"), ids.index("S7"))
        self.assertEqual(names[-1], "跨仓升级")
        self.assertEqual(ids[-1], "S7")
        self.assertIn("S6", rebuild_all.STAGE_IDS)
        self.assertIn("S7", rebuild_all.STAGE_IDS)

    def test_s6_is_n_a_when_target_has_no_evidence_package(self):
        """下游项目没有 evidence/ 包 → n/a（不是红）。"""
        (self.root / "evidence" / "cli.py").unlink()
        result = rebuild_all.S6EvidenceLedger().evaluate(self._context())
        self.assertEqual(result["status"], "n/a")
        self.assertTrue(result["criteria_ok"])


class RebalAllLockAndRecheckTest(unittest.TestCase):
    """两个实战踩到的 bug 的回归测试。

    1. 只读模式（--check）曾经也去抢锁 → 「产证期间想看一眼链的状态」
       （或门禁的单元测试真跑入口）会被挡在门外，直接 exit 4。
       只读不写盘，本就不需要互斥。
    2. 阶段 execute 之后曾经不重新评估完成判据 → S4 执行 sync-tests 后
       投影已与报告一致，却仍按执行前读到的值判定为「判据不成立」，
       于是每次跑都 exit 2，即使链其实已经一致。

    本类所有用例都**只针对临时仓**（``--target`` 指向 ``self.root``），不碰真仓。
    原因（自指陷阱，2026-11-28 产证实测）：

    * ``RebuildAll.run()`` 会取 ``<target>/.git/rebuild_all.lock`` 的排他锁。
      target 若指向**真仓**，产证期间父进程（入口）正持有真仓那把锁 →
      子进程里的用例抢锁失败 → ``run()`` 提前返回 EXIT_LOCK、payload 为空 →
      用例直接报错。本地单跑没有别的持锁者，所以是「本地绿、产证红」。
    * 更深一层：即使锁不冲突，也不能断言「真仓此刻是绿的」——产证期间真仓
      处于**半更新过渡态**（账本正在重算、护栏暂时红），而且**会自我维持**
      （用例红 → 报告 fail → 链更红 → 下一轮继续红）。
    所以这类用例只验证**行为**（阶段执行后会重新评估判据），判据输入全部
    来自假阶段，与真仓状态无关。
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"
        (self.root / "governance").mkdir(parents=True)
        (self.root / "tests").mkdir()
        (self.root / "scripts").mkdir()
        (self.root / ".git").mkdir()
        (self.root / "governance" / "registry.json").write_text("{}", encoding="utf-8")
        (self.root / "governance" / "DECISION_LEDGER.json").write_text("{}", encoding="utf-8")
        (self.root / "tests" / "test_x.py").write_text("x = 1\n", encoding="utf-8")
        (self.root / "scripts" / "run_tests.py").write_text("", encoding="utf-8")
        # S0 预检要求的两个脚本在 **governance/** 下（见 rebuild_all 的
        # TOOL_BUILD_MODEL / TOOL_VERIFY_LEDGER 常量）—— 放错位置的话 S0 直接
        # 判「前置不满足」，用例会因为**别的原因**退出，测不到本该测的东西。
        (self.root / "governance" / "verify_ledger.py").write_text("", encoding="utf-8")
        (self.root / "governance" / "build_capability_model.py").write_text(
            "", encoding="utf-8")
        # S0 预检还要求 target 是**可读的 git 仓**（git ls-files 必须成功）。
        # 只 mkdir 一个 .git 目录不够 —— git 会报「not a git repository」。
        try:
            subprocess.run(["git", "init", "-q", str(self.root)], check=True,
                           capture_output=True)
        except (OSError, subprocess.CalledProcessError) as exc:  # pragma: no cover
            self.skipTest(f"临时仓无法 git init（{exc}）")

    def _options(self, **opts):
        args = rebuild_all.build_parser().parse_args([])
        # target 必须指向临时仓：run() 会取 <target>/.git/rebuild_all.lock 的
        # 排他锁，而产证期间父进程（入口）正持有**真仓**那把锁 —— 同仓抢锁
        # 必然冲突（本地单跑不冲突、产证里必冲突，就是这个原因）。
        args.target = str(self.root)
        args.check = bool(opts.pop("check", False))
        args.approved_by = opts.pop("approved_by", "tester")
        for key, value in opts.items():
            setattr(args, key, value)
        return args

    @unittest.skipIf(fcntl is None, "非 POSIX 平台无 flock")
    def test_read_only_check_does_not_need_the_lock(self):
        """只读检查在别人持锁时必须照常跑（它不写任何东西）。

        持锁者与入口指向**同一个**临时仓：这样这条用例才真的在测「只读路径
        不抢锁」（旧版持锁在临时仓、入口却指向真仓 → 两者压根不是一把锁，
        测了个寂寞）。
        """
        lock_path = self.root / ".git" / "rebuild_all.lock"
        fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            rebuild = rebuild_all.RebuildAll(self._options(check=True))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = rebuild.run()
            self.assertNotEqual(code, rebuild_all.EXIT_LOCK,
                                "只读检查不应因锁冲突失败")
            self.assertNotIn("锁冲突", out.getvalue() + err.getvalue(),
                             "只读检查不应出现锁冲突")
        finally:
            os.close(fd)

    def test_stage_reassesses_criteria_after_execute(self):
        """execute 之后必须重新评估判据 —— 达成即判一致，不再报 needs_run。

        2026-11-28 D-3 语义变更：**跑过**的阶段状态保留 ``ran``（不再被覆蓋成
        ``skipped``）——它真的跑了（产证一次 42 分钟），说成「跳过」就是撒谎。
        判据本身仍以复评（执行后）的事实为准。

        为什么本用例不能依赖真仓（自指陷阱，见本类 docstring）
        ------------------------------------------------------
        ``run()`` 会抢 ``<target>/.git/rebuild_all.lock``：target 指向真仓时，
        产证期间父进程（入口）正持有那把锁 → 本用例抢锁失败 → ``run()`` 提前
        返回 EXIT_LOCK、payload 为空 → 用例直接报错（本地单跑却绿）。
        就算锁不冲突，也不能断言「真仓此刻是绿的」：产证期间真仓处于半更新
        过渡态，且会自我维持（用例红 → 报告 fail → 链更红 → 下一轮继续红）。
        所以 target 固定指向临时仓、判据输入全部来自假阶段 —— 本用例验证的是
        **行为**，不是「真仓此刻的状态」。
        """
        calls: list[str] = []

        class FakeStage(rebuild_all.Stage):
            id = "FX"
            name = "假阶段"

            def evaluate(self, ctx):
                calls.append("evaluate")
                if len(calls) == 1:
                    return rebuild_all._result("needs_run", "执行前不成立", {},
                                               criteria_ok=False)
                return rebuild_all._result("skipped", "执行后成立", {},
                                           criteria_ok=True)

            def execute(self, ctx):
                calls.append("execute")
                return rebuild_all._result("ran", "做了", {}, criteria_ok=False)

        rebuild = rebuild_all.RebuildAll(self._options())
        stage = FakeStage()
        rebuild.stages = [stage]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = rebuild.run()
        self.assertEqual(code, rebuild_all.EXIT_OK,
                         "跑过的阶段判据一致时入口应判绿（抢锁/前置失败都说明"
                         "用例又依赖上了真仓状态）")
        result = rebuild.payload["stages"][0]
        self.assertIn("execute", calls, "阶段没有真正执行")
        self.assertEqual(result["status"], "ran",
                         "跑过的阶段应保留 ran，不得被覆写成 skipped")
        self.assertTrue(result["reassessed"], "跑过的阶段必须标记复评过")
        self.assertTrue(result["criteria_ok"],
                        "执行后判据已达成，判据位必须为真")
        self.assertEqual(rebuild.payload["summary"]["skipped"], 0,
                         "跑过的阶段不得计入 skipped")
        self.assertEqual(rebuild.payload["summary"]["estimated_saved_minutes"], 0.0,
                         "跑过的阶段不得算成「省下的时间」")

    def test_reassess_semantics_are_identical_on_both_paths(self):
        """``run()`` 路径与 ``_run_stage()`` 路径的复评语义必须一致。

        这条用例把「产品行为」钉死：两条路径都走同一个 ``_execute_stage()``，
        所以「跑过 → status 保留 ran + reassessed + criteria_ok=True」在两处
        必须逐字相同。若哪天有人只改其中一条路径，这里立刻红。
        """
        def make_stage(calls: list[str]):
            class FakeStage(rebuild_all.Stage):
                id = "FX"
                name = "假阶段"

                def evaluate(self, ctx):
                    calls.append("evaluate")
                    if len(calls) == 1:
                        return rebuild_all._result("needs_run", "执行前不成立", {},
                                                   criteria_ok=False)
                    return rebuild_all._result("skipped", "执行后成立", {},
                                               criteria_ok=True)

                def execute(self, ctx):
                    calls.append("execute")
                    return rebuild_all._result("ran", "做了", {}, criteria_ok=False)

            return FakeStage()

        calls_run: list[str] = []
        rebuild = rebuild_all.RebuildAll(self._options())
        rebuild.stages = [make_stage(calls_run)]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rebuild.run()
        via_run = rebuild.payload["stages"][0]

        calls_direct: list[str] = []
        rebuild2 = rebuild_all.RebuildAll(self._options())
        via_direct = rebuild2._run_stage(make_stage(calls_direct))

        for key in ("status", "criteria_ok", "reassessed"):
            self.assertEqual(via_run[key], via_direct[key],
                             f"两条路径的 {key} 不一致：复评语义必须只有一份")
        self.assertEqual(via_run["status"], "ran",
                         "跑过的阶段在两条路径上都必须保留 ran（D-3）")
        self.assertTrue(via_direct["reassessed"])
        self.assertTrue(via_direct["criteria_ok"])



class ContextInvalidateTest(unittest.TestCase):
    """事实源缓存的失效语义 —— 一类会「靜悄悄地一直不對」的缺陷。

    階段 execute 之後若不失效緩存，evaluate 讀到的仍是**執行前**的舊值 →
    階段永遠報「判據不成立」→ 每次跑都 exit 2，即使鏈其實已經一致。
    2026-11-28 實戰連踩兩次：先踩「執行後不重新評估」，修完又踩「重新評估
    但讀的是緩存裡的舊值」。這裡把「失效後能讀到新值」固化成測試。
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"
        (self.root / "governance").mkdir(parents=True)
        self.ledger_path = self.root / "governance" / "DECISION_LEDGER.json"
        self.ledger_path.write_text('{"v": 1}', encoding="utf-8")

    def _ctx(self):
        args = rebuild_all.build_parser().parse_args([])
        args.approved_by = "tester"
        runner = rebuild_all.CommandRunner(self.root)
        return rebuild_all.Context(self.root, "tester", runner, args)

    def test_invalidate_makes_facts_reload_from_disk(self):
        ctx = self._ctx()
        self.assertEqual(ctx.ledger, {"v": 1})
        self.ledger_path.write_text('{"v": 2}', encoding="utf-8")
        self.assertEqual(ctx.ledger, {"v": 1}, "缓存期内应仍是旧值")
        ctx.invalidate()
        self.assertEqual(ctx.ledger, {"v": 2},
                         "失效后必须读到磁盘上的新值，否则阶段会永远误判")

    def test_stage_sees_updated_facts_after_execute(self):
        """端到端语义：execute 改写事实源 → 重新评估必须看到新值。"""
        ctx = self._ctx()
        seen: list[object] = []
        ledger_path = self.ledger_path

        class FakeStage(rebuild_all.Stage):
            id = "FX"
            name = "假阶段"

            def evaluate(self, c):
                seen.append((c.ledger or {}).get("v"))
                if len(seen) == 1:
                    return rebuild_all._result("needs_run", "执行前不成立", {},
                                               criteria_ok=False)
                return rebuild_all._result("skipped", "执行后成立", {},
                                           criteria_ok=True)

            def execute(self, c):
                ledger_path.write_text('{"v": 2}', encoding="utf-8")
                return rebuild_all._result("ran", "改了账本", {}, criteria_ok=False)

        args = rebuild_all.build_parser().parse_args([])
        args.approved_by = "tester"
        # target 必须指向临时仓：RebuildAll.run() 会取 <target>/.git/rebuild_all.lock
        # 的排他锁，而产证时父进程（入口）正持有真仓那把锁 —— 同仓抢锁必然冲突
        # （本地单跑不冲突、产证里必冲突，就是这个原因）。
        args.target = str(self.root)
        rebuild = rebuild_all.RebuildAll(args, runner=rebuild_all.CommandRunner(self.root))
        rebuild.ctx = ctx
        rebuild.stages = [FakeStage()]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rebuild.run()
        result = rebuild.payload["stages"][0]
        self.assertEqual(seen[0], 1)
        self.assertEqual(seen[1], 2, "重新评估必须看到 execute 写下的新值")
        self.assertEqual(result["status"], "ran",
                         "跑过的阶段保留 ran（它真的执行了）")
        self.assertTrue(result["criteria_ok"])


# --------------------------------------------------------------------------
# QA 验收发现的 4 个缺陷（D-2 / D-3 / D-4 / D-5）的回归测试
# --------------------------------------------------------------------------

class ReassessTruthfulnessTest(RebuildAllStagesTest):
    """D-2（严重）：执行后的复评必须读**执行后**的事实，且结果双向落地。

    缺陷原文：入口在自己的输出里说假话，并且能在链已经坏掉时判出绿灯。
    QA 复现：把 ``work_panel.py`` 的投影摘要算错（注入真实世界的 bug），
    跑 ``--stages S4 --force``，入口 exit 0 且声称「记录与声明一致」，
    而磁盘实况是账本 source_sha256=0000…、报告摘要=09fc…。

    两个根因：
      1. execute 内部复评读的是**执行前**的缓存旧值；
      2. 复评结果**只升不降**（只在 skipped 时覆盖结果）。
    """

    def test_s4_must_detect_the_projection_its_own_execute_broke(self):
        """execute 把账本投影写歪 → 阶段必须判红，证据必须是执行后的事实。"""
        def break_projection(joined, argv):
            if "work_panel.py" in joined and "sync-tests" in joined:
                path = self.root / "governance" / "DECISION_LEDGER.json"
                ledger = json.loads(path.read_text(encoding="utf-8"))
                ledger["test_results"]["source_sha256"] = "0" * 64
                path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2),
                                encoding="utf-8")

        runner = self._runner(on_command=break_projection)
        rebuild = self._rebuild(runner=runner, force=True, stages="S4")
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = rebuild.run()

        stage = rebuild.payload["stages"][0]
        self.assertNotEqual(code, rebuild_all.EXIT_OK,
                            "链已被 execute 弄歪却判绿 = 撒谎")
        self.assertEqual(code, rebuild_all.EXIT_DRIFT)
        self.assertFalse(stage["criteria_ok"],
                         "判据不成立必须如实反映（不能停在 execute 的乐观结论）")
        self.assertEqual(stage["status"], "needs_run")
        # 证据必须是**执行后**的事实（坏值），不是执行前缓存里的好值。
        self.assertEqual(stage["evidence"]["ledger_source_sha256"], "0" * 64)
        self.assertNotEqual(stage["evidence"]["ledger_source_sha256"],
                            stage["evidence"]["report_source_sha256"],
                            "证据取的是执行前的旧值 = 复评读到了缓存")
        # 人读输出也不许出现「一致」这种安心话术。
        text = buffer.getvalue()
        self.assertNotIn("记录与声明一致", text,
                         "人读输出仍在声称一致 = 撒谎")

    def test_recheck_verdict_must_be_landed_in_both_directions(self):
        """复评判 needs_run / failed → 结果必须降级落地（不能只升不降）。"""
        for verdict, expect_status, expect_code in (
                ("needs_run", "needs_run", rebuild_all.EXIT_DRIFT),
                ("failed", "failed", rebuild_all.EXIT_TOOL)):
            with self.subTest(verdict=verdict):
                class FakeStage(rebuild_all.Stage):
                    id = "FX"
                    name = "假阶段"

                    def __init__(self, verdict):
                        self.verdict = verdict
                        self.calls = 0

                    def evaluate(self, ctx):
                        self.calls += 1
                        if self.calls == 1:
                            return rebuild_all._result("needs_run", "执行前不成立",
                                                       {}, criteria_ok=False)
                        return rebuild_all._result(self.verdict, "执行后不成立",
                                                   {}, criteria_ok=False)

                    def execute(self, ctx):
                        # execute 自以为成功（乐观结论）——复评必须能推翻它。
                        return rebuild_all._result("ran", "自称做成了", {},
                                                   criteria_ok=True)

                rebuild = self._rebuild()
                rebuild.stages = [FakeStage(verdict)]
                code = self._run_quiet(rebuild)
                stage = rebuild.payload["stages"][0]
                self.assertEqual(stage["status"], expect_status,
                                 "复评的负面结论必须落地（只升不降 = 撒谎）")
                self.assertFalse(stage["criteria_ok"])
                self.assertEqual(code, expect_code)

    def test_execute_failure_is_not_downgraded_by_the_recheck(self):
        """execute 本身失败（工具报错）→ 复评不得把它降级成 needs_run。"""
        class FakeStage(rebuild_all.Stage):
            id = "FX"
            name = "假阶段"

            def evaluate(self, ctx):
                return rebuild_all._result("needs_run", "不成立", {},
                                           criteria_ok=False)

            def execute(self, ctx):
                return rebuild_all._result("failed", "工具报错", {},
                                           criteria_ok=False)

        rebuild = self._rebuild()
        rebuild.stages = [FakeStage()]
        code = self._run_quiet(rebuild)
        stage = rebuild.payload["stages"][0]
        self.assertEqual(stage["status"], "failed")
        self.assertEqual(code, rebuild_all.EXIT_TOOL)


class RanVsSkippedTest(RebuildAllStagesTest):
    """D-3（一般）：「跑过」被记成「跳过」→ 小结与「省了多少」都是假的。

    QA 实测：同一份 JSON 里 S3 duration_s=2510.571（42 分钟）、writes=2，
    人读输出却说「[SKIP] S3 产证 … 跳过节省约 25 分钟」，而且人读输出里
    根本没有耗时栏位。
    """

    def _fake_ran_stage(self):
        class FakeStage(rebuild_all.Stage):
            id = "FX"
            name = "假阶段"

            def evaluate(self, ctx):
                return rebuild_all._result("skipped", "判据成立", {"ok": True},
                                           criteria_ok=True)

            def execute(self, ctx):
                return rebuild_all._result("ran", "真的跑了 42 分钟", {"ok": True},
                                           criteria_ok=True)

        return FakeStage()

    def test_ran_stage_keeps_ran_status_and_is_not_counted_as_saved(self):
        """跑过的阶段：status=ran、标 reassessed、不计入 skipped、不算节省。"""
        rebuild = self._rebuild(force=True)
        rebuild.stages = [self._fake_ran_stage()]
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            rebuild.run()

        stage = rebuild.payload["stages"][0]
        summary = rebuild.payload["summary"]
        self.assertEqual(stage["status"], "ran")
        self.assertTrue(stage["executed"])
        self.assertTrue(stage["reassessed"])
        self.assertEqual(summary["skipped"], 0)
        self.assertEqual(summary["ran"], 1)
        self.assertEqual(summary["estimated_saved_minutes"], 0.0,
                         "跑过的阶段不得算成「省下的时间」")
        self.assertEqual(summary["executed"], 1)

    def test_human_output_shows_duration_and_never_claims_a_ran_stage_was_skipped(self):
        """人读输出必须有耗时；跑过的阶段不得被说成「跳过」。"""
        rebuild = self._rebuild(force=True)
        rebuild.stages = [self._fake_ran_stage()]
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            rebuild.run()
        text = buffer.getvalue()

        self.assertIn("耗时", text, "人读输出必须给出耗时")
        self.assertIn("跑过（复评后一致）", text)
        self.assertNotIn("[SKIP]", text,
                         "跑过的阶段不得在人读输出里说成「跳过」")

    def test_real_s3_that_actually_ran_is_reported_as_ran(self):
        """真跑一次产证：S3 状态必须是 ran，且不得计入「跳过节省」。"""
        runner = self._runner(report_builder=lambda: _make_report(self.root))
        rebuild = self._rebuild(runner=runner, force=True, stages="S3")
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            rebuild.run()

        stage = rebuild.payload["stages"][0]
        summary = rebuild.payload["summary"]
        self.assertEqual(stage["status"], "ran")
        self.assertTrue(stage["executed"])
        self.assertTrue(stage["reassessed"])
        self.assertEqual(summary["skipped"], 0)
        self.assertEqual(summary["estimated_saved_minutes"], 0.0)
        self.assertIn("耗时", buffer.getvalue())

    def test_a_stage_that_never_ran_is_still_counted_as_saved(self):
        """真的没跑的阶段才算节省（对照用例，防止把 saved 算成 0 的假修）。"""
        rebuild = self._rebuild(check=True)
        self._run_quiet(rebuild)
        summary = rebuild.payload["summary"]
        self.assertGreater(summary["skipped"], 0)
        self.assertGreater(summary["estimated_saved_minutes"], 0.0)
        self.assertEqual(summary["executed"], 0)


class HumanOutputTruthfulnessTest(RebuildAllStagesTest):
    """D-4（轻微）：人读输出要点名变化文件；键名要与 JSON 一致。"""

    def test_human_output_must_name_the_changed_file(self):
        """规格 A4：篡改报告里某个文件的 sha256 → 人读输出必须点名那个文件。"""
        self.repo.tamper_report_digest()
        rebuild = self._rebuild(check=True)
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = rebuild.run()
        text = buffer.getvalue()

        self.assertEqual(code, rebuild_all.EXIT_DRIFT)
        self.assertIn("tests/test_alpha.py", text,
                      "人读输出必须点名是哪个文件变了（只给「变更 1」等于没说）")
        self.assertIn("变更", text)

    def test_failure_state_table_keys_match_the_json_payload(self):
        """人读输出的键名必须与 JSON 的 failure_state 逐字一致。"""
        self.repo.tamper_report_digest()
        rebuild = self._rebuild(check=True)
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            rebuild.run()
        text = buffer.getvalue()
        state = rebuild.payload["failure_state"]

        self.assertIn("stale_artifacts", state, "JSON 侧键名")
        for key in state:
            self.assertIn(f"  {key.ljust(15)}:", text,
                          f"人读输出缺少与 JSON 同名的键：{key}")
        self.assertNotIn("\n  stale:", text,
                         "人读输出的键名 stale 与 JSON 的 stale_artifacts 不一致")


class OrphanAndTempFileTest(RebuildAllStagesTest):
    """D-5（轻微）：入口被杀 → 孤儿进程 + 临时文件竞态。"""

    def test_temp_report_path_is_exclusive_per_run(self):
        """两次运行的临时报告路径必须不同（孤儿与新实例不能抢同一个文件）。"""
        paths = []
        for _ in range(2):
            runner = self._runner(report_builder=lambda: _make_report(self.root))
            context = self._context(runner=runner)
            rebuild_all.S3Evidence().execute(context)
            calls = [c for c in runner.calls if "run_tests.py" in " ".join(c)]
            self.assertTrue(calls, "产证没有真正执行")
            argv = calls[0]
            paths.append(Path(argv[argv.index("--out") + 1]))

        self.assertNotEqual(paths[0], paths[1],
                            "两次运行共用同一个临时路径 → 孤儿与新实例会竞态")
        for path in paths:
            self.assertTrue(path.name.startswith(rebuild_all.REPORT_TMP_PREFIX),
                            f"临时报告名必须带独占前缀：{path.name}")
            self.assertEqual(path.parent.name, "governance",
                             "临时报告必须与线上报告同目录（os.replace 原子性）")

    def test_signal_handlers_are_registered_during_the_run(self):
        """入口必须注册 SIGTERM / SIGINT 处理器（否则留下继续跑的孤儿）。"""
        seen: dict = {}

        class SpyRunner(FakeRunner):
            def run(self, argv, cwd=None, timeout=None):
                seen["term"] = signal.getsignal(signal.SIGTERM)
                seen["int"] = signal.getsignal(signal.SIGINT)
                return super().run(argv, cwd=cwd, timeout=timeout)

        runner = SpyRunner(self.root, responses=self.repo.responses())
        rebuild = self._rebuild(runner=runner)
        before_term = signal.getsignal(signal.SIGTERM)
        before_int = signal.getsignal(signal.SIGINT)
        self._run_quiet(rebuild)

        self.assertNotEqual(seen.get("term"), signal.SIG_DFL,
                            "运行期间必须注册 SIGTERM 处理器")
        self.assertTrue(callable(seen.get("term")),
                        "SIGTERM 处理器必须是可调用的函数")
        self.assertNotEqual(seen.get("int"), signal.SIG_DFL,
                            "运行期间必须注册 SIGINT 处理器")
        # 跑完必须把原处理器还回去（不污染调用方的进程状态）。
        self.assertIs(signal.getsignal(signal.SIGTERM), before_term)
        self.assertIs(signal.getsignal(signal.SIGINT), before_int)

    def test_signal_handler_terminates_the_child_process_group(self):
        """信号处理必须真的把子进程组带走（否则孤儿继续跑）。"""
        calls: list[str] = []

        class SpyRunner(rebuild_all.CommandRunner):
            def cleanup(self):
                calls.append("cleanup")
                return 1

        rebuild = self._rebuild(runner=SpyRunner(self.root))
        killed = rebuild._handle_signal(signal.SIGTERM)
        self.assertEqual(killed, 1)
        self.assertEqual(calls, ["cleanup"])

    def test_kill_live_stops_the_running_child_process(self):
        """真跑一次：kill_live 必须让正在跑的子进程停下（而不是变孤儿）。"""
        runner = rebuild_all.CommandRunner(self.root)
        done: dict = {}

        def worker():
            done["res"] = runner.run(
                [sys.executable, "-c", "import time; time.sleep(60)"],
                cwd=self.root)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        deadline = time.time() + 10
        while runner._live is None and time.time() < deadline:
            time.sleep(0.02)
        self.assertIsNotNone(runner._live, "子进程没有启动")
        pid = runner._live.pid

        self.assertEqual(runner.kill_live(), 1)
        thread.join(timeout=15)
        self.assertFalse(thread.is_alive(), "子进程没有被带走")
        with self.assertRaises(OSError):
            os.kill(pid, 0)  # 进程必须已经消失（不是变成孤儿继续跑）


class TestJobsScopeTest(unittest.TestCase):
    """``LEDGER_TEST_JOBS`` 只对入口自己所在的仓生效，不带给别的目标。"""

    def _seen_by_run_tests(self, *, own_repo: bool) -> str:
        with tempfile.TemporaryDirectory() as td:
            root, seen = Path(td) / "repo", Path(td) / "seen"
            FakeRepo(root)
            _write(root / "scripts" / "run_tests.py",
                   "import os, sys\n"
                   f"open({str(seen)!r}, 'w').write(os.environ.get('LEDGER_TEST_JOBS', 'unset'))\n"
                   "sys.exit(1)\n")
            entry = ROOT / "scripts" / "rebuild_all.py"
            if own_repo:
                _write(root / "scripts" / "rebuild_all.py", entry.read_text(encoding="utf-8"))
                entry = root / "scripts" / "rebuild_all.py"
            res = subprocess.run(
                [sys.executable, str(entry), "--target", str(root), "--stages", "S3", "--force",
                 "--approved-by", "t"],
                env=dict(os.environ, LEDGER_TEST_JOBS="auto", PYTHONDONTWRITEBYTECODE="1"),
                capture_output=True, text=True, timeout=120)
            self.assertTrue(seen.is_file(), res.stdout + res.stderr)
            return seen.read_text(encoding="utf-8")

    def test_other_target_does_not_inherit_parallel_switch(self):
        self.assertEqual(self._seen_by_run_tests(own_repo=False), "unset")

    def test_own_repo_keeps_parallel_switch(self):
        self.assertEqual(self._seen_by_run_tests(own_repo=True), "auto")


if __name__ == "__main__":
    unittest.main()
