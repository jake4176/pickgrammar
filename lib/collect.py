"""Collect GenRank answers and build the derived snapshot for 추천문법.

Run by GitHub Actions every Monday (after GenRank's Sunday measurement) or by
hand:

    GENRANK_API_KEY=... python3 lib/collect.py
    GENRANK_API_KEY=... python3 lib/collect.py --cache-dir ../genrank-contest/build/raw --refresh

Only derived facts are written to data/snapshot/ (counts, short quotes,
citation totals, entity sentences). The API key never leaves the env.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import genrank  # noqa: E402
import insights as ins  # noqa: E402
import keywords as kw  # noqa: E402

TYPE_LABEL = {
    "portal": "포털",
    "social": "소셜",
    "community": "커뮤니티",
    "directory": "디렉터리",
    "shopping": "쇼핑",
    "media": "미디어",
    "reference": "레퍼런스",
    "public": "공공",
    "other": "기타",
}

GENRANK = "https://www.genrank.com/ko-kr"


def now_kst() -> str:
    kst = dt.timezone(dt.timedelta(hours=9))
    return dt.datetime.now(kst).strftime("%Y-%m-%dT%H:%M:%S+09:00")


class Source:
    """Reads cached raw responses when present, otherwise calls the API and
    (optionally) writes the raw response to the cache directory."""

    def __init__(self, cache_dir: Path | None, refresh: bool):
        self.cache_dir = cache_dir
        self.refresh = refresh
        self.calls = 0

    def _path(self, name: str) -> Path | None:
        if not self.cache_dir:
            return None
        return self.cache_dir / name

    def get(self, path: str, params: dict | None = None, *, cache_name: str | None = None) -> dict:
        if cache_name:
            p = self._path(cache_name)
            if p and p.exists() and not self.refresh:
                return json.loads(p.read_text(encoding="utf-8"))
        data = genrank.get(path, params)
        self.calls += 1
        p = self._path(cache_name) if cache_name else None
        if p:
            genrank.save_json(p, data)
        return data

    def get_optional(self, path: str, params: dict | None, *, cache_name: str) -> dict | None:
        """For previous-week reads: a 404 (question not measured that week) is
        a normal answer, not an error."""
        p = self._path(cache_name)
        if p and p.exists() and not self.refresh:
            d = json.loads(p.read_text(encoding="utf-8"))
            return None if "error" in d else d
        try:
            data = genrank.get(path, params)
            self.calls += 1
            if p:
                genrank.save_json(p, data)
            return data
        except RuntimeError as e:
            if "404" in str(e):
                if p:
                    genrank.save_json(p, {"error": "404 not measured that week"})
                return None
            raise


def load_lexicon(key: str) -> dict:
    p = HERE / "lexicons" / f"{key}.json"
    return json.loads(p.read_text(encoding="utf-8"))


def _answers_of(result: dict) -> list[dict]:
    """[{ai, text}] for the ok answers of one question result."""
    out = []
    for i, r in enumerate(result.get("responses") or [], 1):
        if r.get("status") == "ok" and (r.get("response_text") or "").strip():
            out.append({"ai": i, "text": r["response_text"], "resp": r})
    return out


def build_category(key: str, src: Source, week: str, prev_week: str, ancestors_of: dict, label: str | None = None,
                   insight_sink: list | None = None) -> dict:
    lex = load_lexicon(key)
    qd = src.get(f"/categories/{key}/questions", {"limit": 200}, cache_name=f"questions_{key}.json")
    cat_meta = qd.get("category") or {}
    active = [q for q in qd.get("questions", []) if q.get("status") == "active"]
    slugs = [q["slug"] for q in active]
    bulk = src.get("/questions/results", {"slugs": ",".join(slugs)}, cache_name=f"bulk_{key}.json")
    results = {r["question"]["slug"]: r for r in bulk.get("results", [])}
    cit = src.get(f"/categories/{key}/citations", {"limit": 30, "urls": 0}, cache_name=f"citations_{key}.json")

    questions_out = []
    corpus = []          # [{"qslug","qtext","ai","text"}]
    prev_corpus = []     # same, but only for questions that have a previous week
    prev_questions = set()
    week_start = bulk.get("results", [{}])[0].get("week_start") if bulk.get("results") else None

    for q in active:
        slug = q["slug"]
        res = results.get(slug)
        if not res:
            questions_out.append(
                {"slug": slug, "text": q["text"], "intent": q.get("intent"), "weeks_measured": q.get("weeks_measured"),
                 "answer_count": 0, "chars": 0, "measured": False, "terms": [], "highlights": [], "entities": []}
            )
            continue
        ans = _answers_of(res)
        for a in ans:
            corpus.append({"qslug": slug, "qtext": q["text"], "ai": a["ai"], "text": a["text"]})
        questions_out.append(
            {
                "slug": slug,
                "text": q["text"],
                "intent": q.get("intent"),
                "weeks_measured": q.get("weeks_measured"),
                "measured": True,
                "answer_count": len(ans),
                "chars": sum(len(r["response_text"]) for r in res.get("responses") or [] if r.get("status") == "ok"),
                "terms": [],
                "highlights": [],
                "entities": [],
                "prev_measured": False,
            }
        )
        # previous week (single question route only; bulk has no week parameter)
        pd = src.get_optional(f"/questions/{slug}/results", {"week": prev_week}, cache_name=f"prev/{slug}.json")
        if pd and pd.get("week_start") == prev_week:
            pans = [a for a in _answers_of(pd)]
            if pans:
                prev_questions.add(slug)
                for a in pans:
                    prev_corpus.append({"qslug": slug, "qtext": q["text"], "ai": a["ai"], "text": a["text"]})
                questions_out[-1]["prev_measured"] = True

    q_by_slug = {q["slug"]: q for q in questions_out}

    # ---- criteria words -------------------------------------------------
    terms_out = []
    for entry in lex["terms"]:
        term, forms = entry["term"], entry["forms"]
        pat = kw.term_pattern(forms)
        ans_hit, mentions, qset = 0, 0, set()
        for a in corpus:
            n = kw.count_mentions(kw.clean_text(a["text"]), pat)
            if n:
                ans_hit += 1
                mentions += n
                qset.add(a["qslug"])
        p_ans, p_ment = 0, 0
        for a in prev_corpus:
            n = kw.count_mentions(kw.clean_text(a["text"]), pat)
            if n:
                p_ans += 1
                p_ment += n
        quotes = kw.pick_quotes(forms, corpus, limit=3)
        prev_avail = len(prev_corpus) > 0
        t = {
            "term": term,
            "slug": kw.slugify(term),
            "def": entry.get("def", ""),
            "forms": forms,
            "template": entry.get("template", ""),
            "answers": ans_hit,
            "mentions": mentions,
            "questions": len(qset),
            "prev_answers": p_ans if prev_avail else None,
            "prev_mentions": p_ment if prev_avail else None,
            "delta": (ans_hit - p_ans) if prev_avail else None,
            "quotes": quotes,
        }
        terms_out.append(t)
        # per-question term hit
        for slug in qset:
            sub = [a for a in corpus if a["qslug"] == slug]
            hits = sum(1 for a in sub if kw.count_mentions(kw.clean_text(a["text"]), pat))
            mts = sum(kw.count_mentions(kw.clean_text(a["text"]), pat) for a in sub)
            q_by_slug[slug]["terms"].append({"term": term, "slug": t["slug"], "answers": hits, "mentions": mts})

    terms_out.sort(key=lambda t: (-t["answers"], -t["mentions"], t["term"]))
    for q in questions_out:
        q["terms"].sort(key=lambda x: (-x["answers"], -x["mentions"]))

    # ---- per-question highlights ---------------------------------------
    term_pats = [(t["term"], t["slug"], kw.term_pattern(t["forms"])) for t in terms_out]
    for slug, q in q_by_slug.items():
        sub = [a for a in corpus if a["qslug"] == slug]
        best_per_answer = []
        for a in sub:
            best = None
            for s in kw.split_sentences(a["text"]):
                sc = kw.sentence_score(s)
                if sc < 0:
                    continue
                found = [(term, tslug) for term, tslug, pat in term_pats if pat.search(s)]
                if not found:
                    continue
                sc2 = sc + min(len(found), 3) * 1.5 - abs(len(s) - 70) / 40.0
                if best is None or sc2 > best[0]:
                    best = (sc2, {"text": s, "term": found[0][0], "slug": found[0][1]})
            if best:
                best_per_answer.append(best)
        best_per_answer.sort(key=lambda x: -x[0])
        picks, used_terms = [], set()
        for sc, item in best_per_answer:
            if item["term"] in used_terms:
                continue
            picks.append(item)
            used_terms.add(item["term"])
            if len(picks) >= 4:
                break
        for sc, item in best_per_answer:
            if len(picks) >= 4:
                break
            if item not in picks:
                picks.append(item)
        q["highlights"] = picks

    # ---- entities (brand / product pages) -------------------------------
    ent_answers: dict[str, set] = {}
    ent_name: dict[str, str] = {}
    ent_slug: dict[str, str] = {}
    ent_qs: dict[str, set] = {}
    for qslug, res in results.items():
        for i, r in enumerate(res.get("responses") or [], 1):
            for e in r.get("entities") or []:
                eid = e.get("id") or e.get("slug")
                ent_answers.setdefault(eid, set()).add((qslug, i))
                ent_name[eid] = e.get("name") or ""
                ent_slug[eid] = e.get("slug") or eid
                ent_qs.setdefault(eid, set()).add(qslug)

    ranked = sorted(ent_answers.items(), key=lambda kv: (-len(kv[1]), ent_name[kv[0]]))
    entities_out = []
    for eid, hits in ranked:
        if len(entities_out) >= 15:
            break
        if len(hits) < 2:
            continue
        name = ent_name[eid]
        tagged = [a for a in corpus if (a["qslug"], a["ai"]) in hits]
        quotes = kw.pick_entity_quotes(name, tagged, limit=3)
        if not quotes:  # name spelled differently in prose (e.g. brackets) — retry on the full corpus
            quotes = kw.pick_entity_quotes(name, corpus, limit=2)
        if not quotes:
            continue
        entities_out.append(
            {
                "slug": ent_slug[eid],
                "name": name,
                "genrank_url": f"{GENRANK}/e/{ent_slug[eid]}",
                "quotes": quotes,
                "named_questions": sorted(ent_qs.get(eid, [])),
            }
        )

    for q in questions_out:
        q["entities"] = sorted(
            {e["slug"]: e["name"] for e in entities_out if q["slug"] in e["named_questions"]}.items()
        )
        q["entities"] = [{"slug": s, "name": n} for s, n in q["entities"]]

    # ---- citations ------------------------------------------------------
    answers = cit.get("answers") or []
    cit_answers = sum(a.get("answers") or 0 for a in answers)
    cit_cited = sum(a.get("cited_answers") or 0 for a in answers)
    types = []
    for t in cit.get("types") or []:
        resp = sum((m.get("responses") or 0) for m in t.get("by_model") or [])
        if resp:
            types.append({"type": t["type"], "label": TYPE_LABEL.get(t["type"], t["type"]), "answers": resp})
    types.sort(key=lambda x: (-x["answers"], x["label"]))
    domains = []
    for d in cit.get("domains") or []:
        domains.append(
            {
                "domain": d["domain"],
                "type": d.get("type"),
                "label": TYPE_LABEL.get(d.get("type"), d.get("type")),
                "answers": d.get("responses") or 0,
                "questions": d.get("questions") or 0,
            }
        )
    domains = [d for d in domains if d["answers"] > 0][:12]

    # ---- weekly change lines -------------------------------------------
    prev_avail = len(prev_corpus) > 0
    risers, fallers, new_terms = [], [], []
    if prev_avail:
        for t in terms_out:
            if t["delta"] is None:
                continue
            if t["delta"] > 0:
                risers.append({"term": t["term"], "slug": t["slug"], "delta": t["delta"], "answers": t["answers"], "prev": t["prev_answers"]})
            elif t["delta"] < 0:
                fallers.append({"term": t["term"], "slug": t["slug"], "delta": t["delta"], "answers": t["answers"], "prev": t["prev_answers"]})
            if t["prev_answers"] == 0 and t["answers"] >= 3:
                new_terms.append({"term": t["term"], "slug": t["slug"], "answers": t["answers"]})
        risers.sort(key=lambda x: (-x["delta"], x["term"]))
        fallers.sort(key=lambda x: (x["delta"], x["term"]))

    ancestors = ancestors_of.get(key, [])
    snap = {
        "meta": {
            "source": "GenRank.com",
            "genrank_url": f"{GENRANK}/c/{key}",
            "week_start": week_start or week,
            "prev_week_start": prev_week,
            "methodology_version": bulk.get("results", [{}])[0].get("methodology_version") if bulk.get("results") else None,
            "fetched_at": now_kst(),
        },
        "category": {
            "key": key,
            "name_ko": cat_meta.get("name_ko") or key,
            "label": label or cat_meta.get("name_ko") or key,
            "level": cat_meta.get("level"),
            "parent_key": cat_meta.get("parent_key"),
            "ancestors": ancestors,
        },
        "question_count": len([q for q in questions_out if q.get("measured")]),
        "answer_count": len(corpus),
        "answer_chars": sum(len(a["text"]) for a in corpus),
        "prev_answer_count": len(prev_corpus),
        "prev_question_count": len(prev_questions),
        "terms": terms_out,
        "questions": questions_out,
        "entities": entities_out,
        "citations": {
            "week_start": cit.get("week_start"),
            "answers": cit_answers,
            "cited_answers": cit_cited,
            "types": types,
            "domains": domains,
        },
        "weekly": {"risers": risers[:4], "fallers": fallers[:3], "new_terms": new_terms},
        "brand_stats": {
            "named_brands": len(ent_answers),
            "single_question_brands": sum(1 for qs in ent_qs.values() if len(qs) == 1),
        },
    }
    if insight_sink is not None:
        insight_sink.append(
            {
                "key": key,
                "label": snap["category"]["label"],
                "genrank_url": snap["meta"]["genrank_url"],
                "results": results,
                "questions": [{"slug": q["slug"], "text": q["text"]} for q in questions_out],
                "terms": terms_out,
                "answer_count": snap["answer_count"],
                "question_count": snap["question_count"],
            }
        )
    return snap


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache-dir", default=os.environ.get("GENRANK_CACHE_DIR"))
    ap.add_argument("--refresh", action="store_true", help="ignore cached raw responses")
    ap.add_argument("--snapshot-dir", default=str(ROOT / "data" / "snapshot"))
    ap.add_argument("--categories-file", default=str(HERE / "categories.json"))
    args = ap.parse_args()

    src = Source(Path(args.cache_dir) if args.cache_dir else None, args.refresh)
    cat_cfg = json.loads(Path(args.categories_file).read_text(encoding="utf-8"))
    keys = [c["key"] for c in cat_cfg["categories"]]
    labels = {c["key"]: c.get("label") for c in cat_cfg["categories"]}

    runs = src.get("/runs", {"weeks": 4}, cache_name="runs.json")
    completed = [r for r in runs.get("runs", []) if r.get("scope") == "national" and r.get("language") == "ko" and r.get("status") == "completed"]
    weeks = sorted({r["week_start"] for r in completed}, reverse=True)
    if not weeks:
        raise SystemExit("no completed national ko run found in /runs")
    week = weeks[0]
    prev_week = weeks[1] if len(weeks) > 1 else None
    if not prev_week:
        wd = dt.date.fromisoformat(week) - dt.timedelta(days=7)
        prev_week = wd.isoformat()

    models = src.get("/models", {}, cache_name="models.json")
    surface_count = len(models.get("models") or [])
    surfaces = [{"name": m.get("name"), "provider": m.get("provider")} for m in (models.get("models") or [])]

    tree = src.get("/categories", {"limit": 1000}, cache_name="categories_all.json")
    by_key = {c["key"]: c for c in tree.get("categories", [])}
    ancestors_of = {}
    for k in keys:
        chain, cur = [], by_key.get(k, {})
        pk = cur.get("parent_key")
        while pk and pk in by_key:
            chain.append({"key": pk, "name": by_key[pk].get("name_ko") or pk})
            pk = by_key[pk].get("parent_key")
        ancestors_of[k] = list(reversed(chain))

    snap_dir = Path(args.snapshot_dir)
    (snap_dir / "categories").mkdir(parents=True, exist_ok=True)

    manifest_cats = []
    insight_inputs: list = []
    for k in keys:
        snap = build_category(k, src, week, prev_week, ancestors_of, labels.get(k), insight_sink=insight_inputs)
        genrank.save_json(snap_dir / "categories" / f"{k}.json", snap)
        top_terms = snap["terms"][:3]
        riser = snap["weekly"]["risers"][0] if snap["weekly"]["risers"] else None
        manifest_cats.append(
            {
                "key": k,
                "name": snap["category"]["label"],
                "name_full": snap["category"]["name_ko"],
                "ancestors": snap["category"]["ancestors"],
                "question_count": snap["question_count"],
                "answer_count": snap["answer_count"],
                "answer_chars": snap["answer_chars"],
                "term_count": len(snap["terms"]),
                "term_answers_total": sum(t["answers"] for t in snap["terms"]),
                "top_terms": [{"term": t["term"], "slug": t["slug"], "answers": t["answers"]} for t in top_terms],
                "riser": riser,
                "new_terms": snap["weekly"]["new_terms"][:3],
                "entity_count": len(snap["entities"]),
                "week_start": snap["meta"]["week_start"],
            }
        )
        print(
            f"{k}: Q{snap['question_count']} A{snap['answer_count']} terms{len(snap['terms'])} entities{len(snap['entities'])} prevA{snap['prev_answer_count']}"
        )

    manifest = {
        "generated_at": now_kst(),
        "week_start": week,
        "prev_week_start": prev_week,
        "surface_count": surface_count,
        "surfaces": surfaces,
        "api_version": "v2",
        "methodology_version": completed[0].get("methodology_version") if completed else None,
        "source": "GenRank.com",
        "categories": manifest_cats,
        "totals": {
            "question_count": sum(c["question_count"] for c in manifest_cats),
            "answer_count": sum(c["answer_count"] for c in manifest_cats),
            "answer_chars": sum(c["answer_chars"] for c in manifest_cats),
            "term_count": sum(c["term_count"] for c in manifest_cats),
        },
    }
    genrank.save_json(snap_dir / "manifest.json", manifest)
    # Cross-surface findings (only computable while the raw answers are in hand)
    models_list = models.get("models") or []
    insights_data = ins.build_insights(insight_inputs, models_list, week, prev_week)
    insights_data["generated_at"] = now_kst()
    genrank.save_json(snap_dir / "insights.json", insights_data)
    print(f"insights: {len(insights_data.get('findings', []))} findings · {len(insights_data.get('extras', []))} extras")
    print(f"week {week} (prev {prev_week}) · {src.calls} API calls")


if __name__ == "__main__":
    main()
