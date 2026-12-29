"""One-off raw snapshot fetcher for local analysis (not used by CI).

Fetches questions, latest bulk results, previous-week results, and citations
for the contest categories into downloads/genrank-contest/build/raw/.
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
import genrank  # noqa: E402

RAW = Path("/workspace/downloads/genrank-contest/build/raw")
CATS = ["products-home-lighting", "products-home-bedding", "products-home-air", "products-beauty-suncare"]
WEEK, PREV = "2026-12-27", "2026-12-20"


def main():
    for key in CATS:
        qd = json.loads((RAW / f"questions_{key}.json").read_text())
        active = [q for q in qd["questions"] if q["status"] == "active"]
        slugs = [q["slug"] for q in active]
        bulk = genrank.get("/questions/results", {"slugs": ",".join(slugs)})
        genrank.save_json(RAW / f"bulk_{key}.json", bulk)
        print(key, "bulk results", len(bulk["results"]), "missing", bulk.get("missing"), "unchanged", bulk.get("unchanged"))
        for s in slugs:
            out = RAW / "prev" / f"{s}.json"
            if out.exists():
                continue
            try:
                d = genrank.get(f"/questions/{s}/results", {"week": PREV})
                genrank.save_json(out, d)
                ok = sum(1 for r in d["responses"] if r["status"] == "ok")
                print("  prev", s, d["week_start"], "ok", ok)
            except RuntimeError as e:
                print("  prev FAILED", s, str(e)[:160])
                genrank.save_json(out, {"error": str(e)[:300]})
        cit = genrank.get(f"/categories/{key}/citations", {"limit": 30, "urls": 1})
        genrank.save_json(RAW / f"citations_{key}.json", cit)
        print("  citations week", cit.get("week_start"), "domains", len(cit.get("domains", [])))


if __name__ == "__main__":
    main()
