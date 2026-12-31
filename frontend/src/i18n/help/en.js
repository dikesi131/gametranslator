// Help manual body (English). Rewritten for English readers, not a line-by-line translation.
// Block types mirror zh-CN.js: html / steps / table / alert / faq; rendering lives in views/Help.vue.
// Real file names (安装说明.txt, 简体中文.txt, セリフ集.txt) and commands stay verbatim.
export default {
  title: 'Help',
  subtitle: 'New to game localization? This guide covers the full path: create a project, translate, inject, run.',
  sections: [
    {
      id: 'sec-flow',
      nav: '1. Overview',
      title: '1. How game localization works',
      blocks: [
        {
          type: 'html',
          html: '<p>Making a foreign-language game playable in your language comes down to one loop: <b>take the text out of the game, translate it, put it back in</b>. Where text lives and how it is stored differs per engine, so every step has engine-specific handling. The full workflow:</p>',
        },
        {
          type: 'steps',
          steps: [
            { title: '1. Detect engine', desc: 'Find out whether the game is RPG Maker, Pixel Game Maker MV, Unity, etc.' },
            { title: '2. Extract text', desc: 'Parse all translatable strings from the game files into the Workbench' },
            { title: '3. Translate & review', desc: 'Machine translation as a baseline, then a manual pass; a glossary keeps names consistent' },
            { title: '4. Inject & package', desc: 'Write translations back into game data and produce patch files' },
            { title: '5. Test & run', desc: 'Copy the patch over the game folder and launch the game to verify' },
          ],
        },
        {
          type: 'alert',
          alertType: 'info',
          text: 'This workbench turns steps 2-4 into one place. Step 1 runs automatically when you create a project; for step 5 see section 6, "Injecting translations and running the localized game".',
        },
      ],
    },
    {
      id: 'sec-quickstart',
      nav: '2. Quick start',
      title: '2. Quick start (first-time checklist)',
      blocks: [
        {
          type: 'html',
          html:
            '<ol class="steps-list">' +
            '<li><b>Scan your game library first</b>: open <b>Game Library</b> in the sidebar, enter a folder (e.g. <code>~/telegames</code>) and scan. Games that already ship Chinese, have a Chinese patch, or contain a <code>翻译文件.json</code> (MTool translation file) / <code>game_messages.csv</code> are flagged — reuse existing translations via <b>Import</b> on the project instead of translating twice.</li>' +
            '<li><b>Configure the translation endpoint</b>: open <b>Settings</b> and fill in the LLM Base URL, API Key and model name (any OpenAI-compatible endpoint works: DeepSeek, Qwen, OpenAI, a local Ollama, ...). Set the source language to Japanese (or whatever the game uses) and the target language to your language. Click <b>Test connection</b> and save once it passes. No LLM? Enable <b>Translation fallback</b> to machine-translate through free providers that need no API key.</li>' +
            '<li><b>Create a project</b>: on the <b>Projects</b> page click <b>New project</b> at the top right, use <b>Browse</b> to pick the <b>game root folder</b> (the folder with the game exe, not the save folder) and create it. The engine is detected automatically; if detection fails, the error says why.</li>' +
            '<li><b>Extract text</b>: extraction starts right after the project is created, and you can re-run it any time from the row action <b>Extract</b> — it merges incrementally, so finished translations are never lost. The progress column shows the entry count when it finishes.</li>' +
            '<li><b>Batch machine translation</b>: open the project\'s <b>Workbench</b> and click <b>Translate all untranslated</b>. Code, plugin commands and other non-player-visible text is skipped (adjustable in Settings); translation-memory hits are reused and cost no quota. If the LLM fails or refuses, the item falls back to the free providers (Bing / MyMemory / Google; can be disabled in Settings).</li>' +
            '<li><b>Review by hand</b>: fix the machine translations row by row in the target column and use the keyboard shortcuts from the next section. Register character/place/skill names in the <b>Glossary</b> up front — batch translation follows it automatically.</li>' +
            '<li><b>Inject</b>: once you are happy with the review, go back to <b>Projects</b>, click <b>Inject</b> and choose an output mode (section 6) to get the patch. For RPG Maker MV/MZ you can instead generate/merge <code>game_messages.csv</code> in the <b>Runtime</b> panel and combine it with a Hendrix plugin you already own for runtime localization.</li>' +
            '</ol>',
        },
      ],
    },
    {
      id: 'sec-workbench',
      nav: '3. Workbench & shortcuts',
      title: '3. Workbench and keyboard shortcuts',
      blocks: [
        {
          type: 'html',
          html: '<h4>Entry states</h4><p>Every entry has one of four states: <span class="tag">Untranslated</span> → <span class="tag warning">Machine translation</span> (translated, waiting for review) → <span class="tag success">Reviewed</span>; entries you translate by hand are <span class="tag info">Done</span>. Change the state per entry from its dropdown, or select multiple rows and use <b>Mark selected</b> to update them in bulk.</p>',
        },
        {
          type: 'table',
          maxWidth: '640px',
          columns: [
            { prop: 'keys', label: 'Shortcut', width: '160' },
            { prop: 'desc', label: 'What it does' },
          ],
          rows: [
            {
              keys: '<code class="kbd">Ctrl + Enter</code>',
              desc: 'Saves the current translation and advances its state: Untranslated→Done (needs a translation), Machine translation→Reviewed; Done/Reviewed just save the text',
            },
            {
              keys: '<code class="kbd">Ctrl + ↓</code>',
              desc: 'Jump to the next translation field (wraps to the first entry of the next page; the current entry is saved on leave)',
            },
            {
              keys: '<code class="kbd">Ctrl + ↑</code>',
              desc: 'Jump to the previous translation field (wraps to the last entry of the previous page)',
            },
          ],
        },
        {
          type: 'html',
          html:
            '<h4>Other essentials</h4><ul>' +
            '<li><b>Autosave</b>: a translation field saves as soon as it loses focus — no save button needed.</li>' +
            '<li><b>Filtering</b>: the top bar filters by kind, file and state, and full-text searches source or target. When reviewing, filter State = Machine translation to see only entries that need a human pass.</li>' +
            '<li><b>A good review rhythm</b>: filter to Machine translation → fix an entry → <code class="kbd">Ctrl+Enter</code> marks it Reviewed and jumps to the next → the page advances automatically at the end. Stop any time; progress is already saved.</li>' +
            '</ul>',
        },
      ],
    },
    {
      id: 'sec-glossary',
      nav: '4. Glossary & translation memory',
      title: '4. Glossary and translation memory',
      blocks: [
        {
          type: 'html',
          html:
            '<ul>' +
            '<li><b>Glossary</b>: fixed translations for proper names (characters, places, skills...). Two scopes — Global (all projects) and Project (wins over Global) — with CSV / JSON bulk import. If an imported term already exists with a different translation, conflicts are listed one by one for you to resolve (keep old / use new / skip); nothing is silently overwritten.</li>' +
            '<li><b>Translation memory (TM)</b>: every sentence you translate and save is remembered and shared across projects. Re-encountering an identical source line (yes / no / return to title and other high-frequency strings) returns an instant translation and costs no model quota.</li>' +
            '<li>Batch translation sends the glossary to the model as a constraint, so <b>enter your main terms before running a batch</b>.</li>' +
            '</ul>',
        },
      ],
    },
    {
      id: 'sec-media',
      nav: '5. Game assets',
      title: '5. Extracting game assets (CG / audio / video)',
      blocks: [
        {
          type: 'html',
          html:
            '<p>The <b>Assets</b> action on each project row exports embedded images, audio and video in one click for all three supported engines, decrypting as needed (RPG Maker <code>.rpgmvp</code> etc., PGMMV Twofish encryption, Unity compressed texture decoding).</p>' +
            '<ul>' +
            '<li><b>What for</b>: edit CG images to replace in-picture text (text baked into images cannot be localized through injection); extract audio for re-voicing; extract video to build external or burned-in subtitles.</li>' +
            '<li><b>Output</b>: sorted into <code>cg / audio / video</code> subfolders, defaulting to a <code>media</code> folder next to the game directory; the path is configurable.</li>' +
            '<li>Extraction runs in the background — you can close the dialog and come back later. The first export of a large Unity game (several GB) takes a few minutes and can be cancelled at any time.</li>' +
            '<li>The same functionality exists as a CLI for batch work: <code>translator/scripts/media_extract.py</code>.</li>' +
            '</ul>',
        },
      ],
    },
    {
      id: 'sec-inject',
      nav: '6. Inject & run',
      title: '6. Injecting translations and running the localized game',
      blocks: [
        {
          type: 'html',
          html:
            '<h4>6.1 Two inject modes (all engines)</h4><ul>' +
            '<li><b>Patch directory (recommended)</b>: only changed files are written to the output folder, keeping the game\'s relative path structure. <b>The game files stay untouched</b>, so reverting is trivial.</li>' +
            '<li><b>Overwrite game</b>: modifies the game files in place. Use this only when you already have a full pristine backup.</li>' +
            '</ul>',
        },
        {
          type: 'alert',
          alertType: 'warning',
          text: 'The general way to run a localized game: copy everything from the patch output folder over the game root, preserving the directory structure, then launch the game exe as usual. To revert, restore from your pristine backup (by convention kept in games/<game>/original/).',
        },
        {
          type: 'html',
          html:
            '<h4>6.2 RPG Maker MV / MZ</h4>' +
            '<p>Injection produces modified <code>data/*.json</code> files (maps, common events, system text, ...).</p>' +
            '<ol class="steps-list">' +
            '<li>Inject (patch mode) → an output folder containing a <code>data/</code> subfolder.</li>' +
            '<li>Copy the whole <code>data</code> folder into the game\'s <code>www/</code> (or straight into the game root for MZ-style layouts) and choose "Replace/merge".</li>' +
            '<li>Launch the game — it is localized. No plugins or runtimes to install.</li>' +
            '</ol>',
        },
        {
          type: 'html',
          html:
            '<h4>6.3 Pixel Game Maker MV (PGMMV)</h4>' +
            '<p>Injection produces a plaintext <code>project.json</code> (the engine reads the file header to tell plaintext from encrypted — no re-encryption needed) and automatically extends the letterLayout font character set, without which Chinese would render as boxes.</p>' +
            '<ol class="steps-list">' +
            '<li>Inject → copy the produced <code>project.json</code> over the game\'s <code>Resources/data/project.json</code>.</li>' +
            '<li>Launch the game. If a rare glyph is missing, it falls outside the extended character set — report it and the set gets extended.</li>' +
            '</ol>',
        },
        {
          type: 'html',
          html: '<h4>6.4 Unity (Mono / IL2CPP) — four inject strategies</h4><p>Unity games vary a lot in structure, so the inject dialog lets you tick one or more strategies at once:</p>',
        },
        {
          type: 'table',
          columns: [
            { prop: 'name', label: 'Strategy', width: '150' },
            { prop: 'what', label: 'Output & mechanism', minWidth: '240' },
            { prop: 'how', label: 'How to make the game use it', minWidth: '260' },
          ],
          rows: [
            {
              name: 'AutoTranslator cache',
              what: 'Generates BepInEx/Translation/<lang>/Text/_AutoGeneratedTranslations.txt; the XUnity.AutoTranslator plugin replaces "source=target" pairs live at runtime',
              how: 'Install BepInEx + XUnity.AutoTranslator into the game root (unzip) and set the plugin\'s Language to the same language folder name used at inject time (e.g. zh-CN); then launch the game normally',
            },
            {
              name: 'Equal-length static patch',
              what: 'When a translation has the same UTF-8 byte length as the source, the game asset file (level*/sharedassets*, ...) is rewritten directly — zero plugin dependencies. Longer/shorter translations are skipped automatically (the count is reported)',
              how: 'Copy the same-named files from the output folder\'s *_Data over the game directory and launch the game',
            },
            {
              name: 'Font replacement',
              what: 'Swaps the data of a game font asset for a Chinese TTF of your choice (fixes missing glyphs / tofu boxes; TextMeshPro dynamic fonts pick it up immediately)',
              how: 'Just copy it over the matching assets file together with the patch; injection asks for a Chinese TTF/OTF path (Source Han Sans SC / Noto Sans SC recommended: the OFL license allows embedding and redistribution, and it is the same family as the NotoSansJP many Unity games already ship, so the look stays consistent. System fonts like Microsoft YaHei forbid redistribution — use them only as runtime fallback fonts)',
            },
          ],
        },
        {
          type: 'html',
          html:
            '<h4>6.4.1 Deploying the AutoTranslator route (when "AutoTranslator cache" was ticked)</h4>' +
            '<p class="muted small">Downloads (official GitHub Releases): <a href="https://github.com/BepInEx/BepInEx/releases/latest" target="_blank">BepInEx 5.x</a> (<code>BepInEx_win_x64_*.zip</code> for 64-bit games, <code>BepInEx_win_x86_*.zip</code> for 32-bit; the game root containing <code>UnityCrashHandler64.exe</code> means 64-bit, <code>UnityCrashHandler32.exe</code> means 32-bit); <a href="https://github.com/bbepis/XUnity.AutoTranslator/releases/latest" target="_blank">XUnity.AutoTranslator</a> — take <code>XUnity.AutoTranslator-BepInEx-*.zip</code> (for Mono games use the package without the IL2CPP suffix).</p>' +
            '<ol class="steps-list">' +
            '<li>Unzip <b>everything</b> from the BepInEx archive into the game root (the folder with the game exe).</li>' +
            '<li>Unzip XUnity.AutoTranslator into the game root as well (it merges into BepInEx/ and adds the plugins and Translation folders).</li>' +
            '<li>Copy the <code>BepInEx/Translation/</code> tree from the inject output into the game\'s <code>BepInEx/</code> (merge).</li>' +
            '<li>Launch the game once, then quit — this generates <code>BepInEx/config/AutoTranslatorConfig.ini</code>.</li>' +
            '<li>Edit that config: <code>Language=zh-CN</code> (must match the folder name under the patch\'s Translation/); <code>FromLanguage=ja</code> (the game\'s original language); leave <code>Service</code> empty for fully offline cache translation with no network calls.</li>' +
            '<li>In the same config set <code>FallbackFontTextMeshPro=Microsoft YaHei</code> (or any Chinese system font you have installed): when the game font lacks glyphs for the translation (ellipses, ～, or simplified characters showing as boxes), AutoTranslator falls back to that TMP font and fills the glyphs at runtime — <b>no game asset changes required</b>. This is the officially recommended fix for tofu boxes from live translation.</li>' +
            '<li>Launch again; text is replaced live. On problems, check <code>BepInEx/LogOutput.log</code>.</li>' +
            '</ol>' +
            '<p class="muted small">After injection the output folder also contains 安装说明.txt (installation notes) — the steps above, tailored to the strategies you actually ticked. Recommended combo: <b>equal-length static patch + font replacement</b> (no plugins, works out of the box), with AutoTranslator covering the entries whose lengths differ.</p>',
        },
        {
          type: 'alert',
          alertType: 'warning',
          text: 'The game must live under a pure-ASCII path (no CJK characters): because of a known Mono bug (BepInEx#318), AutoTranslator\'s text hooks silently fail to install otherwise and nothing gets translated (symptoms: the game still shows the original text, and BepInEx/LogOutput.log is full of HarmonyX patch failures). If the path contains double-byte characters, move the whole game to an ASCII path (e.g. D:\\Games\\XXX) before installing the patch.',
        },
        {
          type: 'alert',
          alertType: 'info',
          text: 'IL2CPP Unity games: configure Il2CppDumper under Settings → Engine tools (an executable, or the .dll plus dotnet). Extraction then generates DummyDll first and hands it to AssetStudioMod; everything after that works the same as Mono. Without a dumper, fall back to the BepInEx 6 IL2CPP + XUnity.AutoTranslator runtime route.',
        },
        {
          type: 'html',
          html:
            '<h4>6.5 TyranoScript</h4>' +
            '<p>Injection adapts to how the game ships its data. <b>Loose folder</b> (data already unpacked): translated <code>.ks</code> script files are written preserving relative paths — copy them over the game\'s folders. <b>asar package</b> (data inside <code>resources/app.asar</code>): pick one of two options in the inject dialog:</p>' +
            '<ul>' +
            '<li><b>Repack app.asar</b> (default): produces a single app.asar patch; the original is backed up before being replaced.</li>' +
            '<li><b>Unpack to an override directory</b>: fully unpacks to a translated <code>app/</code> folder; placed under the game\'s <code>resources/</code> it loads in preference to the asar (this sidesteps asar integrity checks in some releases), and deleting the folder reverts everything.</li>' +
            '</ul>' +
            '<p class="muted small">Tyrano renders through HTML, so <b>there are no missing-glyph issues</b>. Text is extracted line by line from <code>data/scenario/*.ks</code> (dialogue lines and #speaker lines); inline [l]/[p]/[r] control tags are kept in place on injection. Author backups (scenario/old/) and _preview drafts are skipped automatically.</p>',
        },
        {
          type: 'html',
          html:
            '<h4>6.6 Godot (Tyrano .ks / JSON inside the PCK)</h4>' +
            '<p>Unencrypted Godot 4 <code>*.pck</code> files are supported: TyranoScript scenarios at <code>tyrano/data/scenario/**/*.ks</code> (kind=<code>tyrano_text</code> / <code>tyrano_name</code>) plus <code>title</code>/<code>name</code> fields in chapter/recollection JSON (kind=<code>godot_json</code>).</p>' +
            '<ol class="steps-list">' +
            '<li>Inject (patch mode) → the output folder gets a new <code>*.pck</code> plus 安装说明.txt (installation notes); copy it over the same-named PCK in the game root.</li>' +
            '<li>Overwrite mode repacks the PCK in place, first backing it up as <code>*.pck.bak-telegames</code>.</li>' +
            '<li>Repacking rewrites only the touched .ks/JSON files; everything else is streamed out byte-for-byte, so no other PCK content changes.</li>' +
            '</ol>' +
            '<p class="muted small">Only unencrypted, uncompressed GDPC/PCK v4 is supported; encrypted PCKs are rejected — unpack them first with GodotPCKExplorer or GDRE Tools. Godot games run fine under Proton on Linux, but boot-test a repacked PCK on the real setup.</p>',
        },
        {
          type: 'html',
          html:
            '<h4>6.7 About MTool (note: no Unity support)</h4>' +
            '<p>The MTool author has stated clearly that <b>Unity is not supported</b>, so the workbench offers no MTool output for Unity projects, and the row action Export → MTool format only appears for non-Unity projects (for engines MTool itself supports — defer to MTool\'s official docs). For Unity runtime translation use the AutoTranslator route from 6.4; for a plugin-free setup use equal-length static patch + font replacement.</p>',
        },
        {
          type: 'html',
          html:
            '<h4>6.8 Cheats and save editing (RPG Maker MV/MZ)</h4>' +
            '<p>The <b>Cheats</b> action on an RPG Maker project opens a dialog with two tabs:</p>' +
            '<ul>' +
            '<li><b>Translator Cheat UI (Enhanced)</b>: uses the bundled enhanced package by default (MIT-licensed fork of Cheat UI v1.14.1; a single <code>cheat/</code> folder plus one <code>main.js</code> loader avoids conflicting panel installs). It detects what is installed (nothing / upstream Cheat UI / enhanced edition), checks file consistency and update hints, and supports install, upgrade to enhanced, repair, uninstall and dry-run; the old <code>cheat/</code> folder is backed up as <code>cheat.bak-telegames/</code>; uninstalling does not touch Hendrix/CSV. The Cheat UI source package in Settings is only an advanced external override.</li>' +
            '<li><b>In-game enhancement panels</b>:<ul>' +
            '<li><b>Recollection / event helper</b>: scans every event on the map (including hidden ones whose conditions are unmet) with condition and command summaries, keyword and cross-map matching; filter by all events / likely recollections / unlocked / locked, with counts of unmet conditions; "satisfy likely recollection conditions on this map" in one click (merged, deduplicated snapshot — one restore undoes everything, no events are executed); you then decide per event: play this event page, satisfy its appearance conditions, teleport next to it, inspect the analysis, or run its linked common event. Condition snapshots can be restored; there is deliberately no batch playback.</li>' +
            '<li><b>Save backup / auto backup</b>: manual snapshots, post-save and timed backups, retention pruning, full-set or single-file restore with an automatic safety backup before every restore (works on desktop NW.js).</li>' +
            '<li><b>Value locks</b>: on top of gold / items / switches / variables / states / timers, locks actor/enemy HP/MP/TP, levels/EXP and the 8 parameters, managed centrally.</li>' +
            '<li><b>Extra database / raw JSON editor</b>: structured editing of actors, items, weapons, armors, states and common-event base fields; the raw JSON view edits single records across 15+ database tables (including plugin-defined fields) with validation, import/export and reset. Overrides apply only at runtime and persist through your saves — the game\'s data files are never modified.</li>' +
            '</ul></li>' +
            '<li><b>Save editor (translator)</b>: pick a <code>file*.rpgsave</code> (MV) or <code>file*.rmmzsave</code> (MZ) and edit money, items, weapons, armors, switches and variables. Item/switch/variable names are read from the game\'s <code>data/*.json</code>. Every save first backs up to <code>save/_translator_backups/</code>, and restoring from a backup takes another safety backup of the current file.</li>' +
            '<li><b>Unity offline numeric editing</b>: the <b>Cheats</b> action on a Unity project opens the <b>Numeric save editing</b> tab; from <code>*_Data/app.info</code> it scans Easy Save 3 plaintext saves (<code>*.es3</code>) under Proton <code>compatdata</code> at <code>AppData/LocalLow/&lt;company&gt;/&lt;product&gt;</code> and in native Unity save locations. Editable int/float paths are listed and replaced in place, preserving the file format; writes are backed up first to <code>_translator_backups/</code> next to the save, and restores create a safety backup too. Currently only numeric fields in <code>.es3</code> files — checksummed/nested-JSON saves like ForestWorld and registry PlayerPrefs are not supported yet.</li>' +
            '</ul>',
        },
        {
          type: 'html',
          html:
            '<h4>6.9 Workflow, QA, inject preview and safety</h4><ul>' +
            '<li><b>First run and secrets</b>: the first launch shows a setup wizard and detects external tools; the API key goes to the OS keyring (Windows/macOS, or on Linux with <code>GT_SECRET_BACKEND=keyring</code> set explicitly) or a 0600 <code>secrets.json</code> — never into <code>config.json</code>. The local API requires an access token generated by the launcher (passed via the URL hash so it never reaches access logs or download links); Settings can export a redacted diagnostics bundle.</li>' +
            '<li><b>Project workflow dashboard</b>: the top of the Workbench shows the Extract → Translate → Review → QA → Inject pipeline status with a suggested next step; <b>Background Tasks</b> at the top right tracks extraction/translation/asset jobs with progress, cancellation and errors.</li>' +
            '<li><b>Inject preview and rollback</b>: click <b>Preview changes</b> to see which files would be written and whether each is new/modified/unchanged/error; Overwrite-game backs up every touched file first, verifies the result, and one-click rollback is available in <b>Inject history</b>. With patch-directory mode, just delete the output folder.</li>' +
            '<li><b>Cross-engine QA</b>: flags translations identical to the source, leftover kana, mismatched control codes/placeholders, ignored glossary terms, inconsistent translations of the same source, abnormal length growth, stray leading/trailing whitespace and untranslated entries. Supports filtering, jumping to the entry and CSV export; individual rules can be disabled and the length warning multiplier tuned in Settings.</li>' +
            '<li><b>Workbench extras</b>: an entry\'s <b>Context</b> panel shows surrounding lines, glossary suggestions and TM/same-source variants with one-click replace/append; <b>Find and replace</b> supports scope/field/regex with previews and count validation; batch translation shows an estimate up front and failed runs can retry only the failures; inject previews reuse the sandbox result and run as background tasks, and old backups are pruned by a retention count.</li>' +
            '</ul>',
        },
        {
          type: 'alert',
          alertType: 'warning',
          text: 'Close the game before editing saves; the raw JSON editor does no field validation and can break game logic; Cheat UI / recollection helper / database editing work only on RPG Maker MV/MZ, and Unity offline numeric editing covers only .es3 plaintext numeric fields.',
        },
      ],
    },
    {
      id: 'sec-faq',
      nav: '7. FAQ',
      title: '7. Frequently asked questions',
      blocks: [
        {
          type: 'faq',
          items: [
            {
              q: 'After injection, CJK text or punctuation shows up as boxes (□) in the game?',
              a: 'The game font lacks those glyphs — live translation introduces characters the game never displayed, which is the most common trigger. Unity + AutoTranslator route: set <code>FallbackFontTextMeshPro=Microsoft YaHei</code> in <code>BepInEx/config/AutoTranslatorConfig.ini</code> (a runtime fallback font fills in missing glyphs; see 6.4.1). Plugin-free static-patch route: tick <b>Font replacement</b> at inject time and point it at a full-glyph CJK TTF. To diagnose, search <code>Player.log</code> for "not found in the" — it names the missing codepoints and the font.',
            },
            {
              q: 'Creating a project fails with "engine not recognized"?',
              a: 'Double-check you picked the <b>game root folder</b>. Expected markers: RPG Maker MV/MZ has <code>www/</code> or <code>data/System.json</code>; PGMMV has <code>Resources/data/project.json</code>; Unity has <code>UnityPlayer.dll</code> and an <code>xxx_Data</code> folder; TyranoScript has <code>tyrano/</code> + <code>data/scenario</code> or <code>resources/app.asar</code>; Godot has a <code>*.pck</code> starting with the <code>GDPC</code> magic. Other engines (Kirikiri, Ren\'Py, Unreal, ...) are not supported yet — the wikis/ folder has engine guides for manual handling.',
            },
            {
              q: 'Which engines do the cheat features support? Can they corrupt my save?',
              a: 'Currently only RPG Maker MV/MZ projects. Cheat UI installs/upgrades from a local source package and backs up the existing <code>cheat/</code> folder and <code>main.js</code> first; the save editor touches only money, items, weapons, armors, switches and variables, and auto-backs-up to <code>save/_translator_backups/</code> before writing, with restore support. Close the game before editing saves. Cheat UI\'s force-replace and custom plugins that change the save format are still cases where you should keep your own full backup.',
            },
            {
              q: 'Fewer entries were extracted than the game actually shows?',
              a: 'The Workbench only extracts text that can be located and safely injected. Out of scope: text baked into images (use the <b>Assets</b> button to export CG, then edit the images), subtitles burned into video, and strings hardcoded in code by some engines. Unity IL2CPP games need Il2CppDumper configured under Settings → Engine tools before static extraction works.',
            },
            {
              q: 'Batch machine translation errors out or keeps failing?',
              a: '1) In Settings click <b>Test connection</b> to check Base URL / API Key / model name. 2) If the model returns unstable output, lower the batch size (e.g. to 5). 3) If your network needs a proxy, configure it at the system/terminal level before starting the server. With <b>Translation fallback</b> enabled, failed items automatically retry via the free providers — use <b>Test free providers</b> in Settings to see which one works. Failed items are not lost; re-run after fixing (already-translated ones hit the TM and are not charged twice).',
            },
            {
              q: 'RPG Maker: should I use Runtime localization or plain Inject?',
              a: 'Plain Inject modifies data/*.json directly and yields a distributable patch — the right choice for most MV/MZ games. Runtime localization has the Hendrix plugin read game_messages.csv without touching the data JSON — useful when plugins rewrite text dynamically or you want to keep the original data. Hendrix is a paid commercial plugin: use only your own license and never ship it inside a patch. The <b>Runtime</b> panel on the project merges the CSV and installs/checks/uninstalls your local plugin copy, backing up before any write.',
            },
            {
              q: 'The game already has Chinese or an existing translation file — what now?',
              a: 'Scan it in <b>Game Library</b> first: built-in language tables (e.g. StreamingAssets/Lang/简体中文.txt), BepInEx Chinese patches, Hendrix CSVs and MTool translation files are all flagged. MTool JSON / game_messages.csv / TSV can be previewed and merged via <b>Import</b> on the project: exact matches fill project entries, fragment-level translations merge into game_messages.csv; MTool_Meta metadata rows are skipped automatically.',
            },
            {
              q: 'What happens with StreamingAssets/Lang tables in Unity games?',
              a: 'If the game ships `StreamingAssets/Lang/简体中文.txt` or similar `ID = text` tables, translator extracts them as unity_lang entries (the Japanese source comes from the # comment on the previous line or from セリフ集.txt). At inject time tick <b>Write back language tables (StreamingAssets)</b>: only the text after = changes, and comments, section headers, BOM and line endings are preserved. Font charset noise (SDF/CharacterTable) is filtered automatically.',
            },
            {
              q: 'How do I know what is still untranslated in runtime localization?',
              a: 'In the project\'s <b>Runtime</b> panel run <b>Coverage check</b>: it counts exact matches, Hendrix Partial Matching fragment hits and uncovered entries (with kana counts), lists leftover samples, and offers <b>Export uncovered CSV</b>. After filling the gaps, run the CSV write/update again.',
            },
            {
              q: 'What are the free fallback providers? Do they cost money?',
              a: 'Settings → <b>Translation fallback</b> is on by default and uses the free Bing / MyMemory / Google web endpoints — no API key, no charges. They are unofficial endpoints though: they may rate-limit or break; MyMemory caps anonymous daily volume, and Google is unreachable from some networks. Fallback translates line by line, ignores the glossary, and sends the text to third-party public endpoints — turn it off if that is unacceptable and stick to the LLM.',
            },
            {
              q: 'Injected Chinese shows as tofu boxes (another angle on the glyph problem)?',
              a: 'Same root cause, engine-specific fix: Unity games — tick <b>Font replacement</b> at inject time and give a Chinese TTF path; PGMMV — injection already extends the font character set, a remaining missing glyph is a rare case, just report it; RPG Maker MV/MZ — the system font renders CJK, so boxes are unlikely.',
            },
            {
              q: 'How do I get the pristine game back?',
              a: 'Patch-directory injection never modifies game files — delete the patch files you copied over, or restore from your pristine backup. By convention this workspace keeps every game\'s original at <code>games/&lt;game name&gt;/original/</code>.',
            },
            {
              q: 'How do I start/stop the server? The page will not open on a new port?',
              a: 'Start: <code>cd translator</code> then <code>uv run python run.py</code> (default http://127.0.0.1:8765; use --port to change it). Stop: close the window or press Ctrl+C. All data lives in the backend database, so restarting the server loses nothing.',
            },
            {
              q: 'Will re-extracting overwrite translations I already finished?',
              a: 'No. Re-extraction merges incrementally: entries are matched by file + location path + kind, existing translations and states are kept, and only source texts and new entries are updated. Safe to re-extract after a game update.',
            },
          ],
        },
      ],
    },
    {
      id: 'sec-data',
      nav: '8. Data & privacy',
      title: '8. Data and privacy',
      blocks: [
        {
          type: 'html',
          html:
            '<ul>' +
            '<li>The tool runs <b>entirely locally</b>: the server binds to 127.0.0.1 only, there are no accounts and no cloud uploads. Outbound requests come in two kinds: the LLM endpoint you configure, and the optional free fallback providers (Bing / MyMemory / Google, which receive the text to translate) — the latter can be switched off.</li>' +
            '<li>Projects, translations, glossary and translation memory all live in <code>translator/data/translator.db</code> (a single SQLite file): copy it for a full backup; delete it to reset (Settings are restored automatically from config.json).</li>' +
            '<li>The API key is stored in <code>translator/config.json</code> — do not share that file or commit it to a repository.</li>' +
            '<li>Patch-directory injection and asset extraction are <b>read-only</b> with respect to your game files.</li>' +
            '</ul>',
        },
      ],
    },
  ],
}
