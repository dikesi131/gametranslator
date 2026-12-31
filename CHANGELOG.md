# Changelog

## 0.3.1

### English localization (every layer)
- Backend user-facing messages translate now: `backend/i18n.py` adds `t(text)` keyed by the Chinese source string with a 272-entry English table. The locale comes from `X-GT-Locale` and is applied **before** the token check, so 400/401 bodies are localized too, and `jobs.start_job` copies the request context so background job titles, stages and errors follow the UI language instead of staying Chinese.
- Frontend: the last unwrapped literals are gone (`api.js` network errors included), and the Element Plus locale is bound to the UI language — pagination labels and empty-table text used to stay Chinese in an English UI.
- Help page prose moved out of `Help.vue` into `frontend/src/i18n/help/{zh-CN,en}.js`; the component only renders it (Japanese falls back to English). The English version is rewritten for English readers rather than translated sentence by sentence, and keeps all eight section anchors so deep links still work.
- The in-game enhanced Cheat UI panels are localized: `js/runtime/I18n.js` (`L("中文", params)`) plus a 352-key English table, driven by the **upstream** Cheat UI locale (the Appearance panel selector) rather than a second toggle. Chinese output is byte-identical to before the change.
- Guards: `tests/test_backend_i18n.py` (AST scan of every `raise` / `HTTPException` / message-shaped dict value, plus live zh/en responses), `testPanelLocalization()` in `tests/js/cheat_enhancements.test.mjs`, and a `--raw` mode for `scripts/check_i18n.mjs` that lists literals not yet wrapped in `t()`.

### Fixes
- A rollback whose game files changed externally returns **409** (`inject_ops.RollbackConflict`) instead of 400, and `InjectHistoryDialog.vue` branches on the status code instead of matching Chinese message text — that match would have broken as soon as the message translated.
- Chinese console prints no longer abort the process on a non-CJK Windows console: `run.py`, `backend/main.py` and `scripts/build_release.py` reconfigure stdout/stderr to UTF-8. This was the 0.3.0 release failure (cp1252 `UnicodeEncodeError`) and it would also have killed the packaged `GameTranslator.exe` before uvicorn started.
- `uv.lock` no longer pins every package to a mainland-China PyPI mirror (`mirrors.aliyun.com`); the registry is `pypi.org` again, with all 535 artifact hashes unchanged. CI was fetching the whole dependency tree through that mirror.

## 0.3.0

### License: MIT → BUSL-1.1 (source-available, not OSI open source)

- The project's own code is now under the Business Source License 1.1. Reading, running, modifying, redistributing and using it for personal or non-profit localization stays free; selling the software or a derivative of it, or offering it as a paid hosted/embedded service, now requires a commercial license (contact address is in `LICENSE`).
- Change Date is **two years per published version**, after which that version converts to GPL-3.0-or-later automatically. Nothing previously granted is revoked — it just becomes free later.
- 0.1.0 and 0.2.0 were published under MIT, and that grant is irrevocable for copies already received. BUSL-1.1 applies from this version onward.
- Bundled third-party components keep their own licenses and are outside the BUSL grant: Cheat UI v1.14.1 (MIT), `pgmdec` 0.6.0 wheels (MIT), Vue 2.7.16 / Vuetify 2.6.3 / Axios 0.26.1 (MIT), Roboto and Material Design Icons fonts (Apache-2.0). New `THIRD_PARTY_NOTICES.md` collects them plus the dependency audit (no GPL/LGPL/AGPL in either lockfile).
- `scripts/build_release.py` now ships `THIRD_PARTY_NOTICES.md` in release archives next to `LICENSE`.
- `pyproject.toml` declares `license = "LicenseRef-BUSL-1.1"` (the project is not built as a distribution, so this is metadata for scanners).

## 0.2.0

### Unity extraction fixes
- Recursively scan AssetStudioMod dump directories (Addressables/container assets under nested `Assets/` folders were previously skipped).
- Stop over-broad `name$` field filtering from dropping visible `speakerName` / `CharacterName` fields; allow single-character CJK text in explicit text fields; keep Cubism `Name`, Timeline `m_DisplayName` and `MotionName` filtered.
- Extract Mono backend `Managed/*.dll` `.NET #US` user string literals (character names, hardcoded UI/status templates) with framework/log noise filtering and template detection.

### Productization
- First-run onboarding wizard and external tool detection (`AssetStudioMod`, `Il2CppDumper`, dotnet, RPG Maker installer, bundled Cheat UI).
- Portable/release build scripts (`scripts/build_release.py`, PyInstaller spec, GitHub Actions template).
- Unified background task center with progress, cancellation, history and error reporting (translation, media extraction, text extraction, inject preview/execute).
- Inject preview sandbox, adapter validation, automatic game-file snapshots and one-click rollback history (with force-confirmation if files changed after inject).
- Cross-engine QA panel: same-as-source, leftover kana, control codes, glossary misses, duplicate source conflicts, length/whitespace warnings, CSV export.
- Project workflow overview with recommended next action.
- Local API hardening: per-launch token, localhost Host check, restricted CORS, token no longer accepted in URL query strings; download via authenticated Blob fetch.
- API key moved out of `config.json`/SQLite into optional keyring (Windows/macOS, or Linux with `GT_SECRET_BACKEND=keyring`) or 0600 `secrets.json` fallback; legacy plaintext keys migrate automatically.
- Rotating logs, sensitive-info redaction and diagnostics bundle export.

### Cheats / Save editing
- Bundled Translator Cheat UI enhanced edition (MIT fork of Cheat UI v1.14.1) with recollection/event assistant, unlocked/locked filter, current-map one-click condition satisfy, save backups, extended value locks, extra database editor and raw JSON editor.
- Offline save numeric editing for Unity Easy Save 3 `.es3` files (strict and lenient formats) with in-place literal replacement and backups.

## 0.1.0

- Initial localization workbench: extract / translate / review / inject for RPG Maker MV/MZ, PGMMV, Unity (Mono/IL2CPP), TyranoScript and Godot PCK.
- Glossary, translation memory, MTool/CSV/TSV import, media extraction, Hendrix runtime integration.
