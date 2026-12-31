"""测试公共设施：

- TestServer：在临时目录拉起完全隔离的后端实例（独立端口 + 独立 SQLite + 独立 config.json），
  不触碰正式数据（data/translator.db、config.json、翻译记忆、设置）。
- start_mock_llm：模拟 OpenAI 兼容接口（译文加前缀），带调用计数与术语表注入检测。
- ensure_fixtures：调用 gen_fixtures.py 生成合成 MV 游戏数据。
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx

# 测试只连 127.0.0.1。环境里若导出过 ALL_PROXY=http_proxy 等（本机挂 SOCKS 代理调试很常见），
# httpx 在构造 Client 时就会因为缺少 socksio 直接抛错，或把回环请求丢给代理，故此处强制隔离。
for _var in ("ALL_PROXY", "all_proxy", "HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy"):
    os.environ.pop(_var, None)

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = Path(
    os.environ.get("GT_TEST_ROOT") or Path(tempfile.gettempdir()) / "gt-test-fixtures"
)
FIXTURE_GAME = FIXTURE_ROOT / "game"
FIXTURE_PGMMV = FIXTURE_ROOT / "pgmmv_game"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ensure_fixtures():
    subprocess.run(
        [sys.executable, str(Path(__file__).resolve().parent / "gen_fixtures.py")],
        check=True,
        capture_output=True,
        text=True,
    )
    assert (FIXTURE_GAME / "data" / "System.json").is_file()


class TestServer:
    """with TestServer() as client: ...  退出时自动关停并丢弃临时数据"""

    def __enter__(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gt-test-"))
        self.port = free_port()
        self.token = "test-token"
        env = {
            **os.environ,
            "GT_DB_PATH": str(self.tmp / "test.db"),
            "GT_CONFIG_PATH": str(self.tmp / "config.json"),
            "GT_DATA_DIR": str(self.tmp),
            "GT_API_TOKEN": self.token,
            "GT_SECRET_BACKEND": "file",
        }
        self.log = open(self.tmp / "server.log", "wb")
        self.proc = subprocess.Popen(
            [sys.executable, str(ROOT / "run.py"), "--no-browser", "--port", str(self.port)],
            cwd=str(ROOT),
            env=env,
            stdout=self.log,
            stderr=subprocess.STDOUT,
        )
        client = httpx.Client(
            base_url=f"http://127.0.0.1:{self.port}",
            timeout=60,
            headers={"X-GT-Token": self.token},
        )
        for _ in range(60):
            if self.proc.poll() is not None:
                self._dump_log()
                raise SystemExit(f"测试后端启动失败（exit={self.proc.returncode}）")
            try:
                if client.get("/api/health").json().get("ok"):
                    return client
            except Exception:
                time.sleep(0.5)
        self._dump_log()
        raise SystemExit("测试后端启动超时")

    def _dump_log(self):
        try:
            self.log.flush()
            tail = (self.tmp / "server.log").read_text(encoding="utf-8", errors="replace")
            print("---- server.log ----\n" + tail[-3000:], file=sys.stderr)
        except OSError:
            pass

    def __exit__(self, *exc):
        if getattr(self, "proc", None) and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if getattr(self, "log", None):
            self.log.close()
        shutil.rmtree(self.tmp, ignore_errors=True)
        return False


class _MockHandler(BaseHTTPRequestHandler):
    calls = 0
    glossary_seen = False
    prefix = "【机翻】"

    def do_POST(self):
        type(self).calls += 1
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n))
        user = body["messages"][-1]["content"]
        if "术语表" in user:
            type(self).glossary_seen = True
        arr = json.loads(user[user.find("[") :])
        out = [type(self).prefix + t for t in arr]
        resp = {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(out, ensure_ascii=False),
                    }
                }
            ]
        }
        data = json.dumps(resp, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args: Any) -> None:
        pass


def start_mock_llm():
    """启动模拟 LLM，返回 (handler类[读计数用], base_url)"""
    port = free_port()
    srv = ThreadingHTTPServer(("127.0.0.1", port), _MockHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return _MockHandler, f"http://127.0.0.1:{port}/v1"


def wait_job(client, pid, timeout=90):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/projects/{pid}/translate/status").json()
        if not job.get("running"):
            return job
        time.sleep(0.4)
    raise SystemExit("翻译任务超时")
