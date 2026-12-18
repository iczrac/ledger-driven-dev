"""主题文档里 ``<!-- gen:名称 -->`` … ``<!-- /gen -->`` 区块的语法：唯一定义处。

生成器（gen_doc_blocks.py）渲染区块，活文档门禁（doc_lifecycle.py）比对正文时拿掉区块；
两边必须认同什么是区块，所以共用这一个正则：开标记独占一行，行内的同名标记不算区块，
正文里的行内写法不会被吃掉。只用标准库。
"""
from __future__ import annotations

import re

BLOCK = re.compile(r"(<!-- gen:([\w-]+) -->\n)(.*?)(<!-- /gen -->)", re.S)
