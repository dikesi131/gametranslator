import { getFeatureRuntime, getGameWindow } from "../js/runtime/FeatureRuntime.js";
import { KEY_VALUE_STORAGE } from "../js/storage/KeyValueStorage.js";
import {
  DEFAULT_RECOLLECTION_KEYWORDS,
  buildEventIndex,
  formatKeywords,
  parseKeywords,
} from "../js/runtime/RecollectionHelper.js";
import {
  getCurrentMapId,
  playCommonEvent,
  playEvent,
  restoreEventSnapshot,
  satisfyEventConditions,
  satisfyMapRecollectionConditions,
  teleportBesideEvent,
  teleportToMap,
} from "../js/runtime/EventActivation.js";

const KEYWORDS_STORAGE = "translator.recollection.keywords";
const LIKELY_STORAGE = "translator.recollection.onlyLikely";
const FILTER_STORAGE = "translator.recollection.filter";
const FILTER_VALUES = ["all", "likely", "unlocked", "locked"];

export default {
  name: "RecollectionPanel",
  inject: { cheatRuntime: { default: null } },

  template: `
<v-card flat class="ma-0 pa-0">
  <div class="cheat-panel__head">
    <div class="cheat-panel__title">回想 / 事件助手</div>
    <div class="cheat-inline">
      <v-btn small color="primary" :disabled="busy || scanning || !events.length" @click="doSatisfyMapLikely">
        <v-icon left small>mdi-check</v-icon>一键满足当前地图疑似回想条件
      </v-btn>
      <v-btn small text @click="loadCurrentMap">刷新当前地图</v-btn>
      <v-btn small text :loading="scanning" @click="scanAllMaps">
        {{ scanning ? "停止扫描" : "扫描全部地图事件" }}
      </v-btn>
    </div>
  </div>
  <p class="caption cheat-muted">
    识别当前地图的全部事件（包含未满足条件的隐藏事件），可按疑似回想及已解锁/未解锁状态筛选；
    由你逐个选择播放，或一键满足当前地图全部疑似回想事件的出现条件；不会批量播放或自动排队。
    关键词只用于标记疑似回想事件，不匹配也会完整列出全部事件。
  </p>

  <div class="reco-toolbar">
    <v-text-field v-model="search" label="搜索事件名 / ID" dense outlined hide-details clearable class="reco-search" @keydown.stop/>
    <v-text-field v-model="keywordsText" label="回想识别关键词（逗号分隔）" dense outlined hide-details class="reco-keywords" @change="saveKeywords" @keydown.stop/>
    <v-select v-model="filterMode" :items="filterOptions" item-text="label" item-value="value" label="回想筛选" dense outlined hide-details class="reco-filter" @change="saveFilter" @keydown.stop/>
    <v-checkbox v-model="allowItems" label="满足条件时给予所需道具" dense hide-details class="reco-likely"/>
    <v-checkbox v-model="allowActors" label="满足条件时加入所需角色" dense hide-details class="reco-likely"/>
  </div>

  <v-alert v-if="logText" :type="logError ? 'error' : 'info'" dense dismissible class="mb-2" @input="logText=''">{{ logText }}</v-alert>

  <div class="reco-layout">
    <aside class="reco-list">
      <div class="cheat-section__title">
        {{ mapLabel }}（{{ filteredEvents.length }} / {{ events.length }}）
        <span v-if="likelyCounts.total" class="caption cheat-muted">
          · 已解锁 {{ likelyCounts.unlocked }} / 未解锁 {{ likelyCounts.locked }}
        </span>
      </div>
      <div v-if="!events.length" class="caption cheat-muted">未读取到地图事件，请先进入游戏并读取存档。</div>
      <div v-else-if="!filteredEvents.length" class="caption cheat-muted">没有符合当前筛选条件的事件。</div>
      <button
        v-for="ev in filteredEvents"
        :key="ev.id"
        type="button"
        class="reco-event-item"
        :class="{ 'is-selected': ev.id === selectedId }"
        @click="selectEvent(ev)">
        <span class="reco-event-name">#{{ ev.id }} {{ ev.name }}</span>
        <span class="reco-event-meta">
          ({{ ev.x }}, {{ ev.y }}) · 当前页 {{ ev.activePageIndex >= 0 ? ev.activePageIndex + 1 : "未激活" }}
        </span>
        <span
          v-if="ev.likely"
          class="reco-badge"
          :class="ev.unlocked ? 'reco-badge--ok' : 'reco-badge--warn'">
          {{ ev.unlocked ? "已解锁" : "未解锁 · " + ev.unmetConditionCount + " 项未满足" }}
        </span>
        <span v-if="ev.matches.length" class="reco-badge">疑似回想: {{ ev.matches.join(" / ") }}</span>
        <span v-if="ev.hasRiskyCommands" class="reco-badge reco-badge--warn">含脚本/插件</span>
      </button>
    </aside>

    <main class="reco-detail">
      <div v-if="!selected" class="caption cheat-muted">从左侧选择一条事件。</div>
      <div v-else>
        <div class="cheat-section__title">
          事件 #{{ selected.id }} · {{ selected.name }}
          <span class="caption cheat-muted">（坐标 {{ selected.x }}, {{ selected.y }}）</span>
        </div>
        <div class="reco-page-row">
          <v-select
            v-model="selectedPageIndex"
            :items="pageOptions"
            item-text="label"
            item-value="value"
            label="事件页"
            dense
            outlined
            hide-details
            class="reco-page-select"
            @keydown.stop/>
          <span v-if="selectedPage" class="caption cheat-muted">
            触发方式：{{ selectedPage.triggerLabel }}
            · {{ selectedPage.index === selected.activePageIndex ? "当前激活" : "当前未激活" }}
          </span>
        </div>

        <template v-if="selectedPage">
          <div class="reco-section">出现条件</div>
          <div v-if="!selectedPage.conditions.length" class="caption cheat-muted">无页面条件（默认页面）。</div>
          <ul v-else class="reco-condition-list">
            <li v-for="c in selectedPage.conditions" :key="c.kind + ':' + c.id">
              <span class="reco-cond-kind">{{ conditionKindLabel(c.kind) }}</span>
              <span>{{ c.name }}</span>
              <span class="caption cheat-muted">
                当前 {{ formatValue(c.current) }}
                · 需要 {{ c.kind === "variable" ? ">= " + c.required : formatValue(c.required) }}
              </span>
              <span class="reco-cond-state" :class="c.met ? 'is-met' : 'is-unmet'">{{ c.met ? "已满足" : "未满足" }}</span>
            </li>
          </ul>
          <p v-if="manualConditions.length" class="caption cheat-muted">
            道具/角色条件默认不会自动修改：请先勾选上方对应选项，再点击「满足条件」。
          </p>

          <div class="reco-section">命令摘要（{{ selectedPage.summary.count }} 条）</div>
          <div class="caption">
            类型：
            <span v-for="t in selectedPage.summary.types" :key="t" class="reco-chip">{{ commandTypeLabel(t) }}</span>
            <span v-if="!selectedPage.summary.types.length" class="cheat-muted">（无）</span>
          </div>
          <div v-if="selectedPage.summary.texts.length" class="caption">
            文本：
            <div v-for="(line, i) in selectedPage.summary.texts.slice(0, 6)" :key="'t' + i" class="reco-text-line">{{ line }}</div>
            <span v-if="selectedPage.summary.texts.length > 6" class="cheat-muted">… 其余 {{ selectedPage.summary.texts.length - 6 }} 条</span>
          </div>
          <div v-if="selectedPage.summary.pictures.length" class="caption">
            图片：{{ selectedPage.summary.pictures.join("、") }}
          </div>
          <div v-if="selectedPage.summary.risky" class="reco-warning">
            该事件页含脚本或插件指令，播放前请确认风险。
          </div>
          <div v-if="selectedPage.summary.hasTransfer" class="reco-warning">
            该事件页可能触发场所移动。
          </div>
          <div v-if="selectedPage.summary.hasBattle" class="reco-warning">
            该事件页可能触发战斗。
          </div>
          <div v-if="selectedPage.summary.commonEvents.length" class="caption">
            调用公共事件：
            <v-btn
              v-for="id in selectedPage.summary.commonEvents"
              :key="id"
              x-small
              text
              color="primary"
              @click="doPlayCommonEvent(id)">
              执行公共事件 #{{ id }}
            </v-btn>
          </div>

          <div class="reco-actions">
            <v-btn small color="primary" :disabled="busy" @click="doPlay">
              <v-icon left small>mdi-play</v-icon>播放此事件页
            </v-btn>
            <v-btn small :disabled="busy" @click="doSatisfy(false)">
              <v-icon left small>mdi-check</v-icon>满足出现条件
            </v-btn>
            <v-btn small :disabled="busy" @click="doSatisfy(true)">
              <v-icon left small>mdi-check</v-icon>满足条件并播放
            </v-btn>
            <v-btn small :disabled="busy" @click="doTeleport">
              <v-icon left small>mdi-map-marker</v-icon>传送到事件旁
            </v-btn>
            <v-btn small :disabled="busy" @click="doAnalyze">
              <v-icon left small>mdi-magnify-scan</v-icon>查看事件分析
            </v-btn>
            <v-btn small :disabled="busy || !lastSnapshot" color="warning" text @click="doRestore">
              <v-icon left small>mdi-undo</v-icon>恢复条件修改
            </v-btn>
          </div>
          <p class="caption cheat-muted">
            修改前会记录本助手设置过的开关/变量/局部开关；不包含批量播放，也不会自动回滚事件自身产生的变化。
          </p>
        </template>
      </div>
    </main>
  </div>

  <div v-if="scanResults.length || scanning" class="reco-scan-results">
    <div class="cheat-section__title">
      地图扫描结果
      <span v-if="scanning" class="caption cheat-muted">（{{ scanProgress }}）</span>
    </div>
    <div v-if="!scanResults.length && !scanning" class="caption cheat-muted">暂无结果，点击上方「扫描全部地图事件」。</div>
    <div v-for="row in scanResults" :key="row.mapId" class="reco-scan-row">
      <span>地图 #{{ row.mapId }} · {{ row.name }} — 疑似事件 {{ row.count }} 个</span>
      <span class="caption cheat-muted">{{ row.samples.join("、") }}</span>
      <v-btn x-small text color="primary" @click="jumpToMap(row)">传送到该地图</v-btn>
    </div>
  </div>
</v-card>
  `,

  data() {
    return {
      search: "",
      keywordsText: formatKeywords(DEFAULT_RECOLLECTION_KEYWORDS),
      filterMode: "all",
      allowItems: false,
      allowActors: false,
      mapId: 0,
      mapName: "",
      events: [],
      selectedId: 0,
      selectedPageIndex: 0,
      logText: "",
      logError: false,
      busy: false,
      lastSnapshot: null,
      scanning: false,
      scanCancel: false,
      scanProgress: "",
      scanResults: [],
      _mapTimer: null,
      _missingLogged: false,
      _originalMapId: null,
    };
  },

  computed: {
    mapLabel() {
      return this.mapId
        ? `地图 #${this.mapId}${this.mapName ? " · " + this.mapName : ""}`
        : "未进入地图";
    },
    likelyCounts() {
      const likely = this.events.filter((ev) => ev.likely);
      const unlocked = likely.filter((ev) => ev.unlocked).length;
      return { total: likely.length, unlocked, locked: likely.length - unlocked };
    },
    filterOptions() {
      return [
        { value: "all", label: `全部事件 (${this.events.length})` },
        { value: "likely", label: `全部疑似回想 (${this.likelyCounts.total})` },
        { value: "unlocked", label: `已解锁回想 (${this.likelyCounts.unlocked})` },
        { value: "locked", label: `未解锁回想 (${this.likelyCounts.locked})` },
      ];
    },
    filteredEvents() {
      const q = String(this.search || "").trim().toLowerCase();
      return this.events.filter((ev) => {
        if (this.filterMode === "likely" && !ev.likely) return false;
        if (this.filterMode === "unlocked" && !(ev.likely && ev.unlocked)) return false;
        if (this.filterMode === "locked" && !(ev.likely && !ev.unlocked)) return false;
        if (!q) return true;
        return (
          String(ev.id).includes(q) ||
          String(ev.name).toLowerCase().includes(q) ||
          ev.matches.some((m) => String(m).toLowerCase().includes(q))
        );
      });
    },
    selected() {
      return this.events.find((ev) => ev.id === this.selectedId) || null;
    },
    pageOptions() {
      if (!this.selected || !this.selected.pages) return [];
      return this.selected.pages.map((p) => ({
        value: p.index,
        label: `第 ${p.index + 1} 页 · ${p.triggerLabel}${p.index === this.selected.activePageIndex ? " · 当前激活" : ""}${p.unlocked ? " · 已解锁" : ` · ${p.unmetConditionCount} 项未满足`}`,
      }));
    },
    selectedPage() {
      if (!this.selected || !this.selected.pages) return null;
      return (
        this.selected.pages.find((p) => p.index === this.selectedPageIndex) ||
        this.selected.pages[this.selected.activePageIndex] ||
        this.selected.pages[0] ||
        null
      );
    },
    manualConditions() {
      if (!this.selectedPage) return [];
      return this.selectedPage.conditions.filter((c) => !c.auto && !c.met);
    },
  },

  mounted() {
    try {
      const savedKeywords = KEY_VALUE_STORAGE.getItem(KEYWORDS_STORAGE);
      if (savedKeywords) this.keywordsText = savedKeywords;
      const savedFilter = KEY_VALUE_STORAGE.getItem(FILTER_STORAGE);
      if (savedFilter && FILTER_VALUES.includes(savedFilter)) {
        this.filterMode = savedFilter;
      } else if (KEY_VALUE_STORAGE.getItem(LIKELY_STORAGE) === "true") {
        this.filterMode = "likely";
      }
    } catch (error) {
      // settings are best effort
    }
    this.loadCurrentMap();
    this._mapTimer = setInterval(() => {
      const game = getGameWindow();
      const id = getCurrentMapId(game);
      if (id && id !== this._originalMapId) this.loadCurrentMap();
    }, 1200);
  },

  beforeDestroy() {
    if (this._mapTimer) clearInterval(this._mapTimer);
    this._mapTimer = null;
  },

  methods: {
    keywords() {
      return parseKeywords(this.keywordsText);
    },
    saveKeywords() {
      try {
        KEY_VALUE_STORAGE.setItem(KEYWORDS_STORAGE, this.keywordsText || "");
      } catch (error) {
        // best effort
      }
      this.loadCurrentMap();
    },
    saveFilter() {
      try {
        KEY_VALUE_STORAGE.setItem(FILTER_STORAGE, this.filterMode);
      } catch (error) {
        // best effort
      }
    },
    conditionKindLabel(kind) {
      return (
        {
          switch: "开关",
          variable: "变量",
          selfSwitch: "局部开关",
          item: "道具",
          actor: "角色",
        }[kind] || kind
      );
    },
    commandTypeLabel(type) {
      return (
        {
          text: "文本",
          choice: "选项",
          picture: "图片",
          commonEvent: "公共事件",
          switch: "开关",
          variable: "变量",
          selfSwitch: "局部开关",
          transfer: "场所移动",
          battle: "战斗",
          shop: "商店",
          script: "脚本",
          plugin: "插件指令",
        }[type] || type
      );
    },
    formatValue(value) {
      if (typeof value === "boolean") return value ? "真" : "假";
      if (value === null || value === undefined) return "—";
      return String(value);
    },
    setLog(text, isError) {
      this.logText = String(text || "");
      this.logError = !!isError;
    },
    loadCurrentMap() {
      const game = getGameWindow();
      this._originalMapId = getCurrentMapId(game);
      this.mapId = this._originalMapId;
      if (!game || !game.$gameMap || !game.$dataMap) {
        this.events = [];
        this.selectedId = 0;
        return;
      }
      const infos = game.$dataMapInfos || [];
      const info = infos[this.mapId];
      this.mapName = info && info.name ? info.name : "";
      const previousId = this.selectedId;
      this.events = buildEventIndex(
        game,
        this.mapId,
        game.$dataMap,
        game.$gameMap,
        this.keywords(),
      );
      if (this.events.some((ev) => ev.id === previousId)) {
        this.selectedId = previousId;
      } else if (this.events.length) {
        const likely = this.events.find((ev) => ev.likely);
        this.selectedId = (likely || this.events[0]).id;
      } else {
        this.selectedId = 0;
      }
      const selected = this.events.find((ev) => ev.id === this.selectedId);
      if (selected) {
        this.selectedPageIndex =
          selected.activePageIndex >= 0 ? selected.activePageIndex : 0;
      }
    },
    selectEvent(ev) {
      this.selectedId = ev.id;
      this.selectedPageIndex = ev.activePageIndex >= 0 ? ev.activePageIndex : 0;
      this.setLog("", false);
    },
    eventDataById(id) {
      const game = getGameWindow();
      return game && game.$dataMap && game.$dataMap.events
        ? game.$dataMap.events[Number(id)] || null
        : null;
    },
    playIndex(eventId, pageIndex) {
      const game = getGameWindow();
      const ev = this.events.find((x) => x.id === Number(eventId));
      const page =
        ev && ev.pages ? ev.pages.find((p) => p.index === pageIndex) || null : null;
      if (page && page.summary.risky) {
        if (!window.confirm("该事件页包含脚本或插件指令，执行可能改变游戏状态。继续播放？")) {
          return;
        }
      }
      try {
        const r = playEvent(game, eventId, pageIndex);
        this.setLog(
          `已请求播放事件 #${eventId}（第 ${r.pageIndex + 1} 页，${r.commands} 条命令）`,
          false,
        );
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    doPlay() {
      if (!this.selected || !this.selectedPage) return;
      const page = this.selectedPage;
      if (page.index !== this.selected.activePageIndex) {
        if (
          !window.confirm(
            `所选事件页当前未激活。直接执行第 ${page.index + 1} 页的命令？\n建议先使用「满足出现条件」。`,
          )
        ) {
          return;
        }
      }
      this.playIndex(this.selected.id, page.index);
    },
    doSatisfy(playAfter) {
      if (!this.selected || !this.selectedPage) return;
      const game = getGameWindow();
      const ev = this.selected;
      const page = this.selectedPage;
      try {
        const r = satisfyEventConditions(
          game,
          this.mapId,
          ev.id,
          page.index,
          { allowItems: this.allowItems, allowActors: this.allowActors },
        );
        if (r.snapshot) this.lastSnapshot = r.snapshot;
        const parts = [];
        if (r.applied.length) parts.push("已修改：" + r.applied.join("；"));
        if (r.skipped.length) parts.push("未处理：" + r.skipped.join("；"));
        this.setLog(parts.join(" | ") || "条件已满足，无需修改。", false);
        this.loadCurrentMap();
        if (playAfter) this.playIndex(ev.id, page.index);
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    doSatisfyMapLikely() {
      const game = getGameWindow();
      const likelyEvents = this.events.filter((ev) => ev.likely);
      if (!likelyEvents.length) {
        this.setLog("当前地图没有疑似回想事件，可调整回想识别关键词。", false);
        return;
      }
      const targets = [];
      for (const ev of likelyEvents) {
        const matchedPages = ev.pages.filter((page) => page.matches.length > 0);
        const pages = matchedPages.length ? matchedPages : ev.pages;
        for (const page of pages) {
          targets.push({ eventId: ev.id, pageIndex: page.index });
        }
      }
      const lockedEvents = likelyEvents.filter((ev) => !ev.unlocked).length;
      const message =
        `当前地图共 ${likelyEvents.length} 个疑似回想事件（未解锁 ${lockedEvents} 个，` +
        `候选事件页 ${targets.length} 个）。\n` +
        "将满足开关/变量/局部开关条件；道具/角色条件按当前勾选项处理。\n" +
        "修改会记录快照，执行后可用「恢复条件修改」还原，不会播放事件。\n继续？";
      if (!window.confirm(message)) return;
      this.busy = true;
      try {
        const r = satisfyMapRecollectionConditions(game, this.mapId, targets, {
          allowItems: this.allowItems,
          allowActors: this.allowActors,
        });
        if (r.snapshot) this.lastSnapshot = r.snapshot;
        let text;
        if (r.applied.length) {
          text =
            `已处理 ${r.targetEventCount} 个疑似回想事件 / ${r.pageCount} 个事件页，` +
            `修改 ${r.applied.length} 项（涉及 ${r.modifiedEventIds.length} 个事件）`;
        } else if (r.skipped.length) {
          text = `没有自动修改条件，有 ${r.skipped.length} 项未处理`;
        } else {
          text = "疑似回想事件的条件均已满足，无需修改。";
        }
        if (r.skipped.length && r.applied.length) {
          text += `；未处理 ${r.skipped.length} 项`;
        }
        if (r.skipped.length) {
          text += `。未处理：${r.skipped.slice(0, 4).join("；")}${r.skipped.length > 4 ? "…" : ""}`;
        }
        this.setLog(text, false);
        this.loadCurrentMap();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      } finally {
        this.busy = false;
      }
    },
    doTeleport() {
      if (!this.selected) return;
      const game = getGameWindow();
      try {
        const r = teleportBesideEvent(
          game,
          this.mapId,
          this.selected.id,
          this.eventDataById(this.selected.id),
        );
        this.setLog(
          `已发送传送请求：地图 #${r.mapId} (${r.x}, ${r.y})，位于事件旁。`,
          false,
        );
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    doAnalyze() {
      if (!this.selected) return;
      window.dispatchEvent(
        new CustomEvent("cheat-navigate-event", {
          detail: { mapId: this.mapId, eventId: this.selected.id },
        }),
      );
    },
    doPlayCommonEvent(id) {
      const game = getGameWindow();
      if (!window.confirm(`执行公共事件 #${id}？`)) return;
      try {
        const r = playCommonEvent(game, id);
        this.setLog(
          `已请求执行公共事件 #${r.commonEventId}（${r.commands} 条命令）`,
          false,
        );
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    doRestore() {
      const game = getGameWindow();
      if (!this.lastSnapshot) return;
      try {
        const r = restoreEventSnapshot(game, this.lastSnapshot);
        this.lastSnapshot = null;
        this.setLog(
          `已恢复条件修改（${r.restored.length} 项），当前页面刷新。`,
          false,
        );
        this.loadCurrentMap();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    async scanAllMaps() {
      if (this.scanning) {
        this.scanCancel = true;
        return;
      }
      const game = getGameWindow();
      if (!game || !Array.isArray(game.$dataMapInfos)) {
        this.setLog("请先进入游戏并读取存档。", true);
        return;
      }
      const runtime = this.cheatRuntime || getFeatureRuntime();
      if (!runtime || !runtime.previews) {
        this.setLog("地图预览加载器不可用。", true);
        return;
      }
      this.scanning = true;
      this.scanCancel = false;
      this.scanResults = [];
      const maps = game.$dataMapInfos.filter((m) => m && m.id > 0);
      try {
        for (let i = 0; i < maps.length; i++) {
          if (this.scanCancel) break;
          const info = maps[i];
          this.scanProgress = `${i + 1} / ${maps.length} · ${info.name || "地图 #" + info.id}`;
          try {
            let dataMap = null;
            if (Number(info.id) === getCurrentMapId(game)) dataMap = game.$dataMap;
            else dataMap = await runtime.previews.load(info.id);
            if (!dataMap || !Array.isArray(dataMap.events)) continue;
            const index = buildEventIndex(
              game,
              Number(info.id),
              dataMap,
              Number(info.id) === getCurrentMapId(game) ? game.$gameMap : null,
              this.keywords(),
            );
            const likely = index.filter((e) => e.likely);
            if (likely.length) {
              this.scanResults.push({
                mapId: Number(info.id),
                name: info.name || `地图 #${info.id}`,
                count: likely.length,
                samples: likely.slice(0, 5).map((e) => `#${e.id} ${e.name}`),
              });
              this.scanResults.sort((a, b) => b.count - a.count || a.mapId - b.mapId);
            }
          } catch (error) {
            // unavailable map files are skipped
          }
          await new Promise((resolve) => setTimeout(resolve, 0));
        }
        if (this.scanCancel) this.setLog("已停止地图扫描。", false);
        else this.setLog(`扫描完成，共发现 ${this.scanResults.length} 张疑似回想地图。`, false);
      } finally {
        this.scanning = false;
        this.scanProgress = "";
      }
    },
    async jumpToMap(row) {
      const game = getGameWindow();
      if (!game || !game.$gamePlayer) {
        this.setLog("请先进入游戏并读取存档。", true);
        return;
      }
      if (Number(row.mapId) === getCurrentMapId(game)) {
        this.loadCurrentMap();
        this.setLog("当前已在该地图。", false);
        return;
      }
      const runtime = this.cheatRuntime || getFeatureRuntime();
      try {
        const mapData = await runtime.previews.load(row.mapId);
        const r = teleportToMap(game, row.mapId, mapData);
        this.setLog(
          `已发送传送请求：地图 #${r.mapId} (${r.x}, ${r.y})，到达后点击刷新当前地图。`,
          false,
        );
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
  },
};
