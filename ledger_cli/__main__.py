"""让 ``python -m ledger_cli`` 与根目录 ``./ledger`` 走同一入口。"""
from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
