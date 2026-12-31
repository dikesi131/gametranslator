"""游戏库扫描/汉化状态识别测试。"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from _server import FIXTURE_GAME, TestServer, ensure_fixtures  # noqa: E402

from backend.engines.godot import pck  # noqa: E402


def _mk_unity(game: Path, *, readme="", streaming_zh=False, il2cpp=False):
    data_dir = game / "Game_Data"
    if il2cpp:
        meta = data_dir / "il2cpp_data" / "Metadata"
        meta.mkdir(parents=True)
        (meta / "global-metadata.dat").write_bytes(b"\xaf\x1b\xb1\xfa")
        (game / "GameAssembly.dll").write_bytes(b"x")
    else:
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

        _mk_unity(root / "unity_il2cpp", il2cpp=True)
        _mk_unity(root / "unity_il2cpp_patch", il2cpp=True)
        plugin = root / "unity_il2cpp_patch" / "BepInEx" / "plugins" / "SomePlugin"
        plugin.mkdir(parents=True)
        (plugin / "README.txt").write_text("# 简体中文补丁\n字体插件\n", encoding="utf-8")

        godot_broken = root / "godot_broken"
        godot_broken.mkdir()
        (godot_broken / "Game.pck").write_bytes(b"GDPC")
        (godot_broken / "Game.exe").write_bytes(b"x")

        godot_jp = root / "godot_jp"
        godot_jp.mkdir()
        pck.build_pck(
            {"tyrano/data/scenario/scene1.ks": "こんにちは\n".encode()},
            godot_jp / "Game.pck",
        )
        (godot_jp / "Game.exe").write_bytes(b"x")

        godot_zh = root / "godot_zh"
        godot_zh.mkdir()
        pck.build_pck(
            {"tyrano/data/scenario/scene1.ks": "你好\n".encode()},
            godot_zh / "Game.pck",
        )
        (godot_zh / "Game.exe").write_bytes(b"x")

        patch = root / "some_patch"
        (patch / "payload").mkdir(parents=True)
        (patch / "安装.bat").write_text("echo hi", encoding="utf-8")

        (root / "backup.zip").write_bytes(b"PK")

        shutil.copytree(FIXTURE_GAME, root / "rmmv_jp")
        cheat_init = root / "rmmv_jp" / "cheat" / "init"
        cheat_init.mkdir(parents=True)
        (cheat_init / "import.js").write_text("// cheat\n", encoding="utf-8")
        (root / "rmmv_jp" / "cheat-version-description.json").write_text(
            '{"version":"1.14.1"}', encoding="utf-8"
        )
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
            assert by["unity_il2cpp"]["engine"] == "unity-il2cpp", by["unity_il2cpp"]
            assert by["unity_il2cpp"]["status"] == "untranslated", by["unity_il2cpp"]
            assert "Il2CppDumper" in by["unity_il2cpp"]["suggestion"]
            assert by["unity_il2cpp_patch"]["engine"] == "unity-il2cpp", by["unity_il2cpp_patch"]
            assert by["unity_il2cpp_patch"]["status"] == "zh_patch", by["unity_il2cpp_patch"]
            assert any(
                "SomePlugin/README.txt" in e for e in by["unity_il2cpp_patch"]["evidence"]
            ), by["unity_il2cpp_patch"]
            assert "IL2CPP" in by["unity_il2cpp_patch"]["evidence"], by["unity_il2cpp_patch"]
            assert by["godot_broken"]["status"] == "unsupported", by["godot_broken"]
            assert by["godot_jp"]["engine"] == "godot", by["godot_jp"]
            assert by["godot_jp"]["status"] == "untranslated", by["godot_jp"]
            assert by["godot_jp"]["stats"]["ks_files"] == 1
            assert "提取 Godot PCK" in by["godot_jp"]["suggestion"]
            assert by["godot_zh"]["status"] == "zh_builtin", by["godot_zh"]
            assert "已是中文" in by["godot_zh"]["suggestion"]
            assert by["some_patch"]["status"] == "not_game"
            assert by["backup.zip"]["status"] == "not_game"
            assert by["rmmv_jp"]["status"] == "partial", by["rmmv_jp"]
            assert by["rmmv_jp"]["stats"]["cheat_version"] == "1.14.1", by["rmmv_jp"]
            assert "CheatUI已安装 v1.14.1" in by["rmmv_jp"]["evidence"], by["rmmv_jp"]
            assert by["rmmv_mtool"]["status"] == "mtool_ready", by["rmmv_mtool"]
            assert by["rmmv_mtool"]["mtool"]["entries"] == 1
            assert "导入" in by["rmmv_mtool"]["suggestion"]
            assert "内置中文" in by["unity_builtin"]["suggestion"]
            assert "暂不支持" in by["godot_broken"]["suggestion"]
        print("=== INVENTORY TESTS PASSED ===")
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    main()
