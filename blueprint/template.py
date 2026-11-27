"""blueprint 解析模板：声明「一种语言怎么抽依赖」。

设计约束：
- 纯标准库（json / re / ast / pathlib），零第三方依赖（不引入 yaml）；
- 模板是 JSON，格式固定 ``blueprint-template/1``；
- 加载/列举/探测都是纯函数、确定性，返回值不含绝对路径；
- 内置模板放在同目录的 ``templates/*.json``，可被自定义 JSON 路径覆盖。

模板字段（``blueprint-template/1``）
------------------------------------
schema          : 固定 "blueprint-template/1"
id              : 非空字符串，内置模板id（python / javascript）
name            : 人读名称
extensions      : 非空扩展名数组，如 [".py"] / [".ts", ".tsx"]
dependency      : 依赖抽取声明
  kind          : "ast_import" | "regex"
  ast_import 专用:
    import_nodes : ast 节点类名数组，如 ["Import", "ImportFrom"]
    module_field : 模块名属性，如 "module"
    level_field  : 相对层级属性，如 "level"
    names_field  : 别名列表属性，如 "names"
  regex 专用:
    patterns     : [{name, regex}, ...]；每条 regex 的第 1 个捕获组是依赖目标
name_rules      : stem_strip_suffix(bool) / package_init(str) / index_file(str)
skip_dirs       : 推导时跳过的目录名数组（隐藏目录无论如何都跳过）
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

TEMPLATE_SCHEMA = "blueprint-template/1"
_DEPENDENCY_KINDS = ("ast_import", "regex")
_TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
# 探测时忽略的目录（与 graph.py 的默认跳过集合一致，外加 JS 构建产物）。
_PROBE_SKIP_DIRS = {"__pycache__", "node_modules", ".venv", "venv", "dist", "build"}


def _fail(message: str) -> None:
    """统一抛错入口（保持错误信息可读、不主动拼接绝对路径）。"""
    raise ValueError(message)


def _validate(data: object, source: str) -> dict:
    """校验模板形状；非法即抛 ValueError，合法则原样返回。"""
    if not isinstance(data, dict):
        _fail(f"模板必须是 JSON 对象：{source}")
    if data.get("schema") != TEMPLATE_SCHEMA:
        _fail(f"模板 schema 非法：{data.get('schema')}（期望 {TEMPLATE_SCHEMA}）：{source}")
    if not isinstance(data.get("id"), str) or not data["id"].strip():
        _fail(f"模板 id 缺失或非法：{source}")

    exts = data.get("extensions")
    if (not isinstance(exts, list) or not exts
            or not all(isinstance(x, str) and x.startswith(".") for x in exts)):
        _fail(f"模板 extensions 必须是非空扩展名数组：{source}")

    dep = data.get("dependency")
    if not isinstance(dep, dict):
        _fail(f"模板 dependency 必须是对象：{source}")
    kind = dep.get("kind")
    if kind not in _DEPENDENCY_KINDS:
        _fail(f"模板 dependency.kind 非法：{kind}（可选 {', '.join(_DEPENDENCY_KINDS)}）：{source}")

    if kind == "ast_import":
        nodes = dep.get("import_nodes")
        if (not isinstance(nodes, list) or not nodes
                or not all(isinstance(x, str) and isinstance(getattr(ast, x, None), type)
                           for x in nodes)):
            _fail(f"模板 dependency.import_nodes 必须是非空 ast 节点类名数组：{source}")
        for field in ("module_field", "level_field", "names_field"):
            value = dep.get(field)
            if not isinstance(value, str) or not value:
                _fail(f"模板 dependency.{field} 缺失或非法：{source}")
    else:
        patterns = dep.get("patterns")
        if not isinstance(patterns, list) or not patterns:
            _fail(f"模板 dependency.patterns 必须是非空数组：{source}")
        for index, pattern in enumerate(patterns):
            if not isinstance(pattern, dict):
                _fail(f"模板 dependency.patterns[{index}] 必须是对象：{source}")
            if not isinstance(pattern.get("name"), str) or not pattern["name"]:
                _fail(f"模板 dependency.patterns[{index}].name 缺失或非法：{source}")
            regex = pattern.get("regex")
            if not isinstance(regex, str) or not regex:
                _fail(f"模板 dependency.patterns[{index}].regex 缺失或非法：{source}")
            try:
                re.compile(regex)
            except re.error as exc:
                _fail(f"模板 dependency.patterns[{index}].regex 正则非法：{exc}：{source}")

    rules = data.get("name_rules", {})
    if not isinstance(rules, dict):
        _fail(f"模板 name_rules 必须是对象：{source}")
    skips = data.get("skip_dirs", [])
    if not isinstance(skips, list) or not all(isinstance(x, str) for x in skips):
        _fail(f"模板 skip_dirs 必须是字符串数组：{source}")
    return data


def load_template(path_or_id: str | Path) -> dict:
    """按内置 id（python/javascript）或 JSON 路径加载并校验模板。

    未知 id / 文件不存在 / schema 非法 / 字段缺失 / 正则非法均抛 ValueError。
    返回值只包含模板自身字段，不含任何来源路径。
    """
    if isinstance(path_or_id, Path):
        path = path_or_id
    elif isinstance(path_or_id, str):
        name = path_or_id
        candidates: list[Path] = []
        for candidate in (name, name if name.endswith(".json") else name + ".json"):
            builtin = _TEMPLATES_DIR / candidate
            if builtin.is_file():
                candidates.append(builtin)
        if candidates:
            path = candidates[0]
        else:
            path = Path(name)
            if not path.is_file():
                available = ", ".join(_builtin_ids())
                _fail(f"未知模板 id 或文件不存在：{name}（可用 id：{available}）")
    else:
        _fail("模板参数必须是 id 字符串或 JSON 路径")

    if not path.is_file():
        _fail(f"模板文件不存在：{path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        _fail(f"模板 JSON 解析失败：{exc}")
    return _validate(data, str(path_or_id))


def _builtin_ids() -> list[str]:
    ids: list[str] = []
    for path in sorted(_TEMPLATES_DIR.glob("*.json"), key=lambda p: p.name):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and isinstance(data.get("id"), str):
            ids.append(data["id"])
    return ids


def list_templates() -> list[dict]:
    """列出 ``templates/*.json`` 中的全部模板，按 id 排序；非法模板直接抛错。"""
    templates = [load_template(path)
                 for path in sorted(_TEMPLATES_DIR.glob("*.json"), key=lambda p: p.name)]
    return sorted(templates, key=lambda t: t["id"])


def template_for(root: str | Path) -> dict:
    """探测项目类型并返回一个模板；无法判断时回退 python。

    规则（按优先级）：
    1. 存在 package.json                    -> javascript
    2. 存在 pyproject.toml / setup.py       -> python
    3. 有 .py 源文件                        -> python
    4. 有 js/ts 源文件                      -> javascript
    5. 都没有                               -> python（回退，保证 Python 仓行为不变）
    """
    root = Path(root)
    if (root / "package.json").is_file():
        return load_template("javascript")
    if (root / "pyproject.toml").is_file() or (root / "setup.py").is_file():
        return load_template("python")

    py_exts = set(load_template("python")["extensions"])
    javascript = load_template("javascript")
    js_exts = set(javascript["extensions"])
    py_count = js_count = 0
    try:
        candidates = root.rglob("*")
    except OSError:
        candidates = iter(())
    for path in candidates:
        try:
            if not path.is_file():
                continue
            parts = path.relative_to(root).parts[:-1]
        except (OSError, ValueError):
            continue
        if any(part.startswith(".") or part in _PROBE_SKIP_DIRS for part in parts):
            continue
        if path.suffix in py_exts:
            py_count += 1
        elif path.suffix in js_exts:
            js_count += 1
    if py_count:
        return load_template("python")
    if js_count:
        return javascript
    return load_template("python")
