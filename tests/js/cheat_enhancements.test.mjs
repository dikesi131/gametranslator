import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import {
  buildEventIndex,
  DEFAULT_RECOLLECTION_KEYWORDS,
  describeConditions,
  formatKeywords,
  matchedKeywords,
  parseKeywords,
  summarizeCommands,
  summarizeEvent,
} from "../../backend/cheat/bundled/cheat/js/runtime/RecollectionHelper.js";
import {
  getCurrentMapId,
  guardEventExecution,
  playCommonEvent,
  playEvent,
  restoreEventSnapshot,
  satisfyEventConditions,
  satisfyMapRecollectionConditions,
  teleportBesideEvent,
  teleportToMap,
} from "../../backend/cheat/bundled/cheat/js/runtime/EventActivation.js";
import { createSaveBackupManager } from "../../backend/cheat/bundled/cheat/js/runtime/SaveBackupManager.js";
import { createValueLocks } from "../../backend/cheat/bundled/cheat/js/runtime/ValueLocks.js";
import { createDatabaseOverrides } from "../../backend/cheat/bundled/cheat/js/runtime/DatabaseOverrides.js";
import { NAV_GROUPS } from "../../backend/cheat/bundled/cheat/js/ui/NavigationModule.js";
import { createFeatureCatalog } from "../../backend/cheat/bundled/cheat/js/ui/FeatureCatalog.js";
import { L } from "../../backend/cheat/bundled/cheat/js/runtime/I18n.js";
import { setLocale } from "../../backend/cheat/bundled/cheat/js/i18n/I18n.js";

// 测试环境没有 navigator，上游 detectLocale() 会落到 DEFAULT_LOCALE="en"。
// 真实玩家的游戏里上游会检测到 zh-CN，这里显式定住语言，断言才和运行时一致。
setLocale("zh-CN", { persist: false });

function testRecollectionHelpers() {
  const game = {
    $dataSystem: {
      switches: ["", "回想1解锁"],
      variables: ["", "进度"],
    },
    $gameSwitches: { value: (id) => id === 1 },
    $gameVariables: { value: (id) => (id === 1 ? 3 : 0) },
    $gameSelfSwitches: { value: (key) => key[2] === "B" },
    $dataItems: [null, { id: 1, name: "钥匙" }, { id: 3, name: "道具" }],
    $dataActors: [null, { id: 1, name: "主角" }, { id: 2, name: "同伴" }],
    $gameParty: {
      hasItem: () => false,
      members: () => [{ actorId: () => 1 }],
    },
  };
  const page = {
    trigger: 0,
    conditions: {
      switch1Valid: true,
      switch1Id: 1,
      switch2Valid: false,
      variableValid: true,
      variableId: 1,
      variableValue: 5,
      selfSwitchValid: true,
      selfSwitchCh: "A",
      itemValid: true,
      itemId: 3,
      actorValid: true,
      actorId: 2,
    },
    list: [
      { code: 101, parameters: ["", 0, 0, 2, "回想开启"] },
      { code: 401, parameters: ["这是回想内容"] },
      { code: 401, parameters: ["第二行"] },
      { code: 231, parameters: [1, "cg_recall", 0, 0, 0, 0, 100, 100, 255, 0] },
      { code: 117, parameters: [7] },
      { code: 355, parameters: ["$gameVariables.setValue(1, 99)"] },
      { code: 356, parameters: ["MyPlugin", "openGallery"] },
      { code: 0, parameters: [] },
    ],
  };
  const eventData = {
    id: 12,
    name: "回忆房间",
    x: 4,
    y: 5,
    pages: [page],
  };
  const summary = summarizeCommands(page.list);
  assert.equal(summary.texts.length, 1);
  assert.match(summary.texts[0], /这是回想内容/);
  assert.deepEqual(summary.pictures, ["cg_recall"]);
  assert.deepEqual(summary.commonEvents, [7]);
  assert.equal(summary.risky, true);
  assert.equal(summary.types.includes("picture"), true);
  assert.equal(summary.types.includes("commonEvent"), true);
  assert.equal(summary.types.includes("script"), true);
  assert.equal(summary.types.includes("plugin"), true);

  const conditions = describeConditions(game, 2, 12, page);
  const byKind = Object.fromEntries(conditions.map((c) => [c.kind, c]));
  assert.equal(byKind.switch.met, true);
  assert.equal(byKind.variable.met, false);
  assert.equal(byKind.variable.current, 3);
  assert.equal(byKind.selfSwitch.met, false);
  assert.equal(byKind.item.met, false);
  assert.equal(byKind.actor.met, false);

  const keywords = parseKeywords("回想, cg，Gallery");
  assert.deepEqual(keywords, ["回想", "cg", "Gallery"]);
  assert.deepEqual(matchedKeywords("This is CG_RECALL", keywords), ["cg"]);
  assert.equal(formatKeywords(keywords), "回想, cg, Gallery");
  assert.deepEqual(parseKeywords(""), DEFAULT_RECOLLECTION_KEYWORDS);

  const liveEvent = { _pageIndex: 0 };
  const sum = summarizeEvent(game, 2, eventData, liveEvent, keywords);
  assert.equal(sum.activePageIndex, 0);
  assert.equal(sum.likely, true);
  assert.deepEqual(sum.commonEvents, [7]);
  assert.equal(sum.hasRiskyCommands, true);
  assert.deepEqual(sum.pages[0].conditions.length, 5);
  assert.equal(sum.pages[0].unlocked, false);
  assert.equal(sum.pages[0].unmetConditionCount, 4);
  assert.equal(sum.unlocked, false);
  assert.equal(sum.unmetConditionCount, 4);

  const unlockedEvent = {
    id: 13,
    name: "回想已解锁",
    x: 1,
    y: 1,
    pages: [
      {
        trigger: 0,
        conditions: { switch1Valid: true, switch1Id: 1 },
        list: [{ code: 101, parameters: ["", 0, 0, 2, "回想内容"] }, { code: 0 }],
      },
    ],
  };
  const sumUnlocked = summarizeEvent(game, 2, unlockedEvent, null, keywords);
  assert.equal(sumUnlocked.likely, true);
  assert.equal(sumUnlocked.unlocked, true);
  assert.equal(sumUnlocked.unmetConditionCount, 0);
  assert.equal(sumUnlocked.pages[0].unlocked, true);

  const index = buildEventIndex(
    game,
    2,
    {
      events: [
        null,
        { id: 1, name: "普通事件", x: 1, y: 1, pages: [{ trigger: 1, conditions: {}, list: [{ code: 0 }] }] },
        eventData,
      ],
    },
    { event: (id) => (id === 12 ? liveEvent : null) },
    keywords,
  );
  assert.equal(index.length, 2);
  assert.equal(index[0].activePageIndex, -1);
  assert.equal(index[1].likely, true);
  console.log("[1] Recollection helper command/condition/keyword scan OK");
}

function makeActivationMock() {
  const classes = {};
  class Scene_Map {}
  class Scene_Battle {}
  const items = { 1: { id: 1, name: "道具1" }, 3: { id: 3, name: "钥匙" } };
  const actors = { 1: { id: 1, name: "主角" }, 2: { id: 2, name: "同伴" } };
  const partyItems = { 1: 2 };
  const partyMembers = [1];
  const switches = { 1: false };
  const variables = { 1: 3 };
  const selfSwitches = {};
  const dataEvent = {
    id: 5,
    name: "回想事件",
    x: 2,
    y: 2,
    pages: [
      {
        trigger: 0,
        conditions: {
          switch1Valid: true,
          switch1Id: 1,
          variableValid: true,
          variableId: 1,
          variableValue: 5,
          selfSwitchValid: true,
          selfSwitchCh: "A",
          itemValid: true,
          itemId: 3,
          actorValid: true,
          actorId: 2,
        },
        list: [{ code: 101, parameters: ["", 0, 0, 2, "hi"] }, { code: 401, parameters: ["hello"] }, { code: 0 }],
      },
      {
        trigger: 4,
        conditions: {
          variableValid: true,
          variableId: 1,
          variableValue: 999,
        },
        list: [{ code: 101, parameters: ["", 0, 0, 2, "page2"] }, { code: 0 }],
      },
    ],
  };
  const eventDataHooks = { refreshed: 0 };
  const liveEvent = {
    _pageIndex: -1,
    _erased: false,
    event: () => dataEvent,
    refresh() {
      eventDataHooks.refreshed++;
      const page1Met =
        !!switches[1] &&
        Number(variables[1]) >= 5 &&
        !!selfSwitches["2:5:A"] &&
        (partyItems[3] || 0) > 0 &&
        partyMembers.includes(2);
      if (Number(variables[1]) >= 999) this._pageIndex = 1;
      else this._pageIndex = page1Met ? 0 : -1;
    },
    findProperPageIndex() {
      return this._pageIndex;
    },
  };
  const scene = new Scene_Map();
  let sceneChanging = false;
  const game = {
    JSON,
    console,
    Scene_Map,
    Scene_Battle,
    SceneManager: {
      _scene: scene,
      isSceneChanging: () => sceneChanging,
      setSceneChanging(v) {
        sceneChanging = v;
      },
    },
    $dataSystem: { switches: ["", "开关1"], variables: ["", "变量1"] },
    $dataItems: items,
    $dataActors: actors,
    $dataCommonEvents: [
      null,
      { id: 1, name: "公共回想", trigger: 0, list: [{ code: 101, parameters: ["", 0, 0, 2, "ce"] }, { code: 0 }] },
    ],
    $dataMap: { width: 10, height: 10, events: [null, null, null, null, null, dataEvent] },
    $gameMap: {
      mapId: () => 2,
      _interpreter: {
        list: null,
        eventId: null,
        setup(list, eventId) {
          this.list = list;
          this.eventId = eventId;
        },
        isRunning() {
          return !!this.list;
        },
      },
      event: (id) => (Number(id) === 5 ? liveEvent : null),
      events: () => [liveEvent],
      requestRefresh() {
        this.requested = true;
      },
    },
    $gamePlayer: {
      reserveTransfer(mapId, x, y, direction, fadeType) {
        this.transfer = { mapId, x, y, direction, fadeType };
      },
      isTransferring: () => false,
    },
    $gameMessage: { isBusy: () => false },
    $gameParty: {
      inBattle: () => false,
      members: () => partyMembers.map((id) => ({ actorId: () => id })),
      addActor(id) {
        if (!partyMembers.includes(id)) partyMembers.push(id);
      },
      removeActor(id) {
        const idx = partyMembers.indexOf(id);
        if (idx >= 0 && partyMembers.length > 1) partyMembers.splice(idx, 1);
      },
      hasItem(item) {
        return (partyItems[item.id] || 0) > 0;
      },
      numItems(item) {
        return partyItems[item.id] || 0;
      },
      gainItem(item, amount) {
        partyItems[item.id] = Math.max(0, (partyItems[item.id] || 0) + amount);
      },
      loseItem(item, amount) {
        partyItems[item.id] = Math.max(0, (partyItems[item.id] || 0) - amount);
      },
    },
    $gameSwitches: {
      value: (id) => !!switches[id],
      setValue(id, value) {
        switches[id] = value;
      },
    },
    $gameVariables: {
      value: (id) => variables[id],
      setValue(id, value) {
        variables[id] = value;
      },
    },
    $gameSelfSwitches: {
      value: (key) => !!selfSwitches[key.join(":")],
      setValue(key, value) {
        selfSwitches[key.join(":")] = value;
      },
    },
  };
  game.$gameActors = {
    actor(id) {
      return id === 1 || id === 2 ? { actorId: () => id } : null;
    },
  };
  classes.Scene_Map = Scene_Map;
  return { game, liveEvent, switches, variables, selfSwitches, partyItems, partyMembers };
}

function testEventActivation() {
  const mock = makeActivationMock();
  const { game, liveEvent, switches, variables, selfSwitches, partyItems, partyMembers } = mock;
  assert.equal(getCurrentMapId(game), 2);
  assert.equal(guardEventExecution(game), "");

  // blocked scenes / dialogs
  game.SceneManager.setSceneChanging(true);
  assert.match(guardEventExecution(game), /场景正在切换/);
  game.SceneManager.setSceneChanging(false);
  game.$gameMessage.isBusy = () => true;
  assert.match(guardEventExecution(game), /对话/);
  game.$gameMessage.isBusy = () => false;
  game.SceneManager._scene = new game.Scene_Battle();
  assert.match(guardEventExecution(game), /地图场景/);
  game.SceneManager._scene = new game.Scene_Map();
  game.$gameMap._interpreter.setup([{ code: 0 }], 0);
  assert.match(guardEventExecution(game), /已有事件正在执行/);
  game.$gameMap._interpreter.list = null;

  // inactive page cannot play directly unless page index specified
  assert.throws(() => playEvent(game, 5), /没有满足出现条件/);
  const played = playEvent(game, 5, 1);
  assert.equal(played.pageIndex, 1);
  assert.equal(game.$gameMap._interpreter.eventId, 5);
  assert.equal(game.$gameMap._interpreter.list.length, 2);
  game.$gameMap._interpreter.list = null;

  // satisfy conditions without items/actors
  const r1 = satisfyEventConditions(game, 2, 5, 0, {});
  assert.equal(switches[1], true);
  assert.equal(variables[1], 5);
  assert.equal(selfSwitches["2:5:A"], true);
  assert.equal(partyItems[3] || 0, 0);
  assert.equal(partyMembers.includes(2), false);
  assert.equal(r1.applied.length, 3);
  assert.equal(r1.skipped.length, 2);
  assert.ok(r1.snapshot);
  assert.equal(liveEvent._pageIndex, -1);
  assert.equal(game.$gameMap.requested, true);

  // restore only helper changes
  restoreEventSnapshot(game, r1.snapshot);
  assert.equal(switches[1], false);
  assert.equal(variables[1], 3);
  assert.equal(selfSwitches["2:5:A"], false);
  assert.equal(partyItems[3] || 0, 0);
  assert.equal(partyMembers.includes(2), false);

  // satisfy including item/actor, then restore
  const r2 = satisfyEventConditions(game, 2, 5, 0, { allowItems: true, allowActors: true });
  assert.equal(partyItems[3], 1);
  assert.equal(partyMembers.includes(2), true);
  assert.equal(r2.applied.length, 5);
  assert.equal(r2.skipped.length, 0);
  assert.equal(liveEvent._pageIndex, 0);
  // active page can now play
  game.$gameMap._interpreter.list = null;
  playEvent(game, 5);
  assert.equal(game.$gameMap._interpreter.eventId, 5);
  assert.equal(game.$gameMap._interpreter.list[1].parameters[0], "hello");
  game.$gameMap._interpreter.list = null;
  restoreEventSnapshot(game, r2.snapshot);
  assert.equal(partyItems[3], 0);
  assert.equal(partyMembers.includes(2), false);
  assert.equal(switches[1], false);
  assert.equal(variables[1], 3);
  assert.equal(liveEvent._pageIndex, -1);

  // parallel page already running guard
  liveEvent._pageIndex = 1;
  liveEvent._interpreter = { isRunning: () => true };
  assert.throws(() => playEvent(game, 5, 1), /并行事件正在运行/);
  liveEvent._interpreter = null;
  liveEvent._pageIndex = -1;

  // common event
  playCommonEvent(game, 1);
  assert.equal(game.$gameMap._interpreter.list[0].code, 101);
  assert.equal(game.$gameMap._interpreter.eventId, 0);
  game.$gameMap._interpreter.list = null;

  // teleport beside event
  const tp = teleportBesideEvent(game, 2, 5, game.$dataMap.events[5]);
  assert.equal(game.$gamePlayer.transfer.mapId, 2);
  assert.ok(tp.x >= 0 && tp.y >= 0);
  assert.notEqual(`${tp.x},${tp.y}`, "2,2");
  const tp2 = teleportToMap(game, 3, { width: 21, height: 15 });
  assert.deepEqual(tp2, { mapId: 3, x: 10, y: 7 });
  console.log("[2] Event activation/play/satisfy/snapshot/teleport OK");
}

function testMapRecollectionBatch() {
  const switches = { 1: false, 2: false };
  const variables = { 1: 0 };
  const selfSwitches = {};
  const partyItems = {};
  const partyMembers = [1];
  const refreshCounts = { 10: 0, 11: 0 };
  const dataMap = {
    width: 10,
    height: 10,
    events: [
      null,
      null,
      null,
      null,
      null,
      null,
      null,
      null,
      null,
      null,
      {
        id: 10,
        name: "回想A",
        x: 1,
        y: 2,
        pages: [
          {
            trigger: 0,
            conditions: {
              switch1Valid: true,
              switch1Id: 1,
              variableValid: true,
              variableId: 1,
              variableValue: 5,
              selfSwitchValid: true,
              selfSwitchCh: "A",
              itemValid: true,
              itemId: 3,
              actorValid: true,
              actorId: 2,
            },
            list: [{ code: 0 }],
          },
        ],
      },
      {
        id: 11,
        name: "回想B",
        x: 2,
        y: 2,
        pages: [
          {
            trigger: 0,
            conditions: {
              switch1Valid: true,
              switch1Id: 1,
              switch2Valid: true,
              switch2Id: 2,
              variableValid: true,
              variableId: 1,
              variableValue: 8,
              selfSwitchValid: true,
              selfSwitchCh: "A",
              itemValid: true,
              itemId: 3,
              actorValid: true,
              actorId: 2,
            },
            list: [{ code: 0 }],
          },
        ],
      },
    ],
  };
  const liveEvents = {
    10: { _pageIndex: -1, event: () => dataMap.events[10], refresh() { refreshCounts[10]++; } },
    11: { _pageIndex: -1, event: () => dataMap.events[11], refresh() { refreshCounts[11]++; } },
  };
  const game = {
    $dataSystem: { switches: ["", "开关1", "开关2"], variables: ["", "变量1"] },
    $dataItems: { 3: { id: 3, name: "钥匙" } },
    $dataActors: { 1: { id: 1, name: "主角" }, 2: { id: 2, name: "同伴" } },
    $dataMap: dataMap,
    $gameMap: {
      mapId: () => 4,
      event: (id) => liveEvents[id] || null,
      events: () => Object.values(liveEvents),
      requestRefresh() {
        this.requested = (this.requested || 0) + 1;
      },
    },
    $gameSwitches: {
      value: (id) => !!switches[id],
      setValue(id, value) {
        switches[id] = value;
      },
    },
    $gameVariables: {
      value: (id) => variables[id],
      setValue(id, value) {
        variables[id] = value;
      },
    },
    $gameSelfSwitches: {
      value: (key) => !!selfSwitches[key.join(":")],
      setValue(key, value) {
        selfSwitches[key.join(":")] = value;
      },
    },
    $gameParty: {
      members: () => partyMembers.map((id) => ({ actorId: () => id })),
      addActor(id) {
        if (!partyMembers.includes(id)) partyMembers.push(id);
      },
      removeActor(id) {
        const idx = partyMembers.indexOf(id);
        if (idx >= 0 && partyMembers.length > 1) partyMembers.splice(idx, 1);
      },
      hasItem(item) {
        return (partyItems[item.id] || 0) > 0;
      },
      numItems(item) {
        return partyItems[item.id] || 0;
      },
      gainItem(item, amount) {
        partyItems[item.id] = Math.max(0, (partyItems[item.id] || 0) + amount);
      },
      loseItem(item, amount) {
        partyItems[item.id] = Math.max(0, (partyItems[item.id] || 0) - amount);
      },
    },
  };
  const targets = [
    { eventId: 10, pageIndex: 0 },
    { eventId: 11, pageIndex: 0 },
  ];
  assert.throws(
    () => satisfyMapRecollectionConditions(game, 99, targets, {}),
    /只能为当前地图/,
  );

  // default: skip item/actor, deduplicate shared switch/variable/self switch snapshots
  const r1 = satisfyMapRecollectionConditions(game, 4, [...targets, { eventId: 99, pageIndex: 0 }], {});
  assert.equal(switches[1], true);
  assert.equal(switches[2], true);
  assert.equal(variables[1], 8);
  assert.equal(selfSwitches["4:10:A"], true);
  assert.equal(selfSwitches["4:11:A"], true);
  assert.equal(partyItems[3] || 0, 0);
  assert.equal(partyMembers.includes(2), false);
  assert.equal(r1.applied.length, 6);
  assert.equal(r1.skipped.length, 5);
  assert.equal(r1.targetEventCount, 2);
  assert.equal(r1.modifiedEventIds.length, 2);
  assert.equal(r1.snapshot.switches.length, 2);
  assert.equal(r1.snapshot.variables.length, 1);
  assert.equal(r1.snapshot.variables[0].old, 0);
  assert.equal(r1.snapshot.selfSwitches.length, 2);
  assert.equal(r1.snapshot.batch, true);
  assert.equal(refreshCounts[10], 1);
  assert.equal(refreshCounts[11], 1);
  assert.equal(game.$gameMap.requested, 1);
  restoreEventSnapshot(game, r1.snapshot);
  assert.equal(switches[1], false);
  assert.equal(switches[2], false);
  assert.equal(variables[1], 0);
  assert.equal(selfSwitches["4:10:A"], false);
  assert.equal(selfSwitches["4:11:A"], false);

  // allow items/actors: shared item/actor granted once, then restored once
  const r2 = satisfyMapRecollectionConditions(game, 4, targets, {
    allowItems: true,
    allowActors: true,
  });
  assert.equal(partyItems[3], 1);
  assert.equal(partyMembers.filter((id) => id === 2).length, 1);
  assert.equal(r2.snapshot.items.length, 1);
  assert.equal(r2.snapshot.actors.length, 1);
  assert.equal(r2.skipped.length, 0);
  // second run has nothing left to change
  const r3 = satisfyMapRecollectionConditions(game, 4, targets, {
    allowItems: true,
    allowActors: true,
  });
  assert.equal(r3.applied.length, 0);
  assert.equal(r3.skipped.length, 0);
  assert.equal(r3.snapshot, null);
  restoreEventSnapshot(game, r2.snapshot);
  assert.equal(partyItems[3], 0);
  assert.equal(partyMembers.includes(2), false);
  assert.equal(switches[1], false);
  assert.equal(switches[2], false);
  assert.equal(variables[1], 0);
  console.log("[2b] Current-map recollection batch satisfy/dedupe snapshot OK");
}

function testSaveBackupManager() {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "gt-save-backup-"));
  try {
    const saveDir = path.join(tmp, "save");
    fs.mkdirSync(saveDir, { recursive: true });
    fs.writeFileSync(path.join(saveDir, "file1.rmmzsave"), "save-v1");
    fs.writeFileSync(path.join(saveDir, "global.rmmzsave"), "global-v1");
    fs.writeFileSync(path.join(saveDir, "config.rmmzsave"), "config-v1");
    const store = new Map();
    const storage = {
      getItem: (k) => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, String(v)),
    };
    let clock = 0;
    const now = () => new Date(2026, 11, 20, 10, 0, 0, 0 + clock++);
    let savedCount = 0;
    const game = {
      Utils: { isNwjs: () => true, RPGMAKER_NAME: "MZ" },
      StorageManager: {
        fileDirectoryPath: () => saveDir + path.sep,
      },
      DataManager: {
        saveGame() {
          savedCount++;
          fs.writeFileSync(path.join(saveDir, "file1.rmmzsave"), "save-v" + (savedCount + 1));
          return true;
        },
        extractSaveContents() {},
      },
    };
    const mgr = createSaveBackupManager(game, { fs, path, storage, now });
    assert.equal(mgr.available(), true);
    assert.equal(mgr.getSaveDir(), saveDir);
    mgr.install();

    const manual = mgr.createBackup({ kind: "manual", note: "初始备份" });
    assert.equal(manual.files.length, 3);
    assert.equal(mgr.listBackups()[0].note, "初始备份");
    assert.equal(fs.readFileSync(path.join(manual.path, "file1.rmmzsave"), "utf8"), "save-v1");

    mgr.writeSettings({ enabled: true, afterSave: true, intervalMinutes: 0, keep: 2 });
    game.DataManager.saveGame();
    let rows = mgr.listBackups();
    assert.equal(rows.length, 2);
    assert.equal(rows.find((r) => r.kind === "auto").files.length, 3);
    const autoContent = fs.readFileSync(
      path.join(rows.find((r) => r.kind === "auto").path, "file1.rmmzsave"),
      "utf8",
    );
    assert.equal(autoContent, "save-v2");

    // create more auto backups and prune to keep=2 (manual retained)
    game.DataManager.saveGame();
    game.DataManager.saveGame();
    rows = mgr.listBackups();
    assert.equal(rows.filter((r) => r.kind === "manual").length, 1);
    assert.equal(rows.filter((r) => r.kind !== "manual").length, 2);

    // mutate save then restore single file from manual snapshot
    fs.writeFileSync(path.join(saveDir, "file1.rmmzsave"), "broken");
    fs.writeFileSync(path.join(saveDir, "file2.rmmzsave"), "extra");
    const restored = mgr.restoreBackup(manual.name);
    assert.ok(restored.safetyBackup);
    assert.equal(fs.readFileSync(path.join(saveDir, "file1.rmmzsave"), "utf8"), "save-v1");
    assert.equal(fs.readFileSync(path.join(saveDir, "global.rmmzsave"), "utf8"), "global-v1");
    // extra file not in snapshot is preserved (no silent deletion)
    assert.equal(fs.existsSync(path.join(saveDir, "file2.rmmzsave")), true);
    const single = mgr.restoreBackup(manual.name, { file: "config.rmmzsave" });
    assert.deepEqual(single.restored, ["config.rmmzsave"]);
    assert.equal(mgr.listSaveFiles().some((f) => f.name.includes("_cheat_backups")), false);

    // invalid names / deletion
    assert.throws(() => mgr.restoreBackup("../bad"), /非法备份/);
    mgr.deleteBackup(manual.name);
    assert.equal(mgr.listBackups().some((r) => r.name === manual.name), false);

    // unavailable runtime
    const browserGame = {
      Utils: { isNwjs: () => false },
      StorageManager: {},
      DataManager: {},
    };
    const browserMgr = createSaveBackupManager(browserGame, { fs, path, storage });
    assert.equal(browserMgr.available(), false);
    assert.throws(() => browserMgr.createBackup({}), /仅支持桌面版/);
    mgr.dispose();
    console.log("[3] Save backup manual/auto/prune/restore/safety OK");
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}

function makeValueLockGame() {
  class Game_Actor {
    constructor(id) {
      this._id = id;
      this._level = 1;
      this._exp = 0;
      this._hp = 100;
      this._mp = 50;
      this._tp = 0;
      this._paramBase = [100, 50, 10, 10, 10, 10, 10, 10];
      this._paramPlus = [0, 0, 0, 0, 0, 0, 0, 0];
      this.refreshed = 0;
    }
    actorId() {
      return this._id;
    }
    get hp() {
      return this._hp;
    }
    get mp() {
      return this._mp;
    }
    get tp() {
      return this._tp;
    }
    get mhp() {
      return this.param(0);
    }
    get mmp() {
      return this.param(1);
    }
    get level() {
      return this._level;
    }
    maxLevel() {
      return 99;
    }
    maxTp() {
      return 100;
    }
    param(i) {
      return this._paramBase[i] + this._paramPlus[i];
    }
    addParam(i, v) {
      this._paramPlus[i] += v;
      this.refresh();
    }
    expForLevel(lv) {
      return lv * 100;
    }
    currentExp() {
      return this._exp;
    }
    changeExp(exp, show) {
      this._exp = Math.max(0, exp);
      while (this._level < 99 && this._exp >= this.expForLevel(this._level + 1)) this._level++;
      while (this._level > 1 && this._exp < this.expForLevel(this._level)) this._level--;
      if (show) this.refreshed++;
    }
    setHp(v) {
      this._hp = v;
      this.refresh();
    }
    setMp(v) {
      this._mp = v;
      this.refresh();
    }
    setTp(v) {
      this._tp = v;
      this.refresh();
    }
    gainHp(v) {
      this._hp += v;
      this.refresh();
    }
    refresh() {
      this.refreshed++;
      this._hp = Math.max(0, Math.min(this._hp, this.mhp));
      this._mp = Math.max(0, Math.min(this._mp, this.mmp));
      this._tp = Math.max(0, Math.min(this._tp, this.maxTp()));
    }
  }
  class Game_Enemy {
    constructor() {
      this._hp = 200;
      this._mp = 100;
      this._tp = 0;
      this._paramBase = [200, 100, 20, 20, 20, 20, 20, 20];
      this._paramPlus = [0, 0, 0, 0, 0, 0, 0, 0];
      this.refreshed = 0;
    }
    get hp() {
      return this._hp;
    }
    get mp() {
      return this._mp;
    }
    get tp() {
      return this._tp;
    }
    get mhp() {
      return this.param(0);
    }
    get mmp() {
      return this.param(1);
    }
    maxTp() {
      return 100;
    }
    param(i) {
      return this._paramBase[i] + this._paramPlus[i];
    }
    addParam(i, v) {
      this._paramPlus[i] += v;
      this.refresh();
    }
    setHp(v) {
      this._hp = v;
      this.refresh();
    }
    setMp(v) {
      this._mp = v;
      this.refresh();
    }
    setTp(v) {
      this._tp = v;
      this.refresh();
    }
    refresh() {
      this.refreshed++;
      this._hp = Math.max(0, Math.min(this._hp, this.mhp));
      this._mp = Math.max(0, Math.min(this._mp, this.mmp));
      this._tp = Math.max(0, Math.min(this._tp, this.maxTp()));
    }
  }
  const actor = new Game_Actor(1);
  const actor2 = new Game_Actor(2);
  const enemy = new Game_Enemy();
  let troopMembers = [];
  const game = {
    JSON,
    console,
    Game_Actor,
    Game_Enemy,
    Game_Party: {
      prototype: {
        gainItem() {},
        gainGold() {},
      },
    },
    Game_Variables: { prototype: { setValue() {} } },
    Game_Switches: { prototype: { setValue() {} } },
    Game_Timer: { prototype: { update() {}, start() {}, stop() {} } },
    DataManager: { extractSaveContents() {} },
    $gameSystem: {},
    $dataActors: [null, { id: 1, name: "主角" }, { id: 2, name: "同伴" }],
    $dataItems: [null],
    $dataWeapons: [null],
    $dataArmors: [null],
    $dataStates: [null],
    $dataSystem: { switches: [""], variables: [""] },
    $gameActors: {
      _data: [null, actor, actor2],
      actor(id) {
        return this._data[id] || null;
      },
    },
    $gameTroop: {
      members: () => troopMembers,
    },
    $gameParty: {
      numItems: () => 0,
      gainItem() {},
      gold: () => 0,
      gainGold() {},
      maxGold: () => 99999999,
      maxItems: () => 99,
    },
    $gameVariables: { _data: [], value: () => 0, setValue() {} },
    $gameSwitches: { value: () => false, setValue() {} },
  };
  return {
    game,
    actor,
    actor2,
    enemy,
    setEnemies: (list) => {
      troopMembers = list;
    },
  };
}

function testValueLocks() {
  const mock = makeValueLockGame();
  const { game, actor, enemy, setEnemies } = mock;
  const store = new Map();
  const storage = {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
  };
  const locks = createValueLocks(game, storage);
  locks.install();

  locks.set({ kind: "actor_hp", actorId: 1 }, 50);
  assert.equal(actor.hp, 50);
  actor.setHp(10);
  assert.equal(actor.hp, 50, "setHp hook reapplies HP lock");
  actor.gainHp(-20);
  assert.equal(actor.hp, 50, "gainHp hook reapplies HP lock");
  locks.set({ kind: "actor_mp", actorId: 1 }, 25);
  assert.equal(actor.mp, 25);
  locks.set({ kind: "actor_tp", actorId: 1 }, 70);
  assert.equal(actor.tp, 70);
  locks.set({ kind: "actor_hp", actorId: 1 }, 9999);
  assert.equal(actor.hp, actor.mhp, "HP clamped to max HP");

  locks.set({ kind: "actor_level", actorId: 1 }, 5);
  assert.equal(actor.level, 5);
  assert.equal(actor.currentExp(), 500);
  actor.changeExp(0, false);
  assert.equal(actor.level, 5, "level hook restores level");
  locks.set({ kind: "actor_exp", actorId: 1 }, 250);
  locks.reconcile();
  assert.equal(actor.currentExp(), 500, "level lock wins over exp lock");
  locks.remove({ kind: "actor_level", actorId: 1 });
  locks.reconcile();
  assert.equal(actor.currentExp(), 250);

  locks.set({ kind: "actor_param", actorId: 1, paramId: 2 }, 999);
  assert.equal(actor.param(2), 999);
  actor.addParam(2, -500);
  assert.equal(actor.param(2), 999, "param hook restores target");
  locks.set({ kind: "actor_param", actorId: 1, paramId: 0 }, 300);
  assert.equal(actor.mhp, 300);
  locks.reconcile();
  assert.equal(actor.hp, 300, "max HP applied before current HP clamps");

  const labels = locks.list().map((row) => row.label);
  assert.ok(labels.some((l) => l.includes("主角") && l.includes("HP")));
  assert.ok(labels.some((l) => l.includes("ATK")));

  // Enemy locks sleep outside battle and apply in battle
  assert.throws(() => locks.set({ kind: "enemy_hp", slot: 1 }, 77), /Enemy slot unavailable/);
  setEnemies([enemy]);
  locks.set({ kind: "enemy_hp", slot: 1 }, 77);
  assert.equal(enemy.hp, 77);
  enemy.setHp(5);
  assert.equal(enemy.hp, 77);
  locks.set({ kind: "enemy_param", slot: 1, paramId: 0 }, 500);
  assert.equal(enemy.mhp, 500);
  locks.reconcile();
  assert.equal(enemy.hp, 77);
  setEnemies([]);
  locks.reconcile();
  const enemyLockRows = locks.list().filter((r) => String(r.target.kind).startsWith("enemy_"));
  assert.ok(enemyLockRows.every((r) => r.dormant === true));
  setEnemies([enemy]);
  enemy._hp = 10;
  locks.reconcile();
  assert.equal(enemy.hp, 77);

  // Persistence v2 roundtrip & v1 compatibility
  const persisted = JSON.parse(storage.getItem("locks-and-favorites-v1"));
  assert.equal(persisted.version, 2);
  assert.ok(persisted.entries.some((e) => e.target.kind === "actor_param"));
  const locks2 = createValueLocks(game, storage);
  assert.ok(locks2.list().some((r) => r.target.kind === "actor_hp"));
  const oldStore = {
    getItem: () =>
      JSON.stringify({
        version: 1,
        entries: [{ target: { kind: "gold" }, value: 12345, locked: true, favorite: false, enabled: true }],
      }),
    setItem() {},
  };
  const oldLocks = createValueLocks(game, oldStore);
  assert.equal(oldLocks.list()[0].value, 12345);

  // remove / favorites basics
  locks.remove({ kind: "actor_exp", actorId: 1 });
  locks.remove({ kind: "actor_param", actorId: 1, paramId: 2 });
  assert.ok(!locks.list().some((r) => r.target.kind === "actor_param" && r.target.paramId === 2));
  locks.dispose();
  console.log("[4] ValueLocks actor/enemy HP/MP/TP/level/EXP/params + hooks/persistence OK");
}

function testDatabaseOverrides() {
  const clone = (v) => JSON.parse(JSON.stringify(v));
  const refreshed = { actor: 0, enemy: 0 };
  const game = {
    JSON,
    console,
    $dataActors: [null, { id: 1, name: "主角", nickname: "", profile: "", classId: 1, initialLevel: 1, maxLevel: 99, characterName: "", characterIndex: 0, faceName: "", faceIndex: 0, equips: [1], traits: [] }],
    $dataClasses: [null, { id: 1, name: "战士", params: [[1, 2], [1, 2], [1, 2], [1, 2], [1, 2], [1, 2], [1, 2], [1, 2]], expParams: [30, 20, 30, 30], learnings: [], traits: [] }],
    $dataSkills: [null, { id: 1, name: "技能", description: "", mpCost: 5, tpCost: 0, successRate: 100, repeats: 1, speed: 0, tpGain: 0, scope: 1, hitType: 0, stypeId: 1, occasion: 0, animationId: 0, damage: { type: 0, elementId: 0, formula: "0", variance: 20, critical: false }, effects: [], message1: "", message2: "" }],
    $dataItems: [null, { id: 1, name: "药水", description: "恢复", iconIndex: 176, price: 50, consumable: true, scope: 7, occasion: 0, animationId: 0, damage: { type: 0, elementId: 0, formula: "0", variance: 20, critical: false }, effects: [], traits: [], pluginCustom: { keep: true } }],
    $dataWeapons: [null, { id: 1, name: "短剑", description: "", iconIndex: 1, price: 100, animationId: 0, params: [0, 0, 10, 0, 0, 0, 0, 0], damage: { type: 0, elementId: 0, formula: "0", variance: 20, critical: false }, effects: [], traits: [] }],
    $dataArmors: [null, { id: 1, name: "布衣", description: "", iconIndex: 1, price: 80, etypeId: 1, params: [0, 0, 0, 5, 0, 0, 0, 0], effects: [], traits: [] }],
    $dataStates: [null, { id: 1, name: "中毒", iconIndex: 1, restriction: 0, priority: 50, removeAtBattleEnd: false, removeByDamage: false, removeByWalking: false, removeByRestriction: false, minTurns: 1, maxTurns: 1, stepsToRemove: 100, message1: "", message2: "", message3: "", message4: "", motion: 0, overlay: 0, effects: [], traits: [] }],
    $dataEnemies: [null, { id: 1, name: "史莱姆", params: [100, 50, 10, 5, 5, 5, 5, 5], exp: 10, gold: 10, actions: [], traits: [], dropItems: [] }],
    $dataTroops: [null, { id: 1, name: "敌群", members: [], pages: [{ conditions: {}, span: 0, list: [] }] }],
    $dataCommonEvents: [null, { id: 1, name: "公共事件", trigger: 0, switchId: 0, list: [] }],
    $dataAnimations: [null, { id: 1, name: "动画", frames: [], timings: [] }],
    $dataTilesets: [null, { id: 1, name: "图块", tilesetNames: [] }],
    $dataSystem: { gameTitle: "测试游戏", currencyUnit: "G", elements: [null, "物理"], switches: [""], variables: [""] },
    $gameActors: { _data: [null, { _classId: 1, actorId: () => 1, refresh() { refreshed.actor++; } }] },
    $gameTroop: { members: () => [{ enemyId: () => 1, refresh() { refreshed.enemy++; } }] },
    DataManager: {
      makeSaveContents() {
        return { system: { _playtime: 1 } };
      },
      extractSaveContents(contents) {
        this.extracted = contents;
      },
      setupNewGame() {
        this.setupCalled = true;
      },
    },
  };
  const db = createDatabaseOverrides(game);
  db.install();
  assert.equal(typeof db.readRaw, "function");

  // Structured new tables
  db.apply("actor", 1, { name: "勇者", initialLevel: 5, equips: [1, 0], maxLevel: 50 });
  assert.equal(game.$dataActors[1].name, "勇者");
  assert.equal(game.$dataActors[1].initialLevel, 5);
  db.apply("item", 1, { name: "高级药水", price: 500, effects: [{ code: 11, dataId: 0, value1: 100, value2: 0 }] });
  assert.equal(game.$dataItems[1].name, "高级药水");
  db.apply("weapon", 1, { price: 999, params: [0, 0, 99, 0, 0, 0, 0, 0] });
  assert.equal(game.$dataWeapons[1].params[2], 99);
  db.apply("armor", 1, { name: "皮衣", etypeId: 2 });
  assert.equal(game.$dataArmors[1].name, "皮衣");
  db.apply("state", 1, { name: "剧毒", removeAtBattleEnd: true, priority: 80 });
  assert.equal(game.$dataStates[1].name, "剧毒");
  db.apply("commonEvent", 1, { name: "新公共事件", trigger: 1, switchId: 3 });
  assert.equal(game.$dataCommonEvents[1].name, "新公共事件");
  assert.ok(refreshed.actor > 0);
  assert.throws(() => db.apply("item", 1, { price: "bad" }), /Number must be/);
  assert.throws(() => db.apply("item", 1, { notAField: 1 }), /Field cannot be edited/);
  assert.equal(db.list("actor")[0].edited, true);
  db.reset("actor", 1);
  assert.equal(game.$dataActors[1].name, "主角");
  assert.equal(db.list("actor")[0].edited, false);

  // Raw JSON editor, unknown plugin fields preserved / editable / resettable
  const rawBefore = db.readRaw("item", 1);
  assert.deepEqual(rawBefore.pluginCustom, { keep: true });
  rawBefore.name = "原始名称";
  rawBefore.pluginCustom.extra = 42;
  db.applyRaw("item", 1, rawBefore);
  assert.equal(game.$dataItems[1].name, "原始名称");
  assert.equal(game.$dataItems[1].pluginCustom.extra, 42);
  assert.equal(db.isRawEdited("item", 1), true);
  assert.throws(() => db.applyRaw("item", 1, JSON.parse('{"__proto__":{"x":1}}')), /Unsafe edit key/);
  assert.throws(() => db.applyRaw("item", 1, []), /JSON object/);
  db.applyRaw("system", 0, { ...db.readRaw("system", 0), gameTitle: "原始系统" });
  assert.equal(game.$dataSystem.gameTitle, "原始系统");
  db.resetRaw("system", 0);
  assert.equal(game.$dataSystem.gameTitle, "测试游戏");
  db.resetRaw("item", 1);
  // structured edits are separate and still active until reset/resetAll
  assert.equal(game.$dataItems[1].name, "高级药水");
  assert.equal("extra" in game.$dataItems[1].pluginCustom, false);

  // Save payload version 2 with structured + raw overrides, v1 compatibility
  db.apply("item", 1, { name: "存档道具" });
  const rawWeapon = db.readRaw("weapon", 1);
  rawWeapon.name = "存档武器";
  db.applyRaw("weapon", 1, rawWeapon);
  const saved = game.DataManager.makeSaveContents().cheatDatabaseOverrides;
  assert.equal(saved.version, 2);
  assert.ok(saved.entries.length >= 1);
  assert.ok(saved.entries.some((e) => e.kind === "item" && e.id === 1));
  assert.equal(saved.rawEntries.length, 1);
  assert.equal(saved.rawEntries[0].kind, "weapon");
  db.resetAll();
  assert.equal(game.$dataItems[1].name, "药水");
  assert.equal(game.$dataWeapons[1].name, "短剑");
  game.DataManager.extractSaveContents({ cheatDatabaseOverrides: saved });
  assert.equal(game.$dataItems[1].name, "存档道具");
  assert.equal(game.$dataWeapons[1].name, "存档武器");
  const v1 = { version: 1, entries: [{ kind: "item", id: 1, patch: { name: "旧版存档" } }] };
  db.resetAll();
  game.DataManager.extractSaveContents({ cheatDatabaseOverrides: v1 });
  assert.equal(game.$dataItems[1].name, "旧版存档");
  db.resetAll();
  assert.equal(game.$dataItems[1].name, "药水");
  console.log("[5] Database structured/raw overrides + save v1/v2 compatibility OK");
}

function testPanelRegistration() {
  const components = new Set();
  for (const group of NAV_GROUPS) {
    for (const item of group.items) {
      if (item.component) components.add(item.component);
      for (const child of item.children || []) components.add(child.component);
    }
  }
  for (const required of [
    "recollection-panel",
    "save-backup-panel",
    "value-locks-panel",
    "extra-database-panel",
    "raw-database-panel",
  ]) {
    assert.ok(components.has(required), "missing nav component " + required);
  }
  const catalog = createFeatureCatalog({}, {});
  const ids = new Set(catalog.map((row) => row.id));
  for (const required of ["recollection", "save-backups", "value-locks", "database-extra", "raw-database"]) {
    assert.ok(ids.has(required), "missing feature catalog " + required);
  }
  console.log("[6] Navigation / feature catalog registration OK");
}

// 面板文案本地化的两条硬约束：中文必须全部走 L()，且每个 key 都要有英文且占位符一致
const CHEAT_ROOT = "../../backend/cheat/bundled/cheat/";
const LOCALIZED_FILES = [
  "panels/ExtraDatabasePanel.js",
  "panels/RawDatabasePanel.js",
  "panels/RecollectionPanel.js",
  "panels/SaveBackupPanel.js",
  "panels/ValueLocksPanel.js",
  "js/runtime/EventActivation.js",
  "js/runtime/RecollectionHelper.js",
  "js/runtime/SaveBackupManager.js",
  "js/runtime/ValueLocks.js",
];
const CJK = /[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff]/;

function stripComments(src) {
  return src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
}

function stringLiterals(src) {
  const out = [];
  const re = /(["'`])((?:\\.|(?!\1)[\s\S])*?)\1/g;
  for (let m = re.exec(src); m; m = re.exec(src)) {
    out.push({ quote: m[1], text: m[2], before: src.slice(0, m.index).replace(/\s+$/, "") });
  }
  return out;
}

// 面板里用 `// i18n-skip` 注释标注「不是界面文案、不该包 L()」的串：画廊/回想一类是
// 游戏文本匹配关键词，备份 note 会落盘进 manifest.json。这里把带标记那一行的字面量
// 收进白名单，免得测试里再维护一份硬编码清单（会和源码漂移）。
function skippedLiterals(src) {
  const out = new Set();
  for (const line of src.split("\n")) {
    if (!line.includes("i18n-skip")) continue;
    for (const { text } of stringLiterals(line)) if (CJK.test(text)) out.add(text);
  }
  return out;
}

// Vue 模板整块：块内 {{ L('…') }} 的 key 计入翻译表，剔除后仍有中文才算漏网
function templateInner(text) {
  const inner = [];
  const rest = text.replace(/\bL\(\s*(["'])((?:\\.|(?!\1)[\s\S])*?)\1/g, (_, __, key) => {
    inner.push(key);
    return " ";
  });
  const left = rest.replace(/<[^>]*>/g, " ").replace(/\{\{[^{}]*\}\}/g, " ");
  const hit = left.match(/[^<>{}]*[\u3400-\u9fff\u3040-\u30ff][^<>{}]*/);
  return { inner, leaked: hit ? hit[0].trim() : "" };
}

function placeholders(text) {
  return new Set([...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]));
}

function sameSet(a, b) {
  return a.size === b.size && [...a].every((x) => b.has(x));
}

async function testPanelLocalization() {
  const { EN_TABLE } = await import(`${CHEAT_ROOT}js/runtime/I18n.en.js`);
  assert.ok(EN_TABLE && Object.keys(EN_TABLE).length > 200, "EN_TABLE 条目过少");
  // 上面从源码文本抽 key，`\n` 还是反斜杠加 n 两个字符；EN_TABLE 的 key 已经求值成真换行。
  // 统一折算回源码文本形态再比，否则带换行的确认弹窗会既「缺译」又「多余」。
  // shortcut: 只还原 \n；若以后出现 \" 或 \\ 转义，就改用 AST 求值字符串字面量。
  const table = new Map(Object.entries(EN_TABLE).map(([k, v]) => [k.replace(/\n/g, "\\n"), v]));
  const used = new Map();
  const unwrapped = [];
  for (const rel of LOCALIZED_FILES) {
    const raw = fs.readFileSync(new URL(CHEAT_ROOT + rel, import.meta.url), "utf8");
    const skip = skippedLiterals(raw);
    for (const { quote, text, before } of stringLiterals(stripComments(raw))) {
      if (!CJK.test(text)) continue;
      if (before.endsWith("L(")) {
        used.set(text, rel);
        continue;
      }
      if (skip.has(text)) continue;
      if (quote === "`" && /<\/|[{}]/.test(text)) {
        const { inner, leaked } = templateInner(text);
        for (const key of inner) used.set(key, rel);
        if (leaked) unwrapped.push(`${rel}: 模板内「${leaked.slice(0, 40)}」`);
        continue;
      }
      unwrapped.push(`${rel}: ${text.slice(0, 40)}`);
    }
  }
  assert.deepEqual(unwrapped, [], `未包 L() 的中文: ${unwrapped.slice(0, 5).join(" | ")}`);
  const missing = [...used.keys()].filter((k) => !table.has(k));
  assert.deepEqual(missing, [], `EN_TABLE 缺 ${missing.length} 条, 例如 ${missing.slice(0, 3).join(" | ")}`);
  // 运行时 L() 拿到的是求值后的字符串，所以再按求值形态确认一遍真能命中英文。
  // 用 in 而不是真值判断：量词「个」的英文刻意是空串
  const evalKey = (k) => k.replace(/\\n/g, "\n"); // 源码文本里的 \n 转义还原成运行时字符串
  const runtimeMiss = [...used.keys()].filter((k) => !(evalKey(k) in EN_TABLE));
  assert.deepEqual(runtimeMiss, [], `运行时命不中英文: ${runtimeMiss.length} 条, 例如 ${runtimeMiss.slice(0, 2).join(" | ")}`);
  const bad = [];
  for (const [key, en] of table.entries()) {
    if (!sameSet(placeholders(key), placeholders(en))) bad.push(key.slice(0, 40));
  }
  assert.deepEqual(bad, [], `占位符不一致: ${bad.slice(0, 5).join(" | ")}`);
  const unused = [...table.keys()].filter((k) => !used.has(k));
  assert.deepEqual(unused, [], `EN_TABLE 有 ${unused.length} 条源码里没用到的 key: ${unused.slice(0, 3).join(" | ")}`);
  // zh 下必须逐字返回原文（默认行为不能变），切到 en 后必须真的出英文
  const zhLeak = [...used.keys()].filter((k) => L(evalKey(k)) !== evalKey(k));
  assert.deepEqual(zhLeak, [], `中文模式被改写: ${zhLeak.slice(0, 3).join(" | ")}`);
  setLocale("en", { persist: false });
  try {
    const notEn = [...used.keys()].filter((k) => CJK.test(L(evalKey(k))));
    assert.deepEqual(notEn, [], `英文模式仍出中文: ${notEn.slice(0, 3).join(" | ")}`);
  } finally {
    setLocale("zh-CN", { persist: false });
  }
  console.log(`[7] 面板文案本地化 OK（${used.size} 个 key 全有英文，占位符一致，zh/en 双语实测通过）`);
}

testRecollectionHelpers();
testEventActivation();
testMapRecollectionBatch();
testSaveBackupManager();
testValueLocks();
testDatabaseOverrides();
testPanelRegistration();
await testPanelLocalization();
console.log("\n=== CHEAT ENHANCEMENT JS TESTS PASSED ===");
