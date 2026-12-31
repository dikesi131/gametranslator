"""TyranoScript（TyranoBuilder）引擎适配器：识别、.ks 文本提取、译文回填。

数据形态（实测《母娘陥落》v6.00 + Electron 24.8.8）：
- 现行官方导出为 Electron 壳：游戏数据在 `resources/app.asar`（头为明文 JSON 文件树）；
  旧作/个别为 NW.js 或散目录（`data/` 或 `www/data/` + `tyrano/`）
- 剧本 `data/scenario/*.ks` 为纯文本宏脚本（UTF-8 为主）：
  非标签行即对白（可内嵌 [l]/[p]/[r] 等控制标签）、`#名字` 为说话人、
  `;` 注释 / `*label` / `@宏` / `[宏]` 行不提取
- HTML/JS 渲染，无字体缺字问题

回填（inject）：
- 散目录布局：译文 .ks 按相对路径输出（patch）或原位覆盖（game）
- asar 布局：默认**流式重打包 app.asar**（只重写被改 .ks，其余字节原样拷贝）；
  options.layout="dir" 时全解包为 resources/app 覆盖目录（Electron 优先加载 app 目录，
  可绕开 asar integrity 风险）；mode="game" 时先备份 .asar.bak 再原位重打包
"""

import re
import shutil
from pathlib import Path

from backend.i18n import t

from ..base import EngineAdapter
from . import asar, ks

VER_RE = re.compile(r"Ver\s*(\d+(?:\.\d+)*)")


def _decode(data: bytes):
    """返回 (text, 是否带 BOM)；UTF-8 失败回退 Shift_JIS"""
    bom = data.startswith(b"\xef\xbb\xbf")
    for enc in ("utf-8-sig", "cp932"):
        try:
            return data.decode(enc), bom
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace"), bom


class TyranoAdapter(EngineAdapter):
    id = "tyrano"
    ids = ("tyrano",)
    label = "TyranoScript"

    # ---------- 识别 ----------

    @classmethod
    def detect(cls, game_dir):
        return "tyrano" if cls.find_root(game_dir) else None

    @classmethod
    def find_root(cls, game_dir):
        """返回 (root, info) 或 None；info={asar, app_dir, data_dir}"""
        base = Path(game_dir)
        if not base.is_dir():
            return None
        cands = [base, *[p for p in sorted(base.iterdir()) if p.is_dir()]]
        for d in cands:
            info = cls._probe(d)
            if info:
                return d, info
        return None

    @staticmethod
    def _probe(d: Path):
        sav = next(d.glob("*_tyrano_data.sav"), None) is not None
        readme = d / "readme.txt"
        readme_hit = False
        if readme.is_file():
            try:
                readme_hit = (
                    "tyrano" in readme.read_bytes()[:4096].decode("utf-8", "ignore").lower()
                )
            except OSError:
                readme_hit = False
        asar_path = next(
            (p for p in (d / "resources" / "app.asar", d / "app.asar") if p.is_file()), None
        )
        app_dir = next(
            (
                p
                for p in (d / "resources" / "app", d / "app", d / "www")
                if p.is_dir() and (p / "data").is_dir()
            ),
            None,
        )
        data_dir = (
            (app_dir / "data") if app_dir else (d / "data" if (d / "data").is_dir() else None)
        )
        tyrano_dir = next(
            (
                p
                for p in (
                    (app_dir / "tyrano") if app_dir else None,
                    d / "tyrano",
                    d / "www" / "tyrano",
                )
                if p and p.is_dir()
            ),
            None,
        )
        asar_hit = False
        if asar_path:
            try:
                asar_hit = b'"tyrano"' in asar_path.read_bytes()[: 1024 * 1024]
            except OSError:
                asar_hit = False
        if not (sav or readme_hit or (tyrano_dir and data_dir) or asar_hit):
            return None
        return {"asar": asar_path, "app_dir": app_dir, "data_dir": data_dir}

    # ---------- 提取 ----------

    def extract(self, game_dir, options=None):
        found = self.find_root(game_dir)
        if not found:
            raise RuntimeError(
                t("不是可识别的 TyranoScript 游戏目录: {game_dir}", game_dir=game_dir)
            )
        root, info = found
        ks_sources = self._ks_sources(info)  # [(rel_posix, bytes)]
        entries = []
        ver = ""
        readme = root / "readme.txt"
        if readme.is_file():
            m = VER_RE.search(readme.read_bytes()[:4096].decode("utf-8", "ignore"))
            ver = m.group(1) if m else ""
        for rel, data in ks_sources:
            text, _bom = _decode(data)
            self._parse_ks(rel, text, entries)
        meta = {
            "engine_detail": "tyrano",
            "tyrano_version": ver,
            "layout": "asar" if info["asar"] and not info["data_dir"] else "dir",
            "ks_files": len(ks_sources),
            "game_title": root.name,
        }
        return entries, meta

    def _ks_sources(self, info):
        def keep(rel: str) -> bool:
            # 跳过作者备份目录与预览稿（内容重复，会污染条目与翻译记忆）
            return "/old/" not in f"/{rel}" and not Path(rel).name.startswith("_preview")

        out = []
        if info["data_dir"]:
            for fp in sorted(info["data_dir"].rglob("*.ks")):
                rel = fp.relative_to(info["data_dir"].parent).as_posix()
                if keep(rel):
                    out.append((rel, fp.read_bytes()))
            return out
        if info["asar"]:
            for rel, _meta in asar.list_files(info["asar"]):
                if rel.endswith(".ks") and rel.startswith("data/") and keep(rel):
                    out.append((rel, asar.read_file(info["asar"], rel)))
            return out
        raise RuntimeError(t("未找到 data/ 剧本目录或 app.asar"))

    def _parse_ks(self, rel, text, entries):
        ks.parse_entries(rel, text, entries)

    # ---------- 回填 ----------

    def inject(self, game_dir, entries, out_dir=None, mode="patch", options=None):
        options = options or {}
        found = self.find_root(game_dir)
        if not found:
            raise RuntimeError(
                t("不是可识别的 TyranoScript 游戏目录: {game_dir}", game_dir=game_dir)
            )
        root, info = found
        asar_src = info["asar"] if (info["asar"] and not info["data_dir"]) else None
        app_root = info["app_dir"] or (info["data_dir"].parent if info["data_dir"] else root)

        # 按文件聚合译文
        changes = {}
        applied = 0
        for e in entries:
            tr = (e.get("translation") or "").strip()
            if not tr:
                continue
            changes.setdefault(e["file"], {})[e["json_path"]] = tr
            applied += 1

        result = {
            "files_written": [],
            "entries_applied": applied,
            "errors": [],
            "out_dir": str(out_dir or ""),
            "layout": "asar" if asar_src else "dir",
        }
        if not changes:
            return result

        # 生成修改后的 .ks 字节
        new_files = {}
        for rel, repl in changes.items():
            try:
                if asar_src:
                    data = asar.read_file(asar_src, rel)
                else:
                    fp = app_root / rel
                    data = fp.read_bytes()
            except (asar.AsarError, OSError) as exc:
                result["errors"].append(t("{rel}: 读取失败 {exc}", rel=rel, exc=exc))
                continue
            new_data, errors = ks.apply_replacements(data, repl)
            result["errors"].extend(f"{rel}: {e}" for e in errors)
            new_files[rel] = new_data

        out_root = Path(out_dir) if out_dir else root.parent / "translated" / root.name
        if mode == "game":
            out_root = root
        result["out_dir"] = str(out_root)

        if asar_src is None:
            # 散目录布局：直接写 .ks
            for rel, data in new_files.items():
                dest = (out_root if mode == "patch" else app_root) / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                result["files_written"].append(str(dest))
            if mode == "patch":
                self._write_note(
                    out_root,
                    [
                        "把本目录下的 .ks 文件按相对路径复制覆盖到游戏的对应目录",
                        f"（本游戏为散目录布局，应用根目录: {app_root}）。",
                    ],
                )
            return result

        layout = (options.get("layout") or "asar").strip()
        if mode == "game":
            bak = asar_src.with_name(asar_src.name + ".bak")
            if not bak.is_file():
                shutil.copy2(asar_src, bak)
            hits, missed = asar.repack_with_replacements(asar_src, asar_src, new_files)
            self._check_hits(hits, missed, new_files, result)
            result["files_written"].append(str(asar_src))
            return result

        if layout == "dir":
            app_out = out_root / "app"
            asar.extract_all(asar_src, app_out)
            for rel, data in new_files.items():
                dest = app_out / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                result["files_written"].append(str(dest))
            self._write_note(
                out_root,
                [
                    "把本补丁的 app 目录整体放入游戏的 resources/ 下（即 resources/app/）。",
                    "Electron 优先加载 app 目录、忽略 app.asar，无需改原包；",
                    "还原时删除 resources/app 目录即可。",
                ],
            )
            return result

        dest_asar = out_root / "app.asar"
        dest_asar.parent.mkdir(parents=True, exist_ok=True)
        hits, missed = asar.repack_with_replacements(asar_src, dest_asar, new_files)
        self._check_hits(hits, missed, new_files, result)
        result["files_written"].append(str(dest_asar))
        self._write_note(
            out_root,
            [
                "备份游戏原 resources/app.asar（改名 app.asar.bak），",
                "再用本补丁的 app.asar 替换之；启动游戏即为中文版。",
                "若替换后游戏无法启动（个别发行版启用 asar 完整性校验），",
                "改用回填对话框的「解包覆盖目录」布局重新回填。",
            ],
        )
        return result

    @staticmethod
    def _check_hits(hits, missed, new_files, result):
        if missed:
            result["errors"].append(
                t("asar 中未找到 {n} 个目标文件: {missed}", n=len(missed), missed=missed[:5])
            )
        if hits != len(new_files) - len(missed):
            result["errors"].append(
                t("替换计数异常: hits={hits} missed={missed}", hits=hits, missed=len(missed))
            )

    @staticmethod
    def _write_note(out_root, lines):
        note = out_root / "安装说明.txt"
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text("\n".join(["汉化补丁 安装说明", "", *lines]), encoding="utf-8")
