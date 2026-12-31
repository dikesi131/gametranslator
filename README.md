# Game Translator — Game Localization Workbench

> **English** | [中文](README_zh.md)

An all-in-one **local web app** for the full game-localization pipeline: **extract → machine-translate → review → inject**. Currently supports **RPG Maker MV/MZ**, **Pixel Game Maker MV**, **Unity (Mono / IL2CPP)**, **TyranoScript** and **Godot (Tyrano .ks / JSON inside PCK)**, with an extensible engine-adapter layer for more (KiriKiri / Ren'Py / Unreal / …).

Stack: FastAPI + SQLite backend · Vue 3 + Element Plus frontend · any OpenAI-compatible translation API.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (manages the Python toolchain — the project pins **CPython 3.11** in `.python-version`; the bundled `pgmdec` wheels are CPython 3.11 for win_amd64/linux_x86_64 only, so PGMMV decryption on macOS needs a source build)
- **Node.js 22+** and npm — only needed to build `frontend/dist`; released archives ship it
- A desktop session / browser (the app opens `http://127.0.0.1:8765`)

Works on Windows, Linux and macOS (Apple Silicon included). Per-engine platform caveats are listed under [Known Limits](#known-limits); external tools (AssetStudioMod, Il2CppDumper) are **not** vendored — see the note below the Quick Start.

## Quick Start

```sh
cd translator
uv sync                              # Python deps (fastapi / uvicorn / httpx + dev tools)
cd frontend
npm install
npm run build                        # builds into frontend/dist
cd ..
uv run python run.py                 # opens http://127.0.0.1:8765
```

Dev mode (frontend hot reload):

```sh
uv run python run.py --reload --no-browser   # backend :8765
cd frontend && npm run dev                   # frontend :5173 (/api proxied to 8765)
```

Code-quality tools (dev dependency group, managed by uv):

```sh
uv run ruff check backend run.py    # lint
uv run ruff format backend run.py   # format
uv run ty check backend             # type check
```

> Standalone-deployment note: the RPG Maker extraction script is vendored in this repo. Unity text extraction requires [AssetStudioMod](https://github.com/aelurum/AssetStudioMod) CLI — download it and set its path under **Settings → Engine Tools** (or place it in a workspace `tools/04-Unity/` folder). IL2CPP static extraction additionally needs [Il2CppDumper](https://github.com/Perfare/Il2CppDumper) (executable or .dll + dotnet, auto-discovered from `tools/04-Unity/` as well). Godot PCK reading/repacking is built in with pure Python.
>
> Cross-platform notes: `uv sync` installs the platform-specific `pgmdec` wheel bundled in `vendor/` (Linux x86_64 / Windows x64, CPython 3.11). Unity static extraction on Linux/macOS needs the official AssetStudioMod CLI (net10 build) plus the .NET 10 runtime; on Linux, run Il2CppDumper via its .dll build with dotnet (set the dotnet path in Settings if needed). The BepInEx/XUnity AutoTranslator runtime route is Windows-only; on Linux use the static/font strategies or run the game under Proton.
>
> Security & first run: the first launch opens a setup wizard and detects external tools. The API key is **never** written to `config.json` or SQLite: `keyring` is not a declared dependency, so every OS defaults to a 0600 `secrets.json` next to the config file (git-ignored); if you install `keyring` yourself, set `GT_SECRET_BACKEND=keyring` to opt into the OS keychain. The local server binds `127.0.0.1`; the launcher passes a random per-launch API token in the URL **hash fragment** (never sent to the server/access log), API calls use the `X-GT-Token` header, and downloads use authenticated Blob fetches. Rotating redacted logs and Settings → Export Diagnostics are included.
>
> Release packaging: `uv run python scripts/build_release.py` builds a source release zip (including `frontend/dist` and licenses, excluding `config.json`/`data/`); with PyInstaller installed on Windows it also builds a portable zip (`portable.flag` keeps user data under the app's `data/`). `.github/workflows/release.yml` provides a Linux test + Windows portable build template.

## Workflow

1. **Settings**: pick a preset or fill in Base URL / API key / model (any OpenAI-compatible endpoint: DeepSeek, GPT, Qwen, SiliconFlow, local Ollama+sakura, …) and hit “Test connection”. Settings are **double-persisted**: SQLite + `config.json` (auto-restored from file after a DB reset or machine migration).
2. **Game Library**: scan a folder (e.g. `~/telegames`) to list games with engine, localization status (built-in Chinese / Chinese patch / runtime CSV / MTool file ready / partial / untranslated / unsupported), and evidence; add games as projects or open them. The scanner checks `StreamingAssets/Lang`, BepInEx files, `game_messages.csv`, `翻译文件.json`, kana ratio, etc.
3. **Projects**: create a project by typing a game directory or using the built-in directory browser (server-side browsing of local disks; recognizable game dirs are tagged). The engine is auto-detected and text is extracted on creation.
   - **Import existing translations** (project row → 导入): upload or pick `翻译文件.json` (MTool), `game_messages.csv`, or TSV; preview exact matches vs fragment entries (MTool `MTool_Meta*` skipped), then import into project entries, merge into the game CSV, or both.
   - **Speaker names** (RPG Maker): scan MV `\N<name>` tags and MZ Show Text speaker names, show missing translations, and merge them into `game_messages.csv` (Runtime → 说话人名字).
   - **Unity StreamingAssets language tables**: `StreamingAssets/Lang/*.txt` (`ID = text` with `#` comments / `[section]`) are extracted as `unity_lang`; enable **语言表写回** during inject to update the right-hand side while preserving comments/BOM/newlines. Font/SDF charsets and editor-only fields are filtered as noise.
4. **Workbench**:
   - Filter entries by kind / file / status / keyword
   - Click a translation cell to edit; blur auto-saves (status → translated)
   - **Ctrl+Enter** quick flow: untranslated (with text entered) → translated; machine-translated (after editing) → reviewed; translated/reviewed only save text (no backwards/skipped transitions by design)
   - **Ctrl+↑ / Ctrl+↓**: jump to the previous/next translation cell (auto page-turn at page boundaries; leaving a cell auto-saves) — full keyboard-driven reviewing together with Ctrl+Enter
   - “Machine-translate all untranslated” automatically skips configured categories (default: script/plugin_command/comment/note — non-player-visible text, saving model quota); explicitly selected entries are never skipped; live progress, cancellable
   - If an LLM batch fails, times out, returns a wrong count, or contains a refusal/empty item, the affected entries automatically fall back to free no-key endpoints (Bing → MyMemory → Google, configurable under **Settings → Free fallback**). With no LLM configured, batch MT can run in fallback-only mode
   - Status flow drives the review process: `new → mt → done → reviewed`
5. **Glossary**: global + per-project scopes; **batch import** from JSON (`{"source": "target"}` dicts or term/translation/note arrays) and CSV (term,translation,note; header/BOM tolerated). Terms are unique per scope: conflicting imports trigger a **pre-check + arbitration dialog** (keep old / take new / skip; one-click bulk choices available); unresolved conflicts are skipped, never silently overwritten. The glossary is injected into MT prompts for consistent terminology.
6. **Inject** (project page): by default produces an **incremental patch directory** (only modified files, ready to distribute); optionally overwrites the game directory in place.
7. **Export**: CSV (BOM, Excel-friendly) / JSON (with locating info) / **MTool format** (`{"source": "target"}` JSON; hidden for Unity projects — MTool does not support Unity) / **Hendrix CSV** (`game_messages.csv` for RPG Maker MV/MZ).
8. **Runtime (Hendrix, RPG Maker MV/MZ)**: a project-page panel merges translations into the existing `game_messages.csv`, and can install/check/uninstall a **locally supplied** Hendrix plugin via `tools/01-RPGMaker/scripts/install_rpgmaker_tools.py`. The paid plugin is never bundled or shipped in patches; path is configurable under **Settings → Engine Tools**. **Coverage check** estimates exact + Partial Matching hits, lists uncovered samples (e.g. remaining Japanese lines), and can export the uncovered list as CSV.
9. **Help manual** (side menu): a beginner-complete guide — localization pipeline overview, quick start, workbench shortcuts, glossary/translation memory, asset extraction, per-engine patch deployment and how to run the translated game, FAQ.
10. **Project overview & task center**: the workbench top shows Extract → Translate → Review → QA → Inject steps with a recommended next action; the top-right task center tracks extraction/translation/media jobs with progress, cancellation and errors.
11. **Inject preview / verify / rollback**: preview target files (new/modified/unchanged, entry counts, errors) before writing; game-overwrite mode snapshots touched files, verifies output, and can roll back any operation from Inject History.
12. **Cross-engine QA**: same-as-source, leftover kana, control-code/placeholder mismatch, glossary misses, duplicate-source conflicts, abnormal growth, whitespace issues and untranslated entries; filter by category/severity, jump to entries, export CSV; disable rules or tune the length ratio in Settings, with cached summaries shared by overview/inject preview.
13. **Workbench enhancements**: entry detail drawer with surrounding context, glossary suggestions and TM/same-source translations (replace or append); Find & Replace across current page/filter/all for source/translation with literal/regex preview, match-count validation and confirmation; translation estimate before batch runs; retry failed entries; **Phase A core UI i18n complete** — navigation, projects, workbench, settings, glossary, game library, import/names/outer cheat dialog/inject history/QA/onboarding/task center/project overview support 简体中文 / English / 日本語, locale files split under `frontend/src/i18n/locales/`, with `scripts/check_i18n.mjs` key coverage check (Help body, inner Cheat UI panels and backend error messages remain for Phase B/C).
14. **Inject sandbox & lifecycle**: preview keeps its sandbox and execution reuses it (no double generation); preview/execute run as background tasks; game-mode backups are pruned by `inject_backup_keep` and removed with the project; rollback requires explicit force if files changed after inject; startup marks stale running operations as interrupted.

## Architecture

```text
translator/
├── pyproject.toml            # uv project config (deps + ruff/ty tool config)
├── uv.lock                   # dependency lockfile (commit it)
├── .python-version           # 3.11
├── run.py                    # entry point (--port/--no-browser/--reload)
├── backend/
│   ├── main.py               # FastAPI app, serves frontend/dist
│   ├── db.py                 # SQLite: projects/entries/glossary/tm/settings
│   ├── engines/              # engine adapter layer (extension point)
│   │   ├── base.py           #   EngineAdapter: detect / extract / inject
│   │   ├── jsonpath.py       #   json_path build/parse (shared by adapters)
│   │   ├── rpgmaker/         #   MV/MZ: extractor + inject + Hendrix CSV + names + coverage
│   │   ├── pgmmv/            #   Pixel Game Maker MV: Twofish decrypt + locale text + letterLayout expansion
│   │   ├── unity/            #   Unity (Mono/IL2CPP): AssetStudioMod + Il2CppDumper + StreamingAssets tables + inject strategies
│   │   ├── tyrano/           #   TyranoScript: pure-Python asar IO + line-level .ks extract/inject (ks.py shared with Godot)
│   │   └── godot/            #   Godot: pure-Python PCK parse/stream-repack + .ks/JSON extract/inject inside PCK
│   ├── inventory.py          # game-library scanner: engine + localization status (incl. Cheat UI version)
│   ├── importer.py           # import MTool JSON / game_messages.csv / TSV
│   ├── cheat/                # cheats: bundled Translator Cheat UI enhanced edition (MIT) + MV/MZ & Unity ES3 save editors
│   ├── inject_ops.py         # inject preview/verification/auto-backup/one-click rollback
│   ├── qa.py                 # cross-engine translation QA rules
│   ├── jobs.py               # unified background task manager (progress/cancel/error)
│   ├── paths.py / secrets.py / local_auth.py  # paths, secret storage, local API token auth
│   ├── media/                # asset extraction core (CG/audio/video, 3 engines; shared by API & CLI)
│   ├── translate/            # translation providers (OpenAI-compatible + free-web fallback)
│   └── api/                  # REST routes: projects/entries/glossary/translate/media/runtime/cheat/names/imports/inventory/settings
├── scripts/
│   └── media_extract.py      # one-click asset extraction CLI (auto engine detection)
├── frontend/                 # Vue3 + Element Plus + Vite
│   └── src/views/            #   Projects / Workbench / Glossary / Settings / Help
├── data/translator.db        # created at runtime; delete to reset (settings restore from config.json; gitignored)
└── config.json               # settings persistence (written on save; contains API key; gitignored)
```

## Core Design

- **Single source of truth for extraction**: the RMMV adapter dynamically loads the vendored `backend/engines/rpgmaker/rmmv_text_extractor.py` via importlib (overridable with `GT_RMMV_EXTRACTOR`; dev workspaces fall back to `tools/01-RPGMaker/scripts/`), so the standalone script and the workbench never diverge.
- **Translation memory (TM)**: global across projects; exact hits are reused with **zero LLM calls**; human and MT results accumulate automatically.
- **MT quota protection**: batch MT skips configured kinds by default (Settings → “MT skip kinds”); explicitly selected entries are exempt; TM hits take priority over model calls.
- **Inject safety**:
  - Entries applied in descending json_path order → inserting/removing command chains never shifts later indices
  - Multi-line texts (dialogue/scroll/comment/script) auto expand/contract the 401/405/408/655 command chains when the translation’s line count changes
  - Output keeps MV/MZ native compact JSON (no spaces, UTF-8 without BOM), loadable by the engine as-is
  - Patch mode never touches original game files
- **Re-extract = incremental merge**: after a game update, re-extraction matches by `(file, json_path, kind)` and preserves existing translations.
- **PGMMV support** (Pixel Game Maker MV — KADOKAWA’s action engine, *not* RPG Maker):
  - Decrypt: `pgmdec` (Twofish-CBC + Weakfish key recovery; 10 MB-scale project.json in seconds; win/py3.11 wheel auto-installed by uv)
  - Extract: `text.<locale>` dicts (global textList + scene/object-embedded), kind=`text`, context carries locale & scope
  - Inject: translations overwrite the source locale key in place (usually ja_JP); **letterLayout charset auto-expanded** (otherwise Chinese glyphs render missing); emits plaintext project.json (engine detects via `enc` header — no re-encryption needed)
- **Unity (Mono / IL2CPP) support**:
  - Extract: subprocess AssetStudioMod CLI (jsonDump + `--assembly-folder` to rebuild TypeTrees from game DLLs), heuristic field whitelist/blacklist + CJK value filter → TMP `m_text` (kind=`unity_text`) and SO data fields (kind=`unity_field`)
  - IL2CPP: with Il2CppDumper configured, generate `DummyDll` first (cached by GameAssembly + metadata fingerprint; supports both classic positional args and AtiDev17 `-i/-m/-o`), then point AssetStudioMod's `--assembly-folder` at DummyDll; without a dumper the error recommends the BepInEx 6 IL2CPP + AutoTranslator runtime route
  - Inject strategies (multi-select): **AutoTranslator cache** (BepInEx runtime patch; escaping rules match XUnity's behaviour — our own implementation, no code copied) / **equal-length byte patch** (rewrites assets when UTF-8 byte length matches; verified loadable in-game) / **font replacement** (UnityPy swaps Font asset `m_FontData` to a Chinese font, fixing TMP Dynamic tofu) / **StreamingAssets language table writeback** (`unity_lang`, preserving comments and BOM). MTool’s developer has stated Unity is unsupported, so no MTool artifacts are produced.
  - Dependencies: AssetStudioMod CLI (path configurable in Settings); IL2CPP additionally needs Il2CppDumper (Settings or auto-discovered from `tools/04-Unity/Il2CppDumper*/`)
- **TyranoScript support**:
  - Extract: line-level parsing of `data/scenario/*.ks` (message lines kind=`tyrano_text`, `#speaker` lines kind=`tyrano_name`; inline `[l]/[p]/[r]` control tags preserved in place; `[iscript]/[html]` code blocks, `scenario/old/` backups and `_preview` drafts excluded); when data lives in `resources/app.asar`, .ks files are read by header-JSON offsets — seconds even for GB-scale archives
  - Inject: directory layout writes translated .ks for overlay; asar layout **stream-repacks app.asar** (only changed .ks rewritten) or `layout="dir"` full-extract app overlay directory (Electron prefers an `app/` dir over the asar, bypassing asar-integrity concerns)
  - HTML rendering → no font-coverage issues; detection via `*_tyrano_data.sav` / `tyrano/`+`data/` / readme self-report / tyrano tree in asar header
- **Godot support**:
  - Detection: unencrypted `*.pck` with magic `GDPC` in the game folder (e.g. Tyrano scenes exported via tyrano_export/tyrano_bridge); inventory parses PCK `.ks`/JSON and classifies localization status by kana ratio
  - Extract: `tyrano/data/scenario/**/*.ks` inside PCK (reuses Tyrano line parsing; kinds `tyrano_text`/`tyrano_name`; excludes `old/` and `_preview`) plus player-visible `title`/`name` fields in `data/chapters/`, `data/recollections/`, `minigame/run_game/data/stages/` JSON (kind `godot_json`)
  - Inject: only rewritten `.ks`/JSON entries are replaced; all other files are stream-copied byte-for-byte with recomputed offset/size/md5 and a rewritten directory offset. Patch mode emits a new PCK + install note; game mode backs up to `.pck.bak-telegames` first; invalid locations never write a broken archive
  - Limits: unencrypted/uncompressed PCK v4 only; encrypted PCKs point to GodotPCKExplorer / GDRE Tools
- **Cheats / Translator Cheat UI enhanced edition & save editor (RPG Maker MV/MZ)**:
  - The per-project “Cheats” button opens a dialog with “Cheat UI Enhanced” and “Save Editor” tabs
  - **Bundled Translator Cheat UI enhanced edition**: a controlled enhanced fork of MIT-licensed Cheat UI v1.14.1 bundled under `backend/cheat/bundled/` (see `UPSTREAM.md` / `LICENSE-CheatUI.txt`), using one `cheat/` directory, one `main.js` loader and one `main.js.bak-cheat` backup; `cheat_package_path` remains as an optional advanced override
  - Enhancements:
    - **Recollection / Events**: scans all events on the current map (including hidden/condition-unmet events), shows page conditions, command summaries, common events and script/plugin warnings, supports keyword detection and cross-map map scanning; filters by **All events / All likely recollections / Unlocked recollections / Locked recollections**, with unlocked/locked badges and unmet condition counts; supports **one-click satisfy conditions for all likely recollection events on the current map** (single deduplicated snapshot, restorable at once, no event execution); users can also individually choose **Play this event page**, **Satisfy page conditions** (switches/variables/self switches; item/actor conditions need confirmation), **Teleport beside event**, **View in Event Analyzer** or **Run linked common event**, plus restore of helper-made condition snapshots; **no batch playback or queue**
    - **Save Backups / Auto Backup**: in-game manual snapshots, post-save auto backup, timed auto backup, retention pruning, full/single-file restore with automatic safety backup (desktop NW.js only)
    - **Extended Value Locks**: besides existing gold/items/switches/variables/state/timer, locks actor/enemy HP/MP/TP, actor level/EXP and 8 parameters, with a central Value Locks management panel
    - **Database editor expansion + Raw JSON editor**: structured editing for Actors/Items/Weapons/Armors/States/CommonEvent basics; raw JSON editor for 15+ tables per record (including plugin fields) with validation, change summary, import/export and reset; all edits are runtime/save overrides and never modify original `data/*.json`
  - Management: detects installed state (missing / upstream Cheat UI / Translator enhanced), consistency and updates; calls `install_rpgmaker_tools.py` `install-cheat` / `uninstall-cheat` with dry-run; forced upgrades keep `cheat.bak-telegames/`; uninstall only removes Cheat UI without touching Hendrix/CSV/plugins.js
  - Save editor: reads MV `.rpgsave` (LZString Base64) and MZ `.rmmzsave` (pako zlib binary string written via Node UTF-8, plus raw zlib fallback); edits **gold, items, weapons, armors, switches, variables**; names/IDs come from the game’s `data/*.json`
  - Writes are backed up to `save/_translator_backups/` and applied via atomic replace; selected/none backup restore is supported (current file is backed up before restore); only `file*.rpgsave/.rmmzsave` are listed — `config`/`global` saves are not touched
  - **Unity offline numeric save editing (unity-mono / unity-il2cpp)**: reads company/product from `*_Data/app.info`, discovers `*.es3` under Proton `compatdata/*/pfx/.../AppData/LocalLow/<Company>/<Product>/` and native Unity user directories; supports strict JSON and non-standard Easy Save 3 inline types (`"__type" : "float"40`, etc.) with in-place numeric literal replacement preserving indentation/newlines/types; only int/float numeric leaves are editable, with automatic backups under `_translator_backups/` next to the save and restore with safety backup; the file is never fully re-serialized, so strings/booleans/unknown structures stay untouched
  - Limits: Cheat UI enhanced edition and the RPG Maker save editor above are RPG Maker MV/MZ only; Unity numeric editing currently covers `.es3` plaintext numeric fields only — ForestWorld-style checksummed/nested JSON strings and Windows registry PlayerPrefs are not supported yet; close the game before editing saves; raw JSON has no field-level validation and can break game logic
- **One-click asset extraction (CG/audio/video)**: `backend/media/` core, same implementation behind two entry points, auto engine detection:
  - **Workbench**: per-project “Assets” button → pick categories/output dir (Unity projects additionally choose audio/image transcode formats) → background job with live progress + cancel (`/media/extract|status|stop`) → completion notification with per-category summary
  - **CLI**: `scripts/media_extract.py` for batch/headless use
  - RMMV: `www/{img,audio,movies}`; encrypted files (`.rpgmvp/.png_` …) decrypted with System.json’s encryptionKey, real extension restored by magic bytes
  - PGMMV: per-file Twofish decryption of `Resources/{img,audio,movies}` (reuses engines.pgmmv.crypto); plaintext passed through
  - Unity: AssetStudioMod `-m export` of Texture2D/Sprite/AudioClip/VideoClip (**works for Mono and IL2CPP alike** — assets are backend-agnostic); audio→wav and images→png by default; cancelling kills the subprocess but keeps already-exported files

```sh
uv run python scripts/media_extract.py <game_dir>                        # all categories → <game_dir>_media
uv run python scripts/media_extract.py <game_dir> -o <out> --kinds cg,audio
```

## API Cheat Sheet

| Method | Path | Description |
|--------|------|-------------|
| GET / POST | `/api/projects` | list (with progress stats) / create (auto engine detection) |
| GET / DELETE | `/api/projects/{id}` | detail / delete (cascades entries) |
| POST | `/api/projects/{id}/extract` | extract into DB (incremental merge, keeps translations) |
| POST | `/api/projects/{id}/inject` | inject `{mode: "patch"|"game", out_dir?, options?}` (Unity options: formats/font_ttf/font_names/lang; Tyrano: layout) |
| GET | `/api/projects/{id}/export?format=` | export `json` / `csv` / `mtool` (source→target JSON) |
| GET | `/api/projects/{id}/entries` | paged filter `kind/file/status/q/page/size` |
| GET | `/api/projects/{id}/stats` | status/kind/char-count stats |
| GET | `/api/projects/{id}/filters` | kind/file candidates |
| PATCH | `/api/entries/{id}` | edit translation/status (human edits auto-enter TM) |
| POST | `/api/entries/bulk-status` | bulk status change |
| POST | `/api/projects/{id}/translate` | start batch MT `{ids? / only_untranslated / include_mt / provider?}` |
| GET / POST | `/api/projects/{id}/translate/status|stop` | poll progress / stop |
| POST | `/api/projects/{id}/media/extract` | start asset-extraction background job `{kinds, out_dir?, audio_format?, image_format?}` |
| GET / POST | `/api/projects/{id}/media/status|stop` | poll (stage/done/total/report) / cancel |
| CRUD | `/api/glossary` | glossary (project_id=0 = global) |
| POST | `/api/glossary/import/preview` | import pre-check: stats + conflict list (no writes) |
| POST | `/api/glossary/import` | batch import (multipart: file + project_id + resolutions; unresolved conflicts skipped) |
| GET | `/api/fs/list?path=` | directory browsing (empty path = drive list; subdirs tagged with detected engine) |
| GET / PUT | `/api/settings` | settings read/write (synced to `config.json`; includes `skip_kinds`) |
| POST | `/api/settings/test` | LLM connectivity test |
| POST | `/api/settings/test-fallback` | probe free fallback providers (no save) |
| GET | `/api/projects/{id}/runtime/status` | RPG Maker runtime/Hendrix status |
| GET | `/api/projects/{id}/cheat/status` | Translator Cheat UI enhanced edition status/version/package info |
| POST | `/api/projects/{id}/cheat/install` | install/upgrade Translator Cheat UI enhanced edition `{dry_run, force}` |
| POST | `/api/projects/{id}/cheat/uninstall` | uninstall Cheat UI only `{dry_run, force}` |
| GET | `/api/projects/{id}/cheat/saves` | list MV/MZ save slots and summaries |
| GET / PUT | `/api/projects/{id}/cheat/saves/{slot}` | read/edit save (gold/items/weapons/armors/switches/variables) |
| POST | `/api/projects/{id}/cheat/saves/{slot}/restore` | restore a selected/latest backup `{backup?}` |
| POST | `/api/projects/{id}/runtime/sync-csv` | merge translations into `game_messages.csv` |
| POST | `/api/projects/{id}/runtime/install|check|uninstall` | call the local RPG Maker tools installer |
| GET | `/api/inventory?root=` | scan a game folder and classify localization status |
| GET | `/api/projects/{id}/import/candidates` | list existing translation files in the game dir |
| POST | `/api/projects/{id}/import/preview` / `preview-upload` | preview MTool JSON / CSV / TSV import |
| POST | `/api/projects/{id}/import/apply` / `apply-upload` | import into project DB and/or merge game CSV |
| GET | `/api/projects/{id}/names` | scan speaker names and missing translations |
| POST | `/api/projects/{id}/names/apply` | merge speaker-name translations into CSV |
| GET | `/api/projects/{id}/runtime/coverage?limit=&format=` | CSV exact/partial coverage stats; `format=csv` exports uncovered rows |

## Adding a New Engine

1. Create `backend/engines/<name>/` implementing the three `EngineAdapter` methods (see `rpgmaker/mv_mz.py`):
   - `detect(game_dir)` → engine id or None
   - `extract(game_dir)` → `(entries, meta)`, entry contract `{kind, file, json_path, context, source}`
   - `inject(game_dir, entries, out_dir, mode)` → inject result
2. Register in `ADAPTERS` in `engines/__init__.py`

The frontend needs **zero changes**: the workbench operates generically on kind/file/json_path.

## Adding a Translation Provider

- OpenAI-compatible (`/chat/completions`): just change the Base URL in Settings — no code
- Non-compatible APIs (DeepL, Baidu, …): add a class in `backend/translate/` implementing `translate_batch(items, glossary) -> {id: translation}` and wire it in `api/translate.py`

## Tests

The suite lives in `tests/` and runs as standalone scripts (no pytest): `uv run python tests/test_e2e.py`. Each API test spins up an isolated backend + mock LLM, so no real API key is needed. If your shell exports an HTTP(S)/SOCKS proxy, unset it for the test run — httpx inherits `ALL_PROXY` and then fails on `127.0.0.1` because `socksio` isn't a dependency. Real-game smokes are opt-in via `GT_TEST_*` environment variables (see `tests/README.md`) and self-skip when unset. The JS logic suite under `tests/js/` is executed by `node` (22+) and is skipped when node is missing. Coverage:

- **12-step E2E** (spins up an isolated backend instance + mock LLM; no real API key needed): settings connectivity → project creation/engine detection → extract → filter → human translation → glossary → batch MT (concurrent) → stats/CSV → inject → per-item content verification (command-chain expansion, index shifts, compact format) → patch read-back → TM hits
- **Per-engine integration**: PGMMV decrypt/inject/letterLayout; Unity AutoTranslator cache format / equal-length patch / font replacement full chain, IL2CPP DummyDll orchestration & caching; Tyrano asar IO / repack; Godot PCK parse / stream-repack / `.ks`+JSON extract+inject; asset extraction across three engines (real-game smoke tests auto-skip when the env vars are unset)
- **Cheats**: Cheat UI enhanced status/install/dry-run/forced upgrade/uninstall isolation; recollection/event scanning, single-event play, current-map batch condition completion with deduplicated snapshot restore, unlocked/locked filter; in-game save backup/auto backup/restore/prune; ValueLocks actor/enemy extensions and persistence; extra structured database/raw JSON overrides; MV/MZ and Unity ES3 offline save list/read/edit/backup/restore
- **Productization**: header-only local API token auth/Host guard, secret storage (0600 `secrets.json` by default, OS keyring only if you install `keyring`) with legacy fallback migration and config redaction, diagnostics bundle/log redaction, first-run wizard/tool detection, inject preview sandbox reuse/verify/auto-backup/pruning/force-confirmed rollback, multi-engine inject tests, configurable cached cross-engine QA, project overview/next-action, unified background task progress/cancel, context & glossary/TM suggestions, previewed find/replace, translation estimate & retry-failed, zh/en/ja UI switcher, release packaging script
- **API**: directory browsing, MTool export, glossary batch import with conflict arbitration, settings persistence, media-extraction background jobs

## Dependency Management (uv)

```sh
uv sync --all-groups                     # install/update all deps (incl. dev group)
uv add <pkg>                             # add a dependency (don’t hand-edit pyproject deps)
uv add --group dev <pkg>                 # add a dev tool
uv run <cmd>                             # run any command inside .venv, no activation needed
```

## Known Limits

- Tyrano: v1 does not extract text inside macro arguments (e.g. tags carrying a text param); `[iscript]/[html]` code blocks, `scenario/old/` backups, `_preview` drafts and pure-punctuation noise lines are excluded; asar repack is a streaming sequential copy (~tens of seconds for a 1 GB archive); if a release enables asar integrity checks and the repacked asar fails to boot, use the “extracted overlay directory” layout instead (an `app/` dir takes priority over the asar)
- Extraction scope/limits for RMMV: see the extractor’s docstring (route-embedded scripts, 357-deep nested params, etc.)
- PGMMV: text baked into images is out of scope (edit `Resources/img` separately); verify font-atlas rendering on device after letterLayout expansion; the `pgmdec` wheel targets win_amd64/py3.11 — other platforms follow the hints in `backend/engines/pgmmv/crypto.py`
- Unity: IL2CPP static extraction requires a configured Il2CppDumper (otherwise the error recommends the runtime route); if metadata is too new/encrypted or the dumper fails, try Cpp2IL / the AtiDev17 fork; large games need a full AssetStudioMod load (2.7 GB ≈ 2–4 min, extract request blocks); equal-length patch only covers byte-equal translations — others go through the AutoTranslator runtime route or manual UABEA editing; **AutoTranslator requires an all-ASCII game path** (with CJK paths every Mono HarmonyX hook fails, BepInEx#318); MTool does not support Unity, related artifacts removed
- Godot: unencrypted/uncompressed PCK v4 and Tyrano `.ks`/JSON titles only; encrypted PCKs and `.gdc`/`.scn` decompilation are out of built-in scope (use GodotPCKExplorer / GDRE Tools); repacking is a streaming whole-archive copy (tens of seconds for ~1 GB); verify the repacked PCK loads in-game on Windows/Proton
- Cheats: RPG Maker MV/MZ local single-player games only for now; the bundled enhanced edition includes upstream Cheat UI v1.14.1 (MIT, license/upstream notice preserved); in-game save backups require desktop NW.js; raw JSON editing has no field validation and may break game logic; the offline save editor covers gold/items/weapons/armors/switches/variables only — close the game before editing
- Asset extraction: first Unity export of a large game takes minutes and disk space (DAINSLAVE-class videos ≈ 2.7 GB; cached CG extraction < 5 s in practice); jobs run in background threads and are cancellable; Sprite and Texture2D overlap in atlases (filtering can be added later); job state lives in memory — a backend restart loses in-flight jobs (produced files remain)
- If a batch MT response count mismatches the input, the whole batch is marked failed (reduce batch_size or retry in UI)
- Single-user local tool: it binds `127.0.0.1` only and guards the API with a random per-launch token — that keeps stray local requests out, but it is **not** multi-user hardening. Don't put it behind a reverse proxy or rebind it to a LAN address.
- Cross-platform: PGMMV encrypted resources require the x86_64 wheel in `vendor/` (CPython 3.11); other architectures must build `pgmdec` from source. Unity AutoTranslator runtime patching remains Windows-only.
- Free fallback endpoints are unofficial and may change or rate-limit: MyMemory has an anonymous daily quota, and Google is unreachable from some networks. Fallback translations are per-line, do not receive the glossary, and are sent to third-party services; disable the feature in Settings if that is unacceptable.
- Hendrix runtime localization uses a **paid commercial plugin** (Sang Hendrix). The app only calls a local installer/plugin path; never commit or distribute the plugin. Existing `game_messages.csv` rows are merged and preserved by default.

## What This Repository Does **Not** Contain

This is a **tool**, not a patch pack. Nothing proprietary ships here:

- **No game data** — no ROMs, archives, `.rpgsave` files, screenshots of extracted assets, or project databases. `data/`, `config.json` and `secrets.json` are git-ignored by design.
- **No paid or redistributable plugins** — Hendrix (Sang Hendrix) is a commercial plugin; the app only drives a path you provide locally. Never commit or redistribute it.
- **Third-party binaries are download lists, not files** — AssetStudioMod, Il2CppDumper, GodotPCKExplorer and GDRE Tools must be fetched by the user from their upstream repositories.
- **Attribution that *is* bundled** — the enhanced RPG Maker cheat layer is an MIT-licensed fork of Cheat UI v1.14.1 (`backend/cheat/bundled/`, with `UPSTREAM.md` and `LICENSE-CheatUI.txt`), and `vendor/` holds MIT-licensed `pgmdec` wheels with their hashes. Keep those notices if you redistribute. Those components stay under their own licenses; the project's BUSL-1.1 license does not reach them (see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).

Localizing a game you do not own the rights to, or distributing extracted copyrighted assets, is on you. Use it on games you bought, for personal or authorized fan-translation work.

## License

[Business Source License 1.1](LICENSE) — in short:

- **Free for personal and non-profit localization.** You may read, run, modify and redistribute the code, and use it to translate games for yourself or for non-profit work.
- **Charging for it needs permission.** Selling this software or a derivative of it, or offering it to others as a paid hosted/embedded service, requires a commercial license — write to `2098415680@qq.com`.
- **Every version turns into GPL-3.0 two years after it is published.** The Change Date is per version, so nothing is ever revoked — it just becomes free later.
- **Versions 0.1.0 and 0.2.0 were published under MIT**, and that grant is irrevocable for copies already received. BUSL-1.1 applies from 0.3.0 onward.
- **Third-party components are unaffected** — Cheat UI, the `pgmdec` wheels, Vue/Vuetify/Axios and the bundled fonts keep their own MIT/Apache licenses, listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Contributors: by submitting a pull request you grant the maintainer the right to relicense your contribution, including under commercial terms. Without that, a project that is open today can never add a paid licence line later.
