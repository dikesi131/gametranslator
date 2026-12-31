"""游戏库扫描/汉化状态识别测试。"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from _server import FIXTURE_GAME, TestServer, ensure_fixtures  # noqa: E402


def _mk_unity(game: Path, *, readme="", streaming_zh=False):
    data_dir = game / "Game_Data"
    (data_dir / "Managed").mkdir(parents=True)
    (data_dir / "Managed" / "Assembly-CSharp.dll").write_bytes(b"x")
    (data_dir / "globalgamemanagers").write_bytes(b"x")
    (game / "UnityPlayer.dll").write_bytes(b"x")
    if streaming_zh:
        lang = data_dir / "StreamingAssets" / "Lang"
        lang.mkdir(parents=True)
        (lang / "简体中文.txt").write_text("中文", encoding="utf-8")
    if readme:
        (game / "README.md").write_text(readme, encoding="utf-8")


def main():
    ensure_fixtures()
    tmp = Path(tempfile.mkdtemp())
    try:
        root = tmp / "library"
        root.mkdir()

        _mk_unity(root / "unity_builtin", streaming_zh=True)
        _mk_unity(root / "unity_patch", readme="# 简体中文补丁\n")
        (root / "unity_patch" / "BepInEx" / "plugins" / "NatsunoAto.FontPlugin").mkdir(parents=True)

        godot = root / "godot_game"
        godot.mkdir()
        (godot / "Game.pck").write_bytes(b"GDPC")
        (godot / "Game.exe").write_bytes(b"x")

        patch = root / "some_patch"
        (patch / "payload").mkdir(parents=True)
        (patch / "安装.bat").write_text("echo hi", encoding="utf-8")

        (root / "backup.zip").write_bytes(b"PK")

        shutil.copytree(FIXTURE_GAME, root / "rmmv_jp")
        shutil.copytree(FIXTURE_GAME, root / "rmmv_mtool")
        (root / "rmmv_mtool" / "翻译文件.json").write_text(
            json.dumps({"こんにちは、\n世界！": "你好，\n世界！"}, ensure_ascii=False),
            encoding="utf-8",
        )

        with TestServer() as c:
            r = c.get("/api/inventory", params={"root": str(root)}).json()
            by = {e["name"]: e for e in r["entries"]}
            assert by["unity_builtin"]["status"] == "zh_builtin", by["unity_builtin"]
            assert by["unity_patch"]["status"] == "zh_patch", by["unity_patch"]
            assert by["godot_game"]["status"] == "unsupported", by["godot_game"]
            assert by["some_patch"]["status"] == "not_game"
            assert by["backup.zip"]["status"] == "not_game"
            assert by["rmmv_jp"]["status"] == "partial", by["rmmv_jp"]
            assert by["rmmv_mtool"]["status"] == "mtool_ready", by["rmmv_mtool"]
            assert by["rmmv_mtool"]["mtool"]["entries"] == 1
            assert "导入" in by["rmmv_mtool"]["suggestion"]
            assert "内置中文" in by["unity_builtin"]["suggestion"]
            assert "暂不支持" in by["godot_game"]["suggestion"]
        print("=== INVENTORY TESTS PASSED ===")
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    main()
