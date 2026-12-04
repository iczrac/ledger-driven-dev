#!/usr/bin/env python3
"""看板 EMBED 同步层：账本 → 看板内嵌数据的**唯一**实现处。

为什么需要它
------------
看板 HTML 里内嵌一份账本（``const EMBED = {...}``），供离线浏览。账本一旦被
写入，EMBED 就可能与账本不同代——而 ``tests/meta/test_dogfood.py`` 有一条
断言「看板 EMBED == 账本」，产证时它会红。

2026-11-30 实测踩到的连锁反应：

    合法路径 ``planner work-items --apply`` 写了 work_items → 账本新、看板旧
    → 产证时那条断言红 → 全链 exit=2 → 必须再跑一遍全链（S5 才同步看板）
    → 第二次才绿。

也就是说：**任何账本写入路径都得负责同步看板**，否则「改完跑一次全链」不够，
要跑两遍。这正是本项目最初那个痛点（每次改动的固定成本）。

所以本模块把「同步」抽出来，让**所有**写入账本的路径都能调用它：
``governance/build_capability_model.py`` 与 ``planner/cli.py work-items --apply``
共用同一份实现，判定口径与失败行为一致。

v2.32.0 起同一个同步点还负责刷新 ``GOAL_WINDOW`` 数据段：目标对齐窗口的
来源摘要包含账本自身 sha256，若只同步 EMBED 就会停在写入前一代。

纪律
----
* 纯标准库、只写它被指派的那一个 HTML、不碰账本；
* 找不到 EMBED 标记 → 抛 :class:`BoardEmbedError`（fail-closed，不静默跳过）；
* GOAL_WINDOW 标记不存在时跳过刷新（兼容尚未升级的老看板），存在则必刷新；
* 幂等：内容相同就写回同样的内容（不靠 ``html2 != html`` 判断成功）。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from goal_window import GOAL_WINDOW_RE, build_goal_window, inject as inject_goal_window

#: 看板里账本内嵌数据的标记：``const EMBED = {...};`` 后面紧跟 ``let DATA``。
EMBED_PATTERN = r"const EMBED = \{.*?\};\nlet DATA"


class BoardEmbedError(RuntimeError):
    """看板里找不到 EMBED 标记——看板结构变了，不能静默跳过。"""


def embed_compact(ledger: dict) -> str:
    """账本 → 看板内嵌用的紧凑 JSON（与历史写法逐字一致）。"""
    return json.dumps(ledger, ensure_ascii=False, separators=(",", ":"))


def sync_board_embed(board_path: str | Path, ledger: dict) -> bool:
    """把账本写进看板的 EMBED 段。

    :param board_path: 看板 HTML 路径
    :param ledger: 账本字典
    :returns: 是否**实际改动了**文件内容（内容相同则 False，但文件仍被写回）
    :raises BoardEmbedError: 看板里找不到 ``const EMBED`` / ``let DATA`` 标记
    """
    path = Path(board_path)
    if not path.is_file():
        raise BoardEmbedError(f"看板文件不存在：{path}")
    html = path.read_text(encoding="utf-8")
    if not re.search(EMBED_PATTERN, html, re.S):
        raise BoardEmbedError(
            f"看板 EMBED 同步失败：{path} 未找到 const EMBED / let DATA 标记")
    compact = embed_compact(ledger)
    # 用 lambda 作为替换值：避免账本中的反斜杠被 re.sub 解释为转义。
    html2 = re.sub(
        EMBED_PATTERN,
        lambda _m: "const EMBED = " + compact + ";\nlet DATA",
        html, count=1, flags=re.S,
    )
    # 目标对齐数据段与账本同代：账本 sha256 本身就是它的来源摘要之一。
    # 老看板尚未升级时没有该标记，跳过即可；新看板存在标记则必须刷新。
    if GOAL_WINDOW_RE.search(html2):
        html2 = inject_goal_window(
            html2, build_goal_window(path.parent.parent, ledger))
    changed = html2 != html
    path.write_text(html2, encoding="utf-8")
    return changed
