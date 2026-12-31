"""TyranoScript `.ks` 行级解析与回填（Tyrano / Godot PCK 共用）。"""

import re

TAG_RE = re.compile(r"(\[[^\]]*\])")  # 捕获组：split 后偶数位=文本段、奇数位=标签
CONTENT_RE = re.compile(r"[0-9A-Za-z\u0080-\uffff]")
JP_RE = re.compile(r"^L(\d+)(R(\d+)|N)$")


def decode(data: bytes):
    """返回 (text, 是否带 BOM)；UTF-8 失败回退 Shift_JIS。"""
    bom = data.startswith(b"\xef\xbb\xbf")
    for enc in ("utf-8-sig", "cp932"):
        try:
            return data.decode(enc), bom
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace"), bom


def parse_entries(rel, text, entries):
    label, speaker = "", ""
    block = None  # iscript / html 块内的行是 JS/HTML 代码，不是对白
    for i, raw in enumerate(text.split("\n"), 1):
        line = raw.rstrip("\r")
        s = line.strip()
        if not s or s.startswith(";"):
            continue
        if block:
            if s.startswith("[endscript]" if block == "script" else "[endhtml]"):
                block = None
            continue
        if s.startswith("[iscript"):
            if "[endscript]" not in s:
                block = "script"
            continue
        if s.startswith("[html"):
            if "[endhtml]" not in s:
                block = "html"
            continue
        if s.startswith("*"):
            label = s[1:].strip()
            continue
        if s.startswith("#"):
            name = TAG_RE.sub("", s[1:]).strip()
            speaker = name
            if name and not name.startswith("&") and CONTENT_RE.search(name):
                entries.append(
                    {
                        "kind": "tyrano_name",
                        "file": rel,
                        "json_path": f"L{i}N",
                        "context": {"line": i, "label": label},
                        "source": name,
                    }
                )
            continue
        if s.startswith("@") or s.startswith("["):
            continue
        for pos, part in enumerate(TAG_RE.split(line)):
            if pos % 2 or not CONTENT_RE.search(part):
                continue
            ctx = {"line": i}
            if label:
                ctx["label"] = label
            if speaker:
                ctx["speaker"] = speaker
            entries.append(
                {
                    "kind": "tyrano_text",
                    "file": rel,
                    "json_path": f"L{i}R{pos}",
                    "context": ctx,
                    "source": part.strip(),
                }
            )


def apply_replacements(data: bytes, replacements: dict):
    """对单个 .ks 应用 {json_path: 译文}，返回 (new_bytes, errors)。"""
    text, bom = decode(data)
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    errors = []
    for jp, tr in replacements.items():
        m = JP_RE.match(jp)
        if not m:
            errors.append(f"非法定位 {jp}")
            continue
        idx = int(m.group(1)) - 1
        if idx < 0 or idx >= len(lines):
            errors.append(f"行号越界 {jp}")
            continue
        if m.group(2) == "N":
            line = lines[idx]
            indent = line[: len(line) - len(line.lstrip())]
            lines[idx] = indent + "#" + tr
        else:
            pos = int(m.group(3))
            parts = TAG_RE.split(lines[idx])
            if pos >= len(parts) or pos % 2:
                errors.append(f"文本段越界 {jp}")
                continue
            parts[pos] = tr
            lines[idx] = "".join(parts)
    enc = "utf-8-sig" if bom else "utf-8"
    return nl.join(lines).encode(enc), errors
