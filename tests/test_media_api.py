"""资源提取工作台 API 测试：后台任务启动/轮询/停止接口/报告与产物验证。

自动拉起隔离后端实例，无需预先启动服务、不触碰正式数据。
用法：uv run python tests/test_media_api.py
"""

import json
import tempfile
import time
from pathlib import Path

from _server import TestServer

PNG = b"\x89PNG\r\n\x1a\n" + b"fakepngdata!" * 8
OGG = b"OggS" + b"fakeoggdata!" * 8
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"fakemp4data!" * 8


def mv_encrypt(data: bytes, key: bytes) -> bytes:
    head = b"RPGMV" + b"\x00" * 11
    body = bytearray(data)
    for i in range(min(16, len(body))):
        body[i] ^= key[i]
    return head + bytes(body)


def make_game(tmp: Path) -> Path:
    """合成一个带加密资源的 RMMV 游戏目录（www 结构）"""
    game = tmp / "game"
    www = game / "www"
    key = bytes(range(16))
    (www / "data").mkdir(parents=True)
    (www / "data" / "System.json").write_text(
        json.dumps({"encryptionKey": key.hex(), "gameTitle": "T"}), encoding="utf-8"
    )
    (www / "img" / "pictures").mkdir(parents=True)
    (www / "audio" / "bgm").mkdir(parents=True)
    (www / "movies").mkdir(parents=True)
    (www / "img" / "pictures" / "enc.rpgmvp").write_bytes(mv_encrypt(PNG, key))
    (www / "audio" / "bgm" / "song.rpgmvo").write_bytes(mv_encrypt(OGG, key))
    (www / "movies" / "intro.rpgmvm").write_bytes(mv_encrypt(MP4, key))
    return game


def wait_media(client, pid, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/projects/{pid}/media/status").json()
        if not job.get("running"):
            return job
        time.sleep(0.3)
    raise SystemExit("资源提取任务超时")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="gt-media-api-"))
    try:
        game = make_game(tmp)
        with TestServer() as client:
            p = client.post(
                "/api/projects", json={"name": "mediaTest", "game_dir": str(game)}
            ).json()
            pid = p["id"]
            assert p["engine"] == "rpgmaker-mv", p

            # [1] 空闲状态 / 无任务时 stop
            s = client.get(f"/api/projects/{pid}/media/status").json()
            assert s["running"] is False and s["report"] is None and s["error"] is None, s
            assert client.post(f"/api/projects/{pid}/media/stop").json()["ok"] is False
            print("[1] 空闲状态 / 无任务 stop OK")

            # [2] 全类别提取：后台任务 + 轮询 + 解密产物验证
            job = client.post(
                f"/api/projects/{pid}/media/extract",
                json={
                    "kinds": ["cg", "audio", "video"],
                    "out_dir": str(tmp / "out"),
                },
            ).json()
            assert job["running"] is True and job["kinds"] == ["cg", "audio", "video"], job
            done = wait_media(client, pid)
            assert done["error"] is None, done["error"]
            rep = done["report"]
            assert rep["engine"] == "rpgmaker-mv" and not rep.get("cancelled"), rep
            assert rep["cg"]["files"] == 1 and rep["cg"]["decrypted"] == 1, rep["cg"]
            assert rep["audio"]["files"] == 1 and rep["video"]["files"] == 1, rep
            assert not rep["errors"], rep["errors"]
            assert (tmp / "out" / "cg" / "pictures" / "enc.png").read_bytes() == PNG
            assert (tmp / "out" / "audio" / "bgm" / "song.ogg").read_bytes() == OGG
            assert (tmp / "out" / "video" / "intro.mp4").read_bytes() == MP4
            print("[2] 全类别提取（任务轮询 + 解密产物逐项验证）OK")

            # [3] 单类别 + 默认输出目录（<游戏目录同级>/media）
            client.post(f"/api/projects/{pid}/media/extract", json={"kinds": ["cg"]})
            done = wait_media(client, pid)
            rep = done["report"]
            assert done["error"] is None, done["error"]
            assert {k for k in ("cg", "audio", "video") if k in rep} == {"cg"}, rep
            assert rep["out_dir"] == str(game.parent / "media"), rep["out_dir"]
            assert (game.parent / "media" / "cg" / "pictures" / "enc.png").is_file()
            print(f"[3] 单类别 + 默认输出目录 OK → {rep['out_dir']}")

            # [4] 非法 kinds → 400；不存在项目 → 404
            r = client.post(f"/api/projects/{pid}/media/extract", json={"kinds": ["xxx"]})
            assert r.status_code == 400, r.status_code
            r = client.post("/api/projects/99999/media/extract", json={"kinds": ["cg"]})
            assert r.status_code == 404, r.status_code
            print("[4] 非法 kinds=400 / 项目不存在=404 OK")

        print("\n=== MEDIA API TESTS PASSED ===")
    finally:
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
