// @ts-check
/**
 * Translator enhancement: single-event activation, page condition completion,
 * snapshot/restore and teleport helpers. Every function takes the live game
 * window/object explicitly so it works in both overlay and pop-out windows and
 * can be unit tested with mock runtimes.
 */

import { describeConditions } from "./RecollectionHelper.js";
import { L } from "./I18n.js";

export function getCurrentMapId(game) {
  try {
    return Number(
      game.$gameMap && typeof game.$gameMap.mapId === "function"
        ? game.$gameMap.mapId()
        : 0,
    );
  } catch (error) {
    return 0;
  }
}

export function getMapEventData(game, eventId) {
  const events = game.$dataMap && game.$dataMap.events;
  if (!Array.isArray(events)) return null;
  return events[Number(eventId)] || null;
}

export function guardEventExecution(game) {
  if (!game) return L("游戏窗口不可用");
  if (!game.$gameMap || !game.$gamePlayer || !game.SceneManager) {
    return L("请先进入游戏并读取存档");
  }
  const scene = game.SceneManager._scene;
  const sceneName = scene && scene.constructor && scene.constructor.name;
  if (game.Scene_Map && !(scene instanceof game.Scene_Map) && sceneName !== "Scene_Map") {
    return L("请在地图场景中使用（不要在标题/菜单/战斗界面）");
  }
  if (!game.Scene_Map && sceneName && sceneName !== "Scene_Map") {
    return L("请在地图场景中使用");
  }
  if (
    game.SceneManager.isSceneChanging &&
    game.SceneManager.isSceneChanging()
  ) {
    return L("场景正在切换，请稍候");
  }
  if (
    game.$gameMessage &&
    typeof game.$gameMessage.isBusy === "function" &&
    game.$gameMessage.isBusy()
  ) {
    return L("当前有对话或选项正在进行");
  }
  if (
    game.$gamePlayer &&
    typeof game.$gamePlayer.isTransferring === "function" &&
    game.$gamePlayer.isTransferring()
  ) {
    return L("地图传送正在进行中");
  }
  if (
    game.$gameParty &&
    typeof game.$gameParty.inBattle === "function" &&
    game.$gameParty.inBattle()
  ) {
    return L("战斗中无法执行地图事件");
  }
  const interpreter = game.$gameMap._interpreter;
  if (interpreter && typeof interpreter.isRunning === "function" && interpreter.isRunning()) {
    return L("当前已有事件正在执行（对话/演出/选项）");
  }
  return "";
}

export function resolvePageIndex(game, eventData, liveEvent, pageIndex) {
  if (Number.isInteger(pageIndex) && pageIndex >= 0) return pageIndex;
  let idx = -1;
  if (liveEvent && Number.isInteger(liveEvent._pageIndex)) idx = liveEvent._pageIndex;
  if (
    idx < 0 &&
    liveEvent &&
    typeof liveEvent.findProperPageIndex === "function"
  ) {
    idx = liveEvent.findProperPageIndex();
  }
  if (idx < 0 && liveEvent && typeof liveEvent.refresh === "function") {
    liveEvent.refresh();
    idx = Number.isInteger(liveEvent._pageIndex) ? liveEvent._pageIndex : -1;
  }
  return idx >= 0 && eventData && idx < (eventData.pages || []).length ? idx : -1;
}

/**
 * Execute one event page through the real map interpreter.
 * No batch/queue logic exists by design.
 */
export function playEvent(game, eventId, pageIndex = null) {
  const blocked = guardEventExecution(game);
  if (blocked) throw new Error(blocked);
  const map = game.$gameMap;
  const liveEvent =
    (map.event && map.event(eventId)) ||
    (map._events && map._events[Number(eventId)]);
  if (!liveEvent) throw new Error(L("地图事件 #{eventId} 不存在", { eventId: eventId }));
  if (liveEvent._erased) throw new Error(L("地图事件 #{eventId} 已被删除", { eventId: eventId }));
  const eventData = liveEvent.event ? liveEvent.event() : getMapEventData(game, eventId);
  if (!eventData) throw new Error(L("找不到事件 #{eventId} 的数据", { eventId: eventId }));
  const idx = resolvePageIndex(game, eventData, liveEvent, pageIndex);
  if (idx < 0) {
    throw new Error(L("该事件当前没有满足出现条件的页面，请先使用「满足出现条件」"));
  }
  const page = (eventData.pages || [])[idx];
  if (!page || !Array.isArray(page.list) || page.list.length <= 1) {
    throw new Error(L("该事件页没有可执行命令"));
  }
  const trigger = Number(page.trigger || 0);
  const active = Number(liveEvent._pageIndex) === idx;
  if (active && trigger === 4) {
    const parallel = liveEvent._interpreter;
    if (parallel && typeof parallel.isRunning === "function" && parallel.isRunning()) {
      throw new Error(L("该并行事件正在运行，不重复播放（可用「满足出现条件」或稍后重试）"));
    }
  }
  const interpreter = map._interpreter;
  if (!interpreter || typeof interpreter.setup !== "function") {
    throw new Error(L("当前地图的事件解释器不可用"));
  }
  interpreter.setup(page.list, Number(eventId));
  return {
    eventId: Number(eventId),
    pageIndex: idx,
    trigger,
    commands: page.list.length - 1,
  };
}

export function playCommonEvent(game, commonEventId) {
  const blocked = guardEventExecution(game);
  if (blocked) throw new Error(blocked);
  const events = game.$dataCommonEvents;
  const event = Array.isArray(events) ? events[Number(commonEventId)] : null;
  if (!event) throw new Error(L("公共事件 #{commonEventId} 不存在", { commonEventId: commonEventId }));
  if (!Array.isArray(event.list) || event.list.length <= 1) {
    throw new Error(L("该公共事件没有可执行命令"));
  }
  const interpreter = game.$gameMap._interpreter;
  if (!interpreter || typeof interpreter.setup !== "function") {
    throw new Error(L("当前地图的事件解释器不可用"));
  }
  interpreter.setup(event.list, 0);
  return { commonEventId: Number(commonEventId), commands: event.list.length - 1 };
}

/**
 * Apply the selected event page's conditions. Item/actor conditions are only
 * touched when explicitly allowed by options.
 */
export function satisfyEventConditions(
  game,
  mapId,
  eventId,
  pageIndex,
  options = {},
) {
  const map = game.$gameMap;
  if (!map) throw new Error(L("请先进入游戏地图"));
  const currentMapId = getCurrentMapId(game);
  if (Number(mapId) !== currentMapId) {
    throw new Error(L("只能为当前地图的事件补齐条件，请先传送到该地图"));
  }
  const liveEvent =
    (map.event && map.event(eventId)) ||
    (map._events && map._events[Number(eventId)]);
  const eventData =
    (liveEvent && liveEvent.event && liveEvent.event()) ||
    getMapEventData(game, eventId);
  if (!eventData) throw new Error(L("找不到事件 #{eventId} 的数据", { eventId: eventId }));
  const idx = resolvePageIndex(game, eventData, liveEvent, pageIndex);
  if (idx < 0) throw new Error(L("请选择有效的事件页"));
  const page = (eventData.pages || [])[idx];
  if (!page) throw new Error(L("事件页不存在"));
  const rows = describeConditions(game, currentMapId, Number(eventId), page);
  const snapshot = {
    mapId: currentMapId,
    eventId: Number(eventId),
    pageIndex: idx,
    switches: [],
    variables: [],
    selfSwitches: [],
    items: [],
    actors: [],
  };
  const applied = [];
  const skipped = [];
  for (const row of rows) {
    if (row.met) continue;
    if (row.kind === "switch") {
      const old = !!game.$gameSwitches.value(row.id);
      snapshot.switches.push({ id: row.id, old });
      game.$gameSwitches.setValue(row.id, true);
      applied.push(L("{name} → 开", { name: row.name }));
    } else if (row.kind === "variable") {
      const old = game.$gameVariables.value(row.id);
      snapshot.variables.push({ id: row.id, old });
      game.$gameVariables.setValue(row.id, row.required);
      applied.push(`${row.name} → ${row.required}`);
    } else if (row.kind === "selfSwitch") {
      const key = row.key;
      const old = !!game.$gameSelfSwitches.value(key);
      snapshot.selfSwitches.push({ key: key.slice(), old });
      game.$gameSelfSwitches.setValue(key, true);
      applied.push(L("{name} → 开", { name: row.name }));
    } else if (row.kind === "item") {
      if (!options.allowItems) {
        skipped.push(L("{name}（需要道具，未自动给予）", { name: row.name }));
        continue;
      }
      const item = game.$dataItems && game.$dataItems[row.id];
      if (!item) {
        skipped.push(L("{name}（道具数据不存在）", { name: row.name }));
        continue;
      }
      game.$gameParty.gainItem(item, 1);
      snapshot.items.push({ id: row.id, delta: 1 });
      applied.push(L("获得道具：{name}", { name: row.name }));
    } else if (row.kind === "actor") {
      if (!options.allowActors) {
        skipped.push(L("{name}（需要角色在队，未自动加入）", { name: row.name }));
        continue;
      }
      const actorData = game.$dataActors && game.$dataActors[row.id];
      if (!actorData) {
        skipped.push(L("{name}（角色数据不存在）", { name: row.name }));
        continue;
      }
      game.$gameParty.addActor(row.id);
      snapshot.actors.push({ id: row.id });
      applied.push(L("加入角色：{name}", { name: row.name }));
    }
  }
  if (liveEvent && typeof liveEvent.refresh === "function") liveEvent.refresh();
  if (map.requestRefresh) map.requestRefresh();
  const hasChanges =
    snapshot.switches.length +
      snapshot.variables.length +
      snapshot.selfSwitches.length +
      snapshot.items.length +
      snapshot.actors.length >
    0;
  return { applied, skipped, snapshot: hasChanges ? snapshot : null };
}

/**
 * Apply conditions for multiple event pages on the current map with one
 * deduplicated snapshot. Events are never executed here.
 */
export function satisfyMapRecollectionConditions(game, mapId, targets, options = {}) {
  const map = game && game.$gameMap;
  if (!map) throw new Error(L("请先进入游戏地图"));
  const currentMapId = getCurrentMapId(game);
  if (Number(mapId) !== currentMapId) {
    throw new Error(L("只能为当前地图的事件补齐条件，请先传送到该地图"));
  }
  const list = Array.isArray(targets) ? targets : [];
  const snapshot = {
    mapId: currentMapId,
    eventId: 0,
    pageIndex: -1,
    batch: true,
    switches: [],
    variables: [],
    selfSwitches: [],
    items: [],
    actors: [],
  };
  const seenSwitches = new Set();
  const seenVariables = new Set();
  const seenSelfSwitches = new Set();
  const seenItems = new Set();
  const seenActors = new Set();
  const applied = [];
  const skipped = [];
  const targetEventIds = new Set();
  const modifiedEventIds = new Set();
  const touchedEvents = new Set();
  let pageCount = 0;
  let modifiedPageCount = 0;

  for (const target of list) {
    const eventId = Number(target && target.eventId);
    const pageIndex = Number(target && target.pageIndex);
    if (!eventId || !Number.isInteger(pageIndex) || pageIndex < 0) {
      skipped.push(L("无效目标：事件 #{eventId} 第 {page} 页", { eventId: eventId, page: Number.isNaN(pageIndex) ? "?" : pageIndex + 1 }));
      continue;
    }
    pageCount++;
    const liveEvent =
      (map.event && map.event(eventId)) ||
      (map._events && map._events[eventId]);
    const eventData =
      (liveEvent && typeof liveEvent.event === "function" && liveEvent.event()) ||
      getMapEventData(game, eventId);
    if (!eventData) {
      skipped.push(L("事件 #{eventId} 数据不存在", { eventId: eventId }));
      continue;
    }
    targetEventIds.add(eventId);
    const page = (eventData.pages || [])[pageIndex];
    if (!page) {
      skipped.push(L("事件 #{eventId} 第 {page} 页不存在", { eventId: eventId, page: pageIndex + 1 }));
      continue;
    }
    const pageLabel = L("事件 #{eventId} 第 {page} 页：", { eventId: eventId, page: pageIndex + 1 });
    const rows = describeConditions(game, currentMapId, eventId, page);
    let changedThisPage = false;
    for (const row of rows) {
      if (row.met) continue;
      if (row.kind === "switch") {
        if (!seenSwitches.has(row.id)) {
          seenSwitches.add(row.id);
          snapshot.switches.push({
            id: row.id,
            old: !!game.$gameSwitches.value(row.id),
          });
        }
        game.$gameSwitches.setValue(row.id, true);
        applied.push(L("{pageLabel}{name} → 开", { pageLabel: pageLabel, name: row.name }));
        changedThisPage = true;
      } else if (row.kind === "variable") {
        if (!seenVariables.has(row.id)) {
          seenVariables.add(row.id);
          snapshot.variables.push({
            id: row.id,
            old: game.$gameVariables.value(row.id),
          });
        }
        game.$gameVariables.setValue(row.id, row.required);
        applied.push(`${pageLabel}${row.name} → ${row.required}`);
        changedThisPage = true;
      } else if (row.kind === "selfSwitch") {
        const key = row.key;
        const keyText = key.join(":");
        if (!seenSelfSwitches.has(keyText)) {
          seenSelfSwitches.add(keyText);
          snapshot.selfSwitches.push({
            key: key.slice(),
            old: !!game.$gameSelfSwitches.value(key),
          });
        }
        game.$gameSelfSwitches.setValue(key, true);
        applied.push(L("{pageLabel}{name} → 开", { pageLabel: pageLabel, name: row.name }));
        changedThisPage = true;
      } else if (row.kind === "item") {
        if (!options.allowItems) {
          skipped.push(L("{pageLabel}{name}（需要道具，未自动给予）", { pageLabel: pageLabel, name: row.name }));
          continue;
        }
        if (seenItems.has(row.id)) continue;
        const item = game.$dataItems && game.$dataItems[row.id];
        if (!item) {
          skipped.push(L("{pageLabel}{name}（道具数据不存在）", { pageLabel: pageLabel, name: row.name }));
          continue;
        }
        const alreadyHas =
          game.$gameParty &&
          typeof game.$gameParty.hasItem === "function" &&
          game.$gameParty.hasItem(item);
        if (alreadyHas) continue;
        seenItems.add(row.id);
        game.$gameParty.gainItem(item, 1);
        snapshot.items.push({ id: row.id, delta: 1 });
        applied.push(L("{pageLabel}获得道具：{name}", { pageLabel: pageLabel, name: row.name }));
        changedThisPage = true;
      } else if (row.kind === "actor") {
        if (!options.allowActors) {
          skipped.push(L("{pageLabel}{name}（需要角色在队，未自动加入）", { pageLabel: pageLabel, name: row.name }));
          continue;
        }
        if (seenActors.has(row.id)) continue;
        const actorData = game.$dataActors && game.$dataActors[row.id];
        if (!actorData) {
          skipped.push(L("{pageLabel}{name}（角色数据不存在）", { pageLabel: pageLabel, name: row.name }));
          continue;
        }
        const members =
          game.$gameParty && typeof game.$gameParty.members === "function"
            ? game.$gameParty.members()
            : [];
        const alreadyInParty = members.some(
          (actor) => actor && typeof actor.actorId === "function" && actor.actorId() === row.id,
        );
        if (alreadyInParty) continue;
        seenActors.add(row.id);
        game.$gameParty.addActor(row.id);
        snapshot.actors.push({ id: row.id });
        applied.push(L("{pageLabel}加入角色：{name}", { pageLabel: pageLabel, name: row.name }));
        changedThisPage = true;
      }
    }
    if (changedThisPage) {
      modifiedPageCount++;
      modifiedEventIds.add(eventId);
      if (liveEvent) touchedEvents.add(liveEvent);
    }
  }

  for (const liveEvent of touchedEvents) {
    if (liveEvent && typeof liveEvent.refresh === "function") liveEvent.refresh();
  }
  if (touchedEvents.size && map.requestRefresh) map.requestRefresh();

  const hasChanges =
    snapshot.switches.length +
      snapshot.variables.length +
      snapshot.selfSwitches.length +
      snapshot.items.length +
      snapshot.actors.length >
    0;
  return {
    applied,
    skipped,
    snapshot: hasChanges ? snapshot : null,
    targetEventCount: targetEventIds.size,
    pageCount,
    modifiedPageCount,
    modifiedEventIds: Array.from(modifiedEventIds),
  };
}

export function restoreEventSnapshot(game, snapshot) {
  if (!snapshot) throw new Error(L("没有可恢复的条件快照"));
  if (!game.$gameMap) throw new Error(L("请先进入游戏地图"));
  const restored = [];
  for (const row of snapshot.switches || []) {
    game.$gameSwitches.setValue(row.id, !!row.old);
    restored.push(L("开关 #{id}", { id: row.id }));
  }
  for (const row of snapshot.variables || []) {
    game.$gameVariables.setValue(row.id, row.old);
    restored.push(L("变量 #{id}", { id: row.id }));
  }
  for (const row of snapshot.selfSwitches || []) {
    game.$gameSelfSwitches.setValue(row.key.slice(), !!row.old);
    restored.push(L("局部开关 {map}:{event}:{ch}", { map: row.key[0], event: row.key[1], ch: row.key[2] }));
  }
  for (const row of snapshot.items || []) {
    const item = game.$dataItems && game.$dataItems[row.id];
    if (!item || !game.$gameParty) continue;
    const current = game.$gameParty.numItems(item);
    const target = Math.max(0, current - Number(row.delta || 0));
    const diff = target - current;
    if (diff > 0) game.$gameParty.gainItem(item, diff);
    else if (diff < 0) {
      if (typeof game.$gameParty.loseItem === "function") {
        game.$gameParty.loseItem(item, -diff);
      } else {
        game.$gameParty.gainItem(item, diff);
      }
    }
    restored.push(L("道具 #{id}", { id: row.id }));
  }
  for (const row of snapshot.actors || []) {
    const members = game.$gameParty && game.$gameParty.members
      ? game.$gameParty.members()
      : [];
    if (!members.some((a) => a.actorId && a.actorId() === row.id)) continue;
    if (members.length <= 1) continue;
    if (typeof game.$gameParty.removeActor === "function") {
      game.$gameParty.removeActor(row.id);
      restored.push(L("角色 #{id}", { id: row.id }));
    }
  }
  if (Number(snapshot.mapId) === getCurrentMapId(game) && game.$gameMap.events) {
    for (const event of game.$gameMap.events()) {
      if (event && typeof event.refresh === "function") event.refresh();
    }
  }
  if (game.$gameMap.requestRefresh) game.$gameMap.requestRefresh();
  return { restored, snapshot };
}

export function teleportBesideEvent(game, mapId, eventId, eventData) {
  if (!game || !game.$gamePlayer) throw new Error(L("请先进入游戏并读取存档"));
  const currentMapId = getCurrentMapId(game);
  const targetMapId = Number(mapId);
  let data = eventData;
  if (targetMapId === currentMapId && game.$dataMap && game.$dataMap.events) {
    data = game.$dataMap.events[Number(eventId)] || data;
  }
  if (!data) throw new Error(L("找不到目标事件数据"));
  let tx = Number(data.x || 0);
  let ty = Number(data.y || 0);
  if (targetMapId === currentMapId && game.$gameMap) {
    const width = Number(game.$dataMap && game.$dataMap.width) || 0;
    const height = Number(game.$dataMap && game.$dataMap.height) || 0;
    const offsets = [
      [0, 1],
      [0, -1],
      [1, 0],
      [-1, 0],
    ];
    let found = false;
    for (const [dx, dy] of offsets) {
      const nx = tx + dx;
      const ny = ty + dy;
      if (width > 0 && (nx < 0 || nx >= width || ny < 0 || ny >= height)) continue;
      if (
        game.$gameMap.events &&
        game.$gameMap.events().some((e) => e && e.pos && e.pos(nx, ny))
      ) {
        continue;
      }
      tx = nx;
      ty = ny;
      found = true;
      break;
    }
    if (!found) {
      // Fall back to event tile when no adjacent tile is available.
      tx = Number(data.x || 0);
      ty = Number(data.y || 0);
    }
  }
  const player = game.$gamePlayer;
  if (typeof player.reserveTransfer !== "function") {
    throw new Error(L("当前游戏不支持传送"));
  }
  player.reserveTransfer(targetMapId, tx, ty, 0, 0);
  return { mapId: targetMapId, x: tx, y: ty };
}

export function teleportToMap(game, mapId, mapData) {
  if (!game || !game.$gamePlayer) throw new Error(L("请先进入游戏并读取存档"));
  const width = Number(mapData && mapData.width) || 13;
  const height = Number(mapData && mapData.height) || 13;
  const x = Math.floor(width / 2);
  const y = Math.floor(height / 2);
  game.$gamePlayer.reserveTransfer(Number(mapId), x, y, 0, 0);
  return { mapId: Number(mapId), x, y };
}
