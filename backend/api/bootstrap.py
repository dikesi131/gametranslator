"""首次启动状态、外部工具检测与向导完成接口。"""

from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from backend.i18n import t

from .. import __version__, db, paths, secrets
from ..cheat import rpgmaker as cheat_rpgmaker
from ..engines.rpgmaker import hendrix
from ..engines.unity import adapter as unity_adapter

router = APIRouter(prefix="/api", tags=["bootstrap"])

ONBOARDING_VERSION = "1"


def _tool_entry(path: Path | None, hint: str = "") -> dict:
    if path is None:
        return {"available": False, "path": "", "hint": hint}
    return {"available": bool(Path(path).is_file()), "path": str(path), "hint": hint}


def detect_tools(settings: dict | None = None) -> dict:
    settings = settings or db.get_settings()

    def safe(fn):
        try:
            return fn()
        except Exception:
            return None

    assetstudio = safe(lambda: unity_adapter.find_assetstudio_cli(settings))
    il2cpp = safe(lambda: unity_adapter.find_il2cpp_dumper(settings))
    runtime = (settings.get("il2cpp_dumper_runtime") or "").strip()
    dotnet_path = runtime or shutil.which("dotnet") or ""
    installer = safe(lambda: hendrix.find_installer(settings))
    plugin = safe(lambda: hendrix.find_plugin(settings))
    name_window = safe(lambda: hendrix.find_name_window(settings))
    cheat_ok = bool((cheat_rpgmaker.BUNDLED_CHEAT_DIR / "init" / "import.js").is_file())
    return {
        "assetstudio": _tool_entry(assetstudio, t("Unity 文本/资源提取依赖 AssetStudioMod CLI")),
        "il2cpp_dumper": _tool_entry(il2cpp, t("IL2CPP 静态提取依赖 Il2CppDumper")),
        "dotnet": {
            "available": bool(
                dotnet_path and (Path(dotnet_path).is_file() or shutil.which(dotnet_path))
            ),
            "path": dotnet_path,
            "hint": t("运行 .dll 版 Il2CppDumper 时需要"),
        },
        "rpgmaker_installer": _tool_entry(installer, t("RPG Maker 运行时汉化/Cheat UI 安装器")),
        "hendrix_plugin": _tool_entry(plugin, t("付费插件，仅读取本机路径，不随软件分发")),
        "hendrix_name_window": _tool_entry(name_window, t("可选名字窗口插件")),
        "cheat_ui_bundled": {
            "available": cheat_ok,
            "path": str(cheat_rpgmaker.BUNDLED_CHEAT_DIR),
            "hint": t("内置 Translator Cheat UI 增强版"),
        },
    }


def bootstrap_status() -> dict:
    cfg = db.get_settings()
    onboarding = str(cfg.get("onboarding_version") or "0")
    return {
        "first_run": onboarding != ONBOARDING_VERSION,
        "onboarding_version": ONBOARDING_VERSION,
        "app_version": __version__,
        "data_dir": str(paths.data_root()),
        "config_path": str(db.CONFIG_PATH),
        "secret_storage": secrets.storage_backend(),
        "llm_configured": bool(cfg.get("llm_base_url") and cfg.get("llm_model")),
        "external_tools": detect_tools(cfg),
    }


@router.get("/bootstrap/status")
def get_bootstrap_status():
    return bootstrap_status()


class CompleteReq(BaseModel):
    onboarding_version: str | None = None


@router.post("/bootstrap/complete")
def complete_bootstrap(req: CompleteReq | None = None):
    version = req.onboarding_version if req and req.onboarding_version else ONBOARDING_VERSION
    db.save_settings({"onboarding_version": str(version)})
    return {"ok": True, "onboarding_version": str(version)}


@router.get("/system/tools")
def system_tools():
    cfg = db.get_settings()
    return {
        "tools": detect_tools(cfg),
        "settings": {
            "assetstudio_cli_path": cfg.get("assetstudio_cli_path", ""),
            "il2cpp_dumper_path": cfg.get("il2cpp_dumper_path", ""),
            "il2cpp_dumper_runtime": cfg.get("il2cpp_dumper_runtime", ""),
            "rpgmaker_installer_path": cfg.get("rpgmaker_installer_path", ""),
        },
    }
