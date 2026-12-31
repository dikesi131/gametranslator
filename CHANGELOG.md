# Changelog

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
