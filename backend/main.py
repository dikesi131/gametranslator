"""FastAPI 应用入口：注册路由 + 托管前端构建产物。"""

import io
import sys
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, db, i18n, local_auth, paths
from .api import (
    bootstrap,
    cheat,
    diagnostics,
    entries,
    fs,
    glossary,
    imports,
    inventory,
    media,
    names,
    projects,
    qa,
    runtime,
    tasks,
    translate,
)
from .api import settings as settings_api
from .i18n import t

# reload 模式下 uvicorn 直接 import 本模块（绕过 run.py），lifespan 里的中文 print 同样需要 utf-8
for _stream in (sys.stdout, sys.stderr):
    if isinstance(_stream, io.TextIOWrapper):
        _stream.reconfigure(encoding="utf-8", errors="replace")


@asynccontextmanager
async def lifespan(app):
    from . import logging_config

    moved = paths.migrate_legacy_layout()
    if moved:
        print(f"[paths] 已迁移旧版数据 {len(moved)} 项")
    logging_config.setup_logging()
    db.init_db()
    from . import logging_config as _logging

    _logging.get_logger().info("application started version=%s", __version__)
    restored = db.seed_settings_from_file()
    if restored:
        print(f"[settings] 已从 config.json 恢复 {restored} 项设置")
    yield
    try:
        from . import inject_ops

        inject_ops.cleanup_previews()
    except Exception:
        pass


app = FastAPI(title="GameTranslator", version=__version__, lifespan=lifespan)

# 本地单用户工具：只允许本地开发前端来源，不再使用通配符
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:8765",
        "http://localhost:8765",
    ],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-GT-Token", "X-GT-Locale", "Accept-Language"],
)


@app.middleware("http")
async def local_guard(request: Request, call_next):
    """只允许本机 Host，并校验本地启动 token（/api/health 除外）。"""
    # 先定语言：早退的 400/401 也要按请求语言返回；contextvar 会随 anyio 线程池传到同步路由
    locale_token = i18n.set_locale(request.headers.get("x-gt-locale"))
    try:
        host = (urlsplit("//" + request.headers.get("host", "")).hostname or "").lower()
        if host not in {"127.0.0.1", "localhost", "::1"}:
            return JSONResponse({"detail": t("拒绝非本机 Host 访问")}, status_code=400)
        if (
            local_auth.auth_enabled()
            and request.url.path.startswith("/api/")
            and request.url.path != "/api/health"
        ):
            token = request.headers.get("x-gt-token") or ""
            if not local_auth.token_matches(token):
                return JSONResponse({"detail": t("缺少或无效的本地访问令牌")}, status_code=401)
        return await call_next(request)
    finally:
        i18n.reset_locale(locale_token)


app.include_router(projects.router)
app.include_router(runtime.router)
app.include_router(cheat.router)
app.include_router(names.router)
app.include_router(imports.router)
app.include_router(inventory.router)
app.include_router(entries.router)
app.include_router(fs.router)
app.include_router(glossary.router)
app.include_router(translate.router)
app.include_router(media.router)
app.include_router(settings_api.router)
app.include_router(bootstrap.router)
app.include_router(qa.router)
app.include_router(tasks.router)
app.include_router(diagnostics.router)


@app.get("/api/health")
def health():
    return {"ok": True, "version": app.version}


# 前端构建产物（frontend/dist 存在时托管，单进程即可使用）
_dist = paths.resource_path("frontend", "dist")
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=str(_dist), html=True), name="static")
