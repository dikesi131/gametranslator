"""OpenAI 兼容接口翻译器。

一个适配器通吃所有 /chat/completions 风格的服务：
DeepSeek、OpenAI、通义、硅基流动、本地 Ollama / vLLM / llama.cpp server（sakra 等模型）。
"""

import json
import re

import httpx

from backend.i18n import t

DEFAULT_SYSTEM_PROMPT = (
    "你是经验丰富的游戏本地化译者，负责把{src}游戏文本翻译成流畅自然的{tgt}。\n"
    "严格遵守规则：\n"
    "1. 原样保留所有控制码、转义符与占位符（如 \\C[1]、\\I[2]、\\N[3]、\\V[4]、%1、%2、<xxx> 等）；\n"
    "2. 保留换行位置（\\n 前后内容对应原文换行）；\n"
    "3. 专有名词优先遵循给出的术语表；\n"
    "4. 只输出一个 JSON 数组，与输入数组顺序、数量完全一致，每个元素是对应译文字符串；\n"
    "5. 不要输出任何解释、序号或 markdown 代码块标记。"
)


class OpenAICompatTranslator:
    def __init__(
        self,
        base_url,
        api_key="",
        model="",
        temperature=0.3,
        timeout=180,
        system_prompt=None,
        src_lang="日语",
        tgt_lang="简体中文",
    ):
        if not base_url or not model:
            raise ValueError(t("缺少 llm_base_url 或 llm_model 配置"))
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.headers = {"Content-Type": "application/json"}
        if api_key:
            self.headers["Authorization"] = "Bearer " + api_key
        self.model = model
        self.temperature = temperature
        self.timeout = timeout
        self.system = (
            (system_prompt or DEFAULT_SYSTEM_PROMPT)
            .replace("{src}", src_lang)
            .replace("{tgt}", tgt_lang)
        )

    def translate_batch(self, items, glossary=None):
        """items: [(id, text), ...] → {id: 译文}。失败抛异常（由调用方计数重试）。"""
        texts = [t for _, t in items]
        parts = []
        if glossary:
            gl = "\n".join(f"{term} = {tr}" for term, tr in glossary[:200])
            if gl:
                parts.append("【术语表】\n" + gl)
        parts.append("【待翻译文本（JSON 数组）】\n" + json.dumps(texts, ensure_ascii=False))
        body = {
            "model": self.model,
            "temperature": self.temperature,
            "messages": [
                {"role": "system", "content": self.system},
                {"role": "user", "content": "\n\n".join(parts)},
            ],
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(self.url, headers=self.headers, json=body)
            resp.raise_for_status()
            data = resp.json()
        content = data["choices"][0]["message"]["content"]
        arr = self._parse_array(content)
        if len(arr) != len(items):
            raise ValueError(
                t("模型返回数量({arr})与输入({items})不一致", arr=len(arr), items=len(items))
            )
        return {items[i][0]: arr[i] for i in range(len(items))}

    @staticmethod
    def _parse_array(content):
        s = (content or "").strip()
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
        left, right = s.find("["), s.rfind("]")
        if left == -1 or right <= left:
            raise ValueError(t("无法从模型响应解析 JSON 数组: {s}", s=s[:200]))
        arr = json.loads(s[left : right + 1])
        if not isinstance(arr, list):
            raise ValueError(t("模型响应不是 JSON 数组"))
        out = []
        for x in arr:
            if isinstance(x, str):
                out.append(x)
            elif isinstance(x, dict):
                out.append(str(x.get("text") or x.get("translation") or x.get("t") or ""))
            else:
                out.append(str(x))
        return out
