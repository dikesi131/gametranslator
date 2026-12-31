"""控制台编码回归：非中文 locale 下（英文 Windows 默认 cp1252）中文 print 会 UnicodeEncodeError。

这个坑在 CI 上崩过一次（Release 工作流 build-windows 步骤），而且会让打包出的
GameTranslator.exe 在启动 uvicorn 之前就退出。用法：uv run python tests/test_release_prints.py
"""

import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from _server import ROOT, free_port

# 强制还原英文 Windows 的编码环境；macOS/Linux 上同样生效
CP1252 = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}


def _run_utf8_only_probe():
    """先证明 cp1252 环境确实会炸，否则后面的断言都是空跑。"""
    r = subprocess.run(
        [sys.executable, "-c", "print('中文')"],
        env=CP1252,
        capture_output=True,
    )
    assert r.returncode != 0, "cp1252 环境未生效，本测试无法复现问题"
    assert b"UnicodeEncodeError" in r.stderr, r.stderr[-300:]


def test_build_release():
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_release.py"), "--source-only"],
        env=CP1252,
        cwd=str(ROOT),
        capture_output=True,
        timeout=600,
    )
    out = r.stdout + r.stderr
    assert r.returncode == 0, (
        f"构建失败 rc={r.returncode}\n{out[-1200:].decode('utf-8', 'replace')}"
    )
    assert "源码包".encode() in r.stdout, "没有走到中文 print，测试未覆盖到崩点"
    return out


def test_run_py_starts():
    port = free_port()
    with tempfile.TemporaryDirectory(prefix="gt-enc-") as tmp:
        env = {
            **CP1252,
            "GT_DB_PATH": str(Path(tmp) / "test.db"),
            "GT_CONFIG_PATH": str(Path(tmp) / "config.json"),
            "GT_DATA_DIR": tmp,
            "GT_API_TOKEN": "enc-token",
            "GT_SECRET_BACKEND": "file",
        }
        log = Path(tmp) / "server.log"
        with open(log, "wb") as fp:
            proc = subprocess.Popen(
                [sys.executable, str(ROOT / "run.py"), "--no-browser", "--port", str(port)],
                env=env,
                cwd=str(ROOT),
                stdout=fp,
                stderr=subprocess.STDOUT,
            )
            try:
                deadline = time.time() + 30
                health = None
                while time.time() < deadline:
                    if proc.poll() is not None:
                        raise AssertionError(
                            f"启动即崩 exit={proc.returncode}\n{log.read_bytes()[-1200:].decode('utf-8', 'replace')}"
                        )
                    try:
                        with urllib.request.urlopen(
                            f"http://127.0.0.1:{port}/api/health", timeout=2
                        ) as res:
                            health = res.read()
                        break
                    except Exception:
                        time.sleep(0.4)
                assert health and b'"ok":true' in health.replace(b" ", b""), health
                body = log.read_bytes()
                assert "请打开浏览器访问".encode() in body, "没有走到中文 print，测试未覆盖到崩点"
                assert b"UnicodeEncodeError" not in body
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(10)
                    except subprocess.TimeoutExpired:
                        proc.kill()


def main():
    _run_utf8_only_probe()
    print("[1] cp1252 复现环境有效（裸 print 中文确实会 UnicodeEncodeError）OK")
    test_build_release()
    print("[2] scripts/build_release.py 在 cp1252 下构建成功 OK")
    test_run_py_starts()
    print("[3] run.py 在 cp1252 下正常启动并通过 /api/health OK")
    print("\n=== RELEASE PRINT ENCODING TESTS PASSED ===")


if __name__ == "__main__":
    main()
