"""全局设置：LLM 接口配置、语向、批量参数、自定义提示词；含连通性测试。"""

import time

from fastapi import APIRouter
from pydantic import BaseModel

from backend.i18n import t

from .. import db, secrets
from ..translate.free_web import FallbackChain, fallback_enabled
from ..translate.openai_compat import DEFAULT_SYSTEM_PROMPT, OpenAICompatTranslator

router = APIRouter(prefix="/api/settings", tags=["settings"])


class SettingsBody(BaseModel):
    settings: dict


def _public_settings() -> dict:
    cfg = db.get_settings()
    key = cfg.pop("llm_api_key", "")
    cfg["llm_api_key_set"] = bool(key)
    cfg["llm_api_key_masked"] = secrets.mask_secret(key) if key else ""
    cfg["secret_storage"] = secrets.storage_backend()
    cfg["default_system_prompt"] = DEFAULT_SYSTEM_PROMPT
    cfg["config_path"] = str(db.CONFIG_PATH)
    return cfg


@router.get("")
def get_settings():
    return _public_settings()


@router.put("")
def put_settings(body: SettingsBody):
    payload = dict(body.settings or {})
    raw_key = payload.pop("llm_api_key", None)
    clear_key = bool(payload.pop("clear_llm_api_key", False))
    db.save_settings(payload)
    if clear_key:
        secrets.delete_secret("llm_api_key")
    elif isinstance(raw_key, str) and raw_key.strip():
        secrets.set_secret("llm_api_key", raw_key.strip())
    return _public_settings()


@router.post("/test")
def test_settings(body: SettingsBody | None = None):
    """用一句样例文本实测 LLM 连通性；body 可携带未保存的表单值"""
    cfg = db.get_settings()
    if body and body.settings:
        payload = dict(body.settings)
        raw_key = payload.get("llm_api_key")
        if isinstance(raw_key, str) and not raw_key.strip():
            payload.pop("llm_api_key", None)
        cfg.update({k: v for k, v in payload.items() if v is not None})
    if not (cfg.get("llm_base_url") and cfg.get("llm_model")):
        return {"ok": False, "error": t("未配置 llm_base_url / llm_model")}
    t0 = time.time()
    try:
        tr = OpenAICompatTranslator(
            base_url=cfg["llm_base_url"],
            api_key=cfg.get("llm_api_key", ""),
            model=cfg["llm_model"],
            temperature=float(cfg.get("llm_temperature") or 0.3),
            system_prompt=cfg.get("system_prompt") or None,
            src_lang=cfg.get("src_lang", "日语"),
            tgt_lang=cfg.get("tgt_lang", "简体中文"),
            timeout=60,
        )
        result = tr.translate_batch([(1, "こんにちは、世界！")])
        return {"ok": True, "latency_ms": int((time.time() - t0) * 1000), "sample": result.get(1)}
    except Exception as exc:
        return {"ok": False, "latency_ms": int((time.time() - t0) * 1000), "error": str(exc)[:500]}


@router.post("/test-fallback")
def test_fallback(body: SettingsBody | None = None):
    """用一句样例文本逐家测试免费接口；不写库。"""
    cfg = db.get_settings()
    if body and body.settings:
        cfg.update({k: v for k, v in body.settings.items() if v is not None})
    if not fallback_enabled(cfg):
        return {"ok": False, "error": t("免费接口降级已关闭"), "results": []}
    chain = FallbackChain(names=cfg.get("fallback_providers"))
    results = chain.probe(
        "こんにちは、世界！", cfg.get("src_lang", "日语"), cfg.get("tgt_lang", "简体中文")
    )
    return {"ok": any(r["ok"] for r in results), "results": results}
