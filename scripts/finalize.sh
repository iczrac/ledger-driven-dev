#!/usr/bin/env bash
# scripts/finalize.sh — 权威源改动后的原子收尾入口（提案 C，2026-12-08）
#
# 目的：把「提交前派生归零与暂存」收成单一原子入口，消除
#       「提交 → 发现派生漂移 → 补提交」的返工。
#
# 固定顺序（两条 --check 在 git add 之前；CLI 派生链由 v2.39.0 补齐）：
#  13b. system_model.py --json check（系統模型同代門禁；execution_overlays 不同代即中止）
#   1. rebuild_all 全链产证（含 S2 upgrade apply、S3 产证重跑）
#   1b. 版本锚守卫：报告 method_version 落后于权威版本时强制 S3 产证（升版场景）
#   2. rebuild_docs.py --with-blueprint --force（派生文档 + 图纸）
#   3. build_system_board.py build --apply（系统看板投影）
#   4. gen_cli_manifest.py --target .（CLI 清单重算）
#   5. gen_cli_guide.py --target .（CLI 指南重算）
#   6. rebuild_docs.py --check（派生链 A 归零）
#   7. rebuild_all.py --check（派生链 B 归零）
#   8. gen_cli_manifest.py --check（CLI 清单归零）
#   9. gen_cli_guide.py --check（CLI 指南归零）
#  10. git add -A（仅当 1-9 全绿）
#
# 为什么清单/指南要排在 rebuild_all 之后：S2 的 upgrade apply 会改写治理副本，
# 而清单从 scripts/*.py + governance/*.py 的 AST 与 upgrade.py 的 METHOD_VERSION
# 派生；指南又从清单与各命令 --help 派生。先产证再重算，归零才追得上权威源。
# rebuild_docs --check 不覆盖 CLI_GUIDE.html，故清单/指南必须各自显式归零。
#
# 为什么需要 1b 版本锚守卫：S3 的「跳过」判据只看 tests/** 摘要，不看版本。
# 升版只改 METHOD_VERSION、不改 tests 时，S3 会被判「跳过」，报告里的
# method_version 停在旧版，check.sh 的 stage_tests 随即判红（v2.38.0 踩过）。
# 守卫幂等：报告已同代则零操作；落后才强制 S3 重跑，不碰其他权威源。
#
# 为什么需要 13b 系統模型同代門禁：execution_overlays 是純派生檔（值由 build_loop／
# DECISION_LEDGER.work_items／capacity_declarations 重算），鏈內雖有 3l／5f／5a2
# 三個重生點，但沒有任何一步在 git add 前驗證它真的同代。2026-12-14 就出現過
# 「work_items.closed_at 改過、覆蓋層沒重生成」被提交進版（check 從此報不同代）。
# 門禁只讀、零寫入：紅就中止且不暫存，逼人回到正規流程重生成，而不是手改 JSON。
#
# 纪律：
#   - 任一步非 0 立即中止，且**不执行 git add**。
#   - 本脚本不提交、不 push、不打 tag——提交仍是人的动作。
#   - 长命令请用 run-long.sh 后台包装启动，避免前台 SIGTERM。
#   - 路径由脚本自身位置推导，不硬编码用户名或绝对路径（跨机可拷贝）。
#
# 用法：bash scripts/finalize.sh <批准人>   # 必填，没有默认值；缺了回 2，什么都不写

set -euo pipefail

APPROVED_BY="${1:-}"
if [ -z "${APPROVED_BY//[[:space:]]/}" ]; then
  printf '[finalize] 缺批准人：用法 bash scripts/finalize.sh <批准人>（没有默认值）\n' >&2
  exit 2
fi
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$REPO_ROOT"
# shellcheck source=scripts/select_python.sh
. "$SCRIPT_DIR/select_python.sh"
# 產證並行跑本倉用例（下游專案預設仍串行）；要除錯可 LEDGER_TEST_JOBS=1。
export LEDGER_TEST_JOBS="${LEDGER_TEST_JOBS:-auto}"

fail() {
  printf '[finalize] FAIL: %s\n' "$*" >&2
  exit 1
}

step() {
  local label="$1"
  shift
  printf '[finalize] >>> %s\n' "$label"
  "$@" || fail "$label 失败——未执行 git add，工作树保持未暂存"
}

# release_tag 判据要看到版本 tag，但 tag 必須打在最終 commit——提交前不可能存在。
# 解法：暫借一個本機 pending ref（不推送、CI clone 看不到），收尾前清掉；
# 不偽造 tag、不放寬遠端判據。
PENDING_REF=""
HAD_PENDING=0
WANT_TAG=""
cleanup_pending() {
  if [ -n "$PENDING_REF" ]; then
    git update-ref -d "$PENDING_REF" >/dev/null 2>&1 || true
    PENDING_REF=""
  fi
}
# 本次以 intent-to-add 登記的路徑；失敗時要撤銷，工作樹的 index 回到原樣。
INTENT_FILES=()
unregister_untracked() {
  [ "${#INTENT_FILES[@]}" -eq 0 ] ||
    git --literal-pathspecs reset -q -- "${INTENT_FILES[@]}"
  INTENT_FILES=()
}
on_exit() {
  local rc=$?
  [ "$rc" -eq 0 ] || unregister_untracked
  cleanup_pending
  ldd_python_cleanup
}
trap on_exit EXIT
WANT_TAG="v$(python3 - <<'PY'
import sys
sys.path.insert(0, 'scripts')
from acceptance import constants
print(constants()['version'])
PY
)"
if ! git rev-parse -q --verify "refs/tags/$WANT_TAG" >/dev/null; then
  PENDING_REF="refs/pending-release/$WANT_TAG"
  HAD_PENDING=1
  git update-ref "$PENDING_REF" HEAD
  printf '[finalize] 暫借 %s（提交後改打 annotated tag 並推送）\n' "$PENDING_REF"
fi

# 產證拒收 git index 外的測試文件，各清單投影也只看 index；而 git add -A 在最後一步，
# 新增文件因此第一次必紅。這裡只登記門禁讀得到的路徑（intent-to-add，不暫存內容）。
register_untracked() {
  local f
  while IFS= read -r -d '' f; do
    INTENT_FILES+=("$f")
  done < <(git ls-files -z --others --exclude-standard -- tests scripts templates skills)
  [ "${#INTENT_FILES[@]}" -eq 0 ] ||
    git --literal-pathspecs add --intent-to-add -- "${INTENT_FILES[@]}"
}
register_untracked

# 文件區塊先重生（後續派生與摘要都要看到最終正文）；活文檔基線隨後落帳：
# covers 的代碼改了而正文沒改、也沒 ack，這裡就中止。
step '0a/14 文件生成區塊重生' \
  python3 scripts/gen_doc_blocks.py --target .
step '0b/14 活文檔門禁（git 範圍含工作樹；監看檔改了而正文沒改也沒 ack 即中止）' \
  python3 scripts/doc_lifecycle.py live --target . --worktree

step '1/14 治理骨架自舉（S2 先落，派生才同代）' \
  python3 scripts/rebuild_all.py --target . --stages S2 --approved-by "$APPROVED_BY"
step '2/14 rebuild_docs 預刷新（讓 S3 看到同代派生）' \
  bash -c 'python3 scripts/rebuild_docs.py --target . --with-blueprint --force && python3 scripts/test_modules.py --emit-md verification/generated/TEST_MODULES.md && python3 scripts/file_layout.py --emit-md verification/generated/FILE_LAYOUT.md'
step '3/14 看板預刷新（GOAL_WINDOW 內嵌數據同代）' \
  python3 scripts/build_system_board.py build --apply --approved-by "$APPROVED_BY"

# 3/14 會重建骨架並把 GOAL_WINDOW 沖回占位；S3 的 dogfood 直接讀該數據段，
# 所以必須在 S3 前用同一份 governance/goal_window.py 重新注入，而不是等 S5。
step '3b/14 GOAL_WINDOW 預注入（S3 前同源重算）' \
  python3 -c 'import sys,json;from pathlib import Path;sys.path.insert(0,"governance");import goal_window as g;root=Path(".");ledger=json.loads((root/"governance/DECISION_LEDGER.json").read_text(encoding="utf-8"));sys.path.insert(0,"scripts");from board_path import resolve;p=resolve(root);html=p.read_text(encoding="utf-8");data=g.build_goal_window(root,ledger);p.write_text(g.inject(html,data),encoding="utf-8");print("[goal-window] injected before S3")'

step '3c/14 CLI 清單／指南預刷新（S3 前同代）' \
  bash -c 'python3 scripts/gen_cli_manifest.py --target . && python3 scripts/gen_cli_guide.py --target .'

# 3d 起的系統模型投影都讀 ONTOLOGY.json；它原本只在 4/14 的 rebuild_all S1 才重算，
# 於是本體來源（如 templates/verify_ledger.py）一改，3f 投影就與 S1 新產的本體不同代，
# S3 判紅；刪光派生物後 3d 更是直接「缺少模型檔」。先重算本體，下游才同代、才可從零重建。
step '3c2/14 本體投影重算（系統模型投影的上游）' \
  python3 scripts/ontology.py build --apply --approved-by "$APPROVED_BY"

step '3d/14 charter digest 綁定（S3 前）' \
  python3 scripts/system_model.py bind --apply --approved-by "$APPROVED_BY"
step '3e/14 視圖重生（S3 前）' \
  python3 scripts/system_model.py views --apply --approved-by "$APPROVED_BY"
step '3f/14 本體投影重生（S3 前）' \
  python3 scripts/system_model.py ontology --apply --approved-by "$APPROVED_BY"
step '3g/14 空間投影重生（S3 前）' \
  python3 scripts/system_model.py scene --apply --approved-by "$APPROVED_BY"

step '3h/14 registry 投影重生（S3 前）' \
  python3 scripts/system_model.py registry --apply --approved-by "$APPROVED_BY"
step '3i/14 六產物投影重生（S3 前）' \
  python3 scripts/system_model.py products --apply --approved-by "$APPROVED_BY"
step '3j/14 容量資料重生（S3 前）' \
  python3 scripts/system_model.py capacity --apply --approved-by "$APPROVED_BY"
step '3k/14 治理邊重生（S3 前）' \
  python3 scripts/system_model.py edges --apply --approved-by "$APPROVED_BY"
step '3l/14 執行覆蓋層重生（S3 前）' \
  python3 scripts/system_model.py execution --apply --approved-by "$APPROVED_BY"
step '3m/14 診斷快照重生（S3 前）' \
  python3 scripts/system_model.py diagnose --apply --approved-by "$APPROVED_BY"

step '3n/14 施工鏈重 bind（S3 前）' \
  python3 scripts/system_model.py build --apply --approved-by "$APPROVED_BY"
step '3o/14 施工鏈人審回填（S3 前）' \
  python3 scripts/system_model.py accept --apply --approved-by "$APPROVED_BY"
# health 讀施工鏈的證據摘要：3l 時鏈尚未重綁，綁定後須再生一次才同代。
# 3i／3j 讀的是回填前的鏈；驗收狀態一變，容量與產品要按回填後的鏈重算。
step '3o2/14 容量資料重生（人審回填後）' \
  python3 scripts/system_model.py capacity --apply --approved-by "$APPROVED_BY"
step '3o3/14 六產物投影重生（人審回填後）' \
  python3 scripts/system_model.py products --apply --approved-by "$APPROVED_BY"
step '3p/14 執行覆蓋層重生（施工鏈綁定後）' \
  python3 scripts/system_model.py execution --apply --approved-by "$APPROVED_BY"

step '4/14 rebuild_all 全链产证' \
  python3 scripts/rebuild_all.py --target . --approved-by "$APPROVED_BY"

# 1b 版本锚守卫（幂等）：报告 method_version 落后于权威版本时强制 S3 重跑。
printf '[finalize] >>> 1b 版本锚守卫（报告 method_version ↔ 权威版本）\n'
if ! python3 - <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, 'scripts')
from acceptance import constants
report = Path('governance/test_report.json')
want = constants()['version']
got = json.loads(report.read_text(encoding='utf-8')).get('method_version') if report.exists() else None
if got == want:
    print(f'[finalize] 版本锚同代（{want}），守卫跳过')
    sys.exit(0)
print(f'[finalize] 版本锚落后（报告 {got} vs 权威 {want}），触发强制 S3')
sys.exit(1)
PY
then
  step '1b 强制 S3 产证刷新报告' \
    python3 scripts/rebuild_all.py --target . --stages S3 --force --approved-by "$APPROVED_BY"
fi

step '5/14 artifact_envelope 描述檔同步（與報告同代）' \
  python3 scripts/artifact_envelope.py sync --apply --approved-by "$APPROVED_BY"

step '5e/14 charter digest 回補' \
  python3 scripts/system_model.py bind --apply --approved-by "$APPROVED_BY"
step '5e2/14 視圖回補' \
  python3 scripts/system_model.py views --apply --approved-by "$APPROVED_BY"

step '5f/14 執行槽位與覆蓋層（本體只宣告）' \
  python3 scripts/system_model.py execution --apply --approved-by "$APPROVED_BY"

step '5d/14 M5 產物狀態計算（shadow）' \
  python3 scripts/artifact_envelope.py status --apply --approved-by "$APPROVED_BY"

step '5a/14 六產物投影重算（P06/P08/P15/P16/P17/P18）' \
  python3 scripts/system_model.py products --apply --approved-by "$APPROVED_BY"

step '5a2/14 容量資料綁定（缺值 unknown，不假造）' \
  python3 scripts/system_model.py capacity --apply --approved-by "$APPROVED_BY"

step '5b/14 覆蓋圖重算（R13 逐檔歸屬）' \
  python3 scripts/coverage_map.py --apply

step '5c/14 治理邊重算（R1–R13／產物 covers）' \
  python3 scripts/system_model.py edges --apply --approved-by "$APPROVED_BY"

step '6/14 rebuild_docs 派生文档 + 图纸' \
  python3 scripts/rebuild_docs.py --target . --with-blueprint --force
step '7/14 build_system_board 系统看板投影' \
  python3 scripts/build_system_board.py build --apply --approved-by "$APPROVED_BY"
step '8/14 gen_cli_manifest CLI 清单重算' \
  python3 scripts/gen_cli_manifest.py --target .
step '9/14 gen_cli_guide CLI 指南重算' \
  python3 scripts/gen_cli_guide.py --target .
step '10/14 rebuild_docs --check（派生链 A 归零）' \
  python3 scripts/rebuild_docs.py --target . --check
step '11/14 rebuild_all --check（派生链 B 归零）' \
  python3 scripts/rebuild_all.py --target . --check
step '12/14 gen_cli_manifest --check（CLI 清单归零）' \
  python3 scripts/gen_cli_manifest.py --check --target .
step '13/14 gen_cli_guide --check（CLI 指南归零）' \
  python3 scripts/gen_cli_guide.py --target . --check
step '13b/14 系統模型同代門禁（不同代即中止，不 git add）' \
  python3 scripts/system_model.py --json check

step '14/14 git add -A' \
  git add -A

cleanup_pending
printf '[finalize] OK 全链产证 + 四条派生链归零完成，已暂存（未提交、未打 tag）\n'
if [ "$HAD_PENDING" -eq 1 ]; then
  printf '[finalize] 提交後請執行：git tag -a %s <commit> -m "..." && git push origin %s\n' \
    "$WANT_TAG" "$WANT_TAG"
fi
