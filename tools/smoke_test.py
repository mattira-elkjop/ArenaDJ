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
    b = p.chromium.launch()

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
    b.close()

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
