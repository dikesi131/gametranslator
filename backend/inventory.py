"""扫描游戏库目录，识别引擎和汉化状态。"""

import contextlib
import json
import re
from pathlib import Path

from backend.i18n import t

from . import db
from .engines import detect_engine, get_adapter
from .engines.godot.adapter import GodotAdapter
from .engines.rpgmaker import hendrix

KANA_RE = re.compile(r"[\u3040-\u30ff]")
PATCH_README_HINTS = ("简体中文补丁", "中文化补丁", "Chinese Localization", "汉化补丁")


def _suggestion(status, engine=""):
    if engine == "godot":
        if status == "zh_builtin":
            return t("已是中文，可校对/导出 PCK 内 Tyrano .ks 与 JSON")
        if status in ("untranslated", "partial"):
            return t("可翻译：提取 Godot PCK 内 Tyrano .ks / JSON")
        if status == "unsupported":
            return t("PCK 加密/格式暂不支持，可尝试 GDRE Tools / GodotPckTool")
    if status == "zh_builtin":
        if engine.startswith("unity-"):
            return t("已内置中文，可在游戏中切换语言/校对语言表")
        return t("已是中文，可抽查残留日文")
    if status == "zh_patch":
        return t("已有中文补丁，无需重新翻译")
    if status == "runtime_csv":
        return t("检查 CSV 覆盖率，补翻未覆盖条目")
    if status == "mtool_ready":
        return t("导入 MTool 翻译文件后合并 CSV")
    if status == "partial":
        return t("抽查剩余日文并补翻")
    if status == "untranslated":
        if engine.startswith("unity-mono"):
            return t("可翻译：Unity 静态方案（等长/字体/AutoTranslator）")
        if engine.startswith("unity-il2cpp"):
            return t("可配置 Il2CppDumper 静态提取；或走 BepInEx 6 + AutoTranslator 运行时方案")
        return t("可翻译：提取文本后机翻/人工校对")
    if status == "unsupported":
        return t("暂不支持该结构，需单独适配或外部工具处理")
    return t("无需处理")


def _rel_files(game: Path, rels):
    return [rel for rel in rels if (game / rel).is_file()]


def _mtool_info(game: Path):
    for rel in ("翻译文件.json", "www/翻译文件.json", "原版备份/翻译文件.json"):
        path = game / rel
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if not isinstance(data, dict):
                continue
            valid = sum(
                1
                for k, v in data.items()
                if isinstance(k, str)
                and isinstance(v, str)
                and not k.startswith("MTool_Meta")
                and k.strip()
                and v.strip()
            )
            return {"path": rel, "entries": valid, "total": len(data)}
        except (OSError, json.JSONDecodeError):
            continue
    return None


def _rpgmaker_status(game: Path, engine_id: str):
    adapter = get_adapter(engine_id)
    entries = []
    meta = {}
    try:
        entries, meta = adapter.extract(game)
    except Exception:
        entries = []
    total = len(entries)
    kana_entries = sum(1 for e in entries if KANA_RE.search(e.get("source", "")))
    kana_ratio = (kana_entries / total) if total else 0.0

    layout = hendrix.detect_layout(game)
    csv_rows = csv_translated = 0
    if layout.csv_path.is_file():
        try:
            _, rows = hendrix.read_csv(layout.csv_path)
            csv_rows = len(rows)
            csv_translated = sum(
                1
                for r in rows
                if (r.get("zh_TW") or "").strip() and r.get("zh_TW") != r.get("Original")
            )
        except ValueError:
            pass
    mtool = _mtool_info(game)
    hendrix_installed = layout.plugin_path.is_file() or (
        layout.plugins_js.is_file()
        and "Hendrix_Localization"
        in layout.plugins_js.read_text(encoding="utf-8", errors="replace")
    )
    cheat = (layout.www / "cheat").is_dir()
    cheat_version = ""
    cheat_version_file = layout.www / "cheat-version-description.json"
    if cheat and cheat_version_file.is_file():
        try:
            info = json.loads(cheat_version_file.read_text(encoding="utf-8-sig"))
            if isinstance(info, dict):
                cheat_version = str(info.get("version") or "")
        except (OSError, ValueError):
            cheat_version = ""

    if kana_ratio <= 0.05 and total:
        status = "zh_builtin"
    elif hendrix_installed and csv_translated > 0:
        status = "runtime_csv"
    elif mtool:
        status = "mtool_ready"
    elif 0.05 < kana_ratio <= 0.5:
        status = "partial"
    else:
        status = "untranslated"

    evidence = []
    if layout.csv_path.is_file():
        evidence.append(
            t(
                "{csv_path}:{csv_rows}行/{csv_translated}译",
                csv_path=layout.csv_path.relative_to(game),
                csv_rows=csv_rows,
                csv_translated=csv_translated,
            )
        )
    if mtool:
        evidence.append(t("{path}:{entries}条", path=mtool["path"], entries=mtool["entries"]))
    if hendrix_installed:
        evidence.append(t("Hendrix已安装"))
    if cheat:
        evidence.append(
            t("CheatUI已安装 v{cheat_version}", cheat_version=cheat_version)
            if cheat_version
            else t("CheatUI已安装")
        )
    if total:
        evidence.append(
            t("提取{total}条/含假名{kana_entries}条", total=total, kana_entries=kana_entries)
        )

    return {
        "engine": engine_id,
        "game_title": meta.get("game_title") or "",
        "status": status,
        "evidence": evidence,
        "stats": {
            "entries": total,
            "kana_entries": kana_entries,
            "kana_ratio": round(kana_ratio, 3),
            "csv_rows": csv_rows,
            "csv_translated": csv_translated,
            "mtool_entries": mtool["entries"] if mtool else 0,
            "hendrix_installed": hendrix_installed,
            "cheat_installed": cheat,
            "cheat_version": cheat_version,
        },
        "mtool": mtool,
        "candidates": _rel_files(
            game,
            (
                "翻译文件.json",
                "www/翻译文件.json",
                "原版备份/翻译文件.json",
                "www/game_messages.csv",
                "game_messages.csv",
            ),
        ),
        "suggestion": _suggestion(status, engine_id),
    }


def _unity_status(game: Path, engine_id: str):
    streaming = None
    for data_dir in sorted(game.glob("*_Data")):
        cand = data_dir / "StreamingAssets" / "Lang" / "简体中文.txt"
        if cand.is_file():
            streaming = cand
            break
    readme_text = ""
    for readme in (game / "README.md", game / "readme.txt", game / "安装说明.txt"):
        if readme.is_file():
            with contextlib.suppress(OSError):
                readme_text += readme.read_text(encoding="utf-8", errors="replace")[:20000]
    plugin_readme = ""
    plugins = game / "BepInEx" / "plugins"
    if plugins.is_dir():
        for fp in plugins.rglob("*"):
            if not fp.is_file() or not fp.name.lower().startswith("readme"):
                continue
            try:
                if fp.stat().st_size > 200_000:
                    continue
                text = fp.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if any(hint in text for hint in PATCH_README_HINTS):
                plugin_readme = fp.relative_to(game).as_posix()
                break
    zh_patch = (
        (game / "BepInEx" / "plugins" / "CosZh" / "zh.tsv").is_file()
        or bool(list(game.glob("BepInEx/**/zh.tsv")))
        or (game / "_cn_backup").is_dir()
        or any(hint in readme_text for hint in PATCH_README_HINTS)
        or (game / "BepInEx" / "plugins" / "NatsunoAto.FontPlugin").is_dir()
        or bool(plugin_readme)
    )
    if streaming:
        status = "zh_builtin"
        evidence = [str(streaming.relative_to(game))]
    elif zh_patch:
        status = "zh_patch"
        evidence = [t("检测到中文补丁/字体插件或中文说明")]
        if plugin_readme:
            evidence.append(plugin_readme)
        if engine_id == "unity-il2cpp":
            evidence.append("IL2CPP")
    else:
        status = "untranslated"
        evidence = []
    if (game / "BepInEx").is_dir():
        evidence.append(t("BepInEx已安装"))
    return {
        "engine": engine_id,
        "game_title": "",
        "status": status,
        "evidence": evidence,
        "stats": {"streaming_zh": bool(streaming), "bepinex": (game / "BepInEx").is_dir()},
        "mtool": None,
        "candidates": _rel_files(
            game, ("BepInEx/plugins/CosZh/zh.tsv", "翻译文件.json", "game_messages.csv")
        ),
        "suggestion": _suggestion(status, engine_id),
    }


def _godot_status(game: Path, engine_id: str):
    pck_path = GodotAdapter.find_pck(game)
    entries = []
    meta = {}
    extract_error = ""
    if pck_path:
        try:
            entries, meta = GodotAdapter().extract(game)
        except Exception as exc:
            entries = []
            extract_error = str(exc) or exc.__class__.__name__
    total = len(entries)
    kana_entries = sum(1 for e in entries if KANA_RE.search(e.get("source", "")))
    kana_ratio = (kana_entries / total) if total else 0.0
    if extract_error and not total:
        status = "unsupported"
    elif kana_ratio <= 0.05 and total:
        status = "zh_builtin"
    elif kana_ratio <= 0.5 and total:
        status = "partial"
    else:
        status = "untranslated"
    evidence = []
    if pck_path:
        evidence.append(f"PCK:{pck_path.name}")
    if meta:
        evidence.append(
            t(
                "ks={ks_files}条/提取{total}条/含假名{kana_entries}条",
                ks_files=meta.get("ks_files", 0),
                total=total,
                kana_entries=kana_entries,
            )
        )
    if extract_error:
        evidence.append(t("提取失败:{extract_error}", extract_error=extract_error[:120]))
    return {
        "engine": engine_id,
        "game_title": (meta or {}).get("game_title", ""),
        "status": status,
        "evidence": evidence,
        "stats": {
            "entries": total,
            "kana_entries": kana_entries,
            "kana_ratio": round(kana_ratio, 3),
            "ks_files": (meta or {}).get("ks_files", 0),
            "json_files": (meta or {}).get("json_files", 0),
        },
        "mtool": None,
        "candidates": [],
        "suggestion": _suggestion(status, engine_id),
    }


def _not_game_entry(path: Path, kind: str):
    return {
        "name": path.name,
        "path": str(path),
        "type": kind,
        "engine": "",
        "game_title": "",
        "status": "not_game",
        "evidence": [],
        "stats": {},
        "mtool": None,
        "candidates": [],
        "project_id": None,
        "suggestion": _suggestion("not_game"),
    }


def scan_one(path: Path, project_map=None):
    path = path.resolve()
    if path.is_file():
        if path.suffix.lower() in (".zip", ".7z", ".rar"):
            return _not_game_entry(path, "archive")
        if path.suffix.lower() == ".json":
            return _not_game_entry(path, "save")
        return _not_game_entry(path, "unknown")

    project_map = project_map or {}
    project_id = project_map.get(str(path))
    # 非游戏目录
    if (path / "payload").is_dir() and (path / "安装.bat").is_file():
        entry = _not_game_entry(path, "patch")
        entry["project_id"] = project_id
        return entry
    if path.name == "save" or list(path.glob("*.rmmzsave")):
        entry = _not_game_entry(path, "save")
        entry["project_id"] = project_id
        return entry

    engine_id, _ = detect_engine(path)
    if engine_id is None:
        # Godot / 未知但有 .pck
        if any(path.glob("*.pck")) or (path / "project.godot").is_file():
            entry = {
                "name": path.name,
                "path": str(path),
                "type": "game",
                "engine": "godot",
                "game_title": "",
                "status": "unsupported",
                "evidence": [str(p.relative_to(path)) for p in path.glob("*.pck")][:2],
                "stats": {},
                "mtool": None,
                "candidates": [],
                "project_id": project_id,
                "suggestion": _suggestion("unsupported", "godot"),
            }
            return entry
        entry = _not_game_entry(path, "unknown")
        entry["project_id"] = project_id
        return entry

    if engine_id.startswith("rpgmaker-"):
        info = _rpgmaker_status(path, engine_id)
    elif engine_id.startswith("unity-"):
        info = _unity_status(path, engine_id)
    elif engine_id == "godot":
        info = _godot_status(path, engine_id)
    else:
        info = {
            "engine": engine_id,
            "game_title": "",
            "status": "untranslated",
            "evidence": [],
            "stats": {},
            "mtool": None,
            "candidates": [],
            "suggestion": _suggestion("untranslated", engine_id),
        }
    entry = {
        "name": path.name,
        "path": str(path),
        "type": "game",
        "project_id": project_id,
        **info,
    }
    return entry


def scan_root(root):
    root_path = Path(root).expanduser().resolve()
    if not root_path.is_dir():
        raise ValueError(t("目录不存在: {root_path}", root_path=root_path))
    project_map = {}
    for row in db.query("SELECT id, game_dir FROM projects"):
        try:
            project_map[str(Path(row["game_dir"]).resolve())] = row["id"]
        except OSError:
            continue
    entries = []
    for child in sorted(root_path.iterdir(), key=lambda p: p.name.lower()):
        if child.name.startswith("."):
            continue
        try:
            entries.append(scan_one(child, project_map))
        except Exception as exc:
            entries.append(
                {
                    "name": child.name,
                    "path": str(child),
                    "type": "unknown",
                    "engine": "",
                    "game_title": "",
                    "status": "error",
                    "evidence": [str(exc)[:200]],
                    "stats": {},
                    "mtool": None,
                    "candidates": [],
                    "project_id": project_map.get(str(child.resolve())),
                    "suggestion": t("扫描失败，请检查目录权限/格式"),
                }
            )
    return {"root": str(root_path), "entries": entries}
