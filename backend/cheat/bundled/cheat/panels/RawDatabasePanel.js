import { getFeatureRuntime } from "../js/runtime/FeatureRuntime.js";
import { L } from "../js/runtime/I18n.js";

function getRawTables() {
  return [
    { value: "actor", label: L("角色 Actors") },
    { value: "class", label: L("职业 Classes") },
    { value: "skill", label: L("技能 Skills") },
    { value: "item", label: L("道具 Items") },
    { value: "weapon", label: L("武器 Weapons") },
    { value: "armor", label: L("防具 Armors") },
    { value: "enemy", label: L("敌人 Enemies") },
    { value: "troop", label: L("敌群 Troops") },
    { value: "state", label: L("状态 States") },
    { value: "animation", label: L("动画 Animations") },
    { value: "tileset", label: L("图块 Tilesets") },
    { value: "commonEvent", label: L("公共事件 CommonEvents") },
    { value: "system", label: L("系统 System（单对象）") },
  ];
}

export default {
  name: "RawDatabasePanel",
  inject: { cheatRuntime: { default: null } },

  template: `
<v-card flat class="ma-0 pa-0">
  <div class="cheat-panel__head">
    <div class="cheat-panel__title">{{ L("原始 JSON 编辑器") }}</div>
    <div class="cheat-inline">
      <v-btn small text @click="refresh">{{ L("刷新") }}</v-btn>
    </div>
  </div>
  <p class="caption cheat-muted">
    {{ L("对数据库单条记录执行完整原始 JSON 编辑（包含插件自定义字段），不做字段级业务校验，应用前请确认变更摘要。") }}
    {{ L("只修改运行时覆盖并随存档保存，不直接修改游戏 data/*.json 文件；可随时重置为原始值。") }}
  </p>

  <div class="reco-toolbar">
    <v-select v-model="kind" :items="tableOptions" item-text="label" item-value="value" :label="L('数据表')" dense outlined hide-details class="reco-search" @change="onKindChange" @keydown.stop/>
    <v-text-field v-model="search" :label="L('搜索名称 / ID')" dense outlined hide-details clearable class="reco-search" @keydown.stop/>
  </div>

  <div class="reco-layout">
    <aside class="reco-list">
      <div class="cheat-section__title">{{ tableLabel }}（{{ filteredRows.length }}）</div>
      <button
        v-for="row in filteredRows"
        :key="row.id"
        type="button"
        class="reco-event-item"
        :class="{ 'is-selected': row.id === selectedId }"
        @click="selectRecord(row)">
        <span class="reco-event-name">#{{ row.id }} {{ row.name }}</span>
        <span v-if="row.edited" class="reco-badge">{{ L("已修改") }}</span>
      </button>
      <div v-if="!filteredRows.length" class="caption cheat-muted">{{ L("没有可编辑记录。") }}</div>
    </aside>

    <main class="reco-detail">
      <div v-if="!selectedId && selectedId !== 0" class="caption cheat-muted">{{ L("从左侧选择一条记录。") }}</div>
      <div v-else>
        <div class="cheat-section__title">
          {{ tableLabel }} #{{ selectedId }} · {{ recordName }}
          <span v-if="edited" class="reco-chip">{{ L("原始覆盖已修改") }}</span>
        </div>
        <textarea
          v-model="jsonText"
          class="raw-json-editor"
          spellcheck="false"
          wrap="off"
          @keydown.stop></textarea>
        <div class="reco-actions">
          <v-btn small color="primary" :loading="busy" @click="applyChanges">{{ L("应用原始 JSON") }}</v-btn>
          <v-btn small :loading="busy" @click="reloadRecord">{{ L("放弃草稿") }}</v-btn>
          <v-btn small color="warning" text :loading="busy" :disabled="!edited" @click="resetRecord">
            {{ L("重置为原始值") }}
          </v-btn>
          <v-btn small text @click="formatJson">{{ L("格式化") }}</v-btn>
          <v-btn small text @click="copyJson">{{ L("复制") }}</v-btn>
          <v-btn small text @click="exportJson">{{ L("导出文件") }}</v-btn>
          <v-btn small text @click="pickFile">{{ L("导入文件") }}</v-btn>
          <input ref="fileInput" type="file" accept=".json,application/json" style="display:none" @change="importFile"/>
        </div>
        <p class="caption cheat-muted">
          {{ L("快捷提示：应用前会比较 JSON 并可查看变更字段；重置只恢复本记录在此会话/存档中通过原始编辑器产生的覆盖。") }}
        </p>
      </div>
    </main>
  </div>

  <v-alert v-if="logText" :type="logError ? 'error' : 'info'" dense dismissible class="mt-2" @input="logText=''">{{ logText }}</v-alert>
</v-card>
  `,

  data() {
    return {
      tableOptions: getRawTables(),
      kind: "item",
      rows: [],
      search: "",
      selectedId: null,
      jsonText: "",
      originalText: "",
      recordName: "",
      edited: false,
      busy: false,
      logText: "",
      logError: false,
    };
  },

  computed: {
    tableLabel() {
      const row = getRawTables().find((t) => t.value === this.kind);
      return row ? row.label : this.kind;
    },
    filteredRows() {
      const q = String(this.search || "").trim().toLowerCase();
      if (!q) return this.rows;
      return this.rows.filter(
        (r) =>
          String(r.id).includes(q) || String(r.name || "").toLowerCase().includes(q),
      );
    },
  },

  mounted() {
    this.refresh();
  },

  methods: {
    L,
    runtime() {
      return this.cheatRuntime || getFeatureRuntime();
    },
    setLog(text, isError) {
      this.logText = String(text || "");
      this.logError = !!isError;
    },
    refresh() {
      const rt = this.runtime();
      if (!rt || !rt.database) return;
      try {
        if (this.kind === "system") {
          this.rows = [{ id: 0, name: "System", edited: rt.database.isRawEdited("system", 0) }];
        } else {
          this.rows = rt.database.list(this.kind);
        }
        const exists = this.rows.some((r) => r.id === this.selectedId);
        if (exists) this.loadRecord();
        else if (this.rows.length) this.selectRecord(this.rows[0]);
        else {
          this.selectedId = null;
          this.jsonText = "";
          this.originalText = "";
          this.recordName = "";
          this.edited = false;
        }
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    onKindChange() {
      this.selectedId = null;
      this.jsonText = "";
      this.originalText = "";
      this.refresh();
    },
    selectRecord(row) {
      this.selectedId = Number(row.id);
      this.loadRecord();
    },
    loadRecord() {
      const rt = this.runtime();
      if (!rt || !rt.database || this.selectedId === null) return;
      try {
        const data = rt.database.readRaw(this.kind, this.selectedId);
        this.jsonText = JSON.stringify(data, null, 2);
        this.originalText = this.jsonText;
        this.edited = rt.database.isRawEdited(this.kind, this.selectedId);
        this.recordName =
          this.kind === "system"
            ? data.gameTitle || "System"
            : data.name || `#${this.selectedId}`;
        this.setLog("", false);
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    reloadRecord() {
      if (this.selectedId !== null) this.loadRecord();
    },
    formatJson() {
      try {
        this.jsonText = JSON.stringify(JSON.parse(this.jsonText), null, 2);
        this.setLog(L("已格式化。"), false);
      } catch (error) {
        this.setLog(L("JSON 解析失败: {message}", { message: error.message }), true);
      }
    },
    changeSummary(next) {
      let original = {};
      try {
        original = JSON.parse(this.originalText || "{}");
      } catch (error) {
        original = {};
      }
      const keys = new Set([...Object.keys(original || {}), ...Object.keys(next || {})]);
      const changed = [];
      for (const key of keys) {
        if (JSON.stringify(original[key]) !== JSON.stringify(next[key])) changed.push(key);
      }
      return changed;
    },
    applyChanges() {
      const rt = this.runtime();
      if (!rt || !rt.database || this.selectedId === null) return;
      let parsed;
      try {
        parsed = JSON.parse(this.jsonText);
      } catch (error) {
        this.setLog(L("JSON 解析失败: {message}", { message: error.message }), true);
        return;
      }
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        this.setLog(L("记录必须是 JSON 对象（不能是数组或 null）。"), true);
        return;
      }
      const changed = this.changeSummary(parsed);
      if (!changed.length) {
        this.setLog(L("没有修改。"), false);
        return;
      }
      if (
        !window.confirm(
          L("原始 JSON 编辑不做字段级校验，可能破坏游戏逻辑。\n变更字段：{fields}\n确定应用？", { fields: changed.join(", ") }),
        )
      ) {
        return;
      }
      this.busy = true;
      try {
        rt.database.applyRaw(this.kind, this.selectedId, parsed);
        this.setLog(L("已应用原始 JSON 覆盖（{count} 个字段: {fields}）。", { count: changed.length, fields: changed.slice(0, 8).join(", ") }), false);
        this.refresh();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      } finally {
        this.busy = false;
      }
    },
    resetRecord() {
      const rt = this.runtime();
      if (!rt || !rt.database || this.selectedId === null) return;
      if (!window.confirm(L("重置该记录的原始 JSON 覆盖为原始值？"))) return;
      this.busy = true;
      try {
        rt.database.resetRaw(this.kind, this.selectedId);
        this.setLog(L("已重置原始 JSON 覆盖。"), false);
        this.refresh();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      } finally {
        this.busy = false;
      }
    },
    copyJson() {
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(this.jsonText);
          this.setLog(L("已复制到剪贴板。"), false);
        } else {
          this.setLog(L("当前环境不支持剪贴板 API。"), true);
        }
      } catch (error) {
        this.setLog(L("复制失败: {message}", { message: error.message }), true);
      }
    },
    exportJson() {
      try {
        const blob = new Blob([this.jsonText], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${this.kind}_${this.selectedId}.json`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } catch (error) {
        this.setLog(L("导出失败: {message}", { message: error.message }), true);
      }
    },
    pickFile() {
      if (this.$refs.fileInput) this.$refs.fileInput.click();
    },
    importFile(event) {
      const file = event.target && event.target.files && event.target.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        try {
          this.jsonText = JSON.stringify(JSON.parse(String(reader.result || "")), null, 2);
          this.setLog(L("已导入 JSON 文件到编辑框（尚未应用）。"), false);
        } catch (error) {
          this.setLog(L("导入文件 JSON 解析失败: {message}", { message: error.message }), true);
        }
      };
      reader.readAsText(file, "utf-8");
      event.target.value = "";
    },
  },
};
