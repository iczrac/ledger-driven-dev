"""docs 文件架构规范化：三类文档分层、双作用域 generated、路径与编号口径一致。"""
MODULE_ID = "meta"
import json
import sys
import unittest
from pathlib import Path

from _base import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
from doc_lifecycle import CODE_RE, DECISION_RE  # noqa: E402

# 账本里尚未重批的旧 covers（demo-shop 时代的范例编码）。covers 只能经 owner 批准的
# batch-cover 改写；重批落账后删掉本表。只许减、不许增。
PENDING_STALE_COVERS = {
    "docs/02-账本与本体格式.md": {"DEMO.CORE.ORDER.01"},
    "docs/04-agent接入与网关.md": {"DEMO.API.QUERY.01"},
}


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


class DocArchitectureTest(unittest.TestCase):
    def test_scaffold_docstring_uses_plural_plans(self):
        """doc-lifecycle scaffold 是给目标项目用的，路径须与 file_layout 的 docs/plans/ 一致。"""
        s = read("scripts/doc_lifecycle.py")
        self.assertNotIn("docs/plan/", s, "单数 docs/plan/ 与 file_layout 的 docs/plans/ 冲突")
        self.assertIn("docs/plans/", s)

    def test_standard_distinguishes_two_generated_scopes(self):
        """STANDARD 第六节须区分方法仓自带 generated 与目标项目 generated，不能混列。"""
        s = read("docs/STANDARD.md")
        section = s.split("## 六、生成文档目录", 1)[1].split("## 七、", 1)[0]
        self.assertIn("目标项目", section)
        self.assertIn("方法论仓库", section)
        for f in ("PROJECT_BRIEF.md", "MODULE_MAP.md", "CAPABILITY_INDEX.md", "GRAPH_DIFF.md"):
            self.assertIn(f, section)
        for f in ("ONTOLOGY.md", "TEST_MODULES.md", "FILE_LAYOUT.md"):
            self.assertIn(f, section)

    def test_file_layout_no_stale_01_21_range(self):
        """file_layout 与升级与安装篇不得再写过时的 docs/01-21。"""
        for f in ("scripts/file_layout.py", "docs/06-升级与安装.md"):
            self.assertNotIn("docs/01-21", read(f), f"{f} 仍写 01-21")

    def test_topic_doc_covers_reference_existing_codes_and_decisions(self):
        """docs/0*.md 的 covers（含正文可被抽出的编码）只能指向真实能力与决策。"""
        ledger = json.loads(read("governance/DECISION_LEDGER.json"))
        codes = set(CODE_RE.findall(read("governance/registry.json")))
        codes |= {c["code"] for p in ledger["capability_model"]["projects"]
                  for m in p["modules"] for c in m["caps"]}
        decisions = {e["id"] for e in ledger["entries"]}
        docs = sorted((ROOT / "docs").glob("0*.md"))
        self.assertTrue(docs)
        for path in docs:
            rel = path.relative_to(ROOT).as_posix()
            text = path.read_text(encoding="utf-8")
            covers = (ledger["docs"]["registry"].get(rel) or {}).get("covers") or {}
            with self.subTest(doc=rel, source="body"):
                self.assertEqual(set(CODE_RE.findall(text)) - codes, set())
                self.assertEqual(set(DECISION_RE.findall(text)) - decisions, set())
            with self.subTest(doc=rel, source="docs.registry"):
                self.assertEqual(set(covers.get("codes") or []) - codes
                                 - PENDING_STALE_COVERS.get(rel, set()), set())
                self.assertEqual(set(covers.get("decisions") or []) - decisions, set())

    # 退役编号不复用（与能力编码同一规矩）：2026-12-17 专家组剔除，12-专家路由与
    # 25-专家团自动编排删除，编号留空而不是让后面 25 份文件整体改名。
    RETIRED_DOC_NUMBERS = {12, 25}

    def test_numbered_docs_are_contiguous(self):
        """主题文档与归档文档各自编号连续，退役编号不复用（规范化基线）。"""
        import re

        def nums(d):
            return sorted(int(m.group(1)) for p in (ROOT / d).glob("[0-9][0-9]-*.md")
                          if (m := re.match(r"(\d+)-", p.name)))

        live, archived = nums("docs"), nums("docs/archive")
        self.assertEqual(live, list(range(1, 7)))
        self.assertFalse(self.RETIRED_DOC_NUMBERS & set(archived), "退役编号不得复用")
        self.assertEqual(archived, [n for n in range(1, 38) if n not in self.RETIRED_DOC_NUMBERS])

    def test_readme_index_covers_all_numbered_docs(self):
        """README 人工索引须覆盖全部编号方法论文档，避免索引与权威源脱节。"""
        import re
        readme = read("README.md")
        listed = set(re.findall(r"docs/(\d\d)-[^)]*\.md", readme))
        all_nums = {p.name[:2] for p in (ROOT / "docs").glob("[0-9][0-9]-*.md")}
        self.assertEqual(sorted(all_nums - listed), [], "README 漏列文档编号")

    def test_three_layers_physically_separated(self):
        """人工编号文档 / STANDARD / generated 派生三层须物理隔离。"""
        self.assertTrue((ROOT / "docs" / "STANDARD.md").is_file())
        self.assertTrue((ROOT / "docs" / "generated").is_dir())
        self.assertFalse((ROOT / "docs" / "01-概念与快速上手.md").read_text().strip().startswith("<!--"))
