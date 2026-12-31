"""TyranoScript 适配器测试：asar 读写 / 合成游戏提取回填 / 真实游戏条件集成。

用法：uv run python tests/test_tyrano.py
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.engines.tyrano import asar  # noqa: E402
from backend.engines.tyrano.adapter import TyranoAdapter  # noqa: E402

# 真实游戏路径只从环境变量读取，不写入仓库；未指定时仅跑合成夹具
REAL_GAME = (
    Path(os.environ["GT_TEST_TYRANO_GAME"]) if os.environ.get("GT_TEST_TYRANO_GAME") else None
)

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
tf.vol = parseInt(TG.config.defaultBgmVolume); // コメント
[endscript]
[html]
<div class="x">y</div>
[endhtml]
]
#ユキ[l]
"""


def make_dir_game(tmp: Path) -> Path:
    game = tmp / "game"
    app = game / "resources" / "app"
    (app / "data" / "scenario").mkdir(parents=True)
    (app / "tyrano").mkdir(parents=True)
    (app / "data" / "scenario" / "scene1.ks").write_bytes(KS_SAMPLE.encode("utf-8"))
    return game


def make_asar_game(tmp: Path) -> Path:
    game = tmp / "asargame"
    tree = tmp / "tree"
    (tree / "data" / "scenario").mkdir(parents=True)
    (tree / "tyrano" / "libs").mkdir(parents=True)
    (tree / "package.json").write_text('{"main":"index.js"}', encoding="utf-8")
    (tree / "data" / "scenario" / "scene1.ks").write_bytes(KS_SAMPLE.encode("utf-8"))
    (tree / "data" / "bgimage").mkdir(parents=True)
    (tree / "data" / "bgimage" / "big.bin").write_bytes(b"\x00\xff" * 500000)
    (game / "resources").mkdir(parents=True)
    asar.pack_tree(tree, game / "resources" / "app.asar")
    return game


def test_asar_roundtrip():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = make_asar_game(tmp)
        a = game / "resources" / "app.asar"
        files = dict(asar.list_files(a))
        assert "data/scenario/scene1.ks" in files and "data/bgimage/big.bin" in files
        ks = asar.read_file(a, "data/scenario/scene1.ks")
        assert ks.decode("utf-8") == KS_SAMPLE
        big = asar.read_file(a, "data/bgimage/big.bin")
        assert big == b"\x00\xff" * 500000
        # 替换重打包
        out = tmp / "out.asar"
        hits, missed = asar.repack_with_replacements(
            a, out, {"data/scenario/scene1.ks": "替换后[l]\n".encode()}
        )
        assert hits == 1 and not missed, (hits, missed)
        assert asar.read_file(out, "data/scenario/scene1.ks").decode("utf-8") == "替换后[l]\n"
        assert asar.read_file(out, "data/bgimage/big.bin") == big
        # 全解包
        ex = tmp / "ex"
        n = asar.extract_all(a, ex)
        assert n == 3 and (ex / "package.json").is_file()
        print("[1] asar 读/替换重打包/全解包 OK")
    finally:
        shutil.rmtree(tmp)


def test_dir_game():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = make_dir_game(tmp)
        a = TyranoAdapter()
        assert a.detect(game) == "tyrano"
        entries, meta = a.extract(game)
        srcs = [(e["kind"], e["json_path"], e["source"]) for e in entries]
        assert ("tyrano_name", "L3N", "ユキ") in srcs, srcs
        assert ("tyrano_text", "L4R0", "こんにちは") in srcs, srcs
        assert ("tyrano_text", "L7R0", "二行目") in srcs, srcs
        assert ("tyrano_text", "L7R2", "つづき") in srcs, srcs
        assert ("tyrano_text", "L9R0", "独り言") in srcs, srcs
        assert meta["layout"] == "dir" and meta["ks_files"] == 1
        assert not any(e["source"].startswith((";", "*", "@", "[")) for e in entries)
        # iscript / html 块内代码不得提取
        assert not any("base_fore" in e["source"] or "tf.vol" in e["source"] for e in entries), srcs
        assert not any("<div" in e["source"] for e in entries), srcs
        # 纯标点噪声行不提取；说话人名去内联标签
        assert not any(e["source"] == "]" for e in entries), srcs
        assert ("tyrano_name", "L18N", "ユキ") in srcs, srcs
        # 回填 patch
        tr = {
            "L4R0": "你好",
            "L7R2": "继续",
            "L3N": "雪",
        }
        rows = [{**e, "translation": tr[e["json_path"]]} for e in entries if e["json_path"] in tr]
        out = tmp / "patch"
        r = a.inject(game, rows, out_dir=out, mode="patch")
        assert not r["errors"], r["errors"]
        ks = (out / "data" / "scenario" / "scene1.ks").read_text(encoding="utf-8")
        assert "你好[l]" in ks and "二行目[r]继续" in ks and "#雪" in ks, ks
        assert "こんにちは" not in ks and "つづき" not in ks
        assert (out / "安装说明.txt").is_file()
        # 回填 game（原位）
        r2 = a.inject(game, rows, mode="game")
        assert not r2["errors"], r2["errors"]
        ks2 = (game / "resources" / "app" / "data" / "scenario" / "scene1.ks").read_text(
            encoding="utf-8"
        )
        assert "你好[l]" in ks2
        print("[2] 散目录游戏 识别/提取/回填(patch+game) OK")
    finally:
        shutil.rmtree(tmp)


def test_asar_game():
    tmp = Path(tempfile.mkdtemp())
    try:
        game = make_asar_game(tmp)
        a = TyranoAdapter()
        assert a.detect(game) == "tyrano"
        entries, meta = a.extract(game)
        assert meta["layout"] == "asar"
        assert any(e["source"] == "こんにちは" for e in entries)
        rows = [{**e, "translation": "你好"} for e in entries if e["json_path"] == "L4R0"]
        # asar 重打包补丁
        out = tmp / "patch"
        r = a.inject(game, rows, out_dir=out, mode="patch")
        assert not r["errors"], r["errors"]
        new_asar = out / "app.asar"
        assert new_asar.is_file()
        ks = asar.read_file(new_asar, "data/scenario/scene1.ks").decode("utf-8")
        assert "你好[l]" in ks
        assert asar.read_file(new_asar, "data/bgimage/big.bin") == b"\x00\xff" * 500000
        assert (out / "安装说明.txt").is_file()
        # dir 覆盖布局
        out2 = tmp / "patch2"
        r2 = a.inject(game, rows, out_dir=out2, mode="patch", options={"layout": "dir"})
        assert not r2["errors"], r2["errors"]
        ks2 = (out2 / "app" / "data" / "scenario" / "scene1.ks").read_text(encoding="utf-8")
        assert "你好[l]" in ks2
        assert (out2 / "app" / "package.json").is_file()
        print("[3] asar 游戏 识别/提取/重打包/覆盖目录 OK")
    finally:
        shutil.rmtree(tmp)


def test_real_game():
    if REAL_GAME is None or not (REAL_GAME / "resources" / "app.asar").is_file():
        print("[4] 跳过：未配置 GT_TEST_TYRANO_GAME（无 asar 版 Tyrano 游戏）")
        return
    a = TyranoAdapter()
    found = a.find_root(REAL_GAME.parent)  # 外层目录（含说明 txt 的那层）也应识别
    assert found, "外层目录应通过子目录探测识别"
    entries, meta = a.extract(REAL_GAME)
    assert meta["layout"] == "asar", meta
    assert meta["ks_files"] >= 10, meta
    assert len(entries) > 100, len(entries)
    kinds = {e["kind"] for e in entries}
    assert "tyrano_text" in kinds
    print(f"[4-1] 真实游戏提取 OK: {len(entries)} 条 / {meta['ks_files']} 个 .ks / meta={meta}")
    # 抽两条真实译文做重打包冒烟（临时输出，不碰游戏）
    pick = [e for e in entries if e["kind"] == "tyrano_text"][:2]
    rows = [{**e, "translation": "测试译文" + e["json_path"]} for e in pick]
    out = Path(tempfile.mkdtemp()) / "patch"
    try:
        r = a.inject(REAL_GAME, rows, out_dir=out, mode="patch")
        assert not r["errors"], r["errors"]
        new_asar = out / "app.asar"
        assert new_asar.is_file() and new_asar.stat().st_size > 100 * 1024 * 1024
        for e in rows:
            ks = asar.read_file(new_asar, e["file"]).decode("utf-8")
            assert e["translation"] in ks, e["file"]
        print(f"[4-2] 真实游戏重打包 OK: {new_asar.stat().st_size / 1048576:.0f} MB")
    finally:
        shutil.rmtree(out.parent, ignore_errors=True)


def main():
    test_asar_roundtrip()
    test_dir_game()
    test_asar_game()
    test_real_game()
    print("\n=== TYRANO TESTS PASSED ===")


if __name__ == "__main__":
    main()
