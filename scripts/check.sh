#!/usr/bin/env bash
# 统一质量门禁：本地 / CI / 发布前跑同一份脚本，口径一致。
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=scripts/select_python.sh
. "$ROOT/scripts/select_python.sh"
MODE="${1:-all}"
# 本仓自身就是唯一落地项目：看板、账本、注册表全部取 governance/。
# 看板文件名由唯一解析层给出；改名期间脚本不需要改字面量。
BOARD="$(python3 scripts/board_path.py --target . --resolved)"
BOARD_NAME="$(python3 scripts/board_path.py --target . --filename)"
FAILURES=0
DOC_STRICT=0
FAST=0
# 不变量条数的唯一派生点：与验收契约 acceptance.constants() 共用同一 AST 口径
# （templates/verify_ledger.py::verify() 内 add() 去重 id）。下文所有对外文案
# 必须引用本变量，禁止手抄数字——手抄正是 32/34 漂移的根因。
INVARIANTS="$(python3 - <<'PY'
import sys
sys.path.insert(0, 'scripts')
from acceptance import constants
print(constants()['expect']['invariants'])
PY
)"
if ! [[ "$INVARIANTS" =~ ^[0-9]+$ ]] || [ "$INVARIANTS" -lt 1 ]; then
  printf '[FAIL] 无法从校验器派生不变量条数（得到 %s）\n' "$INVARIANTS"
  exit 1
fi
for arg in "$@"; do
  if [ "$arg" = "--strict" ]; then DOC_STRICT=1; fi
  if [ "$arg" = "--fast" ]; then FAST=1; fi
done
# --strict / --fast 是扫全部 args 的独立旗标；--only-* 是互斥的 MODE 分支。
if [ "$MODE" = "--strict" ]; then MODE=all; fi
if [ "$MODE" = "--fast" ]; then MODE=all; fi

# 门禁耗时（QA 实测值，机器空载）。**唯一来源**：--help 与快检横幅都从这里取，
# 免得两处各写一个数字、某天只改一处（过期的成本数字会让下一个人的估算建立在
# 错误前提上——这比数字本身不准更糟）。
# 实测口径（2026-12-02，连续复测：全量 35s/36s，快检 35s）：
#   历经「双口径两遍 → 单跑一遍」两轮降本后，现在复用 rebuild_all S3 的
#   governance/test_report.json（label=project），
#     测试阶段不再执行用例，只做三件事：实时复算 tests/ 的 path→sha256 与聚合摘要
#     （陈旧即红）、discover 文件集/用例数枚举核对、报告断言（schema/overall/声明数）。
#   前置：须先跑 rebuild_all 产证；测试文件变更后不重算，本阶段判红而非假绿。
#   快检与全量现已同价（跳过的那一段几乎零成本）；「快检非提交依据」是语义纪律，
#   不是速度差——提交前仍必须跑全量。
# 数字随仓库规模变化，成本估算**以实测为准**，别把这里当承诺。
FULL_GATE_COST="约 35s（<1 分钟）"
FAST_GATE_COST="约 35s（<1 分钟）"

# ---------------------------------------------------------------- 阶段表
# 顶层阶段表（唯一事实源）：每行 "显示名|阶段函数|快检是否包含(1/0)|汇总短名"
#
# 纪律：新增 / 删除 / 重排阶段只改这一张表。--fast 由本表过滤得出，
# 绝不另写第二份阶段清单——两份清单必然漂移，而这正是门禁要防的病。
# 「快检是否包含」目前只有 stage_tests 是 0：历史原因是它独占全量时间。现在它
# 只读 rebuild_all S3 报告并实时核对摘要，已不再是时间大头；仍留在全量专属，
# 是为保持「快检=中途反馈、全量=提交依据」的语义边界。
# 其余阶段（模板/工具副本同步、看板 EMBED、文档内链等契约检查）全在快检内——它们不是
# 「可以省的部分」。
STAGE_TABLE=(
  "测试|stage_tests|0|测试"
  "测试架构|stage_test_modules|1|测试架构"
  "证据分层|stage_evidence|1|证据分层"
  "账本校验|stage_verify|1|${INVARIANTS} 条三态不变量"
  "主账本自校验|stage_verify_main|1|主账本自校验"
  "场景矩阵|stage_scenarios|1|场景矩阵"
  "文件布局|stage_layout|1|文件布局"
  "文档生命周期（shadow）|stage_doc_lifecycle|1|文档生命周期（shadow）"
  "升级与接入|stage_upgrade_access|1|升级与接入"
  "资产与版面契约|stage_contracts|1|资产与工作台契约"
  "幂等|stage_idempotence|1|幂等"
  "同步|stage_sync|1|同步"
  "反向回流|stage_feedback|1|反向回流"
  "本体层|stage_ontology|1|本体层"
  "卫生|stage_hygiene|1|卫生（脱敏+文档链接）"
  "规范自查|stage_spec|1|规范自查"
  "验收契约|stage_acceptance|1|验收契约"
  "前置条件|stage_preconditions|1|前置条件"
  "系统模型（shadow）|stage_system_model|1|系统模型（shadow）"
  "全链一致性|stage_rebuild_all|1|全链一致性"
  "CLI 清单一致性|stage_cli_manifest|1|CLI 清单一致性"
  "CLI 上手指南|stage_cli_guide|1|CLI 上手指南"
  "证据强度（shadow）|stage_evidence_strength|1|证据强度（shadow）"
  "活文档门禁|stage_live_docs|1|活文档门禁"
  "账本只追加|stage_append_only|1|账本只追加（对照 git 历史）"
)

# 本次要跑的阶段，由阶段表按 FAST 过滤而来；驱动、计数、汇总共用同一份。
SELECTED=()

select_stages(){
  local row label fn fast sname
  SELECTED=()
  for row in "${STAGE_TABLE[@]}"; do
    IFS='|' read -r label fn fast sname <<<"$row"
    if [ "$FAST" -eq 1 ] && [ "$fast" != "1" ]; then continue; fi
    SELECTED+=("$row")
  done
}

# 快检被跳过的阶段名（由阶段表算，不写死）。
skipped_summary(){
  local row label fn fast sname out=""
  for row in "${STAGE_TABLE[@]}"; do
    IFS='|' read -r label fn fast sname <<<"$row"
    if [ "$FAST" -eq 1 ] && [ "$fast" != "1" ]; then
      if [ -z "$out" ]; then out="$label"; else out="$out / $label"; fi
    fi
  done
  printf '%s' "$out"
}

# 汇总短名列表（供末行「全绿 / 快检通过」文案；单一来源＝阶段表）。
stage_summary(){
  local row label fn fast sname out=""
  for row in "${SELECTED[@]}"; do
    IFS='|' read -r label fn fast sname <<<"$row"
    if [ -z "$out" ]; then out="$sname"; else out="$out / $sname"; fi
  done
  printf '%s' "$out"
}

# 在 <tmp> 下现场生成受控的样本项目（不入库），打印其目录。
build_sample(){
  python3 -c 'import sys;from pathlib import Path;sys.path.insert(0,"tests");from _sample import build_sample;print(build_sample(Path(sys.argv[1])))' "$1"
}

# 把本仓整个复制到 <tmp>/<看板项目名>，供需要写入的阶段使用；绝不在真仓上演练。
# 连 .git 一起复制：证据判定看「已入库」，缺了它副本与真仓口径不一致。
self_copy(){
  local dest
  dest="$1/$(basename "$BOARD" .html)"
  cp -R "$ROOT" "$dest" && printf '%s' "$dest"
}

note(){ printf '\n== %s ==\n' "$1"; }
pass(){ printf '[PASS] %s\n' "$1"; }
fail(){ printf '[FAIL] %s — %s\n' "$1" "$2"; FAILURES=$((FAILURES+1)); }

stage_tests(){
  note '单元测试（复用权威报告 · 实时摘要复算 · 枚举核对 · 环境指纹 · 可复现抽样重跑）'
  local report rc
  report="governance/test_report.json"
  # 「全绿」的新定义（三者缺一即不可采信）：
  #   1) 报告与源码摘要一致（实时复算 path→sha256 与聚合摘要）；
  #   2) 报告 itself 全绿（overall=pass、零 fail/error/load_error）；
  #   3) 环境指纹匹配（python/os 与当前运行时一致、git sha 与 method_version 在册）。
  # 不再重跑全部用例，但按可复现种子抽样重跑，防止「报告永远正确」。
  if [ ! -f "$report" ]; then
    echo "  缺少权威报告 $report：请先跑 python3 scripts/rebuild_all.py --target . --approved-by <批准人>"
    return 1
  fi
  python3 - "$report" <<'PY'
import io, json, os, platform, random, re, sys, unittest
from pathlib import Path

# 本阶段也不写 .pyc，避免抽样重跑把「零写入」判据弄脏。
sys.dont_write_bytecode = True
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'

r = json.load(open(sys.argv[1]))
assert r['schema'] == 'ledger-test-report/1', '报告 schema 错误'
assert r.get('label') == 'project', '报告不是 rebuild_all S3 产出的权威报告（label != project）'
# (2) 报告 itself 全绿：不只是 overall 字面量，结构里的失败计数也得是零。
assert r['overall'] == 'pass', '仓库自身测试未全过'
assert not r.get('load_errors'), f"报告有加载错误：{r.get('load_errors')[:3]}"
assert r['summary']['failed'] == 0 and r['summary']['errors'] == 0, '报告内部有 fail/error'
assert r['summary']['total'] >= 170, '用例数异常'
# (3) 环境指纹：python/os 与当前运行时一致；git sha 只作溯源（提交前生成天然
# 不等于当前 HEAD），但必须是 40 位十六进制。method_version 从 upgrade.py AST 派生。
env = r.get('env') or {}
assert env.get('python') == platform.python_version(), (
    f"报告 python 与当前不一致：{env.get('python')} vs {platform.python_version()}")
assert env.get('os') == platform.platform(), (
    f"报告 OS 与当前不一致：{env.get('os')} vs {platform.platform()}")
assert re.fullmatch(r'[0-9a-f]{40}', str(env.get('git_sha', ''))), '报告缺有效 git sha'
assert isinstance(env.get('dependencies'), list), '报告缺依赖清单'
assert env.get('bytecode_writes_disabled') is True, '报告不是自密封环境产出'
assert r.get('generated_at'), '报告缺 generated_at'
sys.path.insert(0, 'scripts')
from acceptance import constants
assert r.get('method_version') == constants()['version'], (
    f"报告 method_version 漂移：{r.get('method_version')}")
m = json.load(open('tests/MODULES.json'))
declared = sum(len(x['files']) for x in m['modules'])
inputs_list = r['evidence_binding']['inputs']
inputs = {i['path'] for i in inputs_list}
assert len(inputs) == len(inputs_list), '报告输入文件有重复路径'
assert len(inputs) == declared, '测试架构清单与发现口径不一致'

# 实时复算绑定：与 rebuild_all S3 共用同一份摘要实现（唯一算法来源）。
# 主判据用 (path→sha256) 映射相等，比只比聚合摘要更强：同时覆盖内容与文件集合。
sys.path.insert(0, 'scripts')
from rebuild_all import aggregate_digest, compute_binding_map
live_rows = compute_binding_map(Path('.'))  # 已按 parts 元组排序，与报告同源
live = {i['path']: i['sha256'] for i in live_rows}
reported = {i['path']: i['sha256'] for i in inputs_list}
if live != reported:
    added = sorted(set(live) - set(reported))
    removed = sorted(set(reported) - set(live))
    changed = sorted(p for p in set(live) & set(reported) if live[p] != reported[p])
    raise AssertionError(
        f'测试文件与报告绑定不一致：新增={added[:5]} 删除={removed[:5]} 变更={changed[:5]}')
assert r['evidence_binding']['algorithm'] == 'sha256-files-v1', '报告摘要算法漂移'
live_digest = aggregate_digest(live_rows)
assert live_digest == r['evidence_binding']['source_digest'], (
    f'报告摘要陈旧：报告={r["evidence_binding"]["source_digest"]} 实时={live_digest}')


def leaves(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from leaves(item)
        else:
            yield item


suite = unittest.TestLoader().discover('tests')
cases = list(leaves(suite))
root = Path.cwd().resolve()
enumerated = set()
for case in cases:
    mod = sys.modules.get(type(case).__module__)
    filename = getattr(mod, '__file__', None)
    if not filename:
        raise AssertionError(f'枚举到的用例无法定位源文件：{type(case).__module__}')
    enumerated.add(Path(filename).resolve().relative_to(root).as_posix())
# 集合相等（不是子集、不只是数量相等）：unittest discover 要 __init__.py 链与
# test*.py，run_tests.py 走 rglob test_*.py 并合成顶层名；规则不同，今天全等
# 不代表明天全等。任何漂移都必须在这里被抓住，不得放宽成子集判断。
only_discover = sorted(enumerated - inputs)
only_report = sorted(inputs - enumerated)
assert enumerated == inputs, (
    f'枚举与报告文件集合不等：discover-only={only_discover[:5]} report-only={only_report[:5]}')
assert len(cases) == r['summary']['total'], (
    f'枚举用例数 {len(cases)} != 报告用例数 {r["summary"]["total"]}')

# (4) 可复现抽样重跑：报告不可能「永远正确」。按固定种子从报告用例集合里
# 抽 N 条真实执行；种子/条数写进输出，同一版本任何机器抽到同一批。
# 用 (file, class, method) 做键，不依赖 run_tests 的合成模块名。
# 下限 1：抽样是防「报告永远正确」的硬要求，不许用 0 把它关掉。
N = max(1, int(os.environ.get('LEDGER_SAMPLE_TESTS', '50')))
SEED = os.environ.get('LEDGER_SAMPLE_SEED', '20261203')
by_key = {}
for case in cases:
    mod = sys.modules.get(type(case).__module__)
    rel = Path(mod.__file__).resolve().relative_to(root).as_posix()
    by_key[(rel, type(case).__name__, case._testMethodName)] = case
reported_keys = {(c['file'], *c['id'].split('.')[-2:]) for c in r['cases']}
keys = sorted(set(by_key) & reported_keys)
assert len(keys) == len(cases), (
    f'报告用例与枚举用例无法一一对应：{len(keys)} != {len(cases)}')
sample = random.Random(SEED).sample(keys, min(N, len(keys)))
buf = io.StringIO()
res = unittest.TextTestRunner(stream=buf, verbosity=0).run(
    unittest.TestSuite(by_key[k] for k in sample))
if not res.wasSuccessful():
    bad = [f'{t}' for t, _ in list(res.failures) + list(res.errors)]
    raise AssertionError(f'抽样重跑未全过（seed={SEED}）：{bad[:5]}')
print(f"  仓库测试 {r['summary']['passed']}/{r['summary']['total']} passed · "
      f"摘要实时复算 {live_digest} 一致 · 枚举核对 {len(enumerated)} 文件 / {len(cases)} 用例相等 · "
      f"抽样重跑 {len(sample)}/{len(keys)} 全过（seed={SEED}）· "
      f"env python={env['python']} os={env['os']} git={env['git_sha'][:8]}")
PY
  rc=$?
  return $rc
}
stage_test_modules(){
  note '测试架构：模块清单 / MODULE_ID / 发现口径 / 目标项目缺口'
  python3 scripts/test_modules.py --check || return 1
  local tmp
  tmp="$(mktemp -d)"
  python3 scripts/test_modules.py --emit-md "$tmp/TEST_MODULES.md" >/dev/null \
    || { rm -rf "$tmp"; return 1; }
  cmp -s "$tmp/TEST_MODULES.md" verification/generated/TEST_MODULES.md \
    || { rm -rf "$tmp"; return 1; }
  rm -rf "$tmp"
  python3 scripts/test_modules.py --target . --json >/dev/null || return 1
  echo '  开发模块清单 / MODULE_ID / 发现口径 / 映射渲染 / 目标缺口检查均一致'
}
stage_ontology(){
  note '本体层：投影可复算 / 词表分型 / 三类漂移 / 第七轴'
  python3 scripts/ontology.py check --json >/dev/null || return 1
  local tmp proj out
  tmp="$(mktemp -d)"
  proj="$(self_copy "$tmp")" || { rm -rf "$tmp"; return 1; }
  python3 - "$proj/governance/DECISION_LEDGER.json" <<'PY' || { rm -rf "$tmp"; return 1; }
import json, sys
p = sys.argv[1]
d = json.load(open(p))
d['entries'][0]['status'] = 'rogue-status'
d['status'] = 'bare'
first = d['capability_model']['projects'][0]
d['capability_model']['projects'] = [first, json.loads(json.dumps(first))]
open(p, 'w').write(json.dumps(d, ensure_ascii=False))
PY
  # 注入缺陷后 check 必须失败，diff 必须把三类漂移命名成 ontology 观察
  if python3 scripts/ontology.py check --target "$proj" --json >/dev/null 2>&1; then
    echo '  注入非法状态词/基数违例后本体检查仍通过'
    rm -rf "$tmp"; return 1
  fi
  out="$(python3 scripts/ontology.py diff --target "$proj" --json)" \
    || { rm -rf "$tmp"; return 1; }
  python3 - "$out" <<'PY' || { rm -rf "$tmp"; return 1; }
import json, sys
d = json.loads(sys.argv[1])
kinds = [v['kind'] for v in d['violations']]
assert 'undeclared_value' in kinds, kinds
assert 'cardinality_contradiction' in kinds, kinds
assert 'polyseme_violation' in kinds, kinds
assert d['observations'] and all(o['affected_axis'] == 'ontology' for o in d['observations'])
print(f"  三类漂移均被命名：{len(d['observations'])} 条 ontology 观察")
PY
  local rc=$?
  rm -rf "$tmp"
  return $rc
}
stage_evidence(){
  note '证据分层：生成实测报告并确认 verified 判定'
  local tmp report proj
  tmp="$(mktemp -d)"
  report="$tmp/report.json"
  # 现场接入一个干净样本项目产证；本仓自身的用例已由「测试」阶段覆盖。
  proj="$(build_sample "$tmp")" || { rm -rf "$tmp"; return 1; }
  # 样本是另一个项目：不带本仓的并行开关。
  LEDGER_TEST_JOBS=1 python3 scripts/run_tests.py --dir "$proj/tests" \
    --top "$proj" --out "$report" --label gate || { rm -rf "$tmp"; return 1; }
  python3 - "$report" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
assert r['schema'] == 'ledger-test-report/1', '报告 schema 错误'
assert r['overall'] == 'pass', '测试未全过，不得升级 verified'
assert r['summary']['passed'] >= 3, '通过用例数异常'
assert r['evidence_binding']['inputs'], '报告未绑定源码摘要'
print(f"  实测报告 {r['summary']['passed']}/{r['summary']['total']} passed，overall={r['overall']}，"
      f"源码摘要 {r['evidence_binding']['source_digest']}")
PY
  local rc=$?
  rm -rf "$tmp"
  return $rc
}
stage_verify(){
  note "账本不变量（本仓显式看板 + 现场生成的独立样本项目 · ${INVARIANTS} 条 pass / fail / na 三态）"
  python3 templates/verify_ledger.py --root . \
    --registry governance/registry.json \
    --ledger governance/DECISION_LEDGER.json \
    --board "$BOARD" --strict || return 1
  # 本仓账本没有经验候选等状态，项目根与仓库根分离的口径也测不到；另起样本项目补上。
  local tmp proj rc
  tmp="$(mktemp -d)"
  proj="$(build_sample "$tmp")" || { rm -rf "$tmp"; return 1; }
  python3 templates/verify_ledger.py --root "$(dirname "$(dirname "$proj")")" \
    --registry "$proj/governance/registry.json" \
    --ledger "$proj/governance/DECISION_LEDGER.json" \
    --board "$(python3 scripts/board_path.py --target "$proj/governance" --resolved)" --strict
  rc=$?
  rm -rf "$tmp"
  return $rc
}
stage_verify_main(){
  note "主账本自校验（governance/DECISION_LEDGER.json · ${INVARIANTS} 条三态）"
  python3 governance/verify_ledger.py --root . --strict
}
snapshot(){
  python3 - "$1" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
print(len(d['history']['events']),
      d['history']['events'][-1]['fingerprint_after'],
      sorted(c['id'] for c in d['lessons']['candidates']),
      [t['code'] for t in d['capability_model']['next_queue']])
PY
}
stage_idempotence(){
  note '生成器幂等（连续重跑，状态不变则不追加事件）'
  local tmp proj gov before after i
  tmp="$(mktemp -d)"
  proj="$(self_copy "$tmp")" || { rm -rf "$tmp"; return 1; }
  gov="$proj/governance"
  before="$(snapshot "$gov/DECISION_LEDGER.json")"
  # 账本处于稳态，重跑必须带同一份报告才幂等（证据消失则回落是预期语义）
  for i in 1 2; do
    python3 "$gov/build_capability_model.py" --root "$proj" \
      --registry "$gov/registry.json" --ledger "$gov/DECISION_LEDGER.json" \
      --board "$proj/$BOARD" --test-report "$gov/test_report.json" \
      --strict-evidence >/dev/null 2>&1 || { rm -rf "$tmp"; return 1; }
  done
  after="$(snapshot "$gov/DECISION_LEDGER.json")"
  rm -rf "$tmp"
  if [ "$before" != "$after" ]; then
    printf '  before: %s\n  after : %s\n' "$before" "$after"
    return 1
  fi
}
stage_sync(){
  note '模板 / 本仓工具副本同步 + 看板 EMBED 一致'
  cmp -s templates/build_capability_model.py governance/build_capability_model.py || return 1
  cmp -s templates/binding_advisory.py governance/binding_advisory.py || return 1
  cmp -s templates/derived_issues.py governance/derived_issues.py || return 1
  cmp -s templates/verify_ledger.py governance/verify_ledger.py || return 1
  cmp -s templates/registry_codec.py governance/registry_codec.py || return 1
  cmp -s templates/board_path.py governance/board_path.py || return 1
  cmp -s templates/goal_window.py governance/goal_window.py || return 1
  cmp -s templates/vendor/d3.v7.min.js governance/vendor/d3.v7.min.js || return 1
  python3 - "$BOARD" <<'PY' || return 1
import json, re, sys
html = open(sys.argv[1]).read()
embed = json.loads(re.search(r'const EMBED = (\{.*?\});\nlet DATA', html, re.S).group(1))
ledger = json.load(open('governance/DECISION_LEDGER.json'))
assert embed == ledger, '看板 EMBED 与账本不一致'
print('  看板 EMBED 与账本一致；模板脚本与本仓工具副本一致')
PY
  python3 scripts/board_contract.py --target . check --json >/dev/null \
    || { echo '  本仓看板骨架与权威模板漂移'; return 1; }
}
stage_scenarios(){
  note '场景矩阵 + 生命周期预检'
  python3 scripts/scenario_matrix.py --check || return 1
  # 与 stage_layout / stage_test_modules 同口径：派生文件必须可由生成器复算。
  # 不能用 git diff --exit-code（与上次提交比），合法重算会被误判成手改派生文件。
  local tmp
  tmp="$(mktemp -d)"
  python3 scripts/scenario_matrix.py --emit-md "$tmp/SCENARIO_MATRIX.md" >/dev/null \
    || { rm -rf "$tmp"; return 1; }
  cmp -s "$tmp/SCENARIO_MATRIX.md" verification/generated/SCENARIO_MATRIX.md \
    || { rm -rf "$tmp"; return 1; }
  rm -rf "$tmp"
  python3 scripts/scenario_guard.py --target . --strict >/dev/null || return 1
  local tmp proj rc
  tmp="$(mktemp -d)"
  proj="$(self_copy "$tmp")" || { rm -rf "$tmp"; return 1; }
  python3 scripts/lifecycle.py --target "$proj" freeze --reason "门禁自检" >/dev/null \
    || { rm -rf "$tmp"; return 1; }
  python3 scripts/scenario_guard.py --target "$proj" --strict >/dev/null
  rc=$?
  rm -rf "$tmp"
  [ "$rc" -eq 2 ] || return 1
  echo '  场景定义自检、矩阵同步、预检放行与冻结拦截均通过'
}
stage_layout(){
  note '文件布局清单 + 只读 diff'
  python3 scripts/file_layout.py --check || return 1
  local tmp
  tmp="$(mktemp -d)"
  python3 scripts/file_layout.py --emit-md "$tmp/FILE_LAYOUT.md" >/dev/null \
    || { rm -rf "$tmp"; return 1; }
  cmp -s "$tmp/FILE_LAYOUT.md" verification/generated/FILE_LAYOUT.md \
    || { rm -rf "$tmp"; return 1; }
  rm -rf "$tmp"
  python3 scripts/file_layout.py --diff --target . --strict >/dev/null || return 1
  cmp -s scripts/run_tests.py governance/run_tests.py || return 1
  echo '  布局定义、渲染同步、本仓骨架与测试运行器副本均一致'
}
stage_system_model(){
  note '系统模型（shadow）：M0–M3 只讀檢查與缺口診斷，告警不阻斷'
  local out rc diag
  out="$(python3 scripts/system_model.py --json 2>&1)"; rc=$?
  if [ "$rc" -ne 0 ]; then
    printf '  [SYSTEM-MODEL] 工具執行失敗，請檢查 governance/system-model/
'
    return 0
  fi
  printf '%s' "$out" | python3 -c '
import json,sys
d=json.load(sys.stdin)
bl=d.get("build_loop") or {}
print("  [SYSTEM-MODEL] ok=%s errors=%d warnings=%d capabilities=%d build=%s/%s" % (
  d.get("ok"), len(d.get("errors") or []), len(d.get("warnings") or []),
  (d.get("counts") or {}).get("capabilities", 0),
  bl.get("accepted"), bl.get("total")))
for e in (d.get("errors") or [])[:3]: print("    -", e)
' || true
  diag="$(python3 scripts/system_model.py diagnose --json 2>&1)"; rc=$?
  if [ "$rc" -eq 0 ]; then
    printf '%s' "$diag" | python3 -c '
import json,sys
d=json.load(sys.stdin)
g=d.get("gaps") or {}
print("  [M3-DIAG] status=%s orphan=%d dangling=%d terminal=%s pressure=%s" % (
  d.get("status"), len(d.get("orphan_ports") or []), len(d.get("dangling") or []),
  ",".join(g.get("terminal_modules") or []) or "none",
  (d.get("unknowns") or {}).get("pressure_result")))
' || true
  fi
  return 0
}
stage_doc_lifecycle(){
  note '文档生命周期（shadow）：登记 / 义务 / 覆盖 / 过期三态 / 信任 / 派生只读'
  local tmp gate_rc derived_rc gate_extra=""
  if [ "$DOC_STRICT" -eq 1 ]; then gate_extra="--strict"; fi
  tmp="$(mktemp -d)"
  python3 scripts/doc_lifecycle.py gate --target . $gate_extra --json >"$tmp/gate.json"
  gate_rc=$?
  python3 scripts/rebuild_docs.py --target . --check --json >"$tmp/derived.json"
  derived_rc=$?
  python3 - "$tmp/gate.json" "$tmp/derived.json" <<'PY'
import json, sys
gate = json.load(open(sys.argv[1]))
derived = json.load(open(sys.argv[2]))
metrics = gate.get("metrics", {})
labels = {
    "orphan": ("orphan", "doc_no_orphan / docs.registry 登记"),
    "suspect": ("suspect", "source_hash 复算"),
    "stale": ("stale", "_stale_after_expired(value, as_of)"),
    "incomplete": ("incomplete", "_scan 占位符/状态词"),
    "trust": ("信任告警", "doc_trust / doc_coverage / doc_obligation"),
}
for key, (name, judge) in labels.items():
    m = metrics.get(key, {})
    value = "n/a" if m.get("n_a") or m.get("status") == "n/a" else m.get("count", 0)
    print(f"  {name}={value}（{judge}；已判 {m.get('checked', 0)} 篇）")
cov = metrics.get("coverage", {})
print(f"  uncovered={cov.get('count', 0)}（covers.codes/decisions；已判 "
      f"{cov.get('checked', 0)} 篇；覆盖率 {cov.get('ratio', 'n/a')}）")
ob = metrics.get("obligation", {})
print(f"  obligation_missing={ob.get('count', 0)}（owner/role/stale_after；已判 "
      f"{ob.get('checked', 0)} 篇）")
unk = metrics.get("stale_unknown", {})
print(f"  stale_unknown={unk.get('count', 0)}（_stale_after_expired==unknown；已判 "
      f"{unk.get('checked', 0)} 篇；as_of={gate.get('as_of', 'n/a')}）")
d = derived.get("counts", {})
print(f"  派生漂移={d.get('mismatch', 0)}（rebuild_docs --check 全量；已判 "
      f"{d.get('checked', 0)} 篇；not_applicable={d.get('not_applicable', 0)}）")
seen = set()
for item in gate.get("issues", []):
    key = (item.get("path"), item.get("status"))
    if key in seen:
        continue
    seen.add(key)
    print(f"  [文档告警] {item.get('status')} {item.get('path')} — {item.get('reason', '')}")
for item in derived.get("mismatches", []):
    print(f"  [派生{item.get('class', 'mismatch')}] {item.get('path')} — {item.get('reason', '')}")
PY
  local rc=$?
  rm -rf "$tmp"
  if [ "$DOC_STRICT" -eq 1 ] && { [ "$rc" -ne 0 ] || [ "$gate_rc" -ne 0 ] || [ "$derived_rc" -ne 0 ]; }; then
    return 1
  fi
  return 0
}

stage_live_docs(){
  note '活文档门禁（docs/NN-*.md，阻断）：生成区块同代 + git 范围内监看文件改动须改正文或在提交信息带 Doc-Ack'
  python3 scripts/gen_doc_blocks.py --target . --check || return 1
  # 本机连未提交的工作树一起看（提交前自检）；CI 只看已提交范围（CI 环境变量由 Actions 提供）。
  local extra=""
  [ -z "${CI:-}" ] && extra="--worktree"
  python3 scripts/doc_lifecycle.py live --target . $extra --json
}

stage_append_only(){
  note '账本只追加：既有事件不得改写，转 done 必须追加 decision_close（对照 git 起点，同活文档门禁的起点规则）'
  python3 scripts/ledger_append_only.py --root . || return 1
}

stage_cli_guide(){
  # CLI 上手指南：单页 HTML 说明书必须可从 manifest + 各命令 --help 逐字节复算。
  # 与本仓其他派生层一样，权威源变了而产物未重算即判红，禁止手改生成物。
  note 'CLI 上手指南（清单 + --help 派生，逐字节复算）'
  # 行为断言由 tests/tooling/test_cli_guide.py 统一在「测试」阶段跑（避免重复执行）；
  # 本阶段只守「生成物 = 权威源派生」这一条派生层不变量。
  python3 scripts/gen_cli_guide.py --target . --check || return 1
  echo '  [CLI-GUIDE] 生成物与权威源逐字节一致'
}

stage_evidence_strength(){
  # shadow 阶段（与 doc_lifecycle 同款）：只读诊断，只打印 [EVID-STRENGTH]，
  # **不改变退出码**。探针 exit 1 表示「有 L5 能力的证据撑不起等级」——那是要给
  # 人看的诊断结论，不是门禁失败；工具报错（exit 2）同样不阻断，但要显式说出来。
  note '证据强度（shadow）：证据是否撑得起能力（只读诊断，不阻断门禁）'
  local tmp rc
  tmp="$(mktemp -d)"
  python3 scripts/evidence_strength.py --root . >"$tmp/out.txt" 2>"$tmp/err.txt"
  rc=$?
  python3 - "$tmp/out.txt" "$tmp/err.txt" "$rc" <<'PY'
import sys
from pathlib import Path

out = Path(sys.argv[1]).read_text(encoding='utf-8', errors='replace')
err = Path(sys.argv[2]).read_text(encoding='utf-8', errors='replace')
rc = int(sys.argv[3])
if rc not in (0, 1):
    tail = err.strip() or out.strip()
    print(f'  [EVID-STRENGTH] 诊断工具不可用（exit {rc}）：{tail[:200]}')
else:
    lines = out.splitlines()
    summary = [x for x in lines if x.startswith('合计')]
    bad = [x for x in lines if ' fail ' in x and not x.startswith('合计')]
    for x in summary + bad:
        print(f'  [EVID-STRENGTH] {x.strip()}')
    if not summary:
        print('  [EVID-STRENGTH] 诊断未产出合计行（输出格式可能漂移）')
PY
  rm -rf "$tmp"
  return 0
}

stage_cli_manifest(){
  # CLI 清单一致性：构建工具的机械事实，不是账本不变量——所以只在此节判，
  # 不进 verify_ledger 的 N 条三态门。默认 hard fail。
  #   (a) 每个 command 的 script 真实存在；
  #   (b) supports_json=true 的脚本，其 --help 确实列出 --json；
  #   (c) 每个带 main() 的脚本要么在 commands，要么在 excluded 并写明原因；
  #   (d) 清单自身与源码派生逐字节一致（--check 幂等），且 ledger --list --json /
  #       ./ledger --list --json 与本清单逐字节一致（CLI 不另抄一份命令表）；
  #   (e) 静态门：ledger_cli/ 不得 import 领域模块（只允许 subprocess/runpy），
  #       防 CLI 变成第二事实源；
  #   (f) 分发实证：ledger board_path --help 由子脚本回答，governance 命令在列表可见。
  note 'CLI 清单与分发一致性（清单 ↔ 脚本 / dispatcher / --json 实证 / 静态防第二事实源）'
  python3 scripts/gen_cli_manifest.py --check --target . || return 1
  python3 - <<'PY'
import json, subprocess, sys
from pathlib import Path

mf = Path('cli_manifest.json')
manifest_text = mf.read_text(encoding='utf-8')
data = json.loads(manifest_text)
rows = data['commands']
errs = []


def run_cli(*argv, executable=None):
    cmd = ([executable] if executable else [sys.executable, '-m', 'ledger_cli']) + list(argv)
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return None
    except OSError:
        return None
for r in rows:
    p = Path(r['script'])
    if not p.is_file():
        errs.append(f"(a) {r['command']} 的脚本不存在：{r['script']}")
        continue
    if r['supports_json']:
        try:
            help_out = subprocess.run([sys.executable, str(p), '--help'],
                                      capture_output=True, text=True, timeout=20).stdout
        except subprocess.TimeoutExpired:
            errs.append(f"(b) {r['script']} --help 超时")
            continue
        if '--json' not in help_out:
            errs.append(f"(b) {r['script']} 声明 supports_json=true，但 --help 无 --json")
covered = {r['script'] for r in rows}
excluded = {e['script']: e.get('reason', '') for e in data.get('excluded', [])}
for d in ('scripts', 'governance'):
    for p in sorted(Path(d).glob('*.py')):
        try:
            text = p.read_text(encoding='utf-8')
        except OSError:
            continue
        if 'def main' not in text:
            continue
        rel = str(p)
        if rel in covered or rel in excluded:
            continue
        errs.append(f"(c) 带 main() 的 {rel} 既不在 commands 也不在 excluded")
for rel, reason in excluded.items():
    if not reason.strip():
        errs.append(f"(c) excluded 条目 {rel} 未写明原因")

# (d) dispatcher 的 JSON 输出必须与清单逐字节一致；不维护第二份命令表。
cli_json = run_cli('--list', '--json')
if cli_json is None:
    errs.append("(d) ledger --list --json 不可用或超时")
elif cli_json.returncode != 0:
    errs.append(f"(d) ledger --list --json 退出 {cli_json.returncode}：{cli_json.stderr.strip()[:120]}")
elif cli_json.stdout != manifest_text:
    errs.append("(d) ledger --list --json 与 cli_manifest.json 不一致")
wrapper_json = run_cli('--list', '--json', executable='./ledger')
if wrapper_json is None:
    errs.append("(d) ./ledger --list --json 不可用或超时")
elif wrapper_json.returncode != 0:
    errs.append(f"(d) ./ledger --list --json 退出 {wrapper_json.returncode}")
elif wrapper_json.stdout != manifest_text:
    errs.append("(d) ./ledger --list --json 与 cli_manifest.json 不一致")

# (e) 静态门：ledger_cli/ 只准标准库 + subprocess，不得 import 领域模块。
cli_dir = Path('ledger_cli')
if not cli_dir.is_dir():
    errs.append("(e) ledger_cli/ 分发层缺失")
else:
    banned = ('verify_ledger', 'build_capability_model', 'ledger_io', 'doc_lifecycle',
              'evidence_strength', 'acceptance', 'rebuild_all')
    for src in cli_dir.rglob('*.py'):
        for i, line in enumerate(src.read_text(encoding='utf-8').splitlines(), 1):
            s = line.strip()
            if s.startswith(('import ', 'from ')) and any(b in s for b in banned):
                errs.append(f"(e) {src}:{i} 领域模块导入：{s}")

# (f) 分发实证：列表看得到 governance 副本，--help 由子脚本自己回答。
cli_human = run_cli('--list')
if cli_human is None or cli_human.returncode != 0:
    errs.append("(f) ledger --list 不可用")
elif 'governance_verify_ledger' not in cli_human.stdout:
    errs.append("(f) ledger --list 未列出 governance_verify_ledger")
smoke = run_cli('board_path', '--help')
if smoke is None or smoke.returncode != 0:
    errs.append("(f) ledger board_path --help 分发失败")
elif '看板路径解析层' not in smoke.stdout:
    errs.append("(f) ledger board_path --help 未由子脚本回答")
if errs:
    for e in errs[:15]:
        print(f'  [CLI-MANIFEST] {e}')
    if len(errs) > 15:
        print(f'  [CLI-MANIFEST] ...另有 {len(errs) - 15} 条')
    raise SystemExit(1)
print(f"  [CLI-MANIFEST] {len(rows)} 条命令 / "
      f"{sum(1 for r in rows if r['supports_json'])} 条支持 --json / "
      f"脚本存在性与 --help 实证通过 / dispatcher 与清单逐字节一致 / 领域导入 0")
PY
  return $?
}

stage_upgrade_access(){
  note '升级与多 Agent 接入（端到端，临时副本）'
  python3 scripts/upgrade.py check || return 1
  python3 scripts/agent_gateway.py check || return 1
  local tmp proj gov fp code
  tmp="$(mktemp -d)"
  proj="$(self_copy "$tmp")" || { rm -rf "$tmp"; return 1; }
  gov="$proj/governance"
  python3 scripts/upgrade.py --target "$proj" plan --json >/dev/null \
    || { rm -rf "$tmp"; return 1; }
  python3 scripts/upgrade.py --target "$proj" apply --approved-by gate-bot >/dev/null \
    || { rm -rf "$tmp"; return 1; }
  python3 scripts/upgrade.py --target "$proj" verify --json >/dev/null \
    || { rm -rf "$tmp"; return 1; }
  python3 scripts/ontology.py check --target "$proj" --json >/dev/null \
    || { rm -rf "$tmp"; echo '  升级后第七轴 ontology_digest 未绑定'; return 1; }
  python3 scripts/asset_bundle.py verify --target "$proj" --json >/dev/null \
    || { rm -rf "$tmp"; echo '  升级后技能副本不可用'; return 1; }
  python3 scripts/work_panel.py --target "$proj" check --json >/dev/null \
    || { rm -rf "$tmp"; echo '  升级后节点工作台字段不自洽'; return 1; }
  python3 scripts/agent_gateway.py --target "$proj" register \
    --agent gate-agent --role writer --approved-by gate-bot --apply >/dev/null \
    || { rm -rf "$tmp"; return 1; }
  fp="$(python3 -c "import json;print(json.load(open('$gov/DECISION_LEDGER.json'))['capability_model']['history']['current_fingerprint'])")"
  code="$(python3 -c "import json;print(json.load(open('$gov/DECISION_LEDGER.json'))['capability_model']['projects'][0]['modules'][0]['caps'][0]['code'])")"
  python3 scripts/agent_gateway.py --target "$proj" request \
    --agent gate-agent --action claim --code "$code" \
    --expect-fingerprint "$fp" --apply --json >/dev/null \
    || { rm -rf "$tmp"; return 1; }
  # 未注册 Agent 必须被拒绝（退出码 1），能成功反而是失败
  if python3 scripts/agent_gateway.py --target "$proj" request \
      --agent rogue --action claim --code "$code" \
      --expect-fingerprint "$fp" --json >/dev/null 2>&1; then
    rm -rf "$tmp"; return 1
  fi
  python3 "$gov/verify_ledger.py" --root "$proj" \
    --registry "$gov/registry.json" --ledger "$gov/DECISION_LEDGER.json" \
    --board "$proj/$BOARD" --strict >/dev/null \
    || { rm -rf "$tmp"; return 1; }
  rm -rf "$tmp"
  echo "  升级计划/备份/复验、第七轴本体绑定、可用资产、节点工作台、注册批准、写入审计、默认拒绝、${INVARIANTS} 条三态不变量均通过"
}
stage_contracts(){
  note '资产 / 看板骨架 / 规模预算 / 节点工作台契约'
  python3 scripts/method_assets.py --check >/dev/null || return 1
  python3 scripts/asset_bundle.py --check >/dev/null || return 1
  python3 scripts/board_contract.py --target . check --json >/dev/null || return 1
  python3 scripts/scale_budget.py --target . --json --check >/dev/null || return 1
  python3 scripts/work_panel.py --target . check --json >/dev/null || return 1
  python3 scripts/work_panel.py --target . nodes --json >/dev/null || return 1
  python3 scripts/scale_probe.py --mods 3 --caps 5 --files 40 --events 2 >/dev/null || return 1
  echo '  资产清单齐备、本仓骨架与模板一致、工作台自洽、规模预算 ok、基准可复现'
}
stage_feedback(){
  note '反向回流：观察 / triage / 四产物闭环'
  python3 scripts/ledger_feedback.py check --file feedback/observations.jsonl --json >/dev/null \
    || { echo '  观察包闭环校验失败'; return 1; }
  fc="$(python3 scripts/ledger_feedback.py report --file feedback/observations.jsonl --json \
        | python3 -c 'import json,sys;print(json.load(sys.stdin)["feedback_closed"])')" \
    || { echo '  观察包聚合失败'; return 1; }
  [ "$fc" -ge 1 ] || { echo '  本版没有把任何观察收敛成产物'; return 1; }
  a="$(python3 scripts/ledger_feedback.py export --target . --no-probe --json \
       | python3 -c 'import json,sys;print(json.load(sys.stdin)["sha256"])')"
  b="$(python3 scripts/ledger_feedback.py export --target . --no-probe --json \
       | python3 -c 'import json,sys;print(json.load(sys.stdin)["sha256"])')"
  [ "$a" = "$b" ] || { echo '  观察导出不幂等'; return 1; }
  echo "  真实观察包 feedback_closed=${fc}，产物引用存在，导出幂等"
}
stage_acceptance(){
  note '验收契约：L1 正文数字 / L2 派生可复算 / L3 观察包 append-only / L4 前置条件'
  # S2 阶段本项预期红灯：先定义「什么算修好」，S3 改权威源后转绿。
  python3 scripts/acceptance.py --check --full
}
stage_preconditions(){
  note 'v1.7.0 前置条件（独立阶段）：G1 规划一致性 / G2 条件化 SOP / G3 activation 占位'
  # 与第 14 阶段同源断言，单列出来是为了让「范围裁剪」不会被整包绿灯掩盖。
  python3 scripts/acceptance.py --preconditions --check --full
}
stage_rebuild_all(){
  # 全链重算入口自检。入口必须「自我入网」：否则它自己的判据会默默漂移
  # （例如 scripts/run_tests.py 改了摘要算法，入口的跳过判据就失准了，
  #  而没有任何门禁会发现）—— 入口不在阶段表 = 入口不在治理体系内 = 第二事实源。
  note '全链一致性（重算入口自检：派生物是否与事实源同代）'
  # 判定分**三态**（QA 实测复现的阶段级假绿，D-1）：
  #   待办（needs_run）        改了代码还没重算 —— 正常待办，PASS
  #   坏掉（failed/invalid/复评后仍不一致）—— FAIL
  #   无法评估（入口 exit 1 / 前置不满足 / JSON 不可解析 / 入口不存在）—— FAIL
  # 「无法评估」判红而不是跳过：工具坏了属于流程坏了，静默跳过等于门禁自己瞎了。
  local out rc tmp
  tmp="$(mktemp -d)"
  # 退出码必须留住：`|| true` 会把入口的退出码吞掉，于是「入口 exit 1（前置
  # 不满足）」与「exit 2（链有漂移）」根本分不开——这正是 D-1 假绿的成因。
  # stdout 与 stderr 分开捕获：stdout 是 JSON，stderr 是工具报错文本；
  # 混在一起（2>&1）会让带告警的合法输出也解析失败。
  out="$(python3 scripts/rebuild_all.py --target . --check --json 2>"$tmp/stderr.txt")"; rc=$?
  # 注意：JSON 走临时文件而不是管道 —— `cmd | python3 - <<'PY'` 会被 heredoc
  # 抢走 stdin（读到的脚本文本而非 JSON），是本阶段最初的实现 bug。
  printf '%s' "$out" > "$tmp/rebuild_all.json"
  python3 - "$tmp/rebuild_all.json" "$tmp/stderr.txt" "$rc" <<'PY' || { rm -rf "$tmp"; return 1; }
import json, sys

json_path, err_path, proc_rc = sys.argv[1], sys.argv[2], int(sys.argv[3])


def _int(value):
    """宽松取整数：入口给的是 JSON 数字，但坏工具也可能给字符串或 None。"""
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _err_tail(path):
    try:
        return open(path, encoding="utf-8", errors="replace").read().strip()[:400]
    except OSError:
        return ""


def _state_line(todo, failed, invalid, unevaluable):
    """三态计数行：待办 N / 失败 N / 作废 N / 无法评估 N。"""
    return (f"  全链状态：待办 {todo} 阶段 · 失败 {failed} · 作废 {invalid}"
            f" · 无法评估 {unevaluable}")


# ---- 0) 无法评估：入口没产出可解析的 JSON（工具报错 / 入口不存在） ----
try:
    raw = open(json_path, encoding="utf-8").read()
except OSError as exc:
    print(_state_line(0, 0, 0, 1))
    print(f"  重算入口读不到输出（工具报错）：{exc}")
    sys.exit(1)
try:
    data = json.loads(raw)
except Exception as exc:
    print(_state_line(0, 0, 0, 1))
    print(f"  重算入口未产出可解析 JSON（工具报错）：{exc}")
    tail = _err_tail(err_path)
    if tail:
        print("  " + tail.replace("\n", "\n  "))
    elif raw.strip():
        print("  " + raw.strip()[:400].replace("\n", "\n  "))
    sys.exit(1)
if not isinstance(data, dict):
    print(_state_line(0, 0, 0, 1))
    print("  重算入口输出的不是 JSON 对象（工具报错）")
    sys.exit(1)

summary = data.get("summary")
if not isinstance(summary, dict):
    print(_state_line(0, 0, 0, 1))
    print("  重算入口 JSON 缺少 summary（工具报错）")
    sys.exit(1)

stages = [s for s in (data.get("stages") or []) if isinstance(s, dict)]

failed = _int(summary.get("failed"))
invalid = _int(summary.get("invalid"))
needs = _int(summary.get("needs_run"))
# summary.precondition 由入口提供；它还没落地时这里取 0，判定不依赖它
# （下面用「入口 exit 1」这个独立信号兜底，两边可以并行推进）。
precondition = _int(summary.get("precondition"))

# 入口自己的退出码：JSON 的 exit_code 优先（它随 JSON 一起留存，不会因为
# 管道/重定向丢掉），进程退出码兜底。
entry_code = data.get("exit_code")
if isinstance(entry_code, bool) or not isinstance(entry_code, int):
    entry_code = proc_rc

precond_stages = [s for s in stages if s.get("status") == "precondition"]
unevaluable = max(precondition, len(precond_stages), 1 if entry_code == 1 else 0)

# 「复评后仍不一致」：账本自身的不变量破了（条数见 INVARIANTS 派生点）。这不是「待办」——
# 事实源没变、是派生物本身算错了（重算修不好它）。两个独立来源，
# 都来自入口的只读评估：
#   a) 阶段证据里的 guardrails_all_ok（阶段级，最直接）
#   b) failure_state.repo_state.guardrail_failed（收尾级）
guardrail_hit = []
for s in stages:
    checks = ((s.get("evidence") or {}).get("checks") or {})
    if checks.get("guardrails_all_ok") is False:
        guardrail_hit.append(str(s.get("id") or "?"))
repo_state = ((data.get("failure_state") or {}).get("repo_state") or {})
gr_failed = repo_state.get("guardrail_failed")
if isinstance(gr_failed, int) and not isinstance(gr_failed, bool) and gr_failed > 0:
    guardrail_hit.append("failure_state")

problems = []
# 入口退出码语义：0=全链一致 · 1=前置不满足 · 2=有漂移/作废 · 3=工具报错。
# 1 与 3 都是「链没法被评估 / 工具自己坏了」→ 判红；2 是漂移，
# 得再看计数才能分清「待办」和「坏掉」（见下）。
if entry_code == 1:
    problems.append("入口 exit 1：前置不满足或参数错，链无法评估")
elif entry_code == 3:
    problems.append("入口 exit 3：工具报错，链无法评估")
elif entry_code not in (0, 2):
    problems.append(f"入口 exit {entry_code}：未知退出码，链无法评估")
if precondition:
    problems.append(f"前置不满足 {precondition} 个阶段")
if failed:
    problems.append(f"阶段失败 {failed} 个（工具报错）")
if invalid:
    problems.append(f"阶段作废 {invalid} 个（结论不可信）")
if guardrail_hit:
    problems.append(f"账本不变量失败（复评后仍不一致）：{'/'.join(guardrail_hit)}")

if problems:
    print(_state_line(needs, failed, invalid, unevaluable))
    for p in problems:
        print(f"    - {p}")
    for s in stages:
        if s.get("status") in ("failed", "invalid", "precondition"):
            print(f"    [{s.get('status')}] {s.get('id')} {s.get('name')} · {s.get('reason')}")
    sys.exit(1)

# 待办不是坏掉：needs_run > 0 只说明「改了代码还没重算」，判绿。
print(_state_line(needs, failed, invalid, unevaluable))
if needs:
    print("  （待办＝改了代码还没重算，不是链坏了；重算后判据成立即转绿）")
sys.exit(0)
PY
  rm -rf "$tmp"
}
stage_hygiene(){
  note '脱敏 + 文档内链'
  if grep -rliE 'RacOS|APEX|Tushare|tdx-connector|ClickHouse|Minervini|Keychain' \
      --include='*.py' --include='*.json' --include='*.html' --include='*.md' \
      --exclude='check.sh' --exclude='RELEASE_CHECKLIST.md' . >/dev/null 2>&1; then
    echo '  发现来源项目内部名词残留'
    return 1
  fi
  python3 - <<'PY'
import os, re
bad = []
for root, dirs, files in os.walk('.'):
    # 跳过安装副本与升级备份：这些是只读派生/历史产物，其相对链接按
    # 目标项目语境解析，不能拿权威源的内链口径要求它们（v2.7.0 方法仓
    # 自举装了 .workbuddy 后暴露）。
    if any(x in root for x in ('.git', '.workbuddy', '.ledger-upgrade')):
        continue
    for f in files:
        if not f.endswith('.md'):
            continue
        p = os.path.join(root, f)
        for link in re.findall(r'\]\(([^)]+)\)', open(p).read()):
            if link.startswith(('http://', 'https://', '#')):
                continue
            target = os.path.normpath(os.path.join(root, link.split('#')[0]))
            if not os.path.exists(target):
                bad.append(f'{p} -> {link}')
if bad:
    raise SystemExit('  失效文档链接: ' + '; '.join(bad[:5]))
print('  脱敏无残留；文档内链全部有效')
PY
}

stage_spec(){
  note '规范自查：版本锚 / schema 本体 / 发版标签 / 可执行主张（spec-check/1）'
  python3 scripts/spec_check.py --target . --json >/dev/null || return 1
  echo '  版本锚、schema 引用、发版标签与可执行主张一致'
}

run(){ name="$1"; shift; if "$@"; then pass "$name"; else fail "$name" '见上方输出'; fi; }

# 按阶段表驱动执行：FAST=1 时只跑表内 fast=1 的阶段，绝不另写第二份清单。
run_stage_table(){
  local row label fn fast sname
  for row in "${SELECTED[@]}"; do
    IFS='|' read -r label fn fast sname <<<"$row"
    run "$label" "$fn"
  done
}

select_stages

if [ "$MODE" = "--only-idempotence" ]; then
  if [ "$FAST" -eq 1 ]; then
    echo '「--fast」只作用于全量阶段表；--only-* 是单阶段模式，已忽略快检旗标。'
  fi
  run '幂等' stage_idempotence
elif [ "$MODE" = "--only-doc-lifecycle" ]; then
  if [ "$FAST" -eq 1 ]; then
    echo '「--fast」只作用于全量阶段表；--only-* 是单阶段模式，已忽略快检旗标。'
  fi
  run '文档生命周期（shadow）' stage_doc_lifecycle
elif [ "$MODE" = "--help" ]; then
  echo "用法: bash scripts/check.sh [all|--strict|--fast|--only-idempotence|--only-doc-lifecycle|--help]"
  echo "  --fast  中途快检：阶段表里跳过「测试」（S3 报告核对那一关），其余阶段全跑，${FAST_GATE_COST}"
  echo "          【中途快检，非提交依據】提交前必须再跑一次全量 bash scripts/check.sh"
  echo "  --strict  把文档生命周期 shadow 告警升为阻断（须人工批准后使用）"
  echo "  「证据强度（shadow）」为只读诊断：只打印 [EVID-STRENGTH]，不改变退出码。"
  echo ""
  echo "耗时（实测值，随仓库规模变化，成本估算以实测为准）："
  echo "  快检 --fast   $FAST_GATE_COST"
  echo "  全量          ${FULL_GATE_COST}（测试阶段复用 rebuild_all S3 报告，不重跑用例；"
  echo "                实时复算摘要 + 枚举核对，报告陈旧会判红；先跑 rebuild_all 产证）"
  echo "  快检与全量现已同价；「快检非提交依据」是语义纪律，提交前仍必须跑全量。"
  # --help 只输出帮助，不落到下面的汇总打印：那行「质量门禁全绿」只有真的
  # 跑过阶段表才有意义，凭空打印会把帮助输出读成「门禁已通过」。
  exit 0
else
  if [ "$FAST" -eq 1 ]; then
    printf '\n== 快检模式（--fast）==\n'
    printf '【中途快检，非提交依據】本次只跑 %d/%d 个阶段（跳过：%s）。\n' \
      "${#SELECTED[@]}" "${#STAGE_TABLE[@]}" "$(skipped_summary)"
    printf '快检结果不可作为提交依据：提交前必须跑一次全量 `bash scripts/check.sh`（%s），全量门禁是唯一的提交依据。\n' "$FULL_GATE_COST"
    printf '模板/工具副本同步、看板 EMBED、文档内链等契约检查仍在快检内——它们不是「可以省的部分」。\n'
  fi
  run_stage_table
fi

printf '\n'
if [ "$FAILURES" -gt 0 ]; then
  printf '质量门禁失败：%d 个阶段未通过\n' "$FAILURES"
  exit 1
fi
if [ "$FAST" -eq 1 ]; then
  printf '质量门禁快检通过：%s\n' "$(stage_summary)"
  printf '【中途快检，非提交依據】快检通过不等于可以提交；提交前必须跑一次全量 `bash scripts/check.sh`。\n'
  exit 0
fi
printf '质量门禁全绿：%s\n' "$(stage_summary)"
