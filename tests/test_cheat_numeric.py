"""Unity ES3 / 通用 JSON 离线数值编辑测试（解析、定点替换、发现、备份恢复、API）。

用法：uv run python tests/test_cheat_numeric.py
所有修改均在临时目录/临时 HOME 中进行，不触碰真实游戏存档。
"""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from _server import TestServer  # noqa: E402

from backend.cheat import numeric_text, unity_save  # noqa: E402

STRICT_TEXT = (
    json.dumps(
        {
            "SAVE_DATA": {
                "__type": "SaveData,Assembly-CSharp",
                "value": {
                    "BgmVolume": 1,
                    "IntroTextSpeedLevel": 3,
                    "IsIntroTextInstant": False,
                    "Title": "Hello",
                    "Ratio": 1.5,
                    "List": [1, 2.25, True, "x"],
                },
            },
            "SystemData": {
                "highestReachedPhase": {"__type": "int", "value": 5},
                "money": {"__type": "int", "value": 263},
                "flag": {"__type": "bool", "value": True},
            },
        },
        ensure_ascii=False,
        indent=2,
    )
    + "\n"
)

LENIENT_TEXT = '''{
\t"isRaining" : {
\t\t"__type" : "bool",
\t\t"value" : false
\t},
\t"dialogueVariables" : {
\t\t"__type" : "System.Collections.Generic.Dictionary`2[[System.String, mscorlib]],mscorlib",
\t\t"value" : {"Alert":{
\t\t\t\t"__type" : "string"""
\t\t\t},"dialogday":{
\t\t\t\t"__type" : "float"40
\t\t\t},"ScreenID":{
\t\t\t\t"__type" : "string""title"
\t\t\t},"ActionPoints":{
\t\t\t\t"__type" : "string""50"
\t\t\t},"advancetime":{
\t\t\t\t"__type" : "bool"false
\t\t\t}
\t\t}
\t},
\t"currencyData" : {
\t\t"__type" : "CurrencyManager+SaveData,Assembly-CSharp",
\t\t"value" : {
\t\t\t"money" : 263
\t\t}
\t}
}
'''


def test_numeric_text():
    fields = numeric_text.scan_numeric_fields(STRICT_TEXT)
    by_path = {row["path"]: row for row in fields}
    assert by_path["SAVE_DATA.BgmVolume"]["value"] == 1
    assert by_path["SAVE_DATA.BgmVolume"]["value_type"] == "int"
    assert by_path["SAVE_DATA.Ratio"]["value"] == 1.5
    assert by_path["SAVE_DATA.Ratio"]["value_type"] == "float"
    assert by_path["SAVE_DATA.List[0]"]["value"] == 1
    assert by_path["SAVE_DATA.List[1]"]["value"] == 2.25
    assert by_path["SystemData.highestReachedPhase"]["value"] == 5
    assert by_path["SystemData.money"]["value"] == 263
    assert "SAVE_DATA.IsIntroTextInstant" not in by_path
    assert "SAVE_DATA.Title" not in by_path
    assert "SAVE_DATA.List[2]" not in by_path
    assert "SystemData.flag" not in by_path

    new_text, changed = numeric_text.apply_numeric_updates(
        STRICT_TEXT,
        {
            "SAVE_DATA.BgmVolume": 5,
            "SAVE_DATA.Ratio": 2,
            "SAVE_DATA.List[1]": 3.5,
            "SystemData.highestReachedPhase": 9,
        },
    )
    assert set(changed) == {
        "SAVE_DATA.BgmVolume",
        "SAVE_DATA.Ratio",
        "SAVE_DATA.List[1]",
        "SystemData.highestReachedPhase",
    }
    parsed = json.loads(new_text)
    assert parsed["SAVE_DATA"]["value"]["BgmVolume"] == 5
    assert parsed["SAVE_DATA"]["value"]["Ratio"] == 2.0
    assert parsed["SAVE_DATA"]["value"]["List"][1] == 3.5
    assert parsed["SystemData"]["highestReachedPhase"]["value"] == 9
    assert '"Ratio": 2.0' in new_text
    assert new_text.endswith("\n")
    assert len(new_text.splitlines()) == len(STRICT_TEXT.splitlines())

    for patch in (
        {"SAVE_DATA.Title": 1},
        {"SAVE_DATA.BgmVolume": 1.5},
        {"SAVE_DATA.BgmVolume": True},
        {"NoSuch.Path": 1},
    ):
        try:
            numeric_text.apply_numeric_updates(STRICT_TEXT, patch)
        except ValueError:
            pass
        else:
            raise AssertionError(f"应拒绝非法修改: {patch}")

    same, changed_same = numeric_text.apply_numeric_updates(STRICT_TEXT, {"SAVE_DATA.BgmVolume": 1})
    assert same == STRICT_TEXT and changed_same == []

    lenient_fields = numeric_text.scan_numeric_fields(LENIENT_TEXT)
    by_lenient = {row["path"]: row for row in lenient_fields}
    assert by_lenient["dialogueVariables.dialogday"]["value"] == 40
    assert by_lenient["dialogueVariables.dialogday"]["value_type"] == "float"
    assert by_lenient["currencyData.money"]["value"] == 263
    assert set(by_lenient) == {
        "dialogueVariables.dialogday",
        "currencyData.money",
    }
    updated, changed = numeric_text.apply_numeric_updates(
        LENIENT_TEXT,
        {"dialogueVariables.dialogday": 55.5, "currencyData.money": 999},
    )
    assert set(changed) == {
        "dialogueVariables.dialogday",
        "currencyData.money",
    }
    assert '"__type" : "float"55.5' in updated
    assert '"__type" : "string""title"' in updated
    assert '"__type" : "string""50"' in updated
    assert '"__type" : "bool"false' in updated
    assert '"money" : 999' in updated
    again = {row["path"]: row for row in numeric_text.scan_numeric_fields(updated)}
    assert again["dialogueVariables.dialogday"]["value"] == 55.5
    assert again["currencyData.money"]["value"] == 999
    try:
        numeric_text.apply_numeric_updates(LENIENT_TEXT, {"dialogueVariables.ActionPoints": 1})
    except ValueError:
        pass
    else:
        raise AssertionError("字符串类型字段不应被视为数值字段")
    print("[1] JSON / 严格 ES3 / 非严格 ES3 数值扫描与定点替换 OK")


def make_unity_game(tmp: Path) -> tuple[Path, Path]:
    game = tmp / "unity_game"
    data = game / "UnityGame_Data"
    (data / "Managed").mkdir(parents=True)
    (game / "UnityPlayer.dll").write_bytes(b"fake-unity-player")
    (data / "globalgamemanagers").write_bytes(b"fake")
    (data / "app.info").write_text("TestCompany\nTestProduct\n", encoding="utf-8")

    home = tmp / "home"
    save_root = (
        home / ".local/share/Steam/steamapps/compatdata/999999/pfx/drive_c/users/"
        "steamuser/AppData/LocalLow/TestCompany/TestProduct"
    )
    (save_root / "Product").mkdir(parents=True)
    (save_root / "SaveFile.es3").write_text(STRICT_TEXT, encoding="utf-8")
    (save_root / "Product" / "save_0.es3").write_text(LENIENT_TEXT, encoding="utf-8")
    backup = save_root / "Product" / "_translator_backups"
    backup.mkdir(parents=True)
    (backup / "other.es3.ignored.bak").write_text("backup", encoding="utf-8")
    return game, home


def test_unity_save_io():
    tmp = Path(tempfile.mkdtemp(prefix="gt-cheat-numeric-"))
    try:
        game, home = make_unity_game(tmp)
        company, product = unity_save.read_app_info(game)
        assert (company, product) == ("TestCompany", "TestProduct")
        listing = unity_save.list_saves(game, home=home)
        assert listing["company"] == "TestCompany"
        assert listing["product"] == "TestProduct"
        by_rel = {row["rel_path"]: row for row in listing["saves"]}
        assert set(by_rel) == {"SaveFile.es3", "Product/save_0.es3"}, by_rel
        assert by_rel["SaveFile.es3"]["format"] == "es3-strict-json"
        assert by_rel["Product/save_0.es3"]["format"] == "es3-lenient-json"
        assert by_rel["SaveFile.es3"]["field_count"] >= 6
        save_id = by_rel["Product/save_0.es3"]["id"]
        detail = unity_save.read_save(game, save_id, home=home)
        paths = {row["path"]: row for row in detail["fields"]}
        assert paths["dialogueVariables.dialogday"]["value"] == 40
        assert paths["currencyData.money"]["value"] == 263
        assert detail["backups"] == []

        save_path = Path(detail["directory"]) / detail["file"]
        before = save_path.read_bytes()
        updated = unity_save.update_save(
            game,
            save_id,
            {"dialogueVariables.dialogday": 88.25, "currencyData.money": 1234},
            home=home,
        )
        assert set(updated["updated_paths"]) == {
            "dialogueVariables.dialogday",
            "currencyData.money",
        }
        backup = updated["backup"]
        assert backup and updated["backups"][0] == backup
        backup_file = Path(detail["directory"]) / "_translator_backups" / backup
        assert backup_file.read_bytes() == before
        after_text = save_path.read_text(encoding="utf-8")
        assert '"__type" : "float"88.25' in after_text
        assert '"money" : 1234' in after_text
        assert '"__type" : "string""title"' in after_text
        after_again = {
            row["path"]: row for row in unity_save.read_save(game, save_id, home=home)["fields"]
        }
        assert after_again["dialogueVariables.dialogday"]["value"] == 88.25
        assert after_again["currencyData.money"]["value"] == 1234

        # 非法修改不写文件、不产生新备份
        before_bad = save_path.read_bytes()
        try:
            unity_save.update_save(game, save_id, {"currencyData.money": 1.5}, home=home)
        except ValueError:
            pass
        else:
            raise AssertionError("应拒绝把 int 字段改成 float")
        assert save_path.read_bytes() == before_bad

        # 恢复时先为当前文件创建安全备份
        restored = unity_save.restore_save(game, save_id, backup, home=home)
        assert restored["restored_from"] == backup
        assert restored["safety_backup"]
        assert save_path.read_bytes() == before
        assert len(restored["backups"]) == 2
        print("[2] Unity LocalLow 发现、数值修改、自动备份与恢复 OK")
    finally:
        shutil.rmtree(tmp)
    return


def test_numeric_api():
    tmp = Path(tempfile.mkdtemp(prefix="gt-cheat-numeric-api-"))
    old_home = os.environ.get("GT_UNITY_SAVE_HOME")
    try:
        game, home = make_unity_game(tmp)
        os.environ["GT_UNITY_SAVE_HOME"] = str(home)
        with TestServer() as c:
            project = c.post("/api/projects", json={"game_dir": str(game)}).json()
            assert project["engine"] == "unity-mono", project
            pid = project["id"]

            # 旧 RPG Maker 接口对 Unity 项目保持拒绝
            assert c.get(f"/api/projects/{pid}/cheat/saves").status_code == 400
            assert c.get(f"/api/projects/{pid}/cheat/numeric/saves").status_code == 200

            listing = c.get(f"/api/projects/{pid}/cheat/numeric/saves").json()
            by_rel = {row["rel_path"]: row for row in listing["saves"]}
            assert set(by_rel) == {"SaveFile.es3", "Product/save_0.es3"}, by_rel
            save_id = by_rel["Product/save_0.es3"]["id"]
            detail = c.get(f"/api/projects/{pid}/cheat/numeric/saves/{save_id}").json()
            paths = {row["path"]: row for row in detail["fields"]}
            assert paths["currencyData.money"]["value"] == 263

            r = c.put(
                f"/api/projects/{pid}/cheat/numeric/saves/{save_id}",
                json={"updates": {"currencyData.money": 4321}},
            )
            assert r.status_code == 200, r.text
            updated = r.json()
            assert updated["backup"]
            assert updated["updated_paths"] == ["currencyData.money"]
            save_path = Path(detail["directory"]) / detail["file"]
            assert '"money" : 4321' in save_path.read_text(encoding="utf-8")
            assert (Path(detail["directory"]) / "_translator_backups" / updated["backup"]).is_file()

            bad = c.put(
                f"/api/projects/{pid}/cheat/numeric/saves/{save_id}",
                json={"updates": {"currencyData.money": "abc"}},
            )
            assert bad.status_code == 400
            assert '"money" : 4321' in save_path.read_text(encoding="utf-8")

            r = c.post(
                f"/api/projects/{pid}/cheat/numeric/saves/{save_id}/restore",
                json={"backup": updated["backup"]},
            )
            assert r.status_code == 200, r.text
            restored = r.json()
            assert restored["restored_from"] == updated["backup"]
            assert restored["safety_backup"]
            assert '"money" : 263' in save_path.read_text(encoding="utf-8")
            print("[3] Unity 数值编辑 API 列表/读取/修改/备份恢复 OK")
    finally:
        if old_home is None:
            os.environ.pop("GT_UNITY_SAVE_HOME", None)
        else:
            os.environ["GT_UNITY_SAVE_HOME"] = old_home
        shutil.rmtree(tmp)


def main():
    test_numeric_text()
    test_unity_save_io()
    test_numeric_api()
    print("\n=== CHEAT NUMERIC SAVE TESTS PASSED ===")


if __name__ == "__main__":
    main()
