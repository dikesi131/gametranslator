"""跨引擎翻译质量检查（QA）：只读扫描 entries + 术语表，不改数据库。"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import threading
from collections import Counter, defaultdict

from backend.i18n import get_locale, t

from . import db

_SUMMARY_CACHE: dict[tuple, dict] = {}
_SUMMARY_LOCK = threading.RLock()
_SUMMARY_MAX = 64

KANA_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff]")
CONTROL_RE = re.compile(r"\\[A-Za-z]+\[[^\]]*\]|\\[\\$.|!><^]|%[0-9]+[sd]?|<[^<>\s]{1,32}>")
SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
CATEGORY_LABELS = {
    "untranslated": "未翻译",
    "same_as_source": "译文与原文相同",
    "kana_left": "译文残留日文假名",
    "control_mismatch": "控制符/占位符不一致",
    "glossary_miss": "术语表未应用",
    "duplicate_conflict": "同原文多译法",
    "length_warning": "译文异常增长",
    "whitespace_warning": "首尾空白异常",
}


def _tokens(text: str) -> Counter:
    return Counter(CONTROL_RE.findall(text or ""))


def _is_japanese_target(tgt: str) -> bool:
    value = str(tgt or "").lower()
    return "日" in value or "japanese" in value or value.strip() in {"ja", "jp"}


def _glossary_rows(pid: int) -> list[dict]:
    return db.glossary_for(pid)


def analyze(
    pid: int,
    *,
    include_untranslated: bool = False,
    include_skipped: bool = False,
    kind: str | None = None,
    file: str | None = None,
    category: str | None = None,
    severity: str | None = None,
) -> dict:
    settings = db.get_settings()
    skip_kinds = {k.strip() for k in str(settings.get("skip_kinds") or "").split(",") if k.strip()}
    disabled_rules = {
        k.strip() for k in str(settings.get("qa_disabled_rules") or "").split(",") if k.strip()
    }
    try:
        max_ratio = float(settings.get("qa_max_length_ratio") or 2.5)
    except (TypeError, ValueError):
        max_ratio = 2.5
    max_ratio = max(1.0, min(max_ratio, 20.0))
    tgt_lang = settings.get("tgt_lang", "简体中文")
    check_kana = not _is_japanese_target(tgt_lang)
    glossary = _glossary_rows(pid)
    rows = db.query(
        "SELECT id,kind,file,json_path,source,translation,status FROM entries "
        "WHERE project_id=? ORDER BY id",
        (pid,),
    )
    # 先统计同原文多译法（在所有条目上计算，不受分页/筛选影响）
    translations_by_source: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        source = str(row.get("source") or "").strip()
        translation = str(row.get("translation") or "").strip()
        if source and translation:
            translations_by_source[source].add(translation)
    conflict_sources = {src for src, values in translations_by_source.items() if len(values) > 1}
    untranslated_count = 0
    items: list[dict] = []

    def add(row, cat: str, sev: str, message: str, detail: str = "") -> None:
        if cat in disabled_rules:
            return
        items.append(
            {
                "entry_id": row["id"],
                "kind": row["kind"],
                "file": row["file"],
                "json_path": row["json_path"],
                "severity": sev,
                "category": cat,
                "category_label": t(CATEGORY_LABELS.get(cat, cat)),
                "source": row["source"],
                "translation": row["translation"],
                "status": row["status"],
                "message": message,
                "detail": detail,
            }
        )

    for row in rows:
        if kind and row["kind"] != kind:
            continue
        if file and row["file"] != file:
            continue
        if not include_skipped and row["kind"] in skip_kinds:
            continue
        source = str(row.get("source") or "")
        translation = str(row.get("translation") or "")
        if not translation.strip():
            untranslated_count += 1
            if include_untranslated:
                add(row, "untranslated", "info", t("尚未翻译"))
            continue
        s_norm = source.strip()
        t_norm = translation.strip()
        if s_norm and s_norm == t_norm:
            add(row, "same_as_source", "warning", t("译文与原文相同"))
        if check_kana and KANA_RE.search(t_norm):
            add(row, "kana_left", "warning", t("目标语言不是日语，但译文中仍含日文假名"))
        src_tokens = _tokens(source)
        tr_tokens = _tokens(translation)
        if src_tokens != tr_tokens:
            missing = list((src_tokens - tr_tokens).elements())
            extra = list((tr_tokens - src_tokens).elements())
            parts = []
            if missing:
                parts.append(t("缺少 {tokens}", tokens=" ".join(missing[:8])))
            if extra:
                parts.append(t("多出 {tokens}", tokens=" ".join(extra[:8])))
            add(row, "control_mismatch", "error", t("控制符/占位符不一致"), "；".join(parts))
        if s_norm and len(t_norm) > max(len(s_norm) * max_ratio, len(s_norm) + 24):
            add(
                row,
                "length_warning",
                "info",
                t(
                    "译文明显长于原文（{t_norm} vs {s_norm} 字符）",
                    t_norm=len(t_norm),
                    s_norm=len(s_norm),
                ),
            )
        if (source != source.lstrip() or source != source.rstrip()) and (
            translation == translation.strip()
        ):
            add(row, "whitespace_warning", "info", t("原文首尾有空白，译文丢失了空白"))
        if s_norm and glossary and s_norm != t_norm:
            for term in glossary:
                g_term = str(term.get("term") or "")
                g_tr = str(term.get("translation") or "")
                if not g_term or not g_tr:
                    continue
                if g_term in source and g_tr not in translation:
                    add(
                        row,
                        "glossary_miss",
                        "warning",
                        t(
                            "原文包含术语「{g_term}」，译文未使用「{g_tr}」",
                            g_term=g_term,
                            g_tr=g_tr,
                        ),
                    )
                    break
        if s_norm in conflict_sources:
            values = sorted(translations_by_source[s_norm])
            add(
                row,
                "duplicate_conflict",
                "warning",
                t("同一原文存在 {values} 种译法", values=len(values)),
                " / ".join(v[:80] for v in values[:5]),
            )

    summary_by_severity: Counter = Counter()
    summary_by_category: Counter = Counter()
    for item in items:
        summary_by_severity[item["severity"]] += 1
        summary_by_category[item["category"]] += 1
    filtered = list(items)
    if category:
        filtered = [i for i in filtered if i["category"] == category]
    if severity:
        filtered = [i for i in filtered if i["severity"] == severity]
    filtered.sort(
        key=lambda i: (SEVERITY_ORDER.get(i["severity"], 9), i["entry_id"], i["category"])
    )
    return {
        "project_id": pid,
        "summary": {
            "total": len(filtered),
            "all_total": len(items),
            "untranslated": untranslated_count,
            "by_severity": dict(summary_by_severity),
            "by_category": dict(summary_by_category),
            "category_labels": {k: t(v) for k, v in CATEGORY_LABELS.items()},
        },
        "items": filtered,
        "filters": {
            "kind": kind or "",
            "file": file or "",
            "category": category or "",
            "severity": severity or "",
            "include_untranslated": include_untranslated,
            "include_skipped": include_skipped,
        },
    }


def _summary_cache_key(pid: int) -> tuple:
    stats = db.query_one(
        "SELECT COUNT(*) AS c, COALESCE(MAX(updated_at),'') AS m FROM entries WHERE project_id=?",
        (pid,),
    )
    glossary = db.glossary_for(pid)
    gl_hash = hashlib.sha256(
        json.dumps(glossary, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    settings = db.get_settings()
    relevant = {
        "tgt_lang": settings.get("tgt_lang", ""),
        "skip_kinds": settings.get("skip_kinds", ""),
        "qa_disabled_rules": settings.get("qa_disabled_rules", ""),
        "qa_max_length_ratio": settings.get("qa_max_length_ratio", ""),
    }
    return (
        pid,
        int(stats["c"]) if stats else 0,
        str(stats["m"]) if stats else "",
        gl_hash,
        json.dumps(relevant, sort_keys=True, ensure_ascii=False),
        get_locale(),  # summary.category_labels 已按语言翻译，缓存需按 locale 分键
    )


def clear_summary_cache(pid: int | None = None) -> None:
    with _SUMMARY_LOCK:
        if pid is None:
            _SUMMARY_CACHE.clear()
        else:
            for key in [k for k in _SUMMARY_CACHE if k[0] == pid]:
                _SUMMARY_CACHE.pop(key, None)


def summary_counts(pid: int) -> dict:
    key = _summary_cache_key(pid)
    with _SUMMARY_LOCK:
        cached = _SUMMARY_CACHE.get(key)
        if cached is not None:
            return copy.deepcopy(cached)
    data = analyze(pid)
    summary = data["summary"]
    with _SUMMARY_LOCK:
        if len(_SUMMARY_CACHE) >= _SUMMARY_MAX:
            oldest = next(iter(_SUMMARY_CACHE))
            _SUMMARY_CACHE.pop(oldest, None)
        _SUMMARY_CACHE[key] = copy.deepcopy(summary)
    return summary


def to_csv(rows: list[dict]) -> str:
    import csv
    import io

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "entry_id",
            "severity",
            "category",
            "kind",
            "file",
            "json_path",
            "source",
            "translation",
            "message",
            "detail",
        ]
    )
    for item in rows:
        writer.writerow(
            [
                item["entry_id"],
                item["severity"],
                item["category"],
                item["kind"],
                item["file"],
                item["json_path"],
                item["source"],
                item["translation"],
                item["message"],
                item["detail"],
            ]
        )
    return "\ufeff" + buf.getvalue()
