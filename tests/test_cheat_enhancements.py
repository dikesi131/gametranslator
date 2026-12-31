"""Translator Cheat UI 增强版 JS 逻辑测试与资产完整性检查。

用法：uv run python tests/test_cheat_enhancements.py
（Node.js 可用时运行 tests/js/cheat_enhancements.test.mjs；否则跳过 JS 测试）
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLED = ROOT / "backend" / "cheat" / "bundled"
CHEAT = BUNDLED / "cheat"


def test_assets():
    required = [
        BUNDLED / "LICENSE-CheatUI.txt",
        BUNDLED / "version-mv.json.tmpl",
        BUNDLED / "version-mz.json.tmpl",
        CHEAT / "init" / "import.js",
        CHEAT / "js" / "runtime" / "RecollectionHelper.js",
        CHEAT / "js" / "runtime" / "EventActivation.js",
        CHEAT / "js" / "runtime" / "SaveBackupManager.js",
        CHEAT / "panels" / "RecollectionPanel.js",
        CHEAT / "panels" / "SaveBackupPanel.js",
        CHEAT / "panels" / "ValueLocksPanel.js",
        CHEAT / "panels" / "ExtraDatabasePanel.js",
        CHEAT / "panels" / "RawDatabasePanel.js",
    ]
    for path in required:
        assert path.is_file(), f"缺少增强版资产: {path}"

    nav = (CHEAT / "js" / "ui" / "NavigationModule.js").read_text(encoding="utf-8")
    for component in (
        "recollection-panel",
        "save-backup-panel",
        "value-locks-panel",
        "extra-database-panel",
        "raw-database-panel",
    ):
        assert f'component: "{component}"' in nav, f"导航未注册 {component}"

    catalog = (CHEAT / "js" / "ui" / "FeatureCatalog.js").read_text(encoding="utf-8")
    for panel in (
        "recollection-panel",
        "save-backup-panel",
        "value-locks-panel",
        "extra-database-panel",
        "raw-database-panel",
    ):
        assert f'"{panel}"' in catalog, f"FeatureCatalog 未注册 {panel}"

    modal = (CHEAT / "CheatModal.js").read_text(encoding="utf-8")
    for name in (
        "RecollectionPanel",
        "SaveBackupPanel",
        "ValueLocksPanel",
        "ExtraDatabasePanel",
        "RawDatabasePanel",
    ):
        assert name in modal, f"CheatModal 未注册组件 {name}"

    value_locks = (CHEAT / "js" / "runtime" / "ValueLocks.js").read_text(encoding="utf-8")
    for kind in ("actor_hp", "actor_level", "actor_param", "enemy_hp", "enemy_param"):
        assert kind in value_locks, f"ValueLocks 缺少锁类型 {kind}"

    database = (CHEAT / "js" / "runtime" / "DatabaseOverrides.js").read_text(encoding="utf-8")
    for token in ("RAW_DATABASES", "applyRaw", "resetRaw", "rawEntries", "commonEvent"):
        assert token in database, f"DatabaseOverrides 缺少 {token}"

    helper = (CHEAT / "js" / "runtime" / "RecollectionHelper.js").read_text(encoding="utf-8")
    for token in ("unmetConditionCount", "unlocked"):
        assert token in helper, f"RecollectionHelper 缺少 {token}"

    activation = (CHEAT / "js" / "runtime" / "EventActivation.js").read_text(encoding="utf-8")
    assert "export function satisfyMapRecollectionConditions" in activation

    recollect = (CHEAT / "panels" / "RecollectionPanel.js").read_text(encoding="utf-8")
    for token in (
        "一键满足当前地图疑似回想条件",
        "satisfyMapRecollectionConditions",
        "已解锁回想",
        "未解锁回想",
        "unmetConditionCount",
    ):
        assert token in recollect, f"RecollectionPanel 缺少 {token}"
    assert "只看疑似回想" not in recollect, "旧的「只看疑似回想」复选框应已并入筛选"

    print("[1] 增强版资产/导航/面板注册检查 OK")


def test_mdi_icons():
    css = (CHEAT / "libs" / "mdi" / "materialdesignicons.min.css").read_text(encoding="utf-8")
    available = set(re.findall(r"\.(mdi-[a-z0-9-]+)::?before", css))
    missing = []
    for js_file in CHEAT.rglob("*.js"):
        text = js_file.read_text(encoding="utf-8", errors="ignore")
        used = set(re.findall(r"\b(mdi-[a-z0-9-]+)\b", text))
        for icon in sorted(used - available):
            missing.append(f"{js_file.relative_to(CHEAT)}: {icon}")
    assert not missing, "引用了 MDI 子集中不存在的图标:\n" + "\n".join(missing)
    print("[2] MDI 图标引用与子集字体一致性检查 OK")


def test_js_suite():
    node = shutil.which("node")
    if not node:
        print("[2] 跳过：未找到 node，无法运行 JS 逻辑测试")
        return
    script = ROOT / "tests" / "js" / "cheat_enhancements.test.mjs"
    assert script.is_file()
    proc = subprocess.run(
        # .mjs 已强制 ESM；--experimental-default-type 在 Node 26 被移除，加上去反而跑不起来
        [node, str(script)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr, file=sys.stderr)
        raise AssertionError("JS 增强功能测试失败")
    print(proc.stdout.strip())


def main():
    test_assets()
    test_mdi_icons()
    test_js_suite()
    print("\n=== CHEAT ENHANCEMENT TESTS PASSED ===")


if __name__ == "__main__":
    main()
