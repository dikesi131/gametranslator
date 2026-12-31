"""RPG Maker MV / MZ 引擎适配器：识别、文本提取、译文回填。

提取逻辑通过 importlib 动态加载 rmmv_text_extractor.py（本目录内置副本为权威源；
可用环境变量 GT_RMMV_EXTRACTOR 覆盖，开发工作区另回退 tools/01-RPGMaker/scripts/ 同名脚本）。
回填（inject）为本模块实现：
- 简单字段：按 json_path 导航后直接赋值
- 多行合并类（dialogue/scroll_text/comment/script）：按 \\n 拆分译文，
  重写 401/405/408/655 指令链，行数变化时自动增删指令
- 同一指令列表内按位置降序应用，避免增删指令导致后续 json_path 索引位移
"""

import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace

from backend.i18n import t

from ..base import EngineAdapter
from ..jsonpath import parse_path, resolve, sort_key

# 提取脚本查找顺序：环境变量覆盖 > 仓库内置副本 > 开发工作区 tools 目录
_EXTRACTOR_VENDORED = Path(__file__).with_name("rmmv_text_extractor.py")
_EXTRACTOR_WORKSPACE = (
    Path(__file__).resolve().parents[4]
    / "tools"
    / "01-RPGMaker"
    / "scripts"
    / "rmmv_text_extractor.py"
)


def _extractor_path():
    env = os.environ.get("GT_RMMV_EXTRACTOR")
    if env:
        return Path(env)
    return _EXTRACTOR_VENDORED if _EXTRACTOR_VENDORED.is_file() else _EXTRACTOR_WORKSPACE


_extractor_mod = None


def _load_extractor():
    global _extractor_mod
    if _extractor_mod is None:
        script = _extractor_path()
        if not script.is_file():
            raise RuntimeError(
                t(
                    "找不到提取脚本: {script}\n可通过环境变量 GT_RMMV_EXTRACTOR 指定 rmmv_text_extractor.py 路径",
                    script=script,
                )
            )
        spec = importlib.util.spec_from_file_location("rmmv_text_extractor", script)
        if spec is None or spec.loader is None:
            raise RuntimeError(t("无法加载提取脚本: {script}", script=script))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _extractor_mod = mod
    return _extractor_mod


DEFAULT_OPTS = {
    "skip_comments": False,
    "skip_scripts": False,
    "skip_notes": False,
    "skip_choice_labels": False,
    "include_editor_names": False,
    "include_animations": False,
}


def find_data_dir(game_dir):
    return _load_extractor().find_data_dir(Path(game_dir))


# ---------- 回填 ----------

MERGED_KINDS = {  # kind → (首指令code, 续行指令code)
    "dialogue": (101, 401),
    "scroll_text": (105, 405),
    "comment": (108, 408),
    "script": (355, 655),
}
FIRST_LINE_IN_HEAD = {"comment", "script"}  # 这两类的首行存于首指令 parameters[0]


def _set_merged(lst, head_idx, kind, text):
    head_code, cont_code = MERGED_KINDS[kind]
    head = lst[head_idx]
    if not isinstance(head, dict) or head.get("code") != head_code:
        got = head.get("code") if isinstance(head, dict) else "?"
        raise ValueError(
            t(
                "指令[{head_idx}] 期望 code={head_code}，实际 {got}（游戏文件可能已变化，请重新提取）",
                head_idx=head_idx,
                head_code=head_code,
                got=got,
            )
        )
    lines = text.split("\n")
    j = head_idx + 1
    chain = []
    while j < len(lst) and isinstance(lst[j], dict) and lst[j].get("code") == cont_code:
        chain.append(j)
        j += 1
    if kind in FIRST_LINE_IN_HEAD:
        params = head.get("parameters")
        if isinstance(params, list) and params:
            params[0] = lines[0] if lines else ""
        body = lines[1:]
    else:
        body = lines
    # 覆盖已有续行指令
    for k, line in enumerate(body):
        if k < len(chain):
            cmd = lst[chain[k]]
            p = cmd.get("parameters")
            if isinstance(p, list) and p:
                p[0] = line
            else:
                cmd["parameters"] = [line]
    extra = len(body) - len(chain)
    if extra > 0:  # 译文行数变多 → 在链尾插入新指令
        indent = lst[chain[-1]].get("indent") if chain else head.get("indent")
        insert_at = (chain[-1] + 1) if chain else (head_idx + 1)
        lst[insert_at:insert_at] = [
            {"code": cont_code, "indent": indent, "parameters": [line]}
            for line in body[len(chain) :]
        ]
    elif extra < 0:  # 译文行数变少 → 删除多余指令
        for idx in reversed(chain[len(body) :]):
            del lst[idx]


def apply_entries_to_doc(doc, entries):
    """把一批译文应用到单个 JSON 文档对象（原地修改）。"""
    parsed = [(parse_path(e["json_path"]), e) for e in entries]
    # 降序应用：同一指令列表中靠后的改动先做，避免链式增删造成的索引位移
    parsed.sort(key=lambda te: sort_key(te[0]), reverse=True)
    for tokens, e in parsed:
        text = e.get("translation")
        if text is None:
            continue
        parent = resolve(doc, tokens[:-1])
        t, v = tokens[-1]
        if e["kind"] in MERGED_KINDS:
            if t != "idx" or not isinstance(parent, list):
                raise ValueError(
                    t("{json_path}: 多行文本定位错误（期望数组下标）", json_path=e["json_path"])
                )
            _set_merged(parent, v, e["kind"], text)
        else:
            parent[v] = text


class RpgMakerMvMzAdapter(EngineAdapter):
    id = "rpgmaker-mv"
    ids = ("rpgmaker-mv", "rpgmaker-mz")
    label = "RPG Maker MV / MZ"

    @classmethod
    def detect(cls, game_dir):
        data = find_data_dir(game_dir)
        if data is None:
            return None
        # 优先看 js/ 核心文件：MV 是 rpg_core.js，MZ 是 rmmz_*.js；
        # 某些 MV 项目的 System.json 也带 advanced 字段，不能只靠它判断。
        root = Path(game_dir)
        js_dir = data.parent / "js"
        if not js_dir.is_dir():
            for cand in (root / "js", root / "www" / "js"):
                if cand.is_dir():
                    js_dir = cand
                    break
        if js_dir.is_dir():
            if (js_dir / "rmmz_core.js").is_file() or any(js_dir.glob("rmmz_*.js")):
                return "rpgmaker-mz"
            if (js_dir / "rpg_core.js").is_file():
                return "rpgmaker-mv"
        try:
            sysjson = json.loads((data / "System.json").read_text(encoding="utf-8"))
        except Exception:
            return None
        # 回退：MZ 的 System.json 通常含 "advanced" 配置节
        return "rpgmaker-mz" if isinstance(sysjson.get("advanced"), dict) else "rpgmaker-mv"

    def extract(self, game_dir, options=None):
        mod = _load_extractor()
        data = find_data_dir(game_dir)
        if data is None:
            raise RuntimeError(
                t("未找到 MV/MZ 数据目录（应含 System.json）: {game_dir}", game_dir=game_dir)
            )
        opts = SimpleNamespace(**{**DEFAULT_OPTS, **(options or {})})
        rows = mod.TextExtractor(data, opts, None).run()
        entries = [
            {
                "kind": e["kind"],
                "file": e["file"],
                "json_path": e["json_path"],
                "context": e["context"],
                "source": e["text"],
            }
            for e in rows
        ]
        meta = {}
        try:
            sysjson = json.loads((data / "System.json").read_text(encoding="utf-8"))
            meta["game_title"] = sysjson.get("gameTitle", "")
            meta["engine_detail"] = self.detect(game_dir)
        except Exception:
            pass
        return entries, meta

    def inject(self, game_dir, entries, out_dir=None, mode="patch", options=None):
        data_dir = find_data_dir(game_dir)
        if data_dir is None:
            raise RuntimeError(t("未找到 MV/MZ 数据目录: {game_dir}", game_dir=game_dir))
        by_file = {}
        for e in entries:
            tr = (e.get("translation") or "").strip()
            if not tr or tr == (e.get("source") or "").strip():
                continue  # 无译文 / 与原文相同 → 不产生文件改动
            by_file.setdefault(e["file"], []).append(e)

        target_root = data_dir if mode == "game" else Path(out_dir) / "data"
        written, applied, errors = [], 0, []
        for fname, fes in sorted(by_file.items()):
            src = data_dir / fname
            if not src.is_file():
                errors.append(f"{fname}: 源文件不存在")
                continue
            try:
                doc = json.loads(src.read_text(encoding="utf-8"))
                apply_entries_to_doc(doc, fes)
                target_root.mkdir(parents=True, exist_ok=True)
                # MV/MZ 原生为无空格紧凑 JSON、UTF-8 无 BOM
                (target_root / fname).write_text(
                    json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
                )
                written.append(fname)
                applied += len(fes)
            except Exception as exc:
                errors.append(f"{fname}: {exc}")
        return {
            "files_written": written,
            "entries_applied": applied,
            "errors": errors,
            "out_dir": str(target_root),
        }
