"""架构图纸引擎的契约测试（含负向探针）。

归属模块：tooling（辅助工具链）。随全量门禁的 stage_tests 一同运行。
"""
from __future__ import annotations
MODULE_ID = "tooling"

import json
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from blueprint.cli import main as cli_main  # noqa: E402
from blueprint.graph import (apply_overrides, build_from_source, check_graph,  # noqa: E402
                             impact_up, valid_code)
from blueprint.render import (render_diff, render_focus, render_map,  # noqa: E402
                              render_svg)
from blueprint.template import (list_templates, load_template,  # noqa: E402
                                template_for)
from blueprint.render_intent import (  # noqa: E402
    CONFIRMATION_SCHEMA, confirmation_summary, goal_sha256,
    render_confirmation, restatement_sha256)


class BlueprintGraphTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "mod_a").mkdir()
        (self.root / "mod_b").mkdir()
        (self.root / "mod_a" / "__init__.py").write_text("", encoding="utf-8")
        (self.root / "mod_a" / "beta.py").write_text("def helper():\n    return 1\n", encoding="utf-8")
        (self.root / "mod_a" / "alpha.py").write_text(
            "from mod_a.beta import helper\nimport mod_a.beta\nthing = helper()\n",
            encoding="utf-8")
        # 负向探针：注释与字符串里的伪 import 都不是 AST Import 节点
        (self.root / "mod_b" / "gamma.py").write_text(
            "from mod_a.alpha import thing\n"
            "# import phantom.ghost\n"
            "note = 'import phantom.ghost'\n",
            encoding="utf-8")
        self.registry = self.root / "registry.json"
        self.registry.write_text(json.dumps({
            "project": {"code": "METHOD", "name": "示例系统"},
            "modules": [{"code": "GOV", "name": "治理", "caps": [{
                "code": "METHOD.GOV.FEEDBACK.01", "name": "反馈通道",
                "domain": "FEEDBACK", "impl": ["mod_a/alpha.py"]}]}],
        }, ensure_ascii=False), encoding="utf-8")
        self.graph = build_from_source(self.root, self.registry)

    def _ids(self) -> set[str]:
        return {n["id"] for n in self.graph["nodes"]}

    def _edges(self, kind: str) -> set[tuple[str, str]]:
        return {(e["from"], e["to"]) for e in self.graph["edges"] if e["kind"] == kind}

    # ---------- 自动推导 ----------
    def test_schema_and_layers(self) -> None:
        self.assertEqual(self.graph["schema"], "blueprint-graph/1")
        self.assertEqual(self.graph["root"], ".")
        types = {n["type"] for n in self.graph["nodes"]}
        self.assertEqual(types, {"component", "module", "capability", "system"})

    def test_contains_edges(self) -> None:
        contains = self._edges("contains")
        self.assertIn(("system:root", "module:mod_a"), contains)
        self.assertIn(("module:mod_a", "component:mod_a/alpha.py"), contains)
        self.assertIn(("system:root", "capability:METHOD.GOV.FEEDBACK.01"), contains)
        self.assertIn(("capability:METHOD.GOV.FEEDBACK.01", "component:mod_a/alpha.py"), contains)
        self.assertEqual(check_graph(self.graph), [])

    def test_depends_edges_from_ast(self) -> None:
        depends = self._edges("depends")
        self.assertIn(("component:mod_a/alpha.py", "component:mod_a/beta.py"), depends)
        self.assertIn(("component:mod_b/gamma.py", "component:mod_a/alpha.py"), depends)

    def test_negative_fake_import_not_extracted(self) -> None:
        ids = self._ids()
        for frm, to in self._edges("depends"):
            self.assertIn(frm, ids)
            self.assertIn(to, ids)
            self.assertNotIn("phantom", frm + to)
        self.assertFalse(any("phantom" in e["to"] for e in self.graph["edges"]))

    def test_determinism_and_no_absolute_paths(self) -> None:
        self.assertEqual(self.graph, build_from_source(self.root, self.registry))
        dump = json.dumps(self.graph, ensure_ascii=False)
        self.assertNotIn(str(self.root), dump)
        for node in self.graph["nodes"]:
            if node["path"]:
                self.assertFalse(node["path"].startswith("/"))

    def test_capability_name_not_raw_code(self) -> None:
        cap = next(n for n in self.graph["nodes"] if n["type"] == "capability")
        self.assertEqual(cap["label"], "反馈通道")
        self.assertTrue(valid_code(cap["meta"]["code"]))

    # ---------- 人确认修正 ----------
    def _overrides(self, ops: list[dict]) -> Path:
        path = self.root / "overrides.json"
        path.write_text(json.dumps({"schema": "blueprint-overrides/1", "ops": ops},
                                   ensure_ascii=False), encoding="utf-8")
        return path

    def test_override_add_node(self) -> None:
        out = apply_overrides(self.graph, self._overrides([
            {"op": "add_node", "node": {"id": "component:manual.md", "type": "component",
                                        "label": "人工补充组件", "path": "manual.md"}}]))
        self.assertIn("component:manual.md", {n["id"] for n in out["nodes"]})

    def test_override_add_edge(self) -> None:
        out = apply_overrides(self.graph, self._overrides([
            {"op": "add_edge", "from": "component:mod_b/gamma.py",
             "to": "component:mod_a/beta.py", "kind": "depends"}]))
        self.assertIn(("component:mod_b/gamma.py", "component:mod_a/beta.py"),
                      {(e["from"], e["to"]) for e in out["edges"] if e["kind"] == "depends"})

    def test_override_remove_edge(self) -> None:
        out = apply_overrides(self.graph, self._overrides([
            {"op": "remove_edge", "from": "module:mod_b",
             "to": "component:mod_b/gamma.py", "kind": "contains"}]))
        self.assertNotIn(("module:mod_b", "component:mod_b/gamma.py"),
                         {(e["from"], e["to"]) for e in out["edges"] if e["kind"] == "contains"})

    def test_override_precedence(self) -> None:
        # 同 id 的 add_node 整条替换自动节点；add_edge + remove_edge 时 remove 最后生效。
        out = apply_overrides(self.graph, self._overrides([
            {"op": "add_node", "node": {"id": "module:mod_a", "type": "module",
                                        "label": "人工改名的模块", "path": "mod_a"}},
            {"op": "add_edge", "from": "system:root", "to": "capability:METHOD.GOV.FEEDBACK.01",
             "kind": "depends"},
            {"op": "remove_edge", "from": "system:root",
             "to": "capability:METHOD.GOV.FEEDBACK.01", "kind": "depends"},
        ]))
        self.assertEqual(next(n["label"] for n in out["nodes"] if n["id"] == "module:mod_a"),
                         "人工改名的模块")
        self.assertNotIn("depends", [e["kind"] for e in out["edges"]
                                     if e["from"] == "system:root"
                                     and e["to"] == "capability:METHOD.GOV.FEEDBACK.01"])

    # ---------- 影响传导 ----------
    @staticmethod
    def _paths_to(result: dict, node_id: str) -> list[tuple[list[str], list[str], str]]:
        for entries in result["by_level"].values():
            for entry in entries:
                if entry["id"] == node_id:
                    return list(zip(entry["paths"], entry["path_kinds"], entry["path_labels"]))
        return []

    def test_impact_up(self) -> None:
        result = impact_up(self.graph, ["component:mod_a/alpha.py"])
        by_level = result["by_level"]
        self.assertIn("module", by_level)
        self.assertIn("capability", by_level)
        self.assertIn("system", by_level)
        cap = by_level["capability"][0]
        self.assertEqual(cap["label"], "反馈通道")
        self.assertEqual(cap["paths"][0][0], "component:mod_a/alpha.py")
        self.assertIn("反馈通道", cap["path_labels"][0])
        self.assertEqual(cap["path_kinds"][0], ["contains"])
        self.assertEqual(result["seeds"], ["component:mod_a/alpha.py"])

    def test_impact_reverse_depends(self) -> None:
        # fixture: alpha depends beta；gamma depends alpha。
        # 改 beta 必须波及直接依赖者 alpha 与传递依赖者 gamma。
        result = impact_up(self.graph, ["component:mod_a/beta.py"])
        alpha = self._paths_to(result, "component:mod_a/alpha.py")
        gamma = self._paths_to(result, "component:mod_b/gamma.py")
        self.assertTrue(alpha)
        self.assertTrue(gamma)
        self.assertTrue(any(kinds == ["depends"] for _, kinds, _ in alpha))
        self.assertTrue(any(kinds == ["depends", "depends"] for _, kinds, _ in gamma))
        self.assertTrue(any("被依赖" in label for _, _, label in alpha))
        # 依赖者的 contains 上卷也要出现：系统层存在含 depends 段的影响路径
        system = self._paths_to(result, "system:root")
        self.assertTrue(any("depends" in kinds for _, kinds, _ in system))
        self.assertIn("depends", result["relation_legend"])

    def test_impact_mixed_contains_and_depends_path(self) -> None:
        result = impact_up(self.graph, ["component:mod_a/beta.py"])
        mixed = [(p, k, lab) for p, k, lab in self._paths_to(result, "module:mod_a")
                 if k == ["depends", "contains"]]
        self.assertTrue(mixed, "应存在 depends 反向 + contains 上卷的复合路径")
        _, _, label = mixed[0]
        self.assertIn("被依赖", label)
        self.assertIn("包含", label)

    def test_impact_no_false_depends(self) -> None:
        # gamma 没有任何依赖者；depends 只能反向走，不能正向回溯到它依赖的 alpha。
        result = impact_up(self.graph, ["component:mod_b/gamma.py"])
        all_ids = {e["id"] for entries in result["by_level"].values() for e in entries}
        self.assertNotIn("component:mod_a/alpha.py", all_ids)
        for entries in result["by_level"].values():
            for entry in entries:
                self.assertNotIn("depends", entry["via"])
                self.assertTrue(all(k == "contains" for k in
                                    [step for kinds in entry["path_kinds"] for step in kinds]))

    def test_impact_cycle_terminates_with_visited(self) -> None:
        graph = {
            "schema": "blueprint-graph/1", "root": ".",
            "nodes": [
                {"id": "component:a.py", "type": "component", "label": "a.py",
                 "path": "a.py", "meta": {}},
                {"id": "component:b.py", "type": "component", "label": "b.py",
                 "path": "b.py", "meta": {}},
            ],
            "edges": [
                {"from": "component:a.py", "to": "component:b.py", "kind": "depends"},
                {"from": "component:b.py", "to": "component:a.py", "kind": "depends"},
            ],
        }
        result = impact_up(graph, ["component:b.py"])   # 有环也必须终止
        affected = [e for entries in result["by_level"].values() for e in entries
                    if e["id"] == "component:a.py"]
        self.assertEqual(len(affected), 1)
        for path in affected[0]["paths"]:
            self.assertEqual(len(path), len(set(path)), "visited set 应阻止路径重复访问节点")

    # ---------- 渲染 ----------
    def test_render_svg_valid_and_human_readable(self) -> None:
        svg = render_svg(self.graph, highlight=["component:mod_a/alpha.py"])
        self.assertTrue(svg.startswith("<svg"))
        root = ET.fromstring(svg)  # XML 可解析
        self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        self.assertIn("反馈通道", svg)
        self.assertIn("alpha.py", svg)
        self.assertIn("受影响", svg)
        self.assertNotIn("METHOD.GOV.FEEDBACK.01", svg)  # 主标签不暴露能力码原文

    def test_render_diff(self) -> None:
        after = apply_overrides(self.graph, self._overrides([
            {"op": "add_node", "node": {"id": "component:plan.md", "type": "component",
                                        "label": "规划组件", "path": "plan.md"}},
            {"op": "remove_edge", "from": "module:mod_b",
             "to": "component:mod_b/gamma.py", "kind": "contains"}]))
        svg = render_diff(self.graph, after)
        self.assertTrue(svg.startswith("<svg"))
        ET.fromstring(svg)
        self.assertIn("新增", svg)
        self.assertIn("删除", svg)

    # ---------- 负向：环 / 悬空边 / --check 红 ----------
    def test_check_detects_cycle(self) -> None:
        graph = json.loads(json.dumps(self.graph))
        graph["edges"].extend([
            {"from": "module:mod_a", "to": "module:mod_b", "kind": "depends"},
            {"from": "module:mod_b", "to": "module:mod_a", "kind": "depends"},
        ])
        errors = check_graph(graph)
        self.assertTrue(any("检测到环" in e for e in errors))

    def test_negative_dangling_edge_fails_check(self) -> None:
        graph = json.loads(json.dumps(self.graph))
        graph["edges"].append({"from": "module:mod_a", "to": "component:ghost.py",
                               "kind": "contains"})
        errors = check_graph(graph)
        self.assertTrue(any("引用不存在的终点节点" in e for e in errors))
        path = self.root / "broken.json"
        path.write_text(json.dumps(graph, ensure_ascii=False), encoding="utf-8")
        code = cli_main(["check", "--graph", str(path)])
        self.assertEqual(code, 2)
        proc = subprocess.run(
            [sys.executable, "-m", "blueprint.cli", "--check", "--graph", str(path)],
            cwd=str(REPO_ROOT), capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2, proc.stderr)

    def test_cli_scan_and_render_end_to_end(self) -> None:
        graph_path = self.root / "scan.json"
        self.assertEqual(cli_main(["scan", "--root", str(self.root),
                                   "--registry", str(self.registry), "--out", str(graph_path)]), 0)
        graph = json.loads(graph_path.read_text(encoding="utf-8"))
        self.assertGreater(len(graph["nodes"]), 5)
        svg_path = self.root / "diagram.svg"
        self.assertEqual(cli_main(["render", "--graph", str(graph_path), "--out", str(svg_path)]), 0)
        self.assertTrue(svg_path.read_text(encoding="utf-8").startswith("<svg"))


class BlueprintViewsTest(unittest.TestCase):
    """新增的地图式 / 聚焦式视角测试（含空图负向探针）。"""

    def setUp(self) -> None:
        self.seed = "component:core/seed.py"
        self.graph = {
            "schema": "blueprint-graph/1", "root": ".",
            "nodes": [
                {"id": "system:root", "type": "system", "label": "示例系统",
                 "path": "", "meta": {}},
                {"id": "module:core", "type": "module", "label": "核心模块",
                 "path": "core", "meta": {}},
                {"id": "capability:DEMO.CORE.01", "type": "capability", "label": "核心能力",
                 "path": "", "meta": {"code": "DEMO.CORE.01"}},
                {"id": self.seed, "type": "component", "label": "seed.py",
                 "path": "core/seed.py", "meta": {}},
                {"id": "component:core/user.py", "type": "component", "label": "user.py",
                 "path": "core/user.py", "meta": {}},
            ],
            "edges": [
                {"from": "system:root", "to": "module:core", "kind": "contains"},
                {"from": "system:root", "to": "capability:DEMO.CORE.01", "kind": "contains"},
                {"from": "module:core", "to": self.seed, "kind": "contains"},
                {"from": "module:core", "to": "component:core/user.py", "kind": "contains"},
                {"from": "capability:DEMO.CORE.01", "to": self.seed, "kind": "contains"},
                {"from": "component:core/user.py", "to": self.seed, "kind": "depends"},
            ],
        }

    def test_render_map_valid_html(self) -> None:
        html = render_map(self.graph)
        self.assertIn("<html", html)
        self.assertIn("示例系统", html)
        self.assertIn("核心模块", html)
        self.assertIn("function toggle(", html)      # 点击钻取用的原生 JS
        self.assertIn("核心能力", html)               # 组件标注中文能力名
        self.assertNotIn("DEMO.CORE.01", html)        # 不暴露能力码原文

    def test_render_focus_valid_svg(self) -> None:
        svg = render_focus(impact_up(self.graph, [self.seed]), self.graph)
        root = ET.fromstring(svg)                     # XML 可解析
        self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        self.assertIn("seed.py", svg)                 # 中心 seed 名
        self.assertIn("user.py", svg)                 # 受影响的反向依赖者
        self.assertIn("#c62828", svg)                 # 红 = 被依赖
        self.assertIn("#1f6fb2", svg)                 # 蓝 = 包含
        self.assertIn("[被依赖]", svg)
        self.assertIn("[包含]", svg)
        self.assertIn("改这里会影响 1 个组件、1 个模块", svg)

    def test_render_map_focus_highlight(self) -> None:
        plain = render_map(self.graph)
        focused = render_map(self.graph, focus=self.seed)
        self.assertNotIn('class="card focus-module"', plain)
        self.assertIn('class="card focus-module"', focused)   # 所在模块高亮
        self.assertIn('<span class="badge-focus">聚焦</span>', focused)  # 可见标记
        self.assertIn('class="comp focus-node"', focused)     # 节点本身高亮
        self.assertIn('style="display:block"', focused)       # 聚焦模块默认展开

    def test_render_empty_graph_no_crash(self) -> None:
        empty = {"schema": "blueprint-graph/1", "root": ".", "nodes": [], "edges": []}
        html = render_map(empty)
        self.assertIn("<html", html)
        self.assertIn("未命名系统", html)
        svg = render_focus(impact_up(empty, [self.seed]), empty)
        self.assertEqual(ET.fromstring(svg).tag, "{http://www.w3.org/2000/svg}svg")

    def test_cli_map_focus_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            graph_path = root / "graph.json"
            graph_path.write_text(json.dumps(self.graph, ensure_ascii=False), encoding="utf-8")
            map_path, focus_path = root / "map.html", root / "focus.svg"
            self.assertEqual(cli_main(["map", "--graph", str(graph_path),
                                       "--focus", self.seed, "--out", str(map_path)]), 0)
            self.assertIn("focus-module", map_path.read_text(encoding="utf-8"))
            self.assertEqual(cli_main(["focus", "--graph", str(graph_path),
                                       "--node", self.seed, "--out", str(focus_path)]), 0)
            self.assertEqual(ET.fromstring(focus_path.read_text(encoding="utf-8")).tag,
                             "{http://www.w3.org/2000/svg}svg")

    def test_render_and_map_help_state_their_scenarios(self) -> None:
        """两个视角的 help 必须各自说清适用场景——用途不同，不是重复功能。

        render = 单文件导出（离线/文档/邮件）；map = 交互式浏览（浏览器点开钻取）。
        """
        def help_of(cmd: str) -> str:
            proc = subprocess.run(
                [sys.executable, "-m", "blueprint.cli", cmd, "--help"],
                cwd=str(REPO_ROOT), capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return proc.stdout

        render_help = help_of("render")
        map_help = help_of("map")
        # 各自点名自己的适用场景
        self.assertIn("单文件", render_help)
        self.assertIn("离线", render_help)
        self.assertIn("文档", render_help)
        self.assertIn("交互", map_help)
        self.assertIn("浏览器", map_help)
        # 互相指路：用错命令时看 help 就知道该换哪个
        self.assertIn("map", render_help)
        self.assertIn("render", map_help)
        # 功能一个都没少
        for flag in ("--graph", "--out", "--check"):
            self.assertIn(flag, render_help)
        for flag in ("--graph", "--focus", "--out", "--check"):
            self.assertIn(flag, map_help)


class BlueprintTemplateTest(unittest.TestCase):
    """模板化：声明式依赖解析、项目类型探测、负向探针与向后兼容。"""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    @staticmethod
    def _js_template() -> dict:
        return {
            "schema": "blueprint-template/1", "id": "custom_js", "name": "自定义 JS",
            "extensions": [".ts"],
            "dependency": {"kind": "regex", "patterns": [
                {"name": "es_import", "regex": "from\\s+['\"]([^'\"]+)['\"]"}]},
            "name_rules": {"stem_strip_suffix": True, "index_file": "index"},
            "skip_dirs": ["node_modules"],
        }

    def _write_template(self, name: str, data: dict) -> Path:
        path = self.root / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def _make_ts_project(self) -> None:
        src = self.root / "src"
        src.mkdir(exist_ok=True)
        (self.root / "package.json").write_text('{"name":"demo"}', encoding="utf-8")
        (src / "util.ts").write_text("export const x = 1;\n", encoding="utf-8")
        (src / "main.ts").write_text("import { x } from './util';\n", encoding="utf-8")

    # ---------- 模板加载 ----------
    def test_load_builtin_templates(self) -> None:
        py = load_template("python")
        js = load_template("javascript")
        self.assertEqual(py["schema"], "blueprint-template/1")
        self.assertEqual(py["extensions"], [".py"])
        self.assertEqual(py["dependency"]["kind"], "ast_import")
        self.assertEqual(js["dependency"]["kind"], "regex")
        self.assertEqual(len(js["dependency"]["patterns"]), 2)

    def test_load_template_by_path(self) -> None:
        path = self._write_template("custom.json", self._js_template())
        self.assertEqual(load_template(path)["id"], "custom_js")
        self.assertEqual(load_template(str(path))["id"], "custom_js")  # 字符串路径也支持

    def test_unknown_template_id_raises(self) -> None:
        with self.assertRaises(ValueError):
            load_template("no_such_template_id")

    def test_list_templates_at_least_two(self) -> None:
        ids = {t["id"] for t in list_templates()}
        self.assertGreaterEqual(len(ids), 2)
        self.assertIn("python", ids)
        self.assertIn("javascript", ids)

    # ---------- 自动探测 ----------
    def test_template_for_detects_javascript(self) -> None:
        self._make_ts_project()
        self.assertEqual(template_for(self.root)["id"], "javascript")

    def test_template_for_detects_python(self) -> None:
        (self.root / "mod.py").write_text("x = 1\n", encoding="utf-8")
        self.assertEqual(template_for(self.root)["id"], "python")
        (self.root / "mod.py").unlink()
        (self.root / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        self.assertEqual(template_for(self.root)["id"], "python")

    def test_template_for_fallback_python(self) -> None:
        self.assertEqual(template_for(self.root)["id"], "python")  # 空目录回退

    # ---------- regex 依赖抽取 ----------
    def test_regex_depends_from_builtin_template(self) -> None:
        self._make_ts_project()
        (self.root / "src" / "side.ts").write_text("import './util';\n", encoding="utf-8")
        graph = build_from_source(self.root, template=load_template("javascript"))
        depends = {(e["from"], e["to"]) for e in graph["edges"] if e["kind"] == "depends"}
        self.assertIn(("component:src/main.ts", "component:src/util.ts"), depends)
        self.assertIn(("component:src/side.ts", "component:src/util.ts"), depends)
        self.assertEqual(check_graph(graph), [])

    def test_regex_depends_from_path_template(self) -> None:
        self._make_ts_project()
        path = self._write_template("custom.json", self._js_template())
        graph = build_from_source(self.root, template=load_template(path))
        self.assertIn(("component:src/main.ts", "component:src/util.ts"),
                      {(e["from"], e["to"]) for e in graph["edges"] if e["kind"] == "depends"})

    def test_cli_scan_with_template_and_ext_override(self) -> None:
        self._make_ts_project()
        (self.root / "src" / "ignored.js").write_text("export const y = 2;\n", encoding="utf-8")
        out = self.root / "graph.json"
        self.assertEqual(cli_main(["scan", "--root", str(self.root),
                                   "--template", "javascript", "--ext", ".ts",
                                   "--out", str(out)]), 0)
        graph = json.loads(out.read_text(encoding="utf-8"))
        ids = {n["id"] for n in graph["nodes"]}
        self.assertIn("component:src/main.ts", ids)
        self.assertNotIn("component:src/ignored.js", ids)  # --ext 覆盖模板 extensions
        self.assertIn(("component:src/main.ts", "component:src/util.ts"),
                      {(e["from"], e["to"]) for e in graph["edges"] if e["kind"] == "depends"})

    def test_cli_scan_autodetect_matches_explicit(self) -> None:
        self._make_ts_project()
        explicit, detected = self.root / "e.json", self.root / "a.json"
        self.assertEqual(cli_main(["scan", "--root", str(self.root),
                                   "--template", "javascript", "--out", str(explicit)]), 0)
        self.assertEqual(cli_main(["scan", "--root", str(self.root),
                                   "--out", str(detected)]), 0)
        self.assertEqual(json.loads(explicit.read_text(encoding="utf-8")),
                         json.loads(detected.read_text(encoding="utf-8")))

    # ---------- 负向：模板 schema ----------
    def test_invalid_schema_raises(self) -> None:
        bad = self._js_template()
        bad["schema"] = "blueprint-template/2"
        with self.assertRaises(ValueError):
            load_template(self._write_template("bad_schema.json", bad))

    def test_regex_missing_regex_raises(self) -> None:
        bad = self._js_template()
        del bad["dependency"]["patterns"][0]["regex"]
        with self.assertRaises(ValueError):
            load_template(self._write_template("bad_regex.json", bad))

    def test_unknown_dependency_kind_raises(self) -> None:
        bad = self._js_template()
        bad["dependency"]["kind"] = "magic"
        with self.assertRaises(ValueError):
            load_template(self._write_template("bad_kind.json", bad))

    # ---------- 向后兼容 ----------
    def test_template_none_equals_explicit_python_template(self) -> None:
        (self.root / "a.py").write_text("import b\n", encoding="utf-8")
        (self.root / "b.py").write_text("x = 1\n", encoding="utf-8")
        self.assertEqual(build_from_source(self.root),
                         build_from_source(self.root, template=load_template("python")))


class BlueprintDocsDerivationTest(unittest.TestCase):
    """图纸接进文档派生链：--with-blueprint 产出两份派生物，且逐字节可复算。

    这组用例钉住三件事：
    1) 图纸产物（架构地图 HTML + 证据链摘要 MD）真的落盘，且含可点击展开；
    2) 同一份输入 → 逐字节相同的产物（--check 能据此发现手改与漂移）；
    3) 非 .py 的实现载体（如 HTML 模板）不会被图纸悄悄吞掉——它在证据链
       摘要里单列一节等人确认，而不是当成缺失。
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.rebuild = REPO_ROOT / "scripts" / "rebuild_docs.py"
        if str(REPO_ROOT / "scripts") not in sys.path:
            sys.path.insert(0, str(REPO_ROOT / "scripts"))
        from file_layout import presence_for
        cls.presence_for = staticmethod(presence_for)

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "governance").mkdir()
        (self.root / "src").mkdir()
        (self.root / "src" / "core.py").write_text("VALUE = 1\n", encoding="utf-8")
        (self.root / "web").mkdir()
        (self.root / "web" / "page.html.template").write_text("<html></html>\n",
                                                              encoding="utf-8")
        (self.root / "governance" / "registry.json").write_text(json.dumps({
            "project": {"code": "T", "name": "Tiny", "root": "."},
            "modules": [{"code": "CORE", "name": "核心", "src": ["src"], "caps": [
                {"code": "T.CORE.WEB.01", "name": "页面载体", "domain": "WEB",
                 "impl": ["src/core.py", "web/page.html.template"],
                 "tests": [], "test_records": []}]}],
        }, ensure_ascii=False), encoding="utf-8")

    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(self.rebuild), "--target", str(self.root), *args],
            capture_output=True, text=True)

    def _out(self, name: str = "") -> Path:
        if name == "EVIDENCE_CHAIN.md":
            return self.root / "verification" / "generated"
        return self.root / "docs" / "generated"

    def test_with_blueprint_writes_map_and_chain(self) -> None:
        proc = self._run("--with-blueprint", "--force", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["blueprint"]["requested"], True)
        self.assertEqual(sorted(data["blueprint"]["written"]),
                         ["ARCHITECTURE_MAP.html", "EVIDENCE_CHAIN.md"])
        self.assertTrue((self._out() / "ARCHITECTURE_MAP.html").exists())
        self.assertTrue((self._out("EVIDENCE_CHAIN.md") / "EVIDENCE_CHAIN.md").exists())

    def test_map_is_clickable_and_expandable(self) -> None:
        self._run("--with-blueprint", "--force")
        html = (self._out() / "ARCHITECTURE_MAP.html").read_text(encoding="utf-8")
        self.assertIn("toggle(", html)
        self.assertIn("点击展开", html)

    def test_products_are_byte_identical_across_runs(self) -> None:
        self._run("--with-blueprint", "--force")
        first = {n: (self._out(n) / n).read_bytes()
                 for n in ("ARCHITECTURE_MAP.html", "EVIDENCE_CHAIN.md")}
        self._run("--with-blueprint", "--force")
        for name, blob in first.items():
            self.assertEqual(blob, (self._out(name) / name).read_bytes(),
                             f"{name} 两次生成必须逐字节相同")

    def test_check_detects_hand_edited_blueprint_product(self) -> None:
        self._run("--with-blueprint", "--force")
        ok = self._run("--check", "--json")
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        target = self._out() / "ARCHITECTURE_MAP.html"
        target.write_text(target.read_text(encoding="utf-8") + "<!-- 手改 -->\n",
                          encoding="utf-8")
        bad = self._run("--check", "--json")
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("ARCHITECTURE_MAP.html", bad.stdout + bad.stderr)

    def test_without_flag_blueprint_products_are_not_written(self) -> None:
        proc = self._run("--force", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertFalse((self._out() / "ARCHITECTURE_MAP.html").exists())
        self.assertFalse((self._out("EVIDENCE_CHAIN.md") / "EVIDENCE_CHAIN.md").exists())
        self.assertTrue((self._out() / "PROJECT_BRIEF.md").exists())
        self.assertEqual(data["files"]["ARCHITECTURE_MAP.html"], "skipped")

    def test_chain_lists_declared_carriers_and_flags_non_python_ones(self) -> None:
        self._run("--with-blueprint", "--force")
        text = (self._out("EVIDENCE_CHAIN.md") / "EVIDENCE_CHAIN.md").read_text(encoding="utf-8")
        self.assertIn("T.CORE.WEB.01", text)
        self.assertIn("src/core.py", text)
        self.assertIn("web/page.html.template", text)
        # 非 .py 载体必须单列一节等人确认，不能被图纸悄悄吞掉
        self.assertIn("声明了但图纸未收录的实现载体", text)
        self.assertIn("| T.CORE.WEB.01 | `web/page.html.template` |", text)
        # 关键事实：两套口径都看不见它 ⇒ 不能撑起 verified（不是「无害地不在图里」）
        self.assertIn("声明存在 ≠ 证据可核对", text)
        self.assertIn("不能作为 `verified` 的证据依据", text)

    def test_products_are_registered_in_file_layout(self) -> None:
        for rel in ("docs/generated/ARCHITECTURE_MAP.html",
                    "verification/generated/EVIDENCE_CHAIN.md"):
            self.assertEqual(self.presence_for(rel), "on-demand",
                             f"{rel} 未登记进派生清单：rebuild_docs --check 会判缺失")

    def test_main_repo_board_caps_declare_the_real_carriers(self) -> None:
        """主仓事实：看板三能力点的实现载体不能只写骨架摘要校验器。"""
        reg = json.loads((REPO_ROOT / "governance" / "registry.json")
                         .read_text(encoding="utf-8"))
        caps = {c.get("code"): c for m in reg["modules"] for c in m["caps"]}
        for code in ("METHOD.GOV.BOARD.11", "METHOD.GOV.VISUAL.12",
                     "METHOD.GOV.WORKBENCH.13"):
            impl = caps[code]["impl"]
            self.assertIn("scripts/board_contract.py", impl, code)
            self.assertIn("templates/index.html.template", impl, code)


class BlueprintIntentConfirmationTest(unittest.TestCase):
    """可视化确认门：六段确认图 / 失锁标红 / 人点头留痕的外科式改写。

    这一层钉住用户确立的工作流：画图纸前先确认清晰要画什么，且复述这个
    环节本身要产出可再生的可视化。目标不是另一套验证机制，而是对账链上
    的期望终点；因此图上的目标 / 判据必须与 confirmation 摘要联动。
    """

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.intent_path = self.root / "intent.json"
        self.minimal = {
            "schema": "intent-restate/0",
            "raw_intent": "把四个看板改成描述性文件名",
            "restatement": "收敛看板路径解析层，仅追加治理元数据，不改账本事实。",
            "intents": ["code"],
            "capabilities": [], "write_scope": ["src/**"], "open_questions": [],
        }

    def _write(self, data: dict) -> Path:
        self.intent_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                                    encoding="utf-8")
        return self.intent_path

    def _signed(self) -> dict:
        data = json.loads(json.dumps(self.minimal))
        data["goal"] = {
            "description": "原子改名四个看板，且不改账本 entries/history",
            "success_criteria": [
                {"id": "c1", "metric": "invariant_all", "op": "eq", "target": True},
                {"id": "c2", "metric": "level_progress", "target": "METHOD.GOV.BOARD.11",
                 "baseline": 3, "op": "gte"},
            ],
        }
        data["blueprints"] = [
            {"id": "goal", "name": "目标图", "audience": "你", "question": "要达成什么"},
            {"id": "map", "name": "架构地图", "audience": "开发者 / AI", "question": "波及谁"},
            {"id": "evidence", "name": "证据图", "audience": "审计 / 你", "question": "靠什么撑着"},
            {"id": "work", "name": "工作图", "audience": "AI 执行者", "question": "下一步做什么"},
        ]
        data["confirmation"] = {
            "approved_by": "iczrac", "at": "2026-01-01T00:00:00Z",
            "restatement_sha256": restatement_sha256(data),
            "goal_sha256": goal_sha256(data),
        }
        return data

    def _run_confirm_script(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "intent_confirm.py"),
             "--target", str(REPO_ROOT), "--intent-file", str(self.intent_path), *args],
            capture_output=True, text=True)

    @staticmethod
    def _strip_confirmation(text: str) -> str:
        """移除脚本插入的 confirmation 文本块，用于逐字比对其他内容。"""
        match = re.search(r',\n  "confirmation"\s*:', text)
        if not match:
            return text
        # raw_decode 不跳空白：从冒号后手动跳过空白才是 confirmation 值的起点。
        begin = match.end()
        while text[begin] in " \n":
            begin += 1
        _, end = json.JSONDecoder().raw_decode(text, begin)
        return text[:match.start()] + text[end:]

    # ---------- 向后兼容 ----------
    def test_minimal_intent_renders_pending_without_crash(self) -> None:
        svg = render_confirmation(self.minimal)
        self.assertEqual(ET.fromstring(svg).tag, "{http://www.w3.org/2000/svg}svg")
        for title in ("原话", "我方复述", "目标", "方法方向", "传导链", "对账口径"):
            self.assertIn(title, svg)
        self.assertIn("待填", svg)
        self.assertIn("待确认", svg)
        self.assertNotIn("复述已被改动，原确认失效", svg)  # 未失锁不该出现红字
        self.assertNotIn(str(self.root), svg)  # 无绝对路径

    def test_reconcile_metrics_are_fixed_template(self) -> None:
        svg = render_confirmation(self.minimal)
        for metric in ("invariant_all", "cap_level", "level_progress",
                       "queue_empty", "method_version"):
            self.assertIn(metric, svg)

    # ---------- 数据驱动 ----------
    def test_data_driven_blueprints_and_confirmation(self) -> None:
        data = self._signed()
        svg = render_confirmation(data)
        for value in ("目标图", "架构地图", "证据图", "工作图",
                      "开发者 / AI", "审计 / 你", "AI 执行者", "要达成什么"):
            self.assertIn(value, svg)
        self.assertIn("已确认 · iczrac · 2026-01-01T00:00:00Z", svg)
        self.assertIn(data["goal"]["description"], svg)
        self.assertIn("invariant_all eq true", svg)
        self.assertNotIn("待确认", svg)

    def test_stale_restatement_is_red_and_explained(self) -> None:
        data = self._signed()
        data["restatement"] += "（被人改过一句）"
        svg = render_confirmation(data)
        self.assertIn("复述已被改动，原确认失效", svg)
        self.assertIn("#c62828", svg)
        summary = confirmation_summary(data)
        self.assertTrue(summary["stale"])
        self.assertIn("restatement", summary["stale_reasons"])
        self.assertFalse(summary["confirmed"])

    def test_stale_goal_also_invalidates_confirmation(self) -> None:
        data = self._signed()
        data["goal"]["success_criteria"][0]["target"] = False
        summary = confirmation_summary(data)
        self.assertTrue(summary["stale"])
        self.assertIn("goal", summary["stale_reasons"])
        self.assertIn("目标 / 判据已被改动，原确认失效", render_confirmation(data))

    def test_hash_covers_restatement_and_goal_separately(self) -> None:
        data = json.loads(json.dumps(self.minimal))
        r1, g1 = restatement_sha256(data), goal_sha256(data)
        data["goal"] = {"description": "新目标"}
        self.assertEqual(restatement_sha256(data), r1)
        self.assertNotEqual(goal_sha256(data), g1)
        data["restatement"] += "x"
        self.assertNotEqual(restatement_sha256(data), r1)

    # ---------- CLI ----------
    def test_cli_confirm_json_and_svg(self) -> None:
        path = self._write(self._signed())
        out = self.root / "confirm.svg"
        proc = subprocess.run(
            [sys.executable, "-m", "blueprint.cli", "confirm", "--intent-file", str(path),
             "--out", str(out), "--json"], cwd=str(REPO_ROOT), capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["schema"], CONFIRMATION_SCHEMA)
        self.assertTrue(data["confirmed"])
        self.assertFalse(data["stale"])
        self.assertEqual(data["restatement_sha256"], restatement_sha256(self._signed()))
        self.assertEqual(data["goal_sha256"], goal_sha256(self._signed()))
        self.assertEqual(data["approved_by"], "iczrac")
        svg = out.read_text(encoding="utf-8")
        self.assertEqual(ET.fromstring(svg).tag, "{http://www.w3.org/2000/svg}svg")

    # ---------- 人点头留痕 ----------
    def test_confirm_write_is_surgical_and_check_roundtrip(self) -> None:
        original = self._write(self.minimal).read_text(encoding="utf-8")
        written = self._run_confirm_script("--approved-by", "iczrac")
        self.assertEqual(written.returncode, 0, written.stderr)
        after = self.intent_path.read_text(encoding="utf-8")
        self.assertEqual(self._strip_confirmation(after), original)
        stored = json.loads(after)["confirmation"]
        self.assertEqual(stored["approved_by"], "iczrac")
        self.assertEqual(stored["restatement_sha256"], restatement_sha256(self.minimal))
        self.assertEqual(stored["goal_sha256"], goal_sha256(self.minimal))
        self.assertRegex(stored["at"], r"^\d{4}-\d{2}-\d{2}T.*Z$")
        checked = self._run_confirm_script("--check")
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertIn("已确认：iczrac", checked.stdout)

    def test_check_detects_unlocked_intent(self) -> None:
        self._write(self.minimal)
        missing = self._run_confirm_script("--check")       # 未确认（只读，无 approved-by）
        self.assertEqual(missing.returncode, 2, missing.stdout)
        self.assertIn("未确认", missing.stdout)
        no_signer = self._run_confirm_script()               # 写入缺批准人
        self.assertEqual(no_signer.returncode, 1)
        self.assertIn("不代批", no_signer.stderr)

        self._run_confirm_script("--approved-by", "iczrac")
        data = json.loads(self.intent_path.read_text(encoding="utf-8"))
        data["restatement"] += "（点头后被人改了）"
        self._write(data)
        stale = self._run_confirm_script("--check")
        self.assertEqual(stale.returncode, 2, stale.stdout)
        self.assertIn("失锁", stale.stdout)
        self.assertIn("原确认已失效", stale.stdout)

    def test_confirm_rewrite_existing_confirmation_no_duplicate_keys(self) -> None:
        self._write(self._signed())
        self.assertEqual(self._run_confirm_script("--approved-by", "第二人").returncode, 0)
        text = self.intent_path.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r'"confirmation"\s*:', text)), 1)
        self.assertEqual(json.loads(text)["confirmation"]["approved_by"], "第二人")
        self.assertEqual(self._run_confirm_script("--check").returncode, 0)

    def test_confirm_script_help_mentions_no_delegated_approval(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "intent_confirm.py"), "--help"],
            capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("--check", proc.stdout)
        self.assertIn("不代批", proc.stdout)


if __name__ == "__main__":
    unittest.main()
