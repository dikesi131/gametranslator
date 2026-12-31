// @ts-check
/**
 * Translator enhancement: read-only helpers for scanning RPG Maker MV/MZ map
 * events, extracting page conditions and summarizing event commands.
 * No DOM or game mutation happens here; EventActivation handles execution.
 */

import { L } from "./I18n.js";

export const DEFAULT_RECOLLECTION_KEYWORDS = [
  // 关键词用来匹配游戏事件名/文本，属于匹配串而不是界面文案，不参与翻译
  "回想", "回顧", "cg", "h", "シーン", "画廊", "ギャラリー", // i18n-skip 关键词匹配串
  "recollection", "gallery", "unlock", "おまけ", "エクストラ", "extra", // i18n-skip 关键词匹配串
];

function triggerLabels() {
  return {
    0: L("确认键"),
    1: L("玩家接触"),
    2: L("事件接触"),
    3: L("自动执行"),
    4: L("并行处理"),
  };
}

export function parseKeywords(value) {
  const raw = Array.isArray(value) ? value.join(",") : String(value || "");
  const items = raw
    .split(/[,，\n]/)
    .map((s) => s.trim())
    .filter(Boolean);
  return items.length ? Array.from(new Set(items)) : DEFAULT_RECOLLECTION_KEYWORDS.slice();
}

export function formatKeywords(keywords) {
  return (keywords || DEFAULT_RECOLLECTION_KEYWORDS).join(", ");
}

export function matchedKeywords(text, keywords) {
  const haystack = String(text || "").toLowerCase();
  if (!haystack) return [];
  const list = keywords || DEFAULT_RECOLLECTION_KEYWORDS;
  return list.filter((kw) => {
    const needle = String(kw || "").trim().toLowerCase();
    return needle && haystack.includes(needle);
  });
}

function pushUnique(list, value) {
  if (value !== undefined && value !== null && value !== "" && !list.includes(value)) {
    list.push(value);
  }
}

/**
 * Summarize an event command list without executing anything.
 * @param {any[]} list
 */
export function summarizeCommands(list) {
  const commands = Array.isArray(list) ? list : [];
  const summary = {
    count: Math.max(0, commands.length - 1),
    types: [],
    texts: [],
    pictures: [],
    commonEvents: [],
    switches: [],
    variables: [],
    selfSwitches: [],
    transfers: [],
    pluginCommands: [],
    scripts: [],
    risky: false,
    hasTransfer: false,
    hasBattle: false,
    hasShop: false,
    searchParts: [],
  };
  let lastText = "";
  for (const command of commands) {
    if (!command || typeof command !== "object") continue;
    const code = Number(command.code || 0);
    const p = Array.isArray(command.parameters) ? command.parameters : [];
    if (code === 101) {
      pushUnique(summary.types, "text");
      lastText = String(p[4] || "");
      if (lastText) {
        pushUnique(summary.texts, lastText);
        summary.searchParts.push(lastText);
      }
    } else if (code === 401) {
      const line = String(p[0] || "");
      if (line) {
        if (summary.texts.length && lastText === summary.texts[summary.texts.length - 1]) {
          summary.texts[summary.texts.length - 1] += "\n" + line;
        } else {
          summary.texts.push(line);
        }
        lastText = summary.texts[summary.texts.length - 1];
        summary.searchParts.push(line);
      }
      pushUnique(summary.types, "text");
    } else if (code === 102 || code === 402) {
      pushUnique(summary.types, "choice");
      if (code === 102) summary.searchParts.push(String(p[0] || ""));
      if (code === 402) summary.searchParts.push(String(p[1] || ""));
    } else if (code === 231) {
      const picture = String(p[1] || "");
      pushUnique(summary.types, "picture");
      if (picture) {
        pushUnique(summary.pictures, picture);
        summary.searchParts.push(picture);
      }
    } else if (code === 117) {
      const id = Number(p[0] || 0);
      pushUnique(summary.types, "commonEvent");
      if (id > 0) pushUnique(summary.commonEvents, id);
    } else if (code === 121) {
      pushUnique(summary.types, "switch");
      const start = Number(p[0] || 0);
      const end = Number(p[1] || start);
      if (start > 0) {
        for (let i = start; i <= Math.min(end, start + 200); i++) pushUnique(summary.switches, i);
      }
    } else if (code === 122) {
      pushUnique(summary.types, "variable");
      const start = Number(p[0] || 0);
      const end = Number(p[1] || start);
      if (start > 0) {
        for (let i = start; i <= Math.min(end, start + 200); i++) pushUnique(summary.variables, i);
      }
    } else if (code === 123) {
      pushUnique(summary.types, "selfSwitch");
      pushUnique(summary.selfSwitches, String(p[0] || "A"));
    } else if (code === 201) {
      pushUnique(summary.types, "transfer");
      summary.hasTransfer = true;
      const mapId = Number(p[1] || 0);
      if (mapId > 0) pushUnique(summary.transfers, mapId);
    } else if (code === 301 || code === 601 || code === 602 || code === 603) {
      pushUnique(summary.types, "battle");
      summary.hasBattle = true;
    } else if (code === 302 || code === 605) {
      pushUnique(summary.types, "shop");
      summary.hasShop = true;
    } else if (code === 355 || code === 655) {
      pushUnique(summary.types, "script");
      summary.risky = true;
      const line = String(p[0] || "");
      if (line) {
        pushUnique(summary.scripts, line.slice(0, 300));
        summary.searchParts.push(line.slice(0, 300));
      }
    } else if (code === 356 || code === 357) {
      pushUnique(summary.types, "plugin");
      summary.risky = true;
      const name = String(p[0] || "");
      if (name) {
        pushUnique(summary.pluginCommands, name);
        summary.searchParts.push(name);
      }
      const args = Array.isArray(p) ? p.slice(1).join(" ") : "";
      if (args) summary.searchParts.push(String(args).slice(0, 300));
    }
  }
  summary.risky = summary.risky || false;
  return summary;
}

function safeValue(fn, fallback) {
  try {
    const value = fn();
    return value === undefined ? fallback : value;
  } catch (error) {
    return fallback;
  }
}

function switchName(game, id) {
  const names = game.$dataSystem && game.$dataSystem.switches;
  const raw = names && names[id];
  return raw ? String(raw) : L("开关 #{id}", { id: id });
}

function variableName(game, id) {
  const names = game.$dataSystem && game.$dataSystem.variables;
  const raw = names && names[id];
  return raw ? String(raw) : L("变量 #{id}", { id: id });
}

/**
 * Return page condition rows with current values from the live game.
 */
export function describeConditions(game, mapId, eventId, page) {
  const c = (page && page.conditions) || {};
  const rows = [];
  if (c.switch1Valid) {
    const id = Number(c.switch1Id || 0);
    const current = safeValue(() => !!game.$gameSwitches.value(id), false);
    rows.push({
      kind: "switch",
      id,
      name: switchName(game, id),
      required: true,
      current,
      met: current === true,
      auto: true,
    });
  }
  if (c.switch2Valid) {
    const id = Number(c.switch2Id || 0);
    const current = safeValue(() => !!game.$gameSwitches.value(id), false);
    rows.push({
      kind: "switch",
      id,
      name: switchName(game, id),
      required: true,
      current,
      met: current === true,
      auto: true,
    });
  }
  if (c.variableValid) {
    const id = Number(c.variableId || 0);
    const required = Number(c.variableValue || 0);
    const current = Number(safeValue(() => game.$gameVariables.value(id), 0));
    rows.push({
      kind: "variable",
      id,
      name: variableName(game, id),
      required,
      current,
      met: current >= required,
      auto: true,
    });
  }
  if (c.selfSwitchValid) {
    const ch = String(c.selfSwitchCh || "A");
    const key = [Number(mapId), Number(eventId), ch];
    const current = safeValue(
      () => game.$gameSelfSwitches && game.$gameSelfSwitches.value(key) === true,
      false,
    );
    rows.push({
      kind: "selfSwitch",
      id: ch,
      name: L("局部开关 {ch}", { ch: ch }),
      required: true,
      current,
      met: current === true,
      auto: true,
      key,
    });
  }
  if (c.itemValid) {
    const id = Number(c.itemId || 0);
    const item = game.$dataItems && game.$dataItems[id];
    const current = safeValue(
      () => !!(item && game.$gameParty && game.$gameParty.hasItem(item)),
      false,
    );
    rows.push({
      kind: "item",
      id,
      name: (item && item.name) || L("道具 #{id}", { id: id }),
      required: true,
      current,
      met: current === true,
      auto: false,
    });
  }
  if (c.actorValid) {
    const id = Number(c.actorId || 0);
    const current = safeValue(() => {
      if (!game.$gameParty || !game.$gameParty.members) return false;
      return game.$gameParty.members().some((actor) => actor && actor.actorId && actor.actorId() === id);
    }, false);
    const actorData = game.$dataActors && game.$dataActors[id];
    rows.push({
      kind: "actor",
      id,
      name: (actorData && actorData.name) || L("角色 #{id}", { id: id }),
      required: true,
      current,
      met: current === true,
      auto: false,
    });
  }
  return rows;
}

/**
 * Summarize a data event (and optionally its live Game_Event page state).
 */
export function summarizeEvent(game, mapId, eventData, liveEvent, keywords) {
  const name = String((eventData && eventData.name) || "");
  const kwList = keywords && keywords.length ? keywords : DEFAULT_RECOLLECTION_KEYWORDS;
  const pages = ((eventData && eventData.pages) || []).map((page, index) => {
    const summary = summarizeCommands(page.list || []);
    const conditions = describeConditions(game, mapId, eventData.id, page);
    const trigger = Number(page.trigger || 0);
    const searchText = [name, ...summary.searchParts].join(" ");
    const matches = matchedKeywords(searchText, kwList);
    const unmetConditionCount = conditions.filter((c) => !c.met).length;
    return {
      index,
      trigger,
      triggerLabel: triggerLabels()[trigger] || L("触发 {trigger}", { trigger: trigger }),
      conditions,
      unlocked: unmetConditionCount === 0,
      unmetConditionCount,
      summary,
      matches,
    };
  });
  const activePageIndex =
    liveEvent && Number.isInteger(liveEvent._pageIndex) ? liveEvent._pageIndex : -1;
  const allMatches = [];
  pages.forEach((page) => page.matches.forEach((kw) => pushUnique(allMatches, kw)));
  const matchedPages = pages.filter((page) => page.matches.length > 0);
  const unlockPages = matchedPages.length ? matchedPages : pages;
  const unmetConditionCount = unlockPages.reduce(
    (total, page) => total + page.unmetConditionCount,
    0,
  );
  return {
    id: Number(eventData && eventData.id) || 0,
    name: name || L("事件 #{id}", { id: eventData && eventData.id }),
    x: Number((eventData && eventData.x) || 0),
    y: Number((eventData && eventData.y) || 0),
    pages,
    activePageIndex,
    matches: allMatches,
    likely: allMatches.length > 0,
    unlocked: unlockPages.length > 0 && unmetConditionCount === 0,
    unmetConditionCount,
    commandTypes: Array.from(new Set(pages.flatMap((p) => p.summary.types))),
    hasRiskyCommands: pages.some((p) => p.summary.risky),
    commonEvents: Array.from(new Set(pages.flatMap((p) => p.summary.commonEvents))),
  };
}

export function buildEventIndex(game, mapId, dataMap, liveMap, keywords) {
  const events = (dataMap && dataMap.events) || [];
  const out = [];
  for (const eventData of events) {
    if (!eventData || !eventData.id) continue;
    const liveEvent = safeValue(
      () => liveMap && liveMap.event && liveMap.event(eventData.id),
      null,
    );
    out.push(summarizeEvent(game, mapId, eventData, liveEvent, keywords));
  }
  return out;
}
