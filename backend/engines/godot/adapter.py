"""Godot 引擎适配器：PCK 内 TyranoScript `.ks` 剧本与 JSON 标题提取/回填。

针对通过 tyrano_export/tyrano_bridge 打包进 Godot PCK 的 Tyrano 场景：
- `.ks` 复用 Tyrano 行级解析/替换（tyrano.ks）
- PCK 未加密时用 pck.py 纯 Python 解析/重打包
"""

import json
import re
import shutil
from pathlib import Path

from backend.i18n import t

from ..base import EngineAdapter
from ..jsonpath import parse_path, pi, pk
from ..tyrano import ks
from . import pck

CJK_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
JSON_TITLE_KEYS = {"title", "name"}
JSON_FILE_PREFIXES = (
    "data/chapters/",
    "data/recollections/",
    "minigame/run_game/data/stages/",
)


def _keep_ks(path):
    return "/old/" not in f"/{path}" and not Path(path).name.startswith("_preview")


def _walk_json_titles(obj, keys, found):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str) and k in JSON_TITLE_KEYS and CJK_RE.search(v):
                found.append(([*keys, k], v))
            else:
                _walk_json_titles(v, [*keys, k], found)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _walk_json_titles(v, [*keys, i], found)


def _dump_json(data_bytes, obj):
    text = data_bytes.decode("utf-8-sig")
    bom = data_bytes.startswith(b"\xef\xbb\xbf")
    indent = "\t" if "\n\t" in text else 2
    out = json.dumps(obj, ensure_ascii=False, indent=indent)
    if text.endswith("\n") and not out.endswith("\n"):
        out += "\n"
    return (b"\xef\xbb\xbf" if bom else b"") + out.encode("utf-8")


class GodotAdapter(EngineAdapter):
    id = "godot"
    ids = ("godot",)
    label = "Godot"

    @staticmethod
    def find_pck(game_dir):
        base = Path(game_dir)
        if base.is_file() and base.suffix.lower() == ".pck":
            return base
        if not base.is_dir():
            return None
        candidates = []
        for p in sorted(base.glob("*.pck")):
            if not p.is_file():
                continue
            try:
                with p.open("rb") as f:
                    if f.read(4) == pck.MAGIC:
                        candidates.append(p)
            except OSError:
                continue
        if not candidates:
            return None
        return sorted(candidates, key=lambda p: p.stat().st_size, reverse=True)[0]

    @classmethod
    def detect(cls, game_dir):
        return "godot" if cls.find_pck(game_dir) else None

    def extract(self, game_dir, options=None):
        pck_path = self.find_pck(game_dir)
        if pck_path is None:
            raise RuntimeError(t("不是可识别的 Godot PCK 游戏目录: {game_dir}", game_dir=game_dir))
        archive = pck.parse_pck(pck_path)
        entries = []
        ks_files = json_files = 0
        for entry in archive.entries:
            path = entry.path
            if path.endswith(".ks") and _keep_ks(path):
                data = archive.read_file(entry)
                text, _bom = ks.decode(data)
                before = len(entries)
                ks.parse_entries(path, text, entries)
                for e in entries[before:]:
                    ctx = e.get("context")
                    if isinstance(ctx, dict):
                        ctx["pck"] = pck_path.name
                ks_files += 1
            elif path.endswith(".json") and path.startswith(JSON_FILE_PREFIXES):
                try:
                    data = archive.read_file(entry)
                    obj = json.loads(data.decode("utf-8-sig"))
                except (ValueError, UnicodeDecodeError):
                    continue
                found = []
                _walk_json_titles(obj, [], found)
                for keys, value in found:
                    jp = "$" + "".join(pk(k) if isinstance(k, str) else pi(k) for k in keys)
                    entries.append(
                        {
                            "kind": "godot_json",
                            "file": path,
                            "json_path": jp,
                            "context": {"pck": pck_path.name, "field": ".".join(map(str, keys))},
                            "source": value,
                        }
                    )
                json_files += 1
        meta = {
            "engine_detail": "godot",
            "godot_version": ".".join(map(str, archive.version)),
            "pck": pck_path.name,
            "layout": "pck",
            "ks_files": ks_files,
            "json_files": json_files,
            "game_title": pck_path.stem,
        }
        return entries, meta

    def inject(self, game_dir, entries, out_dir=None, mode="patch", options=None):
        pck_path = self.find_pck(game_dir)
        if pck_path is None:
            raise RuntimeError(t("不是可识别的 Godot PCK 游戏目录: {game_dir}", game_dir=game_dir))
        archive = pck.parse_pck(pck_path)
        root = Path(game_dir).resolve()
        out_root = Path(out_dir) if out_dir else root.parent / "translated" / root.name
        if mode == "game":
            out_root = root
        result = {
            "files_written": [],
            "entries_applied": 0,
            "errors": [],
            "out_dir": str(out_root),
            "layout": "pck",
        }
        ks_changes = {}
        json_changes = {}
        for e in entries:
            tr = (e.get("translation") or "").strip()
            if not tr:
                continue
            file_path = e.get("file") or ""
            if file_path.endswith(".ks"):
                ks_changes.setdefault(file_path, {})[e.get("json_path") or ""] = tr
                result["entries_applied"] += 1
            elif file_path.endswith(".json"):
                json_changes.setdefault(file_path, {})[e.get("json_path") or ""] = tr
                result["entries_applied"] += 1
        if not result["entries_applied"]:
            return result

        replacements = {}
        for rel, repl in ks_changes.items():
            entry = archive.find(rel)
            if entry is None:
                result["errors"].append(f"PCK 中不存在: {rel}")
                continue
            data = archive.read_file(entry)
            new_data, errs = ks.apply_replacements(data, repl)
            result["errors"].extend(f"{rel}: {x}" for x in errs)
            if new_data != data:
                replacements[rel] = new_data
        for rel, repl in json_changes.items():
            entry = archive.find(rel)
            if entry is None:
                result["errors"].append(f"PCK 中不存在: {rel}")
                continue
            data = archive.read_file(entry)
            try:
                obj = json.loads(data.decode("utf-8-sig"))
            except (ValueError, UnicodeDecodeError) as exc:
                result["errors"].append(f"{rel}: JSON 解析失败 {exc}")
                continue
            ok = True
            changed = False
            for jp, tr in repl.items():
                try:
                    tokens = parse_path(jp)
                    target = obj
                    for _, key in tokens[:-1]:
                        target = target[key]
                    _, last = tokens[-1]
                    if target[last] != tr:
                        changed = True
                    target[last] = tr
                except (ValueError, KeyError, IndexError, TypeError) as exc:
                    result["errors"].append(f"{rel}: {jp} 写入失败 {exc}")
                    ok = False
            if ok and changed:
                replacements[rel] = _dump_json(data, obj)
        if not replacements:
            return result

        dest = pck_path if mode == "game" else out_root / pck_path.name
        if mode == "game":
            bak = pck_path.with_name(pck_path.name + ".bak-telegames")
            if not bak.exists():
                shutil.copy2(pck_path, bak)
        try:
            info = pck.repack_pck(archive, dest, replacements)
        except (OSError, pck.PckError) as exc:
            result["errors"].append(f"PCK 重打包失败: {exc}")
            return result
        result["files_written"].append(str(dest))
        result["pck"] = info
        if mode == "patch":
            note = out_root / "安装说明.txt"
            note.parent.mkdir(parents=True, exist_ok=True)
            note.write_text(
                "\n".join(
                    [
                        "汉化补丁 安装说明",
                        f"用本目录的 {pck_path.name} 覆盖游戏根目录同名文件即可（已写入 {len(replacements)} 个文件）。",
                        "还原：用原版 PCK 覆盖回来（或 Steam 验证游戏文件完整性）。",
                    ]
                ),
                encoding="utf-8",
            )
            result["files_written"].append(str(note))
        return result
