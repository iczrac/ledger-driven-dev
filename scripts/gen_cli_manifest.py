#!/usr/bin/env python3
"""统一 CLI 的机读能力清单生成器（派生层；dispatcher 只读本清单）。

为什么需要它
------------
方法论仓库有 47 个 scripts/ 脚本、41 个带 main() 的入口。命令发现过去靠
docs/04、skills 与口口相传，缺一份**机器可派生、可与源码同步校验**的清单。
本生成器用 AST 从脚本本身派生清单，而不是手写一份必然漂移的命令表：
  - supports_json 从 argparse 的 add_argument('--json', ...) 派生；
  - writes 从 open(..., 'w'/'a'/'x') / write_text / json.dump 等写盘调用派生；
  - summary 取模块 docstring 首行；
  - has_main 由 def main(...) 判定，是纳入清单的充分条件。

事实源边界
----------
清单是**派生层**：权威源是 scripts/*.py 与 governance/*.py 的源码。本脚本
只读源码、只写 cli_manifest.json，不改任何既有脚本、不 import 领域模块、
不算账、不读 registry 做判断。字段若无法自动派生，允许脚本内 ``# CLI:``
锚点覆盖，但生成器**校验锚点存在且值合法**；没有锚点也没有 AST 依据时
fail-closed，不臆造。

扫描范围：scripts/*.py + governance/*.py（工具副本，入口名加前缀避免与
scripts 同名冲突）。排除 templates/、.ledger-upgrade/、examples/、tests/。
templates/ 是权威源但其脚本不直接入口化；examples/ 是被治理项目副本；
.ledger-upgrade/ 是历史备份；tests/ 不是命令入口。

用法
----
    python3 scripts/gen_cli_manifest.py --target <repo> [--json]
    python3 scripts/gen_cli_manifest.py --target <repo> --check

退出码：0 成功；1 --check 发现漂移或生成失败；2 用法错误。
"""
from __future__ import annotations

import sys as _sys  # ldd-pycheck：入口版本检查（tests/adoption 逐脚本核对）
if _sys.version_info < (3, 10):
    import os as _os
    _found = {}
    for _d in _os.environ.get("PATH", "").split(_os.pathsep):
        try:
            _names = _os.listdir(_d)
        except OSError:
            continue
        for _f in _names:
            _v = _f[8:]
            if (_f.startswith("python3.") and _v.isdigit() and int(_v) >= 10
                    and _os.access(_os.path.join(_d, _f), _os.X_OK)):
                _found.setdefault(int(_v), _os.path.join(_d, _f))
    _alts = [_found[_k] for _k in sorted(_found, reverse=True)]
    _sys.stderr.write(
        "[python] FAIL: 需要 Python ≥ 3.10，当前 %d.%d（%s）。%s用环境变量指定解释器："
        "PYTHON=<解释器路径>，并用它运行本脚本（例如 $PYTHON %s ...）。\n"
        % (_sys.version_info[0], _sys.version_info[1], _sys.executable,
           ("本机找得到：" + "、".join(_alts) + "。") if _alts else "", __file__))
    raise SystemExit(2)

import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path

SCHEMA = "cli-manifest/1"
ROOT = Path(__file__).resolve().parents[1]
SCAN_DIRS = ("scripts", "governance")
EXCLUDED_DIRS = frozenset({"templates", ".ledger-upgrade", "examples", "tests", "docs", "ledger_cli"})
OUTPUT = "cli_manifest.json"

# 写盘调用：只认明确改文件的 API，避免把 json.dumps / str.replace / list.copy
# 这类纯函数误判成写盘（那会让 writes 全真、清单失去区分力）。
WRITE_ATTRS = frozenset({
    "write_text", "write_bytes", "writelines", "truncate", "symlink_to", "touch",
    "mkdir", "makedirs", "removedirs", "rmdir", "unlink", "rmtree",
    "copyfile", "copy2", "replace",
})
# 需要限定模块前缀的属性：同名方法在纯对象上可能是无副作用操作。
WRITE_MODULE_ATTRS = {
    "os": frozenset({"remove", "unlink", "rename", "replace", "mkdir", "makedirs",
                     "removedirs", "rmdir", "truncate", "symlink", "system"}),
    "shutil": frozenset({"copy", "copy2", "copyfile", "move", "rmtree", "make_archive"}),
    "json": frozenset({"dump"}),  # dumps 是纯函数，不算写盘
}
WRITE_NAMES = frozenset({"open"})
# 已知写盘辅助函数：本仓把 write_if_absent / write_ledger 等封装在 trace_common /
# ledger_io，调用方的 AST 看不到底层 open()，需按名字传播写盘属性。
# 判据仍是「源码里确有该调用」，不是人工维护的命令表；保守判真。
WRITE_HELPERS = frozenset({
    "write_if_absent", "write_ledger", "write_json", "save_json", "atomic_write",
    "append_jsonl", "write_file", "emit_file",
})
JSON_FLAG = "--json"
ANCHOR_RE = re.compile(r"^\s*#\s*CLI:\s*([a-z-]+)=([^\s#]+)\s*$")
BOOL_TRUE = frozenset({"true", "1", "yes"})
BOOL_FALSE = frozenset({"false", "0", "no"})


def _docstring_lines(tree: ast.Module) -> set[int]:
    """模块 docstring 占据的行号；示例文字里的锚点不参与派生。"""
    if not tree.body or not isinstance(tree.body[0], ast.Expr):
        return set()
    node = tree.body[0].value
    if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
        return set()
    return set(range(node.lineno, (node.end_lineno or node.lineno) + 1))


def _parse_bool(value: str, field: str, path: str) -> bool:
    v = value.strip().lower()
    if v in BOOL_TRUE:
        return True
    if v in BOOL_FALSE:
        return False
    raise ValueError(f"{path}: CLI 锚点 {field}={value} 不是合法布尔")


def _anchors(text: str, path: str, tree: ast.Module) -> dict[str, str]:
    """读取并校验脚本内 ``# CLI: field=value`` 注释锚点；重复键 fail-closed。

    只认独占一行的真实注释：docstring 里的示例文字、代码行中的伪锚点不算。
    """
    out: dict[str, str] = {}
    skip = _docstring_lines(tree)
    for i, line in enumerate(text.splitlines(), 1):
        if i in skip:
            continue
        m = ANCHOR_RE.match(line)
        if not m:
            continue
        key, val = m.group(1), m.group(2)
        if key in out:
            raise ValueError(f"{path}:{i}: CLI 锚点 {key} 重复声明")
        out[key] = val
    allowed = {"command", "supports-json", "writes", "tier", "summary"}
    unknown = set(out) - allowed
    if unknown:
        raise ValueError(f"{path}: 未知 CLI 锚点 {sorted(unknown)}")
    return out


def _has_json(tree: ast.Module, text: str) -> bool:
    """从 argparse add_argument('--json', ...) 派生；文本兜底防动态构造。"""
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "add_argument":
            args = list(node.args) + [kw.value for kw in node.keywords if kw.arg is None]
            for arg in args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str) \
                        and JSON_FLAG in arg.value:
                    return True
    return JSON_FLAG in text


def _writes(tree: ast.Module) -> bool:
    """从写盘 API 调用派生；无写盘调用才判 false。"""
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id in WRITE_HELPERS:
            return True
        if isinstance(func, ast.Attribute):
            if func.attr in WRITE_HELPERS or func.attr in WRITE_ATTRS:
                return True
            owner = func.value.id if isinstance(func.value, ast.Name) else \
                (func.value.attr if isinstance(func.value, ast.Attribute) else "")
            if func.attr in WRITE_MODULE_ATTRS.get(owner, ()):
                return True
        if isinstance(func, ast.Name) and func.id in WRITE_NAMES:
            for arg in node.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str) \
                        and arg.value[:1] in ("w", "a", "x"):
                    return True
            for kw in node.keywords:
                if kw.arg == "mode" and isinstance(kw.value, ast.Constant) \
                        and isinstance(kw.value.value, str) \
                        and kw.value.value[:1] in ("w", "a", "x"):
                    return True
    return False


def _has_main(tree: ast.Module) -> bool:
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "main":
            return True
    return False


def _summary(tree: ast.Module, path: str) -> str:
    doc = ast.get_docstring(tree) or ""
    first = doc.splitlines()[0].strip() if doc else ""
    if not first:
        raise ValueError(f"{path}: 缺少模块 docstring，无法派生 summary；请补 docstring 或用 # CLI: summary= 锚点")
    return first


def _scan(root: Path) -> list[dict]:
    rows: list[dict] = []
    for d in SCAN_DIRS:
        base = root / d
        if not base.is_dir():
            continue
        for path in sorted(base.glob("*.py")):
            text = path.read_text(encoding="utf-8")
            tree = ast.parse(text, filename=str(path))
            if not _has_main(tree):
                continue  # 库模块不入口化，进 excluded_by_rule
            rel = f"{d}/{path.name}"
            anchors = _anchors(text, rel, tree)
            cmd = anchors.get("command", path.stem)
            if d == "governance":  # 工具副本与 scripts 同名时加前缀，避免双命令歧义
                cmd = f"governance_{cmd}"
            supports_json = _parse_bool(anchors["supports-json"], "supports-json", rel) \
                if "supports-json" in anchors else _has_json(tree, text)
            writes = _parse_bool(anchors["writes"], "writes", rel) \
                if "writes" in anchors else _writes(tree)
            tier = anchors.get("tier", "primary" if d == "scripts" else "deployed")
            if tier not in ("primary", "deployed"):
                raise ValueError(f"{rel}: 非法 tier={tier}")
            summary = anchors.get("summary", _summary(tree, rel))
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
            rows.append({
                "command": cmd,
                "script": rel,
                "source": d,
                "tier": tier,
                "supports_json": supports_json,
                "writes": writes,
                "summary": summary,
                "exit_semantics": "透传既有脚本退出码（0 成功 / 1 判据失败 / 2 用法错误 / 其余见脚本 --help）；统一 CLI 不重映射",
                "source_digest": digest,
                "anchor_fields": sorted(anchors),
            })
    cmds = [r["command"] for r in rows]
    dup = sorted({c for c in cmds if cmds.count(c) > 1})
    if dup:
        raise ValueError(f"命令名冲突：{dup}；请用 # CLI: command= 锚点消歧")
    return sorted(rows, key=lambda r: r["command"])


def _excluded(root: Path, included: set[str]) -> list[dict]:
    """带 main() 但不在清单里的脚本必须写明原因；当前为空，保留结构防未来漏登记。"""
    out: list[dict] = []
    for d in SCAN_DIRS:
        base = root / d
        if not base.is_dir():
            continue
        for path in sorted(base.glob("*.py")):
            rel = f"{d}/{path.name}"
            text = path.read_text(encoding="utf-8")
            try:
                tree = ast.parse(text, filename=rel)
            except SyntaxError:
                continue
            if _has_main(tree) and rel not in included:
                out.append({"script": rel,
                            "reason": "带 main() 但未声明 CLI 锚点，需人工裁决后纳入"})
    return out


def build_manifest(root: Path) -> dict:
    rows = _scan(root)
    included = {r["script"] for r in rows}
    excluded = _excluded(root, included)
    return {
        "schema": SCHEMA,
        "method_version": _method_version(root),
        "generator": "scripts/gen_cli_manifest.py",
        "scan_dirs": list(SCAN_DIRS),
        "excluded_dirs": sorted(EXCLUDED_DIRS),
        "commands": rows,
        "excluded": excluded,
        "summary": {
            "commands": len(rows),
            "with_json": sum(1 for r in rows if r["supports_json"]),
            "writes": sum(1 for r in rows if r["writes"]),
            "excluded": len(excluded),
        },
    }


def _method_version(root: Path) -> str:
    """从 upgrade.py 的 METHOD_VERSION 常量读取，禁止硬编码版本。"""
    text = (root / "scripts" / "upgrade.py").read_text(encoding="utf-8")
    tree = ast.parse(text)
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "METHOD_VERSION" \
                        and isinstance(node.value, ast.Constant):
                    return str(node.value.value)
    raise ValueError("scripts/upgrade.py: 未找到 METHOD_VERSION 常量赋值")


def _payload(manifest: dict) -> str:
    return json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="从脚本 AST 派生统一 CLI 机读清单（幂等）")
    ap.add_argument("--target", default=str(ROOT), help="仓库根目录")
    ap.add_argument("--check", action="store_true", help="只读核对：现有清单是否与重新派生一致")
    ap.add_argument("--json", action="store_true", help="把清单或核对结果以 JSON 输出")
    args = ap.parse_args(argv)
    root = Path(args.target).resolve()
    try:
        manifest = build_manifest(root)
    except (ValueError, SyntaxError, OSError) as exc:
        print(f"[CLI-MANIFEST] 派生失败：{exc}", file=sys.stderr)
        return 1
    payload = _payload(manifest)
    target_file = root / OUTPUT
    if args.check:
        current = target_file.read_text(encoding="utf-8") if target_file.exists() else None
        if current != payload:
            print(f"[CLI-MANIFEST] 漂移：{OUTPUT} 与源码派生不一致", file=sys.stderr)
            return 1
        if args.json:
            print(payload, end="")
        else:
            print(f"[CLI-MANIFEST] 一致：{manifest['summary']['commands']} 条命令 / "
                  f"{manifest['summary']['with_json']} 条支持 --json")
        return 0
    if not args.json:
        target_file.write_text(payload, encoding="utf-8")
        print(f"[CLI-MANIFEST] 已生成 {OUTPUT}：{manifest['summary']['commands']} 条命令 / "
              f"{manifest['summary']['with_json']} 条支持 --json / "
              f"{manifest['summary']['excluded']} 条排除")
    else:
        print(payload, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
