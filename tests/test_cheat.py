"""Cheat UI 管理 API 测试：状态、安装、升级、dry-run、卸载（MV/MZ）。

用法：uv run python tests/test_cheat.py
所有修改都在临时合成游戏目录中进行，不触碰真实游戏。
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from _server import TestServer  # noqa: E402

from backend.engines.godot import pck  # noqa: E402

MAIN_JS = """// game main
PluginManager.setup($plugins);
window.onload = function () {
    SceneManager.run(Scene_Boot);
};
"""


def make_package(base: Path, version: str) -> Path:
    pkg = base / f"rpg-cheat-ui-{version}"
    for engine in ("mv", "mz"):
        if engine == "mv":
            cheat = pkg / "mv" / "www" / "cheat"
            version_file = pkg / "mv" / "www" / "cheat-version-description.json"
        else:
            cheat = pkg / "mz" / "cheat"
            version_file = pkg / "mz" / "cheat-version-description.json"
        (cheat / "init").mkdir(parents=True)
        # import.js 故意在两版中保持相同，验证目录内容指纹能发现其它文件变化
        (cheat / "init" / "import.js").write_text("// import marker\n", encoding="utf-8")
        (cheat / "MainComponent.js").write_text(f"// version {version}\n", encoding="utf-8")
        version_file.write_text(
            f'{{\n  "schema": 1,\n  "layout": "legacy",\n  "edition": "offline",\n'
            f'  "version": "{version}",\n  "engine": "{engine.upper()}"\n}}\n',
            encoding="utf-8",
        )
    return pkg


def make_mv_game(tmp: Path) -> Path:
    game = tmp / "mv_game"
    data = game / "www" / "data"
    js = game / "www" / "js"
    data.mkdir(parents=True)
    js.mkdir(parents=True)
    (game / "www" / "js" / "plugins").mkdir()
    (game / "www" / "js" / "plugins" / "Hendrix_Localization.js").write_text(
        "// paid plugin sentinel\n", encoding="utf-8"
    )
    (game / "www" / "game_messages.csv").write_text("keep me\n", encoding="utf-8")
    (js / "plugins.js").write_text("var $plugins = [];\n", encoding="utf-8")
    (js / "main.js").write_text(MAIN_JS, encoding="utf-8")
    (data / "System.json").write_text(
        '{"gameTitle":"测试 MV","switches":["","开关1"],"variables":["","变量1"]}',
        encoding="utf-8",
    )
    return game


def make_mz_game(tmp: Path) -> Path:
    game = tmp / "mz_game"
    for rel in ("data", "js/plugins"):
        (game / rel).mkdir(parents=True)
    (game / "js" / "rmmz_core.js").write_text("// rmmz\n", encoding="utf-8")
    (game / "js" / "plugins.js").write_text("var $plugins = [];\n", encoding="utf-8")
    (game / "js" / "main.js").write_text(MAIN_JS, encoding="utf-8")
    (game / "data" / "System.json").write_text(
        '{"gameTitle":"测试 MZ","advanced":{"gameId":1}}', encoding="utf-8"
    )
    return game


def make_godot_game(tmp: Path) -> Path:
    game = tmp / "godot_game"
    game.mkdir()
    pck.build_pck({"tyrano/data/scenario/a.ks": "你好\n".encode()}, game / "Game.pck")
    return game


def main():
    tmp = Path(tempfile.mkdtemp(prefix="gt-cheat-test-"))
    try:
        pkg_old = make_package(tmp / "packages", "1.13.0")
        pkg_new = make_package(tmp / "packages", "1.14.1")
        mv_game = make_mv_game(tmp)
        mz_game = make_mz_game(tmp)
        godot_game = make_godot_game(tmp)

        with TestServer() as c:
            c.put("/api/settings", json={"settings": {"cheat_package_path": str(pkg_old)}})
            mv = c.post("/api/projects", json={"game_dir": str(mv_game)}).json()
            assert mv["engine"] == "rpgmaker-mv", mv
            mz = c.post("/api/projects", json={"game_dir": str(mz_game)}).json()
            assert mz["engine"] == "rpgmaker-mz", mz
            godot = c.post("/api/projects", json={"game_dir": str(godot_game)}).json()
            assert godot["engine"] == "godot", godot

            # 未安装状态
            st = c.get(f"/api/projects/{mv['id']}/cheat/status").json()
            assert st["supported"] and not st["installed"], st
            assert st["package_version"] == "1.13.0", st
            assert st["installer_available"], st
            assert st["package_path"] == str(pkg_old.resolve()), st

            # dry-run 不改文件
            r = c.post(f"/api/projects/{mv['id']}/cheat/install", json={"dry_run": True}).json()
            assert r["ok"] and "[DRY ]" in r["log"], r
            assert not (mv_game / "www" / "cheat").exists()
            assert (mv_game / "www" / "js" / "main.js").read_text(encoding="utf-8") == MAIN_JS

            # 安装旧版
            r = c.post(f"/api/projects/{mv['id']}/cheat/install", json={"dry_run": False}).json()
            assert r["ok"], r
            st = c.get(f"/api/projects/{mv['id']}/cheat/status").json()
            assert st["installed"] and st["installed_version"] == "1.13.0", st
            assert st["dir_match"] and st["version_match"] and not st["requires_force"], st
            assert (mv_game / "www" / "cheat" / "MainComponent.js").read_text(
                encoding="utf-8"
            ) == "// version 1.13.0\n"
            assert (mv_game / "www" / "js" / "main.js.bak-cheat").read_text(
                encoding="utf-8"
            ) == MAIN_JS
            main_after_install = (mv_game / "www" / "js" / "main.js").read_text(encoding="utf-8")
            assert "[Cheat UI 1.13.0]" in main_after_install, main_after_install

            # 切换新版源包：检测有更新；不加 force 安全跳过
            c.put("/api/settings", json={"settings": {"cheat_package_path": str(pkg_new)}})
            st = c.get(f"/api/projects/{mv['id']}/cheat/status").json()
            assert st["package_version"] == "1.14.1", st
            assert st["update_available"] and st["requires_force"], st
            r = c.post(f"/api/projects/{mv['id']}/cheat/install", json={"dry_run": False}).json()
            assert not r["ok"] and r.get("needs_force"), r
            st = c.get(f"/api/projects/{mv['id']}/cheat/status").json()
            assert st["installed_version"] == "1.13.0", st

            # force 升级
            r = c.post(
                f"/api/projects/{mv['id']}/cheat/install",
                json={"dry_run": False, "force": True},
            ).json()
            assert r["ok"], r
            st = c.get(f"/api/projects/{mv['id']}/cheat/status").json()
            assert st["installed_version"] == "1.14.1", st
            assert st["dir_match"] and st["version_match"], st
            assert st["backup_exists"], st
            bak = mv_game / "www" / "cheat.bak-telegames" / "MainComponent.js"
            assert bak.read_text(encoding="utf-8") == "// version 1.13.0\n"
            assert "[Cheat UI 1.14.1]" in (mv_game / "www" / "js" / "main.js").read_text(
                encoding="utf-8"
            )

            # 卸载 dry-run / 实际卸载：只移除 Cheat UI
            r = c.post(f"/api/projects/{mv['id']}/cheat/uninstall", json={"dry_run": True}).json()
            assert r["ok"] and "[DRY ]" in r["log"], r
            assert (mv_game / "www" / "cheat").is_dir()
            r = c.post(f"/api/projects/{mv['id']}/cheat/uninstall", json={"dry_run": False}).json()
            assert r["ok"], r
            st = c.get(f"/api/projects/{mv['id']}/cheat/status").json()
            assert not st["installed"] and not st["cheat_dir_exists"], st
            assert not st["main_js_loaded"], st
            assert (mv_game / "www" / "js" / "main.js").read_text(encoding="utf-8") == MAIN_JS
            assert (mv_game / "www" / "js" / "plugins.js").read_text(
                encoding="utf-8"
            ) == "var $plugins = [];\n"
            assert (mv_game / "www" / "js" / "plugins" / "Hendrix_Localization.js").is_file()
            assert (mv_game / "www" / "game_messages.csv").read_text(
                encoding="utf-8"
            ) == "keep me\n"

            # MZ 安装 + 缺少备份时卸载需要 force
            r = c.post(
                f"/api/projects/{mz['id']}/cheat/install",
                json={"dry_run": False, "force": True},
            ).json()
            assert r["ok"], r
            mz_main = mz_game / "js" / "main.js"
            assert "[Cheat UI 1.14.1]" in mz_main.read_text(encoding="utf-8")
            assert (mz_game / "cheat" / "init" / "import.js").is_file()
            (mz_game / "js" / "main.js.bak-cheat").unlink()
            r = c.post(f"/api/projects/{mz['id']}/cheat/uninstall", json={"dry_run": False}).json()
            assert not r["ok"], r
            assert (mz_game / "cheat").is_dir()
            r = c.post(
                f"/api/projects/{mz['id']}/cheat/uninstall",
                json={"dry_run": False, "force": True},
            ).json()
            assert r["ok"], r
            assert mz_main.read_text(encoding="utf-8") == MAIN_JS

            # 非 RPG Maker 项目 / 不存在的源包
            r = c.get(f"/api/projects/{godot['id']}/cheat/status")
            assert r.status_code == 400 and "仅支持 RPG Maker" in r.json()["detail"]
            c.put(
                "/api/settings",
                json={"settings": {"cheat_package_path": str(tmp / "missing_package")}},
            )
            st = c.get(f"/api/projects/{mv['id']}/cheat/status").json()
            assert not st["package_available"] and st["package_error"], st
            r = c.post(f"/api/projects/{mv['id']}/cheat/install", json={"dry_run": False})
            assert r.status_code == 400, r.text

            # 默认使用内置 Translator 增强版（不配置外部源包）
            c.put("/api/settings", json={"settings": {"cheat_package_path": str(pkg_new)}})
            r = c.post(
                f"/api/projects/{mv['id']}/cheat/install",
                json={"dry_run": False, "force": True},
            ).json()
            assert r["ok"], r
            st = c.get(f"/api/projects/{mv['id']}/cheat/status").json()
            assert st["installed_flavor"] == "upstream", st
            c.put("/api/settings", json={"settings": {"cheat_package_path": ""}})
            st = c.get(f"/api/projects/{mv['id']}/cheat/status").json()
            assert st["package_bundled"] and st["package_flavor"] == "translator", st
            assert st["package_enhancement_version"] == "1.0.0", st
            assert st["update_available"] and st["requires_force"], st
            r = c.post(
                f"/api/projects/{mv['id']}/cheat/install",
                json={"dry_run": False, "force": True},
            ).json()
            assert r["ok"], r
            st = c.get(f"/api/projects/{mv['id']}/cheat/status").json()
            assert st["installed_flavor"] == "translator", st
            assert st["installed_enhancement_version"] == "1.0.0", st
            assert st["dir_match"] and st["version_match"], st
            version_meta = json.loads(
                (mv_game / "www" / "cheat-version-description.json").read_text(encoding="utf-8")
            )
            assert version_meta["flavor"] == "translator"
            assert version_meta["enhancement_version"] == "1.0.0"
            assert (mv_game / "www" / "cheat" / "panels" / "RecollectionPanel.js").is_file()
            assert (mv_game / "www" / "cheat" / "panels" / "SaveBackupPanel.js").is_file()
            assert (mv_game / "www" / "cheat" / "panels" / "ValueLocksPanel.js").is_file()
            assert (mv_game / "www" / "cheat" / "panels" / "RawDatabasePanel.js").is_file()
            assert (mv_game / "www" / "cheat" / "js" / "runtime" / "EventActivation.js").is_file()
            # 单面板：main.js 仍只有一段 loader
            main_now = (mv_game / "www" / "js" / "main.js").read_text(encoding="utf-8")
            assert main_now.count("cheatScript.src = \"cheat/init/import.js\"") == 1, main_now

        print("=== CHEAT UI TESTS PASSED ===")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
