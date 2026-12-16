"""Build the data bundle for docs/law_gap_analysis.html (Law <-> News gap analysis).

Reads docs/data/current_law_database.json and docs/data/news_to_law_crosswalk.json and writes
docs/data/gap_analysis.json plus docs/data/gap_analysis_bundle.js (window.GAP_ANALYSIS), so
the page carries no hard-coded counts. Run after scripts/build_news_law_crosswalk.py.

Matching laws follow the crosswalk's own rule: verified records (official, amended or mirror),
tier 1 or 2, excluding omnibus enacted session laws.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "data"
LAW_DB = DATA / "current_law_database.json"
CROSSWALK = DATA / "news_to_law_crosswalk.json"
OUT_JSON = DATA / "gap_analysis.json"
OUT_JS = DATA / "gap_analysis_bundle.js"

VERIFIED = {"verified_official", "verified_amended", "verified_mirror"}
RELS = ("Directly Tied", "Potentially Associated", "Unaddressed Gap")
NATIONAL = "National / multi-state"


def row_states(row: dict) -> list[str]:
    states = [s.strip() for s in (row.get("geo_fence") or "").split(";") if s.strip() and s.strip() != "Federal"]
    return states or [NATIONAL]


def main() -> None:
    db = json.loads(LAW_DB.read_text(encoding="utf-8"))
    rows = json.loads(CROSSWALK.read_text(encoding="utf-8"))["rows"]
    laws = db["records"]
    by_id = {r["id"]: r for r in laws}
    codebook = db["codebook"]

    matchable = [r for r in laws if r.get("verification_status") in VERIFIED and r["tier"] in (1, 2)
                 and r["instrument_type"] != "Enacted session law"]
    law_by_code = Counter(r["category_code"] for r in matchable)
    state_law = {(r["jurisdiction"], r["category_code"]) for r in matchable}

    # ---- per subclass (primary code of each news item)
    sub = defaultdict(Counter)
    for r in rows:
        code = r.get("category_code") or "None"
        sub[code if code in codebook else "None"][r["legal_relationship"]] += 1
    subclasses = []
    for code, c in sub.items():
        subclasses.append(dict(
            code=code, name=codebook.get(code, "No intervention subclass coded"),
            gap=c["Unaddressed Gap"], associated=c["Potentially Associated"], tied=c["Directly Tied"],
            items=sum(c.values()), verified_laws=law_by_code.get(code, 0)))
    subclasses.sort(key=lambda s: (-s["gap"], -s["items"], s["code"]))

    # ---- per state (an item counts once for each state in its geo-fence)
    st = defaultdict(Counter)
    for r in rows:
        for s in row_states(r):
            st[s][r["legal_relationship"]] += 1
    states = [dict(state=s, tied=c["Directly Tied"], associated=c["Potentially Associated"],
                   gap=c["Unaddressed Gap"], items=sum(c.values())) for s, c in st.items()]
    states.sort(key=lambda s: (-s["items"], s["state"]))

    # ---- directly tied examples
    tied = []
    for r in rows:
        if r["legal_relationship"] != "Directly Tied":
            continue
        law = by_id.get(r.get("law_db_id") or "", {})
        tied.append(dict(news_id=r["news_id"], date=r.get("date", ""), headline=r["headline"], url=r.get("url", ""),
                         state="; ".join(row_states(r)), code=r.get("category_code", ""),
                         law_id=r.get("law_db_id", ""), citation=law.get("citation", r.get("instrument_name", ""))))
    tied.sort(key=lambda t: (t["state"], t["date"]))

    # ---- facts quoted in the conclusions (computed, never typed into the page)
    nav_laws = [dict(id=r["id"], citation=r["citation"], title=r["title"], effective_date=r.get("effective_date", ""),
                     jurisdiction=r["jurisdiction"], code=r["category_code"])
                for r in laws if r["tier"] == 1 and r.get("verification_status") in VERIFIED]
    nav_laws.sort(key=lambda r: r["id"])

    def geo_mismatch(code: str) -> dict:
        gaps = [r for r in rows if r.get("category_code") == code and r["legal_relationship"] == "Unaddressed Gap"]
        state_gaps = [r for r in gaps if row_states(r) != [NATIONAL]]
        no_law = [r for r in state_gaps if not any((s, code) in state_law for s in row_states(r))]
        return dict(gaps=len(gaps), state_gaps=len(state_gaps), state_gaps_without_state_law=len(no_law),
                    national_gaps=len(gaps) - len(state_gaps))

    national = [r for r in rows if row_states(r) == [NATIONAL]]
    vcounts = Counter(r.get("verification_status") for r in laws)
    facts = dict(
        law_count_by_code={k: law_by_code.get(k, 0) for k in codebook},
        geo={code: geo_mismatch(code) for code in ("A1", "D2")},
        national_items=len(national),
        national_gaps=sum(r["legal_relationship"] == "Unaddressed Gap" for r in national),
        unverified_laws=sum(v for k, v in vcounts.items() if k not in VERIFIED),
    )

    out = dict(
        generated_from=["docs/data/current_law_database.json", "docs/data/news_to_law_crosswalk.json"],
        law_as_of=db.get("as_of", ""),
        news_total=len(rows),
        by_relationship={k: sum(r["legal_relationship"] == k for r in rows) for k in RELS},
        laws_total=len(laws),
        laws_matchable=len(matchable),
        verification=dict(vcounts),
        tiers={k: v for k, v in sorted(Counter(str(r["tier"]) for r in laws).items())},
        subclasses=subclasses, states=states, tied_examples=tied, nav_app_laws=nav_laws, facts=facts,
    )
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    OUT_JS.write_text("window.GAP_ANALYSIS = " + json.dumps(out, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(json.dumps(dict(news=out["news_total"], rel=out["by_relationship"], laws=out["laws_total"],
                          subclasses=len(subclasses), states=len(states), tied=len(tied)), ensure_ascii=False))


if __name__ == "__main__":
    main()
