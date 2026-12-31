"""通用 JSON / Easy Save 3 文本数值扫描与定点修改。

只定位并替换数值字面量本身，不重新序列化整个文档，因此可以保留：
- 原始缩进、换行、键顺序与未知结构；
- ES3 的非标准内联类型写法（如 ``"__type" : "float"40``；
- ES3 的 ``{"__type": "...", "value": ...}`` 包装层（路径中透明跳过）。
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass

from backend.i18n import t

_NUMBER_RE = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?")
_IDENT_RE = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")


@dataclass
class _Node:
    kind: str
    value: object = None
    entries: list[tuple[str, _Node]] | None = None
    items: list[_Node] | None = None
    start: int = 0
    end: int = 0


class _Parser:
    def __init__(self, text: str):
        self.text = text
        self.n = len(text)
        self.i = 0

    def _skip_ws(self) -> None:
        while self.i < self.n and self.text[self.i] in " \t\r\n":
            self.i += 1

    def parse(self) -> _Node:
        self._skip_ws()
        node = self._parse_value()
        self._skip_ws()
        if self.i != self.n:
            raise ValueError(t("文档末尾存在无法解析的内容（位置 {i}）", i=self.i))
        return node

    def _parse_value(self) -> _Node:
        self._skip_ws()
        if self.i >= self.n:
            raise ValueError(t("文档意外结束"))
        ch = self.text[self.i]
        if ch == "{":
            return self._parse_object()
        if ch == "[":
            return self._parse_array()
        if ch == '"':
            return self._parse_string()
        for literal, value in (("true", True), ("false", False), ("null", None)):
            if self.text.startswith(literal, self.i):
                start = self.i
                self.i += len(literal)
                return _Node(
                    "bool" if value is not None else "null", value, start=start, end=self.i
                )
        match = _NUMBER_RE.match(self.text, self.i)
        if match:
            start = self.i
            raw = match.group(0)
            self.i = match.end()
            if any(ch in raw for ch in ".eE"):
                return _Node("float", float(raw), start=start, end=self.i)
            return _Node("int", int(raw), start=start, end=self.i)
        raise ValueError(t("无法解析的字符 {ch!r}（位置 {pos}）", ch=ch, pos=self.i))

    def _parse_string(self) -> _Node:
        self._skip_ws()
        if self.i >= self.n or self.text[self.i] != '"':
            raise ValueError(t("期望字符串（位置 {i}）", i=self.i))
        start = self.i
        self.i += 1
        escaped = False
        while self.i < self.n:
            ch = self.text[self.i]
            if escaped:
                escaped = False
                self.i += 1
                continue
            if ch == "\\":
                escaped = True
                self.i += 1
                continue
            if ch == '"':
                self.i += 1
                raw = self.text[start : self.i]
                try:
                    value = json.loads(raw)
                except ValueError:
                    value = raw[1:-1]
                return _Node("string", value, start=start, end=self.i)
            self.i += 1
        raise ValueError(t("字符串没有结束（位置 {start}）", start=start))

    def _parse_array(self) -> _Node:
        start = self.i
        self.i += 1
        items: list[_Node] = []
        self._skip_ws()
        if self.i < self.n and self.text[self.i] == "]":
            self.i += 1
            return _Node("list", items=items, start=start, end=self.i)
        while True:
            items.append(self._parse_value())
            self._skip_ws()
            if self.i >= self.n:
                raise ValueError(t("数组没有结束（位置 {start}）", start=start))
            ch = self.text[self.i]
            if ch == ",":
                self.i += 1
                self._skip_ws()
                if self.i < self.n and self.text[self.i] == "]":
                    self.i += 1
                    break
                continue
            if ch == "]":
                self.i += 1
                break
            raise ValueError(t("数组中期望 ',' 或 ']'（位置 {i}）", i=self.i))
        return _Node("list", items=items, start=start, end=self.i)

    def _parse_object(self) -> _Node:
        start = self.i
        self.i += 1
        entries: list[tuple[str, _Node]] = []
        self._skip_ws()
        if self.i < self.n and self.text[self.i] == "}":
            self.i += 1
            return _Node("object", entries=entries, start=start, end=self.i)
        while True:
            key_node = self._parse_string()
            key = str(key_node.value)
            self._skip_ws()
            if self.i >= self.n or self.text[self.i] != ":":
                raise ValueError(t("对象中期望 ':'（位置 {i}）", i=self.i))
            self.i += 1
            value = self._parse_value()
            if key == "__type" and value.kind == "string":
                # Easy Save 3 的非标准内联包装：
                # "__type" : "float"40 / "string""value" / "bool"true
                self._skip_ws()
                if self.i < self.n and self.text[self.i] not in ",}":
                    inline = self._parse_value()
                    if value.value == "float" and inline.kind in ("int", "float"):
                        inline.kind = "float"
                        inline.value = float(inline.value)
                    self._skip_ws()
                    if self.i >= self.n or self.text[self.i] != "}":
                        raise ValueError(t("内联 ES3 类型后期望 '}}'（位置 {i}）", i=self.i))
                    self.i += 1
                    entries.append(("__type", value))
                    entries.append(("value", inline))
                    return _Node("object", entries=entries, start=start, end=self.i)
            entries.append((key, value))
            self._skip_ws()
            if self.i >= self.n:
                raise ValueError(t("对象没有结束（位置 {start}）", start=start))
            ch = self.text[self.i]
            if ch == ",":
                self.i += 1
                self._skip_ws()
                if self.i < self.n and self.text[self.i] == "}":
                    self.i += 1
                    break
                continue
            if ch == "}":
                self.i += 1
                break
            raise ValueError(t("对象中期望 ',' 或 '}}'（位置 {i}）", i=self.i))
        return _Node("object", entries=entries, start=start, end=self.i)


def _join_path(prefix: str, key: str) -> str:
    if _IDENT_RE.fullmatch(key):
        return f"{prefix}.{key}" if prefix else key
    escaped = json.dumps(key, ensure_ascii=False)
    return f"{prefix}[{escaped}]" if prefix else f"[{escaped}]"


def _is_wrapper(node: _Node) -> bool:
    if node.kind != "object" or not node.entries:
        return False
    keys = dict(node.entries or [])
    return "__type" in keys and "value" in keys and keys["__type"].kind == "string"


def _walk(node: _Node, path: str, out: list[dict]) -> None:
    if node.kind == "object":
        if _is_wrapper(node):
            value_node = dict(node.entries or []).get("value")
            if value_node is not None:
                _walk(value_node, path, out)
            return
        for key, child in node.entries or []:
            _walk(child, _join_path(path, key), out)
    elif node.kind == "list":
        for index, child in enumerate(node.items or []):
            _walk(child, f"{path}[{index}]", out)
    elif node.kind in ("int", "float"):
        out.append(
            {
                "path": path,
                "value": node.value,
                "value_type": node.kind,
                "start": node.start,
                "end": node.end,
            }
        )


def scan_numeric_fields(text: str) -> list[dict]:
    """解析文本并返回全部数值叶子（含内部 span）。"""
    root = _Parser(text).parse()
    fields: list[dict] = []
    _walk(root, "", fields)
    return fields


def public_fields(fields: list[dict]) -> list[dict]:
    return [
        {
            "path": item["path"],
            "value": item["value"],
            "value_type": item["value_type"],
        }
        for item in fields
    ]


def apply_numeric_updates(text: str, updates: dict) -> tuple[str, list[str]]:
    """按路径修改数值字面量，返回新文本与已修改路径。"""
    if not isinstance(updates, dict) or not updates:
        return text, []
    fields = scan_numeric_fields(text)
    by_path = {item["path"]: item for item in fields}
    replacements: list[tuple[int, int, str, str]] = []
    for path, raw_value in updates.items():
        field = by_path.get(path)
        if field is None:
            raise ValueError(t("数值字段不存在或不是数字: {path}", path=path))
        if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
            raise ValueError(t("字段 {path} 必须是数字", path=path))
        kind = field["value_type"]
        if kind == "int":
            if not isinstance(raw_value, int):
                raise ValueError(t("字段 {path} 是整数，不能写入小数", path=path))
            new_value = int(raw_value)
            literal = str(new_value)
        else:
            new_value = float(raw_value)
            if not math.isfinite(new_value):
                raise ValueError(t("字段 {path} 必须是有限数字", path=path))
            literal = json.dumps(new_value, allow_nan=False)
        if field["value"] != new_value:
            replacements.append((field["start"], field["end"], literal, path))
    if not replacements:
        return text, []
    replacements.sort(key=lambda row: row[0], reverse=True)
    output = text
    for start, end, literal, _path in replacements:
        output = output[:start] + literal + output[end:]
    return output, [row[3] for row in replacements]
