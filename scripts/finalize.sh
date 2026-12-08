#!/usr/bin/env bash
# scripts/finalize.sh — 权威源改动后的原子收尾入口（提案 C，2026-12-08）
#
# 目的：把「提交前派生归零与暂存」收成单一原子入口，消除
#       「提交 → 发现派生漂移 → 补提交」的返工。
#
# 固定顺序（提案修正版：两条 --check 在 git add 之前）：
#   1. rebuild_all 全链产证（含 S2 upgrade apply、S3 产证重跑）
#   2. rebuild_docs.py --with-blueprint --force（派生文档 + 图纸）
#   3. build_system_board.py build --apply（系统看板投影）
#   4. rebuild_docs.py --check（派生链 A 归零）
#   5. rebuild_all.py --check（派生链 B 归零）
#   6. git add -A（仅当 1-5 全绿）
#
# 纪律：
#   - 任一步非 0 立即中止，且**不执行 git add**。
#   - 本脚本不提交、不 push、不打 tag——提交仍是人的动作。
#   - 长命令请用 run-long.sh 后台包装启动，避免前台 SIGTERM。
#   - 路径由脚本自身位置推导，不硬编码用户名或绝对路径（跨机可拷贝）。
#
# 用法：bash scripts/finalize.sh [批准人]   # 批准人默认 iczrac

set -euo pipefail

APPROVED_BY="${1:-iczrac}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$REPO_ROOT"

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

step '1/6 rebuild_all 全链产证' \
  python3 scripts/rebuild_all.py --target . --approved-by "$APPROVED_BY"
step '2/6 rebuild_docs 派生文档 + 图纸' \
  python3 scripts/rebuild_docs.py --target . --with-blueprint --force
step '3/6 build_system_board 系统看板投影' \
  python3 scripts/build_system_board.py build --apply --approved-by "$APPROVED_BY"
step '4/6 rebuild_docs --check（派生链 A 归零）' \
  python3 scripts/rebuild_docs.py --target . --check
step '5/6 rebuild_all --check（派生链 B 归零）' \
  python3 scripts/rebuild_all.py --target . --check
step '6/6 git add -A' \
  git add -A

printf '[finalize] OK 全链产证 + 双派生链归零完成，已暂存（未提交、未打 tag）\n'
