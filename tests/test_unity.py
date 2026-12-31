"""Unity 适配器测试：单元（缓存格式/识别/启发式/等长补丁）+ 集成（真实游戏，缺失自动跳过）。

用法：uv run python tests/test_unity.py
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.engines.unity import atcache  # noqa: E402
from backend.engines.unity.adapter import (  # noqa: E402
    UnityAdapter,
    _decode_us_heap,
    _is_noise_dll_text,
)

# 真实游戏路径只从环境变量读取，不写入仓库；GT_TEST_FONT 指定字体替换用的 TTF
UNITY_GAME = (
    Path(os.environ["GT_TEST_UNITY_GAME"]) if os.environ.get("GT_TEST_UNITY_GAME") else None
)
FONT = Path(os.environ["GT_TEST_FONT"]) if os.environ.get("GT_TEST_FONT") else None


def cjk_equal_translation(src):
    """返回与 src 等 UTF-8 字节数的全 CJK 译文（每字 3 字节），不可行时返回 None"""
    if not src or not all(ord(c) >= 0x2E80 for c in src):
        return None
    return "译" * len(src)


def test_atcache():
    # 转义/反转义互逆（// 除外：上游编解码不对称，escape 结果与 C# EscapeNewlines 一致即可）
    cases = [
        "こんにちは、世界！",
        "a=b",
        "line1\nline2",
        "back\\slash",
        "a\r\nb",
        "％＄＆（）",
    ]
    for s in cases:
        e = atcache.escape(s)
        assert "\n" not in e and "\r" not in e
        assert atcache.unescape(e) == s, (s, e)
    assert atcache.escape("//") == "\\/\\/"  # 与 C# EscapeNewlines 行为一致
    assert atcache.escape("a=b\\c\nd") == "a\\=b\\\\c\\nd"
    # 行拼装 + 去重 + 空值过滤
    content = atcache.dumps_autotranslator(
        [("原文A", "译文A"), ("原文A", "另一个译文"), ("原文B", ""), ("", "x"), ("原文C", "译文C")]
    )
    lines = content.strip().split("\n")
    assert lines == ["原文A=译文A", "原文C=译文C"], lines


def test_detect():
    tmp = Path(tempfile.mkdtemp())
    try:
        g = tmp / "Game"
        (g / "Game_Data" / "Managed").mkdir(parents=True)
        (g / "UnityPlayer.dll").write_bytes(b"x")
        (g / "Game_Data" / "globalgamemanagers").write_bytes(b"xxxx2021.3.5f1xx")
        (g / "Game_Data" / "Managed" / "Assembly-CSharp.dll").write_bytes(b"x")
        a = UnityAdapter()
        assert a.detect(g) == "unity-mono"
        assert a.detect(g / "Game_Data") == "unity-mono"  # 直接传 data 目录也可
        (g / "GameAssembly.dll").write_bytes(b"x")
        assert a.detect(g) == "unity-il2cpp"
        try:
            a.extract(g)
            raise AssertionError("IL2CPP extract 应当报错")
        except RuntimeError as e:
            assert "IL2CPP" in str(e)
        assert a.detect(tmp) is None  # 非 Unity 目录
    finally:
        shutil.rmtree(tmp)


def test_walk():
    a = UnityAdapter()
    doc = {
        "m_GameObject": {"m_FileID": 0},
        "m_Name": "村の名前",
        "m_text": "名前を入力してください",
        "m_Script": {"m_FileID": 1},
        "groups": [
            {
                "groupName": "1.顔舐めグループ",
                "specials": [{"label": "1.顔舐め", "iconPath": "Assets/图标/i.png", "value": 5}],
            }
        ],
        "loop1": [{"text": "・・・・・・・♡", "voiceFile": "voice/v001"}],
        "speakerName": "ヒヨル",
        "CharacterName": "リムル",
        "single": {"m_text": "駅"},
        "text": "え",
        "m_DisplayName": "種付けピストン７",
        "MotionName": "Assets/动画/1.motion3.json",
        "Name": "パーツ25",
        "key": "゛",
        "asciiOnly": "Start Game",
    }
    out = []
    a._walk(doc, [], out)
    got = {(tuple(str(x) for x in keys), kind, s) for kind, keys, s in out}
    assert (("m_text",), "unity_text", "名前を入力してください") in got
    assert (("single", "m_text"), "unity_text", "駅") in got  # 单字文本
    assert (("text",), "unity_text", "え") in got  # 单字对白
    assert (("speakerName",), "unity_text", "ヒヨル") in got  # 不再被 name$ 误杀
    assert (("CharacterName",), "unity_text", "リムル") in got
    assert (("groups", "0", "groupName"), "unity_text", "1.顔舐めグループ") in got
    assert (("groups", "0", "specials", "0", "label"), "unity_text", "1.顔舐め") in got
    assert (("loop1", "0", "text"), "unity_text", "・・・・・・・♡") in got
    extracted = {s for _, _, s in out}
    assert "村の名前" not in extracted  # m_Name 黑名单
    assert "パーツ25" not in extracted  # Cubism Name 黑名单
    assert "種付けピストン７" not in extracted  # m_DisplayName 黑名单
    assert "Assets/动画/1.motion3.json" not in extracted  # MotionName 黑名单
    assert "゛" not in extracted  # 非文本字段不允许单字
    assert "Start Game" not in extracted  # 无 CJK
    assert "Assets/图标/i.png" not in extracted  # iconPath（path 黑名单，含 CJK 也不提取）
    assert "voice/v001" not in extracted  # voiceFile（file 黑名单）


def test_parse_dumps_nested():
    """Addressables/container 资产生成在嵌套目录中的 JSON 必须递归读取。"""
    a = UnityAdapter()
    tmp = Path(tempfile.mkdtemp())
    try:
        dump = tmp / "dump"
        (dump / "Assets" / "Sub").mkdir(parents=True)
        (dump / "top.json").write_text(
            '{"m_text":"トップ画面","speakerName":"男"}', encoding="utf-8"
        )
        (dump / "Assets" / "Sub" / "nested #12.json").write_text(
            '{"m_text":"ネスト画面","CharacterName":"先生"}', encoding="utf-8"
        )
        entries = a._parse_dumps(dump)
        files = {e["file"] for e in entries}
        assert "top.json" in files
        assert "Assets/Sub/nested #12.json" in files
        by_src = {e["source"]: e for e in entries}
        assert by_src["トップ画面"]["file"] == "top.json"
        assert by_src["ネスト画面"]["file"] == "Assets/Sub/nested #12.json"
        assert by_src["ネスト画面"]["context"].get("path") == "Assets/Sub/nested #12.json"
        assert by_src["先生"]["kind"] == "unity_text"
    finally:
        shutil.rmtree(tmp)


def test_dotnet_us_heap():
    """#US 用户字符串堆读取（含单字节/双字节长度前缀与尾部终止字节）。"""

    def enc(s):
        data = s.encode("utf-16-le") + b"\x00"
        n = len(data)
        if n < 0x80:
            return bytes([n]) + data
        return bytes([(n >> 8) | 0x80, n & 0xFF]) + data

    blob = b"\x00" + enc("テスト") + enc("abc") + enc("あ" * 50)
    got = _decode_us_heap(blob)
    assert got == ["テスト", "abc", "あ" * 50], got[:3]
    assert _is_noise_dll_text("[MixerFixer] 不明なグループ名: ")
    assert _is_noise_dll_text("\ue000テスト")
    assert not _is_noise_dll_text("Archives に戻る")


def test_static_patch():
    a = UnityAdapter()
    tmp = Path(tempfile.mkdtemp())
    try:
        data = tmp / "G_Data"
        data.mkdir()
        src = "名前を入力してください"
        tr_eq = "请输入你的名字试一下吧"  # 等长（33 字节）
        content = ("XXXX" + src + "YYYY" + "1.顔舐め" + "ZZZZ").encode("utf-8")
        (data / "sharedassets0.assets").write_bytes(content)
        (data / "big.resource").write_bytes(content)  # 流文件应被排除
        out = tmp / "out"
        rep = a._static_patch(data, [(src, tr_eq), ("1.顔舐め", "短")], out, "patch")
        assert rep["replacements"] == 1, rep
        assert rep["skipped_unequal"] == 1, rep
        assert len(rep["files"]) == 1 and rep["files"][0].endswith("sharedassets0.assets")
        patched = (out / "G_Data" / "sharedassets0.assets").read_bytes()
        assert len(patched) == len(content), "等长补丁不应改变文件大小"
        assert tr_eq.encode("utf-8") in patched
        assert "1.顔舐め".encode() in patched  # 不等长的保持原样
        assert (data / "big.resource").read_bytes() == content  # 流文件未动
        assert (data / "sharedassets0.assets").read_bytes() == content  # patch 模式不动原文件
    finally:
        shutil.rmtree(tmp)


def test_integration():
    data_dirs = (
        sorted(UNITY_GAME.glob("*_Data")) if UNITY_GAME is not None and UNITY_GAME.is_dir() else []
    )
    if not data_dirs:
        print("[int] 跳过：未配置 GT_TEST_UNITY_GAME（无 Unity 游戏）")
        return
    a = UnityAdapter()
    eid = a.detect(UNITY_GAME)
    assert eid in ("unity-mono", "unity-il2cpp"), eid
    if eid == "unity-il2cpp":
        print("[int] 跳过：IL2CPP 不支持静态提取（媒体提取另行验证）")
        return

    entries, meta = a.extract(UNITY_GAME)
    assert entries, "未提取到文本"
    assert all(e["kind"] in ("unity_text", "unity_field", "unity_lang") for e in entries)
    sources = {e["source"] for e in entries}
    assert sources
    print(f"[int-1] extract OK: {len(entries)} 条, meta={meta}")

    # 构造最小译文（不调用机翻）：一条直接译，一条全 CJK 等长替换
    trans_map = {next(iter(sources)): "测试"}
    eq = next(((s, cjk_equal_translation(s)) for s in sources if cjk_equal_translation(s)), None)
    if eq:
        trans_map[eq[0]] = eq[1]
    fake = [
        {**e, "translation": trans_map[e["source"]]} for e in entries if e["source"] in trans_map
    ]
    assert fake

    out = Path(tempfile.mkdtemp()) / "patch"
    options = {"formats": ["autotranslator"], "lang": "zh-CN"}
    if eq:
        options["formats"].append("static")
    if FONT and FONT.is_file():
        options["formats"].append("font")
        options["font_ttf"] = str(FONT)
    r = a.inject(UNITY_GAME, fake, out_dir=out, mode="patch", options=options)
    assert not r["errors"], r["errors"]

    # A. AutoTranslator 缓存
    at = out / "BepInEx" / "Translation" / "zh-CN" / "Text" / "_AutoGeneratedTranslations.txt"
    assert at.is_file()
    content = at.read_text(encoding="utf-8")
    want = (
        atcache.escape(next(iter(trans_map)))
        + "="
        + atcache.escape(trans_map[next(iter(trans_map))])
    )
    assert want in content, content[:200]

    # B. 等长静态补丁：真实游戏资源可能压缩在 data.unity3d 中，属于尽力而为；
    #    确定性验证由 test_static_patch（合成资源）负责。
    if eq:
        st = r["strategies"].get("static", {})
        print(
            f"[int-2] 等长补丁: replaced={st.get('replacements', 0)}, "
            f"skipped_unequal={st.get('skipped_unequal', 0)}, files={len(st.get('files', []))}"
        )

    # C. 字体替换（仅当提供字体时）
    if "font" in r["strategies"]:
        print(f"[int-3] 字体替换: replaced={len(r['strategies']['font']['replaced'])}")

    assert (out / "安装说明.txt").is_file()
    readme = (out / "安装说明.txt").read_text(encoding="utf-8")
    assert "BepInEx" in readme
    print(
        f"[int-4] inject 全策略 OK: strategies={sorted(r['strategies'])}, "
        f"files={len(r['files_written'])}"
    )


def main():
    test_atcache()
    print("[1] AutoTranslator 缓存格式 OK")
    test_detect()
    print("[2] 引擎识别（Mono/IL2CPP/非Unity/IL2CPP 提取需配置 Dumper）OK")
    test_walk()
    print("[3] 文本启发式（白名单/黑名单/CJK 过滤）OK")
    test_parse_dumps_nested()
    print("[3b] 嵌套 dump 目录递归扫描 OK")
    test_dotnet_us_heap()
    print("[3c] .NET #US 用户字符串解析/过滤 OK")
    test_static_patch()
    print("[4] 等长静态补丁 OK")
    test_integration()
    print("\n=== UNITY TESTS PASSED ===")


if __name__ == "__main__":
    main()
