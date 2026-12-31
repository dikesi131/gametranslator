"""RPG Maker MV/MZ Cheat UI 管理：状态检测 + 调用本地安装器安装/升级/卸载。

Cheat UI 本体不打包进仓库，只从本机 `~/softwares/rpg-cheat-ui-*` 或设置路径读取；
实际文件修改复用 `tools/01-RPGMaker/scripts/install_rpgmaker_tools.py`。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from ..engines.rpgmaker import hendrix

CHEAT_MARKER = "cheat/init/import.js"
BACKUP_SUFFIX = ".bak-telegames"


def _version_key(version: str):
    return tuple(int(x) for x in re.findall(r"\d+", str(version or "")))


def _dir_signature(root: Path) -> str:
    h = hashlib.sha256()
    for fp in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = fp.relative_to(root).as_posix()
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(hashlib.sha256(fp.read_bytes()).digest())
    return h.hexdigest()


def _read_version_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"版本文件无法解析: {path} ({exc})") from exc
    if not isinstance(data, dict):
        raise ValueError(f"版本文件格式错误: {path}")
    return data


def _package_info(package: Path, engine: str) -> dict:
    package = Path(package).expanduser().resolve()
    if not package.is_dir():
        raise ValueError(f"Cheat UI 源包目录不存在: {package}")
    engine_key = engine.upper()
    if engine_key == "MV":
        cheat_candidates = [package / "mv" / "www" / "cheat", package / "mv" / "cheat"]
        version_candidates = [
            package / "mv" / "www" / "cheat-version-description.json",
            package / "mv" / "cheat-version-description.json",
        ]
    elif engine_key == "MZ":
        cheat_candidates = [package / "mz" / "cheat", package / "cheat"]
        version_candidates = [
            package / "mz" / "cheat-version-description.json",
            package / "cheat-version-description.json",
        ]
    else:
        raise ValueError(f"不支持的 RPG Maker 引擎: {engine}")
    cheat_dir = next((p for p in cheat_candidates if p.is_dir()), None)
    version_file = next((p for p in version_candidates if p.is_file()), None)
    if cheat_dir is None or version_file is None:
        raise ValueError(
            f"{package} 不包含 {engine_key} 版 Cheat UI（期望 mv/www/cheat 或 mz/cheat）"
        )
    if not (cheat_dir / "init" / "import.js").is_file():
        raise ValueError(f"Cheat UI 包缺少 init/import.js: {cheat_dir}")
    info = _read_version_json(version_file)
    version = str(info.get("version") or "").strip()
    if not version:
        raise ValueError(f"Cheat UI 版本文件缺少 version: {version_file}")
    return {
        "package_dir": package,
        "cheat_dir": cheat_dir,
        "version_file": version_file,
        "version": version,
        "engine": str(info.get("engine") or engine_key),
        "edition": str(info.get("edition") or ""),
        "signature": _dir_signature(cheat_dir),
        "version_sha256": hashlib.sha256(version_file.read_bytes()).hexdigest(),
    }


def _candidate_packages(settings) -> tuple[list[Path], bool]:
    explicit = ((settings or {}).get("cheat_package_path") or "").strip()
    if not explicit:
        explicit = os.environ.get("GT_CHEAT_PACKAGE", "").strip()
    if explicit:
        return [Path(explicit).expanduser()], True
    soft = Path.home() / "softwares"
    if not soft.is_dir():
        return [], False
    dirs = [p for p in soft.glob("rpg-cheat-ui-*") if p.is_dir()]
    return sorted(set(dirs)), False


def discover_cheat_package(settings, engine: str):
    """返回 (package_dir, info, error)。优先设置路径，否则选版本最高的本地包。"""
    candidates, explicit = _candidate_packages(settings)
    valid = []
    errors = []
    for package in candidates:
        try:
            info = _package_info(package, engine)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        valid.append((_version_key(info["version"]), package, info))
    if valid:
        valid.sort(key=lambda item: (item[0], str(item[1])))
        _, package, info = valid[-1]
        return package, info, ""
    if explicit:
        return None, None, errors[0] if errors else "未找到 Cheat UI 源包"
    if errors:
        return None, None, errors[-1]
    return None, None, "未找到本机 Cheat UI 源包（~/softwares/rpg-cheat-ui-*）"


def cheat_status(game_dir, settings) -> dict:
    layout = hendrix.detect_layout(game_dir)
    engine = layout.engine
    main_js = layout.www / "js" / "main.js"
    cheat_dir = layout.www / "cheat"
    cheat_version = layout.www / "cheat-version-description.json"
    main_text = ""
    if main_js.is_file():
        try:
            main_text = main_js.read_text(encoding="utf-8")
        except OSError:
            main_text = ""
    main_loaded = CHEAT_MARKER in main_text
    cheat_dir_exists = cheat_dir.is_dir()
    version_exists = cheat_version.is_file()
    installed_version = ""
    installed_meta = {}
    if version_exists:
        try:
            installed_meta = _read_version_json(cheat_version)
            installed_version = str(installed_meta.get("version") or "")
        except ValueError:
            installed_version = ""
    installed = bool(cheat_dir_exists and version_exists and main_loaded)

    package, package_info, package_error = discover_cheat_package(settings, engine)
    dir_match = False
    version_match = False
    if package_info is not None and cheat_dir_exists:
        try:
            dir_match = _dir_signature(cheat_dir) == package_info["signature"]
        except OSError:
            dir_match = False
    if package_info is not None and version_exists:
        try:
            version_match = (
                hashlib.sha256(cheat_version.read_bytes()).hexdigest()
                == package_info["version_sha256"]
            )
        except OSError:
            version_match = False

    package_version = package_info["version"] if package_info else ""
    update_available = bool(
        installed_version
        and package_version
        and _version_key(package_version) > _version_key(installed_version)
    )
    needs_update = bool(
        package_info is not None and not (dir_match and version_match and main_loaded)
    )
    installer = hendrix.find_installer(settings)
    backup_dir = cheat_dir.with_name(cheat_dir.name + BACKUP_SUFFIX)
    return {
        "engine": engine,
        "supported": True,
        "installed": installed,
        "main_js_loaded": main_loaded,
        "cheat_dir_exists": cheat_dir_exists,
        "version_file_exists": version_exists,
        "installed_version": installed_version,
        "installed_meta": installed_meta,
        "package_path": str(package) if package else "",
        "package_version": package_version,
        "package_edition": package_info["edition"] if package_info else "",
        "package_available": package_info is not None,
        "package_error": package_error,
        "dir_match": dir_match,
        "version_match": version_match,
        "update_available": update_available,
        "needs_update": needs_update,
        "requires_force": bool(package_info is not None and not (dir_match and version_match)),
        "backup_exists": backup_dir.is_dir(),
        "backup_path": str(backup_dir),
        "installer_path": str(installer) if installer else "",
        "installer_available": installer is not None,
        "main_js_path": str(main_js),
        "cheat_dir": str(cheat_dir),
        "version_file": str(cheat_version),
        "cheat_settings_dir": str(layout.www / "cheat-settings"),
    }


def _require_installer(settings):
    installer = hendrix.find_installer(settings)
    if installer is None:
        raise ValueError("找不到 RPG Maker 工具安装器，请在设置中填写路径")
    return installer


def install_cheat(game_dir, settings, dry_run=False, force=False) -> dict:
    layout = hendrix.detect_layout(game_dir)
    installer = _require_installer(settings)
    package, _info, error = discover_cheat_package(settings, layout.engine)
    if package is None:
        raise ValueError(error or "未找到 Cheat UI 本地源包")
    args = [
        "install-cheat",
        "--game",
        str(layout.game),
        "--cheat-package",
        str(package),
    ]
    if dry_run:
        args.append("--dry-run")
    if force:
        args.append("--force")
    result = hendrix.run_installer(installer, args, timeout=120)
    status = cheat_status(layout.game, settings)
    if (
        result["ok"]
        and not dry_run
        and not (status["main_js_loaded"] and status["dir_match"] and status["version_match"])
    ):
        result["ok"] = False
        result["needs_force"] = status["requires_force"]
        msg = "Cheat UI 未更新到本地源包版本"
        if status["requires_force"]:
            msg += "（已有不同版本，请勾选强制替换 / 使用 --force）"
        result["log"] = (result.get("log") or "").rstrip() + "\n[ERROR] " + msg
    result.update(
        {
            "dry_run": dry_run,
            "installer": str(installer),
            "package": str(package),
            "status": status,
        }
    )
    return result


def uninstall_cheat(game_dir, settings, dry_run=False, force=False) -> dict:
    layout = hendrix.detect_layout(game_dir)
    installer = _require_installer(settings)
    args = ["uninstall-cheat", "--game", str(layout.game)]
    if dry_run:
        args.append("--dry-run")
    if force:
        args.append("--force")
    result = hendrix.run_installer(installer, args, timeout=120)
    status = cheat_status(layout.game, settings)
    if (
        result["ok"]
        and not dry_run
        and (
            status["main_js_loaded"] or status["cheat_dir_exists"] or status["version_file_exists"]
        )
    ):
        result["ok"] = False
        result["log"] = (
            result.get("log") or ""
        ).rstrip() + "\n[ERROR] Cheat UI 未完全卸载，可尝试勾选强制清理 / 使用 --force"
    result.update(
        {
            "dry_run": dry_run,
            "installer": str(installer),
            "status": status,
        }
    )
    return result
