# 🏒 Arena DJ

**A free, browser-based music controller built for ice hockey arenas — by a hockey parent, for hockey parents.**

[![License: CC BY-NC 4.0](https://img.shields.io/badge/License-CC%20BY--NC%204.0-lightgrey.svg)](https://creativecommons.org/licenses/by-nc/4.0/)
[![PWA](https://img.shields.io/badge/PWA-installable-blue)](https://mattira-elkjop.github.io/ArenaDJ/)
[![Live Demo](https://img.shields.io/badge/Live-Demo-brightgreen)](https://mattira-elkjop.github.io/ArenaDJ/)

---

## The story behind this

I was doing *talkoot* — volunteer work — for my son's junior hockey team here in Finland. One of my jobs was running the music during games. I had a long Spotify playlist and a lot of goodwill, but the moment someone scored a goal I was frantically scrolling through hundreds of songs trying to find the right one before the moment passed. By the time I found it, the celebration was over. It felt amateurish, and it was stressful.

I wanted something purpose-built: a tool where every event in the game has its own playlist, where I can trigger the right music with a single keypress or tap, and where the fade-in, fade-out, and timing all just work — without me having to think about it in the middle of a game.

I couldn't find anything like that which was free, simple, and didn't require installing software on an arena computer. So I built it myself.

---

## What it does

Arena DJ lets you assign YouTube music to specific game events — goals, power plays, intermissions, warm-ups, and more. During the game you trigger events with one click or a keyboard shortcut. The app handles shuffle queues, automatic fade-in and fade-out, and clip timing so only the best part of each song plays.

It runs entirely in the browser. No installation, no server, no account required. It works on a laptop at the scorer's table or on a phone in your pocket.

---

## Features

- **11 event pools** — Match Intro, Warm-Ups, Intermission, Game Over, Goal (Home), Goal (Away), Power Play, Box Play, Timeout, Hard Hit, Maintenance
- **Your own music files** — add MP3/M4A/WAV/OGG/FLAC files from your device and mix them with YouTube songs on the same buttons: no ads, instant start, play without internet (buttons switch to music files automatically when the connection drops), automatic loudness levelling. In Chrome/Edge on a computer the files are played straight from your music folder (never copied or changed); other browsers keep a copy in the browser
- **In-app YouTube search** — find and add songs without leaving the tool (free API key required — instructions in Settings)
- **Clip scrubber** — set exactly where each song starts and ends, with a live preview before adding to your library
- **Arena buzzer** — a 📢 BUZZER button in the top bar plays a short buzzer (2–5 s) on top of the music, a little louder than the songs; three built-in sounds that work offline, or your own sound file (Settings → Playback Settings)
- **Keyboard shortcuts** — trigger any event instantly; fully customisable, supports modifier combos like Ctrl+→
- **Announcement fade** — one key slowly fades the music out for PA announcements, then pauses so you can resume afterwards
- **Shuffle queues** — each event cycles in shuffled order, no repeats until the pool is exhausted
- **Up Next picker** — see and re-roll the next song per event without interrupting what's playing
- **Fades** — fade-in and fade-out at clip end, a quick 1 s fade when you skip, all configurable per setup (computers and Android; iOS doesn't allow web pages to change YouTube volume)
- **Team goal songs** — give each team its own goal song; pick tonight's Home and Away teams on the Live page and the Goal buttons play the right songs (the matchup clears itself 6 h after the last goal song)
- **Hide and arrange buttons** — on phones and computers: swap buttons, hide the ones you don't need (songs are kept), bring them back from a Hidden tray; on computers also columns, sizes and rows anywhere
- **Setups** — several complete playlists on one device (e.g. "Junior games" with 3 buttons, "Men's series" with all 11), switched from the Live page; each has its own songs, visible buttons, layout, names and timings. Start a new one as a copy, empty, empty but keeping your team goal songs, or from the built-in library
- **Import / Export** — back up a setup (or all setups in one file) to JSON and restore on any device
- **Song search inside each button** — open a button's Up Next strip to search its songs by name and pick the next one
- **Broken-video handling** — videos YouTube refuses are skipped automatically and marked ⚠ in the library
- **Fits any screen** — the Live page scales itself to fill a laptop, a big TV or a phone
- **Club branding** — `?team=<id>` gives a club its own colours and logo
- **Game-day safety** — the screen stays awake while music plays, closing the tab mid-song asks first, warnings when the internet drops or settings can't be saved, *Undo* for deletions, and a "last backup" reminder
- **Default library from repo** — the built-in song library lives in `arena-dj-settings.json` so it can be updated without touching the app code
- **Installable PWA** — add to home screen on Android or iOS; works like a native app and updates automatically
- **Mobile-friendly** — bottom navigation, swipe gestures on event buttons, touch-optimised scrubber

---

## Try it

**[→ Open Arena DJ](https://mattira-elkjop.github.io/ArenaDJ/)**

Works best in Chrome on desktop or Android. On iPhone, use Safari and "Add to Home Screen" for the best experience.

---

## How to use

### Live page

Press any event button to start playing from that event's shuffled queue. Left edge of a button = replay current song. Right edge = skip to next. Middle = play/pause.

**Arrange** (Settings → ⊞ Arrange Buttons, on phone or computer; or ⊞ Arrange on the Live page on a computer): tap one button then another to swap them (or drag, on a computer), **Hide** buttons you don't need, and tap hidden ones in the *Hidden buttons* strip to bring them back. On a computer you can also set columns/sizes and add rows anywhere with **+ Row here**.

**Setups:** Settings → ☰ Setups creates more playlists (copy of the current one, empty, empty but keeping team goal songs, or the built-in library). With two or more, a *Setup ▾* menu appears on the Live page. Teams, shortcuts and the API key are shared by all setups.

**Teams:** add team names in Settings → ⚑ Teams and give each its own goal songs (search the library, or add a new song from YouTube, right in the Teams window). On game day pick **Home** and **Away** above the buttons.

The **Now Playing bar** at the top is always visible. Use the scrubber to seek, or drag the amber handle to extend or shorten the current clip on the fly.

### Adding songs

Go to **Settings → + ADD SONG**. Search YouTube directly (requires a free API key — see Settings) or paste any YouTube URL. Preview the song, drag the clip handles to set exactly what part plays, then assign it to one or more events and add it.

### Your own music files

**Settings → + ADD SONG → 📁 From this device.** Pick one file to set its start and end with the clip scrubber, or several to add them in one go — tap songs in the list to select them and tick their buttons/teams, so each song gets its own buttons before it's added.

- **Chrome or Edge on a computer:** choose your music folder once. Songs are read from that folder when played; nothing is copied and the files are never modified (start, end and fades are settings). After a browser restart you may need to click *Allow* once at the top of the page.
- **Phones, iPads, Safari, Firefox:** these browsers can't keep links to files, so the app stores a copy in the browser's own storage on that device. On iPhone/iPad, use the Home Screen app (Safari erases site storage after 7 days without a visit in a normal tab).
- **Moving to a new computer:** export settings as usual (the file lists the songs, not the audio), copy the music folder, import, then click *Find files* and choose the folder. Songs are matched by file name, or by file size when a file was renamed (only when the size is unique).
- **Fixing one song by hand:** press 📂 next to a missing song in Settings (or ✎ → *Change file…* on any music file) and pick the file. Clip settings and buttons stay. A file of a different size is still used, with a warning that it might not be the same song and an UNDO button.

### Keyboard shortcuts

Default layout — all remappable in Settings:

| Key | Action |
|-----|--------|
| `I` | Match Intro |
| `W` | Warm-Ups |
| `G` | Goal — Home |
| `C` | Goal — Away |
| `P` | Power Play |
| `B` | Box Play |
| `T` | Timeout |
| — | Intermission, Game Over, Hard Hit, Maintenance (no default key; set one in Settings if you want) |
| `→` | Next song (current event) |
| `←` | Replay from start |
| `F` | Announcement fade |
| — | Arena buzzer (no default key; set one in Settings if you want) |
| `Space` | Play / Pause |

### Installing as a PWA (recommended for game day)

On Android: open the site in Chrome, tap the three-dot menu → **Install app**. On iPhone: open in Safari, tap Share → **Add to Home Screen**. Once installed it opens full-screen with no browser bar, and updates automatically when you push a new version.

### Updating the default song library

Edit `arena-dj-settings.json` in the repo root and commit (it's an exported settings file, so the easiest way is to build the library in the app, ↓ Export, and replace the file). No changes to `index.html` needed. Users who click **↺ Reset to Default** in Settings will get the updated library fetched fresh from the repo (their playback settings are kept).

To start a playlist from scratch, click **✕ Clear Library** in Settings: all songs are removed, every other setting is kept, and the default library is not reloaded automatically afterwards.

---

## Running your own copy

### Option A — Fork and deploy on GitHub Pages (recommended)

1. Fork this repository
2. Go to **Settings → Pages** in your fork
3. Set source to **Deploy from branch → main → / (root)**
4. Open your published URL — done

### Option B — Clone and run locally

```bash
git clone https://github.com/mattira-elkjop/ArenaDJ.git
cd ArenaDJ
python3 -m http.server 8080
# Open http://localhost:8080
```

Opening `index.html` directly as a `file://` URL may cause YouTube playback issues in some browsers. Serving over HTTP (even locally) avoids this.

---

## Built as a PWA — why?

A Progressive Web App means the site can be installed to the home screen like a native app, opens even with a flaky connection (the app itself is cached by a service worker), and picks up new versions automatically. For arena use this matters: you don't want to ask volunteers to manually update an app before each game day.

**YouTube songs still stream, so they need internet during the game.** Music files from your own device play without internet, and when the connection drops the buttons switch to them automatically. Arena wifi is often weak: a phone hotspot is a good backup.

The whole thing is a single HTML file with all CSS and JavaScript inline. That makes it trivial to self-host, fork, or run locally — no build tools, no `npm install`, no dependencies to manage.

---

## Browser support

Any current version of Chrome, Edge, Firefox or Safari. Best experience on Chrome or Edge on a computer, or Chrome on Android. On iPhone and iPad everything works except fades on YouTube songs, because iOS doesn't let web pages change the volume of a YouTube video (fades on your own music files do work).

---

## ⚠️ Music licensing — please read

Arena DJ streams audio from YouTube or plays music files from your own device. **The app does not host, own, distribute, or reproduce any music**, and nothing is uploaded anywhere. It is a controller that triggers YouTube videos through the YouTube IFrame API, which YouTube makes available for embedding.

**You are solely responsible for ensuring you have the appropriate rights and licences to publicly perform any music you play through this tool.**

If you use Arena DJ at a ticketed event or in any public venue, you likely need a performing rights licence from your country's relevant organisation — in Finland that is [Teosto](https://www.teosto.fi/) together with [Gramex](https://www.gramex.fi/) (for recorded music), in Sweden [STIM](https://www.stim.se/), in Norway [TONO](https://www.tono.no/), and so on. Many sports clubs and arenas already hold blanket licences that cover this. Check with your club or venue before using this tool at a public event.

The author of this software accepts no responsibility for any copyright infringement resulting from your use of this tool. By using Arena DJ you agree that music licensing is your own responsibility.

---

## Customisation & commercial use

Arena DJ is free and open-source for non-commercial use under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).

If you represent a club or organisation and want a customised version — your team's branding, your own default song library, your event names and structure — I'm happy to discuss it. Branding works through a link like `https://mattira-elkjop.github.io/ArenaDJ/?team=<club>`: the club's colours and logo appear in the app, and everything else stays the same. Pricing is negotiated case by case depending on the size of the organisation and the scope of work.

**Contact:** [matti.rantakangas+arenadj@gmail.com](mailto:matti.rantakangas+arenadj@gmail.com)

---

## License

© 2025–2026 Matti Rantakangas

This project is licensed under **Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)**.

You are free to use, share, and adapt this project for non-commercial purposes with attribution. Commercial use requires explicit written permission from the author.

[Full license text](LICENSE) · [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)
