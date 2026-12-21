"""舊格式（governance/system-model/）→ 新格式（governance/model/）。由 model_core.py 呼叫。

只讀舊檔。搬得過去的搬；搬不過去的逐項列在 not_converted，不悄悄丟。
手寫的 state／status 不搬（改由狀態層算）。不猜：能力 code、change、規則屬於哪個能力都不補。
"""
from __future__ import annotations

import re

import _model_base as core
import _model_format as fmt

_COMPUTED = "狀態改由狀態層算，不搬手寫值"
_NO_PLACE = "新格式沒有這個欄位"
_REASONS = {
    "state": _COMPUTED, "status": _COMPUTED, "evidence_tier": _COMPUTED,
    "stage": _COMPUTED, "phase": _COMPUTED,
    "approval": "簽字紀錄要寫在決策帳本（用 model_core sign charter 簽立項），不寫在模型檔裡",
    "review": "人審紀錄要寫在決策帳本，不寫在模型檔裡；舊紀錄請保留原檔",
    "provenance": "新格式沒有這個欄位；是否經人審改看帳本紀錄",
    "metric": "值是 unknown，沒有內容可搬",
}
# composes 的一項：檔案路徑，可帶全形括號註記。
_FILE = re.compile(r"^([A-Za-z0-9_./\-]*[./][A-Za-z0-9_./\-]*)(?:（(.*)）)?$")


class _Converter:
    def __init__(self) -> None:
        self.left: list[dict] = []

    def leave(self, path: str, value: object, reason: str) -> None:
        self.left.append({"path": path, "value": value, "reason": reason})

    def take(self, source: object, path: str, keys: tuple[str, ...]) -> dict:
        """照 keys 搬；其餘全部記進 not_converted。"""
        if not isinstance(source, dict):
            self.leave(path, source, "期望物件")
            return {}
        out = {}
        for key, value in source.items():
            where = f"{path}.{key}" if path else key
            if key in keys and not (key == "metric" and value == "unknown"):
                if value is not None:
                    out[key] = value
            else:
                self.leave(where, value, _REASONS.get(key, _NO_PLACE))
        return out

    def items(self, source: dict, key: str, path: str) -> list:
        value = source.get(key)
        if value is None:
            return []
        if not isinstance(value, list):
            self.leave(path, value, "期望清單")
            return []
        return value


def _ref(value: object) -> object:
    if isinstance(value, str) and value.startswith(core.CHARTER.as_posix() + "#"):
        return fmt.CHARTER.as_posix() + value[len(core.CHARTER.as_posix()):]
    return value


def _charter(c: _Converter, old: dict) -> dict:
    keys = ("id", "title", "problem", "scope", "success_criteria", "principles", "assumptions",
            "abandon_condition", "versions")
    out = {"schema": fmt.CHARTER_SCHEMA,
           **c.take({k: v for k, v in old.items() if k != "schema"}, "", keys)}
    if "scope" in out:
        out["scope"] = c.take(out["scope"], "scope", ("in", "out"))
    if "success_criteria" in out:
        out["success_criteria"] = [
            _criterion(c, x, f"success_criteria[{i}]")
            for i, x in enumerate(c.items(out, "success_criteria", "success_criteria"))]
    if "principles" in out:
        out["principles"] = [c.take(x, f"principles[{i}]", ("id", "text"))
                             for i, x in enumerate(c.items(out, "principles", "principles"))]
    if "versions" in out:
        versions = [c.take(x, f"versions[{i}]", ("version", "date", "note"))
                    for i, x in enumerate(c.items(out, "versions", "versions"))]
        out["versions"] = [v for v in versions if v]
    if isinstance(out.get("abandon_condition"), str):
        out["abandon_condition"] = [out["abandon_condition"]]
    return out


def _criterion(c: _Converter, source: object, path: str) -> dict:
    """判準的 metric 是真內容（即使寫 unknown 也要搬，讓人看到它沒定）。"""
    if not isinstance(source, dict):
        c.leave(path, source, "期望物件")
        return {}
    fields = ("id", "metric", "target", "baseline", "how_to_measure")
    out = {k: v for k, v in source.items() if k in fields and v is not None}
    for k, v in source.items():
        if k not in fields:
            c.leave(f"{path}.{k}", v, _REASONS.get(k, _NO_PLACE))
    return out


def _node(c: _Converter, source: object, path: str, keys: tuple[str, ...]) -> dict:
    out = c.take(source, path, keys + ("source_ref", "metric"))
    if "source_ref" in out:
        out["source_ref"] = _ref(out["source_ref"])
    return out


def _files(c: _Converter, group: dict, path: str) -> list[dict]:
    files = []
    for i, entry in enumerate(c.items(group, "composes", f"{path}.composes")):
        match = _FILE.match(entry) if isinstance(entry, str) else None
        if not match:
            c.leave(f"{path}.composes[{i}]", entry, "不是「檔案路徑（註記）」寫法，放不進 files")
            continue
        item = {"path": match.group(1)}
        note = match.group(2)
        if note:
            if note.startswith("擴充"):
                item["change"] = "extend"
            item["note"] = note
        files.append(item)
    return files


def _blueprint(c: _Converter, old: dict, old_charter: dict, charter: dict) -> dict:
    top = ("id", "version", "goal_ref", "capabilities", "module_groups", "rules", "test_intents",
           "dependencies")
    src = c.take({k: v for k, v in old.items() if k != "schema"}, "", top)
    goal = src.get("goal_ref")
    goal = c.take(goal, "goal_ref", ("id", "digest")) if goal is not None else {}
    if goal.get("digest") != core.digest(old_charter):
        c.leave("goal_ref.digest", goal.get("digest"),
                "舊圖紙綁的摘要和現在的舊立項書不符；新圖紙綁的是轉換後的立項書，請人確認內容")
    out = {"schema": fmt.BLUEPRINT_SCHEMA, "id": src.get("id"),
           "version": src.get("version", 1),
           "charter_ref": {"id": goal.get("id"), "digest": core.digest(charter)}}
    out["capabilities"] = [
        _node(c, x, f"capabilities[{i}]",
              ("id", "code", "name", "change", "impl", "tests", "test_records", "serves",
               "rationale"))
        for i, x in enumerate(c.items(src, "capabilities", "capabilities"))]
    out["modules"] = []
    for i, x in enumerate(c.items(src, "module_groups", "module_groups")):
        path = f"module_groups[{i}]"
        node = _node(c, x, path, ("id", "code", "name", "realizes", "depends_on", "composes",
                                  "ports"))
        files = _files(c, node, path)
        node.pop("composes", None)
        if files:
            node["files"] = files
        if "ports" in node:
            node["ports"] = [
                _node(c, p, f"{path}.ports[{j}]",
                      ("id", "direction", "type", "provides", "requires", "external"))
                for j, p in enumerate(c.items(node, "ports", f"{path}.ports"))]
        out["modules"].append(node)
    out["rules"] = []
    for i, x in enumerate(c.items(src, "rules", "rules")):
        node = _node(c, x, f"rules[{i}]", ("id", "title", "for", "checked_by"))
        node["checked_by"] = [{"ref": ref, "planned": False}
                              for ref in c.items(node, "checked_by", f"rules[{i}].checked_by")]
        out["rules"].append(node)
    out["test_intents"] = [_node(c, x, f"test_intents[{i}]", ("id", "for", "what"))
                           for i, x in enumerate(c.items(src, "test_intents", "test_intents"))]
    if "dependencies" in src:
        out["dependencies"] = src["dependencies"]
    return out


# 完整清單的檔名；不是模型檔，check 不讀它。
LEFT_NAME = "not_converted.json"
LEFT_SCHEMA = "model-convert-left/1"


def convert(old_charter: dict, old_design: dict) -> tuple[dict, dict, list[dict]]:
    c = _Converter()
    charter = _charter(c, old_charter)
    blueprint = _blueprint(c, old_design, old_charter, charter)
    return charter, blueprint, c.left


def summary(left: list[dict]) -> list[str]:
    """同一欄位、同一原因合併成一行；非狀態類的值一併印出。"""
    groups: dict[tuple[str, str], list] = {}
    for item in left:
        key = (re.sub(r"\[\d+\]", "[*]", item["path"]), item["reason"])
        groups.setdefault(key, []).append(item["value"])
    lines = []
    for (path, reason), values in groups.items():
        shown = "、".join(dict.fromkeys(core.canonical(v)[:80] for v in values))
        lines.append(f"{path} ×{len(values)}：{reason}。值：{shown[:240]}")
    return lines
