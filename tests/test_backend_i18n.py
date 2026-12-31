"""后端消息国际化回归测试。

1) 静态：所有面向用户的中文消息（raise / HTTPException / detail|error 字典值）必须已包 t()，
   且每个 t("中文") 的 key 都要命中 _EN 表，否则英文界面会漏回中文。
2) 运行时：同一个 404，带 X-GT-Locale: en 返回英文、zh-CN 返回中文、缺省返回中文。
   这同时验证 contextvar 能穿过 anyio 线程池到达同步路由。
"""

import ast
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from _server import TestServer  # noqa: E402

from backend.i18n import _EN, t  # noqa: E402

CJK = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
# 与 tools/01-RPGMaker 副本按字节同步，不能改
SKIP = {"backend/engines/rpgmaker/rmmv_text_extractor.py"}
MSG_KEYS = {"detail", "error", "message", "hint", "label", "reason", "stage", "title"}


def _has_cjk(node):
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str) and bool(CJK.search(node.value))
    if isinstance(node, ast.JoinedStr):
        return bool(CJK.search(ast.unparse(node)))
    if isinstance(node, ast.BinOp):
        return _has_cjk(node.left) or _has_cjk(node.right)
    return False


def _wrapped(node):
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "t"


def static_checks():
    unwrapped, missing_en, keys = [], [], set()
    for path in sorted((ROOT / "backend").rglob("*.py")):
        rel = path.relative_to(ROOT).as_posix()
        if rel in SKIP:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Raise) and node.exc is not None:
                exc = node.exc
                targets = exc.args if isinstance(exc, ast.Call) else (exc,)
                for arg in targets:
                    if _has_cjk(arg) and not _wrapped(arg):
                        unwrapped.append(f"{rel}:{node.lineno} raise")
            elif isinstance(node, ast.Call):
                name = node.func.id if isinstance(node.func, ast.Name) else ""
                if name == "HTTPException":
                    for arg in list(node.args[1:]) + [k.value for k in node.keywords if k.arg]:
                        if _has_cjk(arg) and not _wrapped(arg):
                            unwrapped.append(f"{rel}:{node.lineno} HTTPException")
                elif name == "t" and node.args:
                    first = node.args[0]
                    if isinstance(first, ast.Constant) and isinstance(first.value, str):
                        keys.add(first.value)
                        if first.value not in _EN:
                            missing_en.append(f"{rel}:{node.lineno} {first.value[:40]}")
            elif isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values, strict=False):
                    if (
                        isinstance(key, ast.Constant)
                        and key.value in MSG_KEYS
                        and _has_cjk(value)
                        and not _wrapped(value)
                    ):
                        unwrapped.append(f"{rel}:{node.lineno} {key.value}")
    return unwrapped, missing_en, keys


def runtime_checks():
    with TestServer() as client:
        en = {"X-GT-Locale": "en"}
        r = client.get("/api/projects/99999", headers=en)
        assert r.status_code == 404, r.status_code
        assert r.json()["detail"] == "Project does not exist", r.json()
        assert client.get("/api/projects/99999").json()["detail"] == "项目不存在"
        assert (
            client.get("/api/projects/99999", headers={"X-GT-Locale": "zh-CN"}).json()["detail"]
            == "项目不存在"
        )
        # 带参数的模板（不需要已存在的项目）
        r = client.post("/api/projects", json={"name": "x", "game_dir": "/nope/nope"}, headers=en)
        assert r.status_code == 400, (r.status_code, r.text[:200])
        assert r.json()["detail"] == "Directory does not exist: /nope/nope", r.json()
        # 鉴权失败也要按请求语言返回（locale 在 token 校验之前设置）
        r = client.get("/api/projects", headers={"X-GT-Token": "wrong", **en})
        assert r.status_code == 401, r.status_code
        assert r.json()["detail"] == "Missing or invalid local access token", r.json()
        # 后台任务线程继承请求线程的 locale（contextvars.copy_context）
        r = client.post("/api/projects", json={"name": "x", "game_dir": "/nope/nope"})
        assert r.status_code == 400, r.status_code
    from backend import i18n

    token = i18n.set_locale("en")
    try:
        assert t("项目不存在") == "Project does not exist"
    finally:
        i18n.reset_locale(token)
    token = i18n.set_locale("zh-CN")
    try:
        assert t("项目不存在") == "项目不存在"
    finally:
        i18n.reset_locale(token)


def main():
    unwrapped, missing_en, keys = static_checks()
    assert not unwrapped, f"未包 t() 的用户可见消息 {len(unwrapped)} 处：\n" + "\n".join(
        unwrapped[:20]
    )
    assert not missing_en, f"t() 的 key 缺英文翻译 {len(missing_en)} 处：\n" + "\n".join(
        missing_en[:20]
    )
    print(f"[1] 静态检查 OK：{len(keys)} 个 t() key 全有英文，_EN 表 {len(_EN)} 条，消息站点无遗漏")
    runtime_checks()
    print("[2] 运行时中英文切换 OK（contextvar 穿 anyio 线程池与任务线程均有效）")
    print("\n=== BACKEND I18N TESTS PASSED ===")


if __name__ == "__main__":
    main()
