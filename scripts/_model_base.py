"""圖紙檢查共用的基本函式：摘要、讀模型檔、端口配對、落點。

model_core（入口與舊格式）和 _model_format／_model_convert（新格式）都用它；
本檔不匯入那幾個，依賴維持單向。
"""
from __future__ import annotations

import hashlib
import json
import os
import unicodedata
from pathlib import Path

CHARTER = Path("governance/system-model/goal_charter.json")
DESIGN = Path("governance/system-model/blueprint_design.json")
LANDING_KINDS = ("test", "script")


def canonical(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(obj: dict) -> str:
    payload = {k: v for k, v in obj.items() if k != "model_digest"}
    return "sha256:" + hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()


def model_digest(charter: dict, design: dict) -> str:
    """兩份模型的共同摘要；任一模型改動都會讓五張視圖漂移。"""
    return digest({"charter": digest(charter), "design": digest(design)})


def unique_keys(pairs: list[tuple[str, object]]) -> dict:
    """json 的 object_pairs_hook：同一物件裡重複的鍵一律拒絕（預設是後者悄悄蓋前者）。"""
    doc: dict = {}
    for key, value in pairs:
        if key in doc:
            raise ValueError(f"重複的鍵：{key}")
        doc[key] = value
    return doc


def load(root: Path, rel: Path, strict: bool = False) -> dict:
    p = root / rel
    if not p.is_file():
        raise SystemExit(f"缺少模型檔：{rel}")
    return json.loads(p.read_text(encoding="utf-8"),
                      object_pairs_hook=unique_keys if strict else None)


def source_ref_ok(ref: object, charter: dict, charter_path: Path = CHARTER) -> bool:
    """source_ref 只能指向人批准的 charter 內部路徑，或明確 unsourced。"""
    if ref == "unsourced" or (isinstance(ref, str) and ref.startswith("unsourced:")):
        return True
    if not isinstance(ref, str):
        return False
    path, sep, frag = ref.partition("#")
    if not sep or path != charter_path.as_posix() or not frag:
        return False
    obj: object = charter
    for part in frag.split("."):
        if isinstance(obj, list):
            obj = next((x for x in obj if isinstance(x, dict) and x.get("id") == part), None)
        elif isinstance(obj, dict):
            obj = obj.get(part)
        else:
            return False
        if obj is None:
            return False
    return True


def port_errors(groups: list, caps: set) -> tuple[list[str], list[str]]:
    """端口配對。external=true 的端口接專案外，不要求配對，但能力仍須宣告。"""
    errors: list[str] = []
    ports = [p for g in groups for p in (g.get("ports") or [])]
    inner = [p for p in ports if p.get("external") is not True]
    provides = [p for p in inner if p.get("direction") == "out"]
    requires = [p for p in inner if p.get("direction") == "in"]
    for p in provides:
        match = [r for r in requires if r.get("type") == p.get("type")]
        if not match:
            errors.append(f"孤端口（out 無 in 配對）：{p.get('id')} type={p.get('type')}")
        elif p.get("provides") not in caps:
            errors.append(f"端口 {p.get('id')} provides 未宣告能力：{p.get('provides')}")
        elif any(r.get("requires") != p.get("provides") for r in match):
            errors.append(f"端口語意錯配：{p.get('id')} provides={p.get('provides')} "
                          f"但 {match[0].get('id')} requires={match[0].get('requires')}")
    for r in requires:
        if not any(p.get("type") == r.get("type") for p in provides):
            errors.append(f"孤端口（in 無 out 配對）：{r.get('id')} type={r.get('type')}")
        elif r.get("requires") not in caps:
            errors.append(f"端口 {r.get('id')} requires 未宣告能力：{r.get('requires')}")
    for p in ports:
        key = {"out": "provides", "in": "requires"}.get(p.get("direction"))
        if p.get("external") is True and key and p.get(key) not in caps:
            errors.append(f"端口 {p.get('id')} {key} 未宣告能力：{p.get(key)}")
    return errors, []


def _fold(name: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", name).casefold())


def _spelling_error(base: Path, parts: list[str]) -> str:
    """逐段對目錄列表：大小寫或正規化不敏感的檔案系統會放行寫錯的名字，到 Linux 才紅。

    一次改完所有寫錯的段，回完整的正確寫法。
    """
    cur = base
    fixed = list(parts)
    wrong: list[str] = []
    forms: list[str] = []
    for i, part in enumerate(parts):
        if part == "..":
            cur = cur.resolve().parent
            continue
        try:
            names = os.listdir(cur)
        except (FileNotFoundError, NotADirectoryError):
            break
        name = part
        if part not in names:
            close = sorted(n for n in names if _fold(n) == _fold(part))
            if not close:
                break
            name = fixed[i] = close[0]
            if unicodedata.normalize("NFC", name) == unicodedata.normalize("NFC", part):
                wrong.append("Unicode 正規化（NFC／NFD）")
                forms.append("NFC" if unicodedata.is_normalized("NFC", name) else
                             "NFD" if unicodedata.is_normalized("NFD", name) else "混合")
            else:
                wrong.append("大小寫")
        cur = cur / name
    if not wrong:
        return ""
    disk = f"（磁碟上的檔名是 {'、'.join(dict.fromkeys(forms))} 形式）" if forms else ""
    return (f"{'、'.join(dict.fromkeys(wrong))}不符，正確寫法是 {'/'.join(fixed)}{disk}")


def landing_problem(root: Path, ref: object) -> tuple[bool, str]:
    """回 (只是檔案還沒出現, 原因)；落點成立時原因是空字串。"""
    kind, _, name = str(ref).partition(":")
    if kind not in LANDING_KINDS or not name:
        return False, f"落點寫法不支援：{ref}（只認 test:<檔案>、script:<檔案>）"
    if Path(name).is_absolute():
        return False, f"落點指到專案外：{ref}"
    parts = name.split("/")
    if "" in parts or "." in parts:
        return False, f"落點路徑寫法不對：{ref}（不可以 / 結尾，也不可有空的或 . 的路徑段）"
    try:
        base = root.resolve()
        target = (base / name).resolve()
        if not target.is_relative_to(base):
            return False, f"落點指到專案外：{ref}"
        why = _spelling_error(base, parts)
        if why:
            return False, f"落點{why}：{ref}"
        if not target.is_file():
            # 目錄、或路徑中間是個檔案：永遠長不出這個檔，planned 也不放行
            missing = not target.exists() and not any(p.is_file() for p in target.parents)
            return missing, f"落點不存在：{ref}（專案裡找不到 {name}）"
    except (OSError, ValueError, RuntimeError) as exc:
        return False, f"落點路徑不合法：{str(ref)[:80]!r}（{type(exc).__name__}）"
    return False, ""


def landing_error(root: Path, ref: object) -> str:
    """一個落點在專案裡是否成立；成立回空字串，否則回原因。"""
    return landing_problem(root, ref)[1]


def load_object(root: Path, rel: Path, strict: bool = False) -> dict:
    try:
        doc = load(root, rel, strict)
        if isinstance(doc, dict):
            canonical(doc).encode("utf-8")  # 摘要算不出來的內容在這裡就點名
    except RecursionError:
        raise SystemExit(f"模型檔讀不了：{rel}（巢狀太深）")
    except (OSError, ValueError) as exc:
        raise SystemExit(f"模型檔讀不了：{rel}（{exc}）")
    if not isinstance(doc, dict):
        raise SystemExit(f"模型檔讀不了：{rel}（最外層必須是物件）")
    return doc
