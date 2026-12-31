"""JSON 定位路径工具：各引擎适配器提取（构造路径）与回填（解析导航）共用。

语法：`$` 根；`.key`（标识符）或 `["key"]`（特殊字符键）；`[i]` 数组下标。
例：`$.textList[3].text.ja_JP`、`$.events[1].pages[0].list[5].parameters[0][2]`
"""

import re

from backend.i18n import t

IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
TOKEN_RE = re.compile(r'\["((?:[^"\\]|\\.)*)"\]|\[(\d+)\]|\.([A-Za-z_][A-Za-z0-9_]*)')


def pk(key):
    """对象键 → `.key` 或 `["key"]`（键含特殊字符时）"""
    return "." + key if IDENT_RE.match(key) else '["%s"]' % key


def pi(index):
    """数组下标 → `[i]`"""
    return "[%d]" % index


def parse_path(path):
    """解析 json_path → [(kind, value), ...]，kind ∈ {"key", "idx"}"""
    if not path.startswith("$"):
        raise ValueError(t("非法 json_path: {path}", path=path))
    tokens = []
    i = 1
    while i < len(path):
        m = TOKEN_RE.match(path, i)
        if not m:
            raise ValueError(t("无法解析 json_path: {path} @ 偏移 {i}", path=path, i=i))
        if m.group(1) is not None:
            tokens.append(("key", m.group(1).replace('\\"', '"')))
        elif m.group(2) is not None:
            tokens.append(("idx", int(m.group(2))))
        else:
            tokens.append(("key", m.group(3)))
        i = m.end()
    if not tokens:
        raise ValueError(t("json_path 只有根: {path}", path=path))
    return tokens


def resolve(root, tokens):
    """按 tokens 逐级导航，返回目标对象"""
    obj = root
    for _, v in tokens:
        obj = obj[v]
    return obj


def sort_key(tokens):
    """按 token 序列构造可比较键：同层数组按下标数值比较（回填降序应用用）"""
    return tuple((1, v, "") if t == "idx" else (0, 0, v) for t, v in tokens)
