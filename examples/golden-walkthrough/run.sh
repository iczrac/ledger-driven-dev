#!/usr/bin/env bash
# 黄金范例：一条人话意图走完整条治理链，对本仓自身执行，全程只读、不写任何文件。
#
# 链路：复述门 → 控制入口计划 → 来源投影 → 完成定义
#   "实现 METHOD.GOV.GATE.22 的测试代码" 这句人话，
#   机器不会猜着往下走，而是先复述、再按固定规则给出下一步技能与写入入口，
#   最后把 issue/decision 的 [AI推断]/[人确认] 来源与任务完成定义摊开给人看。
#
# 用法：bash examples/golden-walkthrough/run.sh
# 前提：在 ledger-driven-dev 方法仓根目录执行。
# 纪律：所有命令都是只读（--json），无 --apply、无写盘。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
. "$ROOT/scripts/select_python.sh"

# 真实存在的意图样本：结构化复述声明（能力码锚定到本仓账本）。
INTENT_FILE="examples/golden-walkthrough/intent.json"
INTENT="实现 METHOD.GOV.GATE.22 的测试代码"
TARGET="."
STEP=0
step() { STEP=$((STEP+1)); echo; echo "═══ 步骤 $STEP · $1 ═══"; }

step "复述门：把人话变成结构化声明并用真实 registry/账本锚定"
python3 scripts/intent_restate.py --target "$TARGET" --intent-file "$INTENT_FILE" \
  --json | python3 -c 'import sys,json; d=json.load(sys.stdin); print("verdict =", d["verdict"]); print("checks =", len(d["checks"])); [print("  -", c["id"], c["status"]) for c in d["checks"]]'

step "控制入口：固定规则给出下一步技能与唯一写入入口"
python3 scripts/ledger_control.py plan --target "$TARGET" --intent "$INTENT" \
  --json | python3 -c 'import sys,json; d=json.load(sys.stdin); print("intent_status =", d["intent_status"]); print("next_skills =", d["next_skills"]); print("write_entry =", d["write_entry"], "| readonly =", d["readonly"])'

step "来源投影：issue/decision 按 [AI推断]/[人确认] 分组展示"
python3 scripts/provenance_view.py --target "$TARGET" --kind issue --json | \
  python3 -c 'import sys,json; d=json.load(sys.stdin); print("summary =", d["summary"]); [print("  -", i["id"], "|", i["ai_inferred"]["label"].split("]")[0]+"]", len(i["ai_inferred"]["fields"]), "字段 /", i["human_confirmed"]["label"].split("]")[0]+"]", len(i["human_confirmed"]["fields"]), "字段") for i in d["issues"][:3]]'

step "完成定义：从任务卡既有字段派生 definition_of_done（不写回账本）"
python3 scripts/provenance_view.py --target "$TARGET" --kind task --json | \
  python3 -c 'import sys,json; d=json.load(sys.stdin); print("summary =", d["summary"]); [print("任务 =", t["code"], "→", t["target_level"], "| 完成判据 =", t["criteria"], "| 来源 =", t["provenance"]) for t in d["tasks"][:1]]'

echo
echo "═══ 黄金范例完成 ═══"
echo "全链路只读：4 步无 --apply、无写盘；同输入可复算。"
echo "这证明：全 AI 驱动 = 机器自治编排 + 人只在批准点拍板，不是拆掉所有门。"
