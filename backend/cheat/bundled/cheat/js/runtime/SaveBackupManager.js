// @ts-check
/**
 * Translator enhancement: manual/automatic snapshot backups of RPG Maker
 * MV/MZ save files. Uses NW.js fs; browser-only deployments report unavailable.
 */

import { KEY_VALUE_STORAGE } from "../storage/KeyValueStorage.js";
import { L } from "./I18n.js";

const PREFIX = "translator.saveBackups.";
const DEFAULTS = {
  enabled: false,
  afterSave: true,
  intervalMinutes: 0,
  keep: 10,
  backupDir: "",
};
const SNAPSHOT_RE = /^\d{8}-\d{6}-\d{3}(?:-\d+)?$/;
const SAVE_FILE_RE = /\.(?:rpgsave|rmmzsave)$/i;

function parseBool(value, fallback) {
  if (value === true || value === "true") return true;
  if (value === false || value === "false") return false;
  return fallback;
}

function parseNumber(value, fallback) {
  if (value === null || value === undefined || value === "") return fallback;
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
}

function pad2(n) {
  return String(n).padStart(2, "0");
}

function stamp(date) {
  return (
    String(date.getFullYear()) +
    pad2(date.getMonth() + 1) +
    pad2(date.getDate()) +
    "-" +
    pad2(date.getHours()) +
    pad2(date.getMinutes()) +
    pad2(date.getSeconds()) +
    "-" +
    String(date.getMilliseconds()).padStart(3, "0")
  );
}

function resolveNode() {
  try {
    if (typeof require === "function") {
      return { fs: require("fs"), path: require("path") };
    }
  } catch (error) {
    // fall through
  }
  return null;
}

export function createSaveBackupManager(game, options = {}) {
  const storage = options.storage || KEY_VALUE_STORAGE;
  const node = options.fs && options.path ? { fs: options.fs, path: options.path } : resolveNode();
  const now = options.now || (() => new Date());
  const timerOwner =
    game && typeof game.setInterval === "function" ? game : globalThis;
  let timer = null;
  let installed = false;
  let savingHook = null;
  let busy = false;
  let lastError = "";
  let lastBackup = null;

  function readSettings() {
    return {
      enabled: parseBool(storage.getItem(PREFIX + "enabled"), DEFAULTS.enabled),
      afterSave: parseBool(storage.getItem(PREFIX + "afterSave"), DEFAULTS.afterSave),
      intervalMinutes: Math.max(
        0,
        parseNumber(storage.getItem(PREFIX + "intervalMinutes"), DEFAULTS.intervalMinutes),
      ),
      keep: Math.max(1, Math.floor(parseNumber(storage.getItem(PREFIX + "keep"), DEFAULTS.keep))),
      backupDir: String(storage.getItem(PREFIX + "backupDir") || DEFAULTS.backupDir),
    };
  }

  function writeSettings(patch) {
    const keys = ["enabled", "afterSave", "intervalMinutes", "keep", "backupDir"];
    for (const key of keys) {
      if (Object.prototype.hasOwnProperty.call(patch || {}, key)) {
        let value = patch[key];
        if (typeof value === "boolean") value = value ? "true" : "false";
        storage.setItem(PREFIX + key, String(value ?? ""));
      }
    }
    applyInterval();
    return readSettings();
  }

  function available() {
    if (!node) return false;
    try {
      if (!game || !game.Utils || typeof game.Utils.isNwjs !== "function") {
        return false;
      }
      return !!game.Utils.isNwjs();
    } catch (error) {
      return false;
    }
  }

  function requireNode() {
    if (!node) throw new Error(L("存档备份仅支持桌面版（需要 NW.js 文件系统）"));
    return node;
  }

  function ensureAvailable() {
    if (!available()) {
      throw new Error(L("存档备份仅支持桌面版 NW.js；浏览器/Web 构建无法访问本地存档目录"));
    }
  }

  function getSaveDir() {
    ensureAvailable();
    const { path } = requireNode();
    const sm = game && game.StorageManager;
    let dir = "";
    if (sm && typeof sm.fileDirectoryPath === "function") {
      dir = sm.fileDirectoryPath();
    } else if (sm && typeof sm.localFileDirectoryPath === "function") {
      dir = sm.localFileDirectoryPath();
    } else {
      const base = process.mainModule
        ? path.dirname(process.mainModule.filename)
        : process.cwd();
      dir = path.join(base, "save");
    }
    return path.resolve(String(dir));
  }

  function getBackupRoot(settings = readSettings()) {
    const { path } = requireNode();
    const saveDir = getSaveDir();
    const custom = String(settings.backupDir || "").trim();
    if (!custom) return path.join(saveDir, "_cheat_backups");
    return path.isAbsolute(custom) ? path.resolve(custom) : path.resolve(saveDir, custom);
  }

  function listSaveFiles() {
    const { fs } = requireNode();
    const saveDir = getSaveDir();
    if (!fs.existsSync(saveDir)) return [];
    return fs
      .readdirSync(saveDir, { withFileTypes: true })
      .filter((entry) => entry.isFile() && SAVE_FILE_RE.test(entry.name))
      .map((entry) => {
        const full = node.path.join(saveDir, entry.name);
        const st = fs.statSync(full);
        return { name: entry.name, size: st.size, mtime: st.mtimeMs };
      })
      .sort((a, b) => a.name.localeCompare(b.name));
  }

  function uniqueSnapshotName(root) {
    const { fs, path } = requireNode();
    const base = stamp(now());
    let name = base;
    let n = 1;
    while (fs.existsSync(path.join(root, name))) {
      name = `${base}-${n}`;
      n++;
    }
    return name;
  }

  function copyFileAtomic(src, dest) {
    const { fs } = requireNode();
    const temp = `${dest}.translator-tmp`;
    fs.copyFileSync(src, temp);
    try {
      fs.renameSync(temp, dest);
    } catch (error) {
      try {
        if (fs.existsSync(dest)) fs.unlinkSync(dest);
      } catch (e) {
        // ignore
      }
      fs.renameSync(temp, dest);
    }
    if (fs.existsSync(temp)) fs.unlinkSync(temp);
  }

  function createBackup(options = {}) {
    ensureAvailable();
    const { fs, path } = requireNode();
    const files = listSaveFiles();
    if (!files.length) throw new Error(L("存档目录里没有可备份的存档文件"));
    const saveDir = getSaveDir();
    const settings = readSettings();
    const root = getBackupRoot(settings);
    fs.mkdirSync(root, { recursive: true });
    const name = uniqueSnapshotName(root);
    const snapshotDir = path.join(root, name);
    fs.mkdirSync(snapshotDir, { recursive: true });
    const entries = [];
    for (const item of files) {
      const src = path.join(saveDir, item.name);
      const dest = path.join(snapshotDir, item.name);
      fs.copyFileSync(src, dest);
      entries.push({ name: item.name, size: item.size, mtime: item.mtime });
    }
    const kind = String(options.kind || "manual");
    const note = String(options.note || "");
    const createdAt = now().toISOString();
    const manifest = {
      version: 1,
      name,
      createdAt,
      kind,
      note,
      engine: game && game.Utils ? String(game.Utils.RPGMAKER_NAME || "") : "",
      files: entries,
    };
    fs.writeFileSync(path.join(snapshotDir, "manifest.json"), JSON.stringify(manifest, null, 2), "utf-8");
    const info = {
      name,
      path: snapshotDir,
      createdAt,
      kind,
      note,
      files: entries,
      totalSize: entries.reduce((sum, f) => sum + Number(f.size || 0), 0),
    };
    lastBackup = info;
    lastError = "";
    return info;
  }

  function listBackups() {
    ensureAvailable();
    const { fs, path } = requireNode();
    const root = getBackupRoot();
    if (!fs.existsSync(root)) return [];
    const rows = [];
    for (const entry of fs.readdirSync(root, { withFileTypes: true })) {
      if (!entry.isDirectory() || !SNAPSHOT_RE.test(entry.name)) continue;
      const dir = path.join(root, entry.name);
      let manifest = null;
      try {
        const raw = fs.readFileSync(path.join(dir, "manifest.json"), "utf-8");
        manifest = JSON.parse(raw);
      } catch (error) {
        manifest = null;
      }
      let files = [];
      if (manifest && Array.isArray(manifest.files)) {
        files = manifest.files;
      } else {
        try {
          files = fs
            .readdirSync(dir, { withFileTypes: true })
            .filter((e) => e.isFile() && SAVE_FILE_RE.test(e.name))
            .map((e) => {
              const st = fs.statSync(path.join(dir, e.name));
              return { name: e.name, size: st.size, mtime: st.mtimeMs };
            });
        } catch (error) {
          files = [];
        }
      }
      let createdAt = manifest && manifest.createdAt ? String(manifest.createdAt) : "";
      if (!createdAt) {
        try {
          createdAt = fs.statSync(dir).mtime.toISOString();
        } catch (error) {
          createdAt = "";
        }
      }
      rows.push({
        name: entry.name,
        path: dir,
        createdAt,
        kind: manifest && manifest.kind ? String(manifest.kind) : "manual",
        note: manifest && manifest.note ? String(manifest.note) : "",
        files,
        totalSize: files.reduce((sum, f) => sum + Number(f.size || 0), 0),
      });
    }
    rows.sort((a, b) => String(b.createdAt).localeCompare(String(a.createdAt)) || b.name.localeCompare(a.name));
    return rows;
  }

  function validateSnapshotName(name) {
    const n = String(name || "");
    if (!SNAPSHOT_RE.test(n)) throw new Error(L("非法备份名称"));
    return n;
  }

  function restoreBackup(name, options = {}) {
    ensureAvailable();
    const { fs, path } = requireNode();
    const snapshot = validateSnapshotName(name);
    const root = getBackupRoot();
    const snapshotDir = path.join(root, snapshot);
    if (!fs.existsSync(snapshotDir)) throw new Error(L("备份不存在: {snapshot}", { snapshot: snapshot }));
    const entries = fs
      .readdirSync(snapshotDir, { withFileTypes: true })
      .filter((e) => e.isFile() && SAVE_FILE_RE.test(e.name))
      .map((e) => e.name);
    if (!entries.length) throw new Error(L("备份中没有存档文件"));
    const targetFile = options.file ? String(options.file) : "";
    if (targetFile && (!entries.includes(targetFile) || targetFile.indexOf("/") >= 0 || targetFile.indexOf("\\") >= 0)) {
      throw new Error(L("备份中不存在指定存档文件"));
    }
    const saveDir = getSaveDir();
    let safetyBackup = "";
    try {
      if (listSaveFiles().length) {
        // 备份说明写入 manifest.json，属于存档文件内容，不按界面语言转换
        safetyBackup = createBackup({ kind: "safety", note: `恢复 ${snapshot} 前自动备份` }).name; // i18n-skip
      }
    } catch (error) {
      // If there is nothing to back up, continue.
    }
    const toRestore = targetFile ? [targetFile] : entries;
    for (const fileName of toRestore) {
      copyFileAtomic(path.join(snapshotDir, fileName), path.join(saveDir, fileName));
    }
    return { name: snapshot, restored: toRestore, safetyBackup };
  }

  function deleteBackup(name) {
    ensureAvailable();
    const { fs, path } = requireNode();
    const snapshot = validateSnapshotName(name);
    const dir = path.join(getBackupRoot(), snapshot);
    if (!fs.existsSync(dir)) throw new Error(L("备份不存在: {snapshot}", { snapshot: snapshot }));
    fs.rmSync(dir, { recursive: true, force: true });
    return { name: snapshot };
  }

  function pruneBackups() {
    ensureAvailable();
    const settings = readSettings();
    const keep = settings.keep;
    const backups = listBackups();
    const autoRows = backups.filter((row) => row.kind !== "manual");
    const remove = autoRows.slice(keep);
    for (const row of remove) {
      try {
        deleteBackup(row.name);
      } catch (error) {
        // best effort pruning
      }
    }
    return remove.map((r) => r.name);
  }

  function runAutoBackup(reason) {
    if (busy) return null;
    if (!available()) return null;
    busy = true;
    try {
      const info = createBackup({ kind: "auto", note: reason || "自动备份" }); // i18n-skip 备份说明落盘到 manifest.json
      pruneBackups();
      return info;
    } catch (error) {
      lastError = error && error.message ? error.message : String(error);
      return null;
    } finally {
      busy = false;
    }
  }

  function applyInterval() {
    if (timer !== null) {
      timerOwner.clearInterval(timer);
      timer = null;
    }
    const settings = readSettings();
    if (!available() && options.fs === undefined) return;
    if (!settings.enabled || !(settings.intervalMinutes > 0)) return;
    const ms = Math.max(1, settings.intervalMinutes) * 60 * 1000;
    timer = timerOwner.setInterval(() => runAutoBackup("定时自动备份"), ms); // i18n-skip 作为备份 note 落盘
  }

  function handleSaveEvent() {
    const settings = readSettings();
    if (!settings.enabled || !settings.afterSave) return null;
    return runAutoBackup("存档后自动备份"); // i18n-skip 作为备份 note 落盘
  }

  function install() {
    if (installed) return;
    const manager = game && game.DataManager;
    if (!manager || typeof manager.saveGame !== "function") return;
    const original = manager.saveGame;
    savingHook = original;
    manager.saveGame = function () {
      const result = original.apply(this, arguments);
      const finish = () => handleSaveEvent();
      if (result && typeof result.then === "function") {
        result.then(finish).catch(() => {});
      } else if (result !== false) {
        finish();
      }
      return result;
    };
    installed = true;
    applyInterval();
  }

  function dispose() {
    if (timer !== null) {
      timerOwner.clearInterval(timer);
      timer = null;
    }
    if (installed && game && game.DataManager && savingHook) {
      game.DataManager.saveGame = savingHook;
    }
    installed = false;
    savingHook = null;
  }

  return {
    available,
    readSettings,
    writeSettings,
    getSaveDir,
    getBackupRoot,
    listSaveFiles,
    createBackup,
    listBackups,
    restoreBackup,
    deleteBackup,
    pruneBackups,
    runAutoBackup,
    handleSaveEvent,
    install,
    dispose,
    getStatus() {
      const settings = readSettings();
      let saveDir = "";
      let backupRoot = "";
      let files = [];
      let error = lastError;
      if (available()) {
        try {
          saveDir = getSaveDir();
          backupRoot = getBackupRoot(settings);
          files = listSaveFiles();
        } catch (err) {
          error = err && err.message ? err.message : String(err);
        }
      }
      return {
        available: available(),
        saveDir,
        backupRoot,
        files,
        settings,
        lastError: error,
        lastBackup,
      };
    },
  };
}
