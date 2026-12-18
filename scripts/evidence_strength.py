#!/usr/bin/env python3
"""证据强度探针（只读，零第三方依赖）。

回答一个问题：**这个能力的 L4/L5 等级，它的证据撑得起吗？**

账本不变量护栏查的是「证据在不在、对不对得上」（条数由 `verify_ledger.py::verify()` 内 `add()` 去重 id 派生，门禁与验收报告打印当前值，本文不抄数）。本探针查的是
「这条证据是否**真的支撑得了**这个能力」。

三路并重（缺任一路即不得算通过）：

  S1 证据可区分性     —— 证据集合是否与他人逐字相同
                          （不可区分 ⇒ 等级不归属任何一方）
  S2 载荷归属一致性   —— 属于本能力的那部分断言，是否真的**行使**了自己声明的
                          impl；只在别人的文件上断言 ⇒ 靠旁证撑起
  S3 记录—归属一致性  —— 记录是否领了别人的断言（同一测试档集的竞争者）

用法：
    python3 evidence_strength.py --root <repo> [--registry <path>] [--json]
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
import json
import os
import re
import sys
from pathlib import Path

NEEDLE_MIN_LEN = 4
LOCAL_CALL_DEPTH = 2          # 测试内本地助手的调用链深度上限（与 via1 同量级）
STATUS_PASS, STATUS_FAIL, STATUS_NA = "pass", "fail", "na"

RECORD_FIELD_RE = re.compile(r"^\s*[-*+]\s*([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*?)\s*$")
PATHLIKE_RE = re.compile(r"^[A-Za-z0-9_./-]+/[A-Za-z0-9_./-]+\.[A-Za-z0-9]{1,10}$")

ASSERT_ATTRS = frozenset({
    "assertIn", "assertNotIn", "assertEqual", "assertNotEqual", "assertTrue",
    "assertFalse", "assertRegex", "assertNotRegex", "assertGreater",
    "assertGreaterEqual", "assertLess", "assertLessEqual", "assertIs",
    "assertIsNone", "assertIsNotNone", "assertCountEqual", "assertMultiLineEqual",
    "assertAlmostEqual", "assertNotAlmostEqual", "assertRaises",
})


# ---------------------------------------------------------------- 载入


def _path_list(values) -> list[str]:
    if isinstance(values, str):
        return [values] if values.strip() else []
    if isinstance(values, (list, tuple)):
        return [str(v) for v in values if str(v).strip()]
    return []


SKIP_DIRS = (".git", "node_modules", "__pycache__", ".venv", "venv", ".workbuddy")


def _scannable_carriers(root: Path) -> set[str]:
    """可核对载体集合：仓库内可被符号级解析的 Python 模块（相对路径）。

    与治理侧 ``binding_advisory.SymbolIndex`` 的收录边界同口径（只 .py、同样跳过
    那几个目录）；不依赖模板模块是否可导入，因此下游项目与最小样例都能独立跑。
    方法仓里 blueprint.cli scan 收录的 component: 节点集是它的**更窄同口径子集**
    （实测：图纸 ⊆ 治理，差集只有 .ledger-upgrade/backups/ 备份副本）。
    """
    out: set[str] = set()
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            if not f.endswith(".py"):
                continue
            full = Path(dp) / f
            try:
                rel = full.relative_to(root).as_posix()
            except ValueError:
                continue
            out.add(rel)
    return out


def load_caps(registry: dict) -> list[dict]:
    caps: list[dict] = []
    if not isinstance(registry, dict):
        return caps
    project = registry.get("project") or {}
    pcode = str(project.get("code") or "PROJECT").strip().upper()
    for mod in registry.get("modules") or []:
        mcode = str(mod.get("code") or "CORE").strip().upper()
        for idx, cap in enumerate(mod.get("caps") or [], 1):
            if not isinstance(cap, dict):
                continue
            domain = str(cap.get("domain") or "ITEM").strip().upper()
            code = str(cap.get("code") or "").strip() or \
                f"{pcode}.{mcode}.{domain}.{idx:02d}"
            caps.append({
                "code": code, "name": str(cap.get("name") or ""), "domain": domain,
                "impl": _path_list(cap.get("impl")),
                "tests": _path_list(cap.get("tests")),
                "records": _path_list(cap.get("test_records")),
            })
    return caps


def parse_record_cases(text: str) -> list[str]:
    fields: dict[str, str] = {}
    for line in str(text or "").splitlines():
        m = RECORD_FIELD_RE.match(line)
        if m:
            fields.setdefault(m.group(1), m.group(2).strip())
    raw = fields.get("cases", "")
    if not raw:
        return []
    if raw.startswith("["):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, list):
            return [str(x).strip() for x in data if str(x).strip()]
    return [p.strip().strip("`\"'") for p in raw.strip("[]").split(",") if p.strip()]


def short_name(case_id: str) -> str:
    return case_id.split(".", 1)[1] if "." in case_id else case_id


def method_of(case_id: str) -> str:
    s = short_name(case_id)
    return s.split(".")[-1] if s else ""


# ---------------------------------------------------------------- 测试档解析


def path_expr(node) -> str | None:
    """把 ``ROOT / "a" / "b.py"`` 还原成 "a/b.py"（左到右，不靠 walk 顺序）。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left = path_expr(node.left)
        right = path_expr(node.right)
        if right is None:
            return None
        if left is None:
            return right          # 左端是 ROOT 之类的根变量：当作仓库根
        return f"{left}/{right}"
    if isinstance(node, ast.Call):
        args = [path_expr(a) for a in node.args]
        args = [a for a in args if a]
        if args:
            return args[0]
    return None


def parse_test_module(path: Path, root: Path) -> dict:
    """解析测试档：方法 → {needles, reads, calls}；module 级 import / 动态加载 / 本地函数。"""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeDecodeError, SyntaxError):
        return {"methods": {}, "imports": {}, "orig_name": {}, "const_paths": {},
                "dyn": {}, "locals": {}, "rel": path.name}

    rel = path.relative_to(root).as_posix() if str(path).startswith(str(root)) else path.name

    imports: dict[str, str] = {}
    orig_name: dict[str, str] = {}      # 别名 → 模块里的原名（from X import a as b）
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            base = node.module or ""
            for a in node.names:
                if a.name != "*":
                    imports[a.asname or a.name] = base
                    orig_name[a.asname or a.name] = a.name
        elif isinstance(node, ast.Import):
            for a in node.names:
                imports[a.asname or a.name.split(".")[0]] = a.name

    const_paths: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            joined = path_expr(node.value) or ""
            if PATHLIKE_RE.match(joined):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        const_paths[tgt.id] = joined

    # 动态加载：spec_from_file_location → module_from_spec → 别名
    spec_alias: dict[str, str] = {}
    spec_var: dict[str, str] = {}
    dyn: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "spec_from_file_location" and len(node.args) >= 2:
            alias = node.args[0]
            if isinstance(alias, ast.Constant) and isinstance(alias.value, str):
                joined = path_expr(node.args[1]) or ""
                if PATHLIKE_RE.match(joined):
                    spec_alias[alias.value] = joined
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) \
                and isinstance(node.value.func, ast.Attribute) \
                and node.value.func.attr == "spec_from_file_location":
            joined = path_expr(node.value.args[1]) or ""
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and PATHLIKE_RE.match(joined):
                    spec_var[tgt.id] = joined
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) \
                and isinstance(node.value.func, ast.Attribute) \
                and node.value.func.attr == "module_from_spec" \
                and node.value.args and isinstance(node.value.args[0], ast.Name):
            path = spec_var.get(node.value.args[0].id)
            if path:
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        dyn[tgt.id] = path
    dyn.update(spec_alias)

    # 本地函数 → 它们的属性调用 / 名字调用（供 1~2 跳调用链解析）
    locals_map: dict[str, dict] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            attrs: list[tuple[str, str]] = []
            names: list[str] = []
            for sub in ast.walk(node):
                if isinstance(sub, ast.Call):
                    if isinstance(sub.func, ast.Attribute) \
                            and isinstance(sub.func.value, ast.Name):
                        attrs.append((sub.func.value.id, sub.func.attr))
                    elif isinstance(sub.func, ast.Name):
                        names.append(sub.func.id)
            locals_map[node.name] = {"attrs": attrs, "names": names}

    methods: dict[str, dict] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not node.name.startswith("test"):
            continue
        needles: set[str] = set()
        reads: set[str] = set()
        calls: list = []
        for sub in ast.walk(node):
            if isinstance(sub, ast.Call):
                if isinstance(sub.func, ast.Attribute):
                    if isinstance(sub.func.value, ast.Name):
                        dp = dyn.get(sub.func.value.id)
                        if dp:
                            reads.add(dp)
                        calls.append((sub.func.value.id, sub.func.attr))
                    if sub.func.attr in ASSERT_ATTRS:
                        for arg in sub.args:
                            if isinstance(arg, ast.Constant) and isinstance(arg.value, str) \
                                    and len(arg.value.strip()) >= NEEDLE_MIN_LEN:
                                needles.add(arg.value)
                elif isinstance(sub.func, ast.Name):
                    calls.append(sub.func.id)
            elif isinstance(sub, ast.Name):
                p = const_paths.get(sub.id)
                if p:
                    reads.add(p)
            elif isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                v = sub.value.strip()
                if PATHLIKE_RE.match(v):
                    reads.add(v)
        methods[node.name] = {"needles": needles, "reads": reads, "calls": calls}

    return {"methods": methods, "imports": imports, "orig_name": orig_name,
            "const_paths": const_paths, "dyn": dyn, "locals": locals_map, "rel": rel}


# ---------------------------------------------------------------- 归属


def assign_owner(case_short: str, markers: dict[str, str],
                 impl_tags: dict[str, tuple[str, ...]] | None = None) -> str | None:
    """把断言归给某个能力点：先按 impl 文件名的专属标签精确归属，再退领域标记。

    两路口径各有适用结构，缺一会把「共享测试档 + 独立契约方法」误判成串号：

    * **精确路**：能力点声明了 ``src/contracts/doc_<tag>.py`` 这类专属实现时，
      方法名中的 ``doc_<tag>`` 与 impl 一一对应，直接归属。标签比领域标记更专门，
      且能区分同 domain 的多个能力点（如 GOV.01 / GOV.02 / GOV.03）。
    * **领域路**（原逻辑）：方法名形如 ``test_<主语>_<修饰>_<性质>``，按**出现位置
      最靠后**的领域标记归属；同位置再比长度。用于没有专属 impl 标签的项目
      （如最小样例的 alpha_impl.py）——这条路保留逐字相同证据判 fail 的红线。

    两路都找不到 ⇒ 无主断言。精确路优先，只有它无命中时才退领域路。
    """
    low = case_short.lower()
    if impl_tags:
        best: tuple[int, str] | None = None
        for code, tags in impl_tags.items():
            for tag in tags:
                pos = low.rfind(tag)
                if pos < 0:
                    continue
                cand = (len(tag), code)      # 标签越长越专门
                if best is None or cand > best:
                    best = cand
        if best is not None:
            return best[1]
    best_mark: tuple[int, int, str] | None = None
    for code, marker in markers.items():
        if not marker:
            continue
        pos = low.rfind(marker)
        if pos < 0:
            continue
        cand = (pos, len(marker), code)
        if best_mark is None or cand[:2] > best_mark[:2]:
            best_mark = cand
    return best_mark[2] if best_mark else None


_IMPL_TAG_RE = re.compile(r"doc_([a-z0-9_]+)\.py$", re.I)


def impl_tags_of(caps: list[dict]) -> dict[str, tuple[str, ...]]:
    """从能力点声明的 impl 提取专属契约标签（doc_<tag>.py → tag）。

    只对形如 ``**/doc_<tag>.py`` 的专属实现生效；`scripts/alpha_impl.py`
    之类没有该形态，返回空 ⇒ 退回领域路，不改变既有判据语义。
    """
    out: dict[str, tuple[str, ...]] = {}
    for c in caps:
        tags = tuple(sorted({m.group(1).lower() for imp in c.get("impl", [])
                             if (m := _IMPL_TAG_RE.search(imp))}))
        if tags:
            out[c["code"]] = tags
    return out


# ---------------------------------------------------------------- 判定


def evaluate(root: Path, registry: dict) -> list[dict]:
    caps = load_caps(registry)
    markers = {c["code"]: str(c.get("domain") or "").strip().lower() for c in caps}

    # binding_advisory 的权威实现随方法资产安装：ledger 在 templates/，下游项目
    # （如 julia-dev-squad）没有 templates/，但治理侧有 governance/ 副本。
    # 按候选路径查找（与 rebuild_all 的 TOOL_RUN_TESTS_CANDIDATES 同纪律），
    # 任一处有可用实现即加载；全都没有才退 fallback。不能写死单一路径——
    # 否则跨仓诊断可能因安装形态不同退化成 .py 形态兜底，把真实断言误判成无主。
    sym_idx = None
    for candidate in ("templates", "governance"):
        cand_dir = root / candidate
        if not (cand_dir / "binding_advisory.py").is_file():
            continue
        sys.path.insert(0, str(cand_dir))
        try:
            from binding_advisory import SymbolIndex  # type: ignore
            sym_idx = SymbolIndex(root, None)
            break
        except Exception:                                # pragma: no cover
            continue
    # 可核对载体 = 治理证据模型（SymbolIndex）能索引到��文件。
    # 这是治理侧自己的边界（AST 符号级解析只看 .py），不是另造一套规则：
    # 声明了但索引不到的载体，在证据链里只以「路径」形式存在——
    # 绑定门禁看不到它、图纸/载体扫描也看不到它 ⇒ 它对等级判定零贡献。
    # 权威口径取 binding_advisory.SymbolIndex（随安装副本到下游）；模块不可用时
    # 退化为「Python 模块」形态规则并标注 fallback（硬门必须用 authoritative）。
    # 不硬编码 .py 语义：若绑定判据将来支持 HTML/JS 声明式载体，收录集合
    # 自动扩展，判据自动跟随（eng-truth 倾向的路线 b）。
    scannability_source = "authoritative"
    if sym_idx is not None:
        scannable: set[str] = set()
        for rels in getattr(sym_idx, "_index", {}).values():
            scannable |= set(rels)
    else:
        scannable = _scannable_carriers(root)
        scannability_source = "fallback"

    parsed: dict[str, dict] = {}
    for c in caps:
        merged = {"methods": {}, "imports": {}, "orig_name": {}, "const_paths": {},
                  "dyn": {}, "locals": {}, "rel": c["tests"][0] if c["tests"] else ""}
        for t in c["tests"]:
            p = root / t
            if not p.is_file():
                continue
            one = parse_test_module(p, root)
            merged["methods"].update(one["methods"])
            merged["imports"].update(one["imports"])
            merged["orig_name"].update(one["orig_name"])
            merged["const_paths"].update(one["const_paths"])
            merged["dyn"].update(one["dyn"])
            merged["locals"].update(one["locals"])
        parsed[c["code"]] = merged

    raw_cases: dict[str, list[str]] = {}
    for c in caps:
        got: list[str] = []
        for r in c["records"]:
            p = root / r
            if not p.is_file():
                continue
            try:
                got.extend(parse_record_cases(p.read_text(encoding="utf-8")))
            except OSError:
                pass
        raw_cases[c["code"]] = sorted(set(got))

    owner_of: dict[str, str | None] = {}
    tags = impl_tags_of(caps)
    for code, ids in raw_cases.items():
        for cid in ids:
            owner_of[cid] = assign_owner(short_name(cid), markers, tags)

    tests_key = {c["code"]: frozenset(c["tests"]) for c in caps}
    competitors = {c["code"]: [o["code"] for o in caps
                                if o["code"] != c["code"]
                                and tests_key[o["code"]] == tests_key[c["code"]]]
                   for c in caps}

    def resolve_attr(mod: dict, base: str, attr: str) -> str | None:
        """属性调用 base.attr ⇒ attr 的定义文件。"""
        dp = mod["dyn"].get(base)
        if dp:
            return dp
        dotted = mod["imports"].get(base)
        if not dotted or sym_idx is None:
            return None
        try:
            got = sym_idx.resolve_symbol(dotted, attr, near=mod.get("rel", ""))
        except Exception:                                # pragma: no cover
            return None
        return got[0] if got else None

    def resolve_name(mod: dict, name: str) -> str | None:
        """名字调用 name ⇒ 定义文件（``from X import a as b`` 要用原名 a 去解析）。"""
        dotted = mod["imports"].get(name)
        if not dotted or sym_idx is None:
            return None
        orig = mod.get("orig_name", {}).get(name, name)
        try:
            got = sym_idx.resolve_symbol(dotted, orig, near=mod.get("rel", ""))
        except Exception:                                # pragma: no cover
            return None
        return got[0] if got else None

    def exercised_files(mod: dict, method: str) -> set[str]:
        """一个测试方法实际动过的实现文件（含本地助手调用链）。"""
        info = mod["methods"].get(method)
        if not info:
            return set()
        out: set[str] = set()
        for r in info["reads"]:
            if (root / r).is_file():
                out.add(r)
        frontier = [(c, 0) for c in info["calls"]]
        seen_calls: set = set()
        while frontier:
            item, depth = frontier.pop()
            if isinstance(item, tuple):
                base, attr = item
                f = resolve_attr(mod, base, attr)
                if f:
                    out.add(f)
                continue
            name = item
            f = resolve_name(mod, name)
            if f:
                out.add(f)
            if depth < LOCAL_CALL_DEPTH and name in mod["locals"]:
                loc = mod["locals"][name]
                for pair in loc["attrs"]:
                    if pair not in seen_calls:
                        seen_calls.add(pair)
                        frontier.append((pair, depth + 1))
                for nm in loc["names"]:
                    if nm != name:
                        frontier.append((nm, depth + 1))
        return out

    results: list[dict] = []
    for c in caps:
        code = c["code"]
        ids = raw_cases[code]
        sset = set(ids)
        impl = set(c["impl"])
        mod = parsed[code]

        # ---- S1 证据可区分性
        twins = [o for o in competitors[code] if set(raw_cases[o]) == sset and sset]
        if not c["records"]:
            s1, s1_detail = STATUS_NA, "未声明 L4 记录"
        elif not ids:
            s1, s1_detail = STATUS_FAIL, "记录里解析不出用例集合"
        elif twins:
            s1 = STATUS_FAIL
            s1_detail = f"证据集合与 {','.join(twins)} 逐字相同"
        else:
            s1, s1_detail = STATUS_PASS, f"证据集合独特（{len(ids)} 条）"

        # ---- S2 载荷归属一致性
        own_methods: list[str] = []
        stolen: list[str] = []
        for cid in ids:
            m = method_of(cid)
            own = owner_of.get(cid)
            if own is None or own == code:
                own_methods.append(m)
            else:
                stolen.append(f"{m}→属于 {own}")
        exercised_detail: dict[str, list[str]] = {}
        exercised_ok: list[str] = []
        foreign: set[str] = set()
        exercised_all: set[str] = set()
        for m in own_methods:
            hit = exercised_files(mod, m)
            exercised_all |= hit
            if hit & impl:
                exercised_ok.append(m)
                exercised_detail[m] = sorted(hit & impl)
            foreign |= (hit - impl)
        ratio = (len(exercised_ok) / len(own_methods)) if own_methods else 0.0
        # 可核对载体：声明的载体里，治理模型能核对（被 SymbolIndex 收录）的那部分
        impl_scannable = impl & scannable
        impl_unscannable = impl - scannable
        verifiable = exercised_all & impl_scannable
        unverifiable = (exercised_all & impl_unscannable)
        missing_carriers = sorted(f for f in impl if not (root / f).exists())
        if missing_carriers:
            carrier_form = "missing"
        elif unverifiable and not verifiable:
            carrier_form = "unscannable"
        elif unverifiable:
            carrier_form = "mixed"
        else:
            carrier_form = "ok"
        if not c["records"]:
            s2, s2_detail = STATUS_NA, "未声明 L4 记录"
        elif missing_carriers:
            s2 = STATUS_FAIL
            s2_detail = f"声明的载体不存在：{missing_carriers[:2]}"
        elif not own_methods:
            s2 = STATUS_FAIL
            s2_detail = "证据里没有属于本能力的断言"
        elif not verifiable:
            if not (exercised_all & impl):
                s2 = STATUS_FAIL
                s2_detail = ("自有断言没有一条行使了自己声明的 impl——"
                             f"证据指向的不是真实实现载体（落在 {sorted(foreign)[:2]} 上）")
            else:
                s2 = STATUS_FAIL
                s2_detail = ("自有断言只落在**不可核对的载体**上（"
                             f"{sorted(unverifiable)[:2]}）——声明了但治理模型扫不到，"
                             "绑定门禁与图纸都看不见它，等级仍靠旁证撑起")
        else:
            s2 = STATUS_PASS
            s2_detail = (f"{len(exercised_ok)}/{len(own_methods)} 条自有断言行使了"
                         f"**可核对**的声明载体（{ratio:.0%}，可核对 {len(impl_scannable)}"
                         f"/{len(impl)}）")

        # ---- S3 记录—归属一致性
        if not competitors[code]:
            s3, s3_detail = STATUS_PASS, "没有声明同一测试档集的竞争者"
        elif stolen:
            s3 = STATUS_FAIL
            s3_detail = f"记录领了别人的断言：{stolen[0]}"
        else:
            unowned = [method_of(cid) for cid in ids if owner_of.get(cid) is None]
            if unowned:
                s3 = STATUS_FAIL
                s3_detail = f"记录领了无主断言：{unowned[0]}"
            else:
                s3, s3_detail = STATUS_PASS, "记录只领自己的断言"

        verdict = (STATUS_FAIL if STATUS_FAIL in (s1, s2, s3)
                   else STATUS_NA if STATUS_NA in (s1, s2, s3) else STATUS_PASS)

        results.append({
            "code": code, "domain": c["domain"], "verdict": verdict,
            "s1": s1, "s1_detail": s1_detail,
            "s2": s2, "s2_detail": s2_detail,
            "s3": s3, "s3_detail": s3_detail,
            "cases": len(ids), "own_methods": len(own_methods),
            "carrier_ratio": round(ratio, 3), "competitors": competitors[code],
            "impl": c["impl"], "tests": c["tests"],
            "exercised": exercised_detail,
            "carrier_form": carrier_form,
            "scannability_source": scannability_source,
            "impl_scannable": sorted(impl_scannable),
            "impl_unscannable": sorted(impl_unscannable),
            "verifiable": sorted(verifiable),
            "unverifiable": sorted(unverifiable),
            "missing_carriers": missing_carriers,
        })
    return results


def main() -> int:
    ap = argparse.ArgumentParser(description="证据强度探针（只读）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--registry", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    reg_path = Path(args.registry) if args.registry else root / "governance" / "registry.json"
    if not reg_path.is_file():
        print(f"[ERR] registry 不存在：{reg_path}", file=sys.stderr)
        return 2
    try:
        registry = json.loads(reg_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"[ERR] registry 不可解析：{exc}", file=sys.stderr)
        return 2
    results = evaluate(root, registry)
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0
    print(f"{'能力点':30s} {'判定':6s} {'S1':5s} {'S2':5s} {'S3':5s}  说明")
    for r in results:
        print(f"{r['code']:30s} {r['verdict']:6s} {r['s1']:5s} {r['s2']:5s} {r['s3']:5s} "
              f"[载体形态={r.get('carrier_form')}]  "
              f"{r['s1_detail']} | {r['s2_detail']} | {r['s3_detail']}")
    bad = [r for r in results if r["verdict"] == STATUS_FAIL]
    print(f"\n合计：{len(results)} 个能力点 · fail {len(bad)} 个"
          f"{'（' + ','.join(r['code'] for r in bad) + '）' if bad else ''}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
