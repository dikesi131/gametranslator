"""项目管理：创建（自动识别引擎）、提取入库、回填、导出。"""

import csv
import io
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from .. import db, engines
from ..engines.rpgmaker import hendrix

router = APIRouter(prefix="/api/projects", tags=["projects"])


class ProjectCreate(BaseModel):
    name: str = ""
    game_dir: str


class InjectReq(BaseModel):
    mode: str = "patch"  # patch=改动文件写到 out_dir；game=直接覆盖游戏目录
    out_dir: str | None = None
    options: dict | None = None  # 引擎特定选项（如 Unity: formats/font_ttf/font_names/lang）


def _stats(pid):
    return db.query_one(
        """
        SELECT COUNT(*) AS total,
               COALESCE(SUM(translation != ''), 0) AS translated,
               COALESCE(SUM(status='mt'), 0)       AS mt,
               COALESCE(SUM(status='done'), 0)     AS done,
               COALESCE(SUM(status='reviewed'), 0) AS reviewed,
               COALESCE(SUM(LENGTH(source)), 0)    AS src_chars,
               COALESCE(SUM(CASE WHEN translation != '' THEN LENGTH(source) ELSE 0 END), 0) AS done_chars
        FROM entries WHERE project_id=?""",
        (pid,),
    )


def _project_dict(pid):
    p = db.query_one("SELECT * FROM projects WHERE id=?", (pid,))
    if not p:
        raise HTTPException(404, "项目不存在")
    p["meta"] = json.loads(p.get("meta") or "{}")
    p["stats"] = _stats(pid)
    return p


@router.get("")
def list_projects():
    rows = db.query("SELECT * FROM projects ORDER BY id DESC")
    for r in rows:
        r["meta"] = json.loads(r.get("meta") or "{}")
        r["stats"] = _stats(r["id"])
    return rows


@router.post("")
def create_project(req: ProjectCreate):
    game_dir = Path(req.game_dir.strip().strip('"'))
    if not game_dir.is_dir():
        raise HTTPException(400, f"目录不存在: {game_dir}")
    eid, _ = engines.detect_engine(game_dir)
    if eid is None:
        raise HTTPException(
            400,
            "无法识别引擎：目前支持 RPG Maker MV/MZ（data/System.json 或 www/data/System.json）、"
            "Pixel Game Maker MV（Resources/data/project.json）、Unity（UnityPlayer.dll + *_Data）"
            "、TyranoScript（*_tyrano_data.sav / tyrano/ + data/scenario / app.asar 内 tyrano 树）"
            "与 Godot（未加密 .pck，含 Tyrano .ks / JSON）",
        )
    name = req.name.strip() or game_dir.name
    db.execute(
        "INSERT INTO projects(name,game_dir,engine,meta,created_at,updated_at) VALUES(?,?,?,?,?,?)",
        (name, str(game_dir), eid, "{}", db.now(), db.now()),
    )
    pid = db.query_one("SELECT last_insert_rowid() AS id")["id"]
    return _project_dict(pid)


@router.get("/{pid}")
def get_project(pid: int):
    return _project_dict(pid)


@router.delete("/{pid}")
def delete_project(pid: int):
    db.execute("DELETE FROM projects WHERE id=?", (pid,))
    return {"ok": True}


@router.post("/{pid}/extract")
def extract(pid: int):
    p = _project_dict(pid)
    adapter = engines.get_adapter(p["engine"])
    try:
        entries, meta = adapter.extract(p["game_dir"], options={"settings": db.get_settings()})
    except Exception as exc:
        raise HTTPException(400, f"提取失败: {exc}") from exc
    before = db.query_one("SELECT COUNT(*) AS c FROM entries WHERE project_id=?", (pid,))["c"]
    ts = db.now()
    db.executemany(
        """INSERT INTO entries(project_id,kind,file,json_path,context,source,status,updated_at)
           VALUES(?,?,?,?,?,?,'new',?)
           ON CONFLICT(project_id,file,json_path,kind) DO UPDATE SET
             source=excluded.source, context=excluded.context, updated_at=excluded.updated_at""",
        [
            (
                pid,
                e["kind"],
                e["file"],
                e["json_path"],
                json.dumps(e["context"], ensure_ascii=False),
                e["source"],
                ts,
            )
            for e in entries
        ],
    )
    db.execute(
        "UPDATE projects SET meta=?, updated_at=? WHERE id=?",
        (json.dumps(meta, ensure_ascii=False), ts, pid),
    )
    after = db.query_one("SELECT COUNT(*) AS c FROM entries WHERE project_id=?", (pid,))["c"]
    new = after - before
    return {
        "extracted": len(entries),
        "new": new,
        "updated_existing": len(entries) - new,
        "meta": meta,
        "stats": _stats(pid),
    }


@router.post("/{pid}/inject")
def inject(pid: int, req: InjectReq):
    p = _project_dict(pid)
    adapter = engines.get_adapter(p["engine"])
    rows = db.query(
        """SELECT kind,file,json_path,source,translation FROM entries
                       WHERE project_id=? AND translation!=''""",
        (pid,),
    )
    if not rows:
        raise HTTPException(400, "没有任何已翻译条目，无法回填")
    game_dir = Path(p["game_dir"])
    try:
        if req.mode == "game":
            result = adapter.inject(game_dir, rows, mode="game", options=req.options)
        else:
            out = (
                Path(req.out_dir.strip())
                if req.out_dir
                else game_dir.parent / "translated" / p["name"]
            )
            result = adapter.inject(game_dir, rows, out_dir=out, mode="patch", options=req.options)
    except Exception as exc:
        raise HTTPException(400, f"回填失败: {exc}") from exc
    return result


@router.get("/{pid}/export")
def export(pid: int, format: str = "json", lang_column: str = "zh_TW"):
    _project_dict(pid)
    rows = db.query(
        """SELECT kind,file,json_path,context,source,translation,status
                       FROM entries WHERE project_id=? ORDER BY id""",
        (pid,),
    )
    for r in rows:
        r["context"] = json.loads(r["context"] or "{}")
    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(
            ["id", "kind", "file", "json_path", "context", "source", "translation", "status"]
        )
        for i, r in enumerate(rows, 1):
            w.writerow(
                [
                    i,
                    r["kind"],
                    r["file"],
                    r["json_path"],
                    json.dumps(r["context"], ensure_ascii=False),
                    r["source"],
                    r["translation"],
                    r["status"],
                ]
            )
        return Response(
            content="\ufeff" + buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="project_{pid}.csv"'},
        )
    if format == "mtool":
        # MTool 翻译缓存格式：{"原文": "译文", ...}；只含已有译文的条目，相同原文去重
        pairs = {}
        for r in rows:
            if r["translation"].strip():
                pairs[r["source"]] = r["translation"]
        return Response(
            content=json.dumps(pairs, ensure_ascii=False, indent=2),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="project_{pid}_mtool.json"'},
        )
    if format == "hendrix":
        project = _project_dict(pid)
        if not project["engine"].startswith("rpgmaker-"):
            raise HTTPException(400, "Hendrix CSV 仅支持 RPG Maker MV/MZ 项目")
        if lang_column not in hendrix.TRANSLATION_COLUMNS:
            raise HTTPException(400, f"不支持的译文列: {lang_column}")
        content, _ = hendrix.build_export(rows, lang_column)
        return Response(
            content=content,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="project_{pid}_game_messages.csv"'
            },
        )
    return {"project_id": pid, "count": len(rows), "entries": rows}
