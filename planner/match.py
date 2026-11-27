"""意图 → 能力匹配：把一句人话映射到仓库里已存在的能力点。

核心纪律：诚实匹配
------------------
宁可说「没找到相关能力」，也不硬凑一个答案。理由：

* **误导性命中比不命中更糟**——把「email 通知」指到一个不相干的能力上，
  比老实说「没找到，这大概是新功能」危害大得多；
* 所以命中必须**可解释**：每条候选都带 ``reasons``（命中了哪个词 ``term``、
  命中在哪个字段 ``field``、这条理由值多少分 ``score``），没有理由的候选一律不出现；
* **单字相同永远不算命中**：只共享一个字（如「通」）只能用来给「相邻建议」，
  绝不能当成「你要改的是它」。

评分规则（为什么这么定）
------------------------
1. **字段定基础分**——字段越语义化越可信：

   ================  =====  ====================================================
   字段                基础分  含义
   ================  =====  ====================================================
   ``name``            1.30   能力中文名：人写的语义，最可信
   ``domain``          1.20   能力域名（能力码第三段，如 BOARD）：标识符，稳
   ``file``            1.00   实现文件名
   ``path``            1.00   实现相对路径
   ``code``            0.85   能力码里可区分的其它段
   ``module``          0.85   模块中文名（registry 口径）
   ``module_dir``      0.70   图纸模块层的目录名（如 scripts）
   ================  =====  ====================================================

   目录名压得低，是因为它命中往往只说明「在同一个目录里」，
   不能单独当成「你要做的是这件事」；文件名与路径同权，因为两者都是
   点名具体实现文件（同一词命中两者时只记更具体的那条，不重复计分）。

2. **词长定系数**——中文 2 字起按 ``1.0 + 0.15×(长度-2)`` 递增（封顶 1.6），
   拉丁串按 ``1.0 + 0.06×(长度-3)`` 递增（封顶 1.5）；单字只有 0.25。

3. **总分 = 最强一条 + 其余各条的四分之一**——一个精确命中压过一堆泛泛的词；
   多个理由互相印证时能加分，但堆不出假命中。

4. **命中门槛 1.15**——低于它一律判「未命中」。定这个数是因为：一个中文名里的
   二字词（1.30）已经过线，一个目录名命中（0.70）不够，一个能力域名
   （1.20×1.1≈1.32）够。

5. **命中还要过「可靠」这一关**——要么有 ≥2 个**不同**的词命中（互相印证），
   要么有 1 条**精确理由**（词长 ≥3 中文 / ≥5 拉丁、与字段值完全相等、
   或命中能力码 / 域名这类标识字段）。只命中「体验」这种泛词时宁可判未命中。

6. **中文按二字组合切**（无分词器时的最小可靠单位），不生成三 / 四字组合——
   中文没有空格，三字组合常常是跨词片段，会造出假命中；
   拉丁串整体保留（``board_contract.py`` 不拆成 ``board`` + ``contract``）。

置信度：``high``（≥1.70 且领先第二名 ≥0.40）/ ``medium``（命中但不够硬）/
``low``（沾边未命中）/ ``none``（连沾边都没有）。

零第三方依赖、纯函数、不写任何文件。
"""
from __future__ import annotations

import re

SCHEMA = "planner-match/1"

# --------------------------------------------------------------------------- #
# 门槛与权重（理由见模块 docstring）
# --------------------------------------------------------------------------- #
HIT_THRESHOLD = 1.15      # 低于此分一律判「未命中」
MEDIUM_BAR = 1.30         # 命中且够硬 → medium
HIGH_BAR = 1.70           # 命中且够硬且领先足够多 → high
MARGIN_MIN = 0.40         # 领先第二名不到这个差值 → 只能说 medium（分不清是哪一个）

FIELD_BASE = {
    "name": 1.30,
    "domain": 1.20,
    "file": 1.00,
    "path": 1.00,
    "code": 0.85,
    "module": 0.85,
    "module_dir": 0.70,
}

FIELD_LABEL = {
    "name": "能力中文名",
    "domain": "能力域名",
    "file": "实现文件名",
    "code": "能力码",
    "module": "模块名",
    "module_dir": "图纸模块目录",
    "path": "实现路径",
}

# 标识性字段：命中这里基本等于点名，单独一条即可成立。
RELIABLE_FIELDS = frozenset({"domain", "code"})

# 中文整段最长多少字还整段参与匹配（再长就不可能整体命中）。
MAX_RUN_LEN = 8

_TOKEN_SPLIT_RE = re.compile(r"[^\w./\-]+", re.UNICODE)
_RUN_RE = re.compile(r"[一-鿿]+|[A-Za-z0-9_./\-]+")
_CJK_RE = re.compile(r"[一-鿿]+")


# --------------------------------------------------------------------------- #
# 意图拆词
# --------------------------------------------------------------------------- #
def _is_cjk(text: str) -> bool:
    return bool(_CJK_RE.fullmatch(text))


def _extract_terms(intent: str) -> list[dict]:
    """把一句人话拆成可匹配的词。

    返回 ``[{"term", "key", "kind", "weak"}]``：

    * ``term`` 展示用（保留原样大小写），``key`` 匹配用（拉丁串小写）；
    * ``weak=True`` 是单字，只能给「相邻建议」，永不单独成立命中；
    * 拉丁串整体保留（含 ``/`` 与 ``.``，这样 ``src/notify.py`` 是一个完整的路径原子）、
      中文按二字组合切——理由见模块 docstring 第 6 条。
    """
    terms: list[dict] = []
    seen: set[str] = set()

    def add(term: str, kind: str, weak: bool) -> None:
        if not term or (term, kind) in seen:
            return
        seen.add((term, kind))
        terms.append({
            "term": term,
            "key": term.lower() if kind == "latin" else term,
            "kind": kind,
            "weak": weak,
        })

    for token in _TOKEN_SPLIT_RE.split(str(intent or "")):
        token = token.strip("./_-")
        if not token:
            continue
        for run in _RUN_RE.findall(token):
            if _is_cjk(run):
                if len(run) == 1:
                    add(run, "cjk", True)
                    continue
                if len(run) <= MAX_RUN_LEN:
                    add(run, "cjk", False)
                for i in range(len(run) - 1):
                    add(run[i:i + 2], "cjk", False)
                for i in range(len(run)):
                    add(run[i:i + 1], "cjk", True)
            elif len(run) >= 2:
                add(run, "latin", False)
    return terms


def _contains(haystack: str, key: str, term: dict) -> bool:
    """字段值里是否含有这个词（拉丁串不区分大小写）。"""
    if term["kind"] == "latin":
        return key in haystack.lower()
    return key in haystack


def _length_factor(term: dict) -> float:
    """词长系数：中文单字 0.25（弱），其余按长度递增（封顶 1.6 / 1.5）。"""
    n = len(term["term"])
    if term["kind"] == "cjk":
        if n == 1:
            return 0.25
        return min(1.6, 1.0 + 0.15 * (n - 2))
    return min(1.5, max(0.94, 1.0 + 0.06 * (n - 3)))


# --------------------------------------------------------------------------- #
# 能力档案（图纸 + 证据账本合成）
# --------------------------------------------------------------------------- #
def _profiles(graph: dict, evidence: dict) -> list[dict]:
    """汇总每个能力码可用于匹配的字段。

    图纸侧给出：实现组件（capability → component 的 contains 边）、组件所属目录模块
    （module → component 的 contains 边）、能力域名与模块名（节点 meta）；
    证据账本侧给出：能力中文名。两边以**能力码**为坐标系对齐。
    """
    graph = graph if isinstance(graph, dict) else {}
    evidence = evidence if isinstance(evidence, dict) else {}

    nodes: dict[str, dict] = {}
    for node in graph.get("nodes", []) or []:
        if isinstance(node, dict) and isinstance(node.get("id"), str):
            nodes[node["id"]] = node

    # 组件 → 所属目录模块（图纸模块层）
    module_of_component: dict[str, str] = {}
    for edge in graph.get("edges", []) or []:
        if not isinstance(edge, dict) or edge.get("kind") != "contains":
            continue
        frm, to = str(edge.get("from") or ""), str(edge.get("to") or "")
        if not frm.startswith("module:") or not to.startswith("component:"):
            continue
        module = nodes.get(frm, {})
        path = module.get("path") or module.get("meta", {}).get("dir") or module.get("label")
        if path:
            module_of_component[to] = str(path)

    # 能力 → 实现组件
    components: dict[str, list[str]] = {}
    for edge in graph.get("edges", []) or []:
        if not isinstance(edge, dict) or edge.get("kind") != "contains":
            continue
        frm, to = str(edge.get("from") or ""), str(edge.get("to") or "")
        if frm.startswith("capability:") and to.startswith("component:"):
            components.setdefault(frm[len("capability:"):], []).append(to)

    # 图纸里的能力节点
    graph_caps: dict[str, dict] = {}
    for node in nodes.values():
        if node.get("type") != "capability":
            continue
        meta = node.get("meta") or {}
        code = str(meta.get("code") or node["id"][len("capability:"):])
        graph_caps[code] = node

    ev_caps = evidence.get("capabilities") if isinstance(evidence.get("capabilities"), dict) else {}

    codes = sorted(set(graph_caps) | set(ev_caps))

    # 出现在**所有**能力码里的段（项目段 / 模块段）不具区分力，不参与匹配。
    segment_counts: dict[str, int] = {}
    for code in codes:
        for seg in code.split("."):
            if seg.isdigit():
                continue
            segment_counts[seg] = segment_counts.get(seg, 0) + 1
    universal = {seg for seg, n in segment_counts.items() if n == len(codes) and len(codes) > 1}

    profiles: list[dict] = []
    for code in codes:
        node = graph_caps.get(code, {})
        meta = node.get("meta") or {}
        ev = ev_caps.get(code) if isinstance(ev_caps.get(code), dict) else {}

        name = str(ev.get("name") or node.get("label") or code)
        domain = str(meta.get("domain") or "")
        module = str(meta.get("module") or "")

        comps = sorted(set(components.get(code, [])))
        files: list[str] = []
        paths: list[str] = []
        dirs: list[str] = []
        for comp in comps:
            comp_node = nodes.get(comp, {})
            path = comp_node.get("path") or comp[len("component:"):]
            paths.append(str(path))
            files.append(str(path).rsplit("/", 1)[-1])
            directory = module_of_component.get(comp)
            if directory:
                dirs.append(directory)

        # 能力码字段：整串 + 可区分的段（不含域名段、纯数字段、全局共有段）
        code_values = [code]
        segments = [s for s in code.split(".") if not s.isdigit() and s not in universal]
        if domain and domain in segments:
            segments = [s for s in segments if s != domain]
        code_values.extend(segments)

        fields: list[tuple[str, str]] = [("name", name)]
        if domain:
            fields.append(("domain", domain))
        for value in code_values:
            fields.append(("code", value))
        if module:
            fields.append(("module", module))
        for directory in sorted(set(dirs)):
            fields.append(("module_dir", directory))
        for filename in sorted(set(files)):
            fields.append(("file", filename))
        for path in sorted(set(paths)):
            fields.append(("path", path))

        profiles.append({
            "code": code,
            "name": name,
            "domain": domain,
            "module": module,
            "components": comps,
            "files": sorted(set(files)),
            "paths": sorted(set(paths)),
            "dirs": sorted(set(dirs)),
            "fields": fields,
        })
    return profiles


# --------------------------------------------------------------------------- #
# 打分
# --------------------------------------------------------------------------- #
def _score(profile: dict, terms: list[dict]) -> dict | None:
    """给一个能力打分；无任何理由返回 None（没有理由的候选一律不出现）。"""
    reasons: list[dict] = []

    for term in terms:
        key = term["key"]
        hit_fields: set[str] = set()
        for field, value in profile["fields"]:
            haystack = value.lower() if term["kind"] == "latin" else value
            if key not in haystack:
                continue
            # 冗余抑制：同一个词命中同一件事时只记更具体的那条，不重复计分。
            if field == "path":
                directory = value.rsplit("/", 1)[0] if "/" in value else ""
                filename = value.rsplit("/", 1)[-1]
                in_dir = _contains(directory, key, term)
                in_file = _contains(filename, key, term)
                if in_dir and not in_file and "module_dir" in hit_fields:
                    continue          # 目录已经记过
                if in_file and not in_dir and "file" in hit_fields:
                    continue          # 文件名已经记过
            if field == "code" and value == profile["code"] and "domain" in hit_fields:
                continue
            exact = key == haystack
            factor = _length_factor(term)
            specific = (
                (not term["weak"])
                and (
                    exact
                    or field in RELIABLE_FIELDS
                    or (term["kind"] == "cjk" and len(term["term"]) >= 3)
                    or (term["kind"] == "latin" and len(term["term"]) >= 5)
                )
            )
            reasons.append({
                "term": term["term"],
                "field": field,
                "field_label": FIELD_LABEL.get(field, field),
                "value": value,
                "score": round(FIELD_BASE.get(field, 0.5) * factor, 4),
                "weak": term["weak"],
                "exact": exact,
                "specific": specific,
            })
            hit_fields.add(field)

    if not reasons:
        return None

    # 弱理由（单字）只在没有强理由时保留：强命中在场时单字没有增量价值。
    strong = [r for r in reasons if not r["weak"]]
    if strong:
        reasons = strong

    # 包含抑制：同一字段里，更长的命中已经覆盖了更短的命中，短的不再重复计分。
    kept: list[dict] = []
    for reason in reasons:
        subsumed = any(
            other is not reason
            and other["field"] == reason["field"]
            and len(other["term"]) > len(reason["term"])
            and reason["term"].lower() in other["term"].lower()
            for other in reasons
        )
        if not subsumed:
            kept.append(reason)
    reasons = kept

    # 碎片抑制：跨词的碎片（它的字已被同字段其它命中词完全覆盖）不带来新信息，
    # 例如「看板体验」被切出「看板」「板体」「体验」时，「板体」不该算一条独立理由。
    kept = []
    for reason in reasons:
        covered: set[str] = set()
        for other in reasons:
            if other is reason or other["field"] != reason["field"]:
                continue
            covered |= set(other["term"])
        if set(reason["term"]) <= covered:
            continue
        kept.append(reason)
    reasons = kept
    if not reasons:
        return None

    reasons.sort(key=lambda r: (-r["score"], r["term"], r["field"]))
    top = reasons[0]["score"]
    score = round(top + 0.25 * sum(r["score"] for r in reasons[1:]), 4)

    distinct = len({r["term"] for r in reasons})
    specific = any(r["specific"] for r in reasons)
    reliable = distinct >= 2 or specific

    return {
        "code": profile["code"],
        "name": profile["name"],
        "score": score,
        "reasons": reasons,
        "distinct_terms": distinct,
        "reliable": reliable,
        "hit": bool(reliable and score >= HIT_THRESHOLD),
        "files": profile["files"],
        "paths": profile["paths"],
        "dirs": profile["dirs"],
        "module": profile["module"],
        "domain": profile["domain"],
    }


def _why(candidate: dict) -> str:
    """把命中理由讲成人话：命中了哪个词、命中在哪。"""
    grouped: dict[str, list[str]] = {}
    for reason in candidate["reasons"]:
        grouped.setdefault(reason["field_label"], []).append(reason["term"])
    parts = []
    for label in FIELD_LABEL.values():
        terms = grouped.get(label)
        if not terms:
            continue
        unique = list(dict.fromkeys(terms))
        parts.append(f"「{'」「'.join(unique)}」出现在{label}里")
    return "；".join(parts)


def _confidence(candidates: list[dict], qualifying: list[dict]) -> str:
    """置信度：命中看强度与领先幅度；未命中看有没有沾边的候选。"""
    if not qualifying:
        return "low" if candidates else "none"
    primary = qualifying[0]
    others = [c for c in candidates if c["code"] != primary["code"]]
    margin = primary["score"] - (others[0]["score"] if others else 0.0)
    if primary["score"] >= HIGH_BAR and margin >= MARGIN_MIN:
        return "high"
    if primary["score"] >= MEDIUM_BAR:
        return "medium"
    return "low"


# --------------------------------------------------------------------------- #
# 主入口
# --------------------------------------------------------------------------- #
def match_capabilities(intent: str, graph: dict, evidence: dict) -> dict:
    """把一句意图匹配到仓库里已存在的能力点。

    返回 ``planner-match/1``::

        {
          "schema": "planner-match/1",
          "intent": "…",
          "hit": bool,                 # 有没有可靠命中
          "confidence": "high|medium|low|none",
          "threshold": 1.15,
          "candidates": [              # 按 score 降序；未命中时用于「相邻建议」
            {"code", "name", "score", "hit", "reliable",
             "reasons": [{"term", "field", "field_label", "value", "score"}]}
          ],
          "terms": [                   # 意图拆出来的词，便于人工核对
            {"term", "kind", "matched": bool, "candidates": [code, …]}
          ]
        }

    诚实性保证：低于门槛一律不判命中；单字命中只进「相邻建议」；
    每条候选都能从 ``reasons`` 逐条追溯到「命中了哪个词、命中在哪」。
    """
    terms = _extract_terms(intent)
    candidates: list[dict] = []
    for profile in _profiles(graph, evidence):
        scored = _score(profile, terms)
        if scored is None:
            continue
        scored["why"] = _why(scored)
        candidates.append(scored)

    candidates.sort(key=lambda c: (-c["score"], c["code"]))
    qualifying = [c for c in candidates if c["hit"]]

    # 每个词命中了哪些能力（人工核对用）
    term_report = []
    for term in terms:
        hit_codes = sorted({
            c["code"] for c in candidates
            if any(r["term"] == term["term"] for r in c["reasons"])
        })
        term_report.append({
            "term": term["term"],
            "kind": term["kind"],
            "weak": term["weak"],
            "matched": bool(hit_codes),
            "candidates": hit_codes,
        })

    return {
        "schema": SCHEMA,
        "intent": str(intent or ""),
        "hit": bool(qualifying),
        "confidence": _confidence(candidates, qualifying),
        "threshold": HIT_THRESHOLD,
        "candidates": candidates,
        "terms": term_report,
    }
