"""RPG Maker MV/MZ 说话人名字扫描与补全。

支持：
- MV 文本标签 \\N<名字> / \\n<名字>
- MZ Show Text 指令 code=101 的 params[4] 说话人名
- 对照游戏 game_messages.csv、术语表和本地 names_terms / Hendrix_NameWindow 词典
"""

import json
import re
from collections import Counter
from pathlib import Path

from backend.i18n import t

from . import hendrix

NAME_TAG_RE = re.compile(r"\\[nN]<([^<>]+)>")
_COMMAND_PREFIXES = ("D-", "/D-", "RangeEx", "CG ", "SE ", "BGM ", "ME ", "BGS ", "PLUGIN")


def _looks_like_name(text):
    s = (text or "").strip()
    if not s or len(s) > 24:
        return False
    if any(s.startswith(p) for p in _COMMAND_PREFIXES):
        return False
    if any(ch in s for ch in (":", "/", "\\", "\n", "\r")):
        return False
    return not s.lower().endswith(
        (".png", ".jpg", ".jpeg", ".ogg", ".m4a", ".wav", ".mp3", ".json", ".js")
    )


def _scan_text(text, counts: Counter):
    if not isinstance(text, str) or "<" not in text:
        return
    for match in NAME_TAG_RE.finditer(text):
        name = match.group(1).strip()
        if _looks_like_name(name):
            counts[name] += 1


def _walk(obj, counts: Counter):
    if isinstance(obj, str):
        _scan_text(obj, counts)
    elif isinstance(obj, dict):
        if obj.get("code") == 101:
            params = obj.get("parameters") or []
            if len(params) > 4 and isinstance(params[4], str):
                name = params[4].strip()
                if _looks_like_name(name):
                    counts[name] += 1
        for value in obj.values():
            _walk(value, counts)
    elif isinstance(obj, list):
        for value in obj:
            _walk(value, counts)


def load_name_dictionary(settings=None):
    """读取 names_terms.json 与 Hendrix_NameWindow.js 内置词典（后者覆盖前者）。"""
    result = {}
    name_window = hendrix.find_name_window(settings or {})
    candidates = []
    if name_window:
        candidates.append(name_window.parent / "names_terms.json")
    candidates.append(Path.home() / "softwares" / "hendrix" / "names_terms.json")
    for path in candidates:
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
                if isinstance(data, dict):
                    result.update({str(k): str(v) for k, v in data.items() if k and v})
            except (OSError, json.JSONDecodeError):
                pass
            break
    if name_window and name_window.is_file():
        try:
            text = name_window.read_text(encoding="utf-8", errors="replace")
            match = re.search(r"var NAME_DICT\s*=\s*(\{.*?\});", text, re.S)
            if match:
                data = json.loads(match.group(1))
                if isinstance(data, dict):
                    result.update({str(k): str(v) for k, v in data.items() if k and v})
        except (OSError, json.JSONDecodeError):
            pass
    return result


def scan_names(layout: hendrix.Layout, settings=None, glossary=None):
    counts = Counter()
    data_dir = layout.www / "data"
    if data_dir.is_dir():
        for path in sorted(data_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            _walk(data, counts)

    csv_map = {}
    if layout.csv_path.is_file():
        try:
            _, rows = hendrix.read_csv(layout.csv_path)
            for row in rows:
                key = row.get("Original") or row.get("jp") or ""
                value = row.get("zh_TW") or ""
                if key and value:
                    csv_map[key] = value
        except ValueError:
            pass
    dict_map = load_name_dictionary(settings)
    glossary = glossary or {}

    result = []
    for name, count in counts.most_common():
        translation = ""
        source = ""
        if name in csv_map:
            translation, source = csv_map[name], "csv"
        elif name in glossary:
            translation, source = glossary[name], "glossary"
        elif name in dict_map:
            translation, source = dict_map[name], "dict"
        result.append(
            {
                "name": name,
                "count": count,
                "translation": translation,
                "source": source,
            }
        )
    return result


def apply_names(layout: hendrix.Layout, name_map, lang_column="zh_TW", dry_run=False):
    rows = [
        {"source": str(k), "translation": str(v)}
        for k, v in (name_map or {}).items()
        if str(k).strip() and str(v).strip()
    ]
    if not rows:
        raise ValueError(t("没有可写入的名字译文"))
    return hendrix.sync_csv(layout, rows, lang_column=lang_column, dry_run=dry_run)
