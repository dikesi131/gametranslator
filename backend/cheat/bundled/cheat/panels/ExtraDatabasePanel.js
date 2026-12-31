import { getFeatureRuntime } from "../js/runtime/FeatureRuntime.js";

const TABLE_OPTIONS = [
  { label: "角色 Actors", value: "actor" },
  { label: "道具 Items", value: "item" },
  { label: "武器 Weapons", value: "weapon" },
  { label: "防具 Armors", value: "armor" },
  { label: "状态 States", value: "state" },
  { label: "公共事件 CommonEvents（基础字段）", value: "commonEvent" },
];

const SCHEMAS = {
  actor: [
    { key: "name", label: "姓名", type: "text" },
    { key: "nickname", label: "昵称", type: "text" },
    { key: "profile", label: "简介", type: "textarea" },
    { key: "classId", label: "职业 ID", type: "number" },
    { key: "initialLevel", label: "初始等级", type: "number" },
    { key: "maxLevel", label: "最大等级", type: "number" },
    { key: "characterName", label: "行走图", type: "text" },
    { key: "characterIndex", label: "行走图索引", type: "number" },
    { key: "faceName", label: "头像", type: "text" },
    { key: "faceIndex", label: "头像索引", type: "number" },
    { key: "equips", label: "初始装备（JSON 数组）", type: "json" },
    { key: "traits", label: "特性 Traits（JSON 数组）", type: "json" },
  ],
  item: [
    { key: "name", label: "名称", type: "text" },
    { key: "description", label: "说明", type: "textarea" },
    { key: "iconIndex", label: "图标索引", type: "number" },
    { key: "price", label: "价格", type: "number" },
    { key: "consumable", label: "消耗品", type: "bool" },
    { key: "scope", label: "使用范围 scope", type: "number" },
    { key: "occasion", label: "使用场合 occasion", type: "number" },
    { key: "animationId", label: "动画 ID", type: "number" },
    { key: "damage", label: "伤害定义 Damage（JSON 对象）", type: "json" },
    { key: "effects", label: "效果 Effects（JSON 数组）", type: "json" },
    { key: "traits", label: "特性 Traits（JSON 数组）", type: "json" },
  ],
  weapon: [
    { key: "name", label: "名称", type: "text" },
    { key: "description", label: "说明", type: "textarea" },
    { key: "iconIndex", label: "图标索引", type: "number" },
    { key: "price", label: "价格", type: "number" },
    { key: "animationId", label: "动画 ID", type: "number" },
    { key: "params", label: "能力加成 Params（8 项 JSON 数组）", type: "json" },
    { key: "damage", label: "伤害定义 Damage（JSON 对象）", type: "json" },
    { key: "effects", label: "效果 Effects（JSON 数组）", type: "json" },
    { key: "traits", label: "特性 Traits（JSON 数组）", type: "json" },
  ],
  armor: [
    { key: "name", label: "名称", type: "text" },
    { key: "description", label: "说明", type: "textarea" },
    { key: "iconIndex", label: "图标索引", type: "number" },
    { key: "price", label: "价格", type: "number" },
    { key: "atypeId", label: "防具类型 atypeId（MV）", type: "number" },
    { key: "etypeId", label: "装备类型 etypeId（MZ）", type: "number" },
    { key: "params", label: "能力加成 Params（8 项 JSON 数组）", type: "json" },
    { key: "effects", label: "效果 Effects（JSON 数组）", type: "json" },
    { key: "traits", label: "特性 Traits（JSON 数组）", type: "json" },
  ],
  state: [
    { key: "name", label: "名称", type: "text" },
    { key: "iconIndex", label: "图标索引", type: "number" },
    { key: "restriction", label: "限制类型 restriction", type: "number" },
    { key: "priority", label: "优先级 priority", type: "number" },
    { key: "removeAtBattleEnd", label: "战斗结束解除", type: "bool" },
    { key: "removeByDamage", label: "受伤解除", type: "bool" },
    { key: "removeByWalking", label: "行走解除", type: "bool" },
    { key: "removeByRestriction", label: "限制时解除", type: "bool" },
    { key: "minTurns", label: "最少回合", type: "number" },
    { key: "maxTurns", label: "最多回合", type: "number" },
    { key: "stepsToRemove", label: "解除步数", type: "number" },
    { key: "motion", label: "动作 motion", type: "number" },
    { key: "overlay", label: "叠加 overlay", type: "number" },
    { key: "message1", label: "消息 1", type: "text" },
    { key: "message2", label: "消息 2", type: "text" },
    { key: "message3", label: "消息 3", type: "text" },
    { key: "message4", label: "消息 4", type: "text" },
    { key: "effects", label: "效果 Effects（JSON 数组）", type: "json" },
    { key: "traits", label: "特性 Traits（JSON 数组）", type: "json" },
  ],
  commonEvent: [
    { key: "name", label: "名称", type: "text" },
    { key: "trigger", label: "触发方式 trigger（0 无 / 1 自动 / 2 并行）", type: "number" },
    { key: "switchId", label: "触发开关 ID", type: "number" },
  ],
};

function prettyJson(value) {
  return JSON.stringify(value === undefined ? null : value, null, 2);
}

export default {
  name: "ExtraDatabasePanel",
  inject: { cheatRuntime: { default: null } },

  template: `
<v-card flat class="ma-0 pa-0">
  <div class="cheat-panel__head">
    <div class="cheat-panel__title">数据库扩展编辑</div>
    <div class="cheat-inline">
      <v-btn small text @click="refresh">刷新</v-btn>
    </div>
  </div>
  <p class="caption cheat-muted">
    结构化编辑角色/道具/武器/防具/状态/公共事件基础字段；复杂字段使用 JSON 文本编辑并校验。
    只写入当前存档的运行时覆盖，不修改游戏原始 data 文件。Troops / System / 事件命令等完整字段请使用「原始 JSON」面板。
  </p>

  <div class="reco-toolbar">
    <v-select v-model="kind" :items="tableOptions" item-text="label" item-value="value" label="数据表" dense outlined hide-details class="reco-search" @change="onKindChange" @keydown.stop/>
    <v-text-field v-model="search" label="搜索名称 / ID" dense outlined hide-details clearable class="reco-search" @keydown.stop/>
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
        <span v-if="row.edited" class="reco-badge">已修改</span>
      </button>
      <div v-if="!filteredRows.length" class="caption cheat-muted">没有匹配的记录。</div>
    </aside>

    <main class="reco-detail">
      <div v-if="!selectedId" class="caption cheat-muted">从左侧选择一条记录。</div>
      <div v-else-if="!original" class="caption cheat-muted">无法读取记录。</div>
      <div v-else>
        <div class="cheat-section__title">{{ tableLabel }} #{{ selectedId }} · {{ original.name || "" }}</div>
        <v-alert v-if="kind === 'commonEvent'" type="info" dense :closable="false" class="mb-2">
          公共事件的命令列表（list）请使用「原始 JSON」面板编辑。
        </v-alert>
        <div class="extra-db-fields">
          <template v-for="field in visibleFields">
            <v-checkbox
              v-if="field.type === 'bool'"
              :key="field.key"
              v-model="draft[field.key]"
              :label="field.label"
              dense
              hide-details
              @keydown.stop/>
            <v-text-field
              v-else-if="field.type === 'text' || field.type === 'number'"
              :key="field.key"
              v-model="draft[field.key]"
              :type="field.type === 'number' ? 'number' : 'text'"
              :label="field.label"
              dense
              outlined
              hide-details
              class="mb-2"
              @keydown.stop/>
            <v-textarea
              v-else
              :key="field.key"
              v-model="draft[field.key]"
              :label="field.label"
              :rows="field.type === 'json' ? 4 : 2"
              dense
              outlined
              hide-details
              :class="field.type === 'json' ? 'extra-json-field mb-2' : 'mb-2'"
              @keydown.stop/>
          </template>
        </div>
        <div class="reco-actions">
          <v-btn small color="primary" :disabled="busy" @click="applyChanges">应用修改</v-btn>
          <v-btn small :disabled="busy" @click="reloadRecord">放弃草稿</v-btn>
          <v-btn small color="warning" text :disabled="busy || !isEdited" @click="resetRecord">
            重置为原始值
          </v-btn>
        </div>
        <p class="caption cheat-muted">
          修改立即作用于当前运行时；保存游戏后覆盖数据随存档保存，重新读档/新游戏按存档覆盖恢复。
        </p>
      </div>
    </main>
  </div>

  <v-alert v-if="logText" :type="logError ? 'error' : 'info'" dense dismissible class="mt-2" @input="logText=''">{{ logText }}</v-alert>
</v-card>
  `,

  data() {
    return {
      tableOptions: TABLE_OPTIONS,
      kind: "actor",
      rows: [],
      search: "",
      selectedId: 0,
      original: null,
      draft: {},
      isEdited: false,
      busy: false,
      logText: "",
      logError: false,
    };
  },

  computed: {
    tableLabel() {
      const row = TABLE_OPTIONS.find((t) => t.value === this.kind);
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
    schema() {
      return SCHEMAS[this.kind] || [];
    },
    visibleFields() {
      if (!this.original) return [];
      return this.schema.filter(
        (field) =>
          Object.prototype.hasOwnProperty.call(this.original, field.key) ||
          field.key === "name",
      );
    },
  },

  mounted() {
    this.refresh();
  },

  methods: {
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
        this.rows = rt.database.list(this.kind);
        if (
          this.selectedId &&
          this.rows.some((r) => r.id === this.selectedId)
        ) {
          this.loadRecord(this.selectedId);
        } else if (this.rows.length) {
          this.selectRecord(this.rows[0]);
        } else {
          this.selectedId = 0;
          this.original = null;
          this.draft = {};
        }
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    onKindChange() {
      this.selectedId = 0;
      this.original = null;
      this.draft = {};
      this.refresh();
    },
    selectRecord(row) {
      this.selectedId = Number(row.id);
      this.loadRecord(this.selectedId);
    },
    loadRecord(id) {
      const rt = this.runtime();
      if (!rt || !rt.database) return;
      try {
        const data = rt.database.read(this.kind, id);
        this.original = data;
        const draft = {};
        for (const field of this.schema) {
          if (Object.prototype.hasOwnProperty.call(data, field.key)) {
            draft[field.key] =
              field.type === "json" ? prettyJson(data[field.key]) : data[field.key];
          }
        }
        this.draft = draft;
        this.isEdited = rt.database.isEdited(this.kind, id);
        this.setLog("", false);
      } catch (error) {
        this.original = null;
        this.draft = {};
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    reloadRecord() {
      if (this.selectedId) this.loadRecord(this.selectedId);
    },
    buildPatch() {
      const patch = {};
      for (const field of this.visibleFields) {
        const before = this.original[field.key];
        let next = this.draft[field.key];
        if (field.type === "json") {
          try {
            next = JSON.parse(String(next || "null"));
          } catch (error) {
            throw new Error(`${field.label} JSON 解析失败: ${error.message}`);
          }
        } else if (field.type === "number") {
          if (String(next === undefined || next === null ? "" : next).trim() === "") {
            throw new Error(`${field.label} 不能为空`);
          }
          next = Number(next);
          if (!Number.isFinite(next)) throw new Error(`${field.label} 必须是数字`);
        } else if (field.type === "bool") {
          next = !!next;
        } else {
          next = String(next === undefined || next === null ? "" : next);
        }
        if (JSON.stringify(next) !== JSON.stringify(before)) {
          patch[field.key] = next;
        }
      }
      return patch;
    },
    applyChanges() {
      const rt = this.runtime();
      if (!rt || !rt.database || !this.selectedId) return;
      this.busy = true;
      try {
        const patch = this.buildPatch();
        if (!Object.keys(patch).length) {
          this.setLog("没有修改。", false);
          return;
        }
        rt.database.apply(this.kind, this.selectedId, patch);
        this.setLog(`已应用修改：${Object.keys(patch).join(", ")}`, false);
        this.refresh();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      } finally {
        this.busy = false;
      }
    },
    resetRecord() {
      const rt = this.runtime();
      if (!rt || !rt.database || !this.selectedId) return;
      if (!window.confirm("重置该记录到原始值？")) return;
      this.busy = true;
      try {
        rt.database.reset(this.kind, this.selectedId);
        this.setLog("已重置为原始值。", false);
        this.refresh();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      } finally {
        this.busy = false;
      }
    },
  },
};
