"""`scripts/ontology.py` 的 generated_synced 判据回归测试（缺陷一：子串碰撞误报）。

背景
----
`check` 同时报两个**互相独立**的事实：

    ok               = 本体层是否完全自洽（任何错误都让 ok=false）
    generated_synced = 派生只读文件（verification/generated/ONTOLOGY.json|.md）是否与权威源同步

这两个字段语义不同，不能互相推导。2026-11-28 实测踩到的坑（假阴性）::

    python3 scripts/ontology.py check --json           # ok=true  generated_synced=true
    python3 scripts/ontology.py check --target . --json # ok=false generated_synced=false
    errors: ["undeclared_entity: 未声明实体：账本顶层键 'docs' 不在 ONTOLOGY.entity_types/ledger_top_fields"]

派生文件与重算 build 的结果**逐字节相同**，却报「派生不同步」。

根因：旧判据用 ``"ONTOLOGY." in e`` 扫全部 errors，而上面那条错误的
**症状文本里恰好含子串 ``ONTOLOGY.``**——它跟派生毫无关系，却被误判成
派生漂移。

修法：派生不同步的错误**全集只有 4 条**（模块级常量
``_GENERATED_SYNC_ERRORS``），判据改为**精确相等**匹配：不用子串、不用
``startswith``、不用宽正则——必须能区分「派生不同步」与「别的错误恰好提到
ONTOLOGY 这个词」。

本组用例钉住三条纪律：

1. 正向回归：errors 里含 ``ONTOLOGY.`` 的**别的**错误 → ``generated_synced``
   仍为 ``true``（派生文件本身没问题）；
2. 负向：4 条真错误任一出现 → ``generated_synced`` 必为 ``false``；
3. ``ok`` 的语义**不变**：任何错误都让 ``ok=false``——不许为了让 ok 变绿
   而去改 ok 的含义。

隔离纪律：全部在临时目录构造，**绝不写真实仓库的 docs/generated/**；
测试不依赖真实仓库的派生文件是否新鲜（那会让别人改一次 STANDARD.md
就把本用例变红）。
"""
MODULE_ID = "core"

import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ONTO_SCRIPT = ROOT / "scripts" / "ontology.py"

# build() 的权威源：ontology.py 只读这 8 个文件来抽 TBox。
# 必须与 scripts/ontology.py 的 SOURCE_FILES 保持同名单——
# 但不 import 它（避免把整条 import 链拉起来）；漏一个 → build() ValueError。
# 临时目录里必须原样复制，否则 build() 抽不出取值域（ValueError）。
SOURCE_FILES = (
    "docs/STANDARD.md",
    "scripts/work_panel.py",
    "scripts/scenario_matrix.py",
    "scripts/ledger_feedback.py",
    "scripts/agent_gateway.py",
    "templates/build_capability_model.py",
    "templates/verify_ledger.py",
    "templates/registry_codec.py",
    "blueprint/graph.py",
)

# 夹具自检：临时仓的来源名单必须与权威源 SOURCE_FILES 逐字一致。
# 用 AST 抽而不 import——名单是纯文本事实（2026-11-29 收编 System/Component/
# depends 时漏抄 blueprint/graph.py，6 例全红才暴露名单会被悄悄改）。
import ast as _ast  # noqa: E402


def _authority_source_files() -> tuple:
    tree = _ast.parse(ONTO_SCRIPT.read_text(encoding="utf-8"))
    for node in tree.body:
        name = None
        value = None
        if isinstance(node, _ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], _ast.Name):
            name, value = node.targets[0].id, node.value
        elif isinstance(node, _ast.AnnAssign) and isinstance(node.target, _ast.Name) \
                and node.value is not None:
            name, value = node.target.id, node.value
        if name == "SOURCE_FILES" and value is not None:
            pairs = _ast.literal_eval(value)
            return tuple(rel for rel, _role in pairs)
    raise AssertionError("scripts/ontology.py 里找不到 SOURCE_FILES 常量")


assert SOURCE_FILES == _authority_source_files(), (
    "夹具的 SOURCE_FILES 与 scripts/ontology.py 的权威名单不一致："
    f"夹具={SOURCE_FILES} 权威={_authority_source_files()}")

# 那条「恰好含子串 "ONTOLOGY." 但与派生毫无关系」的真实错误原文。
# 它是本缺陷的**证物**：只要判据还在用子串匹配，它就会把 generated_synced
# 误判成 false。
UNDECLARED_ENTITY_ERROR = (
    "undeclared_entity: 未声明实体：账本顶层键 'zz_undeclared_probe' "
    "不在 ONTOLOGY.entity_types/ledger_top_fields"
)


def _load(name: str, path: Path):
    """按路径加载权威源（不能靠 sys.path 顺序：同名副本不止一份）。"""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ONTO = _load("ontology_under_test", ONTO_SCRIPT)


class OntologySyncFlagTest(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="onto-sync-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

        # 临时「方法论仓」：只放 build() 真正读的 7 个权威源。
        self.root = self.tmp / "repo"
        for rel in SOURCE_FILES:
            dst = self.root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, dst)

        # 临时「目标项目」：账本顶层有一个未声明的键
        # → 触发 undeclared_entity（症状里含子串 "ONTOLOGY."）。
        # 原证物用 'docs'；本体收编 docs 后它已合法，换一个确实未声明的键，
        # 保持同一类负向探针（探针类型比具体键名重要）。
        self.target = self.tmp / "P"
        gov = self.target / "governance"
        gov.mkdir(parents=True)
        (gov / "DECISION_LEDGER.json").write_text(
            json.dumps({"ledger_version": "1.0", "title": "夹具",
                        "zz_undeclared_probe": {}},
                       ensure_ascii=False),
            encoding="utf-8")

        self.write_derived()

    # ---------------------------------------------------------------- 夹具

    def write_derived(self) -> dict:
        """把与权威源**一致**的派生只读文件写进临时目录。"""
        onto = ONTO.build(self.root)
        out = self.root / "verification" / "generated"
        out.mkdir(parents=True, exist_ok=True)
        (out / "ONTOLOGY.json").write_text(
            json.dumps(onto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (out / "ONTOLOGY.md").write_text(ONTO.emit_md(onto), encoding="utf-8")
        return onto

    def break_derived(self, kind: str) -> None:
        """按 4 条真错误各自的触发方式破坏派生文件。"""
        out = self.root / "verification" / "generated"
        if kind == "json-unparsable":
            (out / "ONTOLOGY.json").write_text("{ 这不是合法 JSON", encoding="utf-8")
        elif kind == "json-mismatch":
            (out / "ONTOLOGY.json").write_text('{"schema": "不是权威源"}', encoding="utf-8")
        elif kind == "md-mismatch":
            (out / "ONTOLOGY.md").write_text("# 手写的不是渲染结果\n", encoding="utf-8")
        elif kind == "missing-derived":
            (out / "ONTOLOGY.md").unlink()
        else:
            raise AssertionError(f"未知的破坏方式：{kind}")

    # ---------------------------------------------------------------- 用例

    def test_clean_repo_is_synced(self):
        """基线：没有目标项目、派生文件新鲜 → ok 与 generated_synced 都为真。"""
        result = ONTO.check(self.root)
        self.assertEqual(result["errors"], [])
        self.assertTrue(result["ok"])
        self.assertTrue(result["generated_synced"])

    def test_undeclared_entity_is_not_mistaken_for_generated_drift(self):
        """回归（正向）：含子串 "ONTOLOGY." 的**别的**错误不得让派生被判为不同步。

        这是 2026-11-28 实测的假阴性：派生文件逐字节相同，却报
        generated_synced=false。
        """
        result = ONTO.check(self.root, self.target)
        self.assertIn(UNDECLARED_ENTITY_ERROR, result["errors"])
        # ok 的语义不变：有错误就是 false（不许为了让 ok 变绿而改 ok）。
        self.assertFalse(result["ok"])
        # 派生文件本身没问题 → 必须仍然是 true。
        self.assertTrue(result["generated_synced"],
                        f"errors={result['errors']}")

    def test_generated_sync_errors_are_exact_matches(self):
        """判定口径是**精确相等**：只认那 4 条原文，近似文本不得命中。"""
        errors = ONTO._GENERATED_SYNC_ERRORS
        self.assertEqual(len(errors), 4)
        for msg in errors:
            self.assertIsInstance(msg, str)
            self.assertTrue(msg.strip())
        # 证物不得被算成「派生不同步」。
        self.assertNotIn(UNDECLARED_ENTITY_ERROR, errors)
        # 近似原文（多一个后缀）也不得命中——子串 / startswith 匹配会命中它。
        for msg in errors:
            self.assertNotIn(msg + "（附注）", errors)

    def test_generated_drift_makes_flag_false(self):
        """负向：4 条真错误任一出现 → generated_synced 必为 false。"""
        cases = (
            ("json-unparsable", "ONTOLOGY.json 不可解析"),
            ("json-mismatch", "verification/generated/ONTOLOGY.json 与权威源 build 结果不一致"),
            ("md-mismatch", "verification/generated/ONTOLOGY.md 与权威源渲染结果不一致"),
            ("missing-derived", "缺少派生只读文件：先跑 build --apply --approved-by <人>"),
        )
        for label, expected in cases:
            with self.subTest(case=label):
                self.write_derived()          # 复位到「派生新鲜」
                self.break_derived(label)
                result = ONTO.check(self.root, self.target)
                self.assertIn(expected, result["errors"])
                self.assertFalse(result["generated_synced"],
                                 f"errors={result['errors']}")
                self.assertFalse(result["ok"])

    def test_missing_derived_file_is_reported_and_flagged(self):
        """派生文件缺失：既要点名（可行动），也要把 generated_synced 打成 false。"""
        (self.root / "verification" / "generated" / "ONTOLOGY.md").unlink()
        result = ONTO.check(self.root)
        self.assertIn("缺少派生只读文件：先跑 build --apply --approved-by <人>",
                      result["errors"])
        self.assertFalse(result["generated_synced"])
        self.assertFalse(result["ok"])

    def test_ok_semantics_unchanged(self):
        """ok 仍然是「没有任何错误」——不是「没有派生相关错误」。"""
        result = ONTO.check(self.root, self.target)
        self.assertEqual(result["ok"], not result["errors"])
        # 错一个也必须 ok=false（不许把 ok 改成「派生同步即通过」）。
        self.assertTrue(result["errors"])
        self.assertFalse(result["ok"])


if __name__ == "__main__":
    unittest.main()
