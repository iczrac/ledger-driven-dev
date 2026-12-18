"""现场生成一个「被治理的外部小项目」供测试使用。

本仓自身是唯一落地项目；但有些行为需要一个**受控**的被治理对象——固定的等级分布、
停滞能力点、决策取代链、confirmed 经验、派生 issue——本仓账本不具备这些状态，
且在产证期间处于重算过渡态。这里在临时目录用 ``init_project.py`` 从零接入、
写入最小源码、按真实生成器推进几轮历史得到它；不提交任何样例目录。

同一进程只生成一次，测试各自 ``copytree`` 使用。
"""
from __future__ import annotations

import atexit
import json
import shutil
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "sample-project"
# 生成器只认 projects/<x> 这类 monorepo 子树，样本按此布局放置。
REL = f"projects/{NAME}"

_CAPS = (
    ("DATA", "数据准备", "src/contracts/", [
        ("数据就绪契约", "READY", ["src/contracts/data_ready.py"], ["data_ready", "ready"])]),
    ("CORE", "核心领域", "src/domain/", [
        ("订单领域模型", "ORDER", ["src/domain/order.py", "src/contracts/order_schema.py"], ["order"]),
        ("定价服务", "PRICE", ["src/domain/pricing.py"], ["pricing", "price"])]),
    ("API", "接口层", "src/api/", [
        ("订单查询接口", "QUERY", ["src/api/order_api.py"], ["order_api", "query"])]),
)

_FILES = {
    "docs/README.md": "# 样本项目文档\n\nplans/ 放规划，test_records/ 放运行验证记录。\n",
    "docs/plans/DATA_PIPELINE_PLAN.md": "# 数据管道规划\n\n阶段 1：定义数据就绪契约（L1）\n",
    "docs/plans/PRICING_ROADMAP.md": "# 定价服务路线图\n\n- [ ] 定价规则契约化\n",
    "docs/test_records/DATA_READY_TEST_RECORD.md": "# 数据就绪测试记录\n\n- 结果：1 passed\n",
    "docs/test_records/ORDER_TEST_RECORD.md": "# 订单模块测试记录\n\n- 结果：2 passed\n",
    "src/api/order_api.py": (
        "from dataclasses import asdict\n\nfrom src.domain.order import Order\n\n\n"
        "def get_order(order_id: str) -> dict:\n"
        "    return asdict(Order(order_id=order_id, amount=0.0))\n"),
    "src/contracts/data_ready.py": (
        "class DataReadyContract:\n"
        '    required_fields = ("order_id", "created_at", "status")\n'),
    "src/contracts/order_schema.py": 'ORDER_STATUSES = ("created", "paid", "shipped", "closed")\n',
    "src/domain/order.py": (
        "from dataclasses import dataclass\nfrom typing import Optional\n\n\n"
        "@dataclass\nclass Order:\n    order_id: str\n    amount: float\n"
        '    status: str = "created"\n    coupon: Optional[str] = None\n\n'
        "    def is_payable(self) -> bool:\n"
        '        return self.status == "created" and self.amount > 0\n'),
    "src/domain/pricing.py": (
        "def final_price(base: float, discount: float = 0.0) -> float:\n"
        "    return round(max(base * (1 - discount), 0), 2)\n"),
    "tests/unit/test_data_ready.py": (
        "import unittest\n\nfrom src.contracts.data_ready import DataReadyContract\n\n\n"
        "class DataReadyTest(unittest.TestCase):\n"
        "    def test_required_fields(self):\n"
        '        self.assertIn("order_id", DataReadyContract.required_fields)\n'),
    "tests/unit/test_order.py": (
        "import unittest\n\nfrom src.domain.order import Order\n\n\n"
        "class OrderTest(unittest.TestCase):\n    def test_payable(self):\n"
        '        self.assertTrue(Order("o1", 10.0).is_payable())\n'
        '        self.assertFalse(Order("o2", 0.0).is_payable())\n'),
}

# 第二轮才落地的定价证据——由此得到一条真实的 L2 → L5 跃迁。
_PRICING_EVIDENCE = {
    "tests/unit/test_pricing.py": (
        "import unittest\n\nfrom src.domain.pricing import final_price\n\n\n"
        "class PricingTest(unittest.TestCase):\n    def test_discount(self):\n"
        "        self.assertEqual(final_price(100.0, 0.2), 80.0)\n"
        "        self.assertEqual(final_price(10.0, 2.0), 0.0)\n"),
    "docs/test_records/PRICE_TEST_RECORD.md": "# 定价服务测试记录\n\n- 结果：2 passed\n",
}

# 蓝图输入：领域模型 / 接口契约 / 状态机 / 时序。
_BLUEPRINT_INPUTS = {
    "domain/DOMAIN_MODEL.json": {
        "schema": "domain-model/1",
        "entities": [
            {"id": "Order", "realized_by": ["ORDER"], "attributes": [
                {"name": "order_id", "type": "string", "required": True},
                {"name": "amount", "type": "number", "required": True},
                {"name": "status", "type": "string", "required": True}]},
            {"id": "PriceQuote", "realized_by": ["PRICE"], "attributes": [
                {"name": "base", "type": "number", "required": True},
                {"name": "final", "type": "number", "required": True}]},
        ],
        "relations": [{"id": "quote_for_order", "from": "PriceQuote", "to": "Order",
                       "cardinality": "many_to_one"}],
        "constraints": [{"id": "amount_positive", "entity": "Order", "expr": "amount > 0"}],
        "rules": [{"id": "payable_when_created", "entity": "Order",
                   "statement": "status = created 且 amount > 0 时订单可支付"}],
        "events": [{"id": e, "entity": "Order"}
                   for e in ("order_paid", "order_shipped", "order_closed")],
    },
    "contracts/order_query.json": {
        "schema": "interface-contract/1", "id": "order_query", "entity": "Order",
        "operation": "get_order",
        "input": [{"name": "order_id", "type": "string", "required": True}],
        "output": [{"name": "order", "type": "Order"}],
        "errors": [{"id": "not_found", "when": "订单不存在"}],
    },
    "behavior/state_machines/order.json": {
        "schema": "state-machine/1", "id": "order_lifecycle", "entity": "Order",
        "initial": "created", "states": ["created", "paid", "shipped", "closed"],
        "transitions": [
            {"id": "pay", "from": "created", "to": "paid", "event": "order_paid"},
            {"id": "ship", "from": "paid", "to": "shipped", "event": "order_shipped"},
            {"id": "close", "from": "shipped", "to": "closed", "event": "order_closed"}],
    },
    "behavior/sequences/pay_order.json": {
        "schema": "sequence/1", "id": "pay_order", "entity": "Order",
        "steps": [{"order": 1, "actor": "Order", "action": "order_paid"}],
    },
}


def _write(project: Path, rel: str, text: str) -> None:
    path = project / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _dump(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


def _run(*args: object, cwd: Path | None = None) -> None:
    result = subprocess.run([sys.executable, "-B", *map(str, args)], cwd=cwd,
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"样本项目生成失败 {args[0]}：{result.stdout[-600:]}{result.stderr[-600:]}")


def _registry() -> dict:
    return {
        "project": {
            "code": "DEMO", "name": "样本项目", "root": REL, "governance_gate": True,
            "contracts_dir": "src/contracts", "unit_test_dir": "tests/unit",
            "test_record_dir": "docs/test_records", "docs_dir": "docs",
            "governance_dir": "governance",
        },
        "modules": [
            {"code": code, "name": name, "src": [src], "caps": [
                {"name": cap, "domain": domain, "impl": impl, "hints": hints}
                for cap, domain, impl, hints in caps]}
            for code, name, src, caps in _CAPS
        ],
    }


def _authored() -> dict:
    """人写部分：决策取代链、工作项、confirmed 经验、模块映射。"""
    def decision(did, title, status, evidence, **extra):
        return {"id": did, "date": "2026-11-17", "title": title, "category": "能力建设",
                "scope": "DEMO", "status": status, "supersedes": None,
                "decision": title, "rationale": "样本项目裁决。",
                "evidence": [f"{REL}/{e}" for e in evidence], "confidence": "high", **extra}

    def item(wid, kind, scope, severity, owner, refs, title):
        return {"id": wid, "kind": kind, "scope": scope, "status": "open",
                "severity": severity, "title": title, "detail": title, "owner": owner,
                "refs": [{"kind": k, "value": v} for k, v in refs]}

    return {
        "entries": [
            decision("D-001", "订单领域纳入 L5 生产闭环", "done",
                     ["docs/test_records/ORDER_TEST_RECORD.md"]),
            decision("D-002", "定价服务暂不补单测", "superseded",
                     ["docs/plans/PRICING_ROADMAP.md"], superseded_by="D-003"),
            dict(decision("D-003", "补齐定价服务证据并晋升 L5", "done",
                          ["docs/test_records/PRICE_TEST_RECORD.md"], superseded_by=None),
                 supersedes="D-002"),
        ],
        "work_items": [
            item("W-TODO-001", "todo", "DEMO.CORE.ORDER.01", "high", "loop-executor",
                 [("decision", "D-001"), ("capability", "DEMO.CORE.ORDER.01"),
                  ("path", f"{REL}/tests/unit/test_order.py")], "补充订单金额边界单测"),
            item("W-TODO-002", "todo", "DEMO.CORE", "med", "loop-executor",
                 [("decision", "D-002")], "补齐模块级契约与测试记录"),
            item("W-ISSUE-001", "issue", "DEMO.API.QUERY.01", "high", "evidence-auditor",
                 [("capability", "DEMO.API.QUERY.01")], "查询接口缺少超时与降级保护"),
            item("W-ISSUE-002", "issue", "PROJECT", "low", "platform-steward",
                 [("decision", "D-003")], "离线看板时间线过长时首屏偏慢"),
        ],
        "module_map": {"pages_path": "artifacts/control_center/pages/", "modules": [
            {"id": "M-DATA", "name": "数据准备", "source": [f"{REL}/src/contracts/"],
             "docs": [f"{REL}/docs/plans/DATA_PIPELINE_PLAN.md"],
             "cc_section": ["DATA"], "page": "data", "sections": ["DATA"], "decisions": []},
            {"id": "M-CORE", "name": "核心领域", "source": [f"{REL}/src/domain/"],
             "docs": [f"{REL}/docs/README.md"], "cc_section": ["CORE"], "page": "",
             "sections": ["CORE"], "decisions": ["D-001", "D-002"]},
        ]},
        "architecture": {"projects": [{
            "id": "DEMO", "name": "样本项目", "path": REL, "py_files": 5,
            "role": "测试现场生成的被治理样本项目。",
            "modules": [
                {"id": f"M-{code}", "name": name, "src": [src], "sections": [code],
                 "page": "data" if code == "DATA" else "",
                 "decisions": ["D-001", "D-002"] if code == "CORE" else []}
                for code, name, src, _ in _CAPS],
            "data_flow": [
                {"n": 1, "label": "数据就绪", "key": "contract", "src": "src/contracts/"},
                {"n": 2, "label": "领域处理", "key": "domain", "src": "src/domain/"},
                {"n": 3, "label": "接口暴露", "key": "api", "src": "src/api/"}],
        }]},
    }


_LESSON = {
    "id": "L-001", "status": "confirmed", "created_ts": "2026-11-17 21:40 HKT",
    "title": "测试记录文件名必须命中 registry hints 才会被判定为 L4",
    "insight": "生成器按 hints 关键字匹配 docs/test_records/ 下的文件名。",
    "action": "新增测试记录时以 <hint>_test_record.md 命名。",
    "scope": {"projects": ["DEMO"], "capabilities": [], "domains": [], "levels": []},
    "source_events": [1], "evidence": [f"{REL}/governance/registry.json"], "confidence": "high",
}


def _write_runtime_evidence(base: Path, project: Path) -> None:
    """样本项目开着 governance_gate；L5 还要独立运行证据，这里给每个有实现的能力造一份合法记录。

    记录绑定当前实现版本；样本里的实现文件在各轮生成之间不变，所以记录一直同代。
    """
    sys.path.insert(0, str(ROOT / "templates"))
    from build_capability_model import impl_source_digest  # noqa: PLC0415
    from registry_codec import RUNTIME_SCHEMA, cap_code  # noqa: PLC0415
    reg = _registry()
    cfg = reg["project"]
    for module in reg["modules"]:
        for idx, cap in enumerate(module["caps"], 1):
            code = cap_code(cfg["code"], module["code"], cap["domain"], idx, cap.get("code"))
            if code == "DEMO.API.QUERY.01":
                continue  # 接口能力只到 L2，不需要运行证据（也守住治理文件数预算）
            digest = impl_source_digest(base, project, cap.get("impl", []), None)
            _write(project, f"governance/runtime/{code}.json", _dump({
                "schema": RUNTIME_SCHEMA, "code": code,
                "runs": [{
                    "command": f"python3 -c 'import src'", "started_at": "2026-12-01T10:00:00+08:00",
                    "finished_at": "2026-12-01T10:00:01+08:00", "exit_code": 0, "result": "pass",
                    "env": {"python": "3.11.0", "platform": "sample", "machine": "sample"},
                    "source_digest": digest, "output_summary": "",
                    "output_sha256": "0" * 64, "artifact": None, "recorded_by": "sample"}]}))


def build_sample(base: Path) -> Path:
    """在 ``base`` 下生成样本项目，返回项目目录。"""
    base = base.resolve()
    project = base / REL
    project.mkdir(parents=True)
    _run(ROOT / "scripts" / "init_project.py", "--target", project,
         "--code", "DEMO", "--name", "样本项目", "--no-git")
    gov = project / "governance"
    # 看板按项目目录名解析。
    for rel, text in _FILES.items():
        _write(project, rel, text)
    for rel, data in _BLUEPRINT_INPUTS.items():
        _write(project, rel, _dump(data))
    _write(project, "governance/registry.json", _dump(_registry()))

    _write_runtime_evidence(base, project)

    ledger_path = gov / "DECISION_LEDGER.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    ledger.pop("provenance", None)
    ledger.update(_authored())
    ledger_path.write_text(_dump(ledger), encoding="utf-8")
    # 样本里手写的决策都是「旧决策」：登记进冻结名单（init 只冻结了 D-001）。
    _write(project, "governance/LEGACY_DECISIONS.json", _dump({
        "schema": "legacy-decisions/1",
        "ids": sorted(e["id"] for e in ledger["entries"])}))

    sys.path.insert(0, str(ROOT / "templates"))
    from board_path import resolve  # noqa: PLC0415
    board = resolve(gov)

    def generate(*extra: object) -> None:
        _run(gov / "build_capability_model.py", "--root", base,
             "--registry", gov / "registry.json", "--ledger", ledger_path,
             "--board", board, "--allow-regress", *extra)

    generate()
    for rel, text in _PRICING_EVIDENCE.items():
        _write(project, rel, text)
    generate()
    # 两轮只增加模块文档：有新事件、无等级跃迁，让接口能力形成停滞候选。
    for n in (2, 3):
        _write(project, f"docs/plans/DATA_PIPELINE_STAGE_{n}.md", f"# data_ready 阶段 {n}\n")
        generate()

    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    from registry_codec import migrate_lesson_items  # noqa: PLC0415
    ledger["lessons"]["items"] = [dict(_LESSON)]
    migrate_lesson_items(ledger, "张三")
    ledger_path.write_text(_dump(ledger), encoding="utf-8")

    report = gov / "test_report.json"
    # 在项目内用相对路径产证：报告与账本不得残留机器绝对路径。
    _run(gov / "run_tests.py", "--dir", "tests", "--top", ".",
         "--out", "governance/test_report.json", "--label", "sample", cwd=project)
    generate("--test-report", report, "--strict-evidence")
    _run(ROOT / "scripts" / "work_panel.py", "--target", project,
         "sync-tests", "--approved-by", "sample", "--apply")
    for _ in range(2):
        generate("--test-report", report, "--strict-evidence")

    sys.path.insert(0, str(ROOT))
    from blueprint.rows import write_rows  # noqa: PLC0415
    from blueprint.views import write_views  # noqa: PLC0415
    write_rows(project, project / "blueprints" / "rows")
    write_views(project, gov / "registry.json", project / "blueprints" / "views")
    return project


@lru_cache(maxsize=None)
def sample_project() -> Path:
    """返回缓存的样本项目目录（只读使用；要改请先 copytree）。"""
    base = Path(tempfile.mkdtemp(prefix="ledger-sample-"))
    atexit.register(shutil.rmtree, base, True)
    return build_sample(base)
