# vendor — 固定版本的预编译依赖

## pgmdec 0.6.0

PGMMV（Pixel Game Maker MV）资源解密所需的 C 扩展。上游只以 GitHub Release
轮子的形式发布，没有 PyPI 包；国内网络直接 `uv sync` 时常在 GitHub 下载阶段超时，
因此把两个平台的轮子（共约 77 KB）纳入仓库，按平台 marker 引用。

- 上游：https://github.com/wqhanginge/PGMMV_Decrypter
- 版本：v0.6.0
- 许可：MIT（Copyright (c) 2022 blluv, 2024 Gee Wang）
- 适用：CPython 3.11，x86_64

| 文件 | 平台 | sha256 |
|---|---|---|
| `pgmdec-0.6.0-cp311-cp311-linux_x86_64.whl` | Linux x86_64 | `e01789bdd413953c6b286abd7cd51e4516c29794f16b18de89edba19e9e31b66` |
| `pgmdec-0.6.0-cp311-cp311-win_amd64.whl` | Windows x64 | `d1e395e57a1579629d2300f128861749783b5c5b574c41416c891291cd3f2432` |

升级步骤：从上游 Release 下载新轮子，更新上表与 `pyproject.toml` 中的文件名/marker，
执行 `uv lock`，并在两个平台各跑一次 `tests/test_pgmmv.py`。

其他架构（如 Linux aarch64）没有上游轮子，可从源码安装：

```sh
uv pip install git+https://github.com/wqhanginge/PGMMV_Decrypter.git
```
