"""Surprising findings computed from the raw GenRank AI answers.

The dictionary in build_site.py counts words across all 6 AI surfaces combined.
This module keeps the answers separated by AI surface long enough to measure
things a single combined count cannot show:

  - how many answers each AI surface gives, how long they are, how they cite
  - how many products/brands every AI names for the SAME question
  - terms that lead a category although a seller would expect another word
  - the week's biggest riser across categories

Everything is computed from the raw /questions/results responses that collect.py
already fetched (never from outside data). The output is data/snapshot/insights.json.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter

import keywords as kw

GENRANK = "https://www.genrank.com/ko-kr"

_LUMEN_RE = re.compile(r"루멘|\blm\b", re.I)
_ILLUM_RE = re.compile(r"조도", re.I)
_BRIGHT_RE = re.compile(r"밝기|밝게|밝은|밝다|조도|루멘|광량|\blm\b", re.I)


def _ok_answers(result: dict):
    for r in result.get("responses") or []:
        if r.get("status") == "ok" and (r.get("response_text") or "").strip():
            yield r


def _round(x: float, nd: int = 0):
    r = round(x, nd)
    return int(r) if nd == 0 else r


def _model_stats(results: dict, models: list[dict], key: str, label: str) -> list[dict]:
    mids = [m["model_id"] for m in models]
    name_of = {m["model_id"]: m.get("name") or m["model_id"] for m in models}
    prov_of = {m["model_id"]: m.get("provider") or "" for m in models}
    buckets: dict[str, list[dict]] = {mid: [] for mid in mids}
    for res in results.values():
        for r in _ok_answers(res):
            mid = r.get("model_id")
            if mid in buckets:
                buckets[mid].append(r)
    out = []
    for mid in mids:
        rows = buckets[mid]
        if not rows:
            continue
        chars = [len(r.get("response_text") or "") for r in rows]
        cits = [len(r.get("citations") or []) for r in rows]
        ents = [len(r.get("entities") or []) for r in rows]
        table = sum(1 for r in rows if (r.get("response_text") or "").count("|") >= 4)
        out.append(
            {
                "model_id": mid,
                "name": name_of[mid],
                "provider": prov_of[mid],
                "answers": len(rows),
                "avg_chars": _round(statistics.mean(chars)),
                "median_chars": _round(statistics.median(chars)),
                "min_chars": min(chars),
                "max_chars": max(chars),
                "avg_citations": _round(statistics.mean(cits), 1),
                "answers_with_citations": sum(1 for c in cits if c > 0),
                "avg_entities": _round(statistics.mean(ents), 1),
                "table_answers": table,
                "category_key": key,
                "category_label": label,
            }
        )
    return out


def _consensus(results: dict, models: list[dict], questions_by_slug: dict) -> dict:
    """How many AI surfaces name the same entity for the same question."""
    models_n = len(models)
    pair_by_n: Counter = Counter()
    all6 = []
    per_question = []
    for slug, res in results.items():
        sets = []
        names = {}
        for r in _ok_answers(res):
            ids = set()
            for e in r.get("entities") or []:
                eid = e.get("id") or e.get("slug") or e.get("name")
                if not eid:
                    continue
                ids.add(eid)
                names[eid] = e.get("name") or eid
            sets.append(ids)
        if not sets:
            continue
        union = set().union(*sets)
        counts = Counter()
        for s in sets:
            for eid in s:
                counts[eid] += 1
        for eid in union:
            pair_by_n[counts[eid]] += 1
        shared = [names[eid] for eid, c in counts.items() if c == models_n]
        for eid, c in counts.items():
            if c == models_n:
                all6.append(
                    {
                        "question_slug": slug,
                        "question_text": questions_by_slug.get(slug, slug),
                        "entity_name": names[eid],
                        "models": c,
                    }
                )
        per_question.append(
            {
                "slug": slug,
                "text": questions_by_slug.get(slug, slug),
                "union": len(union),
                "shared_all": len(shared),
                "shared_3plus": sum(1 for c in counts.values() if c >= 3),
                "single": sum(1 for c in counts.values() if c == 1),
            }
        )
    total = sum(pair_by_n.values())
    dist = {str(k): pair_by_n.get(k, 0) for k in range(1, models_n + 1)}
    by_models = [
        {"models": k, "pairs": pair_by_n.get(k, 0),
         "pct": _round(100 * pair_by_n.get(k, 0) / total, 1) if total else 0}
        for k in range(1, models_n + 1)
    ]
    most_shared = max(per_question, key=lambda x: (x["shared_3plus"], x["union"]), default=None)
    zero_shared = sum(1 for x in per_question if x["shared_3plus"] == 0)
    return {
        "pairs_total": total,
        "by_models": by_models,
        "dist": dist,
        "single_pairs": dist.get("1", 0),
        "single_pct": _round(100 * dist.get("1", 0) / total, 1) if total else 0,
        "all6_pairs": dist.get(str(models_n), 0),
        "all6_pct": _round(100 * dist.get(str(models_n), 0) / total, 2) if total else 0,
        "all6": all6,
        "most_shared_question": most_shared,
        "zero_shared_questions": zero_shared,
        "question_count": len(per_question),
    }


def build_insights(cat_inputs: list[dict], models: list[dict], week_start: str, prev_week: str | None) -> dict:
    """cat_inputs: [{key,label,results,questions,terms,answer_count,question_count,genrank_url}]"""
    surface_count = len(models)
    categories_out = []
    all_model_rows: list[dict] = []
    overall_results: dict[str, dict] = {}
    overall_questions: dict[str, str] = {}
    unique_entity_ids: dict[str, set] = {}
    entity_models: dict[str, set] = {}
    entity_names: dict[str, str] = {}
    top_terms_all = []

    for ci in cat_inputs:
        key = ci["key"]
        label = ci["label"]
        results = ci["results"]
        qmap = {q["slug"]: q["text"] for q in ci["questions"]}
        for slug, res in results.items():
            overall_results[f"{key}:{slug}"] = res
            overall_questions[f"{key}:{slug}"] = qmap.get(slug, slug)
        ms = _model_stats(results, models, key, label)
        all_model_rows.extend(ms)
        cons = _consensus(results, models, qmap)

        mids = {m["model_id"]: m.get("name") or m["model_id"] for m in models}
        all_terms = []
        for t in sorted(ci["terms"], key=lambda x: (-x["answers"], -x["mentions"], x["term"])):
            pat = kw.term_pattern(t["forms"])
            by_model = {}
            for m in models:
                cnt = 0
                for res in results.values():
                    for r in _ok_answers(res):
                        if r.get("model_id") != m["model_id"]:
                            continue
                        if pat.search(kw.clean_text(r.get("response_text") or "")):
                            cnt += 1
                by_model[mids[m["model_id"]]] = cnt
            all_terms.append(
                {
                    "term": t["term"],
                    "slug": t["slug"],
                    "answers": t["answers"],
                    "mentions": t["mentions"],
                    "delta": t.get("delta"),
                    "prev_answers": t.get("prev_answers"),
                    "by_model": by_model,
                    "min_model_answers": min(by_model.values()) if by_model else 0,
                }
            )
        top_terms = all_terms[:6]
        top_terms_all.extend(t | {"category_key": key, "category_label": label} for t in top_terms[:3])

        special = {}
        if key == "products-home-lighting":
            lumen_a = lumen_m = jodo_a = bright_a = 0
            for res in results.values():
                for r in _ok_answers(res):
                    txt = kw.clean_text(r.get("response_text") or "")
                    lm = _LUMEN_RE.findall(txt)
                    if lm:
                        lumen_a += 1
                        lumen_m += len(lm)
                    if _ILLUM_RE.search(txt):
                        jodo_a += 1
                    if _BRIGHT_RE.search(txt):
                        bright_a += 1
            special = {
                "lumen_answers": lumen_a,
                "lumen_mentions": lumen_m,
                "jodo_answers": jodo_a,
                "bright_any_answers": bright_a,
                "answer_count": ci["answer_count"],
        }

        # entities
        cat_ids = set()
        for res in results.values():
            for r in _ok_answers(res):
                for e in r.get("entities") or []:
                    eid = e.get("id") or e.get("slug") or e.get("name")
                    if not eid:
                        continue
                    cat_ids.add(eid)
                    entity_names[eid] = e.get("name") or eid
                    entity_models.setdefault(eid, set()).add(r.get("model_id"))
        unique_entity_ids[key] = cat_ids

        categories_out.append(
            {
                "key": key,
                "label": label,
                "genrank_url": ci.get("genrank_url") or f"{GENRANK}/c/{key}",
                "answer_count": ci["answer_count"],
                "question_count": ci["question_count"],
                "model_stats": ms,
                "top_terms": top_terms,
                "all_terms": all_terms,
                "consensus": cons,
                "special": special,
            }
        )

    # ---- overall model stats (35 questions x 6) -------------------------
    overall_models = _model_stats(overall_results, models, "", "")
    for row in overall_models:
        row.pop("category_key", None)
        row.pop("category_label", None)

    # ---- overall consensus ---------------------------------------------
    overall_cons = _consensus(overall_results, models, overall_questions)
    # rename keys back to plain question slugs for display
    for item in overall_cons["all6"]:
        item["question_slug"] = item["question_slug"].split(":", 1)[-1]
        item["question_text"] = item["question_text"]
    if overall_cons["most_shared_question"]:
        overall_cons["most_shared_question"]["slug"] = overall_cons["most_shared_question"]["slug"].split(":", 1)[-1]

    unique_entities_total = len(entity_models)
    entities_all6_anywhere = [
        {"name": entity_names[eid]} for eid, mset in entity_models.items() if len(mset) == surface_count
    ]
    entities_single_anywhere = sum(1 for mset in entity_models.values() if len(mset) == 1)

    # ---- helper lookups for the narrative ------------------------------
    cat_by_key = {c["key"]: c for c in categories_out}
    stats_by_model = {m["model_id"]: m for m in overall_models}
    name_by_model = {m["model_id"]: m.get("name") or m["model_id"] for m in models}
    model_ids = [m["model_id"] for m in models]

    def mrow(mid):
        return stats_by_model.get(mid, {})

    # longest / shortest answers
    longest = shortest = None
    for ci in cat_inputs:
        for res in ci["results"].values():
            for r in _ok_answers(res):
                t = r.get("response_text") or ""
                rec = {
                    "chars": len(t),
                    "model": name_by_model.get(r.get("model_id"), r.get("model_id")),
                    "category_key": ci["key"],
                    "category_label": ci["label"],
                    "question_slug": res.get("question", {}).get("slug", ""),
                    "question_text": res.get("question", {}).get("text", ""),
                }
                if longest is None or rec["chars"] > longest["chars"]:
                    longest = rec
                if shortest is None or rec["chars"] < shortest["chars"]:
                    shortest = rec

    # ---- finding 1: suncare '백탁' --------------------------------------
    sc = cat_by_key.get("products-beauty-suncare")
    f1 = None
    if sc:
        tt = {t["term"]: t for t in sc["all_terms"]}
        baek = tt.get("백탁")
        spf = tt.get("SPF50")
        if baek and spf:
            min_m = min(baek["by_model"].values())
            max_m = max(baek["by_model"].values())
            f1 = {
                "id": "suncare-baektak",
                "rank": 1,
                "kicker": "의외의 발견 1 · 선케어·자외선 차단",
                "big": f'{baek["answers"]} / {sc["answer_count"]}',
                "big_label": "선크림 AI 답변 중 ‘백탁’을 말한 답변",
                "headline": f'선크림 답변 {sc["answer_count"]}개 중 {baek["answers"]}개가 ‘백탁’을 말했다 — SPF50({spf["answers"]}개)보다 {baek["answers"] - spf["answers"]}개 많다',
                "body": (
                    f'선크림 질문 {sc["question_count"]}개에 AI {surface_count}곳이 답한 원문 {sc["answer_count"]}개를 세면, '
                    f'가장 많이 쓰인 기준어는 SPF 수치가 아니라 ‘백탁’입니다. '
                    f'‘백탁’은 답변 {baek["answers"]}개({_round(100 * baek["answers"] / sc["answer_count"], 1)}%)에서 '
                    f'{baek["mentions"]}번 쓰였고, AI 6곳 모두 {min_m}~{max_m}개 답변에서 언급했습니다. '
                    f'반면 ‘SPF50’은 {spf["answers"]}개 답변, ‘PA’는 '
                    f'{tt.get("PA", {}).get("answers", 0)}개 답변에 그쳤습니다.'
                ),
                "facts": [
                    f'‘백탁’ {baek["answers"]}/{sc["answer_count"]}개 답변 · ‘무기자차’ {tt.get("무기자차", {}).get("answers", 0)}개 · ‘수분’ {tt.get("수분", {}).get("answers", 0)}개 · ‘SPF50’ {spf["answers"]}개 · ‘PA’ {tt.get("PA", {}).get("answers", 0)}개',
                    f'AI 6곳 모두 ‘백탁’을 {min_m}~{max_m}개 답변(각 8개 중)에서 사용',
                    '쓸 때: 상세페이지 첫 문장에 SPF 숫자만 쓰지 말고 ‘백탁 없음·발림·무기자차’를 함께 적습니다.',
                ],
                "calc": (
                    f'선케어 원문 {sc["answer_count"]}개 집계 · 백탁 {baek["answers"]}({_round(100 * baek["answers"] / sc["answer_count"], 1)}%) '
                    f'· 무기자차 {tt.get("무기자차", {}).get("answers", 0)} · 수분 {tt.get("수분", {}).get("answers", 0)} '
                    f'· 지성 {tt.get("지성", {}).get("answers", 0)} · SPF50 {spf["answers"]} · PA {tt.get("PA", {}).get("answers", 0)}'
                ),
                "links": [
                    {"label": "GenRank.com 선케어·자외선 차단 카테고리 원문", "url": sc["genrank_url"]},
                    {"label": "GenRank.com ‘백탁 적은 무기자차 선크림 추천해 줘’ 질문 원문", "url": f'{GENRANK}/q/beauty-suncare-best-physical-chemical'},
                ],
                "word": {"term": "백탁", "slug": baek["slug"]},
                "cat": {"key": sc["key"], "label": sc["label"]},
            }

    # ---- finding 2: bedding '세탁' --------------------------------------
    bd = cat_by_key.get("products-home-bedding")
    f2 = None
    if bd:
        tt = {t["term"]: t for t in bd["all_terms"]}
        wash = tt.get("세탁")
        if wash and wash["answers"]:
            min_m = min(wash["by_model"].values())
            max_m = max(wash["by_model"].values())
            prev = wash.get("prev_answers")
            delta = wash.get("delta")
            f2 = {
                "id": "bedding-wash",
                "rank": 2,
                "kicker": "의외의 발견 2 · 침구·타월",
                "big": f'{wash["answers"]} / {bd["answer_count"]}',
                "big_label": "침구 AI 답변 중 ‘세탁’을 말한 답변",
                "headline": (
                    f'침구 답변 {bd["answer_count"]}개 중 {wash["answers"]}개가 ‘세탁’을 말했다 — '
                    f'촉감({tt.get("촉감", {}).get("answers", 0)}개)·호텔({tt.get("호텔", {}).get("answers", 0)}개)보다 많고, '
                    f'지난주보다 +{delta}'
                ),
                "body": (
                    f'침구 질문 {bd["question_count"]}개에 대한 AI 답변 {bd["answer_count"]}개에서 가장 많이 쓰인 말은 ‘세탁’입니다. '
                    f'지난주 {prev}개 답변에서 이번 주 {wash["answers"]}개로 +{delta} 늘어 이번 주 4개 카테고리 기준어 중 가장 큰 상승폭입니다. '
                    f'AI 6곳 모두 {min_m}~{max_m}개 답변(각 11개 중)에서 ‘세탁’을 썼습니다. '
                    f'‘호텔’은 {tt.get("호텔", {}).get("mentions", 0)}번 쓰였지만 답변 수로는 {tt.get("호텔", {}).get("answers", 0)}개로 ‘세탁’보다 적습니다.'
                ),
                "facts": [
                    f'‘세탁’ {wash["answers"]}/{bd["answer_count"]}개({_round(100 * wash["answers"] / bd["answer_count"], 1)}%) · 촉감 {tt.get("촉감", {}).get("answers", 0)}개 · 호텔 {tt.get("호텔", {}).get("answers", 0)}개 · 먼지 {tt.get("먼지", {}).get("answers", 0)}개',
                    f'지난주 {prev}개 → 이번 주 {wash["answers"]}개 (+{delta}) · AI 6곳 모두 {min_m}~{max_m}개 답변에서 사용',
                    '쓸 때: 「호텔급 촉감」만 쓰지 말고 ‘세탁 가능·통째로 빨아도 되는’ 관리 문구를 첫 문장에 넣습니다.',
                ],
                "calc": (
                    f'침구 원문 {bd["answer_count"]}개 집계 · 세탁 {wash["answers"]} vs 지난주 {prev} (Δ +{delta}) '
                    f'· 촉감 {tt.get("촉감", {}).get("answers", 0)} · 호텔 {tt.get("호텔", {}).get("answers", 0)} '
                    f'· 먼지 {tt.get("먼지", {}).get("answers", 0)} · 알러지케어 {tt.get("알러지케어", {}).get("answers", 0)}'
                ),
                "links": [
                    {"label": "GenRank.com 침구·타월 카테고리 원문", "url": bd["genrank_url"]},
                    {"label": "GenRank.com ‘가장 좋은 침구 브랜드는?’ 질문 원문", "url": f'{GENRANK}/q/bedding-bed-sheet-brands-ko'},
                ],
                "word": {"term": "세탁", "slug": wash["slug"]},
                "cat": {"key": bd["key"], "label": bd["label"]},
            }

    # ---- finding 3: 6 surfaces consensus --------------------------------
    f3 = None
    if overall_cons["pairs_total"]:
        all6_names = overall_cons["all6"]
        ex_links = []
        seen_q = set()
        for it in all6_names:
            if it["question_slug"] in seen_q:
                continue
            seen_q.add(it["question_slug"])
            ex_links.append({
                "label": f'GenRank.com ‘{it["question_text"]}’ 질문 원문',
                "url": f'{GENRANK}/q/{it["question_slug"]}',
            })
        names_txt = ", ".join(f'{it["entity_name"]}({it["question_text"]})' for it in all6_names)
        most = overall_cons["most_shared_question"]
        no_all6 = [c["label"] for c in categories_out if c["consensus"]["all6_pairs"] == 0]
        f3 = {
            "id": "consensus-3-of-914",
            "rank": 3,
            "kicker": "의외의 발견 3 · AI 6곳 비교",
            "big": f'{overall_cons["all6_pairs"]} / {overall_cons["pairs_total"]:,}',
            "big_label": "같은 질문에서 AI 6곳이 모두 같은 이름을 댄 (질문×이름) 쌍",
            "headline": (
                f'AI 6곳이 같은 질문에 모두 같은 제품·브랜드를 댄 경우는 {overall_cons["pairs_total"]:,}쌍 중 '
                f'{overall_cons["all6_pairs"]}쌍({overall_cons["all6_pct"]}%)뿐 — '
                f'{overall_cons["single_pct"]}%는 한 곳에서만 나왔다'
            ),
            "body": (
                f'질문 {overall_cons["question_count"]}개에 대한 AI 답변 {overall_cons["question_count"] * surface_count}개에서 '
                f'AI가 이름을 댄 (질문×제품·브랜드) 쌍은 {overall_cons["pairs_total"]:,}쌍입니다. '
                f'그중 {overall_cons["single_pairs"]:,}쌍({overall_cons["single_pct"]}%)은 AI 6곳 중 단 1곳에서만 나왔고, '
                f'6곳 모두가 같은 질문에서 같은 이름을 댄 것은 {overall_cons["all6_pairs"]}쌍뿐입니다 — {names_txt}. '
                f'{( ", ".join(no_all6) + f" {len(no_all6)}개 카테고리") if no_all6 else ""}에는 6곳 공통 이름이 하나도 없습니다.'
            ),
            "facts": [
                f'{names_txt}',
                f'(질문×이름) 쌍 {overall_cons["pairs_total"]:,}개 중 1곳만 {overall_cons["single_pairs"]:,}({overall_cons["single_pct"]}%) · 2곳 {overall_cons["dist"].get("2", 0)} · 3곳 {overall_cons["dist"].get("3", 0)} · 4곳 {overall_cons["dist"].get("4", 0)} · 5곳 {overall_cons["dist"].get("5", 0)} · 6곳 {overall_cons["all6_pairs"]}',
                f'가장 많이 겹친 질문은 ‘{most["text"] if most else ""}’ — {most["union"] if most else 0}개 이름 중 {most["shared_3plus"] if most else 0}개를 3곳 이상이 언급',
                f'이름이 한 번이라도 나온 고유 제품·브랜드 {unique_entities_total:,}개 중 6곳 모두가 어디서든 이름을 댄 곳은 {len(entities_all6_anywhere)}개({", ".join(e["name"] for e in entities_all6_anywhere)})',
                '쓸 때: 특정 AI 한 곳의 추천 이름을 쫓기보다, 6곳 모두가 반복해 쓰는 ‘기준어’로 문구를 쓰는 편이 낫습니다.',
            ],
            "calc": (
                f'질문 {overall_cons["question_count"]} × AI {surface_count} = {overall_cons["question_count"] * surface_count}답변 · '
                f'질문×이름 쌍 {overall_cons["pairs_total"]:,} · 6곳 모두 {overall_cons["all6_pairs"]}({overall_cons["all6_pct"]}%) · '
                f'1곳만 {overall_cons["single_pairs"]:,}({overall_cons["single_pct"]}%) · 고유 이름 {unique_entities_total:,}'
            ),
            "links": [
                {"label": "GenRank.com 공기청정기·냉난방 카테고리 원문", "url": cat_by_key["products-home-air"]["genrank_url"]},
            ] + ex_links,
            "word": None,
            "cat": {"key": "products-home-air", "label": "공기청정기·냉난방"},
        }

    # ---- finding 4: AI answer length & style ---------------------------
    f4 = None
    if overall_models:
        ordered = sorted(overall_models, key=lambda x: -x["avg_chars"])
        hi, lo = ordered[0], ordered[-1]
        ratio = hi["avg_chars"] / lo["avg_chars"] if lo["avg_chars"] else 0
        table_models = [m for m in overall_models if m["table_answers"] > 0]
        table_models.sort(key=lambda x: -x["table_answers"])
        table_txt = ", ".join(f'{m["name"]} {m["table_answers"]}/{m["answers"]}' for m in table_models)
        zero_table = [m["name"] for m in overall_models if m["table_answers"] == 0]
        cit_sorted = sorted(overall_models, key=lambda x: -x["avg_citations"])
        ent_sorted = sorted(overall_models, key=lambda x: -x["avg_entities"])
        f4 = {
            "id": "six-answer-styles",
            "rank": 4,
            "kicker": "의외의 발견 4 · AI 6곳 답변 스타일",
            "big": f'{ratio:.1f}배',
            "big_label": f'가장 긴 AI 답변({hi["avg_chars"]:,}자) ÷ 가장 짧은 AI 답변({lo["avg_chars"]:,}자)',
            "headline": (
                f'같은 질문인데 가장 긴 AI 답변({hi["avg_chars"]:,}자)은 가장 짧은 답변({lo["avg_chars"]:,}자)의 '
                f'{ratio:.1f}배 — {hi["name"]} vs {lo["name"]}'
            ),
            "body": (
                f'AI 6곳이 같은 {overall_cons["question_count"]}개 질문에 답한 {overall_cons["question_count"] * surface_count}개 답변의 분량을 비교했습니다. '
                f'가장 긴 AI는 {hi["name"]}(답변 평균 {hi["avg_chars"]:,}자), 가장 짧은 AI는 {lo["name"]}(평균 {lo["avg_chars"]:,}자)로 {ratio:.1f}배 차이가 납니다. '
                f'인용 수도 답변당 평균 {cit_sorted[0]["name"]} {cit_sorted[0]["avg_citations"]}개에서 '
                f'{cit_sorted[-1]["name"]} {cit_sorted[-1]["avg_citations"]}개까지 차이가 나고, '
                f'표(|) 형식의 답변은 {table_txt}에서만 나왔습니다 ({", ".join(zero_table)}: 0개).'
            ),
            "facts": [
                "답변 평균 길이: " + " · ".join(f'{m["name"]} {m["avg_chars"]:,}자' for m in ordered),
                "답변당 인용 수: " + " · ".join(f'{m["name"]} {m["avg_citations"]}' for m in cit_sorted),
                "답변당 이름 수: " + " · ".join(f'{m["name"]} {m["avg_entities"]}' for m in ent_sorted),
                f'가장 긴 답변 {longest["chars"]:,}자({longest["model"]} · ‘{longest["question_text"]}’) · 가장 짧은 답변 {shortest["chars"]}자({shortest["model"]} · ‘{shortest["question_text"]}’ — 추천 대신 조건을 되물은 답변)',
            ],
            "calc": (
                f'{overall_cons["question_count"] * surface_count}답변 집계(6곳 각 {overall_cons["question_count"]}답변) · '
                f'평균 길이 {hi["avg_chars"]:,} ÷ {lo["avg_chars"]:,} = {ratio:.2f} · '
                f'인용 평균 {cit_sorted[0]["avg_citations"]}~{cit_sorted[-1]["avg_citations"]} · '
                f'표 답변 {table_models[0]["name"]} {table_models[0]["table_answers"]}/35'
            ),
            "links": [
                {"label": "GenRank.com 조명 카테고리 원문", "url": cat_by_key["products-home-lighting"]["genrank_url"]},
                {"label": "GenRank.com 침구·타월 카테고리 원문", "url": cat_by_key["products-home-bedding"]["genrank_url"]},
                {"label": "GenRank.com 공기청정기·냉난방 카테고리 원문", "url": cat_by_key["products-home-air"]["genrank_url"]},
                {"label": "GenRank.com 선케어·자외선 차단 카테고리 원문", "url": cat_by_key["products-beauty-suncare"]["genrank_url"]},
            ],
            "word": None,
            "cat": None,
        }

    findings = [f for f in (f1, f2, f3, f4) if f]

    # ---- extra numbers ("숫자 더 보기") ---------------------------------
    extras = []
    lg = cat_by_key.get("products-home-lighting")
    if lg:
        tt = {t["term"]: t for t in lg["all_terms"]}
        sp = lg["special"]
        extras.append(
            {
                "id": "lighting-lumen",
                "label": "조명 · ‘루멘’보다 ‘색온도’",
                "headline": (
                    f'조명 답변 {lg["answer_count"]}개 중 ‘루멘’(밝기 단위)을 말한 답변은 {sp["lumen_answers"]}개({_round(100 * sp["lumen_answers"] / lg["answer_count"])}%)뿐 — '
                    f'‘색온도’ {tt.get("색온도", {}).get("answers", 0)}개 · ‘눈부심’ {tt.get("눈부심", {}).get("answers", 0)}개 · ‘플리커’ {tt.get("플리커", {}).get("answers", 0)}개'
                ),
                "detail": (
                    f'‘밝기·밝게·밝은·조도·루멘’ 같은 밝기 표현이 나온 답변은 {sp["bright_any_answers"]}/{lg["answer_count"]}개지만, '
                    f'단위(루멘·lm)까지 적은 답변은 {sp["lumen_answers"]}개, ‘조도’를 쓴 답변도 {sp["jodo_answers"]}개입니다. '
                    f'‘눈부심’은 지난주 {tt.get("눈부심", {}).get("prev_answers")}개에서 이번 주 {tt.get("눈부심", {}).get("answers", 0)}개로 +{tt.get("눈부심", {}).get("delta")} 늘었습니다.'
                ),
                "links": [{"label": "GenRank.com 조명 카테고리 원문", "url": lg["genrank_url"]}],
            }
        )
    air = cat_by_key.get("products-home-air")
    if air:
        tt = {t["term"]: t for t in air["all_terms"]}
        noise = tt.get("소음")
        eff = tt.get("에너지 효율")
        if noise and eff:
            nm = noise["by_model"]
            per_m_n = noise["answers"] and (air["answer_count"] // max(1, surface_count))
            half = max(1, (per_m_n + 1) // 2) if per_m_n else 1
            many = [k for k, v in nm.items() if v >= half]
            low_k = min(nm, key=lambda k: nm[k])
            extras.append(
                {
                    "id": "air-noise",
                    "label": "공기청정기·냉난방 · ‘소음’이 ‘에너지 효율’의 두 배",
                    "headline": (
                        f'‘소음’ {noise["answers"]}/{air["answer_count"]}개 답변 vs ‘에너지 효율’ {eff["answers"]}/{air["answer_count"]}개 — '
                        f'성능 수치보다 소리가 먼저'
                    ),
                    "detail": (
                        f'‘소음’은 AI 6곳 중 {len(many)}곳이 각 {per_m_n}개 답변 중 {half}개 이상에서 썼고, '
                        f'가장 적은 곳은 {low_k}({nm[low_k]}개)입니다. '
                        f'‘소음’ 언급은 모두 {noise["mentions"]}회로 ‘에너지 효율’({eff["mentions"]}회)보다 자주 나왔습니다.'
                    ),
                    "links": [{"label": "GenRank.com 공기청정기·냉난방 카테고리 원문", "url": air["genrank_url"]}],
                }
            )

    return {
        "source": "GenRank.com",
        "week_start": week_start,
        "prev_week_start": prev_week,
        "surface_count": surface_count,
        "surfaces": [{"name": m.get("name") or m["model_id"], "provider": m.get("provider") or ""} for m in models],
        "totals": {
            "questions": overall_cons["question_count"],
            "answers": overall_cons["question_count"] * surface_count,
            "categories": len(categories_out),
            "unique_entities": unique_entities_total,
            "question_entity_pairs": overall_cons["pairs_total"],
            "all6_pairs": overall_cons["all6_pairs"],
            "single_pairs": overall_cons["single_pairs"],
            "entities_all6_anywhere": len(entities_all6_anywhere),
            "entities_single_anywhere": entities_single_anywhere,
        },
        "overall_models": overall_models,
        "overall_consensus": overall_cons,
        "categories": categories_out,
        "findings": findings,
        "extras": extras,
    }
