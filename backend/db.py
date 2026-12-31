"""SQLite 数据层：线程本地连接 + 轻量查询封装（单用户本地工具，不引入 ORM）。"""

import json
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

# 支持环境变量重定向（测试隔离实例用），默认在项目目录下
DB_PATH = Path(
    os.environ.get("GT_DB_PATH")
    or Path(__file__).resolve().parent.parent / "data" / "translator.db"
)
# 设置双层持久化：DB 为主，保存时同步写 config.json（重置数据库/换机后启动时自动恢复）
CONFIG_PATH = Path(
    os.environ.get("GT_CONFIG_PATH") or Path(__file__).resolve().parent.parent / "config.json"
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  game_dir TEXT NOT NULL,
  engine TEXT NOT NULL DEFAULT '',
  meta TEXT NOT NULL DEFAULT '{}',
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS entries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,
  file TEXT NOT NULL,
  json_path TEXT NOT NULL,
  context TEXT NOT NULL DEFAULT '{}',
  source TEXT NOT NULL,
  translation TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'new',
  updated_at TEXT,
  UNIQUE(project_id, file, json_path, kind)
);
CREATE INDEX IF NOT EXISTS idx_entries_project ON entries(project_id);
CREATE INDEX IF NOT EXISTS idx_entries_status ON entries(project_id, status);
CREATE TABLE IF NOT EXISTS glossary (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id INTEGER NOT NULL DEFAULT 0,
  term TEXT NOT NULL,
  translation TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '',
  UNIQUE(project_id, term)
);
CREATE TABLE IF NOT EXISTS tm (
  source TEXT PRIMARY KEY,
  translation TEXT NOT NULL,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL DEFAULT ''
);
"""

_local = threading.local()


def get_conn():
    conn = getattr(_local, "conn", None)
    if conn is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(DB_PATH, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=8000")
        _local.conn = conn
    return conn


def init_db():
    conn = get_conn()
    conn.executescript(SCHEMA)
    conn.commit()


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def query(sql, args=()):
    return [dict(r) for r in get_conn().execute(sql, args).fetchall()]


def query_one(sql, args=()):
    r = get_conn().execute(sql, args).fetchone()
    return dict(r) if r else None


def execute(sql, args=()):
    conn = get_conn()
    cur = conn.execute(sql, args)
    conn.commit()
    return cur


def executemany(sql, seq):
    conn = get_conn()
    conn.executemany(sql, seq)
    conn.commit()


# ---------- 翻译记忆（全局，跨项目复用） ----------


def get_tm(source):
    r = query_one("SELECT translation FROM tm WHERE source=?", (source,))
    return r["translation"] if r else None


def upsert_tm(source, translation):
    if not source.strip() or not translation.strip():
        return
    execute(
        "INSERT INTO tm(source,translation,updated_at) VALUES(?,?,?) "
        "ON CONFLICT(source) DO UPDATE SET translation=excluded.translation, "
        "updated_at=excluded.updated_at",
        (source, translation, now()),
    )


# ---------- 术语表 ----------


def glossary_for(project_id):
    """项目术语 + 全局术语，长词优先（便于提示词中先替换长术语）"""
    return query(
        "SELECT term,translation,note FROM glossary "
        "WHERE project_id IN (0,?) AND translation!='' ORDER BY LENGTH(term) DESC",
        (project_id,),
    )


# ---------- 设置 ----------

DEFAULT_SETTINGS = {
    "llm_base_url": "",
    "llm_api_key": "",
    "llm_model": "",
    "llm_temperature": "0.3",
    "src_lang": "日语",
    "tgt_lang": "简体中文",
    "batch_size": "10",
    "concurrency": "3",
    "system_prompt": "",  # 留空 = 使用翻译器内置默认提示词
    # 批量机翻跳过的分类（代码/插件指令等非玩家可见文本，节省模型额度；显式勾选不受限）
    "skip_kinds": "script,plugin_command,comment,note",
    # LLM 失败/拒译后的免费接口降级（无需 API key，默认开启）
    "fallback_enabled": "1",
    "fallback_providers": "bing,mymemory,google",
    # AssetStudioMod CLI 路径（Unity 提取依赖；留空自动发现 tools/04-Unity/）
    "assetstudio_cli_path": "",
    # Il2CppDumper 路径（IL2CPP 静态提取生成 DummyDll；留空自动发现 tools/04-Unity/）
    "il2cpp_dumper_path": "",
    # 运行 .dll 版 Il2CppDumper 的 dotnet 命令/路径；留空用 PATH 中的 dotnet
    "il2cpp_dumper_runtime": "",
    # RPG Maker 运行时汉化（Hendrix）外部工具路径；留空自动发现 tools/ 或 ~/softwares
    "rpgmaker_installer_path": "",
    "hendrix_plugin_path": "",
    "hendrix_name_window_path": "",
    # Cheat UI 本地源包目录（留空自动发现 ~/softwares/rpg-cheat-ui-*）
    "cheat_package_path": "",
}


def get_settings():
    cfg = dict(DEFAULT_SETTINGS)
    for r in query("SELECT key,value FROM settings"):
        if r["key"] in cfg:
            cfg[r["key"]] = r["value"]
    return cfg


def save_settings(d):
    for k, v in d.items():
        if k in DEFAULT_SETTINGS:
            execute(
                "INSERT INTO settings(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (k, "" if v is None else str(v)),
            )
    write_config_file()


def write_config_file():
    """把当前全部设置同步写入 config.json（原子替换；文件含 API key，已加入 .gitignore）"""
    try:
        cfg = get_settings()
        tmp = CONFIG_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(CONFIG_PATH)
    except OSError:
        pass  # 文件写入失败不影响设置保存主流程（DB 已持久化）


def seed_settings_from_file():
    """启动时调用：DB 中缺失/为空的设置项从 config.json 恢复，返回恢复条数。

    场景：data/translator.db 被删除重建、或把 config.json 拷到新机器。
    """
    if not CONFIG_PATH.is_file():
        return 0
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return 0
    restored = 0
    for k, v in data.items():
        if k not in DEFAULT_SETTINGS or not isinstance(v, str) or not v.strip():
            continue
        row = query_one("SELECT value FROM settings WHERE key=?", (k,))
        if row is None or not str(row["value"]).strip():
            execute(
                "INSERT INTO settings(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (k, v),
            )
            restored += 1
    return restored
