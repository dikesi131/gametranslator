# 第三方组件许可 / Third-Party Notices

本仓库的自有代码按 **BUSL-1.1** 授权（见 `LICENSE`）。下列组件**不属于**该许可范围，
它们继续按各自的上游许可证发布，本项目的许可条款不对其施加任何额外限制。

The project's own code is licensed under BUSL-1.1 (see `LICENSE`). The components
below are **not** covered by that license and remain under their own upstream terms.

| 组件 / Component | 版本 | 许可 | 版权人 | 位置 |
| --- | --- | --- | --- | --- |
| Translator Cheat UI（增强分支的底座） | v1.14.1 | MIT | paramonos | `backend/cheat/bundled/`，声明见 `LICENSE-CheatUI.txt` 与 `UPSTREAM.md` |
| pgmdec（PGMMV 解密 C 扩展轮子） | 0.6.0 | MIT | blluv (2022), Gee Wang (2024) | `vendor/pgmdec-0.6.0-*.whl`，sha256 见 `vendor/README.md` |
| Vue | 2.7.16 | MIT | Yuxi (Evan) You | `backend/cheat/bundled/cheat/libs/`，全文见 `libs/LICENSES.txt` |
| Vuetify | 2.6.3 | MIT | John Jeremy Leider | 同上 |
| Axios | 0.26.1 | MIT | Digital Ocean, contributors | 同上 |
| Roboto 字体（woff2 子集） | @fontsource/roboto 5.3.0 | Apache-2.0 | Google / Christian Robertson | `backend/cheat/bundled/cheat/libs/fonts/` |
| Material Design Icons 字体（子集） | 6.9.96 | Apache-2.0（并见 OFL 说明） | P.J. Onori / Templarian | `backend/cheat/bundled/cheat/libs/mdi/`，子集由 `tools/vendor/build-mdi-subset.py` 生成 |

## 依赖树核查 / Dependency audit

- **Python（33 个包，`uv.lock`）**：全部为 MIT / BSD-3-Clause / Apache-2.0 / PSF，
  其中 `certifi` 为 MPL-2.0（文件级弱 copyleft，仅约束该包自身文件）。
  **没有 GPL / LGPL / AGPL 组件。**
- **前端 npm（101 个包，`frontend/package-lock.json`）**：97 MIT、2 BSD-3-Clause、
  1 BSD-2-Clause、1 ISC。无 copyleft 组件。
- 逆向/解包类外部工具（AssetStudioMod、Il2CppDumper、GodotPCKExplorer、GDRE Tools）
  **不随本仓库分发**，由用户自行从上游获取，因此其许可不进入本项目的产物。
- Unity 运行时汉化链上的组件同样**不随本仓库分发**：BepInEx、XUnity.AutoTranslator
  由用户自行安装，本仓库只实现调用与其转义/格式行为的对齐逻辑（自有实现，未复制上游代码）。
- Hendrix（`Hendrix_Localization.js`）是**付费闭源**插件，仓库内没有任何副本，
  只有读取用户本机路径的安装/管理代码。

## 再分发时须保留 / Attribution to retain

BUSL-1.1 正文要求每份副本显著展示许可。若你再分发本项目的全部或部分内容
（非商业用途下允许），请同时保留：

1. `LICENSE`（BUSL-1.1 全文与参数）；
2. `backend/cheat/bundled/LICENSE-CheatUI.txt` 与 `backend/cheat/bundled/UPSTREAM.md`；
3. `backend/cheat/bundled/cheat/libs/LICENSES.txt`；
4. `vendor/README.md` 中的 pgmdec 上游出处与 sha256 记录；
5. 本文件。

`scripts/build_release.py` 会把 `LICENSE`、`THIRD_PARTY_NOTICES.md` 与 `CHANGELOG.md`
一并放入发布包，请勿在自行打包时删掉它们。
