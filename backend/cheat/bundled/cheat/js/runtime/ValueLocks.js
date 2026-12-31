import { L } from "./I18n.js";

const KINDS = [
  "item",
  "weapon",
  "armor",
  "gold",
  "variable",
  "switch",
  "state",
  "timer",
  "actor_hp",
  "actor_mp",
  "actor_tp",
  "actor_level",
  "actor_exp",
  "actor_param",
  "enemy_hp",
  "enemy_mp",
  "enemy_tp",
  "enemy_param",
];
const ACTOR_BASE_KINDS = [
  "actor_hp",
  "actor_mp",
  "actor_tp",
  "actor_level",
  "actor_exp",
];
const ENEMY_BASE_KINDS = ["enemy_hp", "enemy_mp", "enemy_tp"];
const ACTOR_KINDS = [...ACTOR_BASE_KINDS, "actor_param", "state"];
const ENEMY_KINDS = [...ENEMY_BASE_KINDS, "enemy_param"];
const PARAM_KINDS = ["actor_param", "enemy_param"];
const PARAM_LABELS = [
  "MaxHP",
  "MaxMP",
  "ATK",
  "DEF",
  "MAT",
  "MDF",
  "AGI",
  "LUK",
];
const TABLES = {
  item: "$dataItems",
  weapon: "$dataWeapons",
  armor: "$dataArmors",
  state: "$dataStates",
};
const STORAGE_KEY = "locks-and-favorites-v1";

export function createValueLocks(game, storage) {
  const entries = new Map();
  const patches = [];
  const json = game.JSON || JSON;
  const copy = (value) => json.parse(json.stringify(value));
  let busy = false;
  let installed = false;
  let interval = null;
  let cursor = 0;
  function isActorKind(kind) {
    return ACTOR_KINDS.includes(kind);
  }
  function isEnemyKind(kind) {
    return ENEMY_KINDS.includes(kind);
  }
  function targetOf(target) {
    if (!target || !KINDS.includes(target.kind))
      throw new Error("Invalid lock kind");
    const result = { kind: target.kind };
    if (isActorKind(target.kind)) {
      if (!Number.isInteger(target.actorId) || target.actorId < 1)
        throw new Error("Invalid actor ID");
      result.actorId = target.actorId;
      if (target.kind === "state") {
        if (!Number.isInteger(target.id) || target.id < 1)
          throw new Error("Invalid target ID");
        result.id = target.id;
      }
      if (target.kind === "actor_param") {
        if (
          !Number.isInteger(target.paramId) ||
          target.paramId < 0 ||
          target.paramId > 7
        )
          throw new Error("Invalid parameter ID");
        result.paramId = target.paramId;
      }
      return result;
    }
    if (isEnemyKind(target.kind)) {
      if (!Number.isInteger(target.slot) || target.slot < 1)
        throw new Error("Invalid enemy slot");
      result.slot = target.slot;
      if (target.kind === "enemy_param") {
        if (
          !Number.isInteger(target.paramId) ||
          target.paramId < 0 ||
          target.paramId > 7
        )
          throw new Error("Invalid parameter ID");
        result.paramId = target.paramId;
      }
      return result;
    }
    if (!["gold", "timer"].includes(target.kind)) {
      if (!Number.isInteger(target.id) || target.id < 1)
        throw new Error("Invalid target ID");
      result.id = target.id;
    }
    return result;
  }
  function key(target) {
    return [
      target.kind,
      target.actorId || 0,
      target.slot || 0,
      target.id || 0,
      target.paramId !== undefined ? target.paramId : "",
    ].join(":");
  }
  function active() {
    return (
      !!game.$gameSystem &&
      !(
        game.Scene_Title &&
        game.SceneManager &&
        game.SceneManager._scene instanceof game.Scene_Title
      )
    );
  }
  function resolveActor(target) {
    if (!game.$dataActors || !game.$dataActors[target.actorId])
      throw new Error("Actor is missing");
    const actor =
      game.$gameActors && typeof game.$gameActors.actor === "function"
        ? game.$gameActors.actor(target.actorId)
        : null;
    if (!actor) throw new Error("Actor is unavailable");
    return actor;
  }
  function resolveEnemy(target) {
    const members =
      game.$gameTroop && typeof game.$gameTroop.members === "function"
        ? game.$gameTroop.members()
        : [];
    const enemy = members[Number(target.slot) - 1];
    if (!enemy) throw new Error("Enemy slot unavailable");
    return enemy;
  }
  function resolve(target) {
    const table = TABLES[target.kind] ? game[TABLES[target.kind]] : null;
    if (table && !table[target.id])
      throw new Error("Target is missing or unavailable");
    if (TABLES[target.kind] && !table)
      throw new Error("Database is unavailable");
    if (target.kind === "variable" || target.kind === "switch") {
      const names =
        game.$dataSystem &&
        game.$dataSystem[target.kind === "variable" ? "variables" : "switches"];
      if (!names || target.id >= names.length)
        throw new Error("Target ID is missing");
    }
    if (isActorKind(target.kind)) {
      return { item: null, actor: resolveActor(target), enemy: null };
    }
    if (isEnemyKind(target.kind)) {
      return { item: null, actor: null, enemy: resolveEnemy(target) };
    }
    let actor = null;
    if (target.kind === "state") {
      actor = resolveActor(target);
    }
    return { item: table && table[target.id], actor, enemy: null };
  }
  function normalized(target, value) {
    if (["switch", "state"].includes(target.kind)) {
      if (typeof value !== "boolean") throw new Error("Use a boolean value");
      return value;
    }
    if (target.kind === "timer") {
      if (
        !value ||
        !Number.isInteger(value.frames) ||
        value.frames < 0 ||
        value.frames > 2147483647 ||
        typeof value.working !== "boolean"
      )
        throw new Error("Invalid timer value");
      return { frames: value.frames, working: value.working };
    }
    if (target.kind === "variable") {
      if (
        !["number", "string", "boolean"].includes(typeof value) ||
        (typeof value === "number" && !Number.isFinite(value)) ||
        (typeof value === "string" && value.length > 8192)
      )
        throw new Error("Use a finite primitive variable value");
      return typeof value === "number" ? Math.floor(value) : value;
    }
    if (typeof value !== "number" || !Number.isFinite(value) || value < 0)
      throw new Error("Use a non-negative number");
    const intValue = Math.floor(value);
    if (["actor_hp", "actor_mp", "actor_tp", "enemy_hp", "enemy_mp", "enemy_tp"].includes(target.kind)) {
      return Math.max(0, Math.min(intValue, 999999999));
    }
    if (target.kind === "actor_level") {
      return Math.max(1, Math.min(intValue, 9999));
    }
    if (target.kind === "actor_exp") {
      return Math.max(0, Math.min(intValue, 999999999));
    }
    if (PARAM_KINDS.includes(target.kind)) {
      return Math.max(0, Math.min(intValue, 99999999));
    }
    const party = game.$gameParty;
    const max =
      target.kind === "gold"
        ? party && party.maxGold
          ? party.maxGold()
          : 99999999
        : party && party.maxItems
          ? party.maxItems(resolve(target).item)
          : 99;
    return Math.max(0, Math.min(intValue, max));
  }
  function persist() {
    if (!storage) return;
    try {
      storage.setItem(
        STORAGE_KEY,
        json.stringify({ version: 2, entries: Array.from(entries.values()) }),
      );
    } catch (error) {
      if (game.console)
        game.console.warn(
          "[Cheat] Could not save locks/favorites",
          error.message,
        );
    }
  }
  function disabled(entry, error) {
    if (!entry.enabled) return;
    entry.enabled = false;
    entry.reason = String(error.message || error);
    if (game.console)
      game.console.warn(
        "[Cheat] Disabled lock " + key(entry.target) + ": " + entry.reason,
      );
  }
  function locked(target) {
    const entry = entries.get(key(target));
    return entry && entry.locked && entry.enabled !== false ? entry : null;
  }
  function guard(action) {
    const before = busy;
    busy = true;
    try {
      return action();
    } finally {
      busy = before;
    }
  }
  function numberProp(obj, name, fallback) {
    try {
      const value = obj[name];
      const number = typeof value === "function" ? value.call(obj) : value;
      return Number.isFinite(Number(number)) ? Number(number) : fallback;
    } catch (error) {
      return fallback;
    }
  }
  function enforceBattlerValue(battler, kind, value, target) {
    if (!battler) throw new Error("Battler unavailable");
    const isHp = kind === "actor_hp" || kind === "enemy_hp";
    const isMp = kind === "actor_mp" || kind === "enemy_mp";
    const isTp = kind === "actor_tp" || kind === "enemy_tp";
    if (isHp) {
      const max = Math.max(0, numberProp(battler, "mhp", value));
      const next = Math.max(0, Math.min(value, max));
      if (numberProp(battler, "hp", -1) !== next) {
        if (typeof battler.setHp === "function") battler.setHp(next);
        else {
          battler._hp = next;
          if (typeof battler.refresh === "function") battler.refresh();
        }
      }
      return;
    }
    if (isMp) {
      const max = Math.max(0, numberProp(battler, "mmp", value));
      const next = Math.max(0, Math.min(value, max));
      if (numberProp(battler, "mp", -1) !== next) {
        if (typeof battler.setMp === "function") battler.setMp(next);
        else {
          battler._mp = next;
          if (typeof battler.refresh === "function") battler.refresh();
        }
      }
      return;
    }
    if (isTp) {
      const max = Math.max(0, numberProp(battler, "maxTp", 100));
      const next = Math.max(0, Math.min(value, max));
      if (numberProp(battler, "tp", -1) !== next) {
        if (typeof battler.setTp === "function") battler.setTp(next);
        else {
          battler._tp = next;
          if (typeof battler.refresh === "function") battler.refresh();
        }
      }
      return;
    }
    if (kind === "actor_level") {
      const maxLevel = Math.max(1, numberProp(battler, "maxLevel", 9999));
      const lv = Math.max(1, Math.min(value, maxLevel));
      const current = numberProp(battler, "level", numberProp(battler, "_level", -1));
      if (current !== lv) {
        if (
          typeof battler.changeExp === "function" &&
          typeof battler.expForLevel === "function"
        ) {
          battler.changeExp(battler.expForLevel(lv), false);
        } else {
          battler._level = lv;
          if (typeof battler.refresh === "function") battler.refresh();
        }
      }
      return;
    }
    if (kind === "actor_exp") {
      // A level lock for the same actor wins over an EXP lock.
      const levelLocked = Array.from(entries.values()).some(
        (row) =>
          row.locked &&
          row.enabled !== false &&
          row.target.kind === "actor_level" &&
          row.target.actorId === target.actorId,
      );
      if (levelLocked) return;
      let current = numberProp(battler, "currentExp", -1);
      if (current < 0) {
        if (Array.isArray(battler._exp)) {
          current = Number(battler._exp[battler._classId] || 0);
        } else if (battler._exp && typeof battler._exp === "object") {
          current = Number(battler._exp[battler._classId] || 0);
        } else {
          current = Number(battler._exp || 0);
        }
      }
      if (current !== value) {
        if (typeof battler.changeExp === "function") {
          battler.changeExp(value, false);
        } else if (Array.isArray(battler._exp)) {
          battler._exp[battler._classId] = value;
        } else if (battler._exp && typeof battler._exp === "object") {
          battler._exp[battler._classId] = value;
        } else {
          battler._exp = value;
        }
        if (typeof battler.refresh === "function") battler.refresh();
      }
      return;
    }
    if (PARAM_KINDS.includes(kind)) {
      const paramId = Number(target.paramId);
      const currentValue =
        typeof battler.param === "function" ? Number(battler.param(paramId) || 0) : 0;
      const diff = value - currentValue;
      if (diff) {
        if (typeof battler.addParam === "function") {
          battler.addParam(paramId, diff);
        } else if (battler._paramPlus) {
          battler._paramPlus[paramId] = Number(battler._paramPlus[paramId] || 0) + diff;
          if (typeof battler.refresh === "function") battler.refresh();
        }
      }
    }
  }
  function enforce(entry) {
    if (!active() || !entry.locked || !entry.enabled || busy) return;
    const target = entry.target;
    if (isEnemyKind(target.kind)) {
      const members =
        game.$gameTroop && typeof game.$gameTroop.members === "function"
          ? game.$gameTroop.members()
          : [];
      if (!members.length) return; // Enemy locks sleep outside battle.
    }
    let resolved;
    try {
      resolved = resolve(target);
    } catch (error) {
      if (isEnemyKind(target.kind)) {
        entry.reason = String(error.message || error);
        return;
      }
      disabled(entry, error);
      return;
    }
    try {
      const effective = normalized(target, entry.value);
      if (effective !== entry.value) {
        entry.value = effective;
        persist();
      }
    } catch (error) {
      if (isEnemyKind(target.kind)) {
        entry.reason = String(error.message || error);
        return;
      }
      disabled(entry, error);
      return;
    }
    try {
      guard(() => {
        const value = entry.value;
        const party = game.$gameParty;
        if (["item", "weapon", "armor"].includes(target.kind)) {
          if (!party || !party.numItems || !party.gainItem)
            throw new Error("Inventory unavailable");
          const delta = value - party.numItems(resolved.item);
          if (delta) party.gainItem(resolved.item, delta, false);
        } else if (target.kind === "gold") {
          if (!party || !party.gold || !party.gainGold)
            throw new Error("Gold unavailable");
          const delta = value - party.gold();
          if (delta) party.gainGold(delta);
        } else if (target.kind === "variable") {
          const variables = game.$gameVariables;
          if (!variables || !variables.setValue)
            throw new Error("Variables unavailable");
          const current = variables._data
            ? variables._data[target.id]
            : variables.value(target.id);
          if (current !== value) variables.setValue(target.id, value);
        } else if (target.kind === "switch") {
          const switches = game.$gameSwitches;
          if (!switches || !switches.setValue)
            throw new Error("Switches unavailable");
          if (switches.value(target.id) !== value)
            switches.setValue(target.id, value);
        } else if (target.kind === "state") {
          const actor = resolved.actor;
          if (actor.isStateAffected(target.id) !== value) {
            if (value) actor.addState(target.id);
            else actor.removeState(target.id);
          }
        } else if (target.kind === "timer") {
          if (!game.$gameTimer) throw new Error("Timer unavailable");
          game.$gameTimer._frames = value.frames;
          game.$gameTimer._working = value.working;
        } else if (isActorKind(target.kind)) {
          enforceBattlerValue(resolved.actor, target.kind, value, target);
        } else if (isEnemyKind(target.kind)) {
          enforceBattlerValue(resolved.enemy, target.kind, value, target);
        }
        entry.reason = "";
      });
    } catch (error) {
      if (isEnemyKind(target.kind)) {
        entry.reason = String(error.message || error);
      } else {
        disabled(entry, error);
      }
    }
  }
  function priority(kind) {
    if (PARAM_KINDS.includes(kind)) return 10;
    if (["actor_hp", "actor_mp", "actor_tp", "enemy_hp", "enemy_mp", "enemy_tp"].includes(kind))
      return 20;
    if (kind === "actor_level") return 30;
    if (kind === "actor_exp") return 40;
    return 15;
  }
  function enforceForBattler(battler) {
    if (!battler || !active() || busy || !entries.size) return;
    let actorId = 0;
    try {
      if (typeof battler.actorId === "function") actorId = Number(battler.actorId());
    } catch (error) {
      actorId = 0;
    }
    let slot = 0;
    if (!actorId && game.$gameTroop && typeof game.$gameTroop.members === "function") {
      const members = game.$gameTroop.members();
      const idx = members.indexOf(battler);
      if (idx >= 0) slot = idx + 1;
    }
    const rows = Array.from(entries.values())
      .filter(
        (entry) =>
          entry.locked &&
          entry.enabled !== false &&
          ((actorId &&
            (entry.target.kind === "state"
              ? entry.target.actorId === actorId
              : isActorKind(entry.target.kind) &&
                entry.target.actorId === actorId)) ||
            (slot && isEnemyKind(entry.target.kind) && entry.target.slot === slot)),
      )
      .sort((a, b) => priority(a.target.kind) - priority(b.target.kind));
    rows.forEach((entry) => enforce(entry));
  }
  function enforceAllSorted() {
    const rows = Array.from(entries.values())
      .filter((row) => row.locked && row.enabled !== false)
      .sort((a, b) => priority(a.target.kind) - priority(b.target.kind));
    rows.forEach((entry) => enforce(entry));
  }
  function reconcile() {
    if (!active() || busy || !entries.size) return;
    enforceAllSorted();
  }
  function wrap(object, name, callback) {
    if (!object || typeof object[name] !== "function") return;
    const original = object[name];
    const wrapper = function () {
      return callback.call(
        this,
        original,
        Array.prototype.slice.call(arguments),
      );
    };
    object[name] = wrapper;
    patches.push({ object, name, original, wrapper });
  }
  function owner(className, globalName) {
    return game[className] ? game[className].prototype : game[globalName];
  }
  function install() {
    if (installed) return;
    installed = true;
    const party = owner("Game_Party", "$gameParty");
    wrap(party, "gainItem", function (original, args) {
      if (active() && !busy && this === game.$gameParty) {
        const item = args[0];
        const kind = ["item", "weapon", "armor"].find(
          (k) => game[TABLES[k]] && item && game[TABLES[k]][item.id] === item,
        );
        const entry = kind && locked({ kind, id: item.id });
        if (entry) {
          args[1] = entry.value - this.numItems(item);
          args[2] = false;
        }
      }
      return original.apply(this, args);
    });
    wrap(party, "gainGold", function (original, args) {
      const entry = locked({ kind: "gold" });
      if (entry && active() && !busy && this === game.$gameParty)
        args[0] = entry.value - this.gold();
      return original.apply(this, args);
    });
    [
      ["Game_Variables", "$gameVariables", "variable"],
      ["Game_Switches", "$gameSwitches", "switch"],
    ].forEach((spec) => {
      wrap(owner(spec[0], spec[1]), "setValue", function (original, args) {
        const entry = locked({ kind: spec[2], id: Number(args[0]) });
        if (entry && active() && !busy && this === game[spec[1]])
          args[1] = entry.value;
        return original.apply(this, args);
      });
    });
    const battlerMethods = [
      "addState",
      "removeState",
      "eraseState",
      "clearStates",
      "refresh",
      "setHp",
      "setMp",
      "setTp",
      "gainHp",
      "gainMp",
      "gainTp",
      "addParam",
      "recoverAll",
      "changeExp",
      "levelUp",
      "levelDown",
      "changeClass",
    ];
    [game.Game_Actor, game.Game_Enemy].forEach((cls) => {
      const proto = cls ? cls.prototype : null;
      battlerMethods.forEach((method) =>
        wrap(proto, method, function (original, args) {
          const before = busy;
          busy = true;
          let result;
          try {
            result = original.apply(this, args);
          } finally {
            busy = before;
          }
          if (entries.size > 0 && active() && !busy) {
            const settable =
              typeof this.actorId === "function"
                ? (() => {
                    try {
                      return (
                        game.$gameActors &&
                        game.$gameActors._data &&
                        game.$gameActors._data[this.actorId()] === this
                      );
                    } catch (error) {
                      return false;
                    }
                  })()
                : true;
            if (settable) enforceForBattler(this);
          }
          return result;
        }),
      );
    });
    const timer = owner("Game_Timer", "$gameTimer");
    wrap(timer, "update", function (original, args) {
      const entry = locked({ kind: "timer" });
      if (!entry || !active() || this !== game.$gameTimer || busy)
        return original.apply(this, args);
      this._working = false;
      try {
        return original.apply(this, args);
      } finally {
        enforce(entry);
      }
    });
    ["start", "stop"].forEach((method) =>
      wrap(timer, method, function (original, args) {
        const result = original.apply(this, args);
        const entry = locked({ kind: "timer" });
        if (entry && this === game.$gameTimer) enforce(entry);
        return result;
      }),
    );
    wrap(game.DataManager, "extractSaveContents", function (original, args) {
      const result = original.apply(this, args);
      reconcile();
      return result;
    });
    if (game.setInterval) {
      interval = game.setInterval(reconcile, 250);
      if (interval && interval.unref) interval.unref();
    }
  }
  function labelFor(target, resolved) {
    const kindLabels = {
      actor_hp: "HP",
      actor_mp: "MP",
      actor_tp: "TP",
      actor_level: L("等级"),
      actor_exp: L("经验"),
      actor_param: L("能力"),
      enemy_hp: "HP",
      enemy_mp: "MP",
      enemy_tp: "TP",
      enemy_param: L("能力"),
    };
    if (isActorKind(target.kind)) {
      const actorData = game.$dataActors && game.$dataActors[target.actorId];
      const name = actorData && actorData.name ? " " + actorData.name : "";
      let suffix = kindLabels[target.kind] || target.kind;
      if (target.kind === "actor_param")
        suffix += " " + (PARAM_LABELS[target.paramId] || "#" + target.paramId);
      if (target.kind === "state")
        suffix = L("状态 #{id}", { id: target.id }) + (resolved && resolved.actor && resolved.actor.isStateAffected && resolved.actor.isStateAffected(target.id) ? " (on)" : "");
      return L("角色 #{actorId}{name} · {suffix}", { actorId: target.actorId, name: name, suffix: suffix });
    }
    if (isEnemyKind(target.kind)) {
      let suffix = kindLabels[target.kind] || target.kind;
      if (target.kind === "enemy_param")
        suffix += " " + (PARAM_LABELS[target.paramId] || "#" + target.paramId);
      return L("敌方槽位 #{slot} · {suffix}", { slot: target.slot, suffix: suffix });
    }
    let label =
      target.kind +
      (target.id ? " #" + target.id : "") +
      (target.actorId ? " / actor #" + target.actorId : "");
    if (resolved && resolved.item && resolved.item.name)
      label += " " + resolved.item.name;
    else if (["variable", "switch"].includes(target.kind)) {
      const names =
        game.$dataSystem &&
        game.$dataSystem[target.kind === "variable" ? "variables" : "switches"];
      if (names && names[target.id]) label += " " + names[target.id];
    }
    return label;
  }
  function list() {
    return Array.from(entries.values()).map((entry) => {
      const row = copy(entry);
      const enemyDormant =
        isEnemyKind(row.target.kind) &&
        !(
          game.$gameTroop &&
          typeof game.$gameTroop.members === "function" &&
          game.$gameTroop.members().length
        );
      row.active = active() && row.locked && row.enabled && !enemyDormant;
      row.dormant = enemyDormant;
      row.label = labelFor(row.target, null);
      try {
        const value = resolve(row.target);
        row.label = labelFor(row.target, value);
      } catch (error) {
        /* Missing targets remain removable from this list. */
      }
      return row;
    });
  }
  function set(target, value) {
    target = targetOf(target);
    resolve(target);
    const previous = entries.get(key(target));
    const entry = {
      target,
      value: normalized(target, value),
      locked: true,
      enabled: true,
      reason: "",
      favorite: !!(previous && previous.favorite),
    };
    if (target.kind === "state") {
      const actor = resolve(target).actor;
      if (actor.deathStateId && target.id === actor.deathStateId())
        entry.warning =
          "Locking the death state can prevent recovery or keep an actor dead.";
    }
    if (target.kind === "actor_hp" && Number(entry.value) === 0) {
      entry.warning =
        L("HP 锁定为 0 可能使角色持续处于无法战斗状态；如需锁血请使用大于 0 的值或 God Mode。");
    }
    entries.set(key(target), entry);
    enforce(entry);
    persist();
    return copy(entry);
  }
  function remove(target) {
    const entry = entries.get(key(target));
    if (!entry) return;
    if (entry.favorite) {
      entry.locked = false;
      entry.value = null;
    } else entries.delete(key(target));
    persist();
  }
  function setFavorite(target, enabled) {
    target = targetOf(target);
    let entry = entries.get(key(target));
    if (!entry && enabled) {
      resolve(target);
      entry = {
        target,
        favorite: true,
        locked: false,
        enabled: true,
        value: null,
        reason: "",
      };
      entries.set(key(target), entry);
    }
    if (entry) {
      entry.favorite = !!enabled;
      if (!entry.favorite && !entry.locked) entries.delete(key(target));
    }
    persist();
  }
  try {
    const raw = storage && storage.getItem(STORAGE_KEY);
    const saved = raw ? json.parse(raw) : null;
    if (
      saved &&
      (saved.version === 1 || saved.version === 2) &&
      Array.isArray(saved.entries) &&
      saved.entries.length <= 5000
    )
      saved.entries.forEach((row) => {
        try {
          const target = targetOf(row.target);
          let value = row.locked ? normalized(target, row.value) : null;
          if (
            row.locked &&
            ["item", "weapon", "armor", "gold"].includes(target.kind)
          ) {
            if (
              typeof row.value !== "number" ||
              !Number.isFinite(row.value) ||
              row.value < 0
            )
              throw new Error("Invalid persisted amount");
            value = Math.floor(row.value);
          }
          entries.set(key(target), {
            target,
            value,
            locked: !!row.locked,
            favorite: !!row.favorite,
            enabled: row.enabled !== false,
            reason: String(row.reason || ""),
          });
        } catch (error) {
          /* Discard malformed persistence, never fail boot. */
        }
      });
  } catch (error) {
    /* First use and damaged settings both fall back to an empty list. */
  }
  return {
    install,
    list,
    set,
    remove,
    setFavorite,
    reconcile,
    isLocked(target) {
      return !!locked(target);
    },
    isFavorite(target) {
      const entry = entries.get(key(target));
      return !!(entry && entry.favorite);
    },
    sortFavorites(rows, targetForRow) {
      return rows
        .filter((row) => {
          const entry = entries.get(key(targetForRow(row)));
          return entry && entry.favorite;
        })
        .concat(
          rows.filter((row) => {
            const entry = entries.get(key(targetForRow(row)));
            return !entry || !entry.favorite;
          }),
        );
    },
    dispose() {
      if (interval !== null && game.clearInterval) game.clearInterval(interval);
      patches.reverse().forEach((patch) => {
        if (patch.object[patch.name] === patch.wrapper)
          patch.object[patch.name] = patch.original;
      });
      patches.length = 0;
      interval = null;
      installed = false;
    },
  };
}
