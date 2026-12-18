# scripts/select_python.sh — 入口脚本的统一直译器选择（由各入口 source，不单独执行）
#
# 优先环境变量 PYTHON（指定了就只认它）；否则先依序找 3.13 → 3.10，都没有才往更高版本找（3.14、3.15…）；
# 这样 PATH 上多装一个新版本不会悄悄换掉已提交测试报告所用的解释器。
# 找不到或版本低于 3.10 立即退出，不让流程跑到一半才坏。
# 选中后在 PATH 前面放一个 python3 转发脚本，入口内与子进程里的 ``python3``
# 都落到同一个直译器。入口若自设 EXIT trap，须一并调用 ldd_python_cleanup。

ldd_python_ok() {
  "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1
}

ldd_python_refuse() {
  printf '[python] FAIL: %s。需要 Python ≥ 3.10，请安装或用 PYTHON=<直译器路径> 指定。\n' "$1" >&2
  exit 1
}

LDD_PYTHON_SHIM=""
ldd_python_cleanup() {
  [ -z "$LDD_PYTHON_SHIM" ] || rm -rf "$LDD_PYTHON_SHIM"
  LDD_PYTHON_SHIM=""
}

ldd_select_python() {
  local found="" name path
  if [ -n "${PYTHON:-}" ]; then
    path="$(command -v "$PYTHON" || true)"
    [ -n "$path" ] && ldd_python_ok "$path" \
      || ldd_python_refuse "PYTHON=$PYTHON 不存在或版本低于 3.10"
    found="$path"
  else
    for v in 13 12 11 10 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do
      name="python3.$v"
      path="$(command -v "$name" || true)"
      if [ -n "$path" ] && ldd_python_ok "$path"; then
        found="$path"
        break
      fi
    done
    [ -n "$found" ] \
      || ldd_python_refuse "PATH 上找不到可用的 python3.X（X ≥ 10；不存在或版本低于 3.10）"
  fi
  LDD_PYTHON_SHIM="$(mktemp -d)"
  # 轉發腳本由 /bin/sh 執行：用 POSIX 單引號（內含的 ' 改寫成 '\''），不用 bash 的 %q。
  printf "#!/bin/sh\nexec '%s' \"\$@\"\n" \
    "$(printf '%s' "$found" | sed "s/'/'\\\\''/g")" > "$LDD_PYTHON_SHIM/python3"
  chmod +x "$LDD_PYTHON_SHIM/python3"
  export PATH="$LDD_PYTHON_SHIM:$PATH" PYTHON="$found"
}

trap ldd_python_cleanup EXIT
ldd_select_python
