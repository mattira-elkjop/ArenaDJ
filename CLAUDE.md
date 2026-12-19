# Arena DJ: project notes for Claude Code

Read this first. It covers what the app is, how it's built, the rules the owner cares about, and how to ship changes. It was written at the end of a long claude.ai session that built most of the app (April–December 2026).

## What this is

Arena DJ is a free, browser-based music controller for ice hockey arenas. Volunteer parents doing *talkoot* (volunteer work) at junior games press one button per game moment (goal, power play, intermission…) and the right song plays from YouTube, starting at a chosen point, with automatic fades. It replaces the "scroll through a Spotify playlist while the goal cheer dies" workflow.

- **Owner:** Matti Rantakangas (Finland). Contact for the app: matti.rantakangas+arenadj@gmail.com
- **Live site:** https://mattira-elkjop.github.io/ArenaDJ/ (GitHub Pages, served from `main`, repo root)
- **Licence:** CC BY-NC 4.0
- **Audience:** non-technical volunteer parents. Simplicity beats features; avoid adding buttons ("I don't want too many buttons").
- **Languages used with users:** Finnish and Swedish clubs (Ostrobothnia), English UI.
- **Business idea (not active yet):** free community version; clubs could later pay an annual fee for a branded version via `?team=<id>` (see Team branding). Commercial use is "far away", so don't optimise for it.

## Repo layout

| Path | What |
|---|---|
| `index.html` | **The whole app**: HTML + CSS + JS in one file (~6,300 lines). No build step, no framework, no dependencies besides the YouTube IFrame API and Google Fonts. |
| `sw.js` | Service worker, network-first (cache name `arena-dj-v4`). Bump the cache name only if caching behaviour changes. |
| `manifest.json`, icons, screenshots | PWA install metadata (relative paths). |
| `arena-dj-settings.json` | Default song library (v7 format, 154 songs). Fetched on first launch (empty library), by "Reset to Default" and by "new setup from the built-in library". |
| `teams/<id>.json` + logo | Club branding for `?team=<id>`. The id is the file name and is **case-sensitive** (`?team=Example`, `?team=malaxif`, `?team=vaasansport`). |
| `README.md`, `LICENSE` | Public-facing docs. |
| `tools/smoke_test.py` | Headless browser smoke test (see Testing). |

## Architecture (inside `index.html`)

Order in the file: `<style>` → app HTML (`#app`: nav, now-playing bar, pages) → **all modal HTML** → YouTube IFrame API script → the main `<script>`. Modals sit *before* the script on purpose: an earlier bug left `getElementById` returning null at init. Keep new modals above the script.

### Core state (top of the main script)
- `songs`: array of `{id, title, videoId, event, startAt, duration, teams?}`, or for a music file `{id, title, file:{name, size, path?, copy?, gainDb?, dur?}, event, …}` (no `videoId`; see Local music files). Identity for dedupe/broken/missing is `songKey(s)`, never `s.videoId`. One entry per (song × event); the same video can appear under several events. `duration: 0` means "use the default". Warm-up songs always play in full (`stripWarmupTiming`).
- `globalConfig`: `{defaultDuration, fadeDuration, fadeInDuration, announceFadeDuration, uiScale:'auto'|number}`.
- `kbdConfig`: event id or action id → key combo string (`serializeKey`, e.g. `"Ctrl+Shift+ArrowRight"`).
- `layoutConfig`: desktop button grid, `[{cols:1-4, size:'S'|'M'|'L'|'XL', cells:[eventId|null]}]`. `null` = `DEFAULT_LAYOUT`. **An event in no cell is a hidden button** (`hiddenEventIds()`, `isEventHidden()`): not rendered (desktop or phone), its shortcut doesn't fire, its songs stay. `sanitizeLayout()` (load + import) turns unknown/duplicate ids into empty cells. Arrange mutators must use `editableLayout()` (never mutate `DEFAULT_LAYOUT`).
- `eventNames`: `{eventId: {label, sub}}`, user renames of buttons.
- `teams`: `[{id, name}]`. Ids look like `t_<uid>`, are stable and are never shown in the UI.
- `matchup`: `{home, away, ts}`, tonight's teams (see below).
- Playback: `eventQueues`, `eventQueuePos`, `nextSong`, `currentSong`, `currentEventId`, `isPaused`, scrubber vars.

### Events (`EVENT_DEFS`, 11 fixed ids)
`match_intro, warmup (fullPlay), intermission, final, goal_home, goal_away, pp_home, box_home, timeout, hit, maintenance`. Colours per event come from `getPillColor` / `.evt-*` classes. **The coloured top bar on each button must stay the event colour, not the team colour** (owner's explicit request).

### Storage
localStorage keys, all accessed through the `LS` shim (it survives Safari private mode / blocked storage) and read with `lsGet()` (validated per key, so one corrupt key falls back to its default instead of breaking everything): `arenaDJ_songs, _config, _kbd, _layout, _eventNames, _teams, _matchup, _ytApiKey, _adsDismissed, _libraryEmptied, _setups, _setup_<id>, _iosNoticeDismissed, _lastExport, _lastEdit, _buzzer`. `LS.setItem` reports a failed write (quota, blocked storage) through `window.__onStorageFail`, which shows the storage notice.

**Setups (profiles), v9:** `arenaDJ_setups = {active, list:[{id,name}]}` (absent = one implicit setup, no UI). The **active** setup's data always lives in the normal keys, so nothing else in the app knows about setups. Every other setup is a snapshot `arenaDJ_setup_<id> = {songs, layoutConfig, eventNames, playback:{PLAYBACK_KEYS}}`. Per setup: songs, layout/hidden buttons, event names, the 4 playback timings. New setups start as a copy, empty, empty-but-keep-team-goal-songs (`teamgoals`: team-tagged goal_home/goal_away songs copied with new ids), or the built-in library. Team tags travel with songs; copies are independent (no syncing between setups, on purpose). Shared: teams, kbdConfig, API key, uiScale, matchup. `switchSetup()` writes the outgoing snapshot (verified, throws if storage is full), flips `active`, applies the incoming one via `applySnapshot()` (runs it through `migrateImport` so bad data can't break the app), then deletes the incoming snapshot. If a snapshot exists for the *active* id at load, a switch was interrupted and `loadSetups()` restores from it. Edits that must reach every setup (deleting a team) use `forEachStoredSetup()`. The Live page `Setup ▾` lives in the matchup bar and shows only with 2+ setups.

**Empty library vs first launch:** init fetches the default library when `songs` is empty *unless* `arenaDJ_libraryEmptied` is `'1'`. That flag is set only by deliberate emptying (✕ Clear Library, deleting the last song, importing a file with zero songs) via `markLibraryEmptied()`, and removed by `save()` whenever songs exist and by Reset to Default. A failed first-launch fetch doesn't set it, so it retries next time. Reset to Default keeps the user's `globalConfig` (`loadDefaultSongs(true)`); the file's playback defaults apply on first launch only.

### Settings file (export/import)
Exported JSON (one setup = one file): `{songs, globalConfig, kbdConfig, layoutConfig, eventNames, teams, version, setupName?}`. "Export all" writes a bundle `{kind:'arena-dj-setups', version, activeSetup, setups:[{name, songs, globalConfig, layoutConfig, eventNames}], kbdConfig, teams}` (`isBundle`, `migrateBundle`, `importBundle`: adds setups, never replaces). Importing merges teams (`mergeTeams`: same id or same name = same team; song tags remapped) instead of replacing them, because other setups' songs reference team ids. **`CURRENT_VERSION = 10`** (v8→v9 and v9→v10 are no-op steps; old apps reject newer files with the clear "newer version" message). `migrateImport` keeps a well-formed `song.file` (`name` + `path` or `copy`; other keys stripped) and deletes a malformed one. Import runs `migrateImport()`: an ordered `MIGRATIONS` table (keyed by the *old* version) plus structural validation (drops malformed songs, unknown event ids, invalid layouts and dangling team tags; rejects files from a newer version with a clear message). The matchup is deliberately not exported.

Export uses the native "Save as" picker (`showSaveFilePicker`, Chrome/Edge desktop) with a dated default name, falling back to an in-app file-name dialog plus a normal download.

### Playback
- One hidden YouTube IFrame player (`player`). `playSong(song, eid)` → `loadVideoById({startSeconds})`, fade-in, scrubber, `scheduleAdvance()` for clip end and fade-out, then `autoAdvanceToNext`.
- **Skip fade:** `skipToNext` (⏭ zone, swipe, Next-song shortcut) fades the current song out over `SKIP_FADE_SECS` (1 s) when it is audibly playing, then `playNextNow` starts the next with the normal fade-in; a second press during the fade (`skipFadeEid`) skips at once; paused/idle and iOS (ignores `setVolume`, `IS_IOS`) skip instantly. Clip end already does fade-out (`fadeDuration`) → next with fade-in. Event switches cut on purpose (goal songs must hit immediately). The delayed fade-in start is cancellable (`fadeInStartT`, cleared by `clearTimers`). `resumePlayback` restores volume 100 when there is no fade-in (a pause can interrupt a fade).
- Shuffle queue per event: `buildQueue` → `consumeNext` / `peekNext`. **Always get an event's songs through `poolFor(eid)`**, never `songs.filter(s=>s.event===eid)`, because goal pools depend on the team matchup.
- **Pre-roll ad and buffering compensation:** the clip window is wall-clock based, so `tickProgress` re-anchors it (`resyncWindowTo`) on the first frame and when the player time jumps to the song's start point (end of an ad). User seeks call `noteUserSeek()` so they aren't mistaken for ads.
- **YouTube errors** (`onYTError`): the song is marked broken for the session (⚠ in the library), shuffle skips it, playback auto-advances, and it stops after 3 failures in a row.
- Keyboard: one global `keydown` handler. It **ignores any key typed into an input, select, textarea, contenteditable or anything inside `.up-next-dropdown`**. Keep that guarantee: users type song names in search boxes during games.

### Local music files (v10, Dec 2026)
- Songs can be files on the device, mixed with YouTube songs everywhere (buttons, setups, teams). `isLocal(s)` = has `file` and no `videoId`.
- **Where the audio lives (automatic):** `FOLDER_MODE` (Chrome/Edge desktop: `showDirectoryPicker` + `showOpenFilePicker`, not Android): the user picks a music folder once (`chooseMusicFolder`; handle stored in IndexedDB `arenaDJ_media`/`kv`/`folder`); a song stores only `file.path` relative to it and is read from disk at play time (`getSongBlob` → `fileAtPath`). Read permission is re-checked each session (`refreshFolderPerm`); if it isn't granted, a notice offers **Allow** (`allowMusicFolder`, needs a click). Other browsers, and files picked from outside the folder, get a copy in IndexedDB `blobs` (`file.copy` = `c_<uid>`, written by `storeFileItem` at add time). The original file is never modified: clip/fades are settings.
- **Engines:** `localEngine` (one `<audio>` → `MediaElementSource` → `GainNode`) mimics the YouTube player's method names. Playback code calls `P()` (the engine for `currentSong`) and `pOK()` instead of `player`/`ytReady`; `playSong` stops the other engine. Gain fades work on iOS (`navigator.audioSession.type='playback'` so the ring switch doesn't mute). `localEngine.unlock()` runs on the first tap/key so later automatic plays are allowed. `file.gainDb` (≤0, ≈ −14 LUFS target, gated RMS without K-weighting) is measured in the background after adding (`measureNewFiles`).
- **Missing files:** `checkLocalFiles()` (debounced from `save()`, at init, after folder changes) fills `missingFiles[songKey]` without prompting; ⚠ in library, skipped by `buildQueue` via `isUnplayable`. Notice **Find files** → `findMissingFiles`: folder mode re-picks the folder and scans it by file name (`scanFolder`), other browsers pick the files again (`#relink-file-input` → `relinkFromFiles`, stores copies). Both match by name first, then by exact size, but only when the size is unique on both sides (never guess between two same-size songs). `relinkSongs(map,msg)` fixes every setup (`msg===''` = silent). **Manual fix:** 📂 `.btn-locate` on missing songs in the library, and "Change file…" in edit mode → `locateSongFile(id)` → `useLocatedFile`. Owner's rule: the user is in control, so a file of a different size is used anyway, with a warning toast ("might not be the same song or file", old→new size and length) and UNDO. In folder mode the folder permission must be granted first. `file.dur` (seconds) comes from `measureFile` / `fileDuration` / first play and is used only for that comparison. Toasts with an action wrap (`#toast.has-action`).
- **Offline:** `youtubeDown()` (offline, or YT API not ready 20 s after load) makes `isUnplayable` skip YouTube songs when a button also has playable files; `online`/`offline` events reset the queues (`onNetworkChange`). Playback failures of both kinds go through `handlePlaybackFailure` (3 in a row → stop).
- Add Song modal: tab **📁 From this device** (`asmRenderFilePane`, `asmPickFiles`, `asmFilesChosen` → `asmUseItems`): one file → local preview (`#asm-audio`, `asmLocalPreview`, scrubber via `asmP()`/`asmPReady()`); several → bulk list where each item has its own `events`/`teams` Sets and a `sel` flag (`asmRenderBulk`, `asmBulkToggle` with Shift-range, `asmBulkSelect`); the event/team ticks show and change the *selected* items (`asmBulkApply`, `asmBulkSyncChecks`: ticked = all selected have it, dashed `.mixed`/indeterminate = some); adding refuses (and selects them) while any item has no button; added with start 0 / default duration (`asmConfirmAddFiles`).
- Unused copies are deleted 8 s after start (`cleanUpCopies`, skipped if any setup snapshot is unreadable). Exports contain file references, not audio. Not built yet: a "full backup with music" file.

### Team goal songs and matchup (v8)
- Settings → ⚑ Teams: add, rename or delete team names. A goal song (goal_home or goal_away) can be tagged with one or more teams (`song.teams`). Tagging happens in three places: Add Song modal, library edit, and the Teams window's per-team panel (`toggleTeamSongs`/`teamSongsPanel`: list + ✕ `untagTeamSong`, library search `teamSearchCandidates`/`renderTeamSearch` + `tagTeamSong`, and `openAddSongForTeam` which opens the Add Song modal preset to Goal Home + that team via `openAddSongModal({events,teams})` and reopens the Teams window on close via `asmReturnToTeam`). Tagging a non-goal song creates a new `goal_home` entry (same video/clip) tagged with the team; the original is untouched. Untagging keeps the song as a normal goal song.
- The Live page shows a Home ▾ vs Away ▾ bar (visible once any team exists), defaulting to none.
- `poolFor('goal_home'|'goal_away')`: if a team is set for that side and has tagged goal songs (from *either* goal event, deduped by videoId), use those; otherwise use untagged songs of that button; as a last resort, any songs of that button. Songs tagged for a team play on whichever side that team is on tonight.
- The matchup persists across reloads and **auto-expires 6 h after it was last set or after the last goal song** (`MATCHUP_TTL_MS`); ✕ clears it. `getLiveSub()` shows "Home — Malax IF" on the button and the Now Playing line only, while library, filters and shortcut lists use the static `getEventSub()`.

### Up Next dropdown (each button's strip)
Absolutely positioned inside the button (`.event-btn` has `overflow:visible`). Contents: header, then a search box (case- and accent-insensitive via `normSearch`, multi-word; Enter picks the top match, ↑/↓ move, Esc clears then closes), then the song list. On desktop the height is capped to the free space and it opens **downward** (`.open-down`) when there's more room below. On phones it's a bottom sheet with a backdrop. Text contrast was raised on purpose (titles about 14:1); don't use `--text-muted` for song titles, and don't use the team colour for text (dark club colours become unreadable).

### Layout and scaling
- **Desktop:** `layoutConfig` rows → `.layout-row` > `.layout-row-grid` (`repeat(n, minmax(0,1fr))`); rows grow to fill the height, weighted by S/M/L/XL. Arrange mode (⊞ Arrange) does drag-to-swap, columns 1–4, size S/M/L/XL, add/delete empty rows, insert rows anywhere (`layoutInsertRow`), Hide + Hidden-buttons tray.
- **Arrange on phones (and tap-to-swap everywhere):** entry is Settings → ⊞ Arrange Buttons (`startArrangeFromSettings`), since the ⊞ toggle is hidden on phones. In arrange mode a click/tap on any button never plays: `handleArrangeTap` selects (`arrangeSel`, outlined), a second tap swaps the two cells; swipes are ignored. Phones get the arrange bar (sticky) and tray, and the Hide control becomes a full-width bar over the Up Next strip (no title overlap). Columns/sizes/rows stay desktop-only. Leaving the Live page while arranging saves (`switchPage`).
- **Auto UI scale:** `applyUiScale()` sets CSS `zoom` on `body` so a ~1460×740 reference fills the window (clamped 0.85–2.6); "UI Scale" in Playback Settings overrides it. Because `zoom` doesn't scale viewport units, **all `vh`/`vw`/`dvh` in CSS go through `var(--vh)` etc.** (counter-scaled in `applyUiScale`). Don't add raw `vh`/`vw`. JS measurements from `getBoundingClientRect` are in viewport px; divide by `window.__uiScale` for CSS px.
- **Mobile** (portrait ≤640 px, or landscape phones ≤900×500): `buildEventButtons` appends buttons directly to `#events-layout`, with no row wrappers, as a fixed 2-column grid (3 columns in landscape). Desktop sizes and columns never apply on phones (they caused horizontal scroll that broke swipe gestures). Use `minmax(0,1fr)` columns so long titles can't push columns off-screen. Swipe left/right on a button = replay/skip.
- All phone rules live in two consolidated `@media` blocks **at the end of the stylesheet** (portrait, then landscape) so they win by order, without `!important` fights. Put new mobile rules there.

### Team branding (`?team=<id>`)
`applyTeamBranding()` loads `teams/<id>.json` (`teamName, colors.primary/primaryDim/secondary, logoUrl`). The nav bar gets the primary colour (luminance check picks light or dark nav text), the logo replaces the "ARENA DJ" text and appears as a faint watermark behind the buttons, and `--team-accent` drives buttons and highlights. Unbranded defaults: dark nav (`--team-primary: var(--surface)`), ice-blue accent. To add a club, commit `teams/<id>.json` plus the logo and hand out `https://mattira-elkjop.github.io/ArenaDJ/?team=<id>`.

### Other pieces
**Undo, not "Are you sure?"** (Dec 2026): deleting a song, team or setup, Clear Library and Reset to Default act at once and call `offerUndo(msg, fn, ms)`, a toast with an UNDO button (`showToast(msg, ms, {label, fn})`). Only the latest action can be undone; `switchSetup` calls `dropUndo()`. Team undo re-tags songs by id in every setup (`forEachStoredSetup(fn(snap, setupId))`). Reset to Default now restores the old songs if the fetch fails. Remaining `confirm()`s guard setup switching while playing, bundle import, key/name resets and API-key removal.

**Arena buzzer** (Dec 2026, owner's request): `#nav-buzzer` in the nav, left of the tabs (on phones at the right of the top bar). `pressBuzzer()` plays an `AudioBuffer` through its own `AudioContext` (`buzzContext`) on top of the music, which is not touched; a press while it sounds stops it (`stopBuzzer`, 60 ms fade). Sounds: `BUZZER_PRESETS` classic/horn/short synthesised with `OfflineAudioContext` (`synthBuzzer`, no files, offline-safe), or an own file stored in IndexedDB `kv`/`buzzer` (`buzzerFileChosen`, cut to `BUZZER_MAX_SECS` = 5 s by `decodeBuzz`). `normalizeBuzz` levels it to RMS ≈ −10 dBFS (`BUZZER_RMS`), about 4 dB above the music's −14 target (owner: "a bit higher than the music"), with a soft limiter. Device setting `arenaDJ_buzzer = {preset, name?, ts?}`, not exported, shared by all setups. UI: Playback Settings → Buzzer Sound (`renderBuzzerCfg`, applies at once), optional shortcut `__buzzer` (no default key).

**Game-day safety module** (just above `init`, all automatic): `#sys-notices` strip (`renderSysNotices`) for offline (`online`/`offline` events), storage failure (`storageFailed`, ✕ hides it for the session) and the iOS Safari-tab notice (Safari's 7-day storage cap; hidden when installed, `isInstalledApp`); `requestPersistentStorage()` (skipped in Firefox, which would prompt); screen wake lock while music plays and for `WAKE_HOLD_MS` (40 min) after (`noteMusicActivity` in `playSong`, re-checked every minute and on `visibilitychange`); `beforeunload` asks only while a song plays; backup age next to Export (`noteEdited` from `save()` after init, except during `applySnapshot`; `noteExported` from both export paths).

YouTube Data API key (user-supplied, Settings) for in-app search in the Add Song modal; pasting a URL works without a key (oEmbed title). The Help page has a "Get your own branded version" contact form (a `mailto:` link). A fatal-error banner (`showFatalError`) replaces the blank page if init throws. Confirm dialogs protect destructive resets.

## Rules the owner cares about

1. **Never break old settings files.** Clubs keep exported JSON files from older versions. Any schema change means bumping `CURRENT_VERSION`, adding a `MIGRATIONS[oldVersion]` step, and testing an import of `arena-dj-settings.json` (v7) plus at least one older or unversioned file. Unknown fields must not crash import.
2. **Don't break phones.** Check portrait 360/390 px and landscape after any layout change. There must be no horizontal scroll (it kills swipe gestures).
3. **Keyboard shortcuts must never fire while typing** in any text field.
4. **Event colours stay event colours** on the button top bars.
5. **Keep it simple for volunteers.** Ask before adding visible controls; prefer automatic behaviour (as with the 6 h matchup expiry instead of a reset ritual).
6. **Owner preferences for communication:** organised, accurate, proactive suggestions welcome, flag speculation. Explain plainly; the owner isn't a developer but is comfortable with detail.

## Decisions already made (don't re-propose without new information)

- **Spotify:** technically possible for personal use (Web Playback SDK) but needs each user to register their own Spotify developer app (5-user cap per app; extended quota requires a company with 250k MAU since May 2025). Personal-licence terms forbid arena playback anyway. Parked until the owner says go.
- **Ad blocking / raw-stream tricks** (ShadeTube / YoutubeExplode-style client spoofing): rejected. It breaks YouTube's terms, needs a server or a native app, and breaks often. Recommended fix for ads: YouTube Premium signed in on the DJ device.
- **YouTube Music playlist export** (backup links page, or real playlists via OAuth): planned but parked.
- **Pre-buffering Up Next songs** with hidden players: discussed, parked.
- **True overlapping crossfade** (two alternating hidden YouTube players): discussed Dec 2026, rejected for now: iOS ignores volume (both songs would play at full volume), pre-roll ads land inside the crossfade, extra memory and playback state. Built instead: quick fade-out on skip + existing fade-out/fade-in at clip end.
- **Own music files:** built Dec 2026 (see Local music files): folder links on Chrome/Edge desktop, copies elsewhere, chosen automatically (owner's choice). Parked: a full backup file that includes the audio.
- **Licensing:** venues need Teosto + Gramex licences for public playback regardless of source. The app is a tool and doesn't change that.

## Testing (do this before every push)

No test suite exists beyond the smoke test; verify in a headless browser.

```bash
pip install playwright && python -m playwright install chromium   # once
python3 tools/smoke_test.py            # checks index.html in the repo root
```
In Claude Code cloud sessions, the pip Playwright version may not match the preinstalled browser. Skip `playwright install` and run `CHROMIUM_PATH=/opt/pw-browsers/chromium python3 tools/smoke_test.py` instead.
`tools/smoke_test.py` stubs the YouTube API, loads the page from a fake origin, seeds the default library, and checks: init completes with no page errors, 11 buttons render on desktop, phone-portrait and phone-landscape without horizontal overflow, the shortcut guard holds while typing in the dropdown search, `arena-dj-settings.json` plus a v2 file and an unversioned legacy file import cleanly, Clear Library / Reset to Default keep settings and survive a reload, hidden buttons (tray, reload, phone, shortcuts), and setups (create/switch/reload, per-setup timings and buttons, shared teams, export-all/bundle import, import as new setup, interrupted-switch repair), undo (song, Clear Library, team across setups, setup), music files (add one/several, playback, gain fades, loudness, missing + relink (by name, by unique size, manual 📂 pick with size warning + UNDO), offline preference, import/export, a simulated music folder), the game-day safety features (offline/storage notices, wake lock, leave warning, backup age, iOS notice) and the buzzer (length/loudness of the built-in sounds, press/stop, own file cut to 5 s, shortcut not while typing, top bar on phones). Extend it when adding features. It also runs on GitHub Actions on every push (`.github/workflows/smoke-test.yml`); a red ✗ on a commit means a check failed.

Useful in-page hooks for ad-hoc tests (run inside `page.evaluate`): `poolFor`, `setMatchup`, `migrateImport`, `exportPayload`, `toggleUpNextDropdown`, `buildEventButtons`, `playSong` (stub `player` first). Also run `node --check` on the extracted script to catch syntax errors. `let`/`const` globals are reachable only via `page.evaluate`, not as `window.x`.

## Shipping changes

The owner wants Claude to commit and push; don't ask him to upload files.

```bash
git config user.name "Claude"; git config user.email "noreply@anthropic.com"   # keeps commits "Verified"
git add -A && git commit -m "Short summary" -m "Details…"
git push origin HEAD:main
```
- Push straight to `main`; there are no PRs or branches in this repo. GitHub Pages redeploys in about 1–2 minutes, and users may need a hard refresh (Ctrl+Shift+R). On phones the service worker is network-first, so a normal reload picks up changes.
- End commit messages with the co-author trailer your environment specifies.
- The remote is `https://github.com/mattira-elkjop/ArenaDJ.git`. A lowercase `arenadj` URL works but prints a "repository moved" notice.
- Pushing needs the Claude GitHub App installed on `mattira-elkjop` with access to ArenaDJ (it is, as of Oct 2026). If a push returns 403, ask the owner to check https://github.com/apps/claude/installations/select_target.

## History in brief

Built April–December 2026: core player and shuffle queues → PWA/mobile → keyboard shortcuts → add-song modal with YouTube search → team branding → arrange-mode layout → event renaming → robustness pass (startup banner, storage guards, migration table, YouTube error handling, confirm dialogs, consolidated mobile CSS) → pre-roll ad compensation → auto UI scale → team goal songs and matchup with 6 h expiry (v8) → named exports → dropdown search → dropdown contrast → Clear Library + empty-library hint → hide buttons / insert rows in Arrange → setups (v9) → arrange on phones → Teams-window goal songs → skip fade → Help/README refresh → undo instead of confirms, game-day safety notices/wake lock/backup age, CI smoke test → own music files mixed with YouTube (v10) → manual file relocate (📂) → arena buzzer (Dec 2026). See `git log` for details.
