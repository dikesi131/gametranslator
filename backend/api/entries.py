"""条目浏览、筛选、单条/批量编辑、统计、上下文/建议与查找替换。"""

import json
import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.i18n import t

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
        raise HTTPException(404, t("条目不存在"))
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


class ReplaceReq(BaseModel):
    query: str
    replacement: str = ""
    field: str = "translation"  # translation | source
    entry_ids: list[int] | None = None
    kind: str | None = None
    file: str | None = None
    status: str | None = None
    q: str | None = None
    translated_only: bool = False
    use_regex: bool = False
    case_sensitive: bool = True
    expected_count: int | None = None


def _entry_public(row: dict) -> dict:
    row = dict(row)
    try:
        row["context"] = json.loads(row.get("context") or "{}")
    except ValueError:
        row["context"] = {}
    return row


@router.get("/projects/{pid}/entries/{eid}/context")
def entry_context(pid: int, eid: int, radius: int = 2):
    row = db.query_one("SELECT * FROM entries WHERE id=? AND project_id=?", (eid, pid))
    if not row:
        raise HTTPException(404, t("条目不存在"))
    radius = max(1, min(int(radius or 2), 10))
    file = row["file"]
    before = db.query(
        """SELECT * FROM entries WHERE project_id=? AND file=? AND id<?
           ORDER BY id DESC LIMIT ?""",
        (pid, file, eid, radius),
    )
    after = db.query(
        """SELECT * FROM entries WHERE project_id=? AND file=? AND id>?
           ORDER BY id ASC LIMIT ?""",
        (pid, file, eid, radius),
    )
    before.reverse()
    return {
        "entry": _entry_public(row),
        "before": [_entry_public(r) for r in before],
        "after": [_entry_public(r) for r in after],
    }


@router.get("/projects/{pid}/entries/{eid}/suggestions")
def entry_suggestions(pid: int, eid: int):
    row = db.query_one("SELECT * FROM entries WHERE id=? AND project_id=?", (eid, pid))
    if not row:
        raise HTTPException(404, t("条目不存在"))
    source = str(row["source"] or "")
    glossary = []
    for term in db.glossary_for(pid):
        g_term = str(term.get("term") or "")
        g_tr = str(term.get("translation") or "")
        if g_term and g_tr and g_term in source:
            glossary.append({"term": g_term, "translation": g_tr, "note": term.get("note") or ""})
    tm_exact = db.get_tm(source) or ""
    others = db.query(
        """SELECT translation, status, COUNT(*) AS c FROM entries
           WHERE project_id=? AND source=? AND translation!='' AND id!=?
           GROUP BY translation, status ORDER BY c DESC LIMIT 10""",
        (pid, source, eid),
    )
    return {
        "entry_id": eid,
        "glossary": glossary[:30],
        "tm_exact": tm_exact,
        "same_source": others,
    }


def _replace_filter(pid: int, req: ReplaceReq) -> tuple[str, list]:
    where = ["e.project_id=?"]
    args: list = [pid]
    if req.entry_ids:
        ids = [int(x) for x in req.entry_ids]
        if not ids:
            return "0", []
        marks = ",".join("?" * len(ids))
        where.append(f"e.id IN ({marks})")
        args.extend(ids)
    if req.kind:
        where.append("e.kind=?")
        args.append(req.kind)
    if req.file:
        where.append("e.file=?")
        args.append(req.file)
    if req.status:
        where.append("e.status=?")
        args.append(req.status)
    if req.translated_only:
        where.append("e.translation!=''")
    if req.q:
        where.append("(e.source LIKE ? OR e.translation LIKE ?)")
        args.extend(["%" + req.q + "%", "%" + req.q + "%"])
    return " AND ".join(where), args


def _compile_replace(req: ReplaceReq):
    if not req.query:
        raise HTTPException(400, t("查找内容不能为空"))
    if req.field not in ("translation", "source"):
        raise HTTPException(400, t("field 只能是 translation 或 source"))
    if req.use_regex:
        flags = 0 if req.case_sensitive else re.IGNORECASE
        try:
            pattern = re.compile(req.query, flags)
        except re.error as exc:
            raise HTTPException(400, t("正则表达式错误: {exc}", exc=exc)) from exc

        def apply_regex(text):
            try:
                new, n = pattern.subn(req.replacement, text)
            except re.error as exc:
                raise HTTPException(400, t("替换表达式错误: {exc}", exc=exc)) from exc
            return new if n else None

        return apply_regex
    if req.case_sensitive:

        def apply_case(text):
            return text.replace(req.query, req.replacement) if req.query in text else None

        return apply_case
    pattern = re.compile(re.escape(req.query), re.IGNORECASE)

    def apply_ci(text):
        return pattern.sub(lambda _m: req.replacement, text)

    return apply_ci


def _replace_scan(pid: int, req: ReplaceReq, apply_func, limit: int | None = None):
    where, args = _replace_filter(pid, req)
    if where == "0":
        rows = []
    else:
        rows = db.query(f"SELECT e.* FROM entries e WHERE {where} ORDER BY e.id", tuple(args))
    matches = []
    for row in rows:
        field = req.field
        text = str(row.get(field) or "")
        new_text = apply_func(text)
        if new_text is None or new_text == text:
            continue
        matches.append((row, new_text))
        if limit is not None and len(matches) >= limit:
            break
    return matches


@router.post("/projects/{pid}/replace/preview")
def replace_preview(pid: int, req: ReplaceReq):
    if not db.query_one("SELECT id FROM projects WHERE id=?", (pid,)):
        raise HTTPException(404, t("项目不存在"))
    apply_func = _compile_replace(req)
    # 先完整计数，避免 limit 影响预览数量
    matches = _replace_scan(pid, req, apply_func, limit=None)
    samples = []
    for row, new_text in matches[:50]:
        old = str(row.get(req.field) or "")
        samples.append(
            {
                "entry_id": row["id"],
                "kind": row["kind"],
                "file": row["file"],
                "json_path": row["json_path"],
                "before": old[:500],
                "after": new_text[:500],
            }
        )
    return {"count": len(matches), "samples": samples}


@router.post("/projects/{pid}/replace")
def replace_apply(pid: int, req: ReplaceReq):
    if not db.query_one("SELECT id FROM projects WHERE id=?", (pid,)):
        raise HTTPException(404, t("项目不存在"))
    apply_func = _compile_replace(req)
    matches = _replace_scan(pid, req, apply_func, limit=None)
    if req.expected_count is not None and int(req.expected_count) != len(matches):
        raise HTTPException(
            409,
            t(
                "匹配数量已变化（预览 {expected_count}，当前 {matches}），请重新预览",
                expected_count=req.expected_count,
                matches=len(matches),
            ),
        )
    if not matches:
        return {"updated": 0, "count": 0}
    ts = db.now()
    conn = db.get_conn()
    with conn:
        for row, new_text in matches:
            if req.field == "translation":
                status = row["status"]
                if not new_text.strip():
                    status = "new"
                conn.execute(
                    "UPDATE entries SET translation=?, status=?, updated_at=? WHERE id=?",
                    (new_text, status, ts, row["id"]),
                )
            else:
                conn.execute(
                    "UPDATE entries SET source=?, updated_at=? WHERE id=?",
                    (new_text, ts, row["id"]),
                )
    return {"updated": len(matches), "count": len(matches)}


@router.patch("/entries/{eid}")
def patch_entry(eid: int, req: EntryPatch):
    row = db.query_one("SELECT * FROM entries WHERE id=?", (eid,))
    if not row:
        raise HTTPException(404, t("条目不存在"))
    translation = row["translation"] if req.translation is None else req.translation
    status = req.status
    if status is None:
        if req.translation is not None and req.translation != row["translation"]:
            status = "done" if translation.strip() else "new"  # 手改译文 → done
        else:
            status = row["status"]
    if status not in VALID_STATUS:
        raise HTTPException(400, t("非法状态: {status}", status=status))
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
        raise HTTPException(400, t("非法状态: {status}", status=req.status))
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
