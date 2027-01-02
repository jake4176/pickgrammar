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
REPO_URL = "https://github.com/jake4176/pickgrammar"
ACTIONS_URL = f"{REPO_URL}/actions"
WEEKLY_WORKFLOW_URL = f"{REPO_URL}/actions/workflows/weekly.yml"
WEEKLY_RUN_URL = f"{REPO_URL}/actions/runs/53109278887"
WEEKLY_RUN_LABEL = "2027-01-01 16:50 KST · weekly-update run #53109278887 (workflow_dispatch)"
WEEKLY_BADGE_URL = f"{REPO_URL}/actions/workflows/weekly.yml/badge.svg"
SCHEDULE_TEXT = "매주 월요일 03:00 KST (UTC 일요일 18:00, cron `0 18 * * 0`)"
CHECK_SAMPLE_URL = "check/?sample=1"


def sample_check_url(depth: int) -> str:
    return rel(depth, "check/") + "?sample=1"


def genrank_q_url(slug: str) -> str:
    return f"{GENRANK}/q/{urllib.parse.quote(str(slug))}"


def genrank_e_url(slug: str) -> str:
    return f"{GENRANK}/e/{urllib.parse.quote(str(slug))}"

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
        ip = SNAP_DIR / "insights.json"
        self.insights = json.loads(ip.read_text(encoding="utf-8")) if ip.exists() else None
        self.entity_url = {}
        for c in self.cats:
            for e in c.get("entities", []):
                if e.get("genrank_url"):
                    self.entity_url[e["slug"]] = e["genrank_url"]

    # ---------- shared chrome ----------
    def nav(self, depth: int, active: str) -> str:
        def a(href, label, key):
            cur = ' aria-current="page"' if key == active else ""
            return f'<a href="{href}"{cur}>{label}</a>'
        return (
            '<nav class="nav" aria-label="주요 메뉴">'
            + a(rel(depth, ""), "사전", "home")
            + a(rel(depth, "insights/"), "인사이트", "insights")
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
        genrank_links = " · ".join(
            f'<a href="{esc(c["meta"]["genrank_url"])}" target="_blank" rel="noopener">GenRank {esc(c["category"]["label"])}</a>'
            for c in self.cats
        )
        return (
            '<footer><div class="wrap">'
            '<p class="src-line">출처: GenRank.com — AI 답변 원문과 인용 데이터</p>'
            f'<p>측정 주 {esc(self.week)}(일요일 시작 주) · 지난주 {esc(self.prev_week)} · 데이터 갱신 {esc(self.gen_date)} · '
            f'방법론 v{esc(str(self.mv))} · AI {self.surface_count}곳 답변 합산 말뭉치</p>'
            f'<p class="auto-line">자동 갱신: {esc(SCHEDULE_TEXT)} · '
            f'<a href="{WEEKLY_WORKFLOW_URL}" target="_blank" rel="noopener">weekly.yml</a> · '
            f'<a href="{WEEKLY_RUN_URL}" target="_blank" rel="noopener">최근 성공 실행</a> · '
            f'<a href="{ACTIONS_URL}" target="_blank" rel="noopener">Actions 기록</a></p>'
            f'<p class="gr-links">GenRank.com 원문: {genrank_links}</p>'
            '<p>이 서비스는 브랜드 순위·점수를 다루지 않습니다. AI 답변에 자주 나온 표현과 그 말이 쓰인 문장만 보여 줍니다.</p>'
            '<nav aria-label="바닥글 메뉴">'
            f'<a href="{rel(depth, "")}">기준어 사전</a>'
            f'<a href="{rel(depth, "insights/")}">의외의 발견</a>'
            f'<a href="{rel(depth, "check/")}">문구 점검</a>'
            f'<a href="{rel(depth, "about/")}">소개와 데이터 출처</a>'
            f'<a href="{CONTEST_URL}" target="_blank" rel="noopener">GenRank 개발 트랙 공모전</a>'
            f'<a href="{REPO_URL}" target="_blank" rel="noopener">GitHub 저장소</a>'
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
            f'\n<script src="{rel(depth, "assets/check-data.js")}" onerror="window.__pgDataError=true"></script>'
            f'\n<script src="{rel(depth, "assets/app.js")}"></script>'
        )

    def check_form(self, depth: int, default_cat: str | None = None, hero: bool = False) -> str:
        opts = []
        chips = []
        for c in self.cats:
            k = c["category"]["key"]
            label = c["category"]["label"]
            sel = " selected" if default_cat == k else ""
            opts.append(f'<option value="{esc(k)}"{sel}>{esc(label)} — 기준어 {len(c["terms"])}개</option>')
            pressed = "true" if default_cat == k else "false"
            chips.append(
                f'<button type="button" class="chip" data-cat-choice="{esc(k)}" aria-pressed="{pressed}">{esc(label)}</button>'
            )
        root = "../" * depth
        sample_href = sample_check_url(depth)
        placeholder = "예: 침실 무드등 추천 — 3000K 전구색으로 은은하게, 플리커프리 설계로 눈이 편안합니다."
        if hero:
            # v3 첫 화면(above the fold): 미니 입력창 + 원클릭 카테고리 칩 + [3초 점검하기] / [샘플 결과 바로 보기]
            form_head = (
                '<label class="hidden" for="chk-text">상품 문구</label>'
                '<textarea id="chk-text" name="text" rows="3" maxlength="30000" aria-describedby="chk-count" '
                f'placeholder="{esc(placeholder)}"></textarea>'
                '<p class="charcount" id="chk-count" aria-live="polite">0 / 30,000자</p>'
                '<div class="cat-chips" role="group" aria-label="카테고리 원클릭 선택">' + "".join(chips) + "</div>"
                f'<select id="chk-cat" name="cat" aria-label="카테고리" class="hidden">{"".join(opts)}</select>'
                '<div class="checker-row hero-cta">'
                '<button class="btn" id="chk-submit" type="submit" data-idle="3초 점검하기">3초 점검하기</button>'
                f'<a class="btn btn-outline" href="{sample_href}">샘플 결과 바로 보기 →</a>'
                "</div>"
            )
            note = (
                '<p class="note">붙여넣은 문구는 서버로 보내지 않습니다. 브라우저 안에서만 기준어와 비교하고, '
                '빠진 기준어를 넣은 <b>개선 문구(After)</b>도 브라우저 안 규칙으로 바로 만듭니다(외부 API 호출 0). '
                '점검 기록은 이 브라우저(localStorage)에만 남습니다. 빈 입력·30,000자 초과·오류·저장소 차단은 화면에 안내가 나옵니다.</p>'
            )
        else:
            form_head = (
                '<label class="hidden" for="chk-text">상품 문구</label>'
                '<textarea id="chk-text" name="text" rows="5" maxlength="30000" aria-describedby="chk-count" '
                f'placeholder="{esc(placeholder)}"></textarea>'
                '<p class="charcount" id="chk-count" aria-live="polite">0 / 30,000자</p>'
                '<div class="checker-row">'
                f'<select id="chk-cat" name="cat" aria-label="카테고리">{"".join(opts)}</select>'
                '<button class="btn" id="chk-submit" type="submit" data-idle="기준어 점검">기준어 점검</button>'
                f'<a class="sample-link" href="{sample_href}">데모 결과 바로 보기 →</a>'
                "</div>"
            )
            note = (
                '<p class="note">붙여넣은 문구는 서버로 보내지 않습니다. 브라우저 안에서만 비교하고, 점검 기록은 이 브라우저(localStorage)에만 남습니다. '
                '점검은 내려받은 기준어 데이터로 글자 비교만 하므로 네트워크 요청을 기다리지 않습니다. '
                '빠진 기준어를 넣은 개선 문구(After) 초안도 브라우저 안 규칙으로 바로 만듭니다(외부 API 호출 0). '
                '빈 입력·30,000자 초과·오류·저장소 차단은 화면에 안내가 나옵니다.</p>'
            )
        return (
            f'<form id="chk-form" class="checker{" hero-checker" if hero else ""}" data-base="{root}" data-max="30000" novalidate>'
            + form_head
            + "</form>"
            '<div id="chk-error" class="error" role="alert" hidden></div>'
            '<div id="chk-result" class="result" aria-live="polite" hidden></div>'
            '<noscript><p class="error">이 점검기는 자바스크립트로 브라우저 안에서만 동작합니다. 브라우저 설정에서 자바스크립트를 허용한 뒤 새로고침해 주세요. 기준어 사전은 자바스크립트 없이도 볼 수 있습니다.</p></noscript>'
            + note
            + '<p class="note" id="storage-note" hidden></p>'
        )

    def findings_html(self, depth: int, full: bool = False) -> str:
        if not self.insights or not self.insights.get("findings"):
            return '<p class="empty">이번 주 인사이트 데이터가 아직 없습니다.</p>'
        items = []
        for f in self.insights["findings"]:
            facts = "".join(f"<li>{esc(x)}</li>" for x in f.get("facts", []))
            links = []
            for i, ln in enumerate(f.get("links", [])):
                if not full and i >= 2:
                    break
                links.append(
                    f'<a href="{esc(ln["url"])}" target="_blank" rel="noopener">{esc(ln["label"])} →</a>'
                )
            link_html = " <span class=\"sep\">·</span> ".join(links)
            word_link = ""
            if f.get("word"):
                word_link = (
                    f'<a href="{rel(depth, word_url(f["word"]["slug"]))}">‘{esc(f["word"]["term"])}’ 기준어 문서 →</a>'
                    ' <span class="sep">·</span> '
                )
            more = (
                f'<p class="finding-links">{word_link}'
                f'<a href="{rel(depth, "insights/")}#{esc(f["id"])}">인사이트 자세히 보기 →</a> '
                f'<span class="sep">·</span> {link_html}</p>'
            )
            items.append(
                f'<li class="finding" id="{esc(f["id"])}">'
                f'<p class="finding-kicker">{esc(f["kicker"])}</p>'
                f'<p class="finding-big">{esc(f["big"])} <span>{esc(f["big_label"])}</span></p>'
                f'<h3>{esc(f["headline"])}</h3>'
                f'<p class="finding-body">{esc(f["body"])}</p>'
                f'<ul class="plain finding-facts">{facts}</ul>'
                f'<p class="calc">검산: {esc(f["calc"])}</p>'
                + more
                + "</li>"
            )
        return '<ol class="findings">' + "".join(items) + "</ol>"

    def automation_block(self, depth: int) -> str:
        return (
            '<div class="automation">'
            '<p class="auto-badge"><span class="stamp">AUTO</span> GitHub Actions · <code>.github/workflows/weekly.yml</code></p>'
            f'<p>자동 갱신 일정: <b>{esc(SCHEDULE_TEXT)}</b>. 정기 실행 때마다 GenRank API v2에서 새 주의 답변을 받아 '
            f'기준어 사전과 이 사이트(정적 HTML)를 자동으로 다시 만듭니다.</p>'
            f'<p>최근 성공 실행: <b>{esc(WEEKLY_RUN_LABEL)}</b> '
            f'<a href="{WEEKLY_RUN_URL}" target="_blank" rel="noopener">실행 로그 보기 →</a> · '
            f'<a href="{ACTIONS_URL}" target="_blank" rel="noopener">Actions 전체 기록 →</a> · '
            f'<a href="{WEEKLY_WORKFLOW_URL}" target="_blank" rel="noopener">workflow 파일 →</a></p>'
            f'<p>새 주가 되면 홈의 <a href="{rel(depth, "")}#weekly-diff">이번 주 변화(Weekly Diff)</a>와 '
            f'<a href="{rel(depth, "check/")}">문구 점검</a>의 이전 점검 비교(Before → After)가 달라집니다.</p>'
            "</div>"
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
                f'<p class="words">{words}<a href="{rel(0, cat_url(key))}">사전 전체 →</a>'
                f' <span class="sep">·</span> <a href="{esc(c["meta"]["genrank_url"])}" target="_blank" rel="noopener">GenRank.com 원문 카테고리 →</a></p>'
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
<section class="hero" id="top">
<p class="kicker">기준어 사전 · 문구 점검 · {esc(self.week)} 주 측정</p>
<h1>AI는 상품을 이렇게 추천한다.</h1>
<p class="hero-sub">문구를 붙여넣고 카테고리를 고른 뒤 <b>3초</b>면 끝. <b>Before → After 개선 문구</b>와 <b>AI 6곳별 공략 궁합</b>까지 브라우저 안에서 즉시 계산합니다.</p>
<p id="week-note" class="week-note hidden" data-text="지난 방문 이후 새 주({self.week} 주)의 사전이 갱신됐습니다. 아래 ‘이번 주 변화(Weekly Diff)’부터 확인하세요."></p>
{self.check_form(0, hero=True)}
<p class="hero-meta">출처: GenRank.com · 카테고리 {len(self.cats)}개 · 질문 {tot["question_count"]}개 · AI 답변 {tot["answer_count"]}개(원문 {n(tot["answer_chars"])}자) · 기준어 {tot["term_count"]}개 · <a href="#about-tool">이 도구는 무엇인가 ↓</a> · <a href="{rel(0, "about/")}">데이터와 방법</a></p>
</section>

<section id="moments">
<h2>이럴 때 엽니다</h2>
<ul class="moments">
<li><b>스마트스토어·쿠팡 신상품 제목·상세페이지 올리기 직전 10초</b> — 첫 문장이나 상품명을 붙여넣고 카테고리를 고른 뒤 ‘3초 점검하기’를 누릅니다. 결과에서 빠진 기준어를 넣은 <b>개선 문구(After) 초안</b>까지 바로 받습니다.</li>
<li><b>광고 집행 전 썸네일 문구 최종 점검</b> — 빠진 기준어와 AI가 실제로 쓴 문장, 바로 쓸 문장 틀을 확인합니다.</li>
<li><b>매주 월요일 03:00 KST 사전 갱신</b> — 이번 주 변화(Weekly Diff)와 지난 점검 대비 Before → After 점수 변화를 봅니다.</li>
</ul>
</section>

<section id="insights">
<h2>의외의 발견 — AI 6곳을 비교해야 보이는 것</h2>
<p class="sechint">GenRank.com API v2로 받은 AI 답변 원문 {tot["answer_count"]}개를 6곳별로 나눠 다시 센 값입니다. 모든 숫자는 실제 응답에서 계산했고 검산 줄을 달았습니다. 브랜드 순위·점수는 다루지 않습니다.</p>
{self.findings_html(0)}
<p class="sec-foot"><a class="more-link" href="{rel(0, "insights/")}">의외의 발견 4가지와 AI 6곳 답변 스타일 표 전체 보기 →</a></p>
</section>

<section>
<h2>이번 주 기준어 사전</h2>
<p class="sechint">{esc(self.week)} 주 AI 답변 {tot["answer_count"]}개 원문에서 다시 센 결과입니다. 카테고리를 고르면 기준어 전체와 그 말이 쓰인 AI 문장을 볼 수 있습니다. 카테고리마다 GenRank.com 원문 카테고리 페이지로 이어지는 링크를 붙였습니다.</p>
<ul class="catlist">{"".join(cats_html)}</ul>
</section>

<section id="screens-v3">
<h2>화면 미리보기 — v3 모바일 390×844</h2>
<p class="sechint">v3 사이트를 헤드리스 Chrome으로 <b>390×844 모바일 뷰포트</b>(2배 해상도 780×1688px)와 <b>1440×900 데스크톱 뷰포트</b>(2배 해상도 2880×1800px)에서 캡처한 화면입니다. 문구 점검 결과는 <a href="{sample_check_url(0)}">?sample=1</a>로 바로 열 수 있습니다.</p>
<div class="shots-v3">
<figure><img src="screenshots/mobile-home-v3.png" alt="390×844 모바일 홈 v3 — 첫 화면 미니 문구 입력창과 3초 점검하기 버튼" width="780" height="1688"><figcaption>모바일 홈 v3 (390×844) — 첫 화면 즉시 행동형 미니 점검 상자</figcaption></figure>
<figure><img src="screenshots/mobile-check-after-v3.png" alt="390×844 모바일 문구 점검 v3 — Before → After 개선 문구 초안" width="780" height="1688"><figcaption>모바일 문구 점검 v3 (390×844) — Before → After 자동 문구 보강기</figcaption></figure>
<figure><img src="screenshots/mobile-lighting-v3.png" alt="390×844 모바일 조명 기준어 사전 v3" width="780" height="1688"><figcaption>모바일 조명 기준어 사전 v3 (390×844)</figcaption></figure>
</div>
<figure class="shot-v3"><img src="screenshots/desktop-check-after-v3.png" alt="1440×900 데스크톱 문구 점검 v3 — Before → After 비교와 다음 행동 카드" width="2880" height="1800"><figcaption>데스크톱 문구 점검 v3 (1440×900, /check/?sample=1) — Before → After 비교와 「다음 행동」 카드</figcaption></figure>
</section>

<section id="weekly-diff">
<h2>이번 주 변화 (Weekly Diff) — 새로 늘고 준 말</h2>
<p class="sechint">지난주({esc(self.prev_week)}) 같은 질문의 답변과 비교 · 이번 주에 새로 측정한 질문은 비교에서 제외 · 매주 월요일 03:00 KST에 다시 계산됩니다.</p>
<ul class="changes">{"".join(changes)}</ul>
<p class="sec-foot"><a class="more-link" href="{rel(0, "check/")}#weekly-diff">점검 페이지에서 이번 주 새로 늘어난 말 보기 →</a></p>
</section>

<section id="automation">
<h2>자동 갱신 — 매주 월요일 03:00 KST</h2>
{self.automation_block(0)}
</section>

<section id="about-tool">
<h2>추천문법은 무엇인가</h2>
<p class="lede">AI {self.surface_count}곳이 실제 답변에서 반복해 쓰는 ‘추천 이유 표현’을 카테고리별 사전으로 모았습니다. <b>스마트스토어·쿠팡 신상품 제목·상세페이지 올리기 직전 10초</b>, <b>광고 집행 전 썸네일 문구 최종 점검</b>에 내 상품 문구를 붙여넣으면 그 말을 담았는지 바로 확인하고, 빠진 기준어를 넣은 개선 문구(After) 초안까지 받습니다.</p>
<p class="dateline">{esc(self.week)} 주 측정 · 출처: GenRank.com · 카테고리 {len(self.cats)}개 · 질문 {tot["question_count"]}개 · AI 답변 {tot["answer_count"]}개(원문 {n(tot["answer_chars"])}자) · <a href="{rel(0, "about/")}">데이터와 방법</a> · <a href="{ACTIONS_URL}" target="_blank" rel="noopener">자동 갱신 기록</a></p>
</section>

<section>
<h2>이번 주 데이터에서</h2>
<p class="sechint">GenRank.com이 저장한 AI 답변 원문과 인용 기록에서만 확인할 수 있는 사실입니다.</p>
<ul class="plain">{"".join(f"<li>{f}</li>" for f in facts)}</ul>
<p class="sec-foot"><a class="more-link" href="{rel(0, "insights/")}">6곳별로 나눠 본 의외의 발견 더 보기 →</a></p>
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
            desc=f"스마트스토어·쿠팡 신상품 제목·상세페이지를 올리기 직전 10초, AI {self.surface_count}곳이 실제 답변에서 반복해 쓴 추천 기준어를 카테고리별 사전으로 확인하고 내 상품 문구를 3초 만에 점검합니다. {self.week} 주 측정, 출처: GenRank.com",
            path="", og="og/home.png", depth=0, active="home", body=body,
            jsonld=[{
                "@context": "https://schema.org", "@type": "WebSite", "name": SITE_NAME,
                "url": SITE_URL, "description": "AI 답변에 자주 나온 추천 기준어 사전과 상품 문구 점검",
                "inLanguage": "ko",
            }],
            scripts=self.scripts(0),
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
            gq = ""
            if t["quotes"]:
                q0 = t["quotes"][0]
                quote_html = (
                    f'<blockquote>{mark_pattern(q0["text"], pat)}'
                    f'<cite>— ‘{esc(q0["qtext"])}’ AI 답변 · {esc(self.week)} 주 · '
                    f'<a href="{esc(genrank_q_url(q0["question"]))}" target="_blank" rel="noopener">GenRank.com 원문 질문 →</a></cite></blockquote>'
                )
                gq = genrank_q_url(q0["question"])
            else:
                gq = c["meta"]["genrank_url"]
            entries.append(
                '<li class="entry">'
                f'<p class="entry-head"><a class="word" href="{rel(depth, word_url(t["slug"]))}">{esc(t["term"])}</a><span class="pos">기준어</span></p>'
                f'<p class="def">{esc(t["def"])}</p>'
                f'<p class="use"><b>{c["answer_count"]}개 답변 중 {t["answers"]}개</b>에서 사용 · 모두 {t["mentions"]}회{delta_html}</p>'
                + quote_html
                + f'<p class="entry-links"><a class="more" href="{rel(depth, word_url(t["slug"]))}">이 말이 쓰인 문장 {len(t["quotes"])}개 보기 →</a>'
                + f' <span class="sep">·</span> <a class="srclink" href="{esc(gq)}" target="_blank" rel="noopener">GenRank.com 원문 →</a></p>'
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
                f'<span class="sub">이 질문의 기준어 {len(q["terms"])}개 · '
                f'<a href="{esc(genrank_q_url(q["slug"]))}" target="_blank" rel="noopener">GenRank.com 원문 질문 →</a></span></li>'
            )

        brands = sorted(c["entities"], key=lambda e: e["name"])
        brand_links = "".join(
            f'<a href="{rel(depth, e_url(e["slug"]))}">{esc(e["name"])}</a><span class="sep">·</span>' for e in brands
        )
        bs = c["brand_stats"]
        brand_note = (
            f'이번 주 이 카테고리 답변에서 이름이 나온 브랜드 {bs["named_brands"]}개 중 {bs["single_question_brands"]}개는 '
            f'한 질문에서만 나왔습니다. 아래 {len(brands)}개는 AI 문장이 확인된 브랜드만 가나다순으로 모은 것입니다. '
            '각 브랜드 페이지 아래에 GenRank.com 원문 브랜드 페이지 링크가 있습니다.'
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
<p class="sechint">{esc(cit.get("week_start") or self.week)} 주 · 이 카테고리 AI 답변 {cit["answers"]}개 중 {cit["cited_answers"]}개가 최소 한 곳의 출처를 인용했습니다. · <a href="{esc(c["meta"]["genrank_url"])}" target="_blank" rel="noopener">GenRank.com 원문 카테고리 →</a></p>
<p class="cit-types"><span class="lbl">출처 유형</span> {types_line}</p>
<ul class="plain">{dom_items}</ul>
</section>

<section>
<h2>이 카테고리의 질문</h2>
<p class="sechint">질문마다 주소가 따로 있습니다. 질문을 열면 그 질문에서 AI가 쓴 기준어와 답변 문장을 볼 수 있고, 옆의 GenRank.com 원문 질문 링크로 원본 페이지를 열 수 있습니다.</p>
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
                        f'<p class="src">— <a href="{rel(depth, q_url(qd["question"]))}">‘{esc(qd["qtext"])}’</a> AI 답변 · {esc(self.week)} 주 · '
                        f'<a href="{esc(genrank_q_url(qd["question"]))}" target="_blank" rel="noopener">GenRank.com 원문 →</a></p></li>'
                    )
                qs_with = [q for q in c["questions"] if any(x["slug"] == slug for x in q["terms"])]
                q_items = []
                for q in qs_with:
                    hit = next(x for x in q["terms"] if x["slug"] == slug)
                    q_items.append(
                        f'<li><a class="q" href="{rel(depth, q_url(q["slug"]))}">{esc(q["text"])}</a>'
                        f'<span class="num">답변 {q["answer_count"]}개 중 {hit["answers"]}개 · {hit["mentions"]}회 · '
                        f'<a href="{esc(genrank_q_url(q["slug"]))}" target="_blank" rel="noopener">GenRank.com 원문 →</a></span></li>'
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
<p class="dateline">{esc(self.week)} 주 · {esc(label)} AI 답변 {c["answer_count"]}개 중 <b>{t["answers"]}개</b>에서 사용({t["mentions"]}회){delta_html} · 출처: GenRank.com · <a href="{esc(c["meta"]["genrank_url"])}" target="_blank" rel="noopener">GenRank.com {esc(label)} 카테고리 원문 →</a></p>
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
                    f'<span class="num">답변 {q["answer_count"]}개 중 {x["answers"]}개에서 사용 · {x["mentions"]}회 · '
                    f'<a href="{esc(genrank_q_url(q["slug"]))}" target="_blank" rel="noopener">GenRank.com 원문 →</a></span></li>'
                    for x in q["terms"]
                )
                hl = []
                for h in q["highlights"]:
                    pat = pats.get(h["term"])
                    txt = mark_pattern(h["text"], pat) if pat else esc(h["text"])
                    hl.append(
                        f'<li><p>{txt}</p>'
                        f'<p class="src">— <a href="{rel(depth, word_url(h["slug"]))}">{esc(h["term"])}</a> 기준어 · 이 질문 AI 답변 · {esc(self.week)} 주 · '
                        f'<a href="{esc(genrank_q_url(q["slug"]))}" target="_blank" rel="noopener">GenRank.com 원문 →</a></p></li>'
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
<p class="sechint">이 질문의 답변 {q["answer_count"]}개 중 몇 개에서 그 말이 나왔는지 셉니다. 각 기준어 옆의 링크로 같은 질문의 GenRank.com 원문 페이지를 열 수 있습니다.</p>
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
                    f'<p class="src">— <a href="{rel(depth, q_url(qd["question"]))}">‘{esc(qd["qtext"])}’</a> AI 답변 · {esc(self.week)} 주 · '
                    f'<a href="{esc(genrank_q_url(qd["question"]))}" target="_blank" rel="noopener">GenRank.com 원문 질문 →</a></p></li>'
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
<p class="kicker">문구 점검 · 스마트스토어·쿠팡 신상품 올리기 직전 10초</p>
<h1>상품 문구 점검</h1>
<p class="lede">스마트스토어·쿠팡 신상품 제목·상세페이지를 올리기 직전 10초, 광고 집행 전 썸네일 문구를 최종 점검하세요. 상세페이지 첫 문장·상품명·블로그 원고·쇼츠 대본을 그대로 붙여넣으면 고른 카테고리의 기준어를 담았는지 표시하고, 빠진 말은 AI가 실제로 쓴 문장과 복사용 문장 틀로 이어 드립니다. v4는 점검 결과에 빠진 기준어 상위 5개를 넣은 <b>개선 문구(After) 초안</b>, 실제 210개 답변으로 계산한 <b>AI 6곳별 공략 궁합(Before → After)</b>, 그리고 매주 돌아와 변화를 확인하는 <b>내 상품 문구 보관함(로컬 저장)</b>을 제공합니다.</p>
<p class="dateline">{esc(self.week)} 주 기준어 사전 · 출처: GenRank.com · <a href="{rel(depth, "")}#weekly-diff">이번 주 변화(Weekly Diff) 보기 →</a> · <a href="{rel(depth, "insights/")}">의외의 발견 4가지 →</a></p>
</div>
<section>
{self.check_form(depth)}
</section>
<section id="drafts">
<h2>내 상품 문구 보관함 — 매주 다시 와서 확인</h2>
<p class="sechint">자주 고치는 상품 문구(대표 제목·상세 첫 문단·광고 썸네일 등)에 이름을 붙여 이 브라우저에 저장해 두면, 매주 월요일 03:00 KST 사전이 갱신될 때 <b>이번 주 새로 오른 기준어가 빠졌는지</b> 자동으로 알려 드립니다(localStorage, 서버 전송 0).</p>
<div id="chk-drafts"></div>
</section>
<section id="history">
<h2>내 점검 기록 — 이전 점검과 비교 (Before → After)</h2>
<p class="sechint">이 브라우저에만 저장됩니다(localStorage). 다른 기기나 서버로 보내지 않습니다. 같은 카테고리로 다시 점검하면 이전 점수(Before)와 이번 점수(After)를 나란히 보여 드리고, 얼마나 달라졌는지 표시합니다. 이 기록은 같은 브라우저에서 재방문했을 때 이유가 됩니다.</p>
<div id="chk-history" data-limit="12"></div>
</section>
<section id="weekly-diff">
<h2>이번 주 변화 (Weekly Diff) — 새로 늘어난 말</h2>
<p class="sechint">지난주({esc(self.prev_week)})와 비교해 답변 수가 가장 많이 늘어난 기준어입니다. 매주 월요일 03:00 KST에 다시 계산됩니다. · <a href="{rel(depth, "")}#weekly-diff">홈의 이번 주 변화 전체 보기 →</a></p>
<ul class="changes">{"".join(week_terms) if week_terms else "<li>지난주 비교 데이터가 없습니다.</li>"}</ul>
</section>
<section>
<h2>점검기가 안내하는 상태</h2>
<ul class="plain">
<li><b>빈 입력</b> — “점검할 상품 문구를 먼저 붙여넣어 주세요” 안내와 입력 칸 포커스 이동</li>
<li><b>30,000자 초과</b> — 입력은 30,000자로 제한하고, 넘으면 알린 뒤 앞부분만 점검</li>
<li><b>점검 중</b> — 버튼을 ‘점검 중…’으로 바꾸고 결과 영역에 로딩 문구 표시</li>
<li><b>오류</b> — try/catch로 오류를 잡아 화면에 안내(새로고침 안내 문구 포함)</li>
<li><b>기준어 데이터 로딩 실패</b> — <code>check-data.js</code> 로드 실패·지연 시 “기준어 데이터를 불러오지 못했습니다” 안내</li>
<li><b>localStorage 차단</b> — 기록 저장이 막힌 브라우저에서는 대신 화면 안내를 보여 주고 이번 방문 동안만 기록 유지</li>
<li><b>Before → After 자동 문구 보강</b> — 빠진 기준어 상위 5개를 AI 답변을 참고해 만든 문장 틀로 붙인 개선 문구 초안을 브라우저 안 규칙으로 생성(외부 API 호출 0). 기준어 수 변화(6/20 → 12/20, +6), 새로 담긴 기준어 강조, 「개선 문구(After) 복사」 버튼</li>
<li><b>다음 행동 카드</b> — ① 빠진 기준어만 복사 ② 개선 문구(After) 복사 ③ 상세페이지 적용 체크리스트 복사 ④ GenRank 원문 답변 비교하러 가기(카테고리 실제 원문 링크)</li>
</ul>
</section>
<div class="sec-foot"><a class="more-link" href="{rel(depth, "")}">카테고리별 기준어 사전 보기 →</a> · <a class="more-link" href="{rel(depth, "insights/")}">의외의 발견 보기 →</a></div>
</div>
"""
        self.og_jobs.append(("og/check.png", "상품 문구 점검", f"스마트스토어·쿠팡 신상품 올리기 직전 10초 · AI 기준어 3초 점검 · {self.week} 주 · 출처: GenRank.com", "문구 점검"))
        page = self.layout(
            title=f"상품 문구 점검 — AI 추천 기준어를 담았는지 3초 확인 (스마트스토어·쿠팡 신상품 올리기 직전) | {SITE_NAME}",
            desc="스마트스토어·쿠팡 신상품 제목·상세페이지를 올리기 직전 10초, 광고 집행 전 썸네일 문구 최종 점검. 상품 문구를 붙여넣으면 카테고리별 AI 추천 기준어를 담았는지 표시하고, 빠진 기준어를 넣은 개선 문구(After) 초안을 브라우저 안 규칙으로 바로 만듭니다. 빠진 기준어만 복사·개선 문구 복사·상세페이지 적용 체크리스트 복사·GenRank 원문 답변 비교, 이전 점검과 Before → After 비교, 출처: GenRank.com.",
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
<h2>이럴 때 엽니다 — 쓰는 순간</h2>
<ul>
<li><b>스마트스토어·쿠팡 신상품 제목·상세페이지 올리기 직전 10초</b> — 첫 문장이나 상품명을 붙여넣고 ‘기준어 점검’을 누르면 끝납니다.</li>
<li><b>광고 집행 전 썸네일 문구 최종 점검</b> — 빠진 기준어와 AI가 실제로 쓴 문장, 바로 쓸 문장 틀을 확인합니다.</li>
<li><b>매주 월요일 03:00 KST 사전 갱신</b> — 이번 주 변화(Weekly Diff)와 지난 점검 대비 Before → After 점수 변화를 봅니다.</li>
</ul>
</section>
<section>
<h2>무엇을 보여 주나</h2>
<p>‘AI는 조명을 이렇게 추천한다’는 질문에서 출발했습니다. 순위 사이트는 누가 1위인지만 알려 주지만, AI 답변에는 <b>색온도·플리커·눈부심·밝기 조절</b>처럼 추천의 이유가 된 말이 반복해서 나옵니다. 추천문법은 그 말을 카테고리별 기준어로 정리하고, 그 말이 나온 답변 수와 실제 문장을 보여 줍니다.</p>
<p>이번 주 범위: {len(self.cats)}개 카테고리 · 질문 {tot["question_count"]}개 · AI 답변 {tot["answer_count"]}개(원문 {n(tot["answer_chars"])}자) · 기준어 {tot["term_count"]}개.</p>
<ul>{cats_rows}</ul>
<p>6곳의 답변을 나눠 세면 단어 사전만으로는 보이지 않는 사실이 나옵니다. <a href="{rel(depth, "insights/")}">의외의 발견 — AI 6곳을 비교해야 보이는 것</a>에서 4가지 숫자와 6곳 답변 스타일 표를 볼 수 있습니다.</p>
</section>
<section>
<h2>GenRank.com 원문 연결</h2>
<p>모든 카테고리·질문·기준어·브랜드 화면 옆에 GenRank.com 원문 페이지 링크를 붙였습니다. 쓰는 주소는 GenRank.com이 실제로 제공하는 아래 패턴만 사용하며, 데이터 스냅샷에 저장된 URL과 slug에서 만들었습니다.</p>
<ul>
<li>카테고리: <code>https://www.genrank.com/ko-kr/c/{{key}}</code> — 카테고리 페이지 첫 줄과 홈 카테고리 목록에 링크</li>
<li>질문: <code>https://www.genrank.com/ko-kr/q/{{slug}}</code> — 질문 페이지 첫 줄, 기준어 카드의 예문 출처, 답변 문장 출처에 링크</li>
<li>브랜드: <code>https://www.genrank.com/ko-kr/e/{{slug}}</code> — 브랜드 페이지 하단과 기준어 페이지에 링크</li>
</ul>
<p>예시: <a href="{esc(self.cats[0]["meta"]["genrank_url"])}" target="_blank" rel="noopener">GenRank.com 조명 카테고리</a> · <a href="{esc(genrank_q_url("home-lighting-best-desk-lamp"))}" target="_blank" rel="noopener">‘눈 안 아픈 공부용 스탠드 추천해 줘’ 질문</a></p>
</section>
<section>
<h2>데이터는 어디서 오나</h2>
<p>모든 데이터는 <a href="{GENRANK}" target="_blank" rel="noopener">GenRank.com</a> 공개 API v2에서 가져옵니다. 측정 주는 GenRank의 주(일요일 00:00 KST 시작)를 따르며, 화면마다 측정 주와 ‘출처: GenRank.com’, 원본 페이지 링크를 적었습니다.</p>
<p>측정 AI {self.surface_count}곳: {surf_line}. 기준어 사전은 이 {self.surface_count}곳의 답변을 합친 말뭉치로 세고, 인사이트 페이지에서는 답변 길이·형식·같은 질문에서 6곳이 공통으로 쓴 기준어처럼 말과 스타일만 6곳별로 나눠 비교합니다. 브랜드 추천 순위·언급 비율 같은 점수는 만들지 않습니다.</p>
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
<li>AI 서비스별 브랜드 추천 일치·불일치 순위를 매기지 않습니다. 인사이트에서 6곳을 나눠 비교하는 것은 답변 길이·형식·같은 질문에 공통으로 나온 이름·기준어 사용 같은 말과 스타일뿐이며, 브랜드 언급 비율 같은 점수는 만들지 않습니다.</li>
<li>‘AI가 추천하는 OO’처럼 품질을 단정하지 않습니다. ‘AI 답변에 자주 나온 표현’이라고만 씁니다.</li>
<li>API를 브라우저에서 부르지 않습니다. 데이터는 주 1회 빌드에서만 갱신하고, API 키는 저장소 비밀값에만 있습니다.</li>
</ul>
</section>
<section>
<h2>문구 점검은 내 브라우저 안에서</h2>
<p>붙여넣은 상품 문구는 어떤 서버로도 보내지 않습니다. 브라우저에 내려받은 기준어 사전과 글자 그대로 비교합니다. 점검 기록은 내 브라우저의 localStorage에만 남고, 점검 페이지에서 지울 수 있습니다.</p>
<p>점검 결과는 빠진 기준어 상위 5개를 AI 답변을 참고해 만든 문장 틀(template)로 이어 붙인 <b>개선 문구(After) 초안</b>과 기준어 수 변화(예: 6/20 → 12/20, +6)를 바로 보여 줍니다. 이 보강은 전부 브라우저 안 규칙으로 만들며 외부 API를 부르지 않습니다. 결과 아래 「다음 행동」 카드의 빠진 기준어만 복사·개선 문구 복사·상세페이지 적용 체크리스트 복사·GenRank 원문 답변 비교 링크로 바로 이어집니다.</p>
<p>빈 입력·30,000자 초과·점검 중·오류·기준어 데이터 로딩 실패·localStorage 차단을 화면에서 다룹니다. 데모 결과는 <a href="{sample_check_url(depth)}">/check/?sample=1</a>로 바로 열어볼 수 있습니다.</p>
</section>
<section>
<h2>갱신 — 매주 월요일 03:00 KST</h2>
{self.automation_block(depth)}
<p>측정 주 {esc(self.week)}, 지난주 {esc(self.prev_week)}, 데이터 갱신 {esc(self.gen_date)}, 방법론 v{esc(str(self.mv))}. API 오류나 빈 답변이 있으면 마지막으로 성공한 스냅샷을 그대로 유지합니다.</p>
</section>
<section id="design-system">
<h2>디자인 시스템 — 인쇄 사전·교정지 스타일</h2>
<p>흔한 AI 대시보드 문법(보라·파란 그라데이션, 이모지 아이콘, 왼쪽 색 띠 카드, 비슷한 숫자 박스 격자, 유리 질감)을 모두 배제하고, 종이 사전과 편집 교정지처럼 글자와 1px 괘선으로만 질서를 잡았습니다.</p>
<ul>
<li><b>색상 팔레트</b> — 종이 바탕 <code>#FAF6EC</code> · 보조 종이 <code>#F1EAD8</code> · 잉크 본문 <code>#17140F</code> · 보조 잉크 <code>#4B4539</code> · 괘선 <code>#C8BFAA</code> · 강조 주황(교정 펜) <code>#D2451C</code> · 형광펜(담긴 말) <code>#FFD98A</code></li>
<li><b>글꼴</b> — 제목·브랜드 <code>Noto Serif KR</code>(명조), 본문·표·UI <code>Noto Sans KR</code>(고딕), SIL OFL 1.1</li>
<li><b>구조와 여백</b> — 본문 최대 폭 <code>720px</code>, 모든 모서리 <code>0px</code>(직각), 그림자 0, 그라데이션 0, 이모지 0. 섹션은 <code>1px</code> 수평 괘선으로만 구분</li>
<li><b>모바일 대응</b> — <code>390×844</code> 기준 가로 스크롤 0, 첫 화면 안에 문구 입력창·카테고리 칩·점검 버튼 배치</li>
</ul>
</section>
<section id="screens">
<h2>화면 미리보기 — v4</h2>
<p>v4 사이트를 헤드리스 Chrome으로 390×844 모바일 뷰포트와 1440×900 데스크톱 뷰포트에서 캡처한 화면입니다(2배 해상도). 문구 점검 결과와 AI 6곳별 공략 궁합은 <a href="{sample_check_url(depth)}">?sample=1</a>로 바로 열 수 있습니다.</p>
<div class="shots">
<figure><img src="{rel(depth, "screenshots/mobile-home-v4.png")}" alt="390×844 모바일 홈 v4 화면 캡처 — 첫 화면 미니 점검 상자" width="780" height="1688"><figcaption>모바일 홈 v4 — 첫 화면 미니 점검 상자 (390×844)</figcaption></figure>
<figure><img src="{rel(depth, "screenshots/mobile-check-after-v4.png")}" alt="390×844 모바일 문구 점검 v4 화면 캡처 — Before → After와 AI 6곳별 공략 궁합" width="780" height="1688"><figcaption>모바일 문구 점검 v4 — Before → After · AI 6곳 공략 궁합 (390×844)</figcaption></figure>
<figure><img src="{rel(depth, "screenshots/mobile-lighting-v4.png")}" alt="390×844 모바일 조명 기준어 사전 v4 화면 캡처" width="780" height="1688"><figcaption>모바일 조명 기준어 사전 v4 (390×844)</figcaption></figure>
</div>
<figure class="shot-wide"><img src="{rel(depth, "screenshots/desktop-check-after-v4.png")}" alt="1440×900 데스크톱 문구 점검 v4 캡처 — AI 6곳별 공략 궁합표와 다음 행동 카드" width="2880" height="1800"><figcaption>데스크톱 문구 점검 v4 (1440×900, /check/?sample=1) — AI 6곳별 공략 궁합표 · Before → After 비교</figcaption></figure>
</section>
<section>
<h2>출처와 라이선스</h2>
<p>데이터 출처: <a href="{GENRANK}" target="_blank" rel="noopener">GenRank.com</a>. 이 사이트는 GenRank.com 개발 트랙 공모전(<a href="{CONTEST_URL}" target="_blank" rel="noopener">안내 페이지</a>) 출품작이며, GenRank와 별도로 운영되는 무료 도구입니다. 화면의 모든 데이터 옆에 측정 주와 원본 페이지 링크를 붙였습니다.</p>
<p>이 서비스를 쓰면 알 수 있는 것: AI 답변에 자주 나온 말의 실제 빈도, 그 말이 쓰인 실제 문장, 카테고리별 출처 도메인, 주간 변화, 6곳 답변 스타일과 공통 이름 같은 의외의 발견. 모두 GenRank가 저장한 답변 원문·인용 기록이 있어야만 나오는 사실입니다.</p>
</section>
</div>
</div>
"""
        self.og_jobs.append(("og/about.png", "추천문법은 이렇게 만듭니다", f"데이터와 방법 · 출처: GenRank.com · {self.week} 주", "소개"))
        page = self.layout(
            title=f"소개와 데이터 출처 — {SITE_NAME}",
            desc=f"추천문법이 쓰는 GenRank.com API 경로, 기준어를 세는 방법, 하지 않는 것, 개인정보 처리, 화면 미리보기. {self.week} 주 데이터.",
            path="about/", og="og/about.png", depth=depth, active="about", body=body,
            scripts=self.scripts(depth),
        )
        self.write("about/", page, "0.5")

    # ======================================================================
    # INSIGHTS page — 의외의 발견 (AI 6곳을 비교해야 보이는 것)
    # ======================================================================
    def build_insights_page(self):
        depth = 1
        ins = self.insights
        if not ins:
            body = '<div class="wrap"><div class="page-head"><h1>의외의 발견</h1><p class="lede">이번 주 인사이트 데이터가 아직 없습니다.</p></div></div>'
            page = self.layout(title=f"의외의 발견 — {SITE_NAME}", desc="AI 6곳을 비교해야 보이는 것.",
                               path="insights/", og="og/home.png", depth=depth, active="insights", body=body,
                               scripts=self.scripts(depth))
            self.write("insights/", page, "0.8")
            return
        tot = ins["totals"]
        surf = " · ".join(
            f'{esc(s["name"])}({esc(s.get("provider") or "")})' for s in ins.get("surfaces", [])
        )
        cat_links = " · ".join(
            f'<a href="{esc(c["meta"]["genrank_url"])}" target="_blank" rel="noopener">GenRank.com {esc(c["category"]["label"])} →</a>'
            for c in self.cats
        )
        # top term per category
        top_rows = []
        for c in self.cats:
            if not c["terms"]:
                continue
            t0 = c["terms"][0]
            top_rows.append(
                f'<li><a href="{rel(depth, cat_url(c["category"]["key"]))}">{esc(c["category"]["label"])}</a> — '
                f'<a href="{rel(depth, word_url(t0["slug"]))}"><b>‘{esc(t0["term"])}’</b></a> '
                f'{t0["answers"]}/{c["answer_count"]}개 답변 · 모두 {t0["mentions"]}회 · '
                f'<a href="{esc(c["meta"]["genrank_url"])}" target="_blank" rel="noopener">GenRank.com 원문 →</a></li>'
            )

        # extras
        extras_html = []
        for e in ins.get("extras", []):
            links = " · ".join(
                f'<a href="{esc(l["url"])}" target="_blank" rel="noopener">{esc(l["label"])} →</a>'
                for l in e.get("links", [])
            )
            extras_html.append(
                f'<div class="extra"><h3>{esc(e["label"])}</h3>'
                f'<p class="extra-head">{esc(e["headline"])}</p>'
                f'<p>{esc(e["detail"])}</p>'
                f'<p class="finding-links">{links}</p></div>'
            )

        # overall model style table
        models = sorted(ins.get("overall_models", []), key=lambda x: -x["avg_chars"])
        model_head = "".join(
            f'<th scope="col">{esc(m["name"])}<span class="th-sub">{esc(m.get("provider") or "")}</span></th>'
            for m in models
        )
        def row(label, key, fmt=str):
            cells = "".join(f'<td>{esc(fmt(m.get(key)))}</td>' for m in models)
            return f'<tr><th scope="row">{esc(label)}</th>{cells}</tr>'
        style_table = (
            '<div class="table-wrap"><table class="data-table">'
            f'<thead><tr><th scope="col">AI 6곳</th>{model_head}</tr></thead><tbody>'
            + row("답변 수", "answers")
            + row("평균 길이(자)", "avg_chars", lambda v: f"{int(v):,}")
            + row("중앙값(자)", "median_chars", lambda v: f"{int(v):,}")
            + row("최단~최장(자)", "min_chars", lambda v: "")  # replaced below
            + row("답변당 인용 수", "avg_citations", lambda v: f"{v}")
            + row("표(|) 답변 수", "table_answers", lambda v: f"{v} / 35")
            + row("답변당 이름 수", "avg_entities", lambda v: f"{v}")
            + '</tbody></table></div>'
        )
        # build the min~max row manually (needs two keys)
        minmax_cells = "".join(f'<td>{int(m["min_chars"]):,}~{int(m["max_chars"]):,}</td>' for m in models)
        style_table = style_table.replace(
            '<tr><th scope="row">최단~최장(자)</th>' + '<td></td>' * len(models) + '</tr>',
            '<tr><th scope="row">최단~최장(자)</th>' + minmax_cells + '</tr>',
        )

        # per-category top terms × 6 models
        percat = []
        for ci in ins.get("categories", []):
            terms = ci.get("top_terms", [])[:6]
            if not terms:
                continue
            mnames = [m["name"] for m in (ins.get("overall_models", []))]
            head = "".join(f'<th scope="col">{esc(nm)}</th>' for nm in mnames)
            rows = []
            for t in terms:
                cells = "".join(f'<td>{t["by_model"].get(nm, 0)}</td>' for nm in mnames)
                rows.append(
                    f'<tr><th scope="row"><a href="{rel(depth, word_url(t["slug"]))}">{esc(t["term"])}</a></th>'
                    f'{cells}<td><b>{t["answers"]}</b>/{ci["answer_count"]}</td></tr>'
                )
            percat.append(
                f'<details class="cat-table"><summary>{esc(ci["label"])} — 상위 기준어 {len(terms)}개 × AI 6곳 사용 답변 수 '
                f'(<a href="{esc(ci["genrank_url"])}" target="_blank" rel="noopener" onclick="event.stopPropagation()">GenRank.com 원문 →</a>)</summary>'
                '<div class="table-wrap"><table class="data-table"><thead><tr><th scope="col">기준어</th>'
                f'{head}<th scope="col">합계 답변</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
                f'<p class="calc">각 셀은 그 AI가 {ci["label"]} 질문 답변 중 이 말을 쓴 답변 수 · 합계는 6곳 합산 · 원문 {ci["answer_count"]}개</p></details>'
            )

        body = f"""
<div class="wrap">
<div class="crumb"><a href="{rel(depth, "")}">사전</a> <span>›</span> 의외의 발견</div>
<div class="page-head">
<p class="kicker">의외의 발견 · AI {ins["surface_count"]}곳을 비교해야 보이는 것</p>
<h1>AI 답변을 하나로 합치면 안 보이는 것</h1>
<p class="lede">GenRank.com API v2로 받은 AI 답변 원문 {tot["answers"]}개(질문 {tot["questions"]}개 × AI {ins["surface_count"]}곳)를 6곳별로 나눠 다시 셌습니다. 모든 숫자는 실제 응답에서 계산했고, 각 발견에 검산 줄을 달았습니다. 브랜드 순위·점수는 다루지 않습니다.</p>
<p class="dateline">{esc(self.week)} 주 측정 · 출처: GenRank.com · 측정 AI: {surf} · <a href="{GENRANK}" target="_blank" rel="noopener">GenRank.com</a></p>
</div>

<section>
<h2>의외의 발견 4가지</h2>
<p class="sechint">각 발견의 ‘GenRank.com 원문’ 링크를 누르면 같은 숫자가 나오는 원본 카테고리·질문 페이지가 열립니다.</p>
{self.findings_html(depth, full=True)}
</section>

<section>
<h2>숫자 더 보기</h2>
{"".join(extras_html)}
</section>

<section>
<h2>이번 주 4개 카테고리 1위 기준어</h2>
<p class="sechint">6곳 답변을 합쳐 가장 많이 쓰인 말(답변 수 기준)입니다. 카테고리와 기준어를 누르면 해당 페이지로, 옆 링크로 GenRank.com 원문을 열 수 있습니다.</p>
<ul class="plain">{"".join(top_rows)}</ul>
</section>

<section>
<h2>AI 6곳 답변 스타일 비교</h2>
<p class="sechint">같은 {tot["questions"]}개 질문에 대한 6곳의 답변({tot["answers"]}개)을 비교했습니다. 길이·인용·표 사용·이름 수는 모두 GenRank API 응답의 원문 글자에셔 셌습니다. 브랜드 추천 순위나 점수는 아닙니다.</p>
{style_table}
</section>

<section>
<h2>카테고리별 상위 기준어 × AI 6곳</h2>
<p class="sechint">접어 둔 표를 열면 각 기준어가 AI 6곳에서 몇 개 답변에 나왔는지 보입니다. 같은 말을 어느 AI가 더 자주 쓰는지 볼 수 있습니다.</p>
{"".join(percat)}
</section>

<section>
<h2>어떻게 셌나</h2>
<ul class="plain">
<li><b>기준어별 사용 답변 수</b> — <code>GET /questions/results</code>의 응답별 <code>response_text</code>를 AI별로 나눠, <code>lib/lexicons/*.json</code>의 표기 변형을 <code>lib/keywords.py</code>로 찾은 답변 수입니다. 기준어 사전의 합계와 같은 원문·같은 규칙을 씁니다.</li>
<li><b>질문×이름 쌍</b> — 같은 응답의 <code>entities</code>에서 중복을 제거한 뒤, 그 질문의 응답 6곳 중 몇 곳이 같은 이름을 댔는지를 셌습니다(914쌍). 브랜드 순위·점수는 고기하지 않았습니다.</li>
<li><b>답변 길이·형식</b> — <code>response_text</code>의 글자 수를 AI별로 평균·중간값을 냈고, 표는 응답에 <code>|</code>가 4개 이상인 경우, 인용 수는 응답별 <code>citations</code> 길이입니다.</li>
<li><b>조명 ‘루멘’</b> — 마크다운을 벗긴 원문에서 <code>루멘</code> 또는 단어 경계 <code>lm</code>을 찾은 답변 수(4/48)입니다.</li>
<li><b>원문 링크</b> — 카테고리·질문·브랜드 주소는 GenRank.com 원문 페이지 패턴(/ko-kr/c/, /ko-kr/q/, /ko-kr/e/)으로, 데이터 스냅샷에 있는 slug만 사용했습니다.</li>
</ul>
<p class="rule-note">AI {ins["surface_count"]}곳의 답변은 각 AI 서비스가 만든 것으로 사실과 다를 수 있으며 GenRank.com의 의견이나 추천이 아닙니다. 이 페이지의 숫자는 {esc(self.week)} 주 측정 원문 기준이며, 매주 월요일 03:00 KST에 다시 계산됩니다.</p>
</section>

<section>
<h2>원문 바로가기</h2>
<p class="words-inline">{cat_links}</p>
{self.automation_block(depth)}
</section>
</div>
"""
        self.og_jobs.append(("og/insights.png", "AI 6곳을 비교해야 보이는 것", f"의외의 발견 4가지 · AI 답변 {tot['answers']}개를 6곳별로 다시 셈 · 출처: GenRank.com", "의외의 발견"))
        page = self.layout(
            title=f"의외의 발견 — AI 6곳을 비교해야 보이는 것 | {SITE_NAME}",
            desc=f"AI 답변 {tot['answers']}개를 6곳별로 나눠 센 의외의 발견: 선크림 1위 기준어 ‘백탁’, 침구 1위 ‘세탁’, 같은 질문 6곳 공통 이름 3쌍, AI 답변 길이 4.4배. {self.week} 주 측정, 출처: GenRank.com.",
            path="insights/", og="og/insights.png", depth=depth, active="insights", body=body,
            jsonld=[{
                "@context": "https://schema.org", "@type": "Article",
                "headline": "의외의 발견 — AI 6곳을 비교해야 보이는 것",
                "inLanguage": "ko", "isBasedOn": GENRANK,
            }],
            scripts=self.scripts(depth),
        )
        self.write("insights/", page, "0.8")

    # ======================================================================
    # assets, 404, sitemap, robots
    # ======================================================================
    def build_assets(self):
        assets = OUT / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        for f in ["style.css", "app.js"]:
            shutil.copyfile(STATIC / f, assets / f)
        # check-data.js — everything the client-side checker needs (incl. v4 per-model matrix)
        ins_cats = {}
        if self.insights:
            for ic in self.insights.get("categories", []):
                ins_cats[ic["key"]] = ic
        cats = []
        for c in self.cats:
            ck = c["category"]["key"]
            ic = ins_cats.get(ck) or {}
            by_model_map = {t["slug"]: (t.get("by_model") or {}) for t in ic.get("all_terms", [])}
            models_meta = [
                {
                    "name": ms["name"],
                    "provider": ms.get("provider") or "",
                    "answers": ms.get("answers", 0),
                    "avgChars": ms.get("avg_chars", 0),
                }
                for ms in ic.get("model_stats", [])
            ]
            terms = []
            for t in c["terms"]:
                q0 = t["quotes"][0] if t["quotes"] else None
                terms.append({
                    "term": t["term"], "slug": t["slug"], "def": t["def"],
                    "forms": t["forms"], "template": t["template"],
                    "answers": t["answers"],
                    "delta": t.get("delta"),
                    "byModel": by_model_map.get(t["slug"]) or {},
                    "quote": {"text": q0["text"], "qtext": q0["qtext"], "qslug": q0["question"]} if q0 else None,
                })
            cats.append({
                "key": ck, "name": c["category"]["label"],
                "genrank_url": c["meta"].get("genrank_url") or GENRANK,
                "answer_count": c["answer_count"], "prev_answer_count": c["prev_answer_count"],
                "models": models_meta,
                "terms": terms,
            })
        data = {
            "week": self.week, "prevWeek": self.prev_week,
            "generatedAt": self.manifest.get("generated_at"),
            "site": SITE_URL,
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
<p class="dateline"><a href="{rel(0, "")}">기준어 사전으로 가기 →</a> · <a href="{rel(0, "insights/")}">의외의 발견</a> · <a href="{rel(0, "check/")}">문구 점검</a></p>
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
        shots_src = ROOT / "screenshots"
        shots_backup = ROOT / ".shots_backup"
        if (OUT / "screenshots").exists():
            shutil.rmtree(shots_backup, ignore_errors=True)
            shutil.copytree(OUT / "screenshots", shots_backup)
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
        self.build_insights_page()
        self.build_assets()
        self.build_404()
        self.build_sitemap()
        # screenshots: repo-root screenshots/ is the source of truth; keep docs/screenshots in sync
        dst_shots = OUT / "screenshots"
        if shots_src.exists():
            shutil.rmtree(dst_shots, ignore_errors=True)
            shutil.copytree(shots_src, dst_shots)
        elif shots_backup.exists():
            shutil.copytree(shots_backup, dst_shots)
        shutil.rmtree(shots_backup, ignore_errors=True)
        if dst_shots.exists():
            print(f"screenshots: {len(list(dst_shots.glob('*')))} files copied to docs/screenshots/")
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
