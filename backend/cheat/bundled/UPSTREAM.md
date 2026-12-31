# Translator Cheat UI 增强版 — 上游说明与本地改动

本目录下的 `cheat/` 是基于开源项目 **RPG-Maker-MV-MZ-Cheat-UI-Plugin** 的受控增强分支，
用于 translator 的单一作弊面板安装；不修改游戏原始数据文件，只运行时注入覆盖。

## 上游信息

- 仓库：https://github.com/Eduwilll/RPG-Maker-MV-MZ-Cheat-UI-Plugin
- 基础版本：**v1.14.1**（2026-12-17 发布）
- 来源包：`rpg-mv-cheat-1.14.1-core.tar.gz` / `rpg-mz-cheat-1.14.1-core.tar.gz`（离线 core 版）
- 许可：MIT，见 `LICENSE-CheatUI.txt`（原始版权 paramonos，现维护者 Eduwilll）
- 打包方式：上游 MV/MZ 的 `cheat/` 目录内容一致，本仓库只维护一份共享 `cheat/` 树；
  安装时由 backend 组装成 MV/MZ 包目录。版本模板见 `version-mv.json.tmpl`、`version-mz.json.tmpl`，
  其中 `flavor=translator`、`enhancement_version=1.0.0`、`upstream_version=1.14.1`。

## 本地增强（相对上游 v1.14.1）

新增文件：

- `cheat/js/runtime/RecollectionHelper.js`：事件扫描、页面条件/命令摘要、关键词识别、已解锁/未满足条件统计
- `cheat/js/runtime/EventActivation.js`：单个事件播放、单个/当前地图批量满足出现条件（共享去重快照）、快照恢复、传送、公共事件执行
- `cheat/js/runtime/SaveBackupManager.js`：手动/自动存档快照、恢复、安全备份与自动清理
- `cheat/panels/RecollectionPanel.js`：回想 / 事件助手（单事件播放、当前地图一键满足疑似回想条件、已解锁/未解锁筛选；无批量播放）
- `cheat/panels/SaveBackupPanel.js`：存档备份 / 自动备份面板
- `cheat/panels/ValueLocksPanel.js`：角色/敌人数值锁定管理面板
- `cheat/panels/ExtraDatabasePanel.js`：角色/道具/武器/防具/状态/公共事件结构化编辑
- `cheat/panels/RawDatabasePanel.js`：原始 JSON 编辑器（单记录/System，含导入导出）

修改文件：

- `cheat/js/runtime/ValueLocks.js`：新增角色/敌人 HP/MP/TP、等级/EXP、8 项能力值锁定；
  锁定存储升级到 v2 并兼容 v1
- `cheat/js/runtime/DatabaseOverrides.js`：新增结构化表与原始 JSON override（保存格式 v2，兼容 v1）
- `cheat/js/runtime/FeatureRuntime.js`：初始化存档备份运行时
- `cheat/js/ui/NavigationModule.js`、`js/ui/FeatureCatalog.js`、`CheatModal.js`：注册新增面板
  （新增导航图标复用 MDI 现有子集中的 `mdi-book-open-variant`、`mdi-content-save`、`mdi-lock`、
  `mdi-database`、`mdi-code-tags`，避免依赖子集中不存在的字形）
- `cheat/panels/RecollectionPanel.js`：操作按钮使用 `v-icon`（`mdi-play`、`mdi-check`、
  `mdi-map-marker`、`mdi-magnify-scan`、`mdi-undo`），与上游按钮风格一致；回想筛选合并原
  「只看疑似回想」为单个下拉（全部事件/全部疑似回想/已解锁/未解锁），并增加当前地图一键满足条件与状态徽章
- `cheat/js/i18n/locales/zh-CN.js`：新增导航中文文案
- `cheat/css/main.css`：新增面板样式

## 升级上游时

1. 用新版本上游 core 包的 `mv/www/cheat` 覆盖 `cheat/` 基础文件；
2. 重新应用上述新增/修改文件（可从 git 历史取出增强文件）；
3. 更新 `version-*.json.tmpl` 的 `version`、`upstream_version`，必要时递增 `enhancement_version`；
4. 运行 `uv run python tests/test_cheat_enhancements.py`、`tests/test_cheat.py` 与前端构建。
