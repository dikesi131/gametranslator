"""RPG Maker MV/MZ Translator Cheat UI（Cheat UI 增强版）管理。

默认使用仓库内置的 `bundled/cheat`（基于 MIT 许可的 Cheat UI v1.14.1 增强版）；
设置项 `cheat_package_path` / 环境变量 `GT_CHEAT_PACKAGE` 可覆盖为外部源包。
实际文件修改复用 `tools/01-RPGMaker/scripts/install_rpgmaker_tools.py`。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from backend.i18n import t

from ..engines.rpgmaker import hendrix

CHEAT_MARKER = "cheat/init/import.js"
BACKUP_SUFFIX = ".bak-telegames"
BUNDLED_DIR = Path(__file__).resolve().parent / "bundled"
BUNDLED_CHEAT_DIR = BUNDLED_DIR / "cheat"
ENHANCEMENT_VERSION = "1.0.0"
UPSTREAM_VERSION = "1.14.1"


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
        raise ValueError(t("版本文件无法解析: {path} ({exc})", path=path, exc=exc)) from exc
    if not isinstance(data, dict):
        raise ValueError(t("版本文件格式错误: {path}", path=path))
    return data


def _package_info(package: Path, engine: str) -> dict:
    package = Path(package).expanduser().resolve()
    if not package.is_dir():
        raise ValueError(t("Cheat UI 源包目录不存在: {package}", package=package))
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
        raise ValueError(t("不支持的 RPG Maker 引擎: {engine}", engine=engine))
    cheat_dir = next((p for p in cheat_candidates if p.is_dir()), None)
    version_file = next((p for p in version_candidates if p.is_file()), None)
    if cheat_dir is None or version_file is None:
        raise ValueError(
            t(
                "{package} 不包含 {engine_key} 版 Cheat UI（期望 mv/www/cheat 或 mz/cheat）",
                package=package,
                engine_key=engine_key,
            )
        )
    if not (cheat_dir / "init" / "import.js").is_file():
        raise ValueError(t("Cheat UI 包缺少 init/import.js: {cheat_dir}", cheat_dir=cheat_dir))
    info = _read_version_json(version_file)
    version = str(info.get("version") or "").strip()
    if not version:
        raise ValueError(
            t("Cheat UI 版本文件缺少 version: {version_file}", version_file=version_file)
        )
    return {
        "package_dir": package,
        "cheat_dir": cheat_dir,
        "version_file": version_file,
        "version": version,
        "engine": str(info.get("engine") or engine_key),
        "edition": str(info.get("edition") or ""),
        "flavor": str(info.get("flavor") or "upstream"),
        "enhancement_version": str(info.get("enhancement_version") or ""),
        "upstream_version": str(info.get("upstream_version") or version),
        "bundled": False,
        "signature": _dir_signature(cheat_dir),
        "version_sha256": hashlib.sha256(version_file.read_bytes()).hexdigest(),
    }


def _bundled_package_info(engine: str) -> dict:
    engine_key = engine.upper()
    if engine_key not in ("MV", "MZ"):
        raise ValueError(t("不支持的 RPG Maker 引擎: {engine}", engine=engine))
    if not (BUNDLED_CHEAT_DIR / "init" / "import.js").is_file():
        raise ValueError(
            t(
                "内置增强版 Cheat UI 资产缺失: {BUNDLED_CHEAT_DIR}",
                BUNDLED_CHEAT_DIR=BUNDLED_CHEAT_DIR,
            )
        )
    version_file = BUNDLED_DIR / f"version-{engine_key.lower()}.json.tmpl"
    if not version_file.is_file():
        raise ValueError(t("内置增强版版本模板缺失: {version_file}", version_file=version_file))
    info = _read_version_json(version_file)
    version = str(info.get("version") or UPSTREAM_VERSION)
    return {
        "package_dir": None,
        "cheat_dir": BUNDLED_CHEAT_DIR,
        "version_file": version_file,
        "version": version,
        "engine": str(info.get("engine") or engine_key),
        "edition": str(info.get("edition") or "offline"),
        "flavor": str(info.get("flavor") or "translator"),
        "enhancement_version": str(info.get("enhancement_version") or ENHANCEMENT_VERSION),
        "upstream_version": str(info.get("upstream_version") or version),
        "bundled": True,
        "signature": _dir_signature(BUNDLED_CHEAT_DIR),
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
    """返回 (package_dir, info, error)。

    未显式配置外部源包时优先使用仓库内置的 Translator 增强版；
    显式配置时使用外部源包（便于测试或自定义构建）。
    """
    explicit = ((settings or {}).get("cheat_package_path") or "").strip()
    if not explicit:
        explicit = os.environ.get("GT_CHEAT_PACKAGE", "").strip()
    if not explicit:
        try:
            info = _bundled_package_info(engine)
            return None, info, ""
        except ValueError as exc:
            bundled_error = str(exc)
        candidates = _candidate_packages(settings)[0]
    else:
        bundled_error = ""
        candidates = [Path(explicit).expanduser()]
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
        # 返回解析后的路径：macOS 临时目录 /var → /private/var 会让下游字符串比较失配
        return package.resolve(), info, ""
    if explicit:
        return None, None, errors[0] if errors else "未找到 Cheat UI 源包"
    if bundled_error:
        return None, None, bundled_error
    if errors:
        return None, None, errors[-1]
    return None, None, "未找到可用的 Cheat UI 增强包或本地源包"


def _materialize_bundled_package(stage_root: Path, engine: str, info: dict) -> Path:
    """把共享的 bundled/cheat 树组装成安装器可识别的 MV/MZ 包目录。"""
    package = stage_root / "rpg-cheat-ui-translator"
    engine_key = engine.upper()
    dest = package / "mv" / "www" if engine_key == "MV" else package / "mz"
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copytree(info["cheat_dir"], dest / "cheat")
    shutil.copy2(info["version_file"], dest / "cheat-version-description.json")
    return package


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
    package_flavor = package_info["flavor"] if package_info else ""
    package_enhancement = package_info["enhancement_version"] if package_info else ""
    package_upstream = package_info["upstream_version"] if package_info else ""
    installed_flavor = str(installed_meta.get("flavor") or "")
    installed_enhancement = str(installed_meta.get("enhancement_version") or "")
    update_available = False
    if installed_version and package_version:
        upgrade_to_enhanced = (
            package_flavor == "translator"
            and installed_flavor != "translator"
            and _version_key(package_version) >= _version_key(installed_version)
        )
        newer_version = _version_key(package_version) > _version_key(installed_version)
        newer_enhancement = (
            package_flavor == "translator"
            and installed_flavor == "translator"
            and _version_key(package_enhancement) > _version_key(installed_enhancement)
        )
        update_available = upgrade_to_enhanced or newer_version or newer_enhancement
    needs_update = bool(
        package_info is not None and not (dir_match and version_match and main_loaded)
    )
    installer = hendrix.find_installer(settings)
    backup_dir = cheat_dir.with_name(cheat_dir.name + BACKUP_SUFFIX)
    package_label = (
        "内置 Translator 增强版"
        if package_info and package_info.get("bundled")
        else (str(package) if package else "")
    )
    return {
        "engine": engine,
        "supported": True,
        "installed": installed,
        "main_js_loaded": main_loaded,
        "cheat_dir_exists": cheat_dir_exists,
        "version_file_exists": version_exists,
        "installed_version": installed_version,
        "installed_meta": installed_meta,
        "installed_flavor": installed_flavor or ("upstream" if installed_version else ""),
        "installed_enhancement_version": installed_enhancement,
        "package_path": package_label,
        "package_version": package_version,
        "package_edition": package_info["edition"] if package_info else "",
        "package_flavor": package_flavor,
        "package_enhancement_version": package_enhancement,
        "package_upstream_version": package_upstream,
        "package_bundled": bool(package_info.get("bundled")) if package_info else False,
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
        raise ValueError(t("找不到 RPG Maker 工具安装器，请在设置中填写路径"))
    return installer


def install_cheat(game_dir, settings, dry_run=False, force=False) -> dict:
    layout = hendrix.detect_layout(game_dir)
    installer = _require_installer(settings)
    package, info, error = discover_cheat_package(settings, layout.engine)
    if info is None:
        raise ValueError(error or "未找到 Cheat UI 增强包")
    stage_ctx = tempfile.TemporaryDirectory(prefix="gt-cheat-pkg-")
    try:
        install_package = package
        if info.get("bundled"):
            install_package = _materialize_bundled_package(
                Path(stage_ctx.name), layout.engine, info
            )
        args = [
            "install-cheat",
            "--game",
            str(layout.game),
            "--cheat-package",
            str(install_package),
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
            msg = "Cheat UI 未更新到目标版本"
            if status["requires_force"]:
                msg += "（已有不同版本，请勾选强制替换 / 使用 --force）"
            result["log"] = (result.get("log") or "").rstrip() + "\n[ERROR] " + msg
    finally:
        stage_ctx.cleanup()
    result.update(
        {
            "dry_run": dry_run,
            "installer": str(installer),
            "package": ("内置 Translator 增强版" if info.get("bundled") else str(package)),
            "package_flavor": info.get("flavor") or "",
            "package_enhancement_version": info.get("enhancement_version") or "",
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
