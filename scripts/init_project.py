#!/usr/bin/env python3
"""初始化项目治理骨架：支持新建（greenfield）与存量接入（adopt）两种模式。

用法：
    python3 scripts/init_project.py --target /path/to/new --code MYPROJ --name "我的项目"
    python3 scripts/init_project.py --target /path/to/legacy --mode adopt \
        --from-draft /path/to/legacy/governance/registry.draft.json --code LEGACY

会创建（共 10 个文件，全部落在 <target>/governance/；看板文件名由 board_path 解析）：
    registry.json                 能力注册表（新建为空清单；接入来自草稿）—— 唯一手写清单
    LEGACY_DECISIONS.json         旧决策冻结名单（初始只有 D-001；提交后不得再变）
    DECISION_LEDGER.json          账本骨架（含接入来源 provenance）
    <看板文件名>                   可视化看板（由 board_path 解析，EMBED 由生成器同步）
    build_capability_model.py     生成器副本（来自 templates/）
    binding_advisory.py           证据绑定 advisory 副本（来自 templates/，v2.1.2）
    derived_issues.py             派生 issue 副本（来自 templates/，v2.3.0）
    verify_ledger.py              校验器副本（来自 templates/）
    registry_codec.py             registry schema/2 唯一编码契约副本（来自 templates/）
    run_tests.py                  测试报告生成器副本（来自 scripts/）
    board_path.py                 看板路径解析层副本（来自 templates/）

目标目录不存在会自动创建；目标还不是 git 仓库时自动 git init（--no-git 跳过），
并往 .gitignore 追加 .ledger-write.lock（只追加，不改既有内容）。结尾按顺序列出接下来
要跑的命令（登记能力点、安装技能、立项、收口）。

后七个是工具副本，可用 --no-generator 一并跳过；不在目标项目里手改它们，
升级方法论时从 templates/ / scripts/ 重新同步。
不会覆盖已存在文件（除非 --force）；草稿、源码与既有账本永不自动改写。
目录含义与所有权见 docs/06-升级与安装.md 与 scripts/file_layout.py。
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
import json
import re
import shlex
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from _cmdline import method_cmd
from board_path import filename_for

HERE = Path(__file__).resolve().parent
TEMPLATES = HERE.parent / "templates"
# v2.20.0（A 项）：落盘前用唯一 codec 校验草稿，绝不复制第二套编码规则。
sys.path.insert(0, str(TEMPLATES))
from registry_codec import cap_code as codec_cap_code  # noqa: E402
from discover_project import sanitize_code  # noqa: E402


GITIGNORE_LINES = (".ledger-write.lock", ".ledger-method-repo")


def ensure_git_and_ignore(target: Path, *, git: bool = True) -> list[str]:
    """git init（尚不是仓库时）并把写入锁等运行时文件写进 .gitignore；只追加，不改既有内容。"""
    notes: list[str] = []
    if git and not (target / ".git").exists():
        proc = subprocess.run(["git", "-C", str(target), "init", "-q"],
                              capture_output=True, text=True)
        notes.append("git init" if proc.returncode == 0 else
                     "git init 失败（请手动 git init；账本的路径全集取自 git index）")
    ignore = target / ".gitignore"
    have = ignore.read_text(encoding="utf-8").splitlines() if ignore.is_file() else []
    missing = [ln for ln in GITIGNORE_LINES if ln not in have]
    if missing:
        text = ("\n".join(have) + "\n" if have else "") + "\n".join(missing) + "\n"
        ignore.write_text(text, encoding="utf-8")
        notes.append(".gitignore 追加 " + "、".join(missing))
    return notes


def _source_label(path: Path, target: Path) -> str:
    """只保留相对路径或文件名，绝不把用户绝对路径写进账本。"""
    try:
        return path.relative_to(target).as_posix()
    except ValueError:
        return path.name


def _strip_declarations(registry: dict) -> dict:
    """greenfield 初始化时去掉示例里的 tests/test_records 声明。

    示例声明是为了教写法（精确路径 > 关键词）。但新项目还没有这些文件，
    原样带过去会让生成器每次打印「声明的测试不存在」——那不是教学，是噪声。
    hints 保留，等真实测试落地后再改成显式声明。
    """
    out = json.loads(json.dumps(registry))
    for module in out.get("modules") or []:
        for cap in module.get("caps") or []:
            cap.pop("tests", None)
            cap.pop("test_records", None)
    return out


def load_registry_source(target: Path, gov: Path, mode: str,
                         from_draft: str | None) -> tuple[dict, dict]:
    """返回 (registry, provenance)。adopt 优先草稿，绝不覆盖草稿本身。"""
    template = json.loads((TEMPLATES / "registry.example.json").read_text())
    if not from_draft and mode == "greenfield":
        return _strip_declarations(template), {"source": "template", "discovery": {}}

    if from_draft:
        src = Path(from_draft).expanduser().resolve()
        if not src.is_file():
            raise ValueError(f"registry 草稿不存在：{from_draft}")
    else:
        candidates = [gov / "registry.draft.json", gov / "registry.json"]
        src = next((p for p in candidates if p.is_file()), None)
        if src is None:
            raise ValueError("存量接入需要先运行 discover_project.py，或使用 --from-draft 指定草稿。")

    try:
        raw = json.loads(src.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"无法读取 registry 草稿：{exc}") from exc
    if not isinstance(raw, dict) or not isinstance(raw.get("modules"), list):
        raise ValueError("registry 草稿格式错误：必须包含 modules 数组。")

    base = json.loads((TEMPLATES / "registry.example.json").read_text())
    merged = dict(base)
    merged.update({k: v for k, v in raw.items() if not k.startswith("_")})
    project = dict(base["project"])
    project.update(raw.get("project") or {})
    merged["project"] = project
    return merged, {"source": _source_label(src, target),
                    "discovery": raw.get("_discovery") or {}}


def validate_registry_codes(reg: dict, source: str) -> None:
    """adopt 落盘前 fail-closed：非法码必须带文件、位置与建议改法。

    生成器在很下游才抛裸 ValueError；接入时提前拦住，才能告诉人「改哪个文件、
    改成什么」。校验复用唯一 codec，不在本脚本复制正则。
    """
    sys.path.insert(0, str(TEMPLATES))
    from registry_codec import CODE_RE  # noqa: PLC0415
    segment = re.compile(r"[A-Z][A-Z0-9]*")
    errors: list[str] = []
    modules = reg.get("modules") or []
    for mi, module in enumerate(modules, 1):
        mcode = str(module.get("code", ""))
        if not segment.fullmatch(mcode):
            errors.append(f"modules[{mi}].code={mcode!r} 建议改为 {sanitize_code(mcode, 'CORE')}")
        for ci, cap in enumerate(module.get("caps") or [], 1):
            domain = str(cap.get("domain", ""))
            explicit = str(cap.get("code", "")).strip()
            try:
                codec_cap_code(str((reg.get("project") or {}).get("code", "")),
                               mcode, domain, ci, explicit or None)
            except ValueError as exc:
                suggestion = sanitize_code(explicit or domain, "ITEM")
                full = (f"{reg['project']['code']}.{sanitize_code(mcode, 'CORE')}."
                        f"{suggestion}.{ci:02d}")
                errors.append(
                    f"modules[{mi}].caps[{ci}].domain={domain!r} "
                    f"（{exc}）→ 请把 domain 改为 {suggestion}，"
                    f"或把 code 显式写为 {full}")
    if errors:
        detail = "\n  - ".join(errors)
        raise ValueError(
            f"registry 草稿 {source} 的能力码违反四段式契约：\n  - {detail}\n"
            "契约：^[A-Z][A-Z0-9]*.[A-Z][A-Z0-9]*.[A-Z][A-Z0-9]*.\\d{2}$；"
            "草稿与源码均未被修改。")


def build_ledger(name: str, code: str, mode: str, provenance: dict,
                 intent: str) -> dict:
    """账本骨架：只记录接入事实，不预填任何能力等级。"""
    now = datetime.now()
    disc = provenance.get("discovery") or {}
    rationale = (
        f"以 {mode} 模式建立治理骨架；registry 来源 {provenance.get('source', 'template')}。"
        + (f"只读发现候选模块 {disc.get('candidate_modules', 0)}、能力点 "
           f"{disc.get('candidate_caps', 0)}，置信度 {disc.get('confidence', 'unknown')}。"
           if disc else "")
    )
    return {
        "ledger_version": "1.0",
        "title": f"{name} 决策与能力账本",
        "purpose": "单一事实源：决策、裁决、待办及能力索引的唯一写入点。",
        "last_updated": now.strftime("%Y-%m-%d %H:%M HKT"),
        "owner": "待定",
        "provenance": {
            "mode": mode,
            "source": provenance.get("source", "template"),
            "intent": intent,
            "discovery": disc,
        },
        "workflow": [
            "所有重大决策/裁决/待办只写入本文件 entries，不再新建独立报告。",
            "新增条目分配稳定 id，状态初始 proposed/decided，填齐字段。",
            "旧决策被取代时设 supersedes/supersedes，用取代链表达演进。",
            "能力等级与完成度由 build_capability_model.py 从证据重算，禁止手填。",
        ],
        "fields": {
            "id": "稳定标识，永不复用",
            "status": "proposed | decided | done | superseded | deferred",
            "evidence": "证据/文档路径",
            "confidence": "high | medium | low",
        },
        "entries": [{
            "id": "D-001",
            "date": now.strftime("%Y-%m-%d"),
            "title": f"{code} · 治理初始化 · 建立账本与能力注册表（{mode}）",
            "category": "治理初始化",
            "scope": code,
            "status": "done",
            "supersedes": None,
            "decision": f"以 {mode} 模式建立账本与能力注册表，等级一律由证据派生。",
            "rationale": rationale,
            "evidence": ["governance/registry.json"],
            "confidence": "high",
        }],
        "history": {"spec": {}, "events": []},
        "lessons": {"spec": {}, "candidates": []},
        "module_map": {"modules": [], "pages_path": "artifacts/control_center/pages/"},
        "architecture": {"projects": []},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", required=True, help="目标项目根目录")
    ap.add_argument("--code", required=True, help="项目代码（大写短码，如 MYPROJ）")
    ap.add_argument("--name", help="项目展示名（默认同 code）")
    ap.add_argument("--mode", choices=("greenfield", "adopt"), default="greenfield",
                    help="新建项目 / 存量项目接入")
    ap.add_argument("--from-draft", help="registry 草稿路径（adopt 默认找 governance/registry.draft.json）")
    ap.add_argument("--intent", default="", help="本轮意图，写入账本 provenance 便于追溯")
    ap.add_argument("--force", action="store_true", help="覆盖已存在文件")
    ap.add_argument("--no-generator", action="store_true", help="不复制生成器")
    ap.add_argument("--no-git", action="store_true",
                    help="不 git init（默认：目标还不是 git 仓库就 init，并写 .gitignore）")
    args = ap.parse_args()

    target = Path(args.target).expanduser().resolve()
    if target.exists() and not target.is_dir():
        print(f"目标不是目录：{args.target}", file=sys.stderr)
        return 2
    if not target.is_dir():
        target.mkdir(parents=True)
        print(f"已创建目录: {target}")
    gov = target / "governance"
    gov.mkdir(parents=True, exist_ok=True)
    name = args.name or args.code
    code = args.code.upper()

    try:
        reg, provenance = load_registry_source(target, gov, args.mode, args.from_draft)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    reg["project"]["code"] = code
    reg["project"]["name"] = name
    reg["project"]["root"] = "."

    if args.mode == "adopt":
        try:
            validate_registry_codes(reg, provenance.get("source", "registry 草稿"))
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2

    files: list[tuple[Path, str]] = [
        (gov / "registry.json", json.dumps(reg, ensure_ascii=False, indent=2)),
    ]

    files.append((
        gov / "DECISION_LEDGER.json",
        json.dumps(build_ledger(name, code, args.mode, provenance, args.intent),
                   ensure_ascii=False, indent=2),
    ))

    # 看板模板
    files.append((gov / filename_for(gov), (TEMPLATES / "index.html.template").read_text()))

    # 旧决策冻结名单：D-001（治理初始化）是 init 直接写成 done 的，没有写入事件；
    # 把它列进名单，之后名单外没有来历的新条目一律判红。名单一经提交不得再变。
    files.append((gov / "LEGACY_DECISIONS.json", json.dumps({
        "schema": "legacy-decisions/1", "ids": ["D-001"],
        "note": "旧决策冻结名单：一经提交不得再变；只有名单上的条目免除「目标等级／写入事件」要求。"},
        ensure_ascii=False, indent=2)))

    for path, content in files:
        if path.exists() and not args.force:
            print(f"跳过（已存在）: {path}")
            continue
        path.write_text(content)
        print(f"写入: {path}")

    if not args.no_generator:
        for name in ("build_capability_model.py", "binding_advisory.py",
                     "derived_issues.py", "verify_ledger.py", "registry_codec.py",
                     "board_path.py", "goal_window.py"):
            gen = gov / name
            if gen.exists() and not args.force:
                print(f"跳过（已存在）: {gen}")
            else:
                shutil.copy(TEMPLATES / name, gen)
                print(f"写入: {gen}")
        # 证据分层：测试报告生成器（从模板项目的 scripts/ 复制到新项目的 governance/）
        runner = gov / "run_tests.py"
        if runner.exists() and not args.force:
            print(f"跳过（已存在）: {runner}")
        else:
            shutil.copy(HERE / "run_tests.py", runner)
            print(f"写入: {runner}")

    for note in ensure_git_and_ignore(target, git=not args.no_git):
        print(f"  {note}")

    reg_path = gov / "registry.json"
    method = HERE.parent
    print(f"\n完成（模式 {args.mode}）。接下来按顺序跑（在 {target} 下，命令里的 <…> 是占位符）：")
    print("  0. 指定一个 ≥ 3.10 的解释器（系统默认的 python3 可能更旧，旧版本脚本会以退出码 2 报错）：")
    print(f"     export PYTHON={shlex.quote(sys.executable)}")
    print(f"  1. 编辑 {reg_path}：往 modules 里登记模块与能力点"
          + ("（来自只读草稿，请人工精简）" if args.mode == "adopt" else "（照 _example 的写法）"))
    print("     registry.json 是唯一允许手改的输入文件，生成器会重排它并补写 test_records")
    print(f"  2. 安装技能（只读副本，需人批准；批准人由人给，不在场时先停下请人批准）：")
    print("     " + method_cmd("asset_bundle", "install", "--target", target, "--apply",
                              "--approved-by", "<人>", interpreter="$PYTHON"))
    print("  3. 生成；规划阶段 verify 不会失败：")
    print("     $PYTHON governance/build_capability_model.py --root .")
    print("     $PYTHON governance/verify_ledger.py --root . --strict")
    print(f"  4. 为能力点立项（标题三段式「项目短名 · 类型 · 简述」；--ledger 的相对路径要求 cwd 是项目根）：")
    print("     " + method_cmd("ledger_decide", "--ledger", "governance/DECISION_LEDGER.json",
                              "--code", "<能力码>", "--title", f"{code} · 能力建设 · <简述>",
                              "--rationale", "<依据>", "--target-level", "L3",
                              "--approved-by", "<人>", "--reason", "<理由>", interpreter="$PYTHON"))
    print(f"  5. 写实现与单测（tests/ 及其子目录要有 __init__.py，否则标准 unittest discover 加载不了），"
          "然后一键收口（测试→产证→测试记录→同步→重算→校验→决策结案）：")
    print("     " + method_cmd("ledger_finish", "--root", ".", "--approved-by", "<人>",
                              "--close-decisions", interpreter="$PYTHON"))
    print(f"  6. 浏览器打开 {gov / filename_for(gov)} 查看看板（徽章显示声明/实测）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
