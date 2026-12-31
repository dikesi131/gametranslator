#!/usr/bin/env python3
"""Game Translator 启动入口。

用法（uv 环境，无需手动激活虚拟环境）:
    uv run python run.py                 # 启动并自动打开浏览器 http://127.0.0.1:8765
    uv run python run.py --port 9000     # 指定端口
    uv run python run.py --no-browser    # 不自动打开浏览器
    uv run python run.py --reload        # 开发模式（后端代码热重载）
"""

import io
import os
import secrets
import sys
import threading
import webbrowser
from urllib.parse import quote

# 打包出的 exe 在英文 Windows 上 stdout 是 cp1252，中文提示会 UnicodeEncodeError 导致启动即崩
for _stream in (sys.stdout, sys.stderr):
    if isinstance(_stream, io.TextIOWrapper):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def main():
    args = sys.argv[1:]
    port = int(os.environ.get("PORT", "8765"))
    if "--port" in args:
        port = int(args[args.index("--port") + 1])
    open_browser = "--no-browser" not in args
    reload = "--reload" in args
    token = (os.environ.get("GT_API_TOKEN") or "").strip() or secrets.token_urlsafe(24)
    os.environ["GT_API_TOKEN"] = token

    import uvicorn

    url = f"http://127.0.0.1:{port}/#/?token={quote(token)}"
    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    else:
        print(f"请打开浏览器访问: {url}")
    frozen = bool(getattr(sys, "frozen", False))
    if frozen and not reload:
        from backend.main import app

        uvicorn.run(app, host="127.0.0.1", port=port)
    else:
        uvicorn.run("backend.main:app", host="127.0.0.1", port=port, reload=reload)


if __name__ == "__main__":
    main()
