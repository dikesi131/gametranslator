"""Pixel Game Maker MV（PGMMV）引擎适配器：识别、文本提取、译文回填。

数据形态：整个工程存于单文件 Resources/data/project.json（UTF-8 JSON，通常整文件
Twofish 加密，见 crypto.py；解密方案已在真实游戏上验证）。

文本形态：各层级的 "text" 键下按 locale 字典存储，如 {"ja_JP": "こんにちは"}，
出现于 textList（全局文本库）与 sceneList/objectList 的 children（场景/对象内嵌）。
引擎原生多语言，本适配器提取所有 locale 值（kind="text"，context 带 locale 与作用域名）。

回填策略：
- 译文原位覆盖源 locale 键（通常 ja_JP）——补丁不依赖游戏切换语言逻辑，最稳妥
- 自动扩充 fontList/localeSettings 的 letterLayout 字符集：译文中新出现的字符
  （如简体中文）追加进布局，否则位图字体渲染缺字
- 输出明文 project.json（无 enc 头，引擎按头判断直接读取），无需重加密
"""

import contextlib
import json
import re
from pathlib import Path

from backend.i18n import t

from ..base import EngineAdapter
from ..jsonpath import parse_path, pi, pk, resolve
from . import crypto

LOCALE_RE = re.compile(r"^[a-z]{2}(?:[-_][A-Za-z]{2,4})?$")
PROJECT_REL = Path("Resources") / "data" / "project.json"
INFO_REL = Path("Resources") / "data" / "info.json"
LAYOUT_CHUNK = 48  # letterLayout 追加新字符时的每行字符数（与原布局行宽相近）


class PgmmvAdapter(EngineAdapter):
    id = "pgmmv"
    ids = ("pgmmv",)
    label = "Pixel Game Maker MV"

    @classmethod
    def detect(cls, game_dir):
        if (Path(game_dir) / PROJECT_REL).is_file():
            return "pgmmv"
        return None

    # ---------- 内部 ----------

    def _load_project(self, game_dir):
        """解密（如需要）并解析 project.json → (doc, game_root)"""
        root = Path(game_dir)
        proj = root / PROJECT_REL
        if not proj.is_file():
            raise RuntimeError(t("未找到 project.json: {proj}", proj=proj))
        info = root / INFO_REL

        def key_loader():
            if not info.is_file():
                raise RuntimeError(t("资源已加密但缺少 info.json，无法取得解密密钥"))
            return crypto.load_resource_key(info)

        raw = crypto.decrypt_file(proj, key_loader)
        return json.loads(raw.decode("utf-8")), root

    def _walk(self, obj, path, names, entries):
        if isinstance(obj, dict):
            nm = obj.get("name")
            scope = names + ([nm.strip()] if isinstance(nm, str) and nm.strip() else [])
            for k, v in obj.items():
                # locale 文本字典：键形如 ja_JP / en_US，值全为字符串
                if (
                    k == "text"
                    and isinstance(v, dict)
                    and v
                    and all(isinstance(kk, str) and LOCALE_RE.match(kk) for kk in v)
                ):
                    for loc, tv in v.items():
                        if isinstance(tv, str) and tv.strip():
                            ctx = {"locale": loc}
                            if scope:
                                ctx["scope"] = " / ".join(scope[-3:])
                            entries.append(
                                {
                                    "kind": "text",
                                    "file": "project.json",
                                    "json_path": path + pk(k) + pk(loc),
                                    "context": ctx,
                                    "source": tv,
                                }
                            )
                    continue  # 不再深入 text 字典
                self._walk(v, path + pk(k), scope, entries)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                self._walk(v, path + pi(i), names, entries)

    # ---------- EngineAdapter 接口 ----------

    def extract(self, game_dir, options=None):
        doc, root = self._load_project(game_dir)
        entries = []
        self._walk(doc, "$", [], entries)
        meta = {"engine_detail": "pgmmv"}
        info = root / INFO_REL
        if info.is_file():
            with contextlib.suppress(Exception):
                meta["game_title"] = json.loads(info.read_text(encoding="utf-8")).get("title", "")
        gi = doc.get("gameInformation")
        if isinstance(gi, dict) and isinstance(gi.get("title"), str) and gi["title"].strip():
            meta["game_title"] = gi["title"]
        return entries, meta

    def inject(self, game_dir, entries, out_dir=None, mode="patch", options=None):
        doc, root = self._load_project(game_dir)
        applied = 0
        errors = []
        used_chars = set()
        for e in entries:
            tr = e.get("translation") or ""
            if not tr.strip() or tr.strip() == (e.get("source") or "").strip():
                continue
            try:
                tokens = parse_path(e["json_path"])
                parent = resolve(doc, tokens[:-1])
                _, v = tokens[-1]
                parent[v] = tr
                used_chars.update(tr)
                applied += 1
            except Exception as exc:
                errors.append(f"{e['json_path']}: {exc}")

        layout_added = self._extend_letter_layouts(doc, used_chars) if applied else 0

        out_root = root if mode == "game" else Path(out_dir)
        target = out_root / PROJECT_REL
        target.parent.mkdir(parents=True, exist_ok=True)
        # 明文紧凑 JSON（无 enc 头），引擎按文件头判断直接读取
        target.write_text(
            json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
        return {
            "files_written": [PROJECT_REL.as_posix()],
            "entries_applied": applied,
            "layout_chars_added": layout_added,
            "errors": errors,
            "out_dir": str(out_root),
        }

    # ---------- letterLayout 扩充 ----------

    @staticmethod
    def _extend_letter_layouts(doc, chars):
        """把译文中出现、但字体字符布局缺失的字符追加进 letterLayout。

        PGMMV 位图字体按 letterLayout 预生成字符图集：布局里没有的字符（如简体
        中文）无法渲染。返回追加的去重字符数。
        """
        holders = []
        for f in doc.get("fontList") or []:
            if isinstance(f, dict) and isinstance(f.get("letterLayout"), str):
                holders.append(f)
        ls = doc.get("localeSettings")
        if isinstance(ls, dict):
            for cfg in ls.values():
                if isinstance(cfg, dict) and isinstance(cfg.get("letterLayout"), str):
                    holders.append(cfg)
        all_missing = set()
        for h in holders:
            layout = h["letterLayout"]
            existing = set(layout)
            missing = sorted(
                c for c in chars if c not in existing and not c.isspace() and c.isprintable()
            )
            if not missing:
                continue
            lines = [
                "".join(missing[i : i + LAYOUT_CHUNK]) for i in range(0, len(missing), LAYOUT_CHUNK)
            ]
            h["letterLayout"] = layout.rstrip("\n") + "\n" + "\n".join(lines)
            all_missing.update(missing)
        return len(all_missing)
