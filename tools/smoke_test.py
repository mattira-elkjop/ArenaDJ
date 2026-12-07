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
    "+ Add a new song from YouTube" opens pre-filled and returns to the Teams window
  * arranging on a touch phone (from Settings): tap-to-swap, Hide, tap a hidden one back, nothing plays
    while arranging, order survives reload; click-to-swap on desktop
  * setups: create/switch/reload keep songs, hidden buttons and timings per setup; teams are shared;
    export-all + import-bundle round trip; import-as-new-setup; an interrupted switch repairs itself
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
    b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)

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
    pg.click("button:has-text('+ Add a new song from YouTube')")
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
    check(f"setups: import as new setup -> '{r['name']}'", r["name"] == "Junior (2)" and r["btns"] == 3 and json.loads(out1["j"])["version"] == 9)
    # interrupted switch: a snapshot for the active setup wins on load
    pg.evaluate("()=>{LS.setItem('arenaDJ_setup_'+setups.active, JSON.stringify({songs:[{id:'x1',title:'Healed',videoId:'abcdefghijk',event:'intermission',startAt:0,duration:0}],layoutConfig:null,eventNames:{},playback:{}}));}")
    pg.reload(); pg.wait_for_timeout(700)
    check("setups: interrupted switch repairs itself on reload", pg.evaluate("songs.length===1&&songs[0].title==='Healed'&&!LS.getItem('arenaDJ_setup_'+setups.active)"))
    pg.set_viewport_size({"width": 390, "height": 844}); pg.wait_for_timeout(300)
    check("setups: phone with Setup + matchup bar has no overflow", not pg.evaluate("document.documentElement.scrollWidth>innerWidth"))
    check("setups: no page errors", not errs)
    if errs: print("   page errors:", errs[:3])
    pg.close()
    b.close()

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
