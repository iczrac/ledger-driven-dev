"""docs 按主题组织：六份现况文档 + docs/archive/ 只读历史。"""
MODULE_ID = "meta"
import re
import unittest

from _base import ROOT

TOPICS = (
    "01-概念与快速上手.md",
    "02-账本与本体格式.md",
    "03-证据与可信.md",
    "04-agent接入与网关.md",
    "05-视图与看板.md",
    "06-升级与安装.md",
)
ARCHIVE = ROOT / "docs" / "archive"
BANNER = re.compile(r"^> 已归档，现况见 \[[^\]]+\]\(\.\./([^)#]+)\)")


class DocTopicsTest(unittest.TestCase):
    def test_topic_docs_are_exactly_the_live_numbered_docs(self):
        live = sorted(p.name for p in (ROOT / "docs").glob("[0-9][0-9]-*.md"))
        self.assertEqual(live, sorted(TOPICS))

    def test_archived_docs_point_to_an_existing_topic_doc(self):
        archived = sorted(ARCHIVE.glob("[0-9][0-9]-*.md"))
        self.assertEqual(len(archived), 35)
        for p in archived:
            m = BANNER.match(p.read_text(encoding="utf-8").split("\n", 1)[0])
            self.assertIsNotNone(m, p.name + " 首行缺归档指向")
            self.assertIn(m.group(1), TOPICS, p.name)
            self.assertTrue((ROOT / "docs" / m.group(1)).is_file(), p.name)

    def test_archive_index_lists_every_archived_doc(self):
        index = (ARCHIVE / "README.md").read_text(encoding="utf-8")
        for p in ARCHIVE.glob("[0-9][0-9]-*.md"):
            self.assertIn(p.name, index)

    def test_readme_links_every_topic_doc(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for name in TOPICS:
            self.assertIn(f"](docs/{name})", readme)

    def test_live_docs_carry_no_version_narrative(self):
        for name in TOPICS:
            text = (ROOT / "docs" / name).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"v\d+\.\d+\.\d+", text), name)


if __name__ == "__main__":
    unittest.main()
