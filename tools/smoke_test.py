#!/usr/bin/env python3
"""Arena DJ smoke test: loads index.html in headless Chromium and checks the basics.

Usage:  python3 tools/smoke_test.py [path/to/index.html]
Needs:  pip install playwright && python -m playwright install chromium

What it checks:
  * the app initialises with no page errors (and no fatal-error banner)
  * 11 event buttons on desktop, phone portrait and phone landscape, no horizontal overflow
  * typing in the Up Next search box never triggers a keyboard shortcut
  * legacy settings files import: the bundled arena-dj-settings.json (v7),
    a v2 file (pp_away -> box_home) and a file with no version
  * Clear Library empties the songs, keeps other settings, shows the Live-page hint, stays empty after a reload,
    works on a phone, and Reset to Default brings the defaults back
  * hidden buttons (Arrange > Hide): gone from Live page and shortcuts, back from the Hidden tray, survive reload
  * Teams window: search/add library songs to a team (non-goal songs become a tagged Home goal copy), remove,
    "+ Add a new song" opens pre-filled and returns to the Teams window
  * arranging on a touch phone (from Settings): tap-to-swap, Hide, tap a hidden one back, nothing plays
    while arranging, order survives reload; click-to-swap on desktop
  * setups: create/switch/reload keep songs, hidden buttons and timings per setup; teams are shared;
    export-all + import-bundle round trip; import-as-new-setup; an interrupted switch repairs itself
  * undo (no confirm dialogs) for deleting a song, Clear Library, a team (tags in every setup) and a setup
  * music files (v10): add one (preview, clip, title) or several, stored copy, playback from the start point,
    YouTube stops, gain fades, pause/resume/stop, loudness, missing file ⚠ + relink, offline prefers files,
    export/import of file references, team copy, clean-up of unused copies, phone layout;
    music-folder mode with a simulated folder: play from the folder, Allow notice, find moved files by name and renamed ones by size;
    renamed files matched by size only when unambiguous; 📂 pick a song's file by hand (other size: used, with warning + UNDO)
  * game-day safety: offline and storage-full notices, wake lock + leave warning while playing,
    backup age, iPhone Safari "add to Home Screen" notice
Exit code 0 = all passed.
"""
import json, os, re, sys, tempfile
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "index.html")
SETTINGS = os.path.join(ROOT, "arena-dj-settings.json")
URL = "https://arenadj.test/ArenaDJ/"

html = open(SRC, encoding="utf-8").read()
# Stub the YouTube IFrame API and drop web fonts so the test runs offline
html = html.replace('<script src="https://www.youtube.com/iframe_api"></script>',
                    '<script>window.YT={Player:function(){return{getDuration:()=>0}}};</script>')
html = re.sub(r'<link[^>]*fonts\.googleapis[^>]*>', '', html)
library = json.load(open(SETTINGS, encoding="utf-8"))

results = []
def check(label, ok):
    results.append(bool(ok)); print(("PASS " if ok else "FAIL ") + label)

def route(r):
    u = r.request.url
    if u.split("?")[0] == URL: r.fulfill(status=200, content_type="text/html", body=html)
    elif "arena-dj-settings.json" in u: r.fulfill(status=200, content_type="application/json", body=json.dumps(library))
    else: r.abort()

def open_page(browser, w, h):
    pg = browser.new_page(viewport={"width": w, "height": h}); pg.set_default_timeout(6000)
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: d.accept())
    pg.route("**/*", route)
    pg.goto(URL); pg.wait_for_timeout(700)
    pg.evaluate("()=>{const n=document.getElementById('ads-notice'); if(n) n.classList.add('hidden');}")
    return pg, errs

with sync_playwright() as p:
    # CHROMIUM_PATH: use an already-installed Chromium (e.g. when the pip playwright version has no matching browser)
    b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None,
                         args=["--autoplay-policy=no-user-gesture-required"])  # music-file playback without a real tap

    # 1. Init + layout on three viewports
    for name, (w, h) in {"desktop": (1440, 900), "phone portrait": (390, 844), "phone landscape": (844, 390)}.items():
        pg, errs = open_page(b, w, h)
        info = pg.evaluate("""()=>({init:!!window._arenaInitDone, banner:!!document.getElementById('fatal-banner'),
            songs:songs.length, buttons:document.querySelectorAll('.event-btn').length,
            overflow:document.documentElement.scrollWidth>innerWidth ||
              [...document.querySelectorAll('.event-btn')].some(b=>b.getBoundingClientRect().right>innerWidth+1)})""")
        check(f"{name}: init ok, {info['songs']} songs, {info['buttons']} buttons, no overflow, no errors",
              info["init"] and not info["banner"] and info["songs"] > 0 and info["buttons"] == 11 and not info["overflow"] and not errs)
        if errs: print("   page errors:", errs[:3])
        pg.close()

    # 2. Shortcut guard while typing in the Up Next search
    pg, errs = open_page(b, 1440, 900)
    pg.evaluate("""()=>{window.__fired=0;ytReady=true;
        player={setVolume(){},getVolume(){return 100},loadVideoById(){},getCurrentTime(){return 0},getDuration(){return 0},
                stopVideo(){},pauseVideo(){},playVideo(){},getPlayerState(){return -1},seekTo(){}};
        playSong=()=>{window.__fired++};spacebarAction=()=>{window.__fired++};}""")
    pg.evaluate("()=>toggleUpNextDropdown('intermission')"); pg.wait_for_timeout(150)
    pg.click("#upnext-dd-intermission .und-search")
    keys = "".join(sorted(set(v for v in pg.evaluate("()=>Object.values(kbdConfig)") if isinstance(v, str) and len(v) == 1)))
    pg.keyboard.type(keys + " gi wpbct", delay=10)
    for k in ("ArrowRight", "ArrowLeft", " "): pg.keyboard.press(k)
    check("typing shortcut keys in the dropdown search fires nothing", pg.evaluate("window.__fired") == 0 and not errs)
    pg.close()

    # 3. Legacy imports
    tmp = tempfile.mkdtemp()
    v2 = os.path.join(tmp, "v2.json"); json.dump({"version": 2, "songs": [
        {"id": "o1", "title": "Old PP Away", "videoId": "abcdefghijk", "event": "pp_away", "startAt": 5, "duration": 30}],
        "kbdConfig": {"pp_away": "x"}}, open(v2, "w"))
    nov = os.path.join(tmp, "noversion.json"); json.dump({"songs": [
        {"id": "n1", "title": "No Version", "videoId": "cdefghijklm", "event": "intermission", "startAt": 0, "duration": 0}]}, open(nov, "w"))
    pg, errs = open_page(b, 1440, 900)
    pg.evaluate("()=>document.querySelector('.nav-tab[data-page=settings]').click()")
    for label, path, expect in (("bundled v7 settings", SETTINGS, len(library["songs"])), ("v2 file", v2, 1), ("unversioned file", nov, 1)):
        pg.set_input_files('input[type=file][accept=".json"]', path); pg.wait_for_timeout(400)
        r = pg.evaluate("()=>({n:songs.length, events:[...new Set(songs.map(s=>s.event))], toast:document.getElementById('toast').textContent})")
        ok = r["n"] == expect and "failed" not in r["toast"].lower()
        if label == "v2 file": ok = ok and r["events"] == ["box_home"]
        check(f"import {label}: {r['n']} songs ({r['toast'].strip()})", ok)
    check("no page errors during imports", not errs)
    pg.close()

    # 4. Clear Library: start from zero, keep other settings, survive a reload
    for name, (w, h) in {"desktop": (1440, 900), "phone portrait": (390, 844)}.items():
        pg, errs = open_page(b, w, h)
        pg.evaluate("""()=>{globalConfig.defaultDuration=42;teams=[{id:'t_x',name:'Test IF'}];
            eventNames={goal_home:{label:'MAALI',sub:''}};kbdConfig.goal_home='q';save();}""")
        pg.evaluate("()=>document.querySelector('.nav-tab[data-page=settings]').click()")
        pg.click("button:has-text('Clear Library')"); pg.wait_for_timeout(200)
        def state():
            return pg.evaluate("""()=>({n:songs.length, dur:globalConfig.defaultDuration, teams:teams.length,
                name:(eventNames.goal_home||{}).label, key:kbdConfig.goal_home,
                buttons:document.querySelectorAll('.event-btn').length,
                banner:getComputedStyle(document.getElementById('empty-lib-banner')).display!=='none',
                overflow:document.documentElement.scrollWidth>innerWidth})""")
        r = state()
        kept = lambda r: r["dur"] == 42 and r["teams"] == 1 and r["name"] == "MAALI" and r["key"] == "q"
        check(f"{name}: Clear Library empties songs, keeps settings, shows empty-library hint", r["n"] == 0 and kept(r) and r["buttons"] == 11 and r["banner"] and not r["overflow"])
        pg.reload(); pg.wait_for_timeout(700); r = state()
        check(f"{name}: library stays empty after reload (defaults not refilled)", r["n"] == 0 and kept(r) and r["buttons"] == 11)
        pg.evaluate("()=>document.querySelector('.nav-tab[data-page=settings]').click()")
        pg.click("button:has-text('Reset to Default')"); pg.wait_for_timeout(500)
        pg.reload(); pg.wait_for_timeout(700); r = state()
        check(f"{name}: Reset to Default restores {r['n']} songs and keeps settings", r["n"] == len(library["songs"]) and kept(r) and not r["banner"])
        check(f"{name}: no page errors in clear/reset flow", not errs)
        if errs: print("   page errors:", errs[:3])
        pg.close()

    # 5. Deleting the last song by hand also sticks across a reload
    pg, errs = open_page(b, 1440, 900)
    pg.evaluate("()=>{songs=songs.slice(0,1);save();}")
    pg.evaluate("()=>deleteSong(songs[0].id)"); pg.reload(); pg.wait_for_timeout(700)
    check("deleting the last song keeps the library empty after reload", pg.evaluate("songs.length") == 0 and not errs)
    pg.close()

    # 6. Hidden buttons
    pg, errs = open_page(b, 1440, 900)
    pg.click("#arrange-toggle-btn"); pg.wait_for_timeout(150)
    for eid in ["match_intro", "warmup", "final", "pp_home", "box_home", "timeout", "hit", "maintenance"]:
        pg.click(f"#evtbtn-{eid} .arrange-hide")
    tray = pg.evaluate("document.querySelectorAll('#layout-hidden-tray .lht-ghost').length")
    pg.click(".lht-ghost[data-eid=timeout]")  # click puts it back
    pg.click("button:has-text('DONE')"); pg.reload(); pg.wait_for_timeout(700)
    vis = pg.evaluate("[...document.querySelectorAll('.event-btn')].map(b=>b.dataset.eid).sort()")
    pg.evaluate("()=>{window.__f=[];handleMidClick=id=>window.__f.push(id);}")
    pg.keyboard.press(pg.evaluate("kbdConfig.warmup")); pg.keyboard.press(pg.evaluate("kbdConfig.goal_home"))
    check(f"hide buttons: tray showed {tray}, {len(vis)} visible after reload, hidden shortcut ignored",
          tray == 8 and vis == sorted(["intermission", "goal_home", "goal_away", "timeout"]) and pg.evaluate("window.__f") == ["goal_home"] and not errs)
    pg.set_viewport_size({"width": 390, "height": 844}); pg.wait_for_timeout(300)
    check("hide buttons: phone shows the same 4 buttons, no overflow",
          pg.evaluate("document.querySelectorAll('.event-btn').length") == 4 and not pg.evaluate("document.documentElement.scrollWidth>innerWidth"))
    pg.close()

    # 6b. Arrange on a touch phone
    ctx = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    pg = ctx.new_page(); pg.set_default_timeout(6000); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: d.accept()); pg.route("**/*", route)
    pg.goto(URL); pg.wait_for_timeout(700)
    pg.evaluate("()=>{document.getElementById('ads-notice')?.classList.add('hidden');window.__f=[];handleMidClick=handleZoneLeft=handleZoneRight=id=>window.__f.push(id);}")
    order = lambda: pg.evaluate("[...document.querySelectorAll('.event-btn')].map(b=>b.dataset.eid)")
    pg.tap(".mobile-nav-tab[data-page=settings]"); pg.tap(".settings-tool-card:has-text('Arrange Buttons')"); pg.wait_for_timeout(200)
    o0 = order()
    pg.tap("#evtbtn-match_intro .zone-mid"); pg.tap("#evtbtn-goal_away .zone-mid"); o1 = order()
    swapped = o1.index("goal_away") == o0.index("match_intro") and o1.index("match_intro") == o0.index("goal_away")
    pg.tap("#evtbtn-hit .arrange-hide"); pg.tap("#evtbtn-warmup .arrange-hide"); pg.tap(".lht-ghost[data-eid=warmup]")
    hidden = pg.evaluate("hiddenEventIds()"); fired = pg.evaluate("window.__f")
    overflow = pg.evaluate("document.documentElement.scrollWidth>innerWidth")
    pg.tap("button:has-text('DONE')"); o2 = order(); pg.reload(); pg.wait_for_timeout(700)
    check(f"phone arrange: swap {swapped}, hidden {hidden}, nothing played {fired == []}, kept after reload",
          swapped and hidden == ["hit"] and fired == [] and not overflow and order() == o2 and len(o2) == 10 and not errs)
    ctx.close()
    pg, errs = open_page(b, 1440, 900)
    pg.click("#arrange-toggle-btn"); o0 = order()
    pg.click("#evtbtn-timeout .zone-mid"); pg.click("#evtbtn-final .zone-mid"); o1 = order()
    check("desktop arrange: click one button, then another, swaps them",
          o1.index("timeout") == o0.index("final") and o1.index("final") == o0.index("timeout") and not errs)
    pg.close()

    # 6d. Skip while playing: quick fade-out, then the next song; second press skips at once
    pg, errs = open_page(b, 1440, 900)
    pg.evaluate("""()=>{ytReady=true;window.__vols=[];window.__loads=[];
        player={_v:100,_st:1,setVolume(v){this._v=v;window.__vols.push(Math.round(v));},getVolume(){return this._v},
          loadVideoById(o){window.__loads.push(o.videoId);this._st=1;},getCurrentTime(){return 0},getDuration(){return 0},
          stopVideo(){this._st=5},pauseVideo(){this._st=2},playVideo(){this._st=1},getPlayerState(){return this._st},seekTo(){}};
        const s=poolFor('intermission')[0];playSong(s,'intermission');}""")
    pg.wait_for_timeout(2600)  # let the normal fade-in finish
    pg.evaluate("()=>{window.__loads=[];window.__vols=[];}")
    pg.evaluate("()=>skipToNext('intermission')"); pg.wait_for_timeout(500)
    mid = pg.evaluate("({loads:window.__loads.length, minVol:Math.min(...window.__vols)})")
    pg.wait_for_timeout(800)
    after = pg.evaluate("window.__loads.length")
    pg.evaluate("()=>{window.__loads=[];skipToNext('intermission');skipToNext('intermission');}")
    double = pg.evaluate("window.__loads.length")
    pg.evaluate("()=>{player._st=2;isPaused=true;window.__loads=[];skipToNext('intermission');}")
    paused = pg.evaluate("window.__loads.length")
    check(f"skip fade: fading mid-way {mid}, next song after fade {after}, double press {double}, while paused {paused}",
          mid["loads"] == 0 and 0 < mid["minVol"] < 100 and after == 1 and double == 1 and paused == 1 and not errs)
    pg.close()

    # 6c. Team goal songs from the Teams window
    pg, errs = open_page(b, 390, 844)
    pg.evaluate("()=>{teams=[{id:'t_a',name:'Team A'}];save();switchPage('settings');openTeamsModal();}")
    pg.click(".team-songs-toggle"); pg.fill("#tsp-search-t_a", "bon jovi"); pg.click("#tsp-results-t_a button >> nth=0")
    added = pg.evaluate("teamSongs('t_a').length")
    non_goal = pg.evaluate("songs.find(s=>!s.event.startsWith('goal_')).title")
    pg.fill("#tsp-search-t_a", non_goal); pg.click("#tsp-results-t_a button >> nth=0")
    copied = pg.evaluate(f"songs.filter(s=>s.title==={json.dumps(non_goal)}&&s.event==='goal_home'&&(s.teams||[]).includes('t_a')).length")
    pg.evaluate("()=>{window.__f=0;handleMidClick=()=>window.__f++;}")
    pg.fill("#tsp-search-t_a", ""); pg.type("#tsp-search-t_a", "gwic", delay=10)
    pg.click(".team-songs-panel .tsp-row button.btn-danger >> nth=0"); removed = pg.evaluate("teamSongs('t_a').length")
    pg.click("button:has-text('+ Add a new song')")
    pre = pg.evaluate("({ev:getCheckedEvents('asm-event-checks'),team:[...document.querySelectorAll('#asm-team-checks input:checked')].map(i=>i.value)})")
    pg.evaluate("()=>closeAddSongModal()"); pg.wait_for_timeout(100)
    back = pg.evaluate("document.getElementById('teams-modal').classList.contains('open')&&!!document.getElementById('tsp-search-t_a')")
    check(f"teams window: add {added}, non-goal copied {copied}, remove -> {removed}, YouTube preset {pre}, returns {back}, typing fires nothing",
          added == 1 and copied == 1 and removed == 1 and pre == {"ev": ["goal_home"], "team": ["t_a"]} and back
          and pg.evaluate("window.__f") == 0 and not pg.evaluate("document.documentElement.scrollWidth>innerWidth") and not errs)
    pg.close()

    # 7. Setups
    pg, errs = open_page(b, 1440, 900)
    S = lambda: pg.evaluate("""()=>({n:songs.length, btns:document.querySelectorAll('.event-btn').length, dur:globalConfig.defaultDuration,
        name:setups?setupName(setups.active):null, count:setups?setups.list.length:0, teams:teams.length,
        picker:getComputedStyle(document.getElementById('setup-pick')).display!=='none'})""")
    pg.evaluate("()=>{teams=[{id:'t_a',name:'Team A'}];songs.find(s=>s.event==='goal_home').teams=['t_a'];globalConfig.defaultDuration=60;save();}")
    pg.evaluate("()=>document.querySelector('.nav-tab[data-page=settings]').click()")
    pg.evaluate("()=>openSetupsModal()")
    pg.fill("#setup-new-title", "Junior"); pg.select_option("#setup-new-from", "copy"); pg.click("button:has-text('+ CREATE')"); pg.wait_for_timeout(200)
    pg.evaluate("()=>{['match_intro','warmup','final','pp_home','box_home','timeout','hit','maintenance'].forEach(layoutHideEvent);saveLayout();globalConfig.defaultDuration=30;save();}")
    j = S()
    pg.evaluate("()=>switchSetup(setups.list[0].id)"); m = S()
    check(f"setups: Junior {j['btns']} buttons/{j['dur']}s, Main {m['btns']} buttons/{m['dur']}s, picker shown",
          j["btns"] == 3 and j["dur"] == 30 and m["btns"] == 11 and m["dur"] == 60 and m["name"] == "Main" and m["picker"] and m["n"] == len(library["songs"]))
    pg.evaluate("()=>{closeSetupsModal();switchPage('live');}")
    pg.select_option("#setup-select", label="Junior"); pg.wait_for_timeout(200)
    pg.reload(); pg.wait_for_timeout(700); r = S()
    check("setups: active setup and its hidden buttons survive reload; teams shared", r["name"] == "Junior" and r["btns"] == 3 and r["teams"] == 1 and r["dur"] == 30)
    pg.evaluate("()=>openSetupsModal()"); pg.fill("#setup-new-title", "Blank"); pg.select_option("#setup-new-from", "empty")
    pg.click("button:has-text('+ CREATE')"); pg.wait_for_timeout(200); pg.reload(); pg.wait_for_timeout(700); r = S()
    check("setups: an empty setup stays empty after reload", r["name"] == "Blank" and r["n"] == 0 and r["count"] == 3)
    # 'empty but keep team goal songs': from Junior (1 tagged goal song) -> only that song, tag kept, original untouched
    pg.evaluate("()=>switchSetup(setups.list.find(x=>x.name==='Junior').id)")
    pg.evaluate("()=>openSetupsModal()"); pg.fill("#setup-new-title", "Teams only"); pg.select_option("#setup-new-from", "teamgoals")
    pg.click("button:has-text('+ CREATE')"); pg.wait_for_timeout(200)
    tg = pg.evaluate("()=>({n:songs.length, tagged:songs.filter(s=>(s.teams||[]).includes('t_a')&&s.event.startsWith('goal_')).length, junior:readSnapshot(setups.list.find(x=>x.name==='Junior').id).songs.length})")
    check(f"setups: 'keep team goal songs' -> {tg['n']} song(s), tagged {tg['tagged']}, Junior keeps {tg['junior']}",
          tg["n"] == 1 and tg["tagged"] == 1 and tg["junior"] == len(library["songs"]))
    pg.evaluate("()=>{const id=setups.list.find(x=>x.name==='Teams only').id;switchSetup(setups.list.find(x=>x.name==='Blank').id);setups.list=setups.list.filter(x=>x.id!==id);LS.removeItem('arenaDJ_setup_'+id);saveSetups();}")
    # export all -> wipe -> import bundle
    pg.evaluate("()=>{window.__out=null;saveJsonFile=(j,n)=>{window.__out={j,n};};exportAllSetups();}")
    out = pg.evaluate("window.__out"); bundle_path = os.path.join(tmp, out["n"]); open(bundle_path, "w").write(out["j"])
    pg.evaluate("()=>{exportSetup(setups.list.find(x=>x.name==='Junior').id);}")
    out1 = pg.evaluate("window.__out"); single_path = os.path.join(tmp, "junior-export.json"); open(single_path, "w").write(out1["j"])
    pg.evaluate("()=>{localStorage.clear();}"); pg.reload(); pg.wait_for_timeout(700)
    pg.evaluate("()=>document.querySelector('.nav-tab[data-page=settings]').click()")
    pg.set_input_files('.io-bar input[type=file]', bundle_path); pg.wait_for_timeout(400)
    names = pg.evaluate("setups.list.map(x=>x.name)")
    pg.evaluate("()=>switchSetup(setups.list.find(x=>x.name==='Junior').id)"); r = S()
    tagged = pg.evaluate("songs.filter(s=>(s.teams||[]).includes('t_a')).length")
    check(f"setups: bundle import adds {names}, Junior keeps 3 buttons, 30 s, team tag", names == ["Main", "Main (2)", "Junior", "Blank"] and r["btns"] == 3 and r["dur"] == 30 and tagged == 1)
    pg.evaluate("()=>openSetupsModal()")
    pg.set_input_files('#setups-modal input[type=file]', single_path); pg.wait_for_timeout(400); r = S()
    check(f"setups: import as new setup -> '{r['name']}'", r["name"] == "Junior (2)" and r["btns"] == 3 and json.loads(out1["j"])["version"] == 10)
    # interrupted switch: a snapshot for the active setup wins on load
    pg.evaluate("()=>{LS.setItem('arenaDJ_setup_'+setups.active, JSON.stringify({songs:[{id:'x1',title:'Healed',videoId:'abcdefghijk',event:'intermission',startAt:0,duration:0}],layoutConfig:null,eventNames:{},playback:{}}));}")
    pg.reload(); pg.wait_for_timeout(700)
    check("setups: interrupted switch repairs itself on reload", pg.evaluate("songs.length===1&&songs[0].title==='Healed'&&!LS.getItem('arenaDJ_setup_'+setups.active)"))
    pg.set_viewport_size({"width": 390, "height": 844}); pg.wait_for_timeout(300)
    check("setups: phone with Setup + matchup bar has no overflow", not pg.evaluate("document.documentElement.scrollWidth>innerWidth"))
    check("setups: no page errors", not errs)
    if errs: print("   page errors:", errs[:3])
    pg.close()
    # 9. Undo instead of "Are you sure?" (song, Clear Library, team, setup)
    pg, errs = open_page(b, 1440, 900)
    dialogs = []; pg.on("dialog", lambda d: dialogs.append(d.message))
    undo = lambda: (pg.click("#toast .toast-action"), pg.wait_for_timeout(150))
    n0, id1 = pg.evaluate("[songs.length, songs[3].id]")
    pg.evaluate(f"()=>deleteSong('{id1}')")
    gone = pg.evaluate(f"!songs.some(s=>s.id==='{id1}')"); undo()
    check("undo: deleted song comes back at the same place, no confirm dialog",
          gone and pg.evaluate(f"songs.length=={n0} && songs[3].id==='{id1}'") and not dialogs)
    pg.evaluate("()=>clearSongLibrary()"); cleared = pg.evaluate("songs.length") == 0; undo()
    pg.reload(); pg.wait_for_timeout(700)
    check("undo: Clear Library undone, library still there after reload",
          cleared and pg.evaluate(f"songs.length=={n0} && LS.getItem('arenaDJ_libraryEmptied')!=='1'"))
    pg.evaluate("""()=>{teams=[{id:'t_u',name:'Undo IF'}];const g=songs.find(s=>s.event==='goal_home');g.teams=['t_u'];
        window.__g=g.id;setMatchup&&setMatchup('home','t_u');save();}""")
    pg.evaluate("()=>{document.getElementById('setup-new-title').value='Other';document.getElementById('setup-new-from').value='copy';createSetup();}")
    pg.wait_for_timeout(300)
    pg.evaluate("()=>switchSetup(setups.list[0].id)"); pg.wait_for_timeout(200)
    pg.evaluate("()=>deleteTeam('t_u')")
    untagged = pg.evaluate("!teams.length && !songs.find(s=>s.id===window.__g).teams")
    undo()
    other = pg.evaluate("readSnapshot(setups.list[1].id).songs.filter(s=>(s.teams||[]).includes('t_u')).length")
    check(f"undo: deleted team returns with its tags here and in the other setup ({other}), and in the matchup",
          untagged and pg.evaluate("teams.length===1 && songs.find(s=>s.id===window.__g).teams[0]==='t_u' && matchup.home==='t_u'") and other == 1)
    pg.evaluate("()=>deleteSetup(setups.list[1].id)"); one = pg.evaluate("setups.list.length") == 1; undo()
    check("undo: deleted setup comes back with its songs",
          one and pg.evaluate("setups.list.length===2 && readSnapshot(setups.list[1].id).songs.length>0"))
    pg.evaluate("()=>deleteSong(songs[0].id)")
    pg.evaluate("()=>switchSetup(setups.list[1].id)"); pg.wait_for_timeout(200)
    check("undo: switching setups drops a pending undo", pg.evaluate("undoFn===null && !document.querySelector('#toast .toast-action')"))
    check("undo: no page errors", not errs)
    if errs: print("   page errors:", errs[:3])
    pg.close()

    # 10. Game-day safety: offline / storage notices, leave warning, wake lock, backup age, iOS Safari notice
    pg, errs = open_page(b, 1440, 900)
    pg.context.set_offline(True); pg.evaluate("()=>window.dispatchEvent(new Event('offline'))"); pg.wait_for_timeout(100)
    off = pg.evaluate("/No internet/.test(document.getElementById('sys-notices').textContent)")
    pg.context.set_offline(False); pg.evaluate("()=>window.dispatchEvent(new Event('online'))"); pg.wait_for_timeout(100)
    check("offline notice appears and goes away again", off and pg.evaluate("document.getElementById('sys-notices').textContent.trim()===''"))
    r = pg.evaluate("""()=>{const orig=Storage.prototype.setItem;
        Storage.prototype.setItem=function(){throw new DOMException('full','QuotaExceededError');};
        songs[0].title='Changed';save(); Storage.prototype.setItem=orig;
        return /could not be saved/.test(document.getElementById('sys-notices').textContent);}""")
    check("storage-full notice appears when saving fails", r)
    pg.evaluate("()=>closeStorageNotice()")
    pg.evaluate("""()=>{window.__wl=0;Object.defineProperty(navigator,'wakeLock',{configurable:true,value:{request:async()=>{window.__wl++;
        return{release:async()=>{},addEventListener(){}}}}});ytReady=true;
        player={setVolume(){},getVolume(){return 100},loadVideoById(){},getCurrentTime(){return 0},getDuration(){return 0},
                stopVideo(){},pauseVideo(){},playVideo(){},getPlayerState(){return 1},seekTo(){},cueVideoById(){}};}""")
    pg.evaluate("()=>playSong(poolFor('intermission')[0],'intermission')"); pg.wait_for_timeout(150)
    leave = pg.evaluate("()=>{const e=new Event('beforeunload',{cancelable:true});window.dispatchEvent(e);return e.defaultPrevented;}")
    check("playing a song takes the screen wake lock and closing the tab asks first", pg.evaluate("window.__wl") == 1 and leave)
    pg.evaluate("()=>masterStop()")
    idle = pg.evaluate("()=>{const e=new Event('beforeunload',{cancelable:true});window.dispatchEvent(e);return e.defaultPrevented;}")
    check("no leave warning when nothing plays", not idle)
    pg.evaluate("()=>switchPage('settings')")
    before = pg.evaluate("document.getElementById('io-backup-age').textContent")
    pg.evaluate("()=>{pendingExport={json:'{}',name:'x.json'};confirmExportDownload();}")
    after = pg.evaluate("document.getElementById('io-backup-age').textContent")
    check(f"backup age: '{before}' -> '{after}'", before == "No backup yet" and after == "Last backup: today")
    check("safety: no page errors", not errs)
    if errs: print("   page errors:", errs[:3])
    pg.close()
    # 11. Music files from this device (v10): add (copy path), bulk add, playback + fades, loudness,
    #     missing files + relink, offline prefers files, export/import, phone layout
    pg, errs = open_page(b, 1440, 900)
    pg.evaluate(r"""()=>{
      window.__wav=(secs,amp,name)=>{const sr=8000,n=sr*secs,buf=new ArrayBuffer(44+n*2),v=new DataView(buf);
        const w=(o,t)=>{for(let i=0;i<t.length;i++)v.setUint8(o+i,t.charCodeAt(i));};
        w(0,'RIFF');v.setUint32(4,36+n*2,true);w(8,'WAVE');w(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);
        v.setUint32(24,sr,true);v.setUint32(28,sr*2,true);v.setUint16(32,2,true);v.setUint16(34,16,true);w(36,'data');v.setUint32(40,n*2,true);
        for(let i=0;i<n;i++)v.setInt16(44+i*2,Math.round(Math.sin(2*Math.PI*440*i/sr)*amp*32767),true);
        return new File([buf],name,{type:'audio/wav'});};
      window.__ytCalls=[];ytReady=true;
      player={setVolume(){},getVolume(){return 100},loadVideoById(o){__ytCalls.push('load:'+o.videoId)},getCurrentTime(){return 0},getDuration(){return 0},
              stopVideo(){__ytCalls.push('stop')},pauseVideo(){},playVideo(){},getPlayerState(){return 1},seekTo(){},getVideoData(){return{}}};}""")
    pg.evaluate("()=>{openAddSongModal({events:['intermission']});asmSwitchTab('file');asmFilesChosen([__wav(12,0.9,'Loud_Song.wav')]);}")
    pg.wait_for_timeout(500)
    r = pg.evaluate("({title:document.getElementById('asm-title').value, dur:asmVideoDuration, local:document.getElementById('asm-local-wrap').style.display!=='none', yt:document.getElementById('asm-player-wrap').style.display})")
    check(f"files: one file opens the preview with its title and length ({r})", r["title"] == "Loud Song" and abs(r["dur"] - 12) < 0.5 and r["local"] and r["yt"] == "none")
    pg.evaluate("()=>{asmClipStart=3;asmClipEnd=9;}")
    pg.evaluate("()=>asmConfirmAdd()"); pg.wait_for_timeout(1500)
    r = pg.evaluate("""async()=>{const s=songs.find(x=>x.title==='Loud Song');if(!s)return null;
        const blob=await mediaDB.get('blobs',s.file.copy);return {ev:s.event,start:s.startAt,dur:s.duration,copy:!!s.file.copy,blob:blob?blob.size:0,gain:s.file.gainDb,
        lib:[...document.querySelectorAll('#song-tbody .lib-file')].some(e=>/Loud_Song[.]wav/.test(e.textContent))}}""")
    check(f"files: added with clip 3 s + 6 s, stored in the browser, shown with 📁, loud file turned down ({r})",
          r and r["ev"] == "intermission" and r["start"] == 3 and r["dur"] == 6 and r["copy"] and r["blob"] > 1000 and r["lib"] and isinstance(r["gain"], (int, float)) and -11 < r["gain"] < -7)
    pg.evaluate("()=>{openAddSongModal({events:['goal_home']});asmSwitchTab('file');asmFilesChosen([__wav(6,0.05,'Quiet One.wav'),__wav(6,0.3,'Second.wav')]);}")
    pg.wait_for_timeout(200)
    bulk = pg.evaluate("document.getElementById('asm-bulk').style.display!=='none' && /2 music files/.test(document.getElementById('asm-bulk').textContent)")
    pg.evaluate("()=>asmConfirmAdd()"); pg.wait_for_timeout(1500)
    r = pg.evaluate("songs.filter(s=>s.file&&s.event==='goal_home').map(s=>[s.title,s.startAt,s.duration,s.file.gainDb])")
    check(f"files: several files at once are added in one go ({r})", bulk and len(r) == 2 and all(x[1] == 0 and x[2] == 0 for x in r) and any(x[0] == "Quiet One" and x[3] == 0 for x in r))
    # several files: tag each song with its own buttons/teams before adding
    pg.evaluate("()=>{teams=[{id:'t_b',name:'Bulk IF'}];save();openAddSongModal();asmSwitchTab('file');asmFilesChosen([__wav(3,0.3,'Int A.wav'),__wav(3,0.3,'Goal B.wav'),__wav(3,0.3,'Hit C.wav')]);}")
    pg.wait_for_timeout(200)
    pill = lambda ev: pg.click(f"#asm-event-checks .event-check-pill:has(input[value={ev}])")
    pg.click("text=Select none"); pg.click(".asm-bulk-row >> nth=0"); pill("intermission")
    pg.click(".asm-bulk-row >> nth=0"); pg.click(".asm-bulk-row >> nth=1"); pill("goal_home")
    pg.click("#asm-team-checks label:has-text('Bulk IF')")
    pg.click("text=Select all")
    mixed = pg.evaluate("[...document.querySelectorAll('#asm-event-checks .event-check-pill.mixed input')].map(i=>i.value).sort().join()")
    pg.evaluate("()=>asmConfirmAdd()"); pg.wait_for_timeout(300)
    refused = pg.evaluate("asmBulkItems && asmBulkItems.map(i=>i.sel).join()")
    pill("hit"); pg.evaluate("()=>asmConfirmAdd()"); pg.wait_for_timeout(1200)
    r = pg.evaluate("['Int A','Goal B','Hit C'].map(t=>songs.filter(s=>s.title===t&&s.file).map(s=>s.event+(s.teams?':'+s.teams.join('+'):'')).join('|'))")
    check(f"files: several files get their own buttons/teams before adding (mixed={mixed}, refused={refused}, {r})",
          mixed == "goal_home,intermission" and refused == "false,false,true" and r == ["intermission", "goal_home:t_b", "hit"])
    # playback: YouTube song, then a file song (YouTube stops), start point, fades through the gain node
    pg.evaluate("()=>{globalConfig.fadeInDuration=0;playSong(songs.find(s=>s.videoId&&s.event==='intermission'),'intermission');}")
    pg.evaluate("()=>playSong(songs.find(s=>s.title==='Loud Song'),'intermission')"); pg.wait_for_timeout(1200)
    r = pg.evaluate("({st:localEngine.getPlayerState(),t:localEngine.getCurrentTime(),yt:__ytCalls.slice(-1)[0],dbg:localEngine._debug(),scrub:scrubVideoDuration})")
    check(f"files: plays from its start point, YouTube player stopped, loudness applied ({r['st']}, {r['t']:.1f}s, gain {r['dbg']['gain']})",
          r["st"] == 1 and 3 <= r["t"] < 5 and r["yt"] == "stop" and 0.2 < r["dbg"]["gain"] < 0.5 and abs(r["scrub"] - 12) < 0.5)
    pg.evaluate("()=>P().setVolume(50)")
    half = pg.evaluate("localEngine._debug().gain")
    pg.evaluate("()=>spacebarAction()"); pg.wait_for_timeout(200)
    paused = pg.evaluate("isPaused && localEngine.getPlayerState()===2")
    pg.evaluate("()=>spacebarAction()"); pg.wait_for_timeout(500)
    check("files: volume fades through the gain node, pause and resume work", 0.1 < half < 0.25 and paused and pg.evaluate("localEngine.getPlayerState()===1 && !isPaused"))
    pg.evaluate("()=>masterStop()")
    check("files: Stop stops the music file", pg.evaluate("localEngine.getPlayerState()===-1 && !currentSong"))
    # missing file → ⚠, notice, skipped by the shuffle; relink by picking the file again
    pg.evaluate("""()=>{songs.push({id:'mf1',title:'Gone Song',file:{name:'Gone.wav',size:96044,copy:'c_nothere'},event:'timeout',startAt:0,duration:0});save();}""")
    pg.evaluate("()=>checkLocalFiles()"); pg.wait_for_timeout(400)
    r = pg.evaluate("({miss:!!missingFiles['file:c_nothere'],note:/can't be found/.test(document.getElementById('sys-notices').textContent),warn:/⚠/.test([...document.querySelectorAll('#song-tbody tr')].find(t=>/Gone Song/.test(t.textContent)).textContent),q:buildQueue('timeout').some(s=>s.id==='mf1')})")
    check(f"files: a missing file gets ⚠ + 'Find files' notice and the shuffle skips it ({r})", r["miss"] and r["note"] and r["warn"] and not r["q"])
    pg.evaluate("()=>relinkFromFiles([__wav(6,0.3,'Gone.wav')])"); pg.wait_for_timeout(800)
    r = pg.evaluate("({miss:Object.keys(missingFiles).length,copy:songs.find(s=>s.id==='mf1').file.copy,note:document.getElementById('sys-notices').textContent.trim()})")
    check(f"files: picking the file again fixes it ({r['copy']})", r["miss"] == 0 and r["copy"] != "c_nothere" and r["note"] == "")
    # renamed files: found by size when picking files again (only when unambiguous); 📂 picks a song's file by hand
    pg.evaluate("""()=>{songs.push({id:'rn1',title:'Renamed Song',file:{name:'Old_Name.wav',size:112044,copy:'c_gone1'},event:'timeout',startAt:2,duration:0},
                                  {id:'rn2',title:'Pick Me',file:{name:'Pick.wav',size:96044,dur:6,copy:'c_gone2'},event:'hit',startAt:1,duration:0});save();}""")
    pg.evaluate("()=>checkLocalFiles()"); pg.wait_for_timeout(400)
    btn = pg.evaluate("[...document.querySelectorAll('#song-tbody tr')].filter(t=>/Renamed Song|Pick Me/.test(t.textContent)).every(t=>!!t.querySelector('.btn-locate'))")
    pg.evaluate("()=>relinkFromFiles([__wav(7,0.3,'New Name.wav')])"); pg.wait_for_timeout(800)
    r = pg.evaluate("({f:songs.find(s=>s.id==='rn1').file, still:!!missingFiles['file:c_gone2']})")
    check(f"files: a renamed file is matched by its size when picking files again; missing songs show 📂 ({r['f']['name']})",
          btn and r["f"]["name"] == "New Name.wav" and r["f"]["copy"] != "c_gone1" and r["still"])
    pg.evaluate("""()=>{songs.push({id:'am1',title:'Twin A',file:{name:'A.wav',size:136044,copy:'c_am1'},event:'hit',startAt:0,duration:0},
                                  {id:'am2',title:'Twin B',file:{name:'B.wav',size:136044,copy:'c_am2'},event:'hit',startAt:0,duration:0});save();}""")
    pg.evaluate("()=>checkLocalFiles()"); pg.wait_for_timeout(300)
    pg.evaluate("()=>relinkFromFiles([__wav(8.5,0.3,'C.wav')])"); pg.wait_for_timeout(600)
    check("files: two missing songs of the same size are not guessed (no wrong match)",
          pg.evaluate("songs.filter(s=>s.id==='am1'||s.id==='am2').every(s=>/^c_am/.test(s.file.copy))"))
    pg.evaluate("()=>{songs=songs.filter(s=>s.id!=='am1'&&s.id!=='am2');save();}")
    locate_dialogs = []; pg.on("dialog", lambda d: locate_dialogs.append(d.message))
    pg.evaluate("()=>useLocatedFile(songs.find(s=>s.id==='rn2'),{file:__wav(6,0.3,'Pick_v2.wav'),path:null})"); pg.wait_for_timeout(600)
    same = pg.evaluate("({n:songs.find(s=>s.id==='rn2').file.name,start:songs.find(s=>s.id==='rn2').startAt,miss:Object.keys(missingFiles).length,undo:!!document.querySelector('#toast .toast-action')})")
    pg.evaluate("()=>useLocatedFile(songs.find(s=>s.id==='rn2'),{file:__wav(10,0.9,'Other recording.wav'),path:null})"); pg.wait_for_timeout(1500)
    diff = pg.evaluate("({f:songs.find(s=>s.id==='rn2').file,toast:document.getElementById('toast').textContent})")
    pg.click("#toast .toast-action"); pg.wait_for_timeout(300)
    back = pg.evaluate("songs.find(s=>s.id==='rn2').file.name")
    check(f"files: 📂 pick: same size used quietly; other size used too, with a warning + UNDO; start time kept ({same}, back={back})",
          not locate_dialogs and same["n"] == "Pick_v2.wav" and same["start"] == 1 and same["miss"] == 0 and not same["undo"]
          and diff["f"]["name"] == "Other recording.wav" and diff["f"]["size"] == 160044 and diff["f"].get("dur") == 10
          and "might not be the same" in diff["toast"] and "0:06 → 0:10" in diff["toast"] and back == "Pick_v2.wav")
    # offline: buttons with both kinds play only music files
    pg.evaluate("()=>{songs.push({id:'yt_i',title:'YT Int',videoId:'abcdefghijk',event:'intermission',startAt:0,duration:0});}")
    pg.context.set_offline(True); pg.evaluate("()=>window.dispatchEvent(new Event('offline'))")
    r = pg.evaluate("[...Array(20)].map(()=>buildQueue('intermission').every(s=>!!s.file)).every(Boolean)")
    pg.context.set_offline(False); pg.evaluate("()=>window.dispatchEvent(new Event('online'))")
    check("files: offline, a button with YouTube songs and music files plays only the files", r and pg.evaluate("buildQueue('intermission').some(s=>!!s.videoId)"))
    # export / import / migration
    exp = json.loads(pg.evaluate("exportPayload()"))
    f_song = [x for x in exp["songs"] if x.get("file")]
    r = pg.evaluate("""()=>{const d=migrateImport({version:10,songs:[
        {id:'a',title:'ok',event:'hit',file:{name:'a.mp3',size:1,path:'x/a.mp3',junk:1}},
        {id:'b',title:'bad',event:'hit',file:'nope',videoId:'abcdefghijk'},
        {id:'c',title:'v9',event:'hit',videoId:'abcdefghijk'}]});return d.songs.map(s=>JSON.stringify(s.file||null));}""")
    check(f"files: exported as v10 with file references; import keeps good refs, drops bad ones ({r})",
          exp["version"] == 10 and len(f_song) >= 3 and r == ['{"name":"a.mp3","size":1,"path":"x/a.mp3"}', 'null', 'null'])
    r = pg.evaluate("""()=>{try{migrateImport({version:11,songs:[]});return 'accepted';}catch(e){return e.message;}}""")
    check("files: a file from a newer version is refused clearly", "newer" in r)
    # team panel copy keeps the file; undo + clean-up of copies
    pg.evaluate("()=>{teams=[{id:'t_f',name:'File FC'}];tagTeamSong(songs.find(s=>s.title==='Loud Song').id,'t_f');}")
    r = pg.evaluate("songs.filter(s=>s.title==='Loud Song'&&s.event==='goal_home').map(s=>!!(s.file&&s.file.copy&&!s.videoId&&s.teams[0]==='t_f'))")
    check("files: adding a file song to a team copies the file reference", r == [True])
    pg.evaluate("""async()=>{await mediaDB.put('blobs','c_orphan',new Blob(['x']));}""")
    pg.evaluate("()=>cleanUpCopies()"); pg.wait_for_timeout(600)
    r = pg.evaluate("""async()=>{const k=await mediaDB.keys('blobs');return {orphan:k.includes('c_orphan'),kept:songs.filter(s=>s.file&&s.file.copy).every(s=>k.includes(s.file.copy))}}""")
    check(f"files: unused copies are cleaned up, used ones kept ({r})", not r["orphan"] and r["kept"])
    pg.reload(); pg.wait_for_timeout(1200)
    check("files: music-file songs survive a reload and none are missing", pg.evaluate("songs.filter(s=>s.file).length>=5 && Object.keys(missingFiles).length===0"))
    pg.set_viewport_size({"width": 390, "height": 844}); pg.wait_for_timeout(200)
    pg.evaluate("()=>{switchPage('settings');openAddSongModal();asmSwitchTab('file');}"); pg.wait_for_timeout(200)
    r = pg.evaluate("({o:document.documentElement.scrollWidth>innerWidth,tab:document.getElementById('asm-tab-file').getBoundingClientRect().right<=innerWidth+1,lib:document.querySelectorAll('.song-card .lib-file-icon').length})")
    check(f"files: phone: Add Song tabs fit, library cards show 📁 ({r})", not r["o"] and r["tab"] and r["lib"] >= 5)
    check("files: no page errors", not errs)
    if errs: print("   page errors:", errs[:3])
    pg.close()
    # 12. Music folder mode (Chrome/Edge on a computer), with a simulated folder (real file windows can't be scripted)
    pg, errs = open_page(b, 1440, 900)
    fm = pg.evaluate("FOLDER_MODE")
    pg.evaluate(r"""()=>{
      const wav=(name)=>{const sr=8000,n=sr*8,buf=new ArrayBuffer(44+n*2),v=new DataView(buf);const w=(o,t)=>{for(let i=0;i<t.length;i++)v.setUint8(o+i,t.charCodeAt(i));};
        w(0,'RIFF');v.setUint32(4,36+n*2,true);w(8,'WAVE');w(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);
        v.setUint32(24,sr,true);v.setUint32(28,sr*2,true);v.setUint16(32,2,true);v.setUint16(34,16,true);w(36,'data');v.setUint32(40,n*2,true);
        for(let i=0;i<n;i++)v.setInt16(44+i*2,Math.round(Math.sin(i/3)*0.2*32767),true);return new File([buf],name,{type:'audio/wav'});};
      const fileH=(n,f)=>({kind:'file',name:n,getFile:async()=>f});
      window.fakeDir=(name,tree)=>({kind:'directory',name,perm:'granted',
        async getDirectoryHandle(n){const t=tree[n];if(!t||t instanceof File)throw new DOMException('x','NotFoundError');return fakeDir(n,t);},
        async getFileHandle(n){const t=tree[n];if(!(t instanceof File))throw new DOMException('x','NotFoundError');return fileH(n,t);},
        async *entries(){for(const [n,t] of Object.entries(tree)) yield [n,t instanceof File?fileH(n,t):fakeDir(n,t)];},
        async queryPermission(){return this.perm;}, async requestPermission(){return this.perm='granted';}});
      window.__tree={Goals:{'Horn.wav':wav('Horn.wav')},'Other.wav':wav('Other.wav')};
      musicFolder=fakeDir('Music',__tree); folderPerm='granted';
      songs.push({id:'p1',title:'Horn',file:{name:'Horn.wav',size:128044,path:'Goals/Horn.wav'},event:'hit',startAt:1,duration:0});
      songs.push({id:'p2',title:'Moved',file:{name:'Other.wav',size:128044,path:'Old/Other.wav'},event:'hit',startAt:0,duration:0});
      save(); ytReady=true; player={setVolume(){},getVolume(){return 100},loadVideoById(){},stopVideo(){},getCurrentTime(){return 0},getPlayerState(){return -1}};}""")
    pg.evaluate("()=>checkLocalFiles()"); pg.wait_for_timeout(300)
    r = pg.evaluate("({p1:!!missingFiles['file:Goals/Horn.wav'],p2:!!missingFiles['file:Old/Other.wav']})")
    pg.evaluate("()=>playSong(songs.find(s=>s.id==='p1'),'hit')"); pg.wait_for_timeout(900)
    check(f"folder: a song in the music folder plays straight from it, a moved one is flagged (folder mode={fm}, {r})",
          fm and not r["p1"] and r["p2"] and pg.evaluate("localEngine.getPlayerState()===1 && localEngine.getCurrentTime()>=1"))
    pg.evaluate("()=>masterStop()")
    pg.evaluate("()=>{musicFolder.perm='prompt';}"); pg.evaluate("()=>refreshFolderPerm()"); pg.wait_for_timeout(200)
    ask = pg.evaluate("/Allow Arena DJ to read your music folder/.test(document.getElementById('sys-notices').textContent)")
    pg.evaluate("()=>allowMusicFolder()"); pg.wait_for_timeout(300)
    check("folder: after a restart it asks once to Allow the folder, then the notice moves on", ask and pg.evaluate("folderPerm==='granted' && !/Allow Arena DJ/.test(document.getElementById('sys-notices').textContent)"))
    pg.evaluate("()=>{window.showDirectoryPicker=async()=>fakeDir('Music',__tree);}")
    pg.evaluate("()=>findMissingFiles()"); pg.wait_for_timeout(800)
    r = pg.evaluate("({path:songs.find(s=>s.id==='p2').file.path,miss:Object.keys(missingFiles).length})")
    check(f"folder: 'Find files' finds a moved file by name ({r})", r["path"] == "Other.wav" and r["miss"] == 0)
    pg.evaluate("""async()=>{const f=__tree.Goals['Horn.wav'];const g=new File([await f.arrayBuffer(),new Uint8Array(10)],'Horn (live).wav');
        delete __tree.Goals['Horn.wav'];__tree.Goals['Horn (live).wav']=g;songs.find(s=>s.id==='p1').file.size=g.size;save();await checkLocalFiles();}""")
    pg.wait_for_timeout(300); pg.evaluate("()=>findMissingFiles()"); pg.wait_for_timeout(800)
    r = pg.evaluate("({f:songs.find(s=>s.id==='p1').file,miss:Object.keys(missingFiles).length})")
    check(f"folder: 'Find files' also finds a renamed file by its size ({r['f']['path']})", r["f"]["path"] == "Goals/Horn (live).wav" and r["f"]["name"] == "Horn (live).wav" and r["miss"] == 0)
    pg.evaluate("()=>{switchPage('settings');openAddSongModal();asmSwitchTab('file');}")
    check("folder: the Add Song file tab shows the music folder", pg.evaluate("/Music folder: Music/.test(document.getElementById('asm-file-hint').textContent) && /Choose music files/.test(document.getElementById('asm-file-btn').textContent)"))
    check("folder: no page errors", not errs)
    if errs: print("   page errors:", errs[:3])
    pg.close()
    ctx = b.new_context(viewport={"width": 390, "height": 844}, user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")
    pg = ctx.new_page(); pg.route("**/*", route); pg.goto(URL); pg.wait_for_timeout(700)
    shown = pg.evaluate("/Home Screen/.test(document.getElementById('sys-notices').textContent)")
    wide = pg.evaluate("document.documentElement.scrollWidth>innerWidth")
    pg.evaluate("()=>dismissIosNotice()"); pg.reload(); pg.wait_for_timeout(700)
    check("iPhone Safari tab: Home Screen notice, fits the phone, stays dismissed",
          shown and not wide and pg.evaluate("document.getElementById('sys-notices').textContent.trim()===''"))
    ctx.close()
    # 12. Arena buzzer: top-bar button, built-in sounds 2-5 s and louder than the music, press again = stop,
    #     own sound file (cut to 5 s, survives a reload), optional shortcut (never while typing), fits phones
    pg, errs = open_page(b, 1440, 900)
    lv = pg.evaluate("""async()=>{const out={};for(const k of Object.keys(BUZZER_PRESETS)){const buf=normalizeBuzz(await synthBuzzer(k));
        const d=buf.getChannelData(0);let s=0,pk=0;for(const x of d){s+=x*x;pk=Math.max(pk,Math.abs(x));}
        out[k]={dur:buf.duration,db:20*Math.log10(Math.sqrt(s/d.length)),pk};}return out;}""")
    check(f"buzzer: built-in sounds are 2-5 s and louder than the music (-14 dB), no clipping ({ {k:(round(v['dur'],1),round(v['db'],1)) for k,v in lv.items()} })",
          all(2 <= v["dur"] <= 5 and -12 < v["db"] < -6 and v["pk"] < 1 for v in lv.values()))
    pg.click("#nav-buzzer"); pg.wait_for_timeout(400)
    on1 = pg.evaluate("document.getElementById('nav-buzzer').classList.contains('on') && !!buzzSrc")
    pg.click("#nav-buzzer"); pg.wait_for_timeout(200)
    off1 = pg.evaluate("!document.getElementById('nav-buzzer').classList.contains('on') && !buzzSrc")
    pg.evaluate("()=>setBuzzerPreset('short')"); pg.click("#nav-buzzer"); pg.wait_for_timeout(2600)
    ended = pg.evaluate("!buzzOn && !buzzSrc")
    check(f"buzzer: press sounds it, press again stops it, it ends by itself (on {on1}, stop {off1}, end {ended})", on1 and off1 and ended)
    pg.evaluate(r"""async()=>{const sr=8000,n=sr*8,buf=new ArrayBuffer(44+n*2),v=new DataView(buf);
        const w=(o,t)=>{for(let i=0;i<t.length;i++)v.setUint8(o+i,t.charCodeAt(i));};
        w(0,'RIFF');v.setUint32(4,36+n*2,true);w(8,'WAVE');w(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);
        v.setUint32(24,sr,true);v.setUint32(28,sr*2,true);v.setUint16(32,2,true);v.setUint16(34,16,true);w(36,'data');v.setUint32(40,n*2,true);
        for(let i=0;i<n;i++)v.setInt16(44+i*2,Math.round(Math.sin(2*Math.PI*300*i/sr)*0.1*32767),true);
        await buzzerFileChosen([new File([buf],'My Horn.wav',{type:'audio/wav'})]);}""")
    pg.reload(); pg.wait_for_timeout(700)
    r = pg.evaluate("""async()=>{openPlaybackModal();const b=await buzzerBuffer();const sel=document.getElementById('cfg-buzzer');
        return {preset:buzzerCfg.preset,dur:b.duration,label:sel.options[sel.selectedIndex].text}}""")
    check(f"buzzer: own sound file is kept after a reload and cut to 5 s ({r})", r["preset"] == "file" and abs(r["dur"] - 5) < 0.05 and "My Horn.wav" in r["label"])
    pg.evaluate("()=>{setBuzzerPreset('classic');closePlaybackModal();kbdConfig.__buzzer='z';}")
    pg.evaluate("()=>{switchPage('live');toggleUpNextDropdown('intermission');}"); pg.wait_for_timeout(200)
    pg.focus(".up-next-dropdown input"); pg.keyboard.press("z"); pg.wait_for_timeout(300)
    typed = pg.evaluate("buzzOn")
    pg.evaluate("()=>document.activeElement.blur()"); pg.keyboard.press("Escape"); pg.mouse.click(5, 300); pg.keyboard.press("z"); pg.wait_for_timeout(400)
    keyed = pg.evaluate("buzzOn"); pg.evaluate("()=>stopBuzzer()")
    check(f"buzzer: shortcut works, but not while typing in a search box (typing {typed}, key {keyed})", not typed and keyed)
    check("buzzer: no page errors", not errs)
    if errs: print("   page errors:", errs[:3])
    pg.close()
    for (w, h) in [(360, 780), (390, 844), (844, 390), (1024, 700)]:
        pg, errs = open_page(b, w, h)
        r = pg.evaluate("""()=>{const r=document.getElementById('nav-buzzer').getBoundingClientRect();
            return {vis:r.width>0&&r.right<=innerWidth+0.5,over:document.documentElement.scrollWidth>innerWidth}}""")
        check(f"buzzer: button visible in the top bar, no horizontal scroll at {w}x{h}", r["vis"] and not r["over"])
        pg.close()
    b.close()

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
