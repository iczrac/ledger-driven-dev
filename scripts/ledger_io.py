#!/usr/bin/env python3
"""账本读写的共享原语：让所有写入口遵守同一套约束。

为什么需要它
------------
v0.9.0 之前，每个写入脚本各自实现「读 JSON → 改 → 写回」，
看板 EMBED 同步、指纹取值、内容摘要各写一份。任何一个新写入口漏掉
其中一项，就会静默破坏 35 条不变量中的 board_embed_synced。

纪律
----
1. 账本与看板 EMBED 必须一起写，不允许只写账本；
2. 摘要一律 sha256 内容，不用时间戳判断新鲜度；
3. 只依赖标准库；路径全部相对目标项目根，不写机器绝对路径。
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from board_path import resolve

EMBED_RE = re.compile(r"const EMBED = \{.*?\};\nlet DATA", re.S)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def load_ledger(gov: Path) -> dict:
    """读取账本；损坏 / 非对象一律抛 ValueError，交由调用方 fail-closed。"""
    p = Path(gov) / "DECISION_LEDGER.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"无法读取账本：{exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("账本必须是 JSON 对象")
    return data


def sync_board(gov: Path, ledger: dict) -> bool:
    """把账本逐字节等价地写回看板 EMBED，并同代刷新 GOAL_WINDOW。"""
    board = resolve(gov)
    if not board.is_file():
        return False
    # 唯一同步实现：board_embed 同时处理 EMBED 与 v2.32.0 的 GOAL_WINDOW，
    # 不在这里再写一份 EMBED 替换逻辑，避免账本摘要刷新被漏掉。
    from board_embed import sync_board_embed
    return sync_board_embed(board, ledger)


def write_ledger(gov: Path, ledger: dict) -> None:
    """唯一合法的账本落盘入口：账本 + 看板同步，不允许拆开调用。"""
    gov = Path(gov)
    (gov / "DECISION_LEDGER.json").write_text(
        json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    sync_board(gov, ledger)


class WriteAborted(Exception):
    """写到一半失败。step 是哪一步，why 是一行原因，left 是没能还原的文件名（通常为空）。"""

    def __init__(self, step: str, why: str, left: list[str]):
        super().__init__(f"{step}：{why}")
        self.step, self.why, self.left = step, why, left


@contextlib.contextmanager
def all_or_nothing(*paths: Path):
    """要么整批写成，要么这些文件回到原来的字节。须在写入锁内使用。

    区块内把 ``step[0]`` 设成当前步骤名；任何异常都会先还原（原本不存在的删掉）。
    """
    before = {Path(p): Path(p).read_bytes() if Path(p).is_file() else None for p in paths}
    step = ["准备"]
    try:
        yield step
    except BaseException as exc:
        left = []
        for path, data in before.items():
            try:
                if data is None:
                    path.unlink(missing_ok=True)
                elif not path.is_file() or path.read_bytes() != data:
                    path.write_bytes(data)
            except OSError:
                left.append(path.name)
        if not isinstance(exc, Exception):
            raise
        why = " ".join(f"{type(exc).__name__}: {exc}".split())[:200]
        raise WriteAborted(step[0], why, left) from exc


def current_fingerprint(ledger: dict) -> str | None:
    hist = ledger.get("capability_model", {}).get("history", {})
    return hist.get("current_fingerprint") if isinstance(hist, dict) else None


def registry_sha(gov: Path) -> str | None:
    """registry.json 的内容摘要：手写清单也需要并发检测（F7）。"""
    p = Path(gov) / "registry.json"
    return sha256_file(p) if p.is_file() else None


def board_synced(gov: Path, ledger: dict) -> bool | None:
    """None=没有看板；True/False=EMBED 是否与账本等价。"""
    board = resolve(gov)
    if not board.is_file():
        return None
    m = re.search(r"const EMBED = (\{.*?\});\nlet DATA",
                  board.read_text(encoding="utf-8"), re.S)
    if not m:
        return False
    try:
        return json.loads(m.group(1)) == ledger
    except json.JSONDecodeError:
        return False


def regenerate_projection(root: Path, scratch_ledger: Path | None = None) -> tuple[bool, str]:
    """下游项目：写入后用项目自带生成器重算投影，免去手动重跑。

    给 scratch_ledger 时只重算到那份账本副本（不动看板），供「先判定、通过才写」使用。

    方法仓自身（scripts/ledger_decide.py 就在根下）走 rebuild_all，不在这里重算。
    """
    gen = root / "governance" / "build_capability_model.py"
    if (root / "scripts" / "ledger_decide.py").is_file() or not gen.is_file():
        return False, "skipped"
    extra = [] if scratch_ledger is None else ["--ledger", str(scratch_ledger), "--no-board"]
    proc = subprocess.run([sys.executable, str(gen), "--root", str(root), *extra],
                          capture_output=True, text=True, cwd=str(root), check=False)
    if proc.returncode != 0:
        tail = (proc.stdout + proc.stderr).strip().splitlines()[-3:]
        return False, "；".join(tail)
    return True, "ok"
