"""Godot PCK 适配器测试：PCK 读写 / Tyrano .ks / JSON 标题提取与重打包。

用法：uv run python tests/test_godot.py
真实游戏重打包冒烟通过 GT_TEST_GODOT_GAME 指定目录（不写原 PCK）。
"""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.engines.godot import pck  # noqa: E402
from backend.engines.godot.adapter import GodotAdapter  # noqa: E402

REAL_GAME = Path(os.environ["GT_TEST_GODOT_GAME"]) if os.environ.get("GT_TEST_GODOT_GAME") else None

KS_SAMPLE = """;コメント
*label1
#ユキ
こんにちは[l]
@chara_show name=yuki
[cm]
二行目[r]つづき
#
独り言[p]
[iscript]
var $bg = $('.base_fore');
[endscript]
[html]
<div class="x">y</div>
[endhtml]
"""

CHAPTER_JSON = """{
\t"id": "chapter_01",
\t"label": "story01_1",
\t"title": "第1天",
\t"thumbnail_path": "res://data/image/story/1.png",
\t"steps": {
\t\t"opening": {
\t\t\t"type": "tyrano",
\t\t\t"name": "プロローグ"
\t\t}
\t}
}
"""


def make_game(tmp: Path, *, ks_text=KS_SAMPLE, chapter_text=CHAPTER_JSON) -> Path:
    game = tmp / "godot_game"
    game.mkdir()
    files = {
        "tyrano/data/scenario/scene1.ks": ks_text.encode("utf-8"),
        "tyrano/data/scenario/old/backup.ks": "古いこんにちは\n".encode(),
        "tyrano/data/scenario/_preview.ks": "プレビュー\n".encode(),
        "data/chapters/chapter_01.json": chapter_text.encode("utf-8"),
        "data/other/ignored.json": '{"title":"外す"}\n'.encode(),
        "assets/image/hero.png": b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 1000,
    }
    pck.build_pck(files, game / "Hypnotime Deathwatch.pck", version=(4, 7, 1), flags=2)
    (game / "Hypnotime Deathwatch.exe").write_bytes(b"MZ")
    return game


def test_pck_roundtrip():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = make_game(tmp)
        pck_path = game / "Hypnotime Deathwatch.pck"
        archive = pck.parse_pck(pck_path)
        assert archive.pack_version == 4 and archive.version == (4, 7, 1)
        assert archive.flags == 2 and archive.file_base == pck.HEADER_SIZE
        paths = archive.list_files()
        assert len(paths) == 6 and "tyrano/data/scenario/scene1.ks" in paths
        ks = archive.read_file("tyrano/data/scenario/scene1.ks").decode("utf-8")
        assert ks == KS_SAMPLE
        png = archive.read_file("assets/image/hero.png")
        assert png.startswith(b"\x89PNG")

        # 只替换一个文件，其余字节应保持一致
        new_data = b"replaced\n"
        out = tmp / "repacked.pck"
        info = pck.repack_pck(archive, out, {"tyrano/data/scenario/scene1.ks": new_data})
        assert info["replaced"] == 1 and info["files"] == 6
        new_archive = pck.parse_pck(out)
        assert new_archive.list_files() == paths
        assert new_archive.read_file("tyrano/data/scenario/scene1.ks") == new_data
        assert new_archive.read_file("assets/image/hero.png") == png
        assert (
            new_archive.read_file("data/chapters/chapter_01.json").decode("utf-8") == CHAPTER_JSON
        )

        # 缺失路径报错
        try:
            pck.repack_pck(archive, tmp / "bad.pck", {"no/such/file": b"x"})
            raise AssertionError("应报缺失路径错误")
        except pck.PckError as exc:
            assert "不存在" in str(exc)

        # 加密标记 / 损坏 / 非 PCK 报错
        enc = bytearray(pck_path.read_bytes())
        enc[20] |= 1
        enc_path = tmp / "encrypted.pck"
        enc_path.write_bytes(enc)
        try:
            pck.parse_pck(enc_path)
            raise AssertionError("加密 PCK 应报错")
        except pck.PckError as exc:
            assert "加密" in str(exc)
        bad = tmp / "bad.pck"
        bad.write_bytes(b"NOPE" + b"\x00" * 200)
        try:
            pck.parse_pck(bad)
            raise AssertionError("非 PCK 应报错")
        except pck.PckError:
            pass
        trunc = tmp / "trunc.pck"
        trunc.write_bytes(pck_path.read_bytes()[: pck.HEADER_SIZE + 4])
        try:
            pck.parse_pck(trunc)
            raise AssertionError("截断 PCK 应报错")
        except pck.PckError:
            pass
        print("[1] PCK 解析/读取/重打包/错误处理 OK")
    finally:
        shutil.rmtree(tmp)


def test_extract_and_inject():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = make_game(tmp)
        a = GodotAdapter()
        assert a.detect(game) == "godot"
        entries, meta = a.extract(game)
        assert meta["engine_detail"] == "godot" and meta["godot_version"] == "4.7.1"
        assert meta["layout"] == "pck" and meta["ks_files"] == 1 and meta["json_files"] == 1
        assert meta["pck"] == "Hypnotime Deathwatch.pck"
        srcs = {(e["kind"], e["file"], e["json_path"], e["source"]) for e in entries}
        assert (
            "tyrano_text",
            "tyrano/data/scenario/scene1.ks",
            "L4R0",
            "こんにちは",
        ) in srcs
        assert (
            "tyrano_name",
            "tyrano/data/scenario/scene1.ks",
            "L3N",
            "ユキ",
        ) in srcs
        assert ("godot_json", "data/chapters/chapter_01.json", "$.title", "第1天") in srcs
        assert (
            "godot_json",
            "data/chapters/chapter_01.json",
            "$.steps.opening.name",
            "プロローグ",
        ) in srcs
        # old/ 与 _preview.ks 不提取；前缀外 JSON 不提取
        assert not any("old/backup" in e["file"] for e in entries)
        assert not any("_preview" in e["file"] for e in entries)
        assert not any("other/ignored" in e["file"] for e in entries)
        # iscript/html 代码不提取
        assert not any("base_fore" in e["source"] or "<div" in e["source"] for e in entries)

        # 回填 patch：改 .ks 对白/人名与 JSON 标题
        tr = {
            ("tyrano/data/scenario/scene1.ks", "L4R0"): "你好",
            ("tyrano/data/scenario/scene1.ks", "L3N"): "雪",
            ("data/chapters/chapter_01.json", "$.title"): "第一天",
            ("data/chapters/chapter_01.json", "$.steps.opening.name"): "序章",
        }
        rows = [
            {**e, "translation": tr[(e["file"], e["json_path"])]}
            for e in entries
            if (e["file"], e["json_path"]) in tr
        ]
        out = tmp / "patch"
        r = a.inject(game, rows, out_dir=out, mode="patch")
        assert not r["errors"], r["errors"]
        assert r["entries_applied"] == 4
        new_pck = out / "Hypnotime Deathwatch.pck"
        assert new_pck.is_file() and (out / "安装说明.txt").is_file()
        new_archive = pck.parse_pck(new_pck)
        ks = new_archive.read_file("tyrano/data/scenario/scene1.ks").decode("utf-8")
        assert "你好[l]" in ks and "#雪" in ks and "こんにちは" not in ks
        obj = json.loads(new_archive.read_file("data/chapters/chapter_01.json").decode("utf-8"))
        assert obj["title"] == "第一天"
        assert obj["steps"]["opening"]["name"] == "序章"
        assert obj["id"] == "chapter_01" and obj["label"] == "story01_1"
        # 未替换文件保持原样、文件数量不变
        orig_archive = pck.parse_pck(game / "Hypnotime Deathwatch.pck")
        assert new_archive.list_files() == orig_archive.list_files()
        assert new_archive.read_file("assets/image/hero.png") == orig_archive.read_file(
            "assets/image/hero.png"
        )

        # 非法定位报错且不写坏 PCK
        bad_rows = [{**rows[0], "json_path": "L999R0", "translation": "坏"}]
        r_bad = a.inject(game, bad_rows, out_dir=tmp / "bad_patch", mode="patch")
        assert r_bad["errors"], r_bad
        assert not (tmp / "bad_patch" / new_pck.name).exists()

        # game 模式原位替换并备份
        orig_bytes = orig_archive.path.read_bytes()
        r_game = a.inject(game, rows, mode="game")
        assert not r_game["errors"], r_game["errors"]
        bak = game / "Hypnotime Deathwatch.pck.bak-telegames"
        assert bak.is_file()
        assert bak.read_bytes() == orig_bytes
        ks_game = pck.parse_pck(game / "Hypnotime Deathwatch.pck").read_file(
            "tyrano/data/scenario/scene1.ks"
        )
        assert "你好[l]".encode() in ks_game
        print("[2] 提取/回填 patch/非法定位/game 备份 OK")
    finally:
        shutil.rmtree(tmp)


def test_real_game():
    if REAL_GAME is None or not REAL_GAME.is_dir():
        print("[3] 跳过：未配置 GT_TEST_GODOT_GAME")
        return
    a = GodotAdapter()
    assert a.detect(REAL_GAME) == "godot"
    entries, meta = a.extract(REAL_GAME)
    assert meta["layout"] == "pck" and meta["ks_files"] >= 1
    kinds = {e["kind"] for e in entries}
    assert "tyrano_text" in kinds and "tyrano_name" in kinds, kinds
    print(f"[3-1] 真实游戏提取 OK: {len(entries)} 条 / {meta}")
    pick = []
    text_entry = next((e for e in entries if e["kind"] == "tyrano_text"), None)
    if text_entry:
        pick.append({**text_entry, "translation": "测试译文"})
    title_entry = next((e for e in entries if e["kind"] == "godot_json"), None)
    if title_entry:
        pick.append({**title_entry, "translation": "测试标题"})
    out = Path(tempfile.mkdtemp()) / "patch"
    try:
        r = a.inject(REAL_GAME, pick, out_dir=out, mode="patch")
        assert not r["errors"], r["errors"]
        pck_path = next(REAL_GAME.glob("*.pck"))
        new_pck = out / pck_path.name
        assert new_pck.is_file()
        assert new_pck.stat().st_size > pck_path.stat().st_size * 0.9
        new_archive = pck.parse_pck(new_pck)
        orig_archive = pck.parse_pck(REAL_GAME / next(REAL_GAME.glob("*.pck")))
        assert len(new_archive.entries) == len(orig_archive.entries)
        for e in pick:
            data = new_archive.read_file(e["file"]).decode("utf-8", "replace")
            assert e["translation"] in data, e["file"]
        print(f"[3-2] 真实游戏重打包 OK: {new_pck.stat().st_size / 1048576:.0f} MB")
    finally:
        shutil.rmtree(out.parent, ignore_errors=True)


def main():
    test_pck_roundtrip()
    test_extract_and_inject()
    test_real_game()
    print("\n=== GODOT TESTS PASSED ===")


if __name__ == "__main__":
    main()
