"""GenRank API v2 client — build-time only.

Key is read from the GENRANK_API_KEY environment variable (GitHub Actions Secret
in CI, vault-backed shell env locally). The key is never written to any file.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import requests

BASE = "https://www.genrank.com/api/v2"
MIN_INTERVAL_S = 2.1  # 30 requests / minute limit -> stay under it
_last_call = 0.0

QUOTA_LOG = Path(__file__).resolve().parent.parent / "data" / "quota_log.jsonl"


def _api_key() -> str:
    key = os.environ.get("GENRANK_API_KEY", "").strip()
    if not key:
        raise SystemExit("GENRANK_API_KEY environment variable is not set")
    return key


def _throttle() -> None:
    global _last_call
    wait = MIN_INTERVAL_S - (time.time() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.time()


def get(path: str, params: dict | None = None, *, retries: int = 4) -> dict:
    """GET a GenRank API route, pacing requests and backing off on 429."""
    params = dict(params or {})
    params.setdefault("language", "ko")
    url = BASE + path
    headers = {"Authorization": f"Bearer {_api_key()}", "Accept": "application/json"}
    for attempt in range(retries):
        _throttle()
        r = requests.get(url, params=params, headers=headers, timeout=90)
        hdrs = {k.lower(): v for k, v in r.headers.items()}
        q = {
            "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "path": path,
            "params": {k: (v if k != "slugs" else f"{len(str(v).split(','))} slugs") for k, v in params.items()},
            "status": r.status_code,
            "minute_remaining": hdrs.get("x-ratelimit-remaining"),
            "day_remaining": hdrs.get("x-quota-remaining"),
            "month_remaining": hdrs.get("x-quota-month-remaining"),
        }
        QUOTA_LOG.parent.mkdir(parents=True, exist_ok=True)
        with QUOTA_LOG.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(q, ensure_ascii=False) + "\n")
        if r.status_code == 200:
            return r.json()
        if r.status_code == 429:
            try:
                body = r.json()
            except Exception:
                body = {}
            wait = int(body.get("retry_after_seconds") or hdrs.get("retry-after") or 60)
            print(f"[429] {path} retry in {wait}s (attempt {attempt + 1})", file=sys.stderr)
            if body.get("code") == "QUOTA_EXCEEDED" and wait > 600:
                raise SystemExit(f"quota exhausted for {path}: {body.get('message', '')[:200]}")
            time.sleep(min(wait + 1, 120))
            continue
        if r.status_code in (500, 502, 503, 504):
            print(f"[{r.status_code}] {path} retry (attempt {attempt + 1})", file=sys.stderr)
            time.sleep(10 * (attempt + 1))
            continue
        # other 4xx: surface the API error message, never the request headers
        try:
            body = r.json()
        except Exception:
            body = {"error": r.text[:300]}
        raise RuntimeError(f"GenRank API {r.status_code} on {path}: {body}")
    raise RuntimeError(f"GenRank API failed after {retries} attempts: {path}")


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
