"""证据强度诊断判据：从唯一权威位置 import，跑正负用例 + 副本唯一性。

阶段 1 的判据实现只有一份字节：``scripts/evidence_strength.py``。阶段 2 若
``git mv`` 到 ``templates/``，也必须保留同一份字节——「诊断说有、护栏说无」
在结构上不得发生。本组用例钉住两件事：

1) 五种失效模式各自被独立判出，正常能力不误伤；真实仓的权威口径为
   authoritative，且已知三条 fail 恰为 BOARD.11 / VISUAL.12 / WORKBENCH.13；
2) 全仓 ``evidence_strength*.py`` 全部同 sha256，import 只落到权威位置。

本诊断是 shadow：判据判 fail 不等于门禁失败，门禁侧另有测试钉住这一点。
"""
MODULE_ID = "core"

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# 自算 ROOT：既支持 `unittest discover -s tests`，也支持 `-m unittest tests.core.*`
# （后者不把 tests/ 放进 sys.path，依赖 _base 的测试在那种调用下会导入失败）。
ROOT = Path(__file__).resolve().parents[2]
for _extra in (ROOT / "scripts", ROOT / "templates", ROOT / "tests"):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

AUTHORITATIVE = ROOT / "scripts" / "evidence_strength.py"
_spec = importlib.util.spec_from_file_location("_es_authoritative", AUTHORITATIVE)
es = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(es)

# 历史三条红灯（2026-12-01）：已按证据归属拆分收口。
# 保留为回归基线——它们必须保持 pass，防止撞车/错领断言复发。
KNOWN_FIXED = {
    "METHOD.GOV.BOARD.11",
    "METHOD.GOV.VISUAL.12",
    "METHOD.GOV.WORKBENCH.13",
}

SHARED_TEST = '''"""共享测试档：各能力点的方法都在这里。"""
from __future__ import annotations
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


class SharedTest(unittest.TestCase):

    def test_alpha_contract(self):
        self.assertIn("ALPHA_MARKER", _read("scripts/alpha_impl.py"))

    def test_beta_contract(self):
        self.assertIn("BETA_MARKER", _read("scripts/beta_impl.py"))

    def test_gamma_contract(self):
        self.assertIn("GAMMA_MARKER", _read("scripts/gamma_impl.py"))

    def test_delta_contract(self):
        self.assertIn("DELTA_MARKER", _read("templates/page.template"))

    def test_epsilon_contract(self):
        self.assertIn("EPSILON_MARKER", _read("scripts/epsilon_impl.py"))
'''

IMPLS = {
    "scripts/alpha_impl.py": 'ALPHA_MARKER = "alpha 实现"\n',
    "scripts/beta_impl.py": 'BETA_MARKER = "beta 实现"\n',
    "scripts/gamma_impl.py": 'GAMMA_MARKER = "gamma 实现"\n',
    "scripts/decoy_impl.py": 'DECOY = "只是骨架检查器，没有关键实现"\n',
    "scripts/epsilon_impl.py": 'EPSILON_MARKER = "epsilon 实现"\n',
}


def _case_ids(*names: str) -> list[str]:
    return [f"_lld_test_shared_1.SharedTest.{n}" for n in names]


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _record(cap_code: str, cap_name: str, cases: list[str]) -> str:
    return (
        f"# {cap_name} 测试记录\n\n"
        f"- schema: ledger-test-record/1\n"
        f"- cap_code: {cap_code}\n"
        f"- cap_name: {cap_name}\n"
        f"- source_report: governance/test_report.json\n"
        f"- generated_at: 2026-11-28T21:02:00+08:00\n"
        f"- 覆盖: [\"tests/test_shared.py\"]\n"
        f"- 结果: {len(cases)} passed\n"
        f"- cases: {json.dumps(cases, ensure_ascii=False)}\n"
    )


def _sample(root: Path, caps: list[dict], records: dict[str, str],
            extra_files: dict[str, str] | None = None) -> dict:
    registry = {
        "project": {"code": "MIN", "name": "最小样例", "root": "."},
        "modules": [{"code": "CORE", "name": "核心", "caps": caps}],
    }
    files = {"tests/test_shared.py": SHARED_TEST, **IMPLS, **(extra_files or {})}
    for rel, text in files.items():
        _write(root, rel, text)
    for rel, text in records.items():
        _write(root, rel, text)
    _write(root, "governance/registry.json",
           json.dumps(registry, ensure_ascii=False, indent=2))
    return registry


def _cap(code: str, domain: str, impl: list[str], records: bool = True) -> dict:
    cap = {"code": code, "name": f"{domain} 能力", "domain": domain,
           "impl": impl, "tests": ["tests/test_shared.py"]}
    if records:
        cap["test_records"] = [f"docs/test_records/{code}_TEST_RECORD.md"]
    return cap


def _fm1(root: Path) -> dict:
    """证据不可区分：两条能力点拿到逐字相同的证据集合。"""
    codes = ("MIN.CORE.ALPHA.01", "MIN.CORE.BETA.02")
    caps = [_cap(codes[0], "ALPHA", ["scripts/alpha_impl.py"]),
            _cap(codes[1], "BETA", ["scripts/beta_impl.py"])]
    ids = _case_ids("test_alpha_contract", "test_beta_contract")
    return _sample(root, caps, {f"docs/test_records/{c}_TEST_RECORD.md":
                                _record(c, c.split(".")[-2], ids) for c in codes})


def _fm2(root: Path) -> dict:
    """证据与声明错配：impl 指向骨架检查器，自有断言却打在别的文件上。"""
    code = "MIN.CORE.GAMMA.03"
    return _sample(root, [_cap(code, "GAMMA", ["scripts/decoy_impl.py"])],
                   {f"docs/test_records/{code}_TEST_RECORD.md":
                    _record(code, "GAMMA", _case_ids("test_gamma_contract"))})


def _fm3(root: Path) -> dict:
    """记录侵占：beta 的记录把 alpha 的独占断言算成自己的（集合并不相同）。"""
    caps = [_cap("MIN.CORE.ALPHA.01", "ALPHA", ["scripts/alpha_impl.py"]),
            _cap("MIN.CORE.BETA.02", "BETA", ["scripts/beta_impl.py"])]
    records = {
        "docs/test_records/MIN.CORE.ALPHA.01_TEST_RECORD.md":
            _record("MIN.CORE.ALPHA.01", "ALPHA", _case_ids("test_alpha_contract")),
        "docs/test_records/MIN.CORE.BETA.02_TEST_RECORD.md":
            _record("MIN.CORE.BETA.02", "BETA",
                    _case_ids("test_alpha_contract", "test_beta_contract")),
    }
    return _sample(root, caps, records)


def _fm4(root: Path) -> dict:
    """载体形态失配：载体存在，但治理模型扫不到（非 .py 形态）。"""
    code = "MIN.CORE.DELTA.04"
    return _sample(
        root, [_cap(code, "DELTA", ["templates/page.template"])],
        {f"docs/test_records/{code}_TEST_RECORD.md":
         _record(code, "DELTA", _case_ids("test_delta_contract"))},
        {"templates/page.template": 'DELTA_MARKER = "模板形态的载体"\n'})


def _fm5(root: Path) -> dict:
    """声明的载体不存在。"""
    code = "MIN.CORE.EPSILON.05"
    return _sample(root, [_cap(code, "EPSILON", ["scripts/does_not_exist.py"])],
                   {f"docs/test_records/{code}_TEST_RECORD.md":
                    _record(code, "EPSILON", _case_ids("test_epsilon_contract"))})


def _na(root: Path) -> dict:
    """未声明 L4 记录 → na（不是 pass，也不是 fail）。"""
    return _sample(root, [_cap("MIN.CORE.ZETA.06", "ZETA",
                               ["scripts/alpha_impl.py"], records=False)], {})


class FixtureTest(unittest.TestCase):
    """五种失效模式独立可判 + 未声明证据归 na。"""

    def _run(self, builder) -> dict[str, dict]:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            registry = builder(root)
            return {r["code"]: r for r in es.evaluate(root, registry)}

    def test_fm1_indistinguishable_hits_s1_and_s3(self):
        rows = self._run(_fm1)
        for code in ("MIN.CORE.ALPHA.01", "MIN.CORE.BETA.02"):
            row = rows[code]
            self.assertEqual(row["verdict"], "fail", code)
            self.assertEqual(row["s1"], "fail", code)
            self.assertEqual(row["s2"], "pass", code)
            self.assertEqual(row["s3"], "fail", code)

    def test_fm2_carrier_mismatch_hits_s2_only(self):
        row = self._run(_fm2)["MIN.CORE.GAMMA.03"]
        self.assertEqual((row["s1"], row["s2"], row["s3"]),
                         ("pass", "fail", "pass"))
        self.assertEqual(row["verdict"], "fail")

    def test_fm3_cross_claim_hits_s3_only_on_thief(self):
        rows = self._run(_fm3)
        self.assertEqual(rows["MIN.CORE.ALPHA.01"]["verdict"], "pass")
        thief = rows["MIN.CORE.BETA.02"]
        self.assertEqual((thief["s1"], thief["s2"], thief["s3"]),
                         ("pass", "pass", "fail"))

    def test_fm4_unscannable_carrier_reports_carrier_form(self):
        row = self._run(_fm4)["MIN.CORE.DELTA.04"]
        self.assertEqual(row["verdict"], "fail")
        self.assertEqual(row["s2"], "fail")
        self.assertEqual(row["carrier_form"], "unscannable")
        self.assertEqual(row["impl_unscannable"], ["templates/page.template"])

    def test_fm5_missing_carrier_reports_carrier_form(self):
        row = self._run(_fm5)["MIN.CORE.EPSILON.05"]
        self.assertEqual(row["verdict"], "fail")
        self.assertEqual(row["s2"], "fail")
        self.assertEqual(row["carrier_form"], "missing")
        self.assertEqual(row["missing_carriers"], ["scripts/does_not_exist.py"])

    def test_no_l4_record_is_na_not_pass(self):
        row = self._run(_na)["MIN.CORE.ZETA.06"]
        self.assertEqual(row["s1"], "na")
        self.assertEqual(row["s2"], "na")
        self.assertEqual(row["verdict"], "na")


class RealRepoTest(unittest.TestCase):
    """权威口径 + 历史三条红灯已收口 + 零误伤（诊断版不阻断，只报事实）。"""

    def test_real_repo_uses_authoritative_scannability(self):
        registry = json.loads((ROOT / "governance" / "registry.json").read_text(encoding="utf-8"))
        rows = es.evaluate(ROOT, registry)
        self.assertTrue(rows)
        self.assertEqual({r["scannability_source"] for r in rows}, {"authoritative"},
                         "真实仓必须走 binding_advisory.SymbolIndex 口径，不得用 .py 形态兜底")

    def test_real_repo_has_zero_failed_green_lights(self):
        registry = json.loads((ROOT / "governance" / "registry.json").read_text(encoding="utf-8"))
        rows = es.evaluate(ROOT, registry)
        failed = {r["code"] for r in rows if r["verdict"] == "fail"}
        self.assertEqual(failed, set(),
                         "历史三条红灯已收口；若再出 fail，必须是新问题而不是旧账复发")
        by_code = {r["code"]: r for r in rows}
        for code in KNOWN_FIXED:
            self.assertEqual(by_code[code]["verdict"], "pass", code)
        self.assertGreaterEqual(sum(1 for r in rows if r["verdict"] != "na"), 20)

    def test_cli_reports_zero_fail_and_does_not_touch_gate(self):
        proc = subprocess.run([sys.executable, str(AUTHORITATIVE), "--root", str(ROOT)],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, "诊断 CLI 用 exit 1 表示有 fail；当前应为零")
        self.assertIn("合计：", proc.stdout)
        self.assertIn("fail 0 个", proc.stdout)
        for code in KNOWN_FIXED:
            self.assertIn(code, proc.stdout)
        self.assertNotIn("[EVID-STRENGTH]", proc.stdout,
                         "前缀由 check.sh 的 shadow 阶段加，判据本体不得自称门禁输出")


class AuthorityTest(unittest.TestCase):
    """唯一性：判据实现只有一份字节，import 只能落到权威位置。"""

    def test_all_copies_are_byte_identical_and_authority_is_unique(self):
        copies = [p for p in ROOT.rglob("evidence_strength*.py")
                  if ".git" not in p.parts and "__pycache__" not in p.parts]
        self.assertIn(AUTHORITATIVE, copies, "权威位置的实现文件缺失")
        digests = {hashlib.sha256(p.read_bytes()).hexdigest() for p in copies}
        self.assertEqual(len(digests), 1,
                         f"副本字节分叉：{[str(p) for p in copies]}")
        # 治理可见目录里只允许一份权威位置；其余安装副本若有也必须逐字相同。
        drift = [p for p in copies
                 if p.resolve() != AUTHORITATIVE.resolve()
                 and p.parent in (ROOT / "scripts", ROOT / "templates", ROOT / "governance")]
        self.assertEqual(drift, [], f"治理可见目录出现第二份判据实现：{drift}")

        import evidence_strength as normal  # noqa: F401
        self.assertEqual(Path(normal.__file__).resolve(), AUTHORITATIVE.resolve(),
                         "普通 import 必须落到权威位置，不能被同名文件截胡")

    def test_authoritative_module_exposes_public_judges(self):
        for name in ("evaluate", "load_caps", "parse_record_cases", "_scannable_carriers"):
            self.assertTrue(callable(getattr(es, name, None)), f"权威实现缺少 {name}")


if __name__ == "__main__":
    unittest.main()
