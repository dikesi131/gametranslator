"""RPG Maker MV/MZ 资源提取：img/audio/movies。

- 明文资源直接复制（保留相对目录结构）
- 加密资源（.rpgmvp/.rpgmvo/.rpgmvm/.png_/.ogg_/.m4a_）：去 16 字节假头 +
  前 16 字节 XOR System.json 的 encryptionKey，再按 magic 还原真实扩展名
"""

import json
from pathlib import Path

from . import sniff_ext

# 加密扩展名 → 默认还原扩展名（最终以 magic 探测为准）
ENC_EXT_MAP = {
    ".rpgmvp": ".png",
    ".rpgmvo": ".ogg",
    ".rpgmvm": ".mp4",
    ".png_": ".png",
    ".ogg_": ".ogg",
    ".m4a_": ".m4a",
}
PLAIN_EXT = {
    "cg": {".png", ".jpg", ".jpeg"},
    "audio": {".ogg", ".m4a", ".wav", ".mp3"},
    "video": {".mp4", ".webm"},
}
KIND_DIR = {"cg": "img", "audio": "audio", "video": "movies"}


def _www_root(game_dir: Path) -> Path:
    return game_dir / "www" if (game_dir / "www").is_dir() else game_dir


def _load_key(www: Path):
    sysjson = www / "data" / "System.json"
    if not sysjson.is_file():
        return None
    try:
        key_hex = json.loads(sysjson.read_text(encoding="utf-8")).get("encryptionKey", "")
        return bytes.fromhex(key_hex) if key_hex else None
    except (json.JSONDecodeError, ValueError, OSError):
        return None


def decrypt_mv(data: bytes, key: bytes) -> bytes:
    """解密单个 MV/MZ 加密资源；非加密数据原样返回"""
    if data[:5] != b"RPGMV" or key is None:
        return data
    body = bytearray(data[16:])
    for i in range(min(16, len(body))):
        body[i] ^= key[i]
    return bytes(body)


def extract(game_dir, out_dir, kinds, options, progress, engine_id, cancel=None):
    game_dir = Path(game_dir)
    www = _www_root(game_dir)
    key = _load_key(www)
    report = {
        "engine": engine_id,
        "out_dir": str(out_dir),
        "errors": [],
        **{k: {"files": 0, "bytes": 0, "decrypted": 0, "copied": 0} for k in kinds},
    }

    tasks = []
    for kind in kinds:
        root = www / KIND_DIR[kind]
        if not root.is_dir():
            continue
        wanted = PLAIN_EXT[kind] | set(ENC_EXT_MAP)
        for fp in sorted(root.rglob("*")):
            if fp.is_file() and fp.suffix.lower() in wanted:
                tasks.append((kind, fp, root))

    total = len(tasks)
    for i, (kind, fp, root) in enumerate(tasks):
        if cancel and i % 10 == 0 and cancel():
            report["cancelled"] = True
            break
        if progress and (i % 20 == 0 or i == total - 1):
            progress(f"{kind}: {fp.name}", i + 1, total)
        suffix = fp.suffix.lower()
        try:
            data = fp.read_bytes()
            if suffix in ENC_EXT_MAP:
                if key is None:
                    report["errors"].append(f"{fp.name}: 加密文件但 System.json 无 encryptionKey")
                    continue
                data = decrypt_mv(data, key)
                ext = sniff_ext(data, ENC_EXT_MAP[suffix])
                decrypted = True
            else:
                ext = suffix
                decrypted = False
            rel = fp.relative_to(root).with_suffix(ext)
            dest = Path(out_dir) / kind / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            st = report[kind]
            st["files"] += 1
            st["bytes"] += len(data)
            st["decrypted" if decrypted else "copied"] += 1
        except OSError as e:
            report["errors"].append(f"{fp}: {e}")
    return report
