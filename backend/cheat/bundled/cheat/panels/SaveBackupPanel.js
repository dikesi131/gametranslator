import { getFeatureRuntime } from "../js/runtime/FeatureRuntime.js";
import { L } from "../js/runtime/I18n.js";

function kindLabels() {
  return { manual: L("手动"), auto: L("自动"), safety: L("恢复前安全备份") };
}

export default {
  name: "SaveBackupPanel",
  inject: { cheatRuntime: { default: null } },

  template: `
<v-card flat class="ma-0 pa-0">
  <div class="cheat-panel__head">
    <div class="cheat-panel__title">{{ L("存档备份 / 自动备份") }}</div>
    <div class="cheat-inline">
      <v-btn small text @click="refresh">{{ L("刷新") }}</v-btn>
    </div>
  </div>
  <p class="caption cheat-muted">
    {{ L("备份当前游戏的存档文件；不修改游戏剧情数据。恢复备份后请返回标题或重新读档使恢复结果生效。") }}
    {{ L("手动备份不会被自动清理；自动/安全备份按「保留份数」自动清理。") }}
  </p>

  <v-alert v-if="!status.available" type="warning" dense :closable="false">
    {{ L("存档备份仅支持桌面版（NW.js）。当前环境无法访问本地存档目录。") }}
  </v-alert>

  <template v-else>
    <div class="sb-info caption">
      <div>{{ L("存档目录：") }}<code>{{ status.saveDir }}</code></div>
      <div>{{ L("备份目录：") }}<code>{{ status.backupRoot }}</code></div>
      <div>{{ L("当前存档文件：") }}{{ status.files.length }} {{ L("个") }}</div>
      <div v-if="status.lastError" class="sb-error">{{ L("最近错误：") }}{{ status.lastError }}</div>
    </div>

    <div class="cheat-section__title">{{ L("自动备份设置") }}</div>
    <div class="sb-settings">
      <v-checkbox v-model="settings.enabled" :label="L('启用自动备份')" dense hide-details/>
      <v-checkbox v-model="settings.afterSave" :label="L('游戏内存档后自动备份')" dense hide-details :disabled="!settings.enabled"/>
      <v-select
        v-model="settings.intervalMinutes"
        :items="intervalOptions"
        item-text="label"
        item-value="value"
        :label="L('定时自动备份')"
        dense
        outlined
        hide-details
        class="sb-interval"
        :disabled="!settings.enabled"
        @keydown.stop/>
      <v-text-field
        v-model.number="settings.keep"
        type="number"
        min="1"
        max="200"
        :label="L('自动备份保留份数')"
        dense
        outlined
        hide-details
        class="sb-keep"
        @keydown.stop/>
      <v-text-field
        v-model="settings.backupDir"
        :label="L('自定义备份目录（留空默认 save/_cheat_backups）')"
        dense
        outlined
        hide-details
        class="sb-dir"
        @keydown.stop/>
      <v-btn small color="primary" @click="saveSettings">{{ L("保存自动备份设置") }}</v-btn>
    </div>

    <div class="cheat-section__title">{{ L("手动备份") }}</div>
    <div class="sb-manual">
      <v-text-field v-model="note" :label="L('备份备注（可选）')" dense outlined hide-details class="sb-note" @keydown.stop/>
      <v-btn small color="primary" :loading="busy" @click="backupNow">{{ L("立即备份") }}</v-btn>
    </div>

    <div class="cheat-section__title">{{ L("备份列表（{n}）", { n: backups.length }) }}</div>
    <div v-if="!backups.length" class="caption cheat-muted">{{ L("还没有备份。") }}</div>
    <div v-for="row in backups" :key="row.name" class="sb-row">
      <div class="sb-row-main">
        <div>
          <strong>{{ row.name }}</strong>
          <span class="reco-chip">{{ kindLabel(row.kind) }}</span>
          <span v-if="row.note" class="caption cheat-muted"> · {{ row.note }}</span>
        </div>
        <div class="caption cheat-muted">
          {{ formatTime(row.createdAt) }} · {{ row.files.length }} {{ L("个文件") }} · {{ formatSize(row.totalSize) }}
        </div>
        <div class="caption">
          <span v-for="file in row.files" :key="file.name" class="sb-file">
            {{ file.name }}（{{ formatSize(file.size) }}）
            <v-btn x-small text color="primary" @click="restore(row, file.name)">{{ L("恢复此文件") }}</v-btn>
          </span>
        </div>
      </div>
      <div class="sb-row-actions">
        <v-btn small color="primary" text :loading="busy" @click="restore(row)">{{ L("恢复整个备份") }}</v-btn>
        <v-btn small color="error" text :loading="busy" @click="remove(row)">{{ L("删除") }}</v-btn>
      </div>
    </div>
  </template>

  <v-alert v-if="logText" :type="logError ? 'error' : 'info'" dense dismissible class="mt-2" @input="logText=''">{{ logText }}</v-alert>
</v-card>
  `,

  data() {
    return {
      status: {
        available: false,
        saveDir: "",
        backupRoot: "",
        files: [],
        settings: {
          enabled: false,
          afterSave: true,
          intervalMinutes: 0,
          keep: 10,
          backupDir: "",
        },
        lastError: "",
        lastBackup: null,
      },
      settings: {
        enabled: false,
        afterSave: true,
        intervalMinutes: 0,
        keep: 10,
        backupDir: "",
      },
      backups: [],
      note: "",
      logText: "",
      logError: false,
      busy: false,
      intervalOptions: [
        { label: L("关闭"), value: 0 },
        { label: L("每 5 分钟"), value: 5 },
        { label: L("每 10 分钟"), value: 10 },
        { label: L("每 15 分钟"), value: 15 },
        { label: L("每 30 分钟"), value: 30 },
      ],
    };
  },

  mounted() {
    this.refresh();
  },

  methods: {
    L,
    manager() {
      const runtime = this.cheatRuntime || getFeatureRuntime();
      return runtime && runtime.saveBackups ? runtime.saveBackups : null;
    },
    kindLabel(kind) {
      return kindLabels()[kind] || kind;
    },
    setLog(text, isError) {
      this.logText = String(text || "");
      this.logError = !!isError;
    },
    formatTime(iso) {
      if (!iso) return "—";
      try {
        return new Date(iso).toLocaleString();
      } catch (error) {
        return iso;
      }
    },
    formatSize(n) {
      const size = Number(n || 0);
      if (size >= 1048576) return (size / 1048576).toFixed(2) + " MB";
      if (size >= 1024) return (size / 1024).toFixed(1) + " KB";
      return size + " B";
    },
    refresh() {
      const mgr = this.manager();
      if (!mgr) {
        this.status = { ...this.status, available: false };
        return;
      }
      try {
        const st = mgr.getStatus();
        this.status = st;
        this.settings = { ...st.settings };
        this.backups = st.available ? mgr.listBackups() : [];
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    saveSettings() {
      const mgr = this.manager();
      if (!mgr) return;
      try {
        mgr.writeSettings({
          enabled: !!this.settings.enabled,
          afterSave: !!this.settings.afterSave,
          intervalMinutes: Number(this.settings.intervalMinutes || 0),
          keep: Math.max(1, Math.floor(Number(this.settings.keep || 10))),
          backupDir: String(this.settings.backupDir || "").trim(),
        });
        this.refresh();
        this.setLog(L("自动备份设置已保存。"), false);
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    backupNow() {
      const mgr = this.manager();
      if (!mgr) return;
      this.busy = true;
      try {
        const info = mgr.createBackup({ kind: "manual", note: this.note.trim() });
        this.note = "";
        this.setLog(L("已创建备份 {name}（{length} 个文件）。", { name: info.name, length: info.files.length }), false);
        this.refresh();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      } finally {
        this.busy = false;
      }
    },
    restore(row, file) {
      const mgr = this.manager();
      if (!mgr) return;
      const label = file ? L("{name} 中的 {file}", { name: row.name, file: file }) : L("备份 {name}", { name: row.name });
      if (
        !window.confirm(
          L("确认用{label}覆盖当前存档？\n恢复前会自动为当前存档创建一份安全备份。", { label: label }),
        )
      ) {
        return;
      }
      this.busy = true;
      try {
        const result = mgr.restoreBackup(row.name, file ? { file } : {});
        this.setLog(
          L("已恢复 {files}{safety}。请返回标题或重新读档。", {
            files: result.restored.join("、"),
            safety: result.safetyBackup
              ? L("；恢复前安全备份: {backup}", { backup: result.safetyBackup })
              : "",
          }),
          false,
        );
        this.refresh();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      } finally {
        this.busy = false;
      }
    },
    remove(row) {
      const mgr = this.manager();
      if (!mgr) return;
      if (!window.confirm(L("删除备份 {name}？此操作不可撤销。", { name: row.name }))) return;
      this.busy = true;
      try {
        mgr.deleteBackup(row.name);
        this.setLog(L("已删除备份 {name}。", { name: row.name }), false);
        this.refresh();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      } finally {
        this.busy = false;
      }
    },
  },
};
