"""CLI 上手指南的场景分组：展示口径，不是能力事实源。

唯一能力事实源是 ``cli_manifest.json``（由 gen_cli_manifest.py 从源码 AST 派生）。
本模块只回答「清单登记的命令在说明书里按什么顺序给人看」，不新增命令、不改写 summary、
不参与任何判定。生成 HTML 与 ``ledger --list`` 共用这一份，避免两处分类漂移。

fail-closed：调用方必须校验清单里的每条命令都恰好落一个分组；
新命令没有分组时由调用方报错，不能静默落到「其他」。
"""
from __future__ import annotations

# 顺序即页面 / --list 的展示顺序；键是分组名，值是有序命令名。
GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("起步接入", (
        "discover_project", "init_project", "upgrade",
        "intent_restate", "intent_confirm",
    )),
    ("生成重建", (
        "governance_build_capability_model", "rebuild_docs", "rebuild_all",
        "architect_from_docs", "gen_cli_manifest", "gen_cli_guide", "gen_test_records",
        "doc_lifecycle", "gen_doc_blocks", "method_assets",
    )),
    ("校验门禁", (
        "governance_verify_ledger", "spec_check", "acceptance", "contract_files",
        "scenario_guard", "ontology_probe", "evidence_strength", "test_modules",
        "scale_budget", "write_gate_shadow", "artifact_envelope", "coverage_map", "system_model",
        "model_core",
    )),
    ("测试产证", (
        "run_tests", "run_tests_parallel", "governance_run_tests", "scale_probe",
    )),
    ("看板可视化", (
        "board_path", "governance_board_path", "board_contract", "build_system_board",
        "provenance_view", "work_panel", "trace_git", "code_index",
    )),
    ("账本推进", (
        "ledger_decide", "ledger_finish", "ledger_append_only", "ledger_runtime", "ledger_feedback", "ledger_lesson", "lifecycle", "goal_loop",
    )),
    ("接入控制", (
        "asset_bundle", "agent_gateway", "ledger_control",
    )),
    ("本体契约", (
        "ontology", "domain_check", "scenario_matrix", "file_layout", "compare_graphs",
    )),
)

# 典型闭环：首次接手一个项目的最短路径。命令必须存在于 manifest，
# 顺序与用途由人写，参数形式逐字来自各命令 --help。
QUICKSTART: tuple[tuple[str, str], ...] = (
    ("discover_project", "只读盘点存量项目，产出 registry 草稿与接入报告；先看再动。"),
    ("init_project", "生成治理骨架；存量项目用 adopt --from-draft 接草稿。"),
    ("governance_build_capability_model", "按真实证据判 L0–L5，写能力模型与账本。"),
    ("rebuild_docs", "从 registry + 账本重建规范文档，默认不覆盖人工文件。"),
    ("governance_verify_ledger", "校验账本不变量；全绿才可信。"),
    ("rebuild_all", "一键重算全链并核对派生漂移；--check 只读。"),
)


def grouped(command_names: list[str]) -> list[tuple[str, list[str]]]:
    """按 GROUPS 顺序返回每个分组下实际存在的命令。

    command_names 来自 manifest，决定「有哪些命令」；GROUPS 只决定「放哪一组」。
    未分组命令不在这里吞掉——调用方用 validate() 先 fail-closed。
    """
    present = set(command_names)
    return [
        (name, [c for c in commands if c in present])
        for name, commands in GROUPS
    ]


def validate(command_names: list[str]) -> list[str]:
    """返回分组错误：重复登记、遗漏命令。空列表表示分组覆盖完整。"""
    errors: list[str] = []
    assigned: dict[str, int] = {}
    for name, commands in GROUPS:
        for c in commands:
            assigned[c] = assigned.get(c, 0) + 1
    for c, n in assigned.items():
        if n > 1:
            errors.append(f"命令 {c!r} 在 {n} 个分组中重复登记")
    names = set(command_names)
    for c in sorted(set(assigned) - names):
        errors.append(f"分组登记了 manifest 不存在的命令 {c!r}")
    for c in sorted(names - set(assigned)):
        errors.append(f"manifest 命令 {c!r} 未分组（请更新 guide_groups.py）")
    for cmd, _ in QUICKSTART:
        if cmd not in names:
            errors.append(f"典型闭环引用了 manifest 不存在的命令 {cmd!r}")
    return errors
