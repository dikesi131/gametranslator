"""免费翻译 provider 单元测试（默认不联网）。

用法：uv run python tests/test_free_web.py
在线冒烟：GT_TEST_ONLINE=1 uv run python tests/test_free_web.py
"""

import json
import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.translate import free_web  # noqa: E402


def test_placeholders():
    text = "\\C[1]こんにちは、%1さん。\nセーブしますか？ [p] <b>{NAME}</b>"
    protected, tokens = free_web.protect_placeholders(text)
    assert "{{GTPH0}}" in protected
    assert free_web.restore_placeholders(protected, tokens) == text
    try:
        free_web.restore_placeholders("缺少标记的译文", tokens)
    except ValueError:
        pass
    else:
        raise AssertionError("占位符丢失时应报错")
    print("[1] 占位符保护/恢复 OK")


def test_split_text():
    text = "\\C[1]" + "あ" * 300 + "%1[p]\n" + "い" * 300
    chunks = free_web.split_text(text, 100)
    assert "".join(chunks) == text
    assert all(len(c) <= 120 for c in chunks), [len(c) for c in chunks]
    for token in ("\\C[1]", "%1", "[p]", "\n"):
        assert any(token in c for c in chunks), token
    print(f"[2] 长文本切分 OK（{len(chunks)} 块，占位符未被切断）")


def test_refusal():
    assert free_web.is_bad_translation("こんにちは", "")
    assert free_web.is_bad_translation(
        "こんにちは", "As an AI language model, I cannot assist with that."
    )
    assert not free_web.is_bad_translation("ごめんなさい", "抱歉，我不能这样做。")
    assert not free_web.is_bad_translation("セーブしますか？", "要保存吗？")
    print("[3] 拒译/空译文识别 OK（普通台词不误判）")


def test_lang_codes():
    assert free_web.lang_code("日语") == "ja"
    assert free_web.lang_code("简体中文") == "zh"
    assert free_web._bing_lang("简体中文") == "zh-Hans"
    assert free_web._google_lang("简体中文", target=True) == "zh-CN"
    assert free_web._mymemory_lang("繁体中文") == "zh-TW"
    print("[4] 语言代码映射 OK")


def test_bing_mock():
    def handler(request):
        texts = json.loads(request.content)
        return httpx.Response(200, json=[{"translations": [{"text": "译:" + t}]} for t in texts])

    provider = free_web.BingFreeTranslator(transport=httpx.MockTransport(handler))
    chain = free_web.FallbackChain(providers=[provider])
    out = chain.translate_batch([(1, "こんにちは"), (2, "世界")], "日语", "简体中文")
    assert out == {1: "译:こんにちは", 2: "译:世界"}, out
    print("[5] Bing 批量解析 OK")


def test_google_mock():
    def handler(request):
        q = request.url.params["q"]
        return httpx.Response(200, json=[[[f"译:{q}", q, None, None]]])

    provider = free_web.GoogleFreeTranslator(transport=httpx.MockTransport(handler))
    chain = free_web.FallbackChain(providers=[provider])
    out = chain.translate_batch([(1, "こんにちは")], "日语", "简体中文")
    assert out[1] == "译:こんにちは", out
    print("[6] Google 解析 OK")


def test_mymemory_mock():
    def handler(request):
        q = request.url.params["q"]
        return httpx.Response(
            200,
            json={"responseStatus": 200, "responseData": {"translatedText": "译:" + q}},
        )

    provider = free_web.MyMemoryFreeTranslator(transport=httpx.MockTransport(handler))
    chain = free_web.FallbackChain(providers=[provider])
    out = chain.translate_batch([(1, "こんにちは")], "日语", "简体中文")
    assert out[1] == "译:こんにちは", out
    print("[7] MyMemory 解析 OK")


def test_chain_fallback_and_placeholder_restore():
    class Failing(free_web.FreeProvider):
        name = "failing"
        max_chars = 100

        def translate_batch(self, texts, src_lang, tgt_lang):
            raise RuntimeError("network down")

    class Good(free_web.FreeProvider):
        name = "good"
        max_chars = 100

        def translate_batch(self, texts, src_lang, tgt_lang):
            # 保留占位符，只替换正文
            return [t.replace("こんにちは", "你好") for t in texts]

    def handler(request):  # pragma: no cover - 不应走到这里
        raise AssertionError("chain 不应调用真实网络")

    chain = free_web.FallbackChain(
        providers=[Failing(transport=httpx.MockTransport(handler)), Good()]
    )
    source = "\\C[1]こんにちは、%1さん。"
    out = chain.translate_batch([(1, source)], "日语", "简体中文")
    assert out[1] == "\\C[1]你好、%1さん。", out
    print("[8] provider 失败切换 + 占位符恢复 OK")


def test_online():
    if not os.environ.get("GT_TEST_ONLINE"):
        print("[9] 跳过在线冒烟（设置 GT_TEST_ONLINE=1 开启）")
        return
    chain = free_web.FallbackChain(names="bing,mymemory,google")
    out = chain.translate_batch([(1, "こんにちは、世界！")], "日语", "简体中文")
    assert out.get(1), out
    print(f"[9] 在线冒烟 OK: {out[1]}")


def main():
    test_placeholders()
    test_split_text()
    test_refusal()
    test_lang_codes()
    test_bing_mock()
    test_google_mock()
    test_mymemory_mock()
    test_chain_fallback_and_placeholder_restore()
    test_online()
    print("\n=== FREE-WEB TESTS PASSED ===")


if __name__ == "__main__":
    main()
