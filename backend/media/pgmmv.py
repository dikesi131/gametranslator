"""PGMMV（Pixel Game Maker MV）资源提取：Resources/{img,audio,movies} 逐文件解密。

加密形态："enc" 头 + padding 长度 + Twofish-CBC（复用 engines.pgmmv.crypto / pgmdec）；
明文文件（无 enc 头）直接复制。
"""

from pathlib import Path

KIND_DIR = {"cg": "img", "audio": "audio", "video": "movies"}


def extract(game_dir, out_dir, kinds, options, progress, engine_id, cancel=None):
    from ..engines.pgmmv import crypto

    game_dir = Path(game_dir)
    res = game_dir / "Resources"
    info = res / "data" / "info.json"
    report = {
        "engine": engine_id,
        "out_dir": str(out_dir),
        "errors": [],
        **{k: {"files": 0, "bytes": 0, "decrypted": 0, "copied": 0} for k in kinds},
    }

    tasks = []
    for kind in kinds:
        root = res / KIND_DIR[kind]
        if not root.is_dir():
            continue
        for fp in sorted(root.rglob("*")):
            if fp.is_file():
                tasks.append((kind, fp, root))

    key = None
    key_failed = False
    total = len(tasks)
    for i, (kind, fp, root) in enumerate(tasks):
        if cancel and i % 10 == 0 and cancel():
            report["cancelled"] = True
            break
        if progress and (i % 20 == 0 or i == total - 1):
            progress(f"{kind}: {fp.name}", i + 1, total)
        try:
            data = fp.read_bytes()
            decrypted = False
            if crypto.is_encrypted(data):
                if key is None and not key_failed:
                    try:
                        key = crypto.load_resource_key(info)
                    except Exception as e:
                        report["errors"].append(f"无法取得解密密钥: {e}")
                        key_failed = True
                if key is None:
                    continue
                data = crypto.decrypt_resource(data, key)
                decrypted = True
            dest = Path(out_dir) / kind / fp.relative_to(root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            st = report[kind]
            st["files"] += 1
            st["bytes"] += len(data)
            st["decrypted" if decrypted else "copied"] += 1
        except Exception as e:
            report["errors"].append(f"{fp.name}: {e}")
    return report
