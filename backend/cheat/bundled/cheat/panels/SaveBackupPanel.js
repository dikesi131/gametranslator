import { getFeatureRuntime } from "../js/runtime/FeatureRuntime.js";

const KIND_LABELS = { manual: "手动", auto: "自动", safety: "恢复前安全备份" };

export default {
  name: "SaveBackupPanel",
  inject: { cheatRuntime: { default: null } },

  template: `
<v-card flat class="ma-0 pa-0">
  <div class="cheat-panel__head">
    <div class="cheat-panel__title">存档备份 / 自动备份</div>
    <div class="cheat-inline">
      <v-btn small text @click="refresh">刷新</v-btn>
    </div>
  </div>
  <p class="caption cheat-muted">
    备份当前游戏的存档文件；不修改游戏剧情数据。恢复备份后请返回标题或重新读档使恢复结果生效。
    手动备份不会被自动清理；自动/安全备份按「保留份数」自动清理。
  </p>

  <v-alert v-if="!status.available" type="warning" dense :closable="false">
    存档备份仅支持桌面版（NW.js）。当前环境无法访问本地存档目录。
  </v-alert>

  <template v-else>
    <div class="sb-info caption">
      <div>存档目录：<code>{{ status.saveDir }}</code></div>
      <div>备份目录：<code>{{ status.backupRoot }}</code></div>
      <div>当前存档文件：{{ status.files.length }} 个</div>
      <div v-if="status.lastError" class="sb-error">最近错误：{{ status.lastError }}</div>
    </div>

    <div class="cheat-section__title">自动备份设置</div>
    <div class="sb-settings">
      <v-checkbox v-model="settings.enabled" label="启用自动备份" dense hide-details/>
      <v-checkbox v-model="settings.afterSave" label="游戏内存档后自动备份" dense hide-details :disabled="!settings.enabled"/>
      <v-select
        v-model="settings.intervalMinutes"
        :items="intervalOptions"
        item-text="label"
        item-value="value"
        label="定时自动备份"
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
        label="自动备份保留份数"
        dense
        outlined
        hide-details
        class="sb-keep"
        @keydown.stop/>
      <v-text-field
        v-model="settings.backupDir"
        label="自定义备份目录（留空默认 save/_cheat_backups）"
        dense
        outlined
        hide-details
        class="sb-dir"
        @keydown.stop/>
      <v-btn small color="primary" @click="saveSettings">保存自动备份设置</v-btn>
    </div>

    <div class="cheat-section__title">手动备份</div>
    <div class="sb-manual">
      <v-text-field v-model="note" label="备份备注（可选）" dense outlined hide-details class="sb-note" @keydown.stop/>
      <v-btn small color="primary" :loading="busy" @click="backupNow">立即备份</v-btn>
    </div>

    <div class="cheat-section__title">备份列表（{{ backups.length }}）</div>
    <div v-if="!backups.length" class="caption cheat-muted">还没有备份。</div>
    <div v-for="row in backups" :key="row.name" class="sb-row">
      <div class="sb-row-main">
        <div>
          <strong>{{ row.name }}</strong>
          <span class="reco-chip">{{ kindLabel(row.kind) }}</span>
          <span v-if="row.note" class="caption cheat-muted"> · {{ row.note }}</span>
        </div>
        <div class="caption cheat-muted">
          {{ formatTime(row.createdAt) }} · {{ row.files.length }} 个文件 · {{ formatSize(row.totalSize) }}
        </div>
        <div class="caption">
          <span v-for="file in row.files" :key="file.name" class="sb-file">
            {{ file.name }}（{{ formatSize(file.size) }}）
            <v-btn x-small text color="primary" @click="restore(row, file.name)">恢复此文件</v-btn>
          </span>
        </div>
      </div>
      <div class="sb-row-actions">
        <v-btn small color="primary" text :loading="busy" @click="restore(row)">恢复整个备份</v-btn>
        <v-btn small color="error" text :loading="busy" @click="remove(row)">删除</v-btn>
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
        { label: "关闭", value: 0 },
        { label: "每 5 分钟", value: 5 },
        { label: "每 10 分钟", value: 10 },
        { label: "每 15 分钟", value: 15 },
        { label: "每 30 分钟", value: 30 },
      ],
    };
  },

  mounted() {
    this.refresh();
  },

  methods: {
    manager() {
      const runtime = this.cheatRuntime || getFeatureRuntime();
      return runtime && runtime.saveBackups ? runtime.saveBackups : null;
    },
    kindLabel(kind) {
      return KIND_LABELS[kind] || kind;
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
        this.setLog("自动备份设置已保存。", false);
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
        this.setLog(`已创建备份 ${info.name}（${info.files.length} 个文件）。`, false);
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
      const label = file ? `${row.name} 中的 ${file}` : `备份 ${row.name}`;
      if (
        !window.confirm(
          `确认用${label}覆盖当前存档？\n恢复前会自动为当前存档创建一份安全备份。`,
        )
      ) {
        return;
      }
      this.busy = true;
      try {
        const result = mgr.restoreBackup(row.name, file ? { file } : {});
        this.setLog(
          `已恢复 ${result.restored.join("、")}${result.safetyBackup ? `；恢复前安全备份: ${result.safetyBackup}` : ""}。请返回标题或重新读档。`,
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
      if (!window.confirm(`删除备份 ${row.name}？此操作不可撤销。`)) return;
      this.busy = true;
      try {
        mgr.deleteBackup(row.name);
        this.setLog(`已删除备份 ${row.name}。`, false);
        this.refresh();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      } finally {
        this.busy = false;
      }
    },
  },
};
