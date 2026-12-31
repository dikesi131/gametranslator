"""引擎识别回归测试（MV/MZ 判定）。"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.engines.rpgmaker.mv_mz import RpgMakerMvMzAdapter  # noqa: E402


def _write_game(game: Path, *, www: bool, js_name: str, advanced: bool):
    base = game / "www" if www else game
    (base / "data").mkdir(parents=True)
    (base / "js").mkdir(parents=True)
    (base / "js" / js_name).write_text("// core\n", encoding="utf-8")
    sysjson = {"gameTitle": "t"}
    if advanced:
        sysjson["advanced"] = {}
    (base / "data" / "System.json").write_text(json.dumps(sysjson), encoding="utf-8")
    if www:
        (game / "package.json").write_text("{}", encoding="utf-8")


def main():
    tmp = Path(tempfile.mkdtemp())
    try:
        # MV 结构 + rpg_core.js，即使 System.json 带 advanced 也应是 MV
        g1 = tmp / "mv_with_advanced"
        _write_game(g1, www=True, js_name="rpg_core.js", advanced=True)
        assert RpgMakerMvMzAdapter.detect(g1) == "rpgmaker-mv"

        # 正常 MZ
        g2 = tmp / "mz"
        _write_game(g2, www=False, js_name="rmmz_core.js", advanced=True)
        assert RpgMakerMvMzAdapter.detect(g2) == "rpgmaker-mz"

        # 无 js 文件时保留旧行为（只有 System.json fallback）
        g3 = tmp / "fallback_mz"
        (g3 / "data").mkdir(parents=True)
        (g3 / "data" / "System.json").write_text(json.dumps({"advanced": {}}), encoding="utf-8")
        assert RpgMakerMvMzAdapter.detect(g3) == "rpgmaker-mz"

        g4 = tmp / "fallback_mv"
        (g4 / "data").mkdir(parents=True)
        (g4 / "data" / "System.json").write_text(json.dumps({"gameTitle": "t"}), encoding="utf-8")
        assert RpgMakerMvMzAdapter.detect(g4) == "rpgmaker-mv"

        print("=== ENGINE DETECT TESTS PASSED ===")
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    main()
