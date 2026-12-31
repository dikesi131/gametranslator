"""FastAPI 应用入口：注册路由 + 托管前端构建产物。"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import db
from .api import (
    cheat,
    entries,
    fs,
    glossary,
    imports,
    inventory,
    media,
    names,
    projects,
    runtime,
    translate,
)
from .api import settings as settings_api


@asynccontextmanager
async def lifespan(app):
    db.init_db()
    restored = db.seed_settings_from_file()
    if restored:
        print(f"[settings] 已从 config.json 恢复 {restored} 项设置")
    yield


app = FastAPI(title="GameTranslator", version="0.1.0", lifespan=lifespan)

# 本地单用户工具；开发模式下 vite dev server 跨域访问需要
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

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


@app.get("/api/health")
def health():
    return {"ok": True, "version": app.version}


# 前端构建产物（frontend/dist 存在时托管，单进程即可使用）
_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=str(_dist), html=True), name="static")
