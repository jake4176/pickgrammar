#!/usr/bin/env python3
"""QC + screenshot capture for 추천문법 v3.

Starts a local static server on docs/, drives headless Chrome through CDP,
checks every key template for console errors / mobile horizontal scroll /
broken images / the v3 Before → After booster and 다음 행동 card, and writes
the README screenshots into repo-root screenshots/.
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

CHROME = os.environ.get("CHROME_PATH") or "/workspace/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell"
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

profile = Path("/tmp/pg_v3_chrome_profile")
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
        txt = ev("(document.getElementById('chk-result') && !document.getElementById('chk-result').hidden) ? document.getElementById('chk-result').innerText.slice(0,600) : ''")
        busy = ev("(document.getElementById('chk-result') || {}).getAttribute ? document.getElementById('chk-result').getAttribute('aria-busy') : null")
        if txt and busy != "true" and ("기준어" in txt or "점검할" in txt or "오류" in txt):
            return txt
        time.sleep(0.15)
    return ev("document.getElementById('chk-result') ? document.getElementById('chk-result').innerText.slice(0,600) : 'NO RESULT'")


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


def result_top():
    return float(ev("(() => { const r=document.getElementById('chk-result').getBoundingClientRect(); return r.top + window.scrollY - 10; })()"))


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
shot("_archive_home_full.png", 0, 0, 1440, min(int(m["sh"]), 9000))
report["console"]["home"] = console_errors()
report["checks"]["home_v3_hero_present"] = ev("!!document.querySelector('.hero .hero-checker') && !!document.querySelector('.hero .cat-chips [data-cat-choice]')")
report["checks"]["home_v3_hero_cta"] = ev("Array.from(document.querySelectorAll('.hero-cta .btn')).map(b => b.innerText.trim())")
report["checks"]["home_v3_chips"] = ev("Array.from(document.querySelectorAll('[data-cat-choice]')).map(b => b.innerText.trim())")
report["checks"]["home_v3_shot_imgs"] = ev("Array.from(document.querySelectorAll('#screens-v3 img')).map(i => i.getAttribute('src'))")
report["checks"]["home_v3_shot_imgs_loaded"] = ev("""(async () => { const out=[]; for (const i of document.querySelectorAll('#screens-v3 img')) { i.loading='eager'; } await new Promise(r=>setTimeout(r,800)); for (const i of document.querySelectorAll('#screens-v3 img')) out.push({src:i.getAttribute('src'), ok:i.complete && i.naturalWidth>0, w:i.naturalWidth, h:i.naturalHeight}); return out; })()""", True)
# home mini checker flow: one-click chip → type text → 3초 점검하기 → result + boost + actions
ev("document.querySelector('[data-cat-choice=\"products-home-bedding\"]').click()")
ev("(() => { const t=document.getElementById('chk-text'); t.value='순면 100% 차렵이불, 세탁기 세탁 가능한 고밀도 원단이라 먼지 날림이 적습니다.'; t.dispatchEvent(new Event('input')); return true; })()")
ev("document.getElementById('chk-submit').click()")
time.sleep(0.9)
report["checks"]["home_flow_cat"] = ev("document.getElementById('chk-cat').value")
report["checks"]["home_flow_chip_pressed"] = ev("Array.from(document.querySelectorAll('[data-cat-choice]')).map(b => b.getAttribute('aria-pressed'))")
report["checks"]["home_flow_result_head"] = ev("(document.querySelector('#chk-result .result-head')||{}).innerText||''")
report["checks"]["home_flow_boost_score"] = ev("(document.querySelector('#chk-boost .boost-score')||{}).innerText||''")
report["checks"]["home_flow_next_actions"] = ev("document.querySelectorAll('#chk-next .na-btn').length")
report["checks"]["home_flow_genrank_href"] = ev("(() => { const a=document.querySelector('#chk-next a.na-btn'); return a ? a.getAttribute('href') : ''; })()")
report["console"]["home_flow"] = console_errors()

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
report["checks"]["about_v3_shots_loaded"] = ev("""(async () => { for (const i of document.querySelectorAll('#screens img')) { i.loading='eager'; } await new Promise(r=>setTimeout(r,800)); const out=[]; for (const i of document.querySelectorAll('#screens img')) out.push({src:i.getAttribute('src'), ok:i.complete && i.naturalWidth>0}); return out; })()""", True)

# 8) check — fresh sample ?sample=1 → v3 Before → After booster + 다음 행동 card
goto(BASE + "/check/?sample=1", 0.3)
sample_txt = wait_check_result()
report["checks"]["check_sample_text"] = sample_txt
report["checks"]["check_sample_has_6"] = ("20개 중 6개" in sample_txt)
report["checks"]["v3_boost_text"] = ev("(document.getElementById('chk-boost') || {}).innerText || ''")
report["checks"]["v3_boost_score"] = ev("(document.querySelector('#chk-boost .boost-score') || {}).innerText || ''")
report["checks"]["v3_boost_compare_proofs"] = ev("document.querySelectorAll('#chk-boost .compare .proof').length")
report["checks"]["v3_boost_new_marks"] = ev("document.querySelectorAll('#chk-boost .proof.after mark.new').length")
report["checks"]["v3_boost_added_chips"] = ev("Array.from(document.querySelectorAll('#chk-boost .chip-new')).map(a => a.innerText.trim())")
report["checks"]["v3_boost_copy_btn"] = ev("(() => { const b=document.querySelector('#chk-boost .copy-after'); return b ? {label:b.innerText.trim(), len:(b.getAttribute('data-copy')||'').length} : null; })()")
report["checks"]["v3_next_actions"] = ev("Array.from(document.querySelectorAll('#chk-next .na-btn')).map(b => ({tag:b.tagName, title:(b.querySelector('b')||{}).innerText||'', href:b.getAttribute('href')||'', copylen:(b.getAttribute('data-copy')||'').length}))")
report["checks"]["v3_next_checklist_has_newline"] = ev("(() => { const b=document.querySelectorAll('#chk-next button.na-btn')[2]; return b ? (b.getAttribute('data-copy')||'').indexOf('\\n') >= 0 : false; })()")
report["checks"]["v3_next_checklist_text"] = ev("(() => { const b=document.querySelectorAll('#chk-next button.na-btn')[2]; return b ? (b.getAttribute('data-copy')||'') : ''; })()")
report["checks"]["v3_next_missing_copy"] = ev("(() => { const b=document.querySelector('#chk-next button.na-btn'); return b ? (b.getAttribute('data-copy')||'') : ''; })()")
scroll_to_result()
shot("desktop-check-after-v3.png", 0, result_top(), 1440, 900)
shot("check-result-desktop.png", 0, result_top(), 1440, 900)
# 다음 행동 카드 (검수용 archive)
next_y = float(ev("(() => { const r=document.getElementById('chk-next').getBoundingClientRect(); return r.top + window.scrollY - 14; })()"))
shot("_archive_actions_desktop.png", 0, next_y, 1440, 560)
report["checks"]["v3_next_actions_text"] = ev("(document.getElementById('chk-next') || {}).innerText || ''")
# copy button click (clipboard permission granted below if possible)
try:
    send("Browser.grantPermissions", {"origin": BASE, "permissions": ["clipboardReadWrite", "clipboardSanitizedWrite"]})
except Exception as e:
    report["checks"]["clipboard_grant_error"] = str(e)[:120]
ev("document.querySelector('#chk-boost .copy-after').click()")
time.sleep(0.35)
report["checks"]["v3_copy_click_label"] = ev("(document.querySelector('#chk-boost .copy-after .btn-label') || {}).innerText || ''")
ev("document.querySelectorAll('#chk-next button.na-btn')[2].click()")
time.sleep(0.35)
report["checks"]["v3_next_copy_click_sub"] = ev("(() => { const b=document.querySelectorAll('#chk-next button.na-btn')[2]; const s=b.querySelector('.na-sub'); return s ? s.innerText : ''; })()")
report["console"]["check"] = console_errors()
report["checks"]["check_history_text"] = ev("(document.getElementById('chk-history') || {}).innerText || ''")

# 8b) partial text first (1/20) then sample → previous-check diff still works
goto(BASE + "/check/?c=products-home-lighting&autorun=1&text=" + urllib.parse.quote(TXT_PART), 0.3)
report["checks"]["check_partial_text"] = wait_check_result()
goto(BASE + "/check/?sample=1", 0.3)
wait_check_result()
report["checks"]["check_before_after"] = ev("(document.querySelector('#chk-result .diff') || {}).innerText || ''")

# 9) check — empty submit error state
goto(BASE + "/check/", 0.5)
ev("document.getElementById('chk-submit').click()")
time.sleep(0.4)
report["checks"]["check_empty_message"] = ev("(document.getElementById('chk-result') || {}).innerText || ''")[:200]
shot("check-empty-state.png", 0, 0, 1440, 900)
report["console"]["check_empty"] = console_errors()

# 10) check — over-length input (30,001 chars) via JS
ev("""(() => { const ta=document.getElementById('chk-text'); ta.value = '가성비 좋은 조명은? '.repeat(2600) + 'x'; document.getElementById('chk-submit').click(); return true; })()""")
time.sleep(0.6)
report["checks"]["check_overlength_warn"] = ev("(document.querySelector('#chk-result .warn') || {}).innerText || ''")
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
report["checks"]["check_result_when_storage_blocked"] = ev("(document.getElementById('chk-result') || {}).innerText.slice(0,160) || ''")
shot("check-storage-blocked.png", 0, 0, 1440, 900)
report["console"]["check_storage_blocked"] = console_errors()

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

# mobile home: above-the-fold check — is the mini checker + CTA inside the first 390x844 screen?
goto(BASE + "/", 0.8)
report["checks"]["mobile_home_fold"] = ev("""(() => {
  const r = (id) => { const el = document.getElementById(id); if (!el) return null; const b = el.getBoundingClientRect(); return {top: Math.round(b.top), bottom: Math.round(b.bottom)}; };
  const cta = document.querySelector('.hero-cta .btn');
  const cb = cta ? cta.getBoundingClientRect() : null;
  return {innerHeight: window.innerHeight, text: r('chk-text'), submit: r('chk-submit'), sample: r('chk-submit') && (()=>{const a=document.querySelector('.hero-cta .btn-outline'); const b=a.getBoundingClientRect(); return {top:Math.round(b.top), bottom:Math.round(b.bottom)};})(), chips: r('chk-cat'), ctaTop: cb ? Math.round(cb.top) : null, ctaBottom: cb ? Math.round(cb.bottom) : null};
})()""")
shot("mobile-home-v3.png", 0, 0, 390, 844)
shot("mobile-home.png", 0, 0, 390, 844)

goto(BASE + "/c/products-home-lighting/", 0.8)
shot("mobile-lighting-v3.png", 0, 0, 390, 844)
shot("mobile-lighting.png", 0, 0, 390, 844)

goto(BASE + "/insights/", 0.8)
shot("mobile-insights.png", 0, 0, 390, 844)

# mobile check: fresh ?sample=1 → booster
goto(BASE + "/check/?sample=1", 0.3)
mtxt = wait_check_result()
report["checks"]["mobile_check_sample_text"] = mtxt
report["checks"]["mobile_v3_boost_text"] = ev("(document.getElementById('chk-boost') || {}).innerText || ''")
report["checks"]["mobile_v3_boost_rect"] = ev("(() => { const b=document.getElementById('chk-boost').getBoundingClientRect(); return {top:Math.round(b.top), height:Math.round(b.height)}; })()")
scroll_to_result()
boost_y = float(ev("(() => { const r=document.getElementById('chk-boost').getBoundingClientRect(); return r.top + window.scrollY - 12; })()"))
shot("mobile-check-after-v3.png", 0, boost_y, 390, 844)
shot("check-result-mobile.png", 0, result_top(), 390, 844)
next_y_m = float(ev("(() => { const r=document.getElementById('chk-next').getBoundingClientRect(); return r.top + window.scrollY - 12; })()"))
shot("_archive_actions_mobile.png", 0, next_y_m, 390, 844)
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
report["checks"]["console_error_pages"] = {k: v for k, v in report["console"].items() if v}

ws.close()
proc.terminate()
httpd.terminate()

(ROOT / "qc_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({
    "mobile_hscroll_ok": report["checks"]["mobile_hscroll_ok"],
    "mobile_hscroll_bad": report["checks"]["mobile_hscroll_bad"],
    "v3_boost_score": report["checks"]["v3_boost_score"],
    "v3_boost_compare_proofs": report["checks"]["v3_boost_compare_proofs"],
    "v3_boost_new_marks": report["checks"]["v3_boost_new_marks"],
    "v3_boost_added_chips": report["checks"]["v3_boost_added_chips"],
    "v3_boost_copy_btn": report["checks"]["v3_boost_copy_btn"],
    "v3_next_actions": report["checks"]["v3_next_actions"],
    "v3_next_missing_copy": report["checks"]["v3_next_missing_copy"],
    "v3_next_checklist_has_newline": report["checks"]["v3_next_checklist_has_newline"],
    "v3_copy_click_label": report["checks"].get("v3_copy_click_label"),
    "v3_next_copy_click_sub": report["checks"].get("v3_next_copy_click_sub"),
    "home_v3_hero_present": report["checks"]["home_v3_hero_present"],
    "home_v3_hero_cta": report["checks"]["home_v3_hero_cta"],
    "home_v3_chips": report["checks"]["home_v3_chips"],
    "home_v3_shot_imgs_loaded": report["checks"]["home_v3_shot_imgs_loaded"],
    "home_flow": {k: report["checks"].get(k) for k in ["home_flow_cat", "home_flow_chip_pressed", "home_flow_result_head", "home_flow_boost_score", "home_flow_next_actions", "home_flow_genrank_href"]},
    "about_v3_shots_loaded": report["checks"]["about_v3_shots_loaded"],
    "mobile_home_fold": report["checks"]["mobile_home_fold"],
    "check_sample_has_6": report["checks"]["check_sample_has_6"],
    "check_before_after": report["checks"]["check_before_after"],
    "check_empty_message": report["checks"]["check_empty_message"],
    "check_overlength_warn": report["checks"]["check_overlength_warn"],
    "check_data_error_message": report["checks"]["check_data_error_message"],
    "check_storage_note": report["checks"]["check_storage_note"],
    "console_error_pages": report["checks"]["console_error_pages"],
}, ensure_ascii=False, indent=1))
