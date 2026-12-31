"""引擎适配器注册表。"""

from backend.i18n import t

from .base import EngineAdapter
from .godot.adapter import GodotAdapter
from .pgmmv.adapter import PgmmvAdapter
from .rpgmaker.mv_mz import RpgMakerMvMzAdapter
from .tyrano.adapter import TyranoAdapter
from .unity.adapter import UnityAdapter

ADAPTERS = [RpgMakerMvMzAdapter, PgmmvAdapter, UnityAdapter, TyranoAdapter, GodotAdapter]


def detect_engine(game_dir):
    """自动识别引擎 → (engine_id, adapter)；未识别返回 (None, None)"""
    for cls in ADAPTERS:
        eid = cls.detect(game_dir)
        if eid:
            return eid, cls()
    return None, None


def get_adapter(engine_id):
    for cls in ADAPTERS:
        if engine_id in cls.ids:
            return cls()
    raise ValueError(t("未知引擎: {engine_id}", engine_id=engine_id))


__all__ = ["ADAPTERS", "EngineAdapter", "detect_engine", "get_adapter"]
