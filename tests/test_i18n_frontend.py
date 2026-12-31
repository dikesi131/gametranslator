"""前端阶段 A i18n 覆盖检查（调用 Node 脚本）。

用法：uv run python tests/test_i18n_frontend.py
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    node = shutil.which("node")
    if not node:
        print("跳过：未找到 node，无法运行前端 i18n 检查")
        return
    script = ROOT / "scripts" / "check_i18n.mjs"
    proc = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr, file=sys.stderr)
        raise AssertionError("前端 i18n key 覆盖检查失败")
    print(proc.stdout.strip())
    print("\n=== I18N FRONTEND TESTS PASSED ===")


if __name__ == "__main__":
    main()
