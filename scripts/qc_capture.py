#!/usr/bin/env python3
"""QC + screenshot capture for 추천문법 v2.

Starts a local static server on docs/, drives headless Chrome through CDP,
checks every key template for console errors / mobile horizontal scroll /
broken images, and writes the README screenshots into repo-root screenshots/.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import websocket

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SHOTS = ROOT / "screenshots"
SHOTS.mkdir(exist_ok=True)
ARCHIVE = ROOT / "qc_archive"
ARCHIVE.mkdir(exist_ok=True)

CHROME = "/workspace/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell"
ENV = dict(os.environ)
ENV["LD_LIBRARY_PATH"] = "/workspace/.cache/chrome_syslibs/usr/lib/x86_64-linux-gnu:/workspace/.cache/lo/syslibs/usr/lib/x86_64-linux-gnu"
PORT = 8765
CDP_PORT = 9337
BASE = f"http://127.0.0.1:{PORT}"
TXT_FULL = "침실 무드등 추천 — 3000K 전구색으로 은은하게, 플리커프리 설계로 눈이 편한 무드등입니다. 리모컨으로 밝기를 바꿀 수 있어요."
TXT_PART = "침실 무드등 추천 3000K"

httpd = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1", "--directory", str(DOCS)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.8)

profile = Path("/tmp/pg_v2_chrome_profile")
subprocess.run(["rm", "-rf", str(profile)])
proc = subprocess.Popen(
    [CHROME, "--no-sandbox", "--disable-gpu", "--hide-scrollbars", f"--remote-debugging-port={CDP_PORT}",
     "--window-size=1440,900", f"--user-data-dir={profile}", "about:blank"],
    env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)


def wait_ws():
    for _ in range(80):
        try:
            lst = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json").read())
            for t in lst:
                if t.get("type") == "page":
                    return t["webSocketDebuggerUrl"]
        except Exception:
            pass
        time.sleep(0.4)
    raise SystemExit("no chrome debugging target")


ws = websocket.create_connection(wait_ws(), timeout=90)
mid = 0
events: list[dict] = []


def send(method, params=None):
    global mid
    mid += 1
    ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
    while True:
        m = json.loads(ws.recv())
        if m.get("id") == mid:
            return m
        events.append(m)


def ev(expr, await_promise=False):
    r = send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": await_promise})
    res = r.get("result", {}).get("result", {})
    if "exceptionDetails" in r.get("result", {}):
        return {"__exception__": r["result"]["exceptionDetails"].get("text")}
    return res.get("value")


def goto(url, wait=1.0):
    events.clear()
    send("Page.navigate", {"url": url})
    for _ in range(80):
        time.sleep(0.15)
        if ev("document.readyState") == "complete":
            break
    time.sleep(wait)


def wait_check_result(timeout=6.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        txt = ev("(document.getElementById('chk-result') && !document.getElementById('chk-result').hidden) ? document.getElementById('chk-result').innerText.slice(0,400) : ''")
        busy = ev("(document.getElementById('chk-result') || {}).getAttribute ? document.getElementById('chk-result').getAttribute('aria-busy') : null")
        if txt and busy != "true" and ("기준어" in txt or "점검할" in txt or "오류" in txt):
            return txt
        time.sleep(0.15)
    return ev("document.getElementById('chk-result') ? document.getElementById('chk-result').innerText.slice(0,400) : 'NO RESULT'")


def shot(name: str, x: float, y: float, w: float, h: float):
    r = send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True,
                                        "clip": {"x": x, "y": y, "width": w, "height": h, "scale": 1}})
    data = base64.b64decode(r["result"]["data"])
    out_dir = ARCHIVE if name.startswith("_archive_") else SHOTS
    (out_dir / name).write_bytes(data)
    return len(data)


def page_metrics():
    return ev("({sw: document.documentElement.scrollWidth, iw: window.innerWidth, sh: document.documentElement.scrollHeight, ih: window.innerHeight})")


def console_errors():
    out = []
    for e in events:
        m = e.get("method")
        p = e.get("params", {})
        if m == "Runtime.exceptionThrown":
            out.append({"type": "exception", "text": str(p.get("exceptionDetails", {}).get("text"))[:300]})
        elif m == "Runtime.consoleAPICalled" and p.get("type") == "error":
            args = [str(a.get("value") or a.get("description") or "")[:200] for a in p.get("args", [])]
            out.append({"type": "console.error", "text": " ".join(args)[:300]})
        elif m == "Log.entryAdded" and p.get("entry", {}).get("level") == "error":
            out.append({"type": "log.error", "text": str(p["entry"].get("text"))[:300]})
        elif m == "Network.loadingFailed":
            out.append({"type": "network.failed", "text": str(p.get("errorText"))[:200] + " " + str(p.get("requestId"))})
    return out


def scroll_to_result():
    ev("""(() => { const el = document.getElementById('chk-result'); if (el) { const y = el.getBoundingClientRect().top + window.scrollY - 36; window.scrollTo(0, Math.max(0, y)); } return window.scrollY; })()""")
    time.sleep(0.4)


report = {"desktop": {}, "mobile": {}, "console": {}, "checks": {}}
send("Page.enable")
send("Runtime.enable")
send("Log.enable")
send("Network.enable")

# ---------------- desktop 1440x900 ----------------
send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 2, "mobile": False})

# 1) home
goto(BASE + "/", 0.8)
m = page_metrics()
report["desktop"]["home"] = m
shot("desktop-home.png", 0, 0, 1440, 900)
full_h = min(int(m["sh"]), 7000)
shot("_archive_home_full.png", 0, 0, 1440, full_h)
report["console"]["home"] = console_errors()

# 2) category lighting
goto(BASE + "/c/products-home-lighting/", 0.8)
m = page_metrics()
report["desktop"]["category"] = m
shot("desktop-lighting.png", 0, 0, 1440, 900)
report["console"]["category"] = console_errors()
report["checks"]["desktop_hscroll"] = m["sw"] <= m["iw"] + 1

# 3) insights
goto(BASE + "/insights/", 0.8)
m = page_metrics()
report["desktop"]["insights"] = m
shot("desktop-insights.png", 0, 0, 1440, 900)
shot("_archive_insights_full.png", 0, 0, 1440, min(int(m["sh"]), 9000))
report["console"]["insights"] = console_errors()

# 4) word page
goto(BASE + "/w/" + urllib.parse.quote("색온도") + "/", 0.6)
m = page_metrics()
report["desktop"]["word"] = m
report["console"]["word"] = console_errors()

# 5) question page
goto(BASE + "/q/home-lighting-best-desk-lamp/", 0.6)
m = page_metrics()
report["desktop"]["question"] = m
report["console"]["question"] = console_errors()

# 6) brand page
goto(BASE + "/e/" + urllib.parse.quote("루이스폴센") + "/", 0.6)
m = page_metrics()
report["desktop"]["brand"] = m
report["console"]["brand"] = console_errors()

# 7) about
goto(BASE + "/about/", 0.8)
m = page_metrics()
report["desktop"]["about"] = m
report["console"]["about"] = console_errors()

# 8) check — first a partial text (1/20) then the sample (6/20) → Before → After
goto(BASE + "/check/?c=products-home-lighting&autorun=1&text=" + urllib.parse.quote(TXT_PART), 0.3)
first = wait_check_result()
report["checks"]["check_partial_text"] = first
goto(BASE + "/check/?sample=1", 0.3)
sample_txt = wait_check_result()
report["checks"]["check_sample_text"] = sample_txt
report["checks"]["check_sample_has_6"] = ("6개" in sample_txt or "6 / 20" in sample_txt or "20개 중 6개" in sample_txt)
report["checks"]["check_before_after"] = ev("(document.querySelector('#chk-result .diff') || {}).innerText || ''")
scroll_to_result()
clip_y = float(ev("(() => { const r=document.getElementById('chk-result').getBoundingClientRect(); return r.top + window.scrollY - 10; })()"))
shot("check-result-desktop.png", 0, clip_y, 1440, 900)
report["console"]["check"] = console_errors()
# history list
report["checks"]["check_history_text"] = ev("(document.getElementById('chk-history') || {}).innerText || ''")

# 9) check — empty submit error state
goto(BASE + "/check/", 0.5)
ev("document.getElementById('chk-submit').click()")
time.sleep(0.4)
empty_msg = ev("(document.getElementById('chk-result') || {}).innerText || ''")
report["checks"]["check_empty_message"] = empty_msg[:200]
shot("check-empty-state.png", 0, 0, 1440, 900)
report["console"]["check_empty"] = console_errors()

# 10) check — over-length input (30,001 chars) via JS
ev("""(() => { const ta=document.getElementById('chk-text'); ta.value = '가성비 좋은 조명은? '.repeat(2600) + 'x'; document.getElementById('chk-submit').click(); return true; })()""")
time.sleep(0.6)
warn = ev("(document.querySelector('#chk-result .warn') || {}).innerText || ''")
report["checks"]["check_overlength_warn"] = warn
report["console"]["check_overlength"] = console_errors()

# 11) data-load failure: block check-data.js
send("Network.setBlockedURLs", {"urls": ["*check-data.js*"]})
goto(BASE + "/check/", 0.8)
report["checks"]["check_data_error_message"] = ev("(document.getElementById('chk-error') || {}).innerText || ''")
shot("check-data-error.png", 0, 0, 1440, 900)
report["console"]["check_data_error"] = console_errors()
send("Network.setBlockedURLs", {"urls": []})

# 12) localStorage blocked: override localStorage getter before script runs
send("Page.addScriptToEvaluateOnNewDocument", {"source": "Object.defineProperty(window, 'localStorage', { get: function(){ throw new Error('storage blocked'); } });"})
goto(BASE + "/check/?sample=1", 0.3)
wait_check_result()
report["checks"]["check_storage_note"] = ev("(document.getElementById('storage-note') || {}).innerText || ''")
report["checks"]["check_result_when_storage_blocked"] = ev("(document.getElementById('chk-result') || {}).innerText.slice(0,120) || ''")
shot("check-storage-blocked.png", 0, 0, 1440, 900)
report["console"]["check_storage_blocked"] = console_errors()
# remove the override by reloading a fresh target is complex; we will just relaunch for mobile below.

# ---------------- mobile 390x844 ----------------
proc.terminate()
time.sleep(0.5)
subprocess.run(["rm", "-rf", str(profile)])
proc = subprocess.Popen(
    [CHROME, "--no-sandbox", "--disable-gpu", "--hide-scrollbars", f"--remote-debugging-port={CDP_PORT}",
     "--window-size=390,844", f"--user-data-dir={profile}", "about:blank"],
    env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
ws.close()
ws = websocket.create_connection(wait_ws(), timeout=90)
send("Page.enable"); send("Runtime.enable"); send("Log.enable"); send("Network.enable")
send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})

mobile_pages = [
    ("home", "/"),
    ("lighting", "/c/products-home-lighting/"),
    ("bedding", "/c/products-home-bedding/"),
    ("air", "/c/products-home-air/"),
    ("suncare", "/c/products-beauty-suncare/"),
    ("insights", "/insights/"),
    ("word", "/w/" + urllib.parse.quote("색온도") + "/"),
    ("question", "/q/home-lighting-best-desk-lamp/"),
    ("brand", "/e/" + urllib.parse.quote("루이스폴센") + "/"),
    ("about", "/about/"),
    ("check", "/check/"),
    ("404", "/404.html"),
]
for name, path in mobile_pages:
    goto(BASE + path, 0.8)
    mm = page_metrics()
    report["mobile"][name] = mm
    report["console"]["mobile_" + name] = console_errors()

goto(BASE + "/", 0.8)
shot("mobile-home.png", 0, 0, 390, 844)

goto(BASE + "/c/products-home-lighting/", 0.8)
shot("mobile-lighting.png", 0, 0, 390, 844)
# scroll to dictionary start for a second look? keep top as the canonical shot

goto(BASE + "/insights/", 0.8)
shot("mobile-insights.png", 0, 0, 390, 844)

# mobile check: partial → sample → Before → After, scroll to result
goto(BASE + "/check/?c=products-home-lighting&autorun=1&text=" + urllib.parse.quote(TXT_PART), 0.3)
wait_check_result()
goto(BASE + "/check/?sample=1", 0.3)
mtxt = wait_check_result()
report["checks"]["mobile_check_sample_text"] = mtxt
report["checks"]["mobile_check_before_after"] = ev("(document.querySelector('#chk-result .diff') || {}).innerText || ''")
scroll_to_result()
clip_y_m = float(ev("(() => { const r=document.getElementById('chk-result').getBoundingClientRect(); return r.top + window.scrollY - 10; })()"))
shot("check-result-mobile.png", 0, clip_y_m, 390, 844)
report["console"]["mobile_check_result"] = console_errors()

# mobile empty error state
goto(BASE + "/check/", 0.5)
ev("document.getElementById('chk-submit').click()")
time.sleep(0.4)
shot("check-empty-state-mobile.png", 0, 0, 390, 844)

# verify images on about page loaded
goto(BASE + "/about/", 1.0)
report["checks"]["about_images"] = ev("""(async () => { const out=[]; for (const i of document.querySelectorAll('img')) { const src=i.getAttribute('src'); try { const r=await fetch(src); out.push({src, status:r.status, ok:r.ok}); } catch(e) { out.push({src, ok:false}); } } return out; })()""", True)

report["checks"]["mobile_hscroll_ok"] = all(
    v["sw"] <= v["iw"] + 1 for v in report["mobile"].values()
)
report["checks"]["mobile_hscroll_bad"] = {k: v for k, v in report["mobile"].items() if v["sw"] > v["iw"] + 1}

ws.close()
proc.terminate()
httpd.terminate()

(ROOT / "qc_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({
    "desktop": report["desktop"],
    "mobile_hscroll_ok": report["checks"]["mobile_hscroll_ok"],
    "mobile_hscroll_bad": report["checks"]["mobile_hscroll_bad"],
    "check_sample_has_6": report["checks"]["check_sample_has_6"],
    "check_before_after": report["checks"]["check_before_after"],
    "check_empty_message": report["checks"]["check_empty_message"],
    "check_overlength_warn": report["checks"]["check_overlength_warn"],
    "check_data_error_message": report["checks"]["check_data_error_message"],
    "check_storage_note": report["checks"]["check_storage_note"],
    "about_images": report["checks"]["about_images"],
    "console_topics": {k: len(v) for k, v in report["console"].items() if v},
}, ensure_ascii=False, indent=1))
print("console error samples:", {k: v[:3] for k, v in report["console"].items() if v})
