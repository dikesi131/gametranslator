"""无需 API key 的免费网页翻译接口。

用于 LLM 失败/拒译后的降级兜底：

- bing      : edge.microsoft.com/translate/translatetext（当前可用，支持批量）
- mymemory  : api.mymemory.translated.net（匿名额度有限）
- google    : translate.googleapis.com/translate_a/single（国内网络常不可达）

这些是非官方/免费端点，可能限流、变更或失效；默认开启但可在设置中关闭。
免费接口没有术语表注入能力，译文按行翻译、上下文弱于 LLM。
"""

import html
import re
import time
from collections import defaultdict

import httpx

from backend.i18n import t

BING_URL = "https://edge.microsoft.com/translate/translatetext"
GOOGLE_URL = "https://translate.googleapis.com/translate_a/single"
MYMEMORY_URL = "https://api.mymemory.translated.net/get"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

# 强拒译标记（不要放普通的“抱歉 / I'm sorry”，否则会误伤正常台词）
REFUSAL_MARKERS = (
    "as an ai language model",
    "as an ai",
    "ai language model",
    "i cannot assist with",
    "i can't assist with",
    "i am unable to assist",
    "i'm unable to assist",
    "无法提供翻译",
    "不能提供翻译",
    "无法协助翻译",
    "作为ai",
    "作为 ai",
)

# 受保护的游戏控制码/占位符/换行：翻译后必须原样恢复
PLACEHOLDER_RE = re.compile(
    r"(\\[A-Za-z]+\[[^\]]*\]"  # \C[1] \N[2] \V[3]
    r"|%[0-9]+|%[A-Za-z_]+"  # %1 %s
    r"|<[^>\n]+>"  # <tag>/Unity rich text
    r"|\[[A-Za-z_][^\]\n]*\]"  # [p] [cm] [ruby=...]
    r"|\{[^{}\n]+\}"  # {NAME}
    r"|\n)"  # 换行
)

_LANG = {
    "日语": "ja",
    "日文": "ja",
    "英语": "en",
    "英文": "en",
    "简体中文": "zh",
    "中文": "zh",
    "繁体中文": "zh-Hant",
    "韩语": "ko",
    "韩文": "ko",
    "法语": "fr",
    "德语": "de",
    "西班牙语": "es",
    "俄语": "ru",
}


def lang_code(name):
    """把设置里的语言名转成代码；已是代码则原样返回。"""
    s = (name or "").strip()
    if not s:
        return "auto"
    if re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]+)?", s):
        return s
    return _LANG.get(s, s)


def _bing_lang(name):
    code = lang_code(name)
    if code in ("zh", "zh-CN", "zh-Hans"):
        return "zh-Hans"
    if code in ("zh-TW", "zh-Hant"):
        return "zh-Hant"
    return "" if code == "auto" else code


def _google_lang(name, target=False):
    code = lang_code(name)
    if code in ("zh", "zh-Hans"):
        return "zh-CN" if target else "zh"
    if code in ("zh-TW", "zh-Hant"):
        return "zh-TW"
    return code


def _mymemory_lang(name):
    code = lang_code(name)
    if code in ("zh", "zh-Hans"):
        return "zh-CN"
    if code in ("zh-Hant", "zh-TW"):
        return "zh-TW"
    return "auto" if code == "auto" else code


def protect_placeholders(text):
    """把控制码/占位符/换行替换成 {{GTPHn}}，返回 (保护后文本, token 列表)。"""
    tokens = []

    def repl(m):
        tokens.append(m.group(0))
        return f"{{{{GTPH{len(tokens) - 1}}}}}"

    return PLACEHOLDER_RE.sub(repl, text), tokens


def restore_placeholders(text, tokens):
    """恢复占位符；标记丢失/出现未知标记时抛 ValueError（视为该 provider 失败）。"""
    for i, token in enumerate(tokens):
        marker = f"{{{{GTPH{i}}}}}"
        if marker not in text:
            raise ValueError(t("译文丢失占位符"))
        text = text.replace(marker, token)
    if "{{GTPH" in text:
        raise ValueError(t("译文出现未知占位符"))
    return text


def is_bad_translation(source, translation):
    """空译文、markdown 解释、强拒译标记 → 需要降级。"""
    if not translation or not translation.strip():
        return True
    if translation.lstrip().startswith("```"):
        return True
    low = translation.lower()
    return any(marker in low for marker in REFUSAL_MARKERS)


def split_text(text, limit):
    """按换行/标点切分长文本，避免切断控制码占位符。"""
    if len(text) <= limit:
        return [text]
    spans = [(m.start(), m.end()) for m in PLACEHOLDER_RE.finditer(text)]

    def inside(pos):
        return any(a < pos < b for a, b in spans)

    chunks = []
    start = 0
    n = len(text)
    while n - start > limit:
        hard = start + limit
        cut = None
        for i in range(hard, start + limit // 2, -1):
            if inside(i):
                continue
            if text[i - 1] in "\n。！？!?.,、；;：: ":
                cut = i
                break
        if cut is None:
            cut = hard
            while cut > start + 1 and inside(cut):
                cut -= 1
        chunks.append(text[start:cut])
        start = cut
    chunks.append(text[start:])
    return chunks


class FreeProvider:
    name = ""
    max_chars = 1000
    timeout = 20

    def __init__(self, transport=None, timeout=None):
        self.transport = transport
        self.timeout = timeout or self.timeout
        self.failures = 0
        self.last_error = ""

    def _client(self):
        return httpx.Client(timeout=self.timeout, transport=self.transport)

    def translate_batch(self, texts, src_lang, tgt_lang):
        raise NotImplementedError


class BingFreeTranslator(FreeProvider):
    name = "bing"
    max_chars = 700

    def translate_batch(self, texts, src_lang, tgt_lang):
        if not texts:
            return []
        out = []
        params = {
            "from": _bing_lang(src_lang),
            "to": _bing_lang(tgt_lang),
            "isEnterpriseClient": "false",
        }
        headers = {"User-Agent": UA}
        with self._client() as client:
            for i in range(0, len(texts), 10):
                part = texts[i : i + 10]
                resp = client.post(BING_URL, params=params, json=part, headers=headers)
                resp.raise_for_status()
                data = resp.json()
                if not isinstance(data, list) or len(data) != len(part):
                    raise ValueError(t("Bing 返回数量与输入不一致"))
                for item in data:
                    translations = (item or {}).get("translations") or []
                    if not translations or not isinstance(translations[0].get("text"), str):
                        raise ValueError(t("Bing 返回缺少 translations[0].text"))
                    out.append(translations[0]["text"])
        return out


class GoogleFreeTranslator(FreeProvider):
    name = "google"
    max_chars = 700
    timeout = 8

    def translate_batch(self, texts, src_lang, tgt_lang):
        out = []
        params = {
            "client": "gtx",
            "sl": _google_lang(src_lang),
            "tl": _google_lang(tgt_lang, target=True),
            "dt": "t",
        }
        with self._client() as client:
            for text in texts:
                resp = client.get(
                    GOOGLE_URL, params={**params, "q": text}, headers={"User-Agent": UA}
                )
                resp.raise_for_status()
                data = resp.json()
                if not isinstance(data, list) or not data or not isinstance(data[0], list):
                    raise ValueError(t("Google 返回格式异常"))
                parts = [
                    seg[0]
                    for seg in data[0]
                    if isinstance(seg, list) and seg and isinstance(seg[0], str)
                ]
                if not parts:
                    raise ValueError(t("Google 返回空译文"))
                out.append("".join(parts))
        return out


class MyMemoryFreeTranslator(FreeProvider):
    name = "mymemory"
    max_chars = 400
    timeout = 20

    def translate_batch(self, texts, src_lang, tgt_lang):
        out = []
        pair = f"{_mymemory_lang(src_lang)}|{_mymemory_lang(tgt_lang)}"
        with self._client() as client:
            for text in texts:
                resp = client.get(
                    MYMEMORY_URL,
                    params={"q": text, "langpair": pair},
                    headers={"User-Agent": UA},
                )
                resp.raise_for_status()
                data = resp.json()
                if str(data.get("responseStatus")) != "200":
                    raise ValueError(
                        t(
                            "MyMemory 响应异常: {responseStatus}",
                            responseStatus=data.get("responseStatus"),
                        )
                    )
                translated = html.unescape(
                    str((data.get("responseData") or {}).get("translatedText") or "")
                )
                if not translated or "MYMEMORY WARNING" in translated.upper():
                    raise ValueError(t("MyMemory 返回无效译文"))
                out.append(translated)
        return out


PROVIDERS = {
    "bing": BingFreeTranslator,
    "google": GoogleFreeTranslator,
    "mymemory": MyMemoryFreeTranslator,
}
DEFAULT_PROVIDERS = "bing,mymemory,google"


def provider_names(value):
    """只保留已实现的 provider，并按固定优先级排序（Bing → MyMemory → Google）。"""
    if value is None:
        value = DEFAULT_PROVIDERS
    enabled = {x.strip().lower() for x in str(value).split(",") if x.strip()}
    order = ("bing", "mymemory", "google")
    return [n for n in order if n in enabled]


def fallback_enabled(settings):
    return str((settings or {}).get("fallback_enabled", "1")).strip().lower() not in (
        "0",
        "false",
        "no",
        "off",
        "",
    )


class FallbackChain:
    def __init__(self, names=None, transport=None, providers=None):
        if providers is not None:
            self.providers = providers
        else:
            self.providers = [PROVIDERS[n](transport=transport) for n in provider_names(names)]

    def _run_provider(self, provider, items, src_lang, tgt_lang):
        """保护占位符、按 provider 上限分块、翻译、恢复并拼接。"""
        expanded = []
        meta = []
        for eid, text in items:
            for chunk in split_text(text, provider.max_chars):
                protected, tokens = protect_placeholders(chunk)
                expanded.append(protected)
                meta.append((eid, tokens))

        raw = provider.translate_batch(expanded, src_lang, tgt_lang)
        if len(raw) != len(expanded):
            raise ValueError(t("{name} 返回数量与输入不一致", name=provider.name))

        parts = defaultdict(list)
        broken = set()
        for (eid, tokens), translated in zip(meta, raw, strict=True):
            if eid in broken:
                continue
            try:
                parts[eid].append(restore_placeholders(translated, tokens))
            except ValueError:
                broken.add(eid)
        return {eid: "".join(parts[eid]) for eid in parts if eid not in broken}

    def translate_batch(self, items, src_lang, tgt_lang):
        """items: [(id, text)] → {id: 译文}；按 provider 顺序逐个兜底。"""
        results = {}
        pending = list(items)
        for provider in self.providers:
            if not pending or provider.failures >= 2:
                continue
            try:
                out = self._run_provider(provider, pending, src_lang, tgt_lang)
            except Exception as exc:
                provider.failures += 1
                provider.last_error = str(exc)[:300]
                continue
            provider.failures = 0
            source_by_id = dict(pending)
            for eid, text in out.items():
                if not is_bad_translation(source_by_id.get(eid, ""), text):
                    results[eid] = text
            pending = [(eid, text) for eid, text in pending if eid not in results]
        return results

    def probe(self, text, src_lang, tgt_lang):
        """设置页用：逐家测试并返回延迟/样例/错误。"""
        rows = []
        for provider in self.providers:
            t0 = time.time()
            try:
                out = self._run_provider(provider, [(1, text)], src_lang, tgt_lang)
                sample = out.get(1) or ""
                ok = bool(sample) and not is_bad_translation(text, sample)
                error = "" if ok else t("返回空译文或疑似拒译")
            except Exception as exc:
                ok = False
                sample = ""
                error = str(exc)[:300]
            rows.append(
                {
                    "provider": provider.name,
                    "ok": ok,
                    "latency_ms": int((time.time() - t0) * 1000),
                    "sample": sample,
                    "error": error,
                }
            )
        return rows


def build_chain(settings, transport=None):
    return FallbackChain(names=settings.get("fallback_providers"), transport=transport)
