"""Text helpers for the 추천문법 criteria-word extraction.

The dictionary terms (with their surface forms) live in lib/lexicons/*.json.
Counting is done on the raw AI answer texts returned by the GenRank API
(/questions/results), which is the only place AI answer sentences exist.
"""
from __future__ import annotations

import re
from typing import Iterable

_WS = re.compile(r"\s+")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_URL = re.compile(r"https?://\S+|www\.\S+")
_MD = re.compile(r"[`*#>|]+")
_CITEM = re.compile(r"\[\d+\]")
_BULLET = re.compile(r"^[\s\-–—•·●▪▶▷○◦※]+")
_NUM = re.compile(r"^(?:\(?\d{1,2}[.)\]]|[①-⑳]|[가-하][.)])\s*")
_SENT_SPLIT = re.compile(r"(?<=[.!?。！？])\s+")

_PUNCT_ONLY = re.compile(r"^[\s\W_]+$")
_HANGUL_OR_ALNUM = re.compile(r"[가-힣A-Za-z0-9]")


def clean_text(text: str) -> str:
    """Turn markdown answer text into plain text for sentence reading."""
    if not text:
        return ""
    t = _LINK.sub(r"\1", text)
    t = _URL.sub(" ", t)
    t = _MD.sub("", t)
    t = _CITEM.sub("", t)
    t = t.replace("\\~", "~")
    t = t.replace("\u00a0", " ").replace("\u200b", "")
    return t


def compile_form(form: str) -> re.Pattern:
    """A term surface form → regex. Spaces match any whitespace run; ASCII
    forms need letter/digit boundaries so 'PA' does not fire inside 'spa'."""
    f = form.strip()
    body = r"\s*".join(re.escape(p) for p in f.split())
    if re.fullmatch(r"[A-Za-z0-9+\-.]+", f):
        body = r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])"
    return re.compile(body, re.IGNORECASE)


def term_pattern(forms: Iterable[str]) -> re.Pattern:
    parts = []
    for f in forms:
        f = f.strip()
        body = r"\s*".join(re.escape(p) for p in f.split())
        if re.fullmatch(r"[A-Za-z0-9+\-.]+", f):
            body = r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])"
        parts.append(body)
    # longest forms first so '밝기 조절' wins over a shorter alternative
    parts.sort(key=len, reverse=True)
    return re.compile("|".join(parts), re.IGNORECASE)


def count_mentions(text: str, pattern: re.Pattern) -> int:
    return len(pattern.findall(text))


def slugify(term: str) -> str:
    """URL path segment for a criteria word (keeps Hangul, ascii is lowercased)."""
    s = term.strip().lower().replace(" ", "-")
    s = re.sub(r"[^가-힣a-z0-9\-+]", "", s)
    s = re.sub(r"-+", "-", s).strip("-")
    return s


def split_sentences(text: str) -> list[str]:
    """Split an answer into displayable sentences (markdown stripped)."""
    out: list[str] = []
    for raw_line in clean_text(text).split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        line = _BULLET.sub("", line)
        line = _NUM.sub("", line).strip()
        if not line:
            continue
        for s in _SENT_SPLIT.split(line):
            s = _WS.sub(" ", s).strip()
            if s:
                out.append(s)
    return out


_GOOD_END = re.compile(
    r"(니다|세요|해요|어요|아요|예요|이에요|이다|한다|된다|이다\.|있다\.|없다\.|좋다\.|된다\.)$"
)
_CHECK_WORD = re.compile(
    r"(확인하|좋습니다|좋아요|추천합니다|추천해요|중요합니다|적합합니다|만합니다|편입니다|편이 좋|유리합니다|적습니다|뛰어납니다|필요합니다|줄여|줍니다|있습니다|없습니다|않습니다)"
)


def sentence_score(s: str) -> int:
    """How suitable a sentence is as a quoted example."""
    n = len(s)
    if not (14 <= n <= 150):
        return -99
    if _URL.search(s) or "→" in s or s.startswith("|"):
        return -99
    if not _HANGUL_OR_ALNUM.search(s):
        return -99
    sc = 0
    if 30 <= n <= 115:
        sc += 2
    elif n < 22:
        sc -= 2
    if re.search(r"[.!?]$", s):
        sc += 2
    elif _GOOD_END.search(s):
        sc += 1
    if _CHECK_WORD.search(s):
        sc += 1
    if s.endswith(":") or s.endswith("（") or s.count("(") != s.count(")") and s.count("(") > 1:
        sc -= 2
    # bare list fragments like "색온도 (주광색 vs 전구색)" have no verb ending
    if not re.search(r"[.!?]$", s) and not _GOOD_END.search(s):
        sc -= 3
    if re.match(r"^[A-Za-z0-9\s.,/&-]+$", s):
        sc -= 4
    return sc


def pick_quotes(
    term_forms: list[str],
    answers: list[dict],
    *,
    limit: int = 3,
    min_score: int = -1,
) -> list[dict]:
    """Pick up to `limit` example sentences that use a criteria word.

    `answers` is a list of {"qslug","qtext","ai": index, "text"}. One quote per
    question first (so a word page shows how different questions used it),
    then fill from other answers.
    """
    pat = term_pattern(term_forms)
    cands = []
    seen = set()
    for a in answers:
        for s in split_sentences(a["text"]):
            if s in seen or not pat.search(s):
                continue
            sc = sentence_score(s)
            if sc < min_score:
                continue
            seen.add(s)
            # favour sentences close to 70 chars and term appearing early
            length_fit = -abs(len(s) - 72) / 40.0
            pos = s.find(pat.search(s).group(0))
            cands.append(
                {
                    "text": s,
                    "question": a["qslug"],
                    "qtext": a["qtext"],
                    "answer": a["ai"],
                    "_score": sc + length_fit - (pos / 300.0),
                }
            )
    cands.sort(key=lambda c: -c["_score"])
    picked: list[dict] = []
    used_q = set()
    for c in cands:
        if c["question"] in used_q:
            continue
        picked.append(c)
        used_q.add(c["question"])
        if len(picked) >= limit:
            break
    if len(picked) < limit:
        for c in cands:
            if any(p["text"] == c["text"] for p in picked):
                continue
            picked.append(c)
            if len(picked) >= limit:
                break
    for p in picked:
        p.pop("_score", None)
    return picked


def name_pattern(name: str) -> re.Pattern:
    """Entity name → regex that tolerates spacing differences and a trailing
    parenthetical the API keeps in some names."""
    n = re.sub(r"\s*\(.*?\)\s*", "", name).strip()
    parts = [re.escape(p) for p in n.split()]
    body = r"\s*".join(parts)
    if re.fullmatch(r"[A-Za-z0-9+\-.]+", n):
        body = r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])"
    return re.compile(body, re.IGNORECASE)


def _entity_candidates(pat: re.Pattern, answers: list[dict], seen: set) -> list[dict]:
    cands = []
    for a in answers:
        for s in split_sentences(a["text"]):
            if s in seen or not pat.search(s):
                continue
            sc = sentence_score(s)
            if sc < -4:
                continue
            seen.add(s)
            cands.append(
                {
                    "text": s,
                    "question": a["qslug"],
                    "qtext": a["qtext"],
                    "_score": sc - abs(len(s) - 68) / 45.0,
                }
            )
    cands.sort(key=lambda c: -c["_score"])
    return cands


def _take(cands: list[dict], picked: list[dict], limit: int, used_q: set) -> None:
    for c in cands:
        if len(picked) >= limit:
            return
        if any(p["text"] == c["text"] for p in picked):
            continue
        picked.append(dict(c))


def pick_entity_quotes(name: str, answers: list[dict], *, limit: int = 3) -> list[dict]:
    """Sentences that name a brand/product among the answers that mention it.

    Some product names are long ("루메나 무드등 SPACE S") and prose often uses
    only the first word; when the full name yields fewer than two sentences we
    add sentences with the first word of the name too."""
    seen: set = set()
    picked: list[dict] = []
    used_q: set = set()
    pat = name_pattern(name)
    cands = _entity_candidates(pat, answers, seen)
    # first pass: one per question
    for c in cands:
        if len(picked) >= limit:
            break
        if c["question"] in used_q:
            continue
        picked.append(dict(c))
        used_q.add(c["question"])
    _take(cands, picked, limit, used_q)
    if len(picked) < 2:
        head = re.sub(r"\s*\(.*?\)\s*", "", name).split(" ")[0].strip()
        if len(head) >= 2 and head != name.strip():
            hpat = name_pattern(head)
            hc = [c for c in _entity_candidates(hpat, answers, seen) if c["text"] not in {p["text"] for p in picked}]
            _take(hc, picked, limit, used_q)
    for p in picked:
        p.pop("_score", None)
    return picked
