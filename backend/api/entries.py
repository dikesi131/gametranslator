"""条目浏览、筛选、单条/批量编辑、统计。"""

import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import db

router = APIRouter(prefix="/api", tags=["entries"])

VALID_STATUS = ("new", "mt", "done", "reviewed")


def _build_filter(pid, kind=None, file=None, status=None, q=None, translated=None):
    where = ["project_id=?"]
    args = [pid]
    if kind:
        where.append("kind=?")
        args.append(kind)
    if file:
        where.append("file=?")
        args.append(file)
    if status:
        where.append("status=?")
        args.append(status)
    if translated == "no":
        where.append("translation=''")
    elif translated == "yes":
        where.append("translation!=''")
    if q:
        where.append("(source LIKE ? OR translation LIKE ?)")
        args += ["%" + q + "%", "%" + q + "%"]
    return " AND ".join(where), args


@router.get("/projects/{pid}/entries")
def list_entries(
    pid: int,
    page: int = 1,
    size: int = 100,
    kind: str | None = None,
    file: str | None = None,
    status: str | None = None,
    q: str | None = None,
    translated: str | None = None,
):
    size = max(1, min(size, 1000))
    page = max(1, page)
    wsql, args = _build_filter(pid, kind, file, status, q, translated)
    total = db.query_one(f"SELECT COUNT(*) AS c FROM entries WHERE {wsql}", args)["c"]
    rows = db.query(
        f"SELECT * FROM entries WHERE {wsql} ORDER BY id LIMIT ? OFFSET ?",
        (*args, size, (page - 1) * size),
    )
    for r in rows:
        r["context"] = json.loads(r["context"] or "{}")
    return {"total": total, "page": page, "size": size, "items": rows}


@router.get("/projects/{pid}/entries/locate/{eid}")
def locate_entry(pid: int, eid: int, size: int = 100):
    row = db.query_one("SELECT id FROM entries WHERE id=? AND project_id=?", (eid, pid))
    if not row:
        raise HTTPException(404, "条目不存在")
    size = max(1, min(int(size or 100), 1000))
    before = db.query_one(
        "SELECT COUNT(*) AS c FROM entries WHERE project_id=? AND id<=?", (pid, eid)
    )["c"]
    page = max(1, (int(before) + size - 1) // size)
    return {"entry_id": eid, "page": page, "size": size}


@router.get("/projects/{pid}/filters")
def filters(pid: int):
    kinds = [
        r["kind"]
        for r in db.query(
            "SELECT DISTINCT kind FROM entries WHERE project_id=? ORDER BY kind", (pid,)
        )
    ]
    files = [
        r["file"]
        for r in db.query(
            "SELECT DISTINCT file FROM entries WHERE project_id=? ORDER BY file", (pid,)
        )
    ]
    return {"kinds": kinds, "files": files}


class EntryPatch(BaseModel):
    translation: str | None = None
    status: str | None = None


@router.patch("/entries/{eid}")
def patch_entry(eid: int, req: EntryPatch):
    row = db.query_one("SELECT * FROM entries WHERE id=?", (eid,))
    if not row:
        raise HTTPException(404, "条目不存在")
    translation = row["translation"] if req.translation is None else req.translation
    status = req.status
    if status is None:
        if req.translation is not None and req.translation != row["translation"]:
            status = "done" if translation.strip() else "new"  # 手改译文 → done
        else:
            status = row["status"]
    if status not in VALID_STATUS:
        raise HTTPException(400, f"非法状态: {status}")
    db.execute(
        "UPDATE entries SET translation=?, status=?, updated_at=? WHERE id=?",
        (translation, status, db.now(), eid),
    )
    if translation.strip():
        db.upsert_tm(row["source"], translation)  # 人工译文进翻译记忆
    updated = db.query_one("SELECT * FROM entries WHERE id=?", (eid,))
    updated["context"] = json.loads(updated["context"] or "{}")
    return updated


class BulkStatusReq(BaseModel):
    ids: list[int]
    status: str


@router.post("/entries/bulk-status")
def bulk_status(req: BulkStatusReq):
    if req.status not in VALID_STATUS:
        raise HTTPException(400, f"非法状态: {req.status}")
    if not req.ids:
        return {"updated": 0}
    updated = 0
    for i in range(0, len(req.ids), 500):
        part = req.ids[i : i + 500]
        marks = ",".join("?" * len(part))
        cur = db.execute(
            f"UPDATE entries SET status=?, updated_at=? WHERE id IN ({marks})",
            (req.status, db.now(), *part),
        )
        updated += cur.rowcount
    return {"updated": updated}


@router.get("/projects/{pid}/stats")
def stats(pid: int):
    by_status = {
        r["status"]: r["c"]
        for r in db.query(
            "SELECT status, COUNT(*) AS c FROM entries WHERE project_id=? GROUP BY status", (pid,)
        )
    }
    by_kind = {
        r["kind"]: r["c"]
        for r in db.query(
            "SELECT kind, COUNT(*) AS c FROM entries WHERE project_id=? GROUP BY kind ORDER BY c DESC",
            (pid,),
        )
    }
    total = sum(by_status.values())
    translated = db.query_one(
        "SELECT COUNT(*) AS c FROM entries WHERE project_id=? AND translation!=''", (pid,)
    )["c"]
    chars = db.query_one(
        """SELECT COALESCE(SUM(LENGTH(source)),0) AS src,
                                   COALESCE(SUM(CASE WHEN translation!='' THEN LENGTH(source) ELSE 0 END),0) AS done
                            FROM entries WHERE project_id=?""",
        (pid,),
    )
    return {
        "total": total,
        "translated": translated,
        "by_status": by_status,
        "by_kind": by_kind,
        "src_chars": chars["src"],
        "done_chars": chars["done"],
    }
