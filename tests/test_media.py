"""资源提取（backend/media）测试：

单元：RMMV 加密/明文、PGMMV 明文透传、引擎分发错误
真实游戏冒烟（通过 GT_TEST_PGMMV_GAME / GT_TEST_UNITY_GAME 指定，存在才跑）：
PGMMV 加密图片解密、Unity CG 导出

用法：uv run python tests/test_media.py
"""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.media import extract_media  # noqa: E402
from backend.media.rmmv import decrypt_mv  # noqa: E402

# 真实游戏路径只从环境变量读取，不写入仓库
PGMMV_GAME = (
    Path(os.environ["GT_TEST_PGMMV_GAME"]) if os.environ.get("GT_TEST_PGMMV_GAME") else None
)
UNITY_GAME = (
    Path(os.environ["GT_TEST_UNITY_GAME"]) if os.environ.get("GT_TEST_UNITY_GAME") else None
)

PNG = b"\x89PNG\r\n\x1a\n" + b"fakepngdata!" * 8
OGG = b"OggS" + b"fakeoggdata!" * 8
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"fakemp4data!" * 8


def mv_encrypt(data: bytes, key: bytes) -> bytes:
    head = b"RPGMV" + b"\x00" * 11
    body = bytearray(data)
    for i in range(min(16, len(body))):
        body[i] ^= key[i]
    return head + bytes(body)


def test_rmmv():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = tmp / "game"
        www = game / "www"
        key = bytes(range(16))
        (www / "data").mkdir(parents=True)
        (www / "data" / "System.json").write_text(
            json.dumps({"encryptionKey": key.hex(), "gameTitle": "T"}), encoding="utf-8"
        )
        (www / "img" / "pictures").mkdir(parents=True)
        (www / "audio" / "bgm").mkdir(parents=True)
        (www / "movies").mkdir(parents=True)
        (www / "img" / "pictures" / "plain.png").write_bytes(PNG)
        (www / "img" / "pictures" / "enc.rpgmvp").write_bytes(mv_encrypt(PNG, key))
        (www / "img" / "characters" / "mz.png_").parent.mkdir(parents=True)
        (www / "img" / "characters" / "mz.png_").write_bytes(mv_encrypt(PNG, key))
        (www / "audio" / "bgm" / "song.rpgmvo").write_bytes(mv_encrypt(OGG, key))
        (www / "movies" / "intro.rpgmvm").write_bytes(mv_encrypt(MP4, key))

        out = tmp / "out"
        rep = extract_media(game, out)
        assert rep["engine"] == "rpgmaker-mv", rep
        assert rep["cg"]["files"] == 3 and rep["cg"]["decrypted"] == 2 and rep["cg"]["copied"] == 1
        assert rep["audio"]["files"] == 1 and rep["video"]["files"] == 1
        assert not rep["errors"], rep["errors"]
        # 解密内容与扩展名还原
        assert (out / "cg" / "pictures" / "plain.png").read_bytes() == PNG
        assert (out / "cg" / "pictures" / "enc.png").read_bytes() == PNG  # rpgmvp → png
        assert (out / "cg" / "characters" / "mz.png").read_bytes() == PNG  # png_ → png
        assert (out / "audio" / "bgm" / "song.ogg").read_bytes() == OGG  # rpgmvo → ogg
        assert (out / "video" / "intro.mp4").read_bytes() == MP4  # rpgmvm → mp4(magic)
        # decrypt_mv 对明文透传
        assert decrypt_mv(PNG, key) == PNG
        print("[1] RMMV 提取 OK（明文复制 + 三种加密扩展解密还原 + magic 判型）")
    finally:
        shutil.rmtree(tmp)


def test_pgmmv_plain():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = tmp / "pg"
        data = game / "Resources" / "data"
        data.mkdir(parents=True)
        (data / "info.json").write_text(json.dumps({"title": "t", "key": ""}), encoding="utf-8")
        (data / "project.json").write_text("{}", encoding="utf-8")  # detect 依赖
        for kind_dir, blob in (("img", PNG), ("audio", OGG), ("movies", MP4)):
            d = game / "Resources" / kind_dir
            d.mkdir(parents=True)
            (d / "f.bin").write_bytes(blob)  # 明文（无 enc 头）→ 直接透传
        out = tmp / "out"
        rep = extract_media(game, out)
        assert rep["engine"] == "pgmmv", rep
        for k in ("cg", "audio", "video"):
            assert rep[k]["files"] == 1 and rep[k]["copied"] == 1, rep[k]
        assert (out / "cg" / "f.bin").read_bytes() == PNG
        print("[2] PGMMV 明文透传 OK")
    finally:
        shutil.rmtree(tmp)


def test_pgmmv_real_crypto():
    """真实 PGMMV 游戏：img 下首个加密文件应能解密出合法图片头（只读冒烟）"""
    if PGMMV_GAME is None:
        print("[3] 跳过：未配置 GT_TEST_PGMMV_GAME（无加密 PGMMV 游戏）")
        return
    img = PGMMV_GAME / "Resources" / "img"
    if not img.is_dir():
        print("[3] 跳过：GT_TEST_PGMMV_GAME 下没有 Resources/img")
        return
    from backend.engines.pgmmv import crypto

    key = crypto.load_resource_key(PGMMV_GAME / "Resources" / "data" / "info.json")
    target = next(
        (fp for fp in sorted(img.rglob("*")) if fp.is_file() and fp.stat().st_size > 64), None
    )
    assert target, "img 下无文件"
    data = target.read_bytes()
    if crypto.is_encrypted(data):
        dec = crypto.decrypt_resource(data, key)
        ok = (
            dec.startswith(b"\x89PNG")
            or dec.startswith(b"\xff\xd8\xff")
            or dec.startswith(b"BM")
            or dec[:4] == b"RIFF"
        )
        assert ok, f"解密后不是已知图片格式: {dec[:8].hex()}"
        print(f"[3] PGMMV 真实加密图片解密 OK: {target.name} → {dec[:4]!r}")
    else:
        print(f"[3] {target.name} 为明文，跳过解密验证")


def test_unity_real():
    """真实 Unity 游戏：仅提取 CG（贴图），验证 AssetStudioMod 导出链路"""
    data_dirs = (
        sorted(UNITY_GAME.glob("*_Data"))
        if UNITY_GAME is not None and UNITY_GAME.is_dir()
        else []
    )
    if not data_dirs:
        print("[4] 跳过：未配置 GT_TEST_UNITY_GAME（无 Unity 游戏）")
        return
    tmp = Path(tempfile.mkdtemp())
    try:
        rep = extract_media(UNITY_GAME, tmp / "out", kinds=["cg"])
        assert rep["engine"].startswith("unity"), rep
        assert rep["cg"]["files"] > 0, rep["cg"]
        sample = next((tmp / "out" / "cg").rglob("*.png"))
        assert sample.read_bytes().startswith(b"\x89PNG"), sample
        print(
            f"[4] Unity 真实游戏 CG 导出 OK: {rep['cg']['files']} 个文件 "
            f"{rep['cg']['bytes'] / 1048576:.1f} MB"
        )
    finally:
        shutil.rmtree(tmp)


def test_dispatch_error():
    tmp = Path(tempfile.mkdtemp())
    try:
        try:
            extract_media(tmp, tmp / "out")
            raise AssertionError("非游戏目录应报错")
        except ValueError as e:
            assert "无法识别引擎" in str(e)
        print("[5] 非游戏目录正确报错 OK")
    finally:
        shutil.rmtree(tmp)


def main():
    test_rmmv()
    test_pgmmv_plain()
    test_pgmmv_real_crypto()
    test_unity_real()
    test_dispatch_error()
    print("\n=== MEDIA TESTS PASSED ===")


if __name__ == "__main__":
    main()
