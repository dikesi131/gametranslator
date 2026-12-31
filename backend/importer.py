"""导入已有翻译文件（MTool JSON / game_messages.csv / TSV）。"""

import csv
import io
import json
from pathlib import Path

from backend.i18n import t

from . import db
from .engines.rpgmaker import hendrix


def normalize_newlines(text):
    return str(text or "").replace("\r\n", "\n").replace("\r", "\n")


def parse_mtool_json(text):
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError(t('MTool 翻译文件应为 {"原文": "译文"} 对象'))
    total = len(data)
    pairs = {}
    skipped = 0
    for k, v in data.items():
        if not isinstance(k, str) or not isinstance(v, str):
            skipped += 1
            continue
        if k.startswith("MTool_Meta") or not k.strip() or not v.strip():
            skipped += 1
            continue
        pairs[normalize_newlines(k)] = normalize_newlines(v)
    return pairs, {"total": total, "valid": len(pairs), "skipped": skipped}


def parse_game_messages_csv(text):
    reader = csv.DictReader(io.StringIO(text))
    header = list(reader.fieldnames or [])
    source_col = "Original" if "Original" in header else ("jp" if "jp" in header else None)
    target_col = next((c for c in ("zh_TW", "zh_CN", "zh", "en") if c in header), None)
    if not source_col or not target_col:
        raise ValueError(
            t("无法识别 CSV 列（需要 Original/jp + zh_TW 等）: {header}", header=header)
        )
    pairs = {}
    total = 0
    for row in reader:
        total += 1
        source = row.get(source_col) or ""
        target = row.get(target_col) or ""
        if source.strip() and target.strip():
            pairs[normalize_newlines(source)] = normalize_newlines(target)
    return pairs, {
        "total": total,
        "valid": len(pairs),
        "skipped": total - len(pairs),
        "header": header,
    }


def parse_tsv(text):
    pairs = {}
    total = skipped = 0
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        total += 1
        if "\t" not in line:
            skipped += 1
            continue
        source, target = line.split("\t", 1)
        if source.strip() and target.strip():
            pairs[normalize_newlines(source)] = normalize_newlines(target)
        else:
            skipped += 1
    return pairs, {"total": total, "valid": len(pairs), "skipped": skipped}


def parse_file(filename, data):
    name = (filename or "").lower()
    text = data.decode("utf-8-sig") if isinstance(data, (bytes, bytearray)) else str(data)
    if name.endswith(".json"):
        kind = "mtool"
        pairs, stats = parse_mtool_json(text)
    elif name.endswith(".csv"):
        kind = "game_messages_csv"
        pairs, stats = parse_game_messages_csv(text)
    elif name.endswith(".tsv") or name.endswith(".txt"):
        kind = "tsv"
        pairs, stats = parse_tsv(text)
    else:
        raise ValueError(t("不支持的文件类型: {filename}", filename=filename))
    return kind, pairs, stats


def preview_pairs(entries, pairs):
    """entries: [{id, source, translation, status}]；pairs: {source: translation}。"""
    norm_entries = {}
    for entry in entries:
        norm_entries.setdefault(normalize_newlines(entry["source"]).strip(), []).append(entry)

    matched_entries = set()
    matched_pairs = 0
    matched_ids = []
    unmatched_fragments = 0
    would_update = 0
    unchanged = 0
    protected = 0
    for source, translation in pairs.items():
        hits = norm_entries.get(normalize_newlines(source).strip())
        if not hits:
            unmatched_fragments += 1
            continue
        matched_pairs += 1
        for entry in hits:
            matched_ids.append(entry["id"])
            matched_entries.add(entry["id"])
            current = normalize_newlines(entry["translation"])
            if current == translation:
                unchanged += 1
            elif entry["status"] in ("done", "reviewed"):
                protected += 1
            elif not current:
                would_update += 1
            else:
                would_update += 1
    return {
        "pairs": len(pairs),
        "matched_pairs": matched_pairs,
        "matched_entries": len(matched_entries),
        "unmatched_fragments": unmatched_fragments,
        "would_update": would_update,
        "unchanged": unchanged,
        "protected": protected,
        "matched_ids": sorted(matched_entries),
    }


def apply_to_db(pid, pairs, overwrite=False, dry_run=False):
    entries = db.query(
        "SELECT id,source,translation,status FROM entries WHERE project_id=?", (pid,)
    )
    norm_entries = {}
    for entry in entries:
        norm_entries.setdefault(normalize_newlines(entry["source"]).strip(), []).append(entry)

    updated = unchanged = protected = 0
    for source, translation in pairs.items():
        hits = norm_entries.get(normalize_newlines(source).strip()) or []
        for entry in hits:
            current = normalize_newlines(entry["translation"])
            if current == translation:
                unchanged += 1
                continue
            if entry["status"] in ("done", "reviewed") and not overwrite:
                protected += 1
                continue
            updated += 1
            if dry_run:
                continue
            db.execute(
                "UPDATE entries SET translation=?, status='mt', updated_at=? WHERE id=?",
                (translation, db.now(), entry["id"]),
            )
            db.upsert_tm(entry["source"], translation)
    return {
        "updated": updated,
        "unchanged": unchanged,
        "protected": protected,
        "dry_run": dry_run,
    }


def apply_to_csv(project, pairs, lang_column="zh_TW", dry_run=False):
    if not str(project.get("engine", "")).startswith("rpgmaker-"):
        raise ValueError(t("合并到 game_messages.csv 仅支持 RPG Maker MV/MZ 项目"))
    layout = hendrix.detect_layout(project["game_dir"])
    rows = [{"source": k, "translation": v} for k, v in pairs.items()]
    if not rows:
        raise ValueError(t("没有可写入的译文"))
    return hendrix.sync_csv(layout, rows, lang_column=lang_column, dry_run=dry_run)


def candidate_files(project):
    game = Path(project["game_dir"]).resolve()
    rels = [
        "翻译文件.json",
        "www/翻译文件.json",
        "原版备份/翻译文件.json",
        "www/game_messages.csv",
        "game_messages.csv",
        "BepInEx/plugins/CosZh/zh.tsv",
    ]
    result = []
    seen = set()
    for rel in rels:
        p = game / rel
        if not p.is_file():
            continue
        resolved = p.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        name = p.name.lower()
        kind = (
            "mtool"
            if name.endswith(".json")
            else ("game_messages_csv" if name.endswith(".csv") else "tsv")
        )
        result.append(
            {
                "name": p.name,
                "path": rel,
                "kind": kind,
                "size": p.stat().st_size,
            }
        )
    return result


def resolve_candidate(project, rel_path):
    game = Path(project["game_dir"]).resolve()
    p = Path(rel_path)
    p = p if p.is_absolute() else game / p
    p = p.resolve()
    if not p.is_relative_to(game):
        raise ValueError(t("只能读取游戏目录内的文件"))
    if not p.is_file():
        raise ValueError(t("文件不存在: {rel_path}", rel_path=rel_path))
    return p
