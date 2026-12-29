#!/usr/bin/env python3
"""Build the static 추천문법 site into docs/ from data/snapshot/.

    python3 lib/build_site.py
    SITE_URL=https://example.com/ python3 lib/build_site.py

Output: docs/ (GitHub Pages root). Every page is plain HTML generated here;
the browser never calls the GenRank API.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import shutil
import sys
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SNAP_DIR = ROOT / "data" / "snapshot"
OUT = ROOT / "docs"
STATIC = HERE / "static"

SITE_URL = (os.environ.get("SITE_URL") or "https://jake4176.github.io/pickgrammar/").rstrip("/") + "/"
SITE_NAME = "추천문법"
GENRANK = "https://www.genrank.com/ko-kr"
CONTEST_URL = "https://www.genrank.com/ko-kr/contest"

esc = html.escape


def n(v) -> str:
    return f"{int(v):,}"


def qpath(rel: str) -> str:
    """Quote a site-relative path for use in URLs (keeps slashes)."""
    trailing = rel.endswith("/")
    parts = [urllib.parse.quote(p) for p in rel.strip("/").split("/") if p]
    return "/".join(parts) + ("/" if trailing else "")


def rel(depth: int, relpath: str) -> str:
    return ("../" * depth) + qpath(relpath)


def abs_url(relpath: str) -> str:
    return SITE_URL + qpath(relpath)


def safe_slug(s: str) -> str:
    s = re.sub(r"[^가-힣A-Za-z0-9._\-+]", "-", s.strip())
    s = re.sub(r"-+", "-", s).strip("-")
    return s or "x"


cat_url = lambda key: f"c/{key}/"
word_url = lambda slug: f"w/{slug}/"
q_url = lambda slug: f"q/{slug}/"
e_url = lambda slug: f"e/{safe_slug(slug)}/"


# --------------------------------------------------------------------------
# markdown-free sentence marking
# --------------------------------------------------------------------------
def mark_pattern(text: str, pattern: re.Pattern, tag_open: str = "<mark>", tag_close: str = "</mark>") -> str:
    out, pos = [], 0
    for m in pattern.finditer(text):
        if m.end() == m.start():
            continue
        out.append(esc(text[pos:m.start()]))
        out.append(tag_open + esc(text[m.start():m.end()]) + tag_close)
        pos = m.end()
    out.append(esc(text[pos:]))
    return "".join(out)


# --------------------------------------------------------------------------
# page layout
# --------------------------------------------------------------------------
class Site:
    def __init__(self):
        self.manifest = json.loads((SNAP_DIR / "manifest.json").read_text(encoding="utf-8"))
        self.cats = []
        for cm in self.manifest["categories"]:
            snap = json.loads((SNAP_DIR / "categories" / f"{cm['key']}.json").read_text(encoding="utf-8"))
            self.cats.append(snap)
        self.cat_by_key = {c["category"]["key"]: c for c in self.cats}
        self.week = self.manifest["week_start"]
        self.prev_week = self.manifest["prev_week_start"]
        self.gen_date = (self.manifest.get("generated_at") or "")[:10]
        self.surface_count = self.manifest.get("surface_count", 6)
        self.surfaces = self.manifest.get("surfaces", [])
        self.mv = self.manifest.get("methodology_version") or ""
        self.og_jobs = []   # (relpath, title, subtitle, mark)
        self.pages = []     # (relpath, priority)

    # ---------- shared chrome ----------
    def nav(self, depth: int, active: str) -> str:
        def a(href, label, key):
            cur = ' aria-current="page"' if key == active else ""
            return f'<a href="{href}"{cur}>{label}</a>'
        return (
            '<nav class="nav" aria-label="주요 메뉴">'
            + a(rel(depth, ""), "사전", "home")
            + a(rel(depth, "check/"), "문구 점검", "check")
            + a(rel(depth, "about/"), "소개", "about")
            + "</nav>"
        )

    def header(self, depth: int, active: str) -> str:
        return (
            '<header class="masthead"><div class="wrap">'
            f'<a class="brand" href="{rel(depth, "")}">{SITE_NAME}</a>'
            '<p class="tagline">AI 답변에 자주 나온 추천 기준어 사전</p>'
            + self.nav(depth, active)
            + "</div></header>"
        )

    def footer(self, depth: int) -> str:
        return (
            '<footer><div class="wrap">'
            '<p class="src-line">출처: GenRank.com — AI 답변 원문과 인용 데이터</p>'
            f'<p>측정 주 {esc(self.week)}(일요일 시작 주) · 지난주 {esc(self.prev_week)} · 데이터 갱신 {esc(self.gen_date)} · '
            f'방법론 v{esc(str(self.mv))} · AI {self.surface_count}곳 답변 합산 말뭉치</p>'
            '<p>이 서비스는 브랜드 순위·점수를 다루지 않습니다. AI 답변에 자주 나온 표현과 그 말이 쓰인 문장만 보여 줍니다.</p>'
            '<nav aria-label="바닥글 메뉴">'
            f'<a href="{rel(depth, "")}">기준어 사전</a>'
            f'<a href="{rel(depth, "check/")}">문구 점검</a>'
            f'<a href="{rel(depth, "about/")}">소개와 데이터 출처</a>'
            f'<a href="{GENRANK}/c/products-home-lighting" target="_blank" rel="noopener">GenRank.com</a>'
            '<a href="' + CONTEST_URL + '" target="_blank" rel="noopener">GenRank 개발 트랙 공모전</a>'
            "</nav></div></footer>"
        )

    def layout(self, *, title: str, desc: str, path: str, og: str, depth: int, active: str, body: str,
               jsonld: list | None = None, scripts: str = "") -> str:
        canonical = abs_url(path)
        og_abs = abs_url(og)
        ld = ""
        for obj in jsonld or []:
            ld += '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False) + "</script>\n"
        return (
            "<!doctype html>\n<html lang=\"ko\">\n<head>\n<meta charset=\"utf-8\">\n"
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{esc(title)}</title>\n"
            f'<meta name="description" content="{esc(desc)}">\n'
            f'<link rel="canonical" href="{esc(canonical)}">\n'
            '<meta property="og:type" content="website">\n'
            f'<meta property="og:site_name" content="{SITE_NAME}">\n'
            f'<meta property="og:title" content="{esc(title)}">\n'
            f'<meta property="og:description" content="{esc(desc)}">\n'
            f'<meta property="og:url" content="{esc(canonical)}">\n'
            f'<meta property="og:image" content="{esc(og_abs)}">\n'
            '<meta property="og:image:width" content="1200">\n<meta property="og:image:height" content="630">\n'
            '<meta name="twitter:card" content="summary_large_image">\n'
            f'<link rel="icon" href="{rel(depth, "favicon.svg")}" type="image/svg+xml">\n'
            '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
            '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&family=Noto+Serif+KR:wght@400;600;700&display=swap">\n'
            f'<link rel="stylesheet" href="{rel(depth, "assets/style.css")}">\n'
            + ld
            + "</head>\n<body>\n"
            + self.header(depth, active)
            + "<main>\n" + body + "\n</main>\n"
            + self.footer(depth)
            + scripts
            + "\n</body>\n</html>\n"
        )

    def write(self, path: str, text: str, priority: str = "0.5") -> None:
        p = OUT / path / "index.html" if path.endswith("/") else OUT / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        self.pages.append((path, priority))

    # ---------- shared snippets ----------
    def scripts(self, depth: int) -> str:
        return (
            f'\n<script src="{rel(depth, "assets/check-data.js")}"></script>'
            f'\n<script src="{rel(depth, "assets/app.js")}"></script>'
        )

    def check_form(self, depth: int, default_cat: str | None = None) -> str:
        opts = []
        for c in self.cats:
            k = c["category"]["key"]
            sel = " selected" if default_cat == k else ""
            opts.append(f'<option value="{esc(k)}"{sel}>{esc(c["category"]["label"])} — 기준어 {len(c["terms"])}개</option>')
        root = "../" * depth
        return (
            f'<form id="chk-form" class="checker" data-base="{root}" novalidate>'
            '<label class="hidden" for="chk-text">상품 문구</label>'
            '<textarea id="chk-text" name="text" rows="5" placeholder="예: 침실 무드등 추천 — 3000K 전구색으로 은은하게, 플리커프리 설계로 눈이 편안합니다."></textarea>'
            '<div class="checker-row">'
            f'<select id="chk-cat" name="cat" aria-label="카테고리">{"".join(opts)}</select>'
            '<button class="btn" type="submit">기준어 점검</button>'
            "</div></form>"
            '<div id="chk-result" class="result" hidden></div>'
            '<p class="note">붙여넣은 문구는 서버로 보내지 않습니다. 브라우저 안에서만 비교하고, 점검 기록은 이 브라우저(localStorage)에만 남습니다.</p>'
        )

    # ======================================================================
    # HOME
    # ======================================================================
    def build_home(self):
        m = self.manifest
        tot = m["totals"]
        # this-week riser lines across categories
        changes = []
        for c in self.cats:
            w = c["weekly"]
            label = c["category"]["label"]
            key = c["category"]["key"]
            for r in w["risers"][:1]:
                changes.append(
                    f'<li><span class="cat">{esc(label)}</span>'
                    f'<a href="{rel(0, word_url(r["slug"]))}"><span class="term">{esc(r["term"])}</span></a> '
                    f'지난주 {r["prev"]}개 답변 → 이번 주 {r["answers"]}개 답변 <span class="up">+{r["delta"]}</span></li>'
                )
            for r in w["fallers"][:1]:
                changes.append(
                    f'<li><span class="cat">{esc(label)}</span>'
                    f'<a href="{rel(0, word_url(r["slug"]))}"><span class="term">{esc(r["term"])}</span></a> '
                    f'지난주 {r["prev"]}개 답변 → 이번 주 {r["answers"]}개 답변 <span class="down">−{abs(r["delta"])}</span></li>'
                )
        if not changes:
            changes = ['<li>지난주와 비교할 데이터가 아직 없습니다.</li>']

        cats_html = []
        for c in self.cats:
            key = c["category"]["key"]
            label = c["category"]["label"]
            top = c["terms"][:4]
            words = "".join(
                f'<a href="{rel(0, word_url(t["slug"]))}">{esc(t["term"])}</a><span class="sep">·</span>' for t in top
            )
            cats_html.append(
                "<li>"
                f'<p class="cat-head"><h3><a href="{rel(0, cat_url(key))}">{esc(label)}</a></h3>'
                f'<span class="meta">질문 {c["question_count"]}개 · AI 답변 {c["answer_count"]}개 · 기준어 {len(c["terms"])}개</span></p>'
                f'<p class="words">{words}<a href="{rel(0, cat_url(key))}">사전 전체 →</a></p>'
                "</li>"
            )

        # data facts strip
        facts = []
        cits = []
        for c in self.cats:
            dom = c["citations"]["domains"]
            if dom:
                cits.append(f'{esc(c["category"]["label"])} {esc(dom[0]["domain"])}({dom[0]["answers"]}개 답변)')
        if cits:
            facts.append("AI 답변이 가장 많이 인용한 출처 — " + " · ".join(cits) + ".")
        for c in self.cats:
            if c["category"]["key"] == "products-home-lighting":
                bs = c["brand_stats"]
                pct = round(100 * bs["single_question_brands"] / max(1, bs["named_brands"]))
                facts.append(
                    f'조명 AI 답변에서 이름이 나온 브랜드 {bs["named_brands"]}개 중 {bs["single_question_brands"]}개({pct}%)는 한 질문에서만 나왔습니다. '
                    "질문마다 AI가 부르는 이름이 거의 겹치지 않습니다."
                )
        if self.cats:
            c0 = self.cats[0]
            t0 = c0["terms"][0]
            facts.append(
                f'{esc(c0["category"]["label"])}에서 가장 많이 쓰인 기준어는 ‘{esc(t0["term"])}’ — AI 답변 {c0["answer_count"]}개 중 {t0["answers"]}개에서 나왔습니다.'
            )

        body = f"""
<div class="wrap">
<div class="page-head">
<p class="kicker">기준어 사전 · 문구 점검</p>
<h1>AI는 상품을 이렇게 추천한다.</h1>
<p class="lede">AI {self.surface_count}곳이 실제 답변에서 반복해 쓰는 ‘추천 이유 표현’을 카테고리별 사전으로 모았습니다. 내 상품 문구를 붙여넣으면 그 말을 담았는지 3초 만에 확인합니다.</p>
<p class="dateline">{esc(self.week)} 주 측정 · 출처: GenRank.com · 카테고리 {len(self.cats)}개 · 질문 {tot["question_count"]}개 · AI 답변 {tot["answer_count"]}개(원문 {n(tot["answer_chars"])}자) · <a href="{rel(0, "about/")}">데이터와 방법</a></p>
<p id="week-note" class="dateline hidden"></p>
</div>

<section id="check">
<h2>내 상품 문구 점검</h2>
<p class="sechint">상세페이지 첫 문장, 상품명, 블로그 원고, 쇼츠 대본을 그대로 붙여넣으세요. 고른 카테고리의 기준어를 담았는지 표시하고, 빠진 말은 AI가 실제로 쓴 문장과 바로 쓸 수 있는 문장 틀로 이어 드립니다.</p>
{self.check_form(0)}
<p class="sec-foot"><a class="more-link" href="{rel(0, "check/")}">점검 전용 페이지와 내 점검 기록 보기 →</a></p>
</section>

<section>
<h2>이번 주 기준어 사전</h2>
<p class="sechint">{esc(self.week)} 주 AI 답변 {tot["answer_count"]}개 원문에서 다시 센 결과입니다. 카테고리를 고르면 기준어 전체와 그 말이 쓰인 AI 문장을 볼 수 있습니다.</p>
<ul class="catlist">{"".join(cats_html)}</ul>
</section>

<section>
<h2>이번 주에 늘고 준 말</h2>
<p class="sechint">지난주({esc(self.prev_week)}) 같은 질문의 답변과 비교 · 이번 주에 새로 측정한 질문은 비교에서 제외</p>
<ul class="changes">{"".join(changes)}</ul>
</section>

<section>
<h2>이번 주 데이터에서</h2>
<p class="sechint">GenRank가 저장한 AI 답변 원문과 인용 기록에서만 확인할 수 있는 사실입니다.</p>
<ul class="plain">{"".join(f"<li>{f}</li>" for f in facts)}</ul>
</section>

<section>
<h2>어떻게 만들어졌나</h2>
<p class="sechint">사전에 오르는 말은 카테고리별로 정한 추천 기준어(성능·소재·쓰임새)이고, 일반어(가성비·추천·제품·디자인·가격)는 뺐습니다. 각 말이 AI 답변 몇 개에서 몇 번 나왔는지를 매주 다시 셉니다.</p>
<p class="sec-foot"><a class="more-link" href="{rel(0, "about/")}">방법·쓰는 API·데이터 출처 읽기 →</a></p>
</section>
</div>
"""
        self.og_jobs.append(("og/home.png", "AI는 상품을 이렇게 추천한다.", f"기준어 사전 + 상품 문구 점검 · {self.week} 주 · 출처: GenRank.com", "추천문법"))
        page = self.layout(
            title=f"추천문법 — AI 답변에 자주 나온 추천 기준어 사전과 상품 문구 점검",
            desc=f"AI {self.surface_count}곳이 실제 답변에서 반복해 쓴 추천 기준어를 카테고리별 사전으로 모았습니다. 상품 문구를 붙여넣으면 그 말을 담았는지 3초 만에 점검합니다. {self.week} 주 측정, 출처: GenRank.com",
            path="", og="og/home.png", depth=0, active="home", body=body,
            jsonld=[{
                "@context": "https://schema.org", "@type": "WebSite", "name": SITE_NAME,
                "url": SITE_URL, "description": "AI 답변에 자주 나온 추천 기준어 사전과 상품 문구 점검",
                "inLanguage": "ko",
            }],
            scripts='\n<script src="assets/check-data.js"></script>\n<script src="assets/app.js"></script>',
        )
        self.write("index.html", page, "1.0")

    # ======================================================================
    # CATEGORY
    # ======================================================================
    def build_category(self, c: dict):
        key = c["category"]["key"]
        label = c["category"]["label"]
        depth = 2
        crumbs = [f'<a href="{rel(depth, "")}">사전</a>']
        for anc in c["category"].get("ancestors", []):
            crumbs.append(esc(anc["name"]))
        crumbs.append(esc(label))
        crumb_html = '<div class="crumb">' + ' <span>›</span> '.join(crumbs) + "</div>"

        entries = []
        for t in c["terms"]:
            pat = _term_pattern(t["forms"])
            delta_html = ""
            if t["delta"] is not None:
                if t["delta"] > 0:
                    delta_html = f' · 지난주 {t["prev_answers"]}개 <span class="up">+{t["delta"]}</span>'
                elif t["delta"] < 0:
                    delta_html = f' · 지난주 {t["prev_answers"]}개 <span class="down">−{abs(t["delta"])}</span>'
                else:
                    delta_html = f' · 지난주 {t["prev_answers"]}개 (같음)'
            quote_html = ""
            if t["quotes"]:
                q0 = t["quotes"][0]
                quote_html = (
                    f'<blockquote>{mark_pattern(q0["text"], pat)}'
                    f'<cite>— ‘{esc(q0["qtext"])}’ AI 답변 · {esc(self.week)} 주</cite></blockquote>'
                )
            entries.append(
                '<li class="entry">'
                f'<p class="entry-head"><a class="word" href="{rel(depth, word_url(t["slug"]))}">{esc(t["term"])}</a><span class="pos">기준어</span></p>'
                f'<p class="def">{esc(t["def"])}</p>'
                f'<p class="use"><b>{c["answer_count"]}개 답변 중 {t["answers"]}개</b>에서 사용 · 모두 {t["mentions"]}회{delta_html}</p>'
                + quote_html
                + f'<a class="more" href="{rel(depth, word_url(t["slug"]))}">이 말이 쓰인 문장 {len(t["quotes"])}개 보기 →</a>'
                "</li>"
            )

        w = c["weekly"]
        change_items = []
        for r in w["risers"]:
            change_items.append(
                f'<li><a href="{rel(depth, word_url(r["slug"]))}"><span class="term">{esc(r["term"])}</span></a> '
                f'지난주 {r["prev"]}개 답변 → 이번 주 {r["answers"]}개 답변 <span class="up">+{r["delta"]}</span></li>'
            )
        for r in w["fallers"]:
            change_items.append(
                f'<li><a href="{rel(depth, word_url(r["slug"]))}"><span class="term">{esc(r["term"])}</span></a> '
                f'지난주 {r["prev"]}개 답변 → 이번 주 {r["answers"]}개 답변 <span class="down">−{abs(r["delta"])}</span></li>'
            )
        if not change_items:
            change_items.append("<li>지난주와 비교할 답변이 없습니다.</li>")

        cit = c["citations"]
        types_line = '<span class="sep">·</span>'.join(
            f'{esc(x["label"])} {x["answers"]}개 답변' for x in cit["types"][:6]
        )
        dom_items = "".join(
            f'<li>{esc(d["domain"])}<span class="num"> — {d["answers"]}개 답변 · {d["questions"]}개 질문 · {esc(d["label"] or "")}</span></li>'
            for d in cit["domains"][:10]
        )

        q_items = []
        for q in c["questions"]:
            if not q.get("measured"):
                continue
            q_items.append(
                f'<li><a class="q" href="{rel(depth, q_url(q["slug"]))}">{esc(q["text"])}</a>'
                f'<span class="num">답변 {q["answer_count"]}개 · 원문 {n(q["chars"])}자</span>'
                f'<span class="sub">이 질문의 기준어 {len(q["terms"])}개</span></li>'
            )

        brands = sorted(c["entities"], key=lambda e: e["name"])
        brand_links = "".join(
            f'<a href="{rel(depth, e_url(e["slug"]))}">{esc(e["name"])}</a><span class="sep">·</span>' for e in brands
        )
        bs = c["brand_stats"]
        brand_note = (
            f'이번 주 이 카테고리 답변에서 이름이 나온 브랜드 {bs["named_brands"]}개 중 {bs["single_question_brands"]}개는 '
            f'한 질문에서만 나왔습니다. 아래 {len(brands)}개는 AI 문장이 확인된 브랜드만 가나다순으로 모은 것입니다.'
        )

        body = f"""
<div class="wrap">
{crumb_html}
<div class="page-head">
<p class="kicker">기준어 사전</p>
<h1>{esc(label)}</h1>
<p class="lede">{esc(label)} 질문 {c["question_count"]}개에 AI {self.surface_count}곳이 실제로 답한 원문 {c["answer_count"]}개({n(c["answer_chars"])}자)에서, 반복해 쓴 추천 이유 표현을 모았습니다.</p>
<p class="dateline">{esc(self.week)} 주 · 질문 {c["question_count"]}개 · AI 답변 {c["answer_count"]}개 · 기준어 {len(c["terms"])}개 · 출처: GenRank.com · <a href="{esc(c["meta"]["genrank_url"])}" target="_blank" rel="noopener">GenRank.com 원본 카테고리 페이지 →</a></p>
</div>

<section>
<h2>AI 답변에서 자주 나온 기준어</h2>
<p class="sechint">{c["answer_count"]}개 답변 중 몇 개에서 그 말이 나왔는지 셉니다. 브랜드 순위가 아니라 단어 사전이며, 많은 순으로 놓았습니다.</p>
<ul class="dict">{"".join(entries)}</ul>
</section>

<section>
<h2>이번 주에 달라진 말</h2>
<p class="sechint">지난주({esc(self.prev_week)}) 같은 질문의 답변 {c["prev_answer_count"]}개와 비교했습니다.</p>
<ul class="changes">{"".join(change_items)}</ul>
</section>

<section>
<h2>AI가 인용한 출처</h2>
<p class="sechint">{esc(cit.get("week_start") or self.week)} 주 · 이 카테고리 AI 답변 {cit["answers"]}개 중 {cit["cited_answers"]}개가 최소 한 곳의 출처를 인용했습니다.</p>
<p class="cit-types"><span class="lbl">출처 유형</span> {types_line}</p>
<ul class="plain">{dom_items}</ul>
</section>

<section>
<h2>이 카테고리의 질문</h2>
<p class="sechint">질문마다 주소가 따로 있습니다. 질문을 열면 그 질문에서 AI가 쓴 기준어와 답변 문장을 볼 수 있습니다.</p>
<ul class="plain">{"".join(q_items)}</ul>
</section>

<section>
<h2>AI 답변에 이름이 나온 브랜드</h2>
<p class="sechint">가나다순. 순위·점수·언급 비율 같은 지표는 없습니다. 이 이름이 나온 AI 답변 문장만 모은 페이지입니다.</p>
<p class="words-inline">{brand_links}</p>
<p class="rule-note">{brand_note}</p>
</section>
<div class="sec-foot"><a class="more-link" href="{rel(depth, "check/")}?c={esc(key)}">‘{esc(label)}’ 기준어로 내 상품 문구 점검하기 →</a></div>
</div>
"""
        self.og_jobs.append((
            f"og/c-{key}.png",
            f"{label} — AI가 자주 쓰는 추천 기준어 {len(c['terms'])}개",
            f"{self.week} 주 · AI 답변 {c['answer_count']}개에서 · 출처: GenRank.com",
            "기준어 사전",
        ))
        page = self.layout(
            title=f"{label} AI 추천 기준어 사전 — AI 답변에 자주 나온 말 {len(c['terms'])}개 | {SITE_NAME}",
            desc=f"{label} 질문 {c['question_count']}개에 대한 AI 답변 {c['answer_count']}개에서 반복해 쓰인 기준어 "
                 f"{', '.join(t['term'] for t in c['terms'][:5])} 등 {len(c['terms'])}개를 정리했습니다. "
                 f"{self.week} 주 측정, 출처: GenRank.com.",
            path=cat_url(key), og=f"og/c-{key}.png", depth=depth, active="home", body=body,
            jsonld=[{
                "@context": "https://schema.org", "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": i + 1, "name": nm,
                     "item": abs_url("" if i == 0 else cat_url(key))}
                    for i, nm in enumerate(["사전"] + [a["name"] for a in c["category"].get("ancestors", [])] + [label])
                ],
            }],
            scripts=self.scripts(depth),
        )
        self.write(cat_url(key), page, "0.9")

    # ======================================================================
    # WORD pages (merged across categories if a word appears in more than one)
    # ======================================================================
    def build_words(self):
        index: dict[str, list] = {}
        for c in self.cats:
            for t in c["terms"]:
                index.setdefault(t["slug"], []).append((c, t))
        for slug, blocks in index.items():
            depth = 2
            term_name = blocks[0][1]["term"]
            defn = blocks[0][1]["def"]
            crumb_parts = [f'<a href="{rel(depth, "")}">사전</a>']
            for c, _ in blocks:
                crumb_parts.append(f'<a href="{rel(depth, cat_url(c["category"]["key"]))}">{esc(c["category"]["label"])}</a>')
            crumb_parts.append(esc(term_name))
            crumb_html = '<div class="crumb">' + ' <span>›</span> '.join(crumb_parts) + "</div>"

            block_html = []
            for c, t in blocks:
                pat = _term_pattern(t["forms"])
                key = c["category"]["key"]
                label = c["category"]["label"]
                delta_html = ""
                if t["delta"] is not None:
                    if t["delta"] > 0:
                        delta_html = f' · 지난주({esc(self.prev_week)}) {t["prev_answers"]}개 답변 <span class="up">+{t["delta"]}</span>'
                    elif t["delta"] < 0:
                        delta_html = f' · 지난주({esc(self.prev_week)}) {t["prev_answers"]}개 답변 <span class="down">−{abs(t["delta"])}</span>'
                    else:
                        delta_html = f' · 지난주({esc(self.prev_week)}) {t["prev_answers"]}개 답변 (같음)'
                quotes = []
                for qd in t["quotes"]:
                    quotes.append(
                        f'<li><p>{mark_pattern(qd["text"], pat)}</p>'
                        f'<p class="src">— <a href="{rel(depth, q_url(qd["question"]))}">‘{esc(qd["qtext"])}’</a> AI 답변 · {esc(self.week)} 주</p></li>'
                    )
                qs_with = [q for q in c["questions"] if any(x["slug"] == slug for x in q["terms"])]
                q_items = []
                for q in qs_with:
                    hit = next(x for x in q["terms"] if x["slug"] == slug)
                    q_items.append(
                        f'<li><a class="q" href="{rel(depth, q_url(q["slug"]))}">{esc(q["text"])}</a>'
                        f'<span class="num">답변 {q["answer_count"]}개 중 {hit["answers"]}개 · {hit["mentions"]}회</span></li>'
                    )
                forms_line = ""
                others = [f for f in t["forms"] if f.lower() != t["term"].lower()]
                if others:
                    forms_line = f'<p class="dateline">같이 찾는 표기: {esc(" · ".join(others[:6]))}</p>'
                check_href = rel(depth, "check/") + "?" + urllib.parse.urlencode({"c": key, "text": t["template"], "autorun": "1"})
                block_html.append(f"""
<section>
<div class="page-head" style="border-bottom:0;padding-bottom:8px">
<p class="kicker">{esc(label)} 기준어</p>
<h2 style="font-size:1.6rem">{esc(t["term"])}</h2>
<p class="lede">{esc(t["def"])}</p>
<p class="dateline">{esc(self.week)} 주 · {esc(label)} AI 답변 {c["answer_count"]}개 중 <b>{t["answers"]}개</b>에서 사용({t["mentions"]}회){delta_html} · 출처: GenRank.com</p>
{forms_line}
</div>
<h2 class="after-head">AI 답변이 이 말을 쓴 문장</h2>
<p class="sechint">답변 원문에서 이 말이 들어간 문장만 발췌했습니다. 질문 이름을 누르면 그 질문의 기준어를 볼 수 있습니다.</p>
<ul class="quotes">{"".join(quotes) if quotes else '<li><p>이번 주에는 이 말이 들어간 문장을 찾지 못했습니다.</p></li>'}</ul>

<h2 style="margin-top:30px">내 상품 문구에 쓰는 문장 틀</h2>
<p class="sechint">AI 답변에서 이 말이 쓰인 방식을 참고해 만든 문장 틀입니다.</p>
<div class="tplbox">
<p>{esc(t["template"])}</p>
<button type="button" class="copy-btn" data-copy="{esc(t["template"])}">문장 틀 복사</button>
<p class="tpl-warn">제품에 실제로 해당할 때만 쓰세요. 제품명·수치는 내 상품에 맞게 고치고, <a href="{check_href}">점검 상자에서 이 문장으로 점검해 보세요 →</a></p>
</div>

<h2 style="margin-top:30px">이 말이 나온 {esc(label)} 질문</h2>
<ul class="plain">{"".join(q_items)}</ul>
<p class="rule-note">출처: <a href="{esc(c["meta"]["genrank_url"])}" target="_blank" rel="noopener">GenRank.com {esc(label)}</a> · {esc(self.week)} 주 측정</p>
</section>
""")

            body = f"""
<div class="wrap">
{crumb_html}
{''.join(block_html)}
</div>
"""
            og_name = f"og/w-{slug}.png"
            self.og_jobs.append((
                og_name, term_name,
                f"{', '.join(c['category']['label'] for c, _ in blocks)} AI 답변에서 쓴 말 · {self.week} 주 · 출처: GenRank.com",
                "기준어",
            ))
            c0 = blocks[0][0]
            t0 = blocks[0][1]
            page = self.layout(
                title=f"{term_name} — {c0['category']['label']} AI 추천 기준어 뜻과 문장 예시 | {SITE_NAME}",
                desc=f"{term_name}: {defn}. {c0['category']['label']} AI 답변 {c0['answer_count']}개 중 {t0['answers']}개에서 쓰인 말. 실제 AI 문장과 복사용 문장 틀. {self.week} 주, 출처: GenRank.com",
                path=word_url(slug), og=og_name, depth=depth, active="home", body=body,
                jsonld=[{
                    "@context": "https://schema.org", "@type": "DefinedTerm",
                    "name": term_name, "description": defn,
                    "inDefinedTermSet": {"@type": "DefinedTermSet", "name": "추천문법 AI 추천 기준어 사전", "url": SITE_URL},
                    "url": abs_url(word_url(slug)),
                }],
                scripts=self.scripts(depth),
            )
            self.write(word_url(slug), page, "0.7")

    # ======================================================================
    # QUESTION pages
    # ======================================================================
    def build_questions(self):
        for c in self.cats:
            key = c["category"]["key"]
            label = c["category"]["label"]
            qs = [q for q in c["questions"] if q.get("measured")]
            for i, q in enumerate(qs):
                depth = 2
                pats = {t["term"]: _term_pattern(t["forms"]) for t in c["terms"]}
                term_items = "".join(
                    f'<li><a class="q" href="{rel(depth, word_url(x["slug"]))}"><span class="term">{esc(x["term"])}</span></a>'
                    f'<span class="num">답변 {q["answer_count"]}개 중 {x["answers"]}개에서 사용 · {x["mentions"]}회</span></li>'
                    for x in q["terms"]
                )
                hl = []
                for h in q["highlights"]:
                    pat = pats.get(h["term"])
                    txt = mark_pattern(h["text"], pat) if pat else esc(h["text"])
                    hl.append(
                        f'<li><p>{txt}</p>'
                        f'<p class="src">— <a href="{rel(depth, word_url(h["slug"]))}">{esc(h["term"])}</a> 기준어 · 이 질문 AI 답변 · {esc(self.week)} 주</p></li>'
                    )
                others = [x for j, x in enumerate(qs) if j != i][:6]
                other_items = "".join(
                    f'<li><a class="q" href="{rel(depth, q_url(x["slug"]))}">{esc(x["text"])}</a>'
                    f'<span class="num">기준어 {len(x["terms"])}개</span></li>'
                    for x in others
                )
                ent_links = ""
                if q.get("entities"):
                    ent_links = (
                        '<section><h2>이 질문 답변에 이름이 나온 브랜드</h2>'
                        '<p class="sechint">가나다순. 순위·점수는 없습니다.</p><p class="words-inline">'
                        + "".join(
                            f'<a href="{rel(depth, e_url(e["slug"]))}">{esc(e["name"])}</a><span class="sep">·</span>'
                            for e in sorted(q["entities"], key=lambda x: x["name"])
                        )
                        + "</p></section>"
                    )
                prev_link = next_link = ""
                if i > 0:
                    p = qs[i - 1]
                    prev_link = f'<a href="{rel(depth, q_url(p["slug"]))}"><span class="dir">← 이전 질문</span>{esc(p["text"])}</a>'
                if i < len(qs) - 1:
                    nx = qs[i + 1]
                    next_link = f'<a href="{rel(depth, q_url(nx["slug"]))}"><span class="dir">다음 질문 →</span>{esc(nx["text"])}</a>'
                body = f"""
<div class="wrap">
<div class="crumb"><a href="{rel(depth, "")}">사전</a> <span>›</span> <a href="{rel(depth, cat_url(key))}">{esc(label)}</a> <span>›</span> 질문</div>
<div class="page-head">
<p class="kicker">질문 · {esc(label)}</p>
<h1 class="q-title">‘{esc(q["text"])}’</h1>
<p class="lede">AI {self.surface_count}곳이 이 질문에 실제로 답한 원문 {q["answer_count"]}개(원문 {n(q["chars"])}자)에서 뽑은 기준어와 문장입니다.</p>
<p class="dateline">{esc(self.week)} 주 · 답변 {q["answer_count"]}개 · 기준어 {len(q["terms"])}개 · 출처: GenRank.com · <a href="{GENRANK}/q/{esc(q["slug"])}" target="_blank" rel="noopener">GenRank.com 원본 질문 페이지 →</a></p>
</div>
<section>
<h2>AI가 이 질문에 쓴 기준어</h2>
<p class="sechint">이 질문의 답변 {q["answer_count"]}개 중 몇 개에서 그 말이 나왔는지 셉니다.</p>
<ul class="plain">{term_items if term_items else "<li>이번 주 답변에서 기준어를 찾지 못했습니다.</li>"}</ul>
</section>
<section>
<h2>답변에서 뽑은 문장</h2>
<p class="sechint">답변 원문에서 기준어가 들어간 문장만 골라 옮겼습니다.</p>
<ul class="quotes">{"".join(hl) if hl else "<li><p>이번 주에는 뽑을 문장이 없습니다.</p></li>"}</ul>
</section>
{ent_links}
<section>
<h2>같은 카테고리 다른 질문</h2>
<ul class="plain">{other_items}</ul>
</section>
<div class="pagenav">{prev_link}{next_link}</div>
</div>
"""
                self.og_jobs.append((
                    f"og/q-{q['slug']}.png", f"‘{q['text']}’",
                    f"AI 답변 {q['answer_count']}개에서 뽑은 기준어 {len(q['terms'])}개 · {self.week} 주 · 출처: GenRank.com",
                    "질문",
                ))
                page = self.layout(
                    title=f"{q['text']} — AI 답변에 쓴 기준어와 문장 | {SITE_NAME}",
                    desc=f"‘{q['text']}’에 대한 AI 답변 {q['answer_count']}개에서 나온 기준어 "
                         f"{', '.join(x['term'] for x in q['terms'][:5])}와 실제 문장. {self.week} 주, 출처: GenRank.com",
                    path=q_url(q["slug"]), og=f"og/q-{q['slug']}.png", depth=depth, active="home", body=body,
                    jsonld=[{
                        "@context": "https://schema.org", "@type": "QAPage",
                        "mainEntity": {
                            "@type": "Question", "name": q["text"],
                            "answerCount": q["answer_count"],
                            "isBasedOn": f"{GENRANK}/q/{q['slug']}",
                        },
                    }],
                    scripts=self.scripts(depth),
                )
                self.write(q_url(q["slug"]), page, "0.6")

    # ======================================================================
    # ENTITY (brand / product) pages
    # ======================================================================
    def build_entities(self):
        index: dict[str, list] = {}
        for c in self.cats:
            for e in c["entities"]:
                index.setdefault(e["slug"], []).append((c, e))
        for slug, blocks in index.items():
            depth = 2
            name = blocks[0][1]["name"]
            cat0 = blocks[0][0]
            crumb = (
                f'<div class="crumb"><a href="{rel(depth, "")}">사전</a> <span>›</span> '
                f'<a href="{rel(depth, cat_url(cat0["category"]["key"]))}">{esc(cat0["category"]["label"])}</a> <span>›</span> 브랜드</div>'
            )
            sect = []
            for c, e in blocks:
                pat = _entity_pattern(e["name"])
                quotes = "".join(
                    f'<li><p>{mark_pattern(qd["text"], pat)}</p>'
                    f'<p class="src">— <a href="{rel(depth, q_url(qd["question"]))}">‘{esc(qd["qtext"])}’</a> AI 답변 · {esc(self.week)} 주</p></li>'
                    for qd in e["quotes"]
                )
                others = sorted([x for x in c["entities"] if x["slug"] != slug], key=lambda x: x["name"])
                other_links = "".join(
                    f'<a href="{rel(depth, e_url(x["slug"]))}">{esc(x["name"])}</a><span class="sep">·</span>' for x in others
                )
                sect.append(f"""
<section>
<h2>AI 답변에서 이 이름이 나온 문장 <span class="signal">{esc(c["category"]["label"])}</span></h2>
<p class="sechint">이번 주 {esc(c["category"]["label"])} AI 답변 {c["answer_count"]}개 중 이 이름을 부른 답변의 문장만 옮겼습니다.</p>
<ul class="quotes">{quotes}</ul>
<p class="rule-note">이 페이지는 브랜드 순위·점수·언급 비율 같은 지표를 보여 주지 않습니다. AI 답변이 이 이름을 부를 때 쓴 문장만 모았습니다.<br>
출처: <a href="{esc(e["genrank_url"])}" target="_blank" rel="noopener">GenRank.com 브랜드 페이지</a> · <a href="{esc(c["meta"]["genrank_url"])}" target="_blank" rel="noopener">GenRank.com {esc(c["category"]["label"])}</a> · {esc(self.week)} 주 측정</p>
<p class="sechint" style="margin-top:20px">같은 카테고리의 다른 브랜드 (가나다순)</p>
<p class="words-inline">{other_links}</p>
</section>
""")
            body = f"""
<div class="wrap">
{crumb}
<div class="page-head">
<p class="kicker">AI 답변에 이름이 나온 브랜드</p>
<h1>{esc(name)}</h1>
<p class="lede">AI가 이 이름을 부를 때 실제 답변에서 쓴 문장을 모았습니다.</p>
<p class="dateline">{esc(self.week)} 주 · {esc(cat0["category"]["label"])} · 이름이 나온 문장 {sum(len(e["quotes"]) for _, e in blocks)}개 · 출처: GenRank.com · <a href="{esc(blocks[0][1]["genrank_url"])}" target="_blank" rel="noopener">GenRank.com 브랜드 페이지 →</a></p>
</div>
{''.join(sect)}
</div>
"""
            og_name = f"og/e-{safe_slug(slug)}.png"
            self.og_jobs.append((og_name, name, f"AI 답변에서 이 이름이 나온 문장 · {self.week} 주 · 출처: GenRank.com", "브랜드 문장"))
            page = self.layout(
                title=f"{name} — AI 답변에서 이 이름이 나온 문장 | {SITE_NAME}",
                desc=f"{cat0['category']['label']} AI 답변에서 {name}(이)라는 이름이 나온 실제 문장 {sum(len(e['quotes']) for _, e in blocks)}개. 순위·점수 없음. {self.week} 주, 출처: GenRank.com",
                path=e_url(slug), og=og_name, depth=depth, active="home", body=body,
                scripts=self.scripts(depth),
            )
            self.write(e_url(slug), page, "0.5")

    # ======================================================================
    # CHECK page
    # ======================================================================
    def build_check(self):
        depth = 1
        week_terms = []
        for c in self.cats:
            w = c["weekly"]
            if w["risers"]:
                r = w["risers"][0]
                week_terms.append(
                    f'<li><span class="cat">{esc(c["category"]["label"])}</span>'
                    f'<a href="{rel(depth, word_url(r["slug"]))}"><span class="term">{esc(r["term"])}</span></a> '
                    f'지난주 {r["prev"]}개 → 이번 주 {r["answers"]}개 답변 <span class="up">+{r["delta"]}</span></li>'
                )
        body = f"""
<div class="wrap">
<div class="crumb"><a href="{rel(depth, "")}">사전</a> <span>›</span> 문구 점검</div>
<div class="page-head">
<p class="kicker">문구 점검</p>
<h1>상품 문구 점검</h1>
<p class="lede">상세페이지 첫 문장, 상품명, 블로그 원고, 쇼츠 대본을 그대로 붙여넣으세요. 고른 카테고리의 기준어를 담았는지 표시하고, 빠진 말은 AI가 실제로 쓴 문장과 복사용 문장 틀로 이어 드립니다.</p>
<p class="dateline">{esc(self.week)} 주 기준어 사전 · 출처: GenRank.com</p>
</div>
<section>
{self.check_form(1)}
</section>
<section>
<h2>내 점검 기록</h2>
<p class="sechint">이 브라우저에만 저장됩니다(localStorage). 다른 기기나 서버로 보내지 않습니다.</p>
<div id="chk-history" data-limit="12"></div>
</section>
<section>
<h2>이번 주 새로 늘어난 말</h2>
<p class="sechint">지난주({esc(self.prev_week)})와 비교해 답변 수가 가장 많이 늘어난 기준어입니다.</p>
<ul class="changes">{"".join(week_terms) if week_terms else "<li>지난주 비교 데이터가 없습니다.</li>"}</ul>
</section>
<div class="sec-foot"><a class="more-link" href="{rel(depth, "")}">카테고리별 기준어 사전 보기 →</a></div>
</div>
"""
        self.og_jobs.append(("og/check.png", "상품 문구 점검", f"AI 답변에 자주 나온 기준어를 담았는지 3초 점검 · {self.week} 주 · 출처: GenRank.com", "문구 점검"))
        page = self.layout(
            title=f"상품 문구 점검 — AI 추천 기준어를 담았는지 3초 확인 | {SITE_NAME}",
            desc="상품 문구를 붙여넣으면 카테고리별 AI 추천 기준어를 담았는지 표시하고, 빠진 말은 실제 AI 문장과 문장 틀로 제안합니다. 브라우저 안에서만 처리, 출처: GenRank.com.",
            path="check/", og="og/check.png", depth=depth, active="check", body=body,
            scripts=self.scripts(depth),
        )
        self.write("check/", page, "0.8")

    # ======================================================================
    # ABOUT page
    # ======================================================================
    def build_about(self):
        depth = 1
        surf_line = " · ".join(f'{esc(s["name"])}({esc(s.get("provider") or "")})' for s in self.surfaces)
        tot = self.manifest["totals"]
        cats_rows = "".join(
            f'<li><a href="{rel(depth, cat_url(c["category"]["key"]))}">{esc(c["category"]["label"])}</a> — 질문 {c["question_count"]}개, 답변 {c["answer_count"]}개, 기준어 {len(c["terms"])}개</li>'
            for c in self.cats
        )
        body = f"""
<div class="wrap">
<div class="crumb"><a href="{rel(depth, "")}">사전</a> <span>›</span> 소개</div>
<div class="page-head">
<p class="kicker">소개</p>
<h1>추천문법은 이렇게 만듭니다</h1>
<p class="lede">AI가 상품을 추천할 때 실제로 반복해 쓰는 말은 정해져 있습니다. 그 말을 모아 사전으로 만들고, 셀러가 쓴 상품 문구에 그 말이 들어 있는지 점검해 주는 무료 도구입니다.</p>
</div>
<div class="about">
<section>
<h2>무엇을 보여 주나</h2>
<p>‘AI는 조명을 이렇게 추천한다’는 질문에서 출발했습니다. 순위 사이트는 누가 1위인지만 알려 주지만, AI 답변에는 <b>색온도·플리커·눈부심·밝기 조절</b>처럼 추천의 이유가 된 말이 반복해서 나옵니다. 추천문법은 그 말을 카테고리별 기준어로 정리하고, 그 말이 나온 답변 수와 실제 문장을 보여 줍니다.</p>
<p>이번 주 범위: {len(self.cats)}개 카테고리 · 질문 {tot["question_count"]}개 · AI 답변 {tot["answer_count"]}개(원문 {n(tot["answer_chars"])}자) · 기준어 {tot["term_count"]}개.</p>
<ul>{cats_rows}</ul>
</section>
<section>
<h2>데이터는 어디서 오나</h2>
<p>모든 데이터는 <a href="{GENRANK}" target="_blank" rel="noopener">GenRank.com</a> 공개 API v2에서 가져옵니다. 측정 주는 GenRank의 주(일요일 00:00 KST 시작)를 따르며, 화면마다 측정 주와 ‘출처: GenRank.com’, 원본 페이지 링크를 적었습니다.</p>
<p>측정 AI {self.surface_count}곳: {surf_line}. 이 서비스는 이 {self.surface_count}곳의 답변을 하나로 합친 말뭉치만 다루고, AI 서비스별 비교는 하지 않습니다.</p>
<p>쓰는 API 경로:</p>
<ul>
<li><code>GET /questions/results</code> — 활성 질문의 AI 답변 원문·이름·인용 (기준어와 문장의 유일한 출처)</li>
<li><code>GET /questions/{{slug}}/results?week=</code> — 지난주 답변(주간 변화 비교)</li>
<li><code>GET /categories/{{key}}/questions</code> — 카테고리별 활성 질문 목록</li>
<li><code>GET /categories/{{key}}/citations</code> — 그 주 AI 답변이 인용한 출처 유형과 도메인</li>
<li><code>GET /categories</code>, <code>GET /runs</code>, <code>GET /models</code> — 카테고리 이름·분류, 최신 완료 주, 측정 AI 패널</li>
</ul>
</section>
<section>
<h2>기준어는 어떻게 세나</h2>
<p>카테고리마다 추천 기준어와 표기 변형을 정해 둡니다. 예를 들어 ‘밝기 조절’은 <code>밝기 조절</code>, <code>밝기조절</code>, <code>조광</code>, <code>디밍</code>을 함께 찾습니다. 각 말이 <b>몇 개 답변에서</b> 나왔는지(답변 수)와 <b>모두 몇 번</b> 나왔는지(횟수)를 원문에서 셉니다. 가성비·추천·제품·디자인·가격 같은 일반어는 기준어에서 뺐습니다.</p>
<p>주간 변화는 지난주와 이번 주 모두 측정된 질문의 답변만 같은 조건으로 비교합니다. 이번 주에 새로 측정된 질문은 비교에서 빠집니다. 모든 답변은 사람이 아니라 위 API가 저장한 원문 그대로입니다.</p>
</section>
<section>
<h2>하지 않는 것</h2>
<ul>
<li>브랜드 순위·점수·등락 같은 지표를 보여 주지 않습니다. 브랜드 페이지에는 그 이름이 나온 AI 문장만 있습니다.</li>
<li>AI 서비스별 추천 일치·불일치·편견 비교를 하지 않습니다. {self.surface_count}곳 답변을 합산한 말뭉치만 씁니다.</li>
<li>‘AI가 추천하는 OO’처럼 품질을 단정하지 않습니다. ‘AI 답변에 자주 나온 표현’이라고만 씁니다.</li>
<li>API를 브라우저에서 부르지 않습니다. 데이터는 주 1회 빌드에서만 갱신하고, API 키는 저장소 비밀값에만 있습니다.</li>
</ul>
</section>
<section>
<h2>문구 점검은 내 브라우저 안에서</h2>
<p>붙여넣은 상품 문구는 어떤 서버로도 보내지 않습니다. 브라우저에 내려받은 기준어 사전과 글자 그대로 비교합니다. 점검 기록은 내 브라우저의 localStorage에만 남고, 점검 페이지에서 지울 수 있습니다.</p>
</section>
<section>
<h2>갱신</h2>
<p>매주 월요일 아침에 새 주 답변으로 사전을 다시 세고 이 사이트를 갱신합니다. 측정 주 {esc(self.week)}, 지난주 {esc(self.prev_week)}, 데이터 갱신 {esc(self.gen_date)}, 방법론 v{esc(str(self.mv))}. API 오류나 빈 답변이 있으면 마지막으로 성공한 스냅샷을 그대로 유지합니다.</p>
</section>
<section>
<h2>출처와 라이선스</h2>
<p>데이터 출처: <a href="{GENRANK}" target="_blank" rel="noopener">GenRank.com</a>. 이 사이트는 GenRank.com 개발 트랙 공모전(<a href="{CONTEST_URL}" target="_blank" rel="noopener">안내 페이지</a>) 출품작이며, GenRank와 별도로 운영되는 무료 도구입니다. 화면의 모든 데이터 옆에 측정 주와 원본 페이지 링크를 붙였습니다.</p>
<p>이 서비스를 쓰면 알 수 있는 것: AI 답변에 자주 나온 말의 실제 빈도, 그 말이 쓰인 실제 문장, 카테고리별 출처 도메인, 주간 변화. 모두 GenRank가 저장한 답변 원문·인용 기록이 있어야만 나오는 사실입니다.</p>
</section>
</div>
</div>
"""
        self.og_jobs.append(("og/about.png", "추천문법은 이렇게 만듭니다", f"데이터와 방법 · 출처: GenRank.com · {self.week} 주", "소개"))
        page = self.layout(
            title=f"소개와 데이터 출처 — {SITE_NAME}",
            desc=f"추천문법이 쓰는 GenRank.com API 경로, 기준어를 세는 방법, 하지 않는 것, 개인정보 처리. {self.week} 주 데이터.",
            path="about/", og="og/about.png", depth=depth, active="about", body=body,
        )
        self.write("about/", page, "0.5")

    # ======================================================================
    # assets, 404, sitemap, robots
    # ======================================================================
    def build_assets(self):
        assets = OUT / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        for f in ["style.css", "app.js"]:
            shutil.copyfile(STATIC / f, assets / f)
        # check-data.js — everything the client-side checker needs
        cats = []
        for c in self.cats:
            terms = []
            for t in c["terms"]:
                q0 = t["quotes"][0] if t["quotes"] else None
                terms.append({
                    "term": t["term"], "slug": t["slug"], "def": t["def"],
                    "forms": t["forms"], "template": t["template"],
                    "answers": t["answers"],
                    "quote": {"text": q0["text"], "qtext": q0["qtext"], "qslug": q0["question"]} if q0 else None,
                })
            cats.append({
                "key": c["category"]["key"], "name": c["category"]["label"],
                "answer_count": c["answer_count"], "prev_answer_count": c["prev_answer_count"],
                "terms": terms,
            })
        data = {
            "week": self.week, "prevWeek": self.prev_week,
            "generatedAt": self.manifest.get("generated_at"),
            "cats": cats,
        }
        (assets / "check-data.js").write_text(
            "window.PICKGRAMMAR = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n",
            encoding="utf-8",
        )
        (OUT / ".nojekyll").write_text("", encoding="utf-8")
        (OUT / "favicon.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
            '<rect width="64" height="64" fill="#FAF6EC"/>'
            '<rect x="5" y="5" width="54" height="54" fill="none" stroke="#17140F" stroke-width="4"/>'
            '<path d="M17 45 L31 18 L47 45" fill="none" stroke="#D2451C" stroke-width="6" stroke-linejoin="miter"/>'
            '<path d="M24 36 H40" stroke="#17140F" stroke-width="4"/>'
            "</svg>\n",
            encoding="utf-8",
        )
        (OUT / "robots.txt").write_text(
            "User-agent: *\nAllow: /\n\nSitemap: " + SITE_URL + "sitemap.xml\n", encoding="utf-8"
        )

    def build_404(self):
        body = f"""
<div class="wrap">
<div class="page-head">
<p class="kicker">404</p>
<h1>페이지를 찾을 수 없습니다</h1>
<p class="lede">주소가 바뀌었거나 없는 기준어입니다. 아래에서 다시 찾아보세요.</p>
<p class="dateline"><a href="{rel(0, "")}">기준어 사전으로 가기 →</a> · <a href="{rel(0, "check/")}">문구 점검</a></p>
</div>
</div>
"""
        page = self.layout(
            title=f"페이지를 찾을 수 없습니다 — {SITE_NAME}",
            desc="없는 페이지입니다. 기준어 사전과 문구 점검으로 돌아가세요.",
            path="404.html", og="og/home.png", depth=0, active="", body=body,
        )
        self.write("404.html", page, "0.1")

    def build_sitemap(self):
        rows = []
        for path, pri in self.pages:
            if path.endswith("index.html"):
                continue
            loc = abs_url(path)
            rows.append(
                f"<url><loc>{esc(loc)}</loc><lastmod>{esc(self.gen_date)}</lastmod><priority>{pri}</priority></url>"
            )
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(rows) + "\n</urlset>\n"
        )
        (OUT / "sitemap.xml").write_text(xml, encoding="utf-8")

    def run(self):
        # keep already-generated OG images in case this run cannot render fonts (CI without Noto CJK)
        og_backup = ROOT / ".og_backup"
        if (OUT / "og").exists():
            shutil.rmtree(og_backup, ignore_errors=True)
            shutil.copytree(OUT / "og", og_backup)
        if OUT.exists():
            shutil.rmtree(OUT)
        OUT.mkdir(parents=True)
        self.build_home()
        for c in self.cats:
            self.build_category(c)
        self.build_words()
        self.build_questions()
        self.build_entities()
        self.build_check()
        self.build_about()
        self.build_assets()
        self.build_404()
        self.build_sitemap()
        # OG images (skipped silently if no Korean font is available — existing files stay)
        try:
            import og
            made = 0
            for name, title, sub, kicker in self.og_jobs:
                if og.render(OUT / name, title, sub, kicker):
                    made += 1
            print(f"og images: {made}/{len(self.og_jobs)} written")
        except Exception as e:  # pragma: no cover
            print("og generation skipped:", e, file=sys.stderr)
        # fill any OG image that could not be rendered from the previous build
        if og_backup.exists():
            missing = 0
            for name, *_ in self.og_jobs:
                tgt = OUT / name
                src = og_backup / Path(name).name
                if not tgt.exists() and src.exists():
                    tgt.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, tgt)
                    missing += 1
            shutil.rmtree(og_backup, ignore_errors=True)
            if missing:
                print(f"og restored from previous build: {missing}")
        print(f"pages: {len(self.pages)} · week {self.week} · SITE_URL {SITE_URL}")


# --------------------------------------------------------------------------
# patterns
# --------------------------------------------------------------------------
def _term_pattern(forms):
    parts = []
    for f in sorted(forms, key=len, reverse=True):
        f = f.strip()
        body = r"\s*".join(re.escape(p) for p in f.split())
        if re.fullmatch(r"[A-Za-z0-9+\-.]+", f):
            body = r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])"
        parts.append(body)
    return re.compile("|".join(parts), re.IGNORECASE)


def _entity_pattern(name):
    nm = re.sub(r"\s*\(.*?\)\s*", "", name).strip()
    body = r"\s*".join(re.escape(p) for p in nm.split())
    if re.fullmatch(r"[A-Za-z0-9+\-.]+", nm):
        body = r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])"
    return re.compile(body, re.IGNORECASE)


if __name__ == "__main__":
    Site().run()
