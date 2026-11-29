#!/usr/bin/env python3
"""Game Translator 启动入口。

用法（uv 环境，无需手动激活虚拟环境）:
    uv run python run.py                 # 启动并自动打开浏览器 http://127.0.0.1:8765
    uv run python run.py --port 9000     # 指定端口
    uv run python run.py --no-browser    # 不自动打开浏览器
    uv run python run.py --reload        # 开发模式（后端代码热重载）
"""

import os
import sys
import threading
import webbrowser


def main():
    args = sys.argv[1:]
    port = int(os.environ.get("PORT", "8765"))
    if "--port" in args:
        port = int(args[args.index("--port") + 1])
    open_browser = "--no-browser" not in args
    reload = "--reload" in args

    import uvicorn

    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    uvicorn.run("backend.main:app", host="127.0.0.1", port=port, reload=reload)


if __name__ == "__main__":
    main()
