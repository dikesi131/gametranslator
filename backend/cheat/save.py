"""RPG Maker MV/MZ 存档读取与安全编辑（MVP：金钱/道具/武器/防具/开关/变量）。

- MV: `.rpgsave` = LZString.compressToBase64(JsonEx JSON 文本)
- MZ: `.rmmzsave` = pako.deflate(JSON 文本, level=1) 的二进制字符串经 Node
  UTF-8 写入后的字节（读回时反转码点即可还原 zlib 流；也兼容直接写入的原始 zlib）
- 写入前自动把原文件备份到 `<save>/_translator_backups/`，并使用临时文件原子替换
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import zlib
from datetime import datetime
from pathlib import Path

from backend.i18n import t

from ..engines.rpgmaker import hendrix
from . import lzstring

SLOT_RE = re.compile(r"^file(\d+)$")
SAVE_EXT = {"MV": ".rpgsave", "MZ": ".rmmzsave"}
BACKUP_DIR_NAME = "_translator_backups"
MAX_GOLD = 999_999_999
MAX_ITEM_COUNT = 9999
MAX_VARIABLE = 999_999_999
MAX_INDEX = 100_000


def _save_dir(layout) -> Path:
    return layout.www / "save"


def _slot_path(layout, slot: str) -> Path:
    if not SLOT_RE.match(str(slot or "")):
        raise ValueError(t("非法存档槽位: {slot}", slot=slot))
    return _save_dir(layout) / f"{slot}{SAVE_EXT[layout.engine]}"


# ---------- 编解码 ----------


def _mz_decompress(raw: bytes) -> tuple[str, str]:
    # 官方 MZ：pako 二进制字符串经 fs.writeFileSync(默认 utf8) 落盘
    try:
        text = raw.decode("utf-8")
        if all(ord(ch) <= 255 for ch in text):
            data = zlib.decompress(bytes(ord(ch) for ch in text))
            return data.decode("utf-8"), "zlib_mojibake"
    except (UnicodeDecodeError, ValueError, zlib.error):
        pass
    try:
        data = zlib.decompress(raw)
        return data.decode("utf-8"), "zlib_raw"
    except (zlib.error, UnicodeDecodeError) as exc:
        raise ValueError(t("无法解析 MZ 存档（zlib/pako）: {exc}", exc=exc)) from exc


def _mz_compress(text: str, codec: str) -> bytes:
    compressor = zlib.compressobj(level=1, method=zlib.DEFLATED, wbits=15)
    data = compressor.compress(text.encode("utf-8")) + compressor.flush()
    if codec == "zlib_mojibake":
        return data.decode("latin-1").encode("utf-8")
    return data


def decode_save_bytes(raw: bytes, engine: str) -> tuple[dict, str]:
    if engine == "MV":
        try:
            text = lzstring.decompress_from_base64(raw.decode("utf-8-sig").strip())
        except (UnicodeDecodeError, ValueError) as exc:
            raise ValueError(t("无法解析 MV 存档（LZString）: {exc}", exc=exc)) from exc
        codec = "lzbase64"
    elif engine == "MZ":
        text, codec = _mz_decompress(raw)
    else:
        raise ValueError(t("不支持的存档引擎: {engine}", engine=engine))
    try:
        obj = json.loads(text)
    except ValueError as exc:
        raise ValueError(t("存档 JSON 解析失败: {exc}", exc=exc)) from exc
    if not isinstance(obj, dict):
        raise ValueError(t("存档内容不是 JSON 对象"))
    return obj, codec


def encode_save(obj: dict, engine: str, codec: str) -> bytes:
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    if engine == "MV":
        return lzstring.compress_to_base64(text).encode("utf-8")
    if engine == "MZ":
        return _mz_compress(text, codec)
    raise ValueError(t("不支持的存档引擎: {engine}", engine=engine))


# ---------- JsonEx / 游戏数据辅助 ----------


def _data_array(obj: dict, key: str):
    holder = obj.get(key)
    if isinstance(holder, list):
        return holder
    if not isinstance(holder, dict):
        return None
    raw = holder.get("_data")
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        arr = raw.get("@a")
        if isinstance(arr, list):
            return arr
    if isinstance(holder.get("@a"), list):
        return holder["@a"]
    return None


def _ensure_data_array(obj: dict, key: str):
    arr = _data_array(obj, key)
    if arr is not None:
        return arr
    holder = obj.get(key)
    if isinstance(holder, list):
        return holder
    if isinstance(holder, dict):
        holder.setdefault("_data", [])
        raw = holder["_data"]
        if isinstance(raw, dict):
            raw["@a"] = []
            return raw["@a"]
        if isinstance(raw, list):
            return raw
        holder["_data"] = []
        return holder["_data"]
    obj[key] = {"_data": []}
    return obj[key]["_data"]


def _load_data_json(layout, name: str):
    path = layout.www / "data" / name
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def _name_list(raw) -> list[dict]:
    out = []
    if not isinstance(raw, list):
        return out
    for idx, item in enumerate(raw):
        if idx <= 0 or not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if name:
            out.append({"id": idx, "name": name})
    return out


def _name_array(raw) -> list[dict]:
    out = []
    if not isinstance(raw, list):
        return out
    for idx, value in enumerate(raw):
        if idx <= 0:
            continue
        name = str(value or "").strip()
        if name:
            out.append({"id": idx, "name": name})
    return out


def _catalog(layout) -> dict:
    data_dir = layout.www / "data"
    system = _load_data_json(layout, "System.json") or {}
    catalog = {
        "items": _name_list(_load_data_json(layout, "Items.json")),
        "weapons": _name_list(_load_data_json(layout, "Weapons.json")),
        "armors": _name_list(_load_data_json(layout, "Armors.json")),
        "switches": _name_array(system.get("switches") if isinstance(system, dict) else []),
        "variables": _name_array(system.get("variables") if isinstance(system, dict) else []),
        "game_title": str(system.get("gameTitle") or "") if isinstance(system, dict) else "",
        "currency_unit": str(system.get("currencyUnit") or "") if isinstance(system, dict) else "",
        "data_dir": str(data_dir),
    }
    return catalog


def _catalog_ids(layout, kind: str) -> set[int] | None:
    file_name = {"items": "Items.json", "weapons": "Weapons.json", "armors": "Armors.json"}[kind]
    raw = _load_data_json(layout, file_name)
    if not isinstance(raw, list):
        return None
    ids = set()
    for idx, item in enumerate(raw):
        if idx > 0 and isinstance(item, dict):
            ids.add(idx)
    return ids


# ---------- 读取 ----------


def _as_dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _summary(obj: dict) -> dict:
    party = _as_dict(obj.get("party"))
    gold = party.get("_gold", 0)
    if isinstance(gold, bool) or not isinstance(gold, (int, float)):
        gold = 0
    map_obj = _as_dict(obj.get("map"))
    map_id = map_obj.get("_mapId")
    if not isinstance(map_id, int) or isinstance(map_id, bool):
        map_id = None
    return {"gold": int(gold), "map_id": map_id}


def list_saves(game_dir) -> dict:
    layout = hendrix.detect_layout(game_dir)
    save_dir = _save_dir(layout)
    result = {
        "engine": layout.engine,
        "save_dir": str(save_dir),
        "exists": save_dir.is_dir(),
        "saves": [],
    }
    if not save_dir.is_dir():
        return result
    ext = SAVE_EXT[layout.engine]
    saves = []
    for fp in save_dir.iterdir():
        if not fp.is_file() or fp.suffix != ext:
            continue
        m = SLOT_RE.match(fp.stem)
        if not m:
            continue
        item = {
            "slot": fp.stem,
            "index": int(m.group(1)),
            "file": fp.name,
            "size": fp.stat().st_size,
            "mtime": fp.stat().st_mtime,
        }
        try:
            obj, _codec = decode_save_bytes(fp.read_bytes(), layout.engine)
            item.update(_summary(obj))
        except (OSError, ValueError) as exc:
            item["error"] = str(exc)[:300]
        saves.append(item)
    saves.sort(key=lambda x: x["index"])
    result["saves"] = saves
    return result


def _inventory_read(obj: dict, key: str, names: dict[int, str]) -> list[dict]:
    party = _as_dict(obj.get("party"))
    mapping = party.get(key)
    counts = {}
    if isinstance(mapping, dict):
        for k, v in mapping.items():
            if not str(k).isdigit():
                continue
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                continue
            count = int(v)
            if count > 0:
                counts[int(k)] = count
    return [
        {"id": i, "name": names.get(i) or f"#{i}", "count": count}
        for i, count in sorted(counts.items())
    ]


def _list_named_values(obj: dict, key: str, names: list[dict]) -> list[dict]:
    arr = _data_array(obj, key) or []
    rows: list[dict] = []
    seen = set()
    for item in names:
        idx = item["id"]
        val = arr[idx] if idx < len(arr) else None
        rows.append({"id": idx, "name": item["name"], "value": val})
        seen.add(idx)
    for idx in range(1, len(arr)):
        if idx in seen:
            continue
        val = arr[idx]
        if key == "switches":
            if val is True:
                rows.append({"id": idx, "name": f"开关 #{idx}", "value": True})
        else:
            if val not in (None, 0, False, ""):
                rows.append({"id": idx, "name": f"变量 #{idx}", "value": val})
    rows.sort(key=lambda x: x["id"])
    return rows


def list_backups(layout, slot: str) -> list[str]:
    ext = SAVE_EXT[layout.engine]
    root = _save_dir(layout) / BACKUP_DIR_NAME
    if not root.is_dir():
        return []
    prefix = f"{slot}{ext}."
    names = [
        fp.name
        for fp in root.iterdir()
        if fp.is_file() and fp.name.startswith(prefix) and fp.name.endswith(".bak")
    ]
    return sorted(names, reverse=True)


def read_save(game_dir, slot: str) -> dict:
    layout = hendrix.detect_layout(game_dir)
    path = _slot_path(layout, slot)
    if not path.is_file():
        raise ValueError(t("存档不存在: {path}", path=path))
    raw = path.read_bytes()
    obj, codec = decode_save_bytes(raw, layout.engine)
    catalog = _catalog(layout)
    names = {
        "items": {x["id"]: x["name"] for x in catalog["items"]},
        "weapons": {x["id"]: x["name"] for x in catalog["weapons"]},
        "armors": {x["id"]: x["name"] for x in catalog["armors"]},
    }
    party = _as_dict(obj.get("party"))
    gold = party.get("_gold", 0)
    if isinstance(gold, bool) or not isinstance(gold, (int, float)):
        gold = 0
    st = path.stat()
    return {
        "slot": slot,
        "file": path.name,
        "size": st.st_size,
        "mtime": st.st_mtime,
        "codec": codec,
        "gold": int(gold),
        "items": _inventory_read(obj, "_items", names["items"]),
        "weapons": _inventory_read(obj, "_weapons", names["weapons"]),
        "armors": _inventory_read(obj, "_armors", names["armors"]),
        "switches": _list_named_values(obj, "switches", catalog["switches"]),
        "variables": _list_named_values(obj, "variables", catalog["variables"]),
        "catalogs": {
            "items": catalog["items"],
            "weapons": catalog["weapons"],
            "armors": catalog["armors"],
        },
        "currency_unit": catalog["currency_unit"],
        "game_title": catalog["game_title"],
        "backups": list_backups(layout, slot),
    }


# ---------- 写入 ----------


def _int_value(value, label: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(t("{label} 必须是整数", label=label))
    if value < minimum or value > maximum:
        raise ValueError(
            t(
                "{label} 超出范围（{minimum}~{maximum}）: {value}",
                label=label,
                minimum=minimum,
                maximum=maximum,
                value=value,
            )
        )
    return value


def _apply_inventory(layout, obj: dict, kind: str, updates: dict) -> None:
    key = {"items": "_items", "weapons": "_weapons", "armors": "_armors"}[kind]
    label = {"items": "道具", "weapons": "武器", "armors": "防具"}[kind]
    valid_ids = _catalog_ids(layout, kind)
    party = obj.get("party")
    if not isinstance(party, dict):
        raise ValueError(t("存档缺少 party 数据"))
    mapping = party.get(key)
    if not isinstance(mapping, dict):
        mapping = {}
        party[key] = mapping
    for raw_id, raw_count in updates.items():
        if not str(raw_id).isdigit():
            raise ValueError(t("非法{label} ID: {raw_id}", label=label, raw_id=raw_id))
        item_id = int(raw_id)
        if item_id <= 0:
            raise ValueError(t("非法{label} ID: {raw_id}", label=label, raw_id=raw_id))
        if valid_ids is not None and item_id not in valid_ids:
            raise ValueError(t("未知{label} ID: {item_id}", label=label, item_id=item_id))
        count = _int_value(raw_count, f"{label}数量", 0, MAX_ITEM_COUNT)
        if count == 0:
            mapping.pop(str(item_id), None)
        else:
            mapping[str(item_id)] = count


def _apply_named_values(obj: dict, key: str, updates: dict) -> None:
    arr = _ensure_data_array(obj, key)
    label = "开关" if key == "switches" else "变量"
    pending = []
    for raw_id, value in updates.items():
        if not str(raw_id).isdigit():
            raise ValueError(t("非法{label} ID: {raw_id}", label=label, raw_id=raw_id))
        idx = int(raw_id)
        if idx <= 0 or idx > MAX_INDEX:
            raise ValueError(t("非法{label} ID: {raw_id}", label=label, raw_id=raw_id))
        if key == "switches":
            if not isinstance(value, bool):
                raise ValueError(t("开关 #{idx} 必须是布尔值", idx=idx))
            pending.append((idx, value))
        else:
            val = _int_value(value, f"变量 #{idx}", -MAX_VARIABLE, MAX_VARIABLE)
            pending.append((idx, val))
    for idx, val in pending:
        while len(arr) <= idx:
            arr.append(None)
        arr[idx] = val


def apply_patch(layout, obj: dict, patch: dict) -> None:
    if not patch:
        return
    if "gold" in patch and patch["gold"] is not None:
        party = obj.get("party")
        if not isinstance(party, dict):
            raise ValueError(t("存档缺少 party 数据"))
        party["_gold"] = _int_value(patch["gold"], "金钱", 0, MAX_GOLD)
    for kind in ("items", "weapons", "armors"):
        updates = patch.get(kind)
        if updates is not None:
            if not isinstance(updates, dict):
                raise ValueError(t("{kind} 必须是 {{id: 数量}} 映射", kind=kind))
            _apply_inventory(layout, obj, kind, updates)
    switches = patch.get("switches")
    if switches is not None:
        if not isinstance(switches, dict):
            raise ValueError(t("switches 必须是 {{id: 布尔值}} 映射"))
        _apply_named_values(obj, "switches", switches)
    variables = patch.get("variables")
    if variables is not None:
        if not isinstance(variables, dict):
            raise ValueError(t("variables 必须是 {{id: 整数}} 映射"))
        _apply_named_values(obj, "variables", variables)


def _atomic_write(path: Path, data: bytes) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _make_backup(layout, slot: str, raw: bytes) -> str:
    root = _save_dir(layout) / BACKUP_DIR_NAME
    root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    name = f"{slot}{SAVE_EXT[layout.engine]}.{stamp}.bak"
    (root / name).write_bytes(raw)
    return name


def update_save(game_dir, slot: str, patch: dict) -> dict:
    layout = hendrix.detect_layout(game_dir)
    path = _slot_path(layout, slot)
    if not path.is_file():
        raise ValueError(t("存档不存在: {path}", path=path))
    raw = path.read_bytes()
    obj, codec = decode_save_bytes(raw, layout.engine)
    apply_patch(layout, obj, patch or {})
    new_raw = encode_save(obj, layout.engine, codec)
    backup = _make_backup(layout, slot, raw)
    _atomic_write(path, new_raw)
    result = read_save(layout.game, slot)
    result["backup"] = backup
    return result


def restore_save(game_dir, slot: str, backup: str | None = None) -> dict:
    layout = hendrix.detect_layout(game_dir)
    path = _slot_path(layout, slot)
    backups = list_backups(layout, slot)
    if not backups:
        raise ValueError(t("没有可用于 {slot} 的备份", slot=slot))
    if backup:
        if backup not in backups:
            raise ValueError(t("备份不存在: {backup}", backup=backup))
        chosen = backup
    else:
        chosen = backups[0]
    backup_path = _save_dir(layout) / BACKUP_DIR_NAME / chosen
    backup_raw = backup_path.read_bytes()
    safety = ""
    if path.is_file():
        safety = _make_backup(layout, slot, path.read_bytes())
    _atomic_write(path, backup_raw)
    result = read_save(layout.game, slot)
    result["restored_from"] = chosen
    result["safety_backup"] = safety
    return result
