"""RPG Maker MV/MZ 的 Hendrix 运行时汉化支持。

translator 负责生成/合并 game_messages.csv；插件安装、plugins.js 注册、
检查与卸载复用工作区 tools/ 下的本地安装器。Hendrix 本体是付费插件，
绝不复制进仓库或补丁目录，只从用户本机路径读取。
"""

import csv
import io
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from backend.i18n import t

HEADER = ["Change", "Excluded", "Name", "Original", "jp", "zh_TW", "en"]
TRANSLATION_COLUMNS = ("zh_TW", "jp", "en")
BACKUP_SUFFIX = ".bak-telegames"

TRANSLATOR_ROOT = Path(__file__).resolve().parents[3]
WORKSPACE = TRANSLATOR_ROOT.parent


@dataclass
class Layout:
    engine: str  # "MV" / "MZ"
    game: Path
    www: Path

    @property
    def csv_path(self) -> Path:
        return self.www / "game_messages.csv"

    @property
    def plugin_path(self) -> Path:
        return self.www / "js" / "plugins" / "Hendrix_Localization.js"

    @property
    def plugins_js(self) -> Path:
        return self.www / "js" / "plugins.js"


def detect_layout(game_dir) -> Layout:
    game = Path(game_dir).expanduser().resolve()
    if not game.is_dir():
        raise ValueError(t("游戏目录不存在: {game}", game=game))
    if (game / "www" / "data").is_dir():
        return Layout("MV", game, game / "www")
    if game.name == "www" and (game.parent / "package.json").is_file():
        return Layout("MV", game.parent, game)
    if (game / "data").is_dir():
        return Layout("MZ", game, game)
    raise ValueError(t("无法识别 RPG Maker MV/MZ 布局: {game}", game=game))


def normalize_newlines(text) -> str:
    return str(text or "").replace("\r\n", "\n").replace("\r", "\n")


def read_csv(path: Path):
    """读取现有 game_messages.csv，保留列顺序和额外列。"""
    if not path.is_file():
        return list(HEADER), []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        header = list(reader.fieldnames or [])
        rows = [{k: (v or "") for k, v in row.items() if k is not None} for row in reader]
    if "Original" not in header and "jp" not in header:
        raise ValueError(
            t("{path} 不是 Hendrix game_messages.csv（缺少 Original/jp 列）", path=path)
        )
    for col in HEADER:
        if col not in header:
            header.append(col)
            for row in rows:
                row[col] = ""
    return header, rows


def write_csv(path: Path, header, rows):
    """原子写入 UTF-8 BOM CSV；首次覆盖前备份为 .bak-telegames。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if path.is_file():
        cand = path.with_name(path.name + BACKUP_SUFFIX)
        if not cand.exists():
            shutil.copy2(path, cand)
            backup = cand
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        with tmp.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(header)
            for row in rows:
                writer.writerow([row.get(col, "") for col in header])
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
    return backup


def translations_from_rows(rows):
    """项目条目 → {原文: 译文}；空译文忽略，重复原文后者覆盖前者。"""
    pairs = {}
    for row in rows:
        source = normalize_newlines(row.get("source"))
        translation = normalize_newlines(row.get("translation"))
        if source.strip() and translation.strip():
            pairs[source] = translation
    return pairs


def merge_rows(header, rows, pairs, lang_column="zh_TW"):
    """把 DB 译文合并进现有 CSV；DB 优先，保留其他行与额外列。"""
    if lang_column not in TRANSLATION_COLUMNS:
        raise ValueError(t("不支持的译文列: {lang_column}", lang_column=lang_column))
    header = list(header)
    for col in HEADER:
        if col not in header:
            header.append(col)
    merged = [dict(row) for row in rows]
    index = {}
    for i, row in enumerate(merged):
        key = normalize_newlines(row.get("Original") or row.get("jp") or "")
        if key:
            index[key] = i

    updated = added = unchanged = 0
    for source, translation in pairs.items():
        key = normalize_newlines(source)
        if not key:
            continue
        if key in index:
            row = merged[index[key]]
            if normalize_newlines(row.get(lang_column)) == translation:
                unchanged += 1
            else:
                row[lang_column] = translation
                updated += 1
        else:
            row = dict.fromkeys(header, "")
            row["Change"] = "NEW"
            row["Original"] = source
            row["jp"] = source
            row[lang_column] = translation
            merged.append(row)
            index[key] = len(merged) - 1
            added += 1
    return (
        header,
        merged,
        {"existing": len(rows), "updated": updated, "added": added, "unchanged": unchanged},
    )


def csv_text(header, rows):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([row.get(col, "") for col in header])
    return "\ufeff" + buf.getvalue()


def build_export(project_rows, lang_column="zh_TW"):
    """从项目条目生成可下载的 CSV（不读取游戏目录）。"""
    pairs = translations_from_rows(project_rows)
    header, rows, stats = merge_rows(HEADER, [], pairs, lang_column)
    return csv_text(header, rows), stats


def sync_csv(layout: Layout, project_rows, lang_column="zh_TW", dry_run=False):
    """合并并写入 game_messages.csv；返回预览/写入统计。"""
    pairs = translations_from_rows(project_rows)
    header, existing = read_csv(layout.csv_path)
    if not pairs and not existing:
        raise ValueError(t("数据库里没有已翻译条目，且游戏没有现有 CSV；已拒绝写入空文件"))
    header, merged, stats = merge_rows(header, existing, pairs, lang_column)
    result = {
        "path": str(layout.csv_path),
        "header": header,
        "lang_column": lang_column,
        "dry_run": dry_run,
        **stats,
        "database_translations": len(pairs),
    }
    if dry_run or not pairs:
        return result
    result["backup"] = str(write_csv(layout.csv_path, header, merged) or "")
    return result


def status(layout: Layout):
    header, rows = read_csv(layout.csv_path) if layout.csv_path.is_file() else (list(HEADER), [])
    plugins_js = (
        layout.plugins_js.read_text(encoding="utf-8", errors="replace")
        if layout.plugins_js.is_file()
        else ""
    )
    return {
        "engine": layout.engine,
        "game_dir": str(layout.game),
        "csv_path": str(layout.csv_path),
        "csv_exists": layout.csv_path.is_file(),
        "csv_rows": len(rows),
        "csv_header": header,
        "plugin_installed": layout.plugin_path.is_file(),
        "plugin_path": str(layout.plugin_path),
        "registered": "Hendrix_Localization" in plugins_js,
        "name_window_installed": (
            layout.www / "js" / "plugins" / "Hendrix_NameWindow.js"
        ).is_file(),
    }


def _first_file(*candidates):
    for path in candidates:
        if not path:
            continue
        p = Path(path).expanduser()
        if p.is_file():
            return p
    return None


def find_installer(settings):
    packaged = (
        Path(__file__).resolve().parents[2] / "cheat" / "vendor" / "install_rpgmaker_tools.py"
    )
    return _first_file(
        (settings or {}).get("rpgmaker_installer_path"),
        os.environ.get("GT_RPGMAKER_INSTALLER"),
        packaged,
        WORKSPACE / "tools" / "01-RPGMaker" / "scripts" / "install_rpgmaker_tools.py",
        Path.home() / "softwares" / "install_rpgmaker_tools.py",
    )


def find_plugin(settings):
    return _first_file(
        (settings or {}).get("hendrix_plugin_path"),
        Path.home() / "softwares" / "hendrix" / "Hendrix_Localization.js",
        WORKSPACE / "tools" / "01-RPGMaker" / "scripts" / "hendrix" / "Hendrix_Localization.js",
    )


def find_name_window(settings):
    return _first_file(
        (settings or {}).get("hendrix_name_window_path"),
        Path.home() / "softwares" / "hendrix" / "Hendrix_NameWindow.js",
        WORKSPACE / "tools" / "01-RPGMaker" / "scripts" / "hendrix" / "Hendrix_NameWindow.js",
    )


def build_install_args(layout: Layout, plugin: Path, settings, options):
    options = options or {}
    installer_args = [
        "install-hendrix",
        "--game",
        str(layout.game),
        "--hendrix",
        str(plugin),
        "--lang-column",
        options.get("lang_column") or "zh_TW",
        "--default-language",
        options.get("default_language") or "zh_TW",
    ]
    name_window = find_name_window(settings)
    if options.get("install_name_window", True):
        if name_window:
            installer_args += ["--name-window", str(name_window)]
    else:
        installer_args.append("--no-name-window")
    installer_args += [
        "--partial-matching" if options.get("partial_matching", True) else "--no-partial-matching",
        "--use-cache" if options.get("use_cache", True) else "--no-use-cache",
    ]
    if options.get("force"):
        installer_args.append("--force")
    if options.get("reset_config"):
        installer_args.append("--reset-config")
    if options.get("dry_run"):
        installer_args.append("--dry-run")
    return installer_args


def run_installer(installer: Path, args, timeout=300):
    try:
        proc = subprocess.run(
            [sys.executable, str(installer), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(installer.parent),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "returncode": -1, "log": str(exc)[:2000]}
    log = ((proc.stdout or "") + (proc.stderr or "")).strip()
    return {"ok": proc.returncode == 0, "returncode": proc.returncode, "log": log[-8000:]}


def installer_status(installer: Path, layout: Layout):
    return run_installer(installer, ["check", "--game", str(layout.game)], timeout=120)


def installer_uninstall(installer: Path, layout: Layout, dry_run=False, restore_config=False):
    args = ["uninstall", "--game", str(layout.game)]
    if dry_run:
        args.append("--dry-run")
    if restore_config:
        args.append("--restore-config")
    return run_installer(installer, args, timeout=300)
