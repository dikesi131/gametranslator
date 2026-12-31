"""生成测试夹具：RPG Maker MV/MZ + PGMMV（合成数据，覆盖各类文本载体）"""

import base64
import json
import os
import tempfile
from pathlib import Path

FIXTURE_ROOT = Path(
    os.environ.get("GT_TEST_ROOT") or Path(tempfile.gettempdir()) / "gt-test-fixtures"
)
base = FIXTURE_ROOT / "game" / "data"
base.mkdir(parents=True, exist_ok=True)


def w(name, obj):
    (base / name).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def cmd(code, params):
    return {"code": code, "indent": None, "parameters": params}


w(
    "System.json",
    {
        "gameTitle": "テストクエスト",
        "boatName": "小舟",
        "shipName": "船",
        "airshipName": "飞空艇",
        "currencyUnit": "G",
        "elements": [None, "火", "冰"],
        "skillTypes": [None, "魔法"],
        "weaponTypes": [None, "剑"],
        "armorTypes": [None, "一般"],
        "equipTypes": [None, "武器", "盾"],
        "switches": [None, "开场完成"],
        "variables": [None, "分数"],
        "terms": {
            "basic": ["等级", "HP", "MP", "最大HP", "最大MP", "攻击", "防御", "特技"],
            "commands": ["战斗", "逃跑", "攻击", "防御", "物品", "技能"],
            "params": [
                "最大HP",
                "最大MP",
                "攻击力",
                "防御力",
                "魔法攻击",
                "魔法防御",
                "敏捷",
                "幸运",
            ],
            "messages": {
                "actorDamage": "%1受到了%2点伤害！",
                "levelUp": "%1升到了%2！",
                "partyName": "%1的队伍",
                "alwaysDash": "始终奔跑",
            },
        },
    },
)

w("MapInfos.json", [None, {"id": 1, "name": "初始之村", "order": 1, "parentId": 0}])

w(
    "Actors.json",
    [
        None,
        {
            "id": 1,
            "name": "哈罗德",
            "nickname": "勇者",
            "description": "desc",
            "profile": "主角简介",
            "note": "<tag>",
            "classId": 1,
        },
    ],
)
w("Classes.json", [None, {"id": 1, "name": "勇者", "note": ""}])
w(
    "Skills.json",
    [
        None,
        {
            "id": 1,
            "name": "火焰",
            "description": "造成%1点火焰伤害。",
            "message1": "%1咏唱了%2！",
            "message2": "",
            "note": "<mp>10",
        },
    ],
)
w("Items.json", [None, {"id": 1, "name": "药水", "description": "恢复%1点HP", "note": ""}])
w("Weapons.json", [None, {"id": 1, "name": "青铜剑", "description": "", "note": ""}])
w("Armors.json", [None, {"id": 1, "name": "布衣", "description": "", "note": ""}])
w("Enemies.json", [None, {"id": 1, "name": "史莱姆", "note": ""}])
w(
    "States.json",
    [
        None,
        {
            "id": 1,
            "name": "中毒",
            "message1": "%1中毒了！",
            "message2": "",
            "message3": "",
            "message4": "",
            "note": "",
        },
    ],
)
w("Tilesets.json", [{"id": 1, "name": "野外", "note": ""}])
w("Animations.json", [{"id": 1, "name": "Slash1"}])

w(
    "Troops.json",
    [
        None,
        {
            "id": 1,
            "name": "史莱姆x2",
            "members": [],
            "pages": [
                {
                    "conditions": {},
                    "span": 0,
                    "list": [cmd(101, ["", 0, 0, 2]), cmd(401, ["敌人逃走了！"]), cmd(0, [])],
                }
            ],
        },
    ],
)

w(
    "CommonEvents.json",
    [
        None,
        {
            "id": 1,
            "name": "开场",
            "trigger": 0,
            "switchId": 1,
            "list": [
                cmd(101, ["Actor1", 0, 0, 2]),
                cmd(401, ["こんにちは、"]),
                cmd(401, ["世界！"]),
                cmd(102, [["はい", "いいえ"], 1, 0, 2, 0]),
                cmd(402, [0, "はい"]),
                cmd(403, []),
                cmd(404, []),
                cmd(105, [3, 0, 2, 3]),
                cmd(405, ["滚动文本一行"]),
                cmd(108, ["dev note"]),
                cmd(408, ["second line"]),
                cmd(355, ["$gameMessage.add('hi')"]),
                cmd(655, ["// more"]),
                cmd(320, [1, "新哈罗德"]),
                cmd(0, []),
            ],
        },
    ],
)

w(
    "Map001.json",
    {
        "autoplayBgm": False,
        "data": [],
        "width": 20,
        "height": 15,
        "events": [
            None,
            {
                "id": 1,
                "name": "村长",
                "x": 0,
                "y": 0,
                "pages": [
                    {
                        "conditions": {},
                        "image": {},
                        "list": [
                            cmd(101, ["", 0, 0, 2]),
                            cmd(401, ["欢迎来到村子。"]),
                            cmd(356, ["YEP_MessageCore width 50"]),
                            cmd(
                                357,
                                [
                                    "PluginA",
                                    "ShowText",
                                    "code123",
                                    {"text": "MZ插件文本", "num": "5", "flag": "true"},
                                ],
                            ),
                            cmd(324, [1, "小勇者"]),
                            cmd(0, []),
                        ],
                        "moveRoute": {"list": [{"code": 0, "parameters": []}]},
                    }
                ],
            },
        ],
    },
)

print("fixtures ->", base)

# ---------- PGMMV 夹具（明文 project.json，覆盖提取/回填/letterLayout 扩充链路） ----------
pg_base = FIXTURE_ROOT / "pgmmv_game" / "Resources" / "data"
pg_base.mkdir(parents=True, exist_ok=True)

(pg_base / "info.json").write_text(
    json.dumps({"title": "测试PGMMV", "key": base64.b64encode(b"0123456789abcdef").decode()}),
    encoding="utf-8",
)

pgmmv_project = {
    "version": "1.0.0",
    "gameVersion": "0.1.0",
    "initialLocale": "ja_JP",
    "gameInformation": {"title": "测试PGMMV工程"},
    "fontList": [
        {
            "name": "font1",
            "letterLayout": "ABCDEFGHIJKLMNOPQRSTUVWXYZ\nあいうえおカキクケコ\n漢字テスト",
        },
        {"name": "font2"},
    ],
    "localeSettings": {"ja_JP": {"letterLayout": "ABCDEFGHIJKLMNOPQRSTUVWXYZ\nあいうえお"}},
    "textList": [
        {"id": 1, "text": {"ja_JP": "こんにちは、世界！"}},
        {"id": 2, "text": {"ja_JP": "見慣れた教室。\n聞き慣れた声。"}},
        {"id": 3, "text": {"ja_JP": ""}},
    ],
    "sceneList": [
        {
            "name": "开场",
            "children": [
                {
                    "name": "对话事件1",
                    "text": {"ja_JP": "俺が勝ったらサキ先生のパンツ持ってきてくれよ。"},
                },
                {"name": "无文本", "value": 1},
            ],
        }
    ],
    "objectList": [{"name": "黑板", "children": [{"text": {"ja_JP": "黒板の文字"}}]}],
    "variableList": [{"name": "变量A", "memo": "编辑器备注不提取"}],
    "switchList": [{"name": "开关B"}],
}
(pg_base / "project.json").write_text(
    json.dumps(pgmmv_project, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
)

print("pgmmv fixtures ->", pg_base)
