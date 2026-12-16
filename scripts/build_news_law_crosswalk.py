"""Rebuild the 298-record News <-> Law Crosswalk against the verified law database.

Method (deterministic and reproducible):
  1. Each article's interventions are coded to the law codebook subclasses (A1-F7) from its
     own text (headline, factual summary, takeaway) with the keyword rules in SUBCLASS_RULES.
  2. Geo-fence: candidate provisions come only from the article's state (multi-city articles:
     each listed state) plus Federal law. Nationwide articles use Federal law only.
  3. Relationship:
       Directly Tied           the article names a provision that is in the verified database
                               (legacy instrument mapping or a citation match), in the geo-fence;
                               or a Tier 1 provision in force on the article date governs it;
       Potentially Associated  in-force provisions in the geo-fence share an intervention subclass;
       Unaddressed Gap         no provision in the geo-fence shares a subclass.
     Only records whose official current text was verified (verified_official / verified_amended)
     count; unverified records are listed separately as pending candidates.

Reads  docs/data/news_to_law_crosswalk.csv (article metadata), docs/data/current_law_database.json
Writes docs/data/news_to_law_crosswalk.csv, docs/data/news_to_law_crosswalk.json,
       window.NEWS_CROSSWALK in docs/data/news_site_bundle.js

Run:  python -m scripts.build_news_law_crosswalk
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "data"
LEGACY_CSV = ROOT / "research_audit" / "current-law-review" / "news_to_law_crosswalk_legacy.csv"
OUT_CSV = DATA / "news_to_law_crosswalk.csv"
OUT_JSON = DATA / "news_to_law_crosswalk.json"
BUNDLE = DATA / "news_site_bundle.js"
LAW_DB = DATA / "current_law_database.json"

VERIFIED = {"verified_official", "verified_amended", "verified_mirror"}  # verified_mirror: matched a mirror of the official text (kept distinct in counts)

# Legacy crosswalk instrument ids -> law database ids (from docs/crosswalk_app.js).
LEGACY_TO_LAW = {
    "CA-01": "CA-0011", "CA-04": "CA-0006", "CA-09": "CA-0023", "CA-CVC21101": "CA-0011",
    "LA-CF14-1741": "CA-0011", "CA-35701": "CA-0002", "CA-0045": "CA-0045", "DC-0010": "DC-0010",
    "MA-01": "SP-0939", "IL-01": "SP-0611", "NJ-01": "SP-1537", "WA-03": "SP-2540",
    "FED-01": "FP-0099", "FED-10": "FP-0301",
    # Removed from the database (not in force): kept here only to explain downgrades.
    "CA-AB2015": "CA-0001", "CT-HB5071": "SB-0008", "CT-HB6709": "SB-0011", "MA-HD4949": "SB-0069",
}

# Inherited direct ties audited 2026-12-16: the old mapping copied one tie (and one takeaway) to every
# article of a place. Where the article itself does not mention the law, its program or the action the
# law authorizes, the tie is turned off and the normal subclass + jurisdiction rules label the item.
INHERITED_TIE_OFF = {
    **{nid: "inherited tie from old mapping; article does not mention Slow Streets or AB 773/CVC 21101(f)"
       for nid in ("N-029", "N-157")},
    **{nid: "inherited tie from old mapping; article is about a routing/data-sharing pilot with app companies, "
            "not a street closure, one-way or turn restriction adopted under CVC 21101"
       for nid in ("N-001", "N-008", "N-009", "N-010", "N-011", "N-137")},
    **{nid: "inherited tie from old mapping; article is about physical diverters, which RCW 46.61.050 "
            "(obeying official traffic control devices) does not authorize or govern"
       for nid in ("N-003", "N-019", "N-020", "N-021")},
}
# Gap themes reassigned 2026-12-16 for gap items that still carried a placeholder theme
# ("N/A (Covered...)" left from the old mapping, or "Pending Classification"); one reason per item.
THEME_FILE = ROOT / "research_audit" / "current-law-review" / "news_gap_theme_reassignments.csv"
THEME_OVERRIDE = ({r["news_id"]: r["new_theme"] for r in csv.DictReader(THEME_FILE.open(encoding="utf-8"))}
                  if THEME_FILE.exists() else {})
# Takeaways rewritten from the item's own summary where the copied one did not describe it.
TAKEAWAY_OVERRIDE = {
    "N-005": ("Silver Lake's neighborhood council backed a westbound one-way section of Angus Street, a one-way "
              "designation local authorities may adopt under CVC 21101, alongside safety improvements on Rowena Avenue."),
    "N-012": ("Echo Park residents blamed navigation-app shortcuts for crashes on steep Baxter Street; a one-way "
              "conversion (a local designation under CVC 21101) was among the options for a meeting with city officials."),
    "N-030": ("SFCTA's advisory committee was asked to fund design and outreach for San Francisco's existing "
              "Slow Streets (local-traffic streets designated under CVC 21101(f)) and Sanchez Street traffic calming."),
}

SUBCLASS_RULES: list[tuple[str, str]] = [
    ("A1", r"\b(no[- ]left[- ]turn|no[- ]right[- ]turn|turn (restriction|prohibition|ban)s?|left[- ]turn ban|prohibit\w* (left|right) turns?|turn restrictions?)"),
    ("A2", r"\b(residents?[- ]only|local traffic only|non-?residents?|through[- ]traffic (ban|restriction|prohibit)|cut[- ]through (ban|restriction)|bann?\w* (through|cut-through) traffic|closed? to (non-?residents|through traffic))"),
    ("A3", r"\b(one[- ]way)"),
    ("A4", r"\b(permit[- ]only|resident permits?|access permits?|exempt\w* residents)"),
    ("A5", r"\b(trucks?|heavy vehicles?|commercial vehicles?|weight limits?|tractor[- ]trailers?|18[- ]wheelers?)"),
    ("B1", r"\b(road closures?|street closures?|close[sd]? (the |a )?(street|road)s?|diverters?|barricades?|bollards?|cul[- ]de[- ]sac|traffic filters?|closing (the |a )?(street|road))"),
    ("B2", r"\b(speed (humps?|bumps?|cushions?|tables?)|raised crosswalks?)"),
    ("B3", r"\b(chicanes?|road diets?|lane narrowing|curb extensions?|bulb[- ]?outs?)"),
    ("B4", r"\b(roundabouts?|traffic circles?)"),
    ("B5", r"\b(bike lanes?|bus lanes?|slow streets?|open streets?|pedestrian (plaza|zone)s?)"),
    ("B6", r"\b(traffic calming)"),
    ("C1", r"\b(traffic signals?|signal timing|stoplights?|traffic lights?)"),
    ("C2", r"\b(stop signs?|four[- ]way stops?|all[- ]way stops?)"),
    ("C3", r"\b(ramp meter\w*)"),
    ("C4", r"\b(speed limits?|speed cameras?|speeding|speed enforcement|reduce[sd]? (the )?speed)"),
    ("C5", r"\b(reversible lanes?|lane (closures?|reallocation)|express lanes?|hov lanes?)"),
    ("D1", r"\b(congestion pricing|congestion charg\w*|cordon)"),
    ("D2", r"\b(tolls?|tolling|toll road)"),
    ("D6", r"\b(parking (fees?|meters?|pricing))"),
    ("E1", r"\b(stop routing|keep (drivers|traffic) off|routing (ban|restriction)s?|route (drivers|traffic) (away|off)|remove (the )?(street|road)s? from|ban (waze|navigation apps?)|reroute)"),
    ("E2", r"\b(road closure data|closures? (in|on|to) (waze|google maps|the app))"),
    ("E3", r"\b(waze|google maps|apple maps|navigation apps?|routing apps?|gps apps?)"),
    ("E4", r"\b(map edit\w*|update\w* (the )?map|incorrect (route|map)|map errors?)"),
    ("E6", r"\b(lawsuit|sued|sue |legal action|cease[- ]and[- ]desist|fine[sd]? (the )?(app|company|google|waze))"),
    ("F1", r"\b(data[- ]sharing|share[sd]? data|connected citizens|waze for cities|data feed|data partnership)"),
    ("F2", r"\b(partnership|pilot program|pilot project|memorandum of understanding|agreement with (waze|google|apple))"),
    ("F3", r"\b(traffic stud(y|ies)|traffic counts?|traffic analysis|monitor\w* traffic)"),
    ("F4", r"\b(transportation plan|master plan|comprehensive plan|planning commission)"),
    ("F6", r"\b(signs? (warning|telling) drivers|education campaign|public awareness)"),
    ("F7", r"\b(subdivision|development (standards|design)|new development)"),
]
SUBCLASS_RES = [(code, re.compile(pat, re.I)) for code, pat in SUBCLASS_RULES]

STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}
NAMES = {v.lower(): v for v in STATES.values()}


def states_in(text: str) -> set[str]:
    out = {STATES[m] for m in re.findall(r",\s*([A-Z]{2})\b", text or "") if m in STATES}
    low = (text or "").lower()
    out |= {v for k, v in NAMES.items() if re.search(r"\b" + re.escape(k) + r"\b", low)}
    if re.search(r"\bWashington,?\s*D\.?C\.?\b", text or ""):
        out.add("District of Columbia")
    return out


def code_article(row: dict) -> list[str]:
    text = " ".join(row.get(k, "") for k in ("headline", "factual_summary", "key_takeaway_and_relevance"))
    return [code for code, rx in SUBCLASS_RES if rx.search(text)]


def norm_cite(s: str) -> str:
    return re.sub(r"[^0-9a-z.:\-]", "", (s or "").lower().replace("§", ""))


def main() -> None:
    if not LEGACY_CSV.exists():
        LEGACY_CSV.parent.mkdir(parents=True, exist_ok=True)
        LEGACY_CSV.write_bytes(OUT_CSV.read_bytes())  # freeze the pre-review crosswalk once
    with LEGACY_CSV.open(encoding="utf-8-sig", newline="") as fh:
        legacy = list(csv.DictReader(fh))
    db = json.loads(LAW_DB.read_text(encoding="utf-8"))
    laws = {r["id"]: r for r in db["records"]}
    verified = [r for r in db["records"] if r.get("verification_status") in VERIFIED]
    pending = [r for r in db["records"] if r.get("verification_status") not in VERIFIED]
    by_juris_code: dict[tuple[str, str], list[dict]] = {}
    for r in verified:
        if r["tier"] == 3:  # connected frameworks have no intervention subclass to share
            continue
        if r["instrument_type"] == "Enacted session law":  # omnibus acts: too broad to associate
            continue
        by_juris_code.setdefault((r["jurisdiction"], r["category_code"]), []).append(r)
    pend_by: dict[tuple[str, str], list[dict]] = {}
    for r in pending:
        pend_by.setdefault((r["jurisdiction"], r["category_code"]), []).append(r)
    cite_index = {norm_cite(r["citation"]): r for r in verified}

    def rank(r: dict) -> tuple:  # same-state law first, then Tier 1 before Tier 2
        return (r["jurisdiction"] == "Federal", r["tier"], r["id"])

    rows = []
    for old in legacy:
        loc = old.get("news_jurisdiction") or ""
        allowed = {"Federal"}
        nationwide = loc.startswith("United States") and "Multi" not in loc
        allowed |= states_in(loc) if not nationwide else set()
        if "Multi" in loc:
            allowed |= states_in(old.get("source_and_jurisdiction", "") + " " + old.get("factual_summary", ""))
        codes = code_article(old)
        legacy_id = LEGACY_TO_LAW.get(old.get("instrument_id", "").strip(), old.get("instrument_id", "").strip())

        tied = None
        note = ""
        if old["news_id"] in INHERITED_TIE_OFF:
            note = f"Inherited direct tie to {legacy_id} turned off: {INHERITED_TIE_OFF[old['news_id']]}."
        elif old["legal_relationship"] == "Directly Tied" and legacy_id in laws:
            cand = laws[legacy_id]
            if cand["jurisdiction"] in allowed and cand.get("verification_status") in VERIFIED:
                tied = cand
            elif cand.get("verification_status") not in VERIFIED:
                note = f"Legacy tie {legacy_id} is not yet verified against official text; not counted as Directly Tied."
        elif old["legal_relationship"] == "Directly Tied" and legacy_id:
            note = f"Legacy tie {old['instrument_id']} is not a provision in force (removed in the law review)."
        if not tied and old["news_id"] not in INHERITED_TIE_OFF:
            for part in re.split(r"[;/]", old.get("matched_statute_or_ordinance", "") + ";" + old.get("enabling_authority", "")):
                hit = cite_index.get(norm_cite(part))
                if hit and hit["jurisdiction"] in allowed:
                    tied = hit
                    break
        # Tier 1 provisions in force on the article date (e.g. NJ SAFER APP from 2026-04-20).
        tier1 = [r for r in verified if r["tier"] == 1 and r["jurisdiction"] in allowed
                 and r["category_code"] in codes + ["E1", "E6"] and set(codes) & {"E1", "E3", "E6"}]
        if not tied:
            tied = next((r for r in tier1 if (old.get("date") or "") >= r.get("effective_date", "9999")[:10]), None)

        assoc = []
        for juris in sorted(allowed):
            for code in codes:
                assoc += by_juris_code.get((juris, code), [])
        assoc = sorted({r["id"]: r for r in assoc}.values(), key=rank)
        if tied:
            assoc = [r for r in assoc if r["id"] != tied["id"]]
        pend = sorted({r["id"]: r for j in allowed for c in codes for r in pend_by.get((j, c), [])}.values(), key=rank)

        if tied:
            rel, main_law = "Directly Tied", tied
        elif assoc:
            rel, main_law = "Potentially Associated", assoc[0]
        else:
            rel, main_law = "Unaddressed Gap", None
        tier_label = main_law["tier_label"] if main_law else "Legal Void (Unregulated Phenomenon)"
        row = dict(old)
        row.update(
            legal_relationship=rel,
            instrument_id=main_law["id"] if main_law else "LEGAL-VOID",
            instrument_name=f"{main_law['citation']} — {main_law['title']}" if main_law else "No same-jurisdiction provision with a matching intervention subclass",
            governance_layer=tier_label,
            law_db_id=main_law["id"] if main_law else "",
            secondary_law_db_ids="; ".join(r["id"] for r in (assoc[1:6] if not tied else assoc[:5])),
            pending_candidate_law_db_ids="; ".join(r["id"] for r in pend[:5]),
            codes="; ".join(codes),
            category_code=codes[0] if codes else "None",
            category_name=db["codebook"].get(codes[0], "") if codes else "No intervention subclass identified",
            geo_fence="; ".join(sorted(allowed)),
            verification_status=(("Law side verified against a mirror of the official text (Cornell LII)"
                                  if main_law.get("verification_status") == "verified_mirror" else
                                  "Law side verified against official current text") if main_law else
                                 "No verified provision in geo-fence"),
            crosswalk_method="rules v2 (2026-12-15): text-coded subclasses, state+federal geo-fence, verified laws only",
            crosswalk_note=note,
            key_takeaway_and_relevance=TAKEAWAY_OVERRIDE.get(old["news_id"], old.get("key_takeaway_and_relevance", "")),
            legacy_relationship=old["legal_relationship"],
            legacy_instrument_id=old.get("instrument_id", ""),
        )
        if rel == "Unaddressed Gap" and old["news_id"] in THEME_OVERRIDE:
            row["legal_gap_theme"] = THEME_OVERRIDE[old["news_id"]]
        if rel != "Unaddressed Gap":
            row["legal_gap_theme"] = "N/A (Covered by Statutory/Judicial Instrument)"
        rows.append(row)

    fields = list(rows[0].keys())
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    summary = dict(
        total=len(rows),
        by_relationship=dict(Counter(r["legal_relationship"] for r in rows)),
        legacy_by_relationship=dict(Counter(r["legacy_relationship"] for r in rows)),
        by_tier=dict(Counter(r["governance_layer"] for r in rows)),
        distinct_laws=len({i for r in rows for i in [r["law_db_id"], *r["secondary_law_db_ids"].split("; ")] if i}),
        method=rows[0]["crosswalk_method"],
    )
    OUT_JSON.write_text(json.dumps(dict(summary=summary, rows=rows), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    js = BUNDLE.read_text(encoding="utf-8")
    start = js.index("window.NEWS_CROSSWALK =")
    end = js.find("\nwindow.", start + 10)
    end = len(js) if end < 0 else end
    js = js[:start] + "window.NEWS_CROSSWALK = " + json.dumps(rows, ensure_ascii=False) + ";\n" + js[end:].lstrip("\n")
    BUNDLE.write_text(js, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
