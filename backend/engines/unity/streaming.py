"""Unity StreamingAssets 语言表（ID = text）读写。

支持类似 FootFetish 的 `StreamingAssets/Lang/<语言>.txt`：
- UTF-8 BOM / CRLF 或 LF 保留
- `# 注释`、`[section]`、`ID = 文本`
- 写回只替换 `=` 右侧，保留注释、分节与未修改行
"""

import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ..jsonpath import pk

LANG_FILES = {
    "zh-CN": "简体中文.txt",
    "zh_CN": "简体中文.txt",
    "zh": "简体中文.txt",
    "zh-TW": "繁體中文.txt",
    "zh_TW": "繁體中文.txt",
    "zh-Hant": "繁體中文.txt",
    "en": "English.txt",
}
DEFAULT_LANG = "zh-CN"
BACKUP_SUFFIX = ".bak-telegames"


@dataclass
class TableEntry:
    key: str
    value: str
    section: str
    comment: str
    line_index: int
    prefix: str
    suffix: str


@dataclass
class Table:
    path: Path
    bom: bool
    newline: str
    lines: list[str]
    entries: list[TableEntry]


def parse_table(path: Path) -> Table:
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(newline)
    entries = []
    section = ""
    comment = ""
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            comment = ""
            continue
        if stripped.startswith("#"):
            comment = stripped.lstrip("#").strip()
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1].strip()
            comment = ""
            continue
        if "=" not in line:
            comment = ""
            continue
        eq = line.find("=")
        key = line[:eq].strip()
        if not key:
            comment = ""
            continue
        start = eq + 1
        while start < len(line) and line[start] in " \t":
            start += 1
        end = len(line.rstrip(" \t"))
        value = line[start:end]
        entries.append(
            TableEntry(
                key=key,
                value=value,
                section=section,
                comment=comment,
                line_index=idx,
                prefix=line[:start],
                suffix=line[end:],
            )
        )
        comment = ""
    return Table(path=path, bom=bom, newline=newline, lines=lines, entries=entries)


def update_table_text(table: Table, updates):
    """返回 (新文本, 命中数, 缺失 key 列表)。"""
    lines = list(table.lines)
    matched = 0
    missing = []
    for entry in table.entries:
        if entry.key not in updates:
            continue
        value = str(updates[entry.key])
        lines[entry.line_index] = entry.prefix + value + entry.suffix
        matched += 1
    used = {e.key for e in table.entries if e.key in updates}
    for key in updates:
        if key not in used:
            missing.append(key)
    return table.newline.join(lines), matched, missing


def write_table(path: Path, updates, backup=False, source=None):
    """原子更新语言表；backup=True 时先保留 .bak-telegames。"""
    src = Path(source) if source else path
    table = parse_table(src)
    text, matched, missing = update_table_text(table, updates)
    data = text.encode("utf-8-sig" if table.bom else "utf-8")
    if backup and src.is_file():
        bak = src.with_name(src.name + ".bak-telegames")
        if not bak.exists():
            shutil.copy2(src, bak)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
    return {"matched": matched, "missing": missing}


def _looks_japanese(text):
    return bool(re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", text or ""))


def extract_entries(root: Path, data_dir: Path, lang="zh-CN", limit=None):
    """从 StreamingAssets/Lang 的目标语言表提取 unity_lang 条目。

    日文原文优先取 ID 上一行的 `#` 注释，其次回退到 StreamingAssets/セリフ集.txt
    中同 ID 的日文值。
    """
    streaming = Path(data_dir) / "StreamingAssets"
    lang_dir = streaming / "Lang"
    if not lang_dir.is_dir():
        return []
    target_name = LANG_FILES.get(lang, "简体中文.txt")
    target_path = lang_dir / target_name
    if not target_path.is_file():
        # 中文目标不存在时，若存在繁体表也作为可编辑目标
        for alt in ("繁體中文.txt", "English.txt"):
            if (lang_dir / alt).is_file():
                target_path = lang_dir / alt
                break
        else:
            return []
    try:
        table = parse_table(target_path)
    except (OSError, UnicodeDecodeError):
        return []

    source_map = {}
    source_path = streaming / "セリフ集.txt"
    if source_path.is_file():
        try:
            for e in parse_table(source_path).entries:
                if e.value.strip():
                    source_map[e.key] = e.value
        except (OSError, UnicodeDecodeError):
            pass

    root = Path(root)
    rel = target_path.relative_to(root).as_posix()
    entries = []
    for e in table.entries:
        source = ""
        source_from = ""
        if e.comment and _looks_japanese(e.comment):
            source = e.comment
            source_from = "comment"
        elif e.key in source_map:
            source = source_map[e.key]
            source_from = "japanese_file"
        elif _looks_japanese(e.value):
            source = e.value
            source_from = "value"
        else:
            continue
        if not source.strip() or source == e.key:
            continue
        entries.append(
            {
                "kind": "unity_lang",
                "file": rel,
                "json_path": "$" + pk(e.key),
                "context": {
                    "asset": rel,
                    "id": e.key,
                    "section": e.section,
                    "line": e.line_index + 1,
                    "lang": lang,
                    "source_from": source_from,
                },
                "source": source,
            }
        )
        if limit and len(entries) >= limit:
            break
    return entries
