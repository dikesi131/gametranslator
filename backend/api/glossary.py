"""术语表 CRUD（project_id=0 为全局术语，机翻时自动注入提示词）+ 批量导入（JSON/CSV）。

导入的唯一性/冲突语义（同一作用域 = 全局或单个项目）：
- 术语唯一：DB 层 UNIQUE(project_id, term) 保证；文件内重复自动聚合
- 同术语不同译文 → 判定为冲突，默认**跳过不写库**；
  应先调 /import/preview 获取冲突清单，由用户裁决后携带
  resolutions（{术语: 保留的译文}）再调 /import，以用户选择为最终结果
- 译文相同仅备注不同 → 自动更新备注；完全相同 → 未变化
"""

import csv
import io
import json
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from backend.i18n import t

from .. import db

router = APIRouter(prefix="/api/glossary", tags=["glossary"])


class GlossaryItem(BaseModel):
    project_id: int = 0
    term: str
    translation: str = ""
    note: str = ""


@router.get("")
def list_glossary(project_id: int = 0):
    if project_id:
        return db.query(
            "SELECT * FROM glossary WHERE project_id IN (0,?) ORDER BY project_id, id",
            (project_id,),
        )
    return db.query("SELECT * FROM glossary WHERE project_id=0 ORDER BY id")


@router.post("")
def upsert_glossary(item: GlossaryItem):
    if not item.term.strip():
        raise HTTPException(400, t("术语不能为空"))
    db.execute(
        """INSERT INTO glossary(project_id,term,translation,note) VALUES(?,?,?,?)
                  ON CONFLICT(project_id,term) DO UPDATE SET
                    translation=excluded.translation, note=excluded.note""",
        (item.project_id, item.term.strip(), item.translation, item.note),
    )
    return {"ok": True}


@router.put("/{gid}")
def update_glossary(gid: int, item: GlossaryItem):
    if not db.query_one("SELECT id FROM glossary WHERE id=?", (gid,)):
        raise HTTPException(404, t("术语不存在"))
    db.execute(
        "UPDATE glossary SET term=?, translation=?, note=? WHERE id=?",
        (item.term.strip(), item.translation, item.note, gid),
    )
    return {"ok": True}


@router.delete("/{gid}")
def delete_glossary(gid: int):
    db.execute("DELETE FROM glossary WHERE id=?", (gid,))
    return {"ok": True}


# ---------- 批量导入 ----------

HEADER_WORDS = {"term", "原文", "source", "translation", "译名", "译文", "target"}


def _parse_json_items(data):
    """兼容多种 JSON 结构：
    - {"原文": "译文", ...}（MTool 风格）
    - [{"term":..., "translation":..., "note":...}]（本应用导出结构）
    - [["原文", "译文", "备注?"]]
    """
    items = []
    if isinstance(data, dict):
        inner = data.get("entries")
        if isinstance(inner, list):
            data = inner
        else:
            for k, v in data.items():
                term = str(k).strip()
                if term:
                    items.append((term, str(v).strip(), ""))
            return items
    if isinstance(data, list):
        for e in data:
            if isinstance(e, dict):
                term = str(e.get("term") or e.get("原文") or e.get("source") or "").strip()
                tr = str(
                    e.get("translation") or e.get("译名") or e.get("译文") or e.get("target") or ""
                ).strip()
                note = str(e.get("note") or e.get("备注") or "").strip()
                if term:
                    items.append((term, tr, note))
            elif isinstance(e, (list, tuple)) and len(e) >= 2:
                term = str(e[0]).strip()
                if term:
                    items.append((term, str(e[1]).strip(), str(e[2]).strip() if len(e) > 2 else ""))
    return items


def _parse_csv_items(text):
    rows = list(csv.reader(io.StringIO(text)))
    if rows and rows[0] and rows[0][0].strip().lower() in HEADER_WORDS:
        rows = rows[1:]
    items = []
    for row in rows:
        if not row or not row[0].strip():
            continue
        term = row[0].strip()
        tr = row[1].strip() if len(row) > 1 else ""
        note = row[2].strip() if len(row) > 2 else ""
        items.append((term, tr, note))
    return items


async def _read_items(file: UploadFile):
    try:
        raw = (await file.read()).decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            400, t("文件不是 UTF-8 编码（请另存为 UTF-8 后重试）: {exc}", exc=exc)
        ) from exc
    name = (file.filename or "").lower()
    try:
        if name.endswith(".csv"):
            return _parse_csv_items(raw)
        if name.endswith(".json"):
            return _parse_json_items(json.loads(raw))
        if raw.lstrip().startswith(("{", "[")):
            return _parse_json_items(json.loads(raw))
        return _parse_csv_items(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(400, t("JSON 解析失败: {exc}", exc=exc)) from exc


def _plan_import(items, project_id):
    """按术语聚合文件条目并与库内比对，生成导入计划（不写库）。

    返回:
      new_items      可直接插入的新术语 [(term, translation, note)]
      note_updates   译文一致、仅备注可更新 [(term, note)]
      conflicts      冲突（与库内译文不同，或文件内同术语多个译法），需用户裁决
      unchanged_count 完全一致 / 无有效译文的条数
    """
    file_map: dict[str, list] = {}
    for term, tr, note in items:
        variants = file_map.setdefault(term, [])
        if (tr, note) not in variants:
            variants.append((tr, note))

    new_items, note_updates, conflicts = [], [], []
    unchanged = 0
    for term, variants in file_map.items():
        row = db.query_one(
            "SELECT translation, note FROM glossary WHERE project_id=? AND term=?",
            (project_id, term),
        )
        nonempty = [(t, n) for t, n in variants if t.strip()]
        distinct = {t for t, _ in nonempty}
        if row is None:
            if len(distinct) > 1:
                # 全新术语但文件内给了多个不同译法 → 同样需要用户选择
                conflicts.append(
                    {
                        "term": term,
                        "existing": None,
                        "variants": [{"translation": t, "note": n} for t, n in variants],
                    }
                )
            else:
                t, n = nonempty[0] if nonempty else variants[0]
                new_items.append((term, t, n))
        elif len(distinct) > 1 or (distinct and distinct != {row["translation"]}):
            conflicts.append(
                {
                    "term": term,
                    "existing": {"translation": row["translation"], "note": row["note"]},
                    "variants": [{"translation": t, "note": n} for t, n in variants],
                }
            )
        else:
            new_note = next((n for _, n in nonempty if n and n != row["note"]), "")
            if new_note:
                note_updates.append((term, new_note))
            else:
                unchanged += 1
    return {
        "unique_terms": len(file_map),
        "new_items": new_items,
        "note_updates": note_updates,
        "conflicts": conflicts,
        "unchanged_count": unchanged,
    }


@router.post("/import/preview")
async def preview_glossary_import(
    file: Annotated[UploadFile, File()],
    project_id: Annotated[int, Form()] = 0,
):
    """导入预检：解析文件并返回统计与冲突清单（不写库）。"""
    items = await _read_items(file)
    plan = _plan_import(items, project_id)
    return {
        "total_rows": len(items),
        "unique_terms": plan["unique_terms"],
        "new": len(plan["new_items"]),
        "unchanged": plan["unchanged_count"] + len(plan["note_updates"]),
        "conflicts": plan["conflicts"],
    }


@router.post("/import")
async def import_glossary(
    file: Annotated[UploadFile, File()],
    project_id: Annotated[int, Form()] = 0,
    resolutions: Annotated[str, Form()] = "",
):
    """批量导入术语表：JSON 或 CSV（按扩展名识别，未知扩展名按内容探测）。

    JSON: {"原文": "译文"} / [{term, translation, note}] / [["原文","译文"]]
    CSV : 术语,译名,备注（首行可为表头；兼容 UTF-8 BOM）

    冲突处理：同术语不同译文默认跳过（skipped_conflicts）；
    携带 resolutions（JSON 字符串 {术语: 保留的译文}）时按用户选择写入。
    """
    items = await _read_items(file)
    try:
        res_map = json.loads(resolutions) if resolutions.strip() else {}
        if not isinstance(res_map, dict):
            raise ValueError(t("resolutions 应为 {术语: 译文} 对象"))
    except (json.JSONDecodeError, ValueError) as exc:
        raise HTTPException(400, t("resolutions 格式错误: {exc}", exc=exc)) from exc

    plan = _plan_import(items, project_id)
    imported = updated = resolved = skipped = 0

    for term, tr, note in plan["new_items"]:
        db.execute(
            "INSERT INTO glossary(project_id,term,translation,note) VALUES(?,?,?,?)",
            (project_id, term, tr, note),
        )
        imported += 1
    for term, note in plan["note_updates"]:
        db.execute(
            "UPDATE glossary SET note=? WHERE project_id=? AND term=?",
            (note, project_id, term),
        )
        updated += 1
    unchanged = plan["unchanged_count"]

    for cf in plan["conflicts"]:
        term = cf["term"]
        if term not in res_map:
            skipped += 1  # 用户未裁决 → 丢弃，不写库
            continue
        chosen = str(res_map[term])
        note = next(
            (v["note"] for v in cf["variants"] if v["translation"] == chosen and v["note"]), ""
        )
        old = cf["existing"]
        if old is None:
            db.execute(
                "INSERT INTO glossary(project_id,term,translation,note) VALUES(?,?,?,?)",
                (project_id, term, chosen, note),
            )
            imported += 1
        elif chosen != old["translation"]:
            db.execute(
                "UPDATE glossary SET translation=?, note=? WHERE project_id=? AND term=?",
                (chosen, note or old["note"], project_id, term),
            )
            updated += 1
        elif note and note != old["note"]:
            db.execute(
                "UPDATE glossary SET note=? WHERE project_id=? AND term=?",
                (note, project_id, term),
            )
            updated += 1
        else:
            unchanged += 1
        resolved += 1

    return {
        "total": plan["unique_terms"],
        "imported": imported,
        "updated": updated,
        "unchanged": unchanged,
        "resolved_conflicts": resolved,
        "skipped_conflicts": skipped,
        "conflict_count": len(plan["conflicts"]),
    }
