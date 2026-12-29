#!/bin/bash
# Local verification: serve docs/ and capture headless-chrome screenshots.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-/workspace/downloads/genrank-contest/build/shots}"
mkdir -p "$OUT"
PORT=8765
python3 -m http.server $PORT --bind 127.0.0.1 --directory "$ROOT/docs" >"$OUT/http.log" 2>&1 &
PID=$!
sleep 1
export LD_LIBRARY_PATH=/workspace/.cache/chrome_syslibs/usr/lib/x86_64-linux-gnu:/workspace/.cache/lo/syslibs/usr/lib/x86_64-linux-gnu
CHROME=/workspace/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell
shoot() { # name url width height
  "$CHROME" --no-sandbox --disable-gpu --hide-scrollbars --window-size="$3,$4" --virtual-time-budget=6000 \
    --screenshot="$OUT/$1.png" "http://127.0.0.1:$PORT$2" 2>/dev/null | tail -1
}
shoot home-desktop "/" 1280 3400
shoot cat-lighting "/c/products-home-lighting/" 1280 2600
shoot word-saektemperature "/w/%EC%83%89%EC%98%A8%EB%8F%84/" 1280 2100
shoot q-moodlight "/q/home-lighting-best-mood-light/" 1280 2000
shoot e-lumena "/e/%EB%A3%A8%EB%A9%94%EB%82%98-%EB%AC%B4%EB%93%9C%EB%93%B1-space-s/" 1280 1500
shoot check-run "/check/?c=products-home-lighting&autorun=1&text=$(python3 -c 'import urllib.parse;print(urllib.parse.quote("침실 무드등 추천 — 3000K 전구색으로 은은하게, 플리커프리 설계로 눈이 편한 무드등입니다. 리모컨으로 밝기를 바꿀 수 있어요."))')" 1280 3000
shoot home-mobile "/" 390 2400
shoot cat-mobile "/c/products-home-lighting/" 390 2400
shoot word-mobile "/w/%EC%83%89%EC%98%A8%EB%8F%84/" 390 2200
shoot check-mobile "/check/?c=products-home-lighting&autorun=1&text=$(python3 -c 'import urllib.parse;print(urllib.parse.quote("침실 무드등 추천 — 3000K 전구색으로 은은하게, 플리커프리 설계로 눈이 편한 무드등입니다."))')" 390 2400
kill $PID 2>/dev/null
ls -la "$OUT"/*.png | awk '{print $5, $9}'
