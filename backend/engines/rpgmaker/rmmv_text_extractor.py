#!/usr/bin/env python3
# /// script
# requires-python = ">=3.8"
# dependencies = []
# ///
"""
rmmv_text_extractor.py — RPG Maker MV / MZ 游戏文本提取工具
============================================================

扫描 MV/MZ 游戏的 data 目录（MV: www/data，MZ: data），提取可翻译文本，
输出结构化 JSON，作为汉化管线的翻译工作文件。

特性
----
- 覆盖事件指令：对话(101/401)、选项(102/402)、滚动文本(105/405)、
  注释(108/408)、脚本(355/655)、插件指令(356=MV / 357=MZ)、
  事件内改名/昵称/简介(320/324/325)
- 覆盖数据文件：System（标题/术语/类型名/载具名/货币单位）、MapInfos、
  CommonEvents、Actors/Classes/Skills/Items/Weapons/Armors/Enemies/
  States/Tilesets/Troops（名称/说明/note/战斗消息）以及全部 Map*.json
- 每条文本带 file + json_path 定位信息，可直接支撑配套回填脚本
- --merge-old 可在游戏更新后重新提取时保留已完成的翻译

用法
----
    python rmmv_text_extractor.py <游戏目录|www目录|data目录> [-o 输出.json] [选项]

    # 项目约定：输出到 games/<游戏名>/text/
    python rmmv_text_extractor.py games/MyGame/original -o games/MyGame/text/extracted.json

    # 只提取对话与选项
    python rmmv_text_extractor.py games/MyGame/original --kinds dialogue,choice

说明
----
- MV/MZ 的 data/*.json 恒为 UTF-8 明文（引擎加密只作用于图片/音频），无需解密
- 需要 Python 3.8+，无第三方依赖
- 输出格式、kind 清单、json_path 语法、已知局限见同目录 README.md
"""

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

TOOL_VERSION = "1.0.0"

IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
NUMERIC_RE = re.compile(r"^-?\d+(?:\.\d+)?$")
SKIP_357_VALUES = {"true", "false", "null", "undefined", "none"}

KNOWN_KINDS = {
    # 事件指令类
    "dialogue", "choice", "choice_label", "scroll_text", "comment", "script",
    "plugin_command", "actor_name", "actor_nickname", "actor_profile",
    # 数据库字段类
    "name", "nickname", "description", "profile", "note", "message",
    "troop_name", "map_name",
    # System.json 类
    "game_title", "vehicle_name", "currency_unit", "type_name", "term",
    "editor_name",
}

# 数据库文件 → [(字段名, 条目kind)]
DB_SPECS = {
    "Actors.json":   [("name", "name"), ("nickname", "nickname"),
                      ("description", "description"), ("profile", "profile"),
                      ("note", "note")],
    "Classes.json":  [("name", "name"), ("note", "note")],
    "Skills.json":   [("name", "name"), ("description", "description"),
                      ("message1", "message"), ("message2", "message"),
                      ("note", "note")],
    "Items.json":    [("name", "name"), ("description", "description"),
                      ("note", "note")],
    "Weapons.json":  [("name", "name"), ("description", "description"),
                      ("note", "note")],
    "Armors.json":   [("name", "name"), ("description", "description"),
                      ("note", "note")],
    "Enemies.json":  [("name", "name"), ("note", "note")],
    "States.json":   [("name", "name"),
                      ("message1", "message"), ("message2", "message"),
                      ("message3", "message"), ("message4", "message"),
                      ("note", "note")],
    "Tilesets.json": [("name", "name"), ("note", "note")],
    "Troops.json":   [("name", "troop_name")],
    "MapInfos.json": [("name", "map_name")],
}


# ---------- json_path 构造 ----------

def pk(key):
    """对象键 → `.key` 或 `["key"]`（键含特殊字符时）"""
    return "." + key if IDENT_RE.match(key) else '["%s"]' % key


def pi(index):
    """数组下标 → `[i]`"""
    return "[%d]" % index


class TextExtractor:
    def __init__(self, data_dir, args, kinds=None):
        self.data_dir = Path(data_dir)
        self.args = args
        self.kinds = kinds          # None = 不过滤；否则为 kind 白名单集合
        self.entries = []
        self.map_names = {}
        self._load_map_names()

    # ---------- 基础设施 ----------

    def add(self, kind, file, json_path, text, **context):
        if not isinstance(text, str) or not text.strip():
            return
        if self.kinds is not None and kind not in self.kinds:
            return
        if kind == "note" and self.args.skip_notes:
            return
        if kind == "script" and self.args.skip_scripts:
            return
        if kind == "comment" and self.args.skip_comments:
            return
        if kind == "choice_label" and self.args.skip_choice_labels:
            return
        if kind == "editor_name" and not self.args.include_editor_names:
            return
        ctx = {k: v for k, v in context.items() if v is not None and v != ""}
        self.entries.append({
            "id": len(self.entries) + 1,
            "kind": kind,
            "file": file,
            "json_path": json_path,
            "context": ctx,
            "text": text,
            "translation": "",
        })

    def load_json(self, name):
        p = self.data_dir / name
        if not p.is_file():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            print("[warn] 解析 %s 失败，已跳过: %s" % (name, exc), file=sys.stderr)
            return None

    def _load_map_names(self):
        for info in self.load_json("MapInfos.json") or []:
            if isinstance(info, dict) and isinstance(info.get("name"), str):
                self.map_names[info.get("id")] = info["name"]

    def _walk_strings(self, obj, file, path, kind, **context):
        """递归提取对象中所有字符串（用于 System.terms.messages 等）"""
        if isinstance(obj, dict):
            for k, v in obj.items():
                self._walk_strings(v, file, path + pk(k), kind, **context)
        elif isinstance(obj, list):
            for idx, v in enumerate(obj):
                self._walk_strings(v, file, path + pi(idx), kind, **context)
        elif isinstance(obj, str):
            self.add(kind, file, path, obj, **context)

    # ---------- System.json ----------

    def extract_system(self):
        data = self.load_json("System.json")
        if not isinstance(data, dict):
            return
        f = "System.json"
        self.add("game_title", f, "$" + pk("gameTitle"), data.get("gameTitle", ""))
        for vk in ("boatName", "shipName", "airshipName"):
            self.add("vehicle_name", f, "$" + pk(vk), data.get(vk, ""), vehicle=vk)
        self.add("currency_unit", f, "$" + pk("currencyUnit"), data.get("currencyUnit", ""))
        for arr in ("elements", "skillTypes", "weaponTypes", "armorTypes", "equipTypes"):
            for idx, v in enumerate(data.get(arr) or []):
                if isinstance(v, str):
                    self.add("type_name", f, "$" + pk(arr) + pi(idx), v,
                             group=arr, index=idx)
        terms = data.get("terms") or {}
        for group in ("basic", "commands", "params"):
            for idx, v in enumerate(terms.get(group) or []):
                if isinstance(v, str):
                    self.add("term", f, "$" + pk("terms") + pk(group) + pi(idx), v,
                             group="terms." + group, index=idx)
        self._walk_strings(terms.get("messages") or {}, f,
                           "$" + pk("terms") + pk("messages"), "term",
                           group="terms.messages")
        # 开关/变量名 = 编辑器标签（默认不提取，--include-editor-names 开启）
        for arr in ("switches", "variables"):
            for idx, v in enumerate(data.get(arr) or []):
                if isinstance(v, str):
                    self.add("editor_name", f, "$" + pk(arr) + pi(idx), v,
                             group=arr, index=idx)

    # ---------- 数据库文件 ----------

    def extract_database(self):
        specs = dict(DB_SPECS)
        if self.args.include_animations:
            specs["Animations.json"] = [("name", "name"), ("note", "note")]
        for fname, fields in specs.items():
            data = self.load_json(fname)
            if not isinstance(data, list):
                continue
            for idx, rec in enumerate(data):
                if not isinstance(rec, dict):
                    continue
                base = "$" + pi(idx)
                rec_name = rec.get("name") if isinstance(rec.get("name"), str) else None
                for field, kind in fields:
                    val = rec.get(field)
                    if isinstance(val, str):
                        self.add(kind, fname, base + pk(field), val,
                                 record_id=rec.get("id"), record_name=rec_name)
        self.extract_troop_pages()

    def extract_troop_pages(self):
        troops = self.load_json("Troops.json")
        if not isinstance(troops, list):
            return
        for idx, troop in enumerate(troops):
            if not isinstance(troop, dict):
                continue
            for pidx, page in enumerate(troop.get("pages") or []):
                if not isinstance(page, dict):
                    continue
                ctx = {"record_id": troop.get("id"),
                       "record_name": troop.get("name"),
                       "page": pidx}
                self.walk_command_list(page.get("list") or [], "Troops.json",
                                       "$" + pi(idx) + pk("pages") + pi(pidx) + pk("list"),
                                       ctx)

    # ---------- 事件指令 ----------

    def extract_common_events(self):
        data = self.load_json("CommonEvents.json")
        if not isinstance(data, list):
            return
        for idx, ce in enumerate(data):
            if not isinstance(ce, dict):
                continue
            ctx = {"record_id": ce.get("id"), "record_name": ce.get("name")}
            self.walk_command_list(ce.get("list") or [], "CommonEvents.json",
                                   "$" + pi(idx) + pk("list"), ctx)

    def extract_maps(self):
        for path in sorted(self.data_dir.glob("Map[0-9][0-9][0-9].json")):
            data = self.load_json(path.name)
            if not isinstance(data, dict):
                continue
            try:
                map_id = int(path.stem[3:])
            except ValueError:
                map_id = None
            for eidx, ev in enumerate(data.get("events") or []):
                if not isinstance(ev, dict):
                    continue
                for pidx, page in enumerate(ev.get("pages") or []):
                    if not isinstance(page, dict):
                        continue
                    ctx = {"map_id": map_id,
                           "map": self.map_names.get(map_id) or path.stem,
                           "event_id": ev.get("id"),
                           "event_name": ev.get("name"),
                           "page": pidx}
                    self.walk_command_list(
                        page.get("list") or [], path.name,
                        "$" + pk("events") + pi(eidx) + pk("pages") + pi(pidx) + pk("list"),
                        ctx)

    def walk_command_list(self, lst, file, list_path, ctx):
        """遍历事件指令列表，提取各类文本。

        多行合并类指令（101/105/108/355）的 json_path 指向首指令，
        context.lines 记录合并的行数，回填时据此重拆后续 401/405/408/655 链。
        """
        i, n = 0, len(lst)
        while i < n:
            cmd = lst[i]
            if not isinstance(cmd, dict):
                i += 1
                continue
            code = cmd.get("code")
            params = cmd.get("parameters") or []
            cmd_path = list_path + pi(i)

            # -- 多行合并类：101对话 / 105滚动文本 / 108注释 / 355脚本 --
            if code in (101, 105, 108, 355):
                cont = {101: 401, 105: 405, 108: 408, 355: 655}[code]
                kind = {101: "dialogue", 105: "scroll_text",
                        108: "comment", 355: "script"}[code]
                lines = []
                # 108/355 的首行在本指令 parameters[0]；101/105 的内容全在后续指令
                if code in (108, 355) and params and isinstance(params[0], str):
                    lines.append(params[0])
                j = i + 1
                while j < n and isinstance(lst[j], dict) and lst[j].get("code") == cont:
                    p = lst[j].get("parameters") or []
                    lines.append(p[0] if p and isinstance(p[0], str) else "")
                    j += 1
                if kind == "dialogue":
                    face = params[0] if params and isinstance(params[0], str) else ""
                    self.add(kind, file, cmd_path, "\n".join(lines),
                             lines=len(lines), face=face, **ctx)
                else:
                    self.add(kind, file, cmd_path, "\n".join(lines),
                             lines=len(lines), **ctx)
                i = j
                continue

            # -- 选项 --
            if code == 102:
                choices = params[0] if params and isinstance(params[0], list) else []
                for k, c in enumerate(choices):
                    if isinstance(c, str):
                        self.add("choice", file,
                                 cmd_path + pk("parameters") + pi(0) + pi(k), c,
                                 choice_index=k, **ctx)
            elif code == 402:
                # When [选项] 标签：不直接显示，但应与对应选项译文一致
                if len(params) >= 2 and isinstance(params[1], str):
                    self.add("choice_label", file,
                             cmd_path + pk("parameters") + pi(1), params[1],
                             choice_index=params[0] if isinstance(params[0], int) else None,
                             **ctx)

            # -- 插件指令 --
            elif code == 356:  # MV：整条命令字符串
                if params and isinstance(params[0], str):
                    self.add("plugin_command", file,
                             cmd_path + pk("parameters") + pi(0), params[0],
                             style="MV", **ctx)
            elif code == 357:  # MZ：[插件名, 命令名, 校验码, {参数:值}]
                if len(params) >= 4 and isinstance(params[3], dict):
                    for k, v in params[3].items():
                        if not isinstance(v, str):
                            continue
                        sv = v.strip()
                        if not sv or NUMERIC_RE.match(sv) or sv.lower() in SKIP_357_VALUES:
                            continue
                        self.add("plugin_command", file,
                                 cmd_path + pk("parameters") + pi(3) + pk(k), v,
                                 style="MZ", plugin=params[0], command=params[1],
                                 param=k, **ctx)

            # -- 事件内改演员名/昵称/简介（玩家可见） --
            elif code in (320, 324, 325):
                kind = {320: "actor_name", 324: "actor_nickname",
                        325: "actor_profile"}[code]
                if len(params) >= 2 and isinstance(params[1], str):
                    self.add(kind, file,
                             cmd_path + pk("parameters") + pi(1), params[1],
                             actor_id=params[0] if isinstance(params[0], int) else None,
                             **ctx)

            i += 1

    # ---------- 入口 ----------

    def run(self):
        self.extract_system()
        self.extract_database()
        self.extract_common_events()
        self.extract_maps()
        return self.entries


# ---------- 工具函数 ----------

def find_data_dir(root):
    """在 游戏根目录 / root/data / root/www/data 中寻找含 System.json 的目录"""
    for c in (root, root / "data", root / "www" / "data"):
        if (c / "System.json").is_file():
            return c
    return None


def merge_old(entries, old_path):
    """从旧提取结果保留 translation（按 file+json_path+kind 匹配）"""
    p = Path(old_path)
    try:
        old = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        print("[warn] 无法读取旧文件 %s: %s" % (old_path, exc), file=sys.stderr)
        return 0
    lut = {}
    for e in old.get("entries", []):
        tr = e.get("translation") or ""
        if tr:
            lut[(e.get("file"), e.get("json_path"), e.get("kind"))] = tr
    hit = 0
    for e in entries:
        tr = lut.get((e["file"], e["json_path"], e["kind"]))
        if tr:
            e["translation"] = tr
            hit += 1
    return hit


def build_parser():
    ap = argparse.ArgumentParser(
        prog="rmmv_text_extractor.py",
        description="RPG Maker MV/MZ 游戏文本提取 → JSON 翻译工作文件")
    ap.add_argument("game_dir", help="游戏根目录 / www 目录 / data 目录")
    ap.add_argument("-o", "--output", default="extracted_text.json",
                    help="输出 JSON 路径（默认 extracted_text.json）")
    ap.add_argument("--kinds", default=None,
                    help="只保留指定 kind（逗号分隔），kind 清单见 README.md")
    ap.add_argument("--skip-comments", action="store_true",
                    help="跳过注释（108/408）")
    ap.add_argument("--skip-scripts", action="store_true",
                    help="跳过脚本行（355/655）")
    ap.add_argument("--skip-notes", action="store_true",
                    help="跳过数据库 note 字段（开发者标签）")
    ap.add_argument("--skip-choice-labels", action="store_true",
                    help="跳过选项分支标签（402，不显示于游戏内）")
    ap.add_argument("--include-editor-names", action="store_true",
                    help="提取开关/变量等编辑器标签（默认不提取）")
    ap.add_argument("--include-animations", action="store_true",
                    help="提取 Animations.json 名称（默认不提取）")
    ap.add_argument("--merge-old", metavar="OLD.json", default=None,
                    help="从旧提取结果保留 translation（按 file+json_path+kind 匹配）")
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)

    root = Path(args.game_dir)
    if not root.exists():
        print("[error] 目录不存在: %s" % root, file=sys.stderr)
        return 2
    data_dir = find_data_dir(root)
    if data_dir is None:
        print("[error] 未找到 RPG Maker MV/MZ 数据目录（其中应有 System.json）\n"
              "       期望下列之一: %s\\data\\ 或 %s\\www\\data\\ 或 %s 本身即 data 目录"
              % (root, root, root), file=sys.stderr)
        return 2

    kinds = None
    if args.kinds:
        kinds = {k.strip() for k in args.kinds.split(",") if k.strip()}
        unknown = kinds - KNOWN_KINDS
        if unknown:
            print("[warn] 未知 kind（不会匹配任何条目）: %s" % sorted(unknown),
                  file=sys.stderr)

    entries = TextExtractor(data_dir, args, kinds).run()

    merged = 0
    if args.merge_old:
        merged = merge_old(entries, args.merge_old)

    kind_counts = Counter(e["kind"] for e in entries)
    source_chars = sum(len(e["text"]) for e in entries)
    translated = sum(1 for e in entries if e["translation"])

    game_title = ""
    try:
        sysdoc = json.loads((data_dir / "System.json").read_text(encoding="utf-8"))
        game_title = sysdoc.get("gameTitle", "")
    except Exception:
        pass

    doc = {
        "meta": {
            "tool": "rmmv_text_extractor",
            "tool_version": TOOL_VERSION,
            "game_title": game_title,
            "data_dir": str(data_dir),
            "extracted_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "entry_count": len(entries),
            "kind_counts": dict(sorted(kind_counts.items())),
            "source_chars": source_chars,
            "translated_count": translated,
            "merged_from_old": merged,
            "options": {
                "kinds": sorted(kinds) if kinds else None,
                "skip_comments": args.skip_comments,
                "skip_scripts": args.skip_scripts,
                "skip_notes": args.skip_notes,
                "skip_choice_labels": args.skip_choice_labels,
                "include_editor_names": args.include_editor_names,
                "include_animations": args.include_animations,
            },
        },
        "entries": entries,
    }

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")

    print("[ok] 提取 %d 条文本 | 共 %s 字符 | 写入: %s"
          % (len(entries), format(source_chars, ","), out))
    for k, c in kind_counts.most_common():
        print("     %-16s %d" % (k, c))
    if merged:
        print("[ok] 从旧文件保留 %d 条已有翻译" % merged)
    if not entries:
        print("[warn] 没有提取到任何文本，请检查游戏目录与选项", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
