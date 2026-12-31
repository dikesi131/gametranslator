"""RPG Maker MV/MZ 存档编辑器测试：LZString / zlib 编解码、列表、读取、修改、备份恢复。

用法：uv run python tests/test_cheat_save.py
"""

import json
import shutil
import sys
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from _server import TestServer  # noqa: E402

from backend.cheat import lzstring, save  # noqa: E402
from backend.engines.rpgmaker.hendrix import detect_layout  # noqa: E402

SYSTEM_MV = {
    "gameTitle": "测试 MV",
    "currencyUnit": "G",
    "switches": ["", "开关甲", "开关乙", "开关丙"],
    "variables": ["", "变量甲", "变量乙", "变量丙"],
}
ITEMS = [None, {"name": "药水"}, {"name": "解毒草"}, {"name": "新道具"}]
WEAPONS = [None, {"name": "短剑"}]
ARMORS = [None, {"name": "布衣"}, {"name": "皮甲"}]

MV_SAVE = {
    "system": {"_playtime": 123},
    "switches": {
        "_data": {"@c": 20, "@a": [None, True, None]},
        "@c": 21,
        "@": "Game_Switches",
    },
    "variables": {
        "_data": {"@c": 22, "@a": [None, 5]},
        "@c": 21,
        "@": "Game_Variables",
    },
    "actors": {
        "_data": {"@c": 26, "@a": [None, {"_level": 3, "_hp": 50}]},
        "@": "Game_Actors",
    },
    "party": {
        "_gold": 100,
        "_items": {"1": 2, "@c": 82},
        "_weapons": {"@c": 83},
        "_armors": {"2": 1, "@c": 84},
        "@": "Game_Party",
        "@c": 79,
    },
    "map": {"_mapId": 3},
    "custom": {"@c": 1, "@": "CustomThing", "keep": "原样"},
}

MZ_SAVE = {
    "switches": {"_data": [None, False, True], "@": "Game_Switches"},
    "variables": {"_data": [None, 7, 0], "@": "Game_Variables"},
    "actors": {"_data": [None, {"_level": 2}], "@": "Game_Actors"},
    "party": {"_gold": 500, "_items": {"1": 3}, "_weapons": {}, "_armors": {"2": 2}},
    "map": {"_mapId": 4},
    "customKeep": {"a": 1},
}


def test_lzstring():
    cases = [
        ("", "Q==="),
        ("hello", "BYUwNmD2Q==="),
        ('{"system":{"_gold":100}}', "N4IgzgnmAuCmC2IBcoD6BzA9gGwCbIEYAGIgX1KA"),
        ("日本語テスト🎉", "qemhpzR5UYYwyJ0MgTDIPBuEj9oA"),
    ]
    for text, expected in cases:
        got = lzstring.compress_to_base64(text)
        assert got == expected, (text, got, expected)
        assert lzstring.decompress_from_base64(expected) == text
    long_text = json.dumps({"k": "中文字符" * 200, "jp": "こんにちは"}, ensure_ascii=False)
    encoded = lzstring.compress_to_base64(long_text)
    assert lzstring.decompress_from_base64(encoded) == long_text
    print("[1] LZString 固定向量/长文本往返（与 JS lz-string 兼容）OK")


def make_mv_game(tmp: Path) -> Path:
    game = tmp / "mv_game"
    data = game / "www" / "data"
    save_dir = game / "www" / "save"
    data.mkdir(parents=True)
    (game / "www" / "js").mkdir(parents=True)
    save_dir.mkdir(parents=True)
    (game / "www" / "js" / "rpg_core.js").write_text("// mv\n", encoding="utf-8")
    (data / "System.json").write_text(json.dumps(SYSTEM_MV, ensure_ascii=False), encoding="utf-8")
    (data / "Items.json").write_text(json.dumps(ITEMS, ensure_ascii=False), encoding="utf-8")
    (data / "Weapons.json").write_text(json.dumps(WEAPONS, ensure_ascii=False), encoding="utf-8")
    (data / "Armors.json").write_text(json.dumps(ARMORS, ensure_ascii=False), encoding="utf-8")
    raw = save.encode_save(MV_SAVE, "MV", "lzbase64")
    (save_dir / "file1.rpgsave").write_bytes(raw)
    (save_dir / "file2.rpgsave").write_bytes(b"not-a-valid-save")
    return game


def make_mz_game(tmp: Path) -> Path:
    game = tmp / "mz_game"
    data = game / "data"
    save_dir = game / "save"
    (game / "js").mkdir(parents=True)
    data.mkdir()
    save_dir.mkdir()
    (game / "js" / "rmmz_core.js").write_text("// mz\n", encoding="utf-8")
    system = {
        "gameTitle": "测试 MZ",
        "currencyUnit": "円",
        "advanced": {"gameId": 1},
        "switches": ["", "剧情开关", "第二开关"],
        "variables": ["", "进度", "计数"],
    }
    (data / "System.json").write_text(json.dumps(system, ensure_ascii=False), encoding="utf-8")
    (data / "Items.json").write_text(json.dumps(ITEMS, ensure_ascii=False), encoding="utf-8")
    (data / "Weapons.json").write_text(json.dumps(WEAPONS, ensure_ascii=False), encoding="utf-8")
    (data / "Armors.json").write_text(json.dumps(ARMORS, ensure_ascii=False), encoding="utf-8")
    (save_dir / "file1.rmmzsave").write_bytes(save.encode_save(MZ_SAVE, "MZ", "zlib_mojibake"))
    # 兼容直接写入原始 zlib 流的 MZ 存档
    raw_obj = dict(MZ_SAVE)
    raw_obj["party"] = {**MZ_SAVE["party"], "_gold": 777}
    raw_text = json.dumps(raw_obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    (save_dir / "file9.rmmzsave").write_bytes(zlib.compress(raw_text, 1))
    return game


def test_mz_codec_unit():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = make_mz_game(tmp)
        layout = detect_layout(game)
        assert layout.engine == "MZ"
        # 模拟 MZ 游戏端读取：utf8 字符串 -> 逐字符 byte -> zlib.inflate
        raw = (game / "save" / "file1.rmmzsave").read_bytes()
        text = raw.decode("utf-8")
        inflated = zlib.decompress(bytes(ord(ch) for ch in text))
        obj = json.loads(inflated)
        assert obj["party"]["_gold"] == 500
        assert save.decode_save_bytes(raw, "MZ")[1] == "zlib_mojibake"
        assert save.decode_save_bytes((game / "save" / "file9.rmmzsave").read_bytes(), "MZ")[1] == (
            "zlib_raw"
        )
    finally:
        shutil.rmtree(tmp)
    print("[2] MZ zlib/mojibake 与 raw zlib 编解码 OK")


def main():
    test_lzstring()
    test_mz_codec_unit()

    tmp = Path(tempfile.mkdtemp(prefix="gt-cheat-save-test-"))
    try:
        mv_game = make_mv_game(tmp)
        mz_game = make_mz_game(tmp)
        mv_raw = (mv_game / "www" / "save" / "file1.rpgsave").read_bytes()
        mz_raw = (mz_game / "save" / "file1.rmmzsave").read_bytes()

        with TestServer() as c:
            mv = c.post("/api/projects", json={"game_dir": str(mv_game)}).json()
            mz = c.post("/api/projects", json={"game_dir": str(mz_game)}).json()
            assert mv["engine"] == "rpgmaker-mv" and mz["engine"] == "rpgmaker-mz"

            # ---- MV 列表 / 读取 ----
            r = c.get(f"/api/projects/{mv['id']}/cheat/saves").json()
            assert r["exists"] and r["engine"] == "MV", r
            by_slot = {s["slot"]: s for s in r["saves"]}
            assert set(by_slot) == {"file1", "file2"}, by_slot
            assert by_slot["file1"]["gold"] == 100 and by_slot["file1"]["map_id"] == 3
            assert "error" in by_slot["file2"]

            detail = c.get(f"/api/projects/{mv['id']}/cheat/saves/file1").json()
            assert detail["gold"] == 100 and detail["currency_unit"] == "G"
            assert detail["items"] == [{"id": 1, "name": "药水", "count": 2}], detail["items"]
            assert detail["armors"] == [{"id": 2, "name": "皮甲", "count": 1}]
            sw = {x["id"]: x for x in detail["switches"]}
            assert sw[1]["name"] == "开关甲" and sw[1]["value"] is True
            assert sw[2]["name"] == "开关乙" and not sw[2]["value"]
            va = {x["id"]: x for x in detail["variables"]}
            assert va[1]["name"] == "变量甲" and va[1]["value"] == 5
            assert {x["id"] for x in detail["catalogs"]["items"]} == {1, 2, 3}

            # 损坏/非法槽位
            assert c.get(f"/api/projects/{mv['id']}/cheat/saves/file2").status_code == 400
            assert c.get(f"/api/projects/{mv['id']}/cheat/saves/bad").status_code == 400

            # ---- MV 修改 ----
            patch = {
                "gold": 999,
                "items": {"1": 5, "2": 0, "3": 1},
                "weapons": {"1": 4},
                "armors": {"1": 2},
                "switches": {"1": False, "2": True, "3": True},
                "variables": {"1": 42, "2": -7},
            }
            r = c.put(f"/api/projects/{mv['id']}/cheat/saves/file1", json=patch)
            assert r.status_code == 200, r.text
            upd = r.json()
            assert upd["gold"] == 999
            assert {x["id"]: x["count"] for x in upd["items"]} == {1: 5, 3: 1}
            assert upd["weapons"] == [{"id": 1, "name": "短剑", "count": 4}]
            assert {x["id"]: x["count"] for x in upd["armors"]} == {1: 2, 2: 1}
            sw = {x["id"]: x["value"] for x in upd["switches"]}
            assert sw[1] is False and sw[2] is True and sw[3] is True
            va = {x["id"]: x["value"] for x in upd["variables"]}
            assert va[1] == 42 and va[2] == -7
            backup = upd["backup"]
            assert backup and upd["backups"][0] == backup

            modified_raw = (mv_game / "www" / "save" / "file1.rpgsave").read_bytes()
            assert modified_raw != mv_raw
            backup_path = mv_game / "www" / "save" / "_translator_backups" / backup
            assert backup_path.read_bytes() == mv_raw

            obj, _codec = save.decode_save_bytes(modified_raw, "MV")
            assert obj["party"]["_gold"] == 999
            assert obj["party"]["_items"]["1"] == 5 and obj["party"]["_items"]["3"] == 1
            assert "2" not in obj["party"]["_items"]
            assert obj["party"]["_items"]["@c"] == 82
            assert obj["party"]["@"] == "Game_Party"
            assert obj["actors"] == MV_SAVE["actors"]
            assert obj["custom"] == MV_SAVE["custom"]
            assert obj["system"] == MV_SAVE["system"]
            arr = obj["switches"]["_data"]["@a"]
            assert arr[1] is False and arr[2] is True and arr[3] is True
            varr = obj["variables"]["_data"]["@a"]
            assert varr[1] == 42 and varr[2] == -7

            # 非法修改被拒绝
            for bad_patch in (
                {"gold": -1},
                {"items": {"99": 1}},
                {"items": {"1": 10000}},
                {"variables": {"1": 1_000_000_000}},
            ):
                rr = c.put(f"/api/projects/{mv['id']}/cheat/saves/file1", json=bad_patch)
                assert rr.status_code == 400, (bad_patch, rr.status_code, rr.text)

            # 恢复备份：恢复为原始存档，同时当前修改版也被备份
            r = c.post(
                f"/api/projects/{mv['id']}/cheat/saves/file1/restore",
                json={"backup": backup},
            )
            assert r.status_code == 200, r.text
            restored = r.json()
            assert restored["gold"] == 100 and restored["restored_from"] == backup
            assert restored["safety_backup"]
            assert (mv_game / "www" / "save" / "file1.rpgsave").read_bytes() == mv_raw
            safety = mv_game / "www" / "save" / "_translator_backups" / restored["safety_backup"]
            assert safety.read_bytes() == modified_raw

            # ---- MZ 列表 / 读取 / 修改 ----
            r = c.get(f"/api/projects/{mz['id']}/cheat/saves").json()
            by_slot = {s["slot"]: s for s in r["saves"]}
            assert set(by_slot) == {"file1", "file9"}, by_slot
            assert by_slot["file1"]["gold"] == 500 and by_slot["file1"]["map_id"] == 4
            assert by_slot["file9"]["gold"] == 777

            detail = c.get(f"/api/projects/{mz['id']}/cheat/saves/file1").json()
            assert detail["gold"] == 500 and detail["currency_unit"] == "円"
            assert {x["id"]: x["value"] for x in detail["switches"]}[2] is True
            assert {x["id"]: x["value"] for x in detail["variables"]}[1] == 7

            patch = {
                "gold": 1234,
                "items": {"1": 1, "2": 0, "3": 8},
                "weapons": {"1": 1},
                "switches": {"1": True, "2": False},
                "variables": {"1": 99, "2": 12},
            }
            r = c.put(f"/api/projects/{mz['id']}/cheat/saves/file1", json=patch)
            assert r.status_code == 200, r.text
            upd = r.json()
            assert upd["gold"] == 1234
            mz_modified = (mz_game / "save" / "file1.rmmzsave").read_bytes()
            assert mz_modified != mz_raw
            # 模拟游戏端读取 MZ 存档
            text = mz_modified.decode("utf-8")
            game_obj = json.loads(zlib.decompress(bytes(ord(ch) for ch in text)))
            assert game_obj["party"]["_gold"] == 1234
            assert game_obj["party"]["_items"] == {"1": 1, "3": 8}
            assert game_obj["party"]["_weapons"] == {"1": 1}
            assert game_obj["customKeep"] == {"a": 1}
            assert game_obj["switches"]["_data"][1] is True
            assert game_obj["switches"]["_data"][2] is False
            assert game_obj["variables"]["_data"][1] == 99
            assert game_obj["variables"]["_data"][2] == 12
            assert save.decode_save_bytes(mz_modified, "MZ")[1] == "zlib_mojibake"
            assert (mz_game / "save" / "_translator_backups" / upd["backup"]).read_bytes() == mz_raw

        print("[3] MV/MZ 存档 API 列表/读取/编辑/校验/备份/恢复 OK")
        print("=== CHEAT SAVE TESTS PASSED ===")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
