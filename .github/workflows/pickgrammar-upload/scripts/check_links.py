"""Static-site self check: local links, og images, titles, meta descriptions."""
from __future__ import annotations

import json
import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

RE_HREF = re.compile(r'(?:href|src)="([^"]+)"')
RE_TITLE = re.compile(r"<title>(.*?)</title>", re.S)
RE_DESC = re.compile(r'<meta name="description" content="([^"]*)"')
RE_OGI = re.compile(r'<meta property="og:image" content="([^"]+)"')
RE_CANON = re.compile(r'<link rel="canonical" href="([^"]+)">')


def main() -> int:
    html_files = sorted(DOCS.rglob("*.html"))
    bad = []
    no_title = []
    no_desc = []
    no_og = []
    for f in html_files:
        text = f.read_text(encoding="utf-8")
        if not RE_TITLE.search(text):
            no_title.append(str(f.relative_to(DOCS)))
        if not RE_DESC.search(text) or not RE_DESC.search(text).group(1).strip():
            no_desc.append(str(f.relative_to(DOCS)))
        ogi = RE_OGI.search(text)
        if not ogi:
            no_og.append(str(f.relative_to(DOCS)))
        else:
            p = DOCS / urllib.parse.unquote(ogi.group(1).split("/pickgrammar/")[-1])
            if not p.exists():
                bad.append((str(f.relative_to(DOCS)), "og:image missing " + ogi.group(1)))
        for m in RE_HREF.finditer(text):
            href = m.group(1)
            if href.startswith(("http://", "https://", "mailto:", "#", "data:", "javascript:")):
                continue
            clean = urllib.parse.unquote(href.split("#")[0].split("?")[0])
            if not clean:
                continue
            if len(clean) > 200:
                bad.append((str(f.relative_to(DOCS)), href[:80] + "…"))
                continue
            target = (f.parent / clean).resolve()
            if clean.endswith("/"):
                target = target / "index.html"
            if not target.exists():
                bad.append((str(f.relative_to(DOCS)), href))
    print(f"html files: {len(html_files)}")
    print(f"missing title: {len(no_title)} · missing desc: {len(no_desc)} · missing og:image: {len(no_og)}")
    print(f"broken local links: {len(bad)}")
    for b in bad[:25]:
        print("  ", b)
    # plain-text sanity: forbidden words that would read as a brand-report product
    banned = ["노출률", "노출 비율", "노출 점검", "순위표", "AI 추천 노출", "노랑조명", "ylt67", "점검 리포트", "챗봇"]
    hits = {}
    for f in html_files:
        t = f.read_text(encoding="utf-8")
        for w in banned:
            if w in t:
                hits.setdefault(w, []).append(str(f.relative_to(DOCS)))
    for w, fs in hits.items():
        print(f"banned word '{w}': {len(fs)} files e.g. {fs[:3]}")
    if not hits:
        print("banned words: none")
    return 1 if (bad or no_title or no_desc or no_og or hits) else 0


if __name__ == "__main__":
    sys.exit(main())
