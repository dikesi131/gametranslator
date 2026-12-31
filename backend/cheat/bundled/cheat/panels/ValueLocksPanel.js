import { getFeatureRuntime, getGameWindow } from "../js/runtime/FeatureRuntime.js";
import { L } from "../js/runtime/I18n.js";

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

function getActorKinds() {
  return [
    { label: L("当前 HP"), value: "actor_hp" },
    { label: L("当前 MP"), value: "actor_mp" },
    { label: L("当前 TP"), value: "actor_tp" },
    { label: L("等级 Lv"), value: "actor_level" },
    { label: L("经验 EXP"), value: "actor_exp" },
    { label: L("能力值参数（含 MaxHP/MaxMP）"), value: "actor_param" },
  ];
}

function getEnemyKinds() {
  return [
    { label: L("当前 HP"), value: "enemy_hp" },
    { label: L("当前 MP"), value: "enemy_mp" },
    { label: L("当前 TP"), value: "enemy_tp" },
    { label: L("能力值参数（含 MaxHP/MaxMP）"), value: "enemy_param" },
  ];
}

export default {
  name: "ValueLocksPanel",
  inject: { cheatRuntime: { default: null } },

  template: `
<v-card flat class="ma-0 pa-0">
  <div class="cheat-panel__head">
    <div class="cheat-panel__title">{{ L("数值锁定") }}</div>
    <div class="cheat-inline">
      <v-btn small text @click="refresh">{{ L("刷新") }}</v-btn>
      <v-btn small text color="error" :disabled="!locks.length" @click="unlockAll">{{ L("解除全部") }}</v-btn>
    </div>
  </div>
  <p class="caption cheat-muted">
    {{ L("除已有金币/道具/开关/变量/状态/计时器锁外，这里可锁定角色与敌人的 HP/MP/TP、等级/EXP 与八项能力值。") }}
    {{ L("锁定值会在数值变化时及周期刷新中重新应用；敌人锁定在非战斗状态下休眠。") }}
  </p>

  <div class="lock-add-grid">
    <div class="lock-add-box">
      <div class="cheat-section__title">{{ L("角色锁定") }}</div>
      <v-select v-model="actorId" :items="actorOptions" item-text="label" item-value="value" :label="L('角色')" dense outlined hide-details class="mb-2" @keydown.stop/>
      <v-select v-model="actorKind" :items="actorKinds" item-text="label" item-value="value" :label="L('锁定类型')" dense outlined hide-details class="mb-2" @change="syncActorValue" @keydown.stop/>
      <v-select v-if="actorKind === 'actor_param'" v-model="actorParam" :items="paramOptions" item-text="label" item-value="value" :label="L('能力值参数')" dense outlined hide-details class="mb-2" @change="syncActorValue" @keydown.stop/>
      <div class="lock-row">
        <v-text-field v-model.number="actorValue" type="number" :label="L('锁定值')" dense outlined hide-details @keydown.stop/>
        <v-btn x-small text @click="syncActorValue">{{ L("读取当前值") }}</v-btn>
        <v-btn small color="primary" @click="addActorLock">{{ L("添加锁定") }}</v-btn>
      </div>
    </div>

    <div class="lock-add-box">
      <div class="cheat-section__title">{{ L("敌人锁定（战斗内）") }}</div>
      <v-alert v-if="!enemySlots.length" type="info" dense :closable="false" class="mb-2">
        {{ L("当前不在战斗中，进入战斗后可锁定敌方槽位。") }}
      </v-alert>
      <v-select v-model="enemySlot" :items="enemyOptions" item-text="label" item-value="value" :label="L('敌方槽位')" dense outlined hide-details class="mb-2" :disabled="!enemySlots.length" @change="syncEnemyValue" @keydown.stop/>
      <v-select v-model="enemyKind" :items="enemyKinds" item-text="label" item-value="value" :label="L('锁定类型')" dense outlined hide-details class="mb-2" :disabled="!enemySlots.length" @change="syncEnemyValue" @keydown.stop/>
      <v-select v-if="enemyKind === 'enemy_param'" v-model="enemyParam" :items="paramOptions" item-text="label" item-value="value" :label="L('能力值参数')" dense outlined hide-details class="mb-2" :disabled="!enemySlots.length" @change="syncEnemyValue" @keydown.stop/>
      <div class="lock-row">
        <v-text-field v-model.number="enemyValue" type="number" :label="L('锁定值')" dense outlined hide-details :disabled="!enemySlots.length" @keydown.stop/>
        <v-btn x-small text :disabled="!enemySlots.length" @click="syncEnemyValue">{{ L("读取当前值") }}</v-btn>
        <v-btn small color="primary" :disabled="!enemySlots.length" @click="addEnemyLock">{{ L("添加锁定") }}</v-btn>
      </div>
    </div>
  </div>

  <div class="cheat-section__title">{{ L("当前锁定（{n}）", { n: locks.length }) }}</div>
  <div v-if="!locks.length" class="caption cheat-muted">{{ L("还没有锁定项。") }}</div>
  <div v-for="row in locks" :key="rowKey(row)" class="lock-row-item">
    <div>
      <strong>{{ row.label }}</strong>
      <span class="reco-chip">{{ L("值") }} {{ formatValue(row.value) }}</span>
      <span class="reco-chip">{{ row.active ? L("生效中") : row.dormant ? L("休眠（非战斗）") : L("未生效") }}</span>
      <span v-if="row.reason" class="sb-error"> · {{ row.reason }}</span>
      <span v-if="row.warning" class="sb-error"> · {{ row.warning }}</span>
    </div>
    <v-btn x-small text color="error" @click="unlock(row)">{{ L("解除") }}</v-btn>
  </div>

  <v-alert v-if="logText" :type="logError ? 'error' : 'info'" dense dismissible class="mt-2" @input="logText=''">{{ logText }}</v-alert>
</v-card>
  `,

  data() {
    return {
      actorId: 1,
      actorKind: "actor_hp",
      actorParam: 0,
      actorValue: 1,
      enemySlot: 1,
      enemyKind: "enemy_hp",
      enemyParam: 0,
      enemyValue: 1,
      actorKinds: getActorKinds(),
      enemyKinds: getEnemyKinds(),
      paramOptions: PARAM_LABELS.map((name, index) => ({
        label: `${index} · ${name}`,
        value: index,
      })),
      actors: [],
      enemySlots: [],
      locks: [],
      logText: "",
      logError: false,
    };
  },

  computed: {
    actorOptions() {
      return this.actors.map((a) => ({
        value: a.id,
        label: `#${a.id} ${a.name}`,
      }));
    },
    enemyOptions() {
      return this.enemySlots.map((e) => ({
        value: e.slot,
        label: `#${e.slot} ${e.name} (${e.hp}/${e.mhp})`,
      }));
    },
  },

  mounted() {
    this.refresh();
  },

  methods: {
    L,
    game() {
      return getGameWindow();
    },
    runtime() {
      return this.cheatRuntime || getFeatureRuntime();
    },
    setLog(text, isError) {
      this.logText = String(text || "");
      this.logError = !!isError;
    },
    formatValue(value) {
      if (typeof value === "boolean") return value ? L("真") : L("假");
      if (value === null || value === undefined) return "—";
      if (typeof value === "object") return JSON.stringify(value);
      return String(value);
    },
    rowKey(row) {
      const t = row.target || {};
      return [t.kind, t.actorId, t.slot, t.id, t.paramId].join(":");
    },
    refresh() {
      const game = this.game();
      const rt = this.runtime();
      this.actors = [];
      if (game && Array.isArray(game.$dataActors)) {
        this.actors = game.$dataActors
          .filter((a) => a && a.id)
          .map((a) => ({ id: a.id, name: a.name || L("角色 #{id}", { id: a.id }) }));
      }
      if (this.actors.length && !this.actors.some((a) => a.id === this.actorId)) {
        this.actorId = this.actors[0].id;
      }
      this.enemySlots = [];
      if (
        game &&
        game.$gameTroop &&
        typeof game.$gameTroop.members === "function"
      ) {
        const members = game.$gameTroop.members();
        this.enemySlots = members.map((enemy, idx) => ({
          slot: idx + 1,
          name: (enemy.name && enemy.name()) || L("敌人 #{index}", { index: idx + 1 }),
          hp: Number(typeof enemy.hp === "function" ? enemy.hp() : enemy.hp || 0),
          mhp: Number(typeof enemy.mhp === "function" ? enemy.mhp() : enemy.mhp || 0),
        }));
        if (
          this.enemySlots.length &&
          !this.enemySlots.some((e) => e.slot === this.enemySlot)
        ) {
          this.enemySlot = this.enemySlots[0].slot;
        }
      }
      if (rt && rt.locks) {
        this.locks = rt.locks.list();
      } else {
        this.locks = [];
      }
    },
    readActorValue() {
      const game = this.game();
      if (!game || !game.$gameActors) return 0;
      const actor = game.$gameActors.actor(Number(this.actorId));
      if (!actor) return 0;
      const kind = this.actorKind;
      const num = (v) => Number(typeof v === "function" ? v.call(actor) : v || 0);
      if (kind === "actor_hp") return num(actor.hp);
      if (kind === "actor_mp") return num(actor.mp);
      if (kind === "actor_tp") return num(actor.tp);
      if (kind === "actor_level") return num(actor.level);
      if (kind === "actor_exp") return num(actor.currentExp);
      if (kind === "actor_param") {
        return typeof actor.param === "function"
          ? Number(actor.param(Number(this.actorParam)) || 0)
          : 0;
      }
      return 0;
    },
    syncActorValue() {
      try {
        this.actorValue = this.readActorValue();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    readEnemyValue() {
      const game = this.game();
      if (!game || !game.$gameTroop) return 0;
      const members = game.$gameTroop.members();
      const enemy = members[Number(this.enemySlot) - 1];
      if (!enemy) return 0;
      const kind = this.enemyKind;
      if (kind === "enemy_hp") return Number(enemy.hp != null ? enemy.hp : enemy._hp || 0);
      if (kind === "enemy_mp") return Number(enemy.mp != null ? enemy.mp : enemy._mp || 0);
      if (kind === "enemy_tp") return Number(enemy.tp != null ? enemy.tp : enemy._tp || 0);
      if (kind === "enemy_param") {
        return typeof enemy.param === "function"
          ? Number(enemy.param(Number(this.enemyParam)) || 0)
          : 0;
      }
      return 0;
    },
    syncEnemyValue() {
      try {
        this.enemyValue = this.readEnemyValue();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    addActorLock() {
      const rt = this.runtime();
      if (!rt || !rt.locks) return;
      const target = { kind: this.actorKind, actorId: Number(this.actorId) };
      if (this.actorKind === "actor_param") target.paramId = Number(this.actorParam);
      try {
        rt.locks.set(target, Number(this.actorValue));
        this.setLog(L("已添加角色锁定。"), false);
        this.refresh();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    addEnemyLock() {
      const rt = this.runtime();
      if (!rt || !rt.locks) return;
      const target = { kind: this.enemyKind, slot: Number(this.enemySlot) };
      if (this.enemyKind === "enemy_param") target.paramId = Number(this.enemyParam);
      try {
        rt.locks.set(target, Number(this.enemyValue));
        this.setLog(L("已添加敌人锁定。"), false);
        this.refresh();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    unlock(row) {
      const rt = this.runtime();
      if (!rt || !rt.locks) return;
      try {
        rt.locks.remove(row.target);
        this.refresh();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
    unlockAll() {
      const rt = this.runtime();
      if (!rt || !rt.locks) return;
      if (!window.confirm(L("解除全部数值锁定？"))) return;
      try {
        for (const row of rt.locks.list()) rt.locks.remove(row.target);
        this.refresh();
      } catch (error) {
        this.setLog(error && error.message ? error.message : String(error), true);
      }
    },
  },
};
