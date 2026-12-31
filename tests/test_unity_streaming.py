"""Unity StreamingAssets 语言表 + 噪声过滤测试。"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.engines.unity import streaming  # noqa: E402
from backend.engines.unity.adapter import (  # noqa: E402
    UnityAdapter,
    _is_noise_entry,
)


def _mk_game(tmp: Path) -> Path:
    game = tmp / "game"
    data = game / "Game_Data"
    (data / "Managed").mkdir(parents=True)
    (data / "Managed" / "Assembly-CSharp.dll").write_bytes(b"x")
    (data / "globalgamemanagers").write_bytes(b"x")
    (game / "UnityPlayer.dll").write_bytes(b"x")
    lang = data / "StreamingAssets" / "Lang"
    lang.mkdir(parents=True)
    zh = (
        "\ufeff# header\r\n"
        "[scene1]\r\n"
        "# こんにちは\r\n"
        "id.01 = 你好\r\n"
        "# さようなら\r\n"
        "id.02 = 再见\r\n"
        "id.03 = 早上好\r\n"
    )
    (lang / "简体中文.txt").write_bytes(zh.encode("utf-8"))
    (data / "StreamingAssets" / "セリフ集.txt").write_text(
        "[scene1]\nid.03 = おはよう\n", encoding="utf-8"
    )
    return game


def test_parse_extract_update():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = _mk_game(tmp)
        data = game / "Game_Data"
        entries = streaming.extract_entries(game, data, lang="zh-CN")
        by_id = {e["context"]["id"]: e for e in entries}
        assert by_id["id.01"]["source"] == "こんにちは"
        assert by_id["id.02"]["source"] == "さようなら"
        assert by_id["id.03"]["source"] == "おはよう"  # 无注释，回退セリフ集
        assert by_id["id.01"]["kind"] == "unity_lang"
        assert by_id["id.01"]["file"].endswith("StreamingAssets/Lang/简体中文.txt")

        path = data / "StreamingAssets" / "Lang" / "简体中文.txt"
        table = streaming.parse_table(path)
        assert table.bom and table.newline == "\r\n"
        text, matched, missing = streaming.update_table_text(
            table, {"id.01": "您好", "id.99": "不存在"}
        )
        assert matched == 1 and missing == ["id.99"]
        assert "id.01 = 您好" in text and "# こんにちは" in text
        assert "\r\n" in text and text.count("id.01") == 1
        print("[1] ID=text 解析/提取/写回 OK")
    finally:
        shutil.rmtree(tmp)


def test_langfile_inject_patch():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = _mk_game(tmp)
        entries = streaming.extract_entries(game, game / "Game_Data")
        for e in entries:
            e["translation"] = "中文-" + e["context"]["id"]
        out = tmp / "patch"
        a = UnityAdapter()
        result = a.inject(
            game,
            entries,
            out_dir=out,
            mode="patch",
            options={"formats": ["langfile"], "lang": "zh-CN"},
        )
        assert not result["errors"], result["errors"]
        assert result["strategies"]["langfile"]["updated"] == 3
        dest = out / "Game_Data" / "StreamingAssets" / "Lang" / "简体中文.txt"
        assert dest.is_file()
        text = dest.read_text(encoding="utf-8-sig")
        assert "id.01 = 中文-id.01" in text
        assert "# こんにちは" in text
        original = game / "Game_Data" / "StreamingAssets" / "Lang" / "简体中文.txt"
        assert "id.01 = 你好" in original.read_text(encoding="utf-8-sig")  # patch 不改原文件
        print("[2] Unity 语言表 patch 写回 OK")
    finally:
        shutil.rmtree(tmp)


def test_noise_filter():
    assert _is_noise_entry("AbashiriMincho SDF", ("m_text",), "こんにちは")
    assert _is_noise_entry("Flow", ("m_CharacterTable",), "こんにちは")
    assert _is_noise_entry("Flow", ("m_text",), "こんにちは" * 1000)
    assert _is_noise_entry("Flow", ("m_text",), "0123456789abcdef0123456789abcdef")
    assert not _is_noise_entry("Flow", ("m_text",), "名前を入力してください")

    tmp = Path(tempfile.mkdtemp())
    try:
        dump = tmp / "dump"
        dump.mkdir()
        (dump / "AbashiriMincho SDF.json").write_text(
            json.dumps({"m_text": "こんにちは"}, ensure_ascii=False), encoding="utf-8"
        )
        (dump / "Flow.json").write_text(
            json.dumps({"m_text": "名前を入力してください"}, ensure_ascii=False),
            encoding="utf-8",
        )
        entries = UnityAdapter()._parse_dumps(dump)
        assert [e["source"] for e in entries] == ["名前を入力してください"]
        print("[3] Unity 噪声过滤 OK")
    finally:
        shutil.rmtree(tmp)


def main():
    test_parse_extract_update()
    test_langfile_inject_patch()
    test_noise_filter()
    print("\n=== UNITY STREAMING TESTS PASSED ===")


if __name__ == "__main__":
    main()
