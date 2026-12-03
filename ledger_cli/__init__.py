"""统一 CLI 的第二层：清单驱动的薄分发包。

本包不实现任何治理逻辑，也不 import 领域模块；唯一事实源是仓库根的
``cli_manifest.json``（由 scripts/gen_cli_manifest.py 从源码派生）。
"""
