"""Build and verify the 260-record geo-fenced Policy ↔ Law Crosswalk.

Reads:
  - docs/data/policy_site_bundle.js (window.POLICY_MEASURE_ROWS, 260 active in-scope measures)
  - docs/data/policy_measure_review.json (codebook subclass names & source quotes)
  - docs/data/current_law_database.json (current U.S. Law Database)
  - research/policy-verification-2026-12-08/policy_law_crosswalk_synthesis.json
    (auto-bootstrapped from scratch synthesis batches when available)

Writes:
  - research/policy-verification-2026-12-08/policy_law_crosswalk_synthesis.json
  - docs/data/policy_to_law_crosswalk.csv
  - docs/data/policy_to_law_crosswalk.json
  - Enriches docs/data/policy_site_bundle.js with window.POLICY_CROSSWALK and
    window.POLICY_CROSSWALK_SUMMARY, plus per-measure crosswalk badges on POLICY_MEASURE_ROWS.
"""
from __future__ import annotations

from collections import Counter
import csv
import json
import os
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
DOCS_DATA = DOCS / "data"
AUDIT_DIR = ROOT / "research" / "policy-verification-2026-12-08"
SYNTHESIS_JSON = AUDIT_DIR / "policy_law_crosswalk_synthesis.json"
# Optional folder of raw synthesis batches (cw_batch_*.json); set POLICY_CW_RESULTS to re-bootstrap.
SCRATCH_RESULTS = pathlib.Path(os.environ.get("POLICY_CW_RESULTS", AUDIT_DIR / "policy_cw_results"))

STATE_ABBR_TO_NAME = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}

VALID_THEMES = {
    "Theme 1: First Amendment & Police Crowdsourcing",
    "Theme 2: Voluntary MOUs vs. Enforceable Algorithmic Control",
    "Theme 3: Algorithmic Manipulation & Phantom Congestion",
    "Theme 4: Municipal Extraterritoriality & State Preemption",
    "Theme 5: Platform Tort Liability Void & Section 230 Shield",
    "Theme 6: Commercial Freight Routing & FAAAA Preemption",
}

TIER_LABELS = {
    1: "Tier 1: Direct Mandates",
    2: "Tier 2: Indirect Traffic Controls",
    3: "Tier 3: Connected Legal Frameworks",
}

CSV_FIELDNAMES = [
    "policy_id",
    "measure_id",
    "doc_id",
    "source_id",
    "date",
    "headline",
    "source_and_jurisdiction",
    "legal_relationship",
    "instrument_id",
    "law_db_id",
    "context_law_db_id",
    "secondary_law_db_ids",
    "instrument_name",
    "governance_layer",
    "key_takeaway_and_relevance",
    "verification_status",
    "url",
    "article_title",
    "publication_year",
    "policy_jurisdiction",
    "sublocal_site",
    "lifecycle_status",
    "codes",
    "category_code",
    "category_name",
    "matched_statute_or_ordinance",
    "enabling_authority",
    "controlling_case_law",
    "legal_feasibility_assessment",
    "relevance_to_ca_ab2015",
    "factual_summary",
    "is_california",
    "legal_gap_theme",
]


def resolve_allowed_jurisdictions(loc: str, multi_locs: str) -> set[str]:
    out = {"Federal"}
    if loc == "United States":
        return out
    if loc == "United States (Multi-City)":
        for part in str(multi_locs or "").split(";"):
            part = part.strip()
            if part:
                out |= resolve_allowed_jurisdictions(part, "")
        return out
    if loc.endswith("(State)"):
        out.add(loc.replace(" (State)", "").strip())
        return out
    if ", " in loc:
        abbr = loc.split(", ")[-1].strip()
        out.add(STATE_ABBR_TO_NAME.get(abbr, abbr))
        return out
    out.add(STATE_ABBR_TO_NAME.get(loc, loc))
    return out


def load_synthesis_records() -> dict[str, dict]:
    if SCRATCH_RESULTS.is_dir() and list(SCRATCH_RESULTS.glob("cw_batch_*.json")):
        merged: list[dict] = []
        for rf in sorted(SCRATCH_RESULTS.glob("cw_batch_*.json")):
            data = json.loads(rf.read_text(encoding="utf-8"))
            rows = data["records"] if isinstance(data, dict) and "records" in data else data
            merged.extend(rows)
        AUDIT_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "synthesized_on": "2026-12-08",
            "methodology": "Geo-fenced instance-level legal crosswalk matching 260 dual-verified Policy Measure instances against the 3,832-record U.S. Law Database (current_law_database.json) and 10 verified judicial holdings (accepted_case_law.csv).",
            "total_records": len(merged),
            "records": merged,
        }
        SYNTHESIS_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {r["measure_id"]: r for r in merged}

    payload = json.loads(SYNTHESIS_JSON.read_text(encoding="utf-8"))
    return {r["measure_id"]: r for r in payload["records"]}


# ---------------------------------------------------------------------------------------------
# Reconcile with the reviewed law database (2026-12 law review removed out-of-scope and
# not-yet-effective records). Fail-closed checks below stay; this only repairs dangling links.
VERIFIED_STATUSES = {"verified_official", "verified_amended", "verified_mirror"}
BASE_LAW_DB = ROOT / "research_audit" / "current-law-review" / "law_database_base_2026-11-18.json"
RELINK_LOG = AUDIT_DIR / "policy_crosswalk_relinks.csv"
# Measures reviewed by hand where the nearest same-subclass law is not a real match.
NO_RELINK = {
    "PC_TRIAL_50_09": "no same-purpose Missouri law; work-zone fines are a weak match",
    "PC_CAND_20261201_02": "OAR 734-020-0044 (bus shoulder lanes) does not govern transit trip-planner data; weak match",
    "PC_CAND_20261201_12": "OAR 734-020-0044 (bus shoulder lanes) does not govern transit trip-planner data; weak match",
}
# Direct ties inherited from the synthesis records, audited 2026-12-16 against each measure's own
# text: kept only where the measure is the action the linked law authorizes or governs. The rest
# become Potentially Associated (the law stays as the same-jurisdiction context link).
DIRECT_TIE_OFF = {
    "PC_TRIAL_25_17": "N.Y. VAT Law 153 only defines traffic control devices; it does not authorize no-through-traffic signs",
    "PC_TRIAL_25_18": "diverters closing through paths are not one-way, safety-zone or turn designations under ORS 810.130",
    "PC_TRIAL_25_19": "M.G.L. c. 90 s. 18 covers speed regulations and vehicle bans on a way, not turn restrictions",
    "PC_TRIAL_50_25": "measure names unspecified access restrictions, not a one-way or turn designation under ORS 810.130",
    "PC_TRIAL_50_28": "C.R.S. 42-4-901 says how drivers must turn; it does not authorize or set turn prohibitions",
    "PC_TRIAL_50_34": "suggested speed enforcement; RCW 46.61.415 governs setting local speed limits",
    "PC_CAND_20261201_111": "targeted enforcement and radar monitoring; CVC 22358 governs setting local speed limits",
    "PC_CAND_20261201_116": "raised intersections are traffic calming; Fla. Stat. 316.008 lists no such power",
    "PC_AG_20261208_035": "road diet, signal retiming and speed humps; M.G.L. c. 90 s. 18 covers speed regulations and vehicle bans",
    "PC_AG_20261208_043": "speed humps; M.G.L. c. 90 s. 18 covers speed regulations and vehicle bans",
    # Rule: a law that only makes drivers obey signs/devices is not enough for Directly Tied.
    "PC_CAND_20261201_115": "local-access-only signs: RCW 46.61.050 only makes drivers obey devices; no verified WA law in the database authorizes local-access-only restrictions",
    "PC_TRIAL_50_23": "radar speed displays: Va. Code 46.2-830 only sets up the state device system and makes drivers obey; no verified VA law authorizes local speed-display signs",
    **{m: "adaptive signal control: Va. Code 46.2-830 only sets up the state device system and makes drivers obey; no verified VA law authorizes the city's signal program"
       for m in ("PC_AG_20261208_046", "PC_AG_20261208_049", "PC_AG_20261208_057")},
}
# Direct ties moved to the law that authorizes the action (same audit, 2026-12-16).
DIRECT_TIE_RELINK = {
    m: ("SP-2499", "time-of-day turn prohibitions are authorized by WAC 308-330-265(8) (model traffic ordinance: the "
                   "traffic engineer determines where right, left or U-turns are prohibited, including by hours); "
                   "RCW 46.61.050 only makes drivers obey the signs")
    for m in ("PILOT_MI_002", "PC_AG_20261208_001", "PC_AG_20261208_004", "PC_AG_20261208_005",
              "PC_AG_20261208_008", "PC_AG_20261208_010", "PC_AG_20261208_012", "PC_AG_20261208_037",
              "PC_AG_20261208_076", "PC_AG_20261208_077")
}
FREIGHT_RE = re.compile(r"\b(truck|freight|commercial vehicle|heavy vehicle|cargo|hazmat)", re.I)


def _common_prefix(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def reconcile_synthesis(syn: dict, measure: dict, allowed: set[str], law_by_id: dict, base_by_id: dict,
                        log: list[dict]) -> dict:
    """Return a copy of one synthesis record whose law links all exist in the current database.

    A removed primary law is replaced by a verified Tier 1-2 law of the same jurisdiction and
    subclass (closest citation first); with no such law the measure becomes an Unaddressed Gap.
    Removed context / secondary links are dropped. Every change is logged."""
    syn = dict(syn)
    mid = measure["id"]
    rel = syn["legal_relationship"]
    law_id = str(syn.get("law_db_id") or "").strip()

    def note(kind, old, new, action, reason=""):
        old_rec = base_by_id.get(old, {})
        new_rec = law_by_id.get(new, {}) if new else {}
        log.append(dict(measure_id=mid, link=kind, old_law_id=old, old_citation=old_rec.get("citation", ""),
                        action=action, new_law_id=new or "", new_citation=new_rec.get("citation", ""),
                        relationship_before=rel, relationship_after=syn["legal_relationship"], reason=reason))

    if rel in ("Directly Tied", "Potentially Associated") and law_id and law_id not in law_by_id:
        old = base_by_id.get(law_id, {})
        cands = [r for r in law_by_id.values()
                 if r["jurisdiction"] == old.get("jurisdiction") and r["jurisdiction"] in allowed
                 and r["category_code"] == old.get("category_code") and r["tier"] in (1, 2)
                 and r.get("verification_status") in VERIFIED_STATUSES]
        if mid in NO_RELINK:
            cands = []
        if cands:
            new = max(cands, key=lambda r: (_common_prefix(r["citation"], old.get("citation", "")), r["id"]))
            syn["law_db_id"] = new["id"]
            if syn.get("context_law_db_id") == law_id:
                syn["context_law_db_id"] = new["id"]
            syn["instrument_name"] = f"{new['citation']} \u2014 {new['title']}"
            syn["matched_statute_or_ordinance"] = new["citation"]
            syn["verification_status"] = (f"Relinked 2026-12-16: {old.get('citation', law_id)} was removed in the law review; "
                                          f"nearest verified same-subclass law in {new['jurisdiction']}")
            note("law_db_id", law_id, new["id"], "relinked", "nearest verified same-subclass law, same jurisdiction")
        else:
            syn["legal_relationship"] = "Unaddressed Gap"
            syn["law_db_id"] = ""
            if syn.get("context_law_db_id") == law_id:
                syn["context_law_db_id"] = ""
            text = " ".join([measure.get("description", ""), measure.get("docTitle", "")])
            syn["legal_gap_theme"] = ("Theme 6: Commercial Freight Routing & FAAAA Preemption" if FREIGHT_RE.search(text)
                                      else "Theme 2: Voluntary MOUs vs. Enforceable Algorithmic Control")
            syn["instrument_name"] = (f"No verified current law of this subclass in {old.get('jurisdiction', 'the jurisdiction')} "
                                      f"(previously linked {old.get('citation', law_id)}, removed in the 2026-12 law review)")
            syn["verification_status"] = "Re-coded 2026-12-16: linked law removed in the law review; no same-subclass replacement"
            note("law_db_id", law_id, "", "now Unaddressed Gap",
                 NO_RELINK.get(mid, "no verified same-subclass law in the same jurisdiction"))
    ctx = str(syn.get("context_law_db_id") or "").strip()
    if ctx and ctx not in law_by_id:
        syn["context_law_db_id"] = ""
        note("context_law_db_id", ctx, "", "dropped", "law removed in the law review")
    kept = []
    for sid in syn.get("secondary_law_db_ids") or []:
        sid = str(sid).strip()
        if sid in law_by_id:
            kept.append(sid)
        elif sid:
            note("secondary_law_db_ids", sid, "", "dropped", "law removed in the law review")
    syn["secondary_law_db_ids"] = kept
    return syn


def build_policy_law_crosswalk() -> tuple[list[dict], dict]:
    synth_by_mid = load_synthesis_records()

    cl = json.loads((DOCS_DATA / "current_law_database.json").read_text(encoding="utf-8"))
    law_by_id = {r["id"]: r for r in cl["records"]}
    base_by_id = {r["id"]: r for r in json.loads(BASE_LAW_DB.read_text(encoding="utf-8"))["records"]}
    relink_log: list[dict] = []

    pmr = json.loads((DOCS_DATA / "policy_measure_review.json").read_text(encoding="utf-8"))
    code_name_map = {c["code"]: c["name"] for c in pmr["codes"]}

    bundle_path = DOCS_DATA / "policy_site_bundle.js"
    bundle_txt = bundle_path.read_text(encoding="utf-8")
    m = re.search(r"window\.POLICY_MEASURE_ROWS = (\[.*\]);\s*$", bundle_txt, re.M)
    if not m:
        raise RuntimeError("window.POLICY_MEASURE_ROWS not found in docs/data/policy_site_bundle.js")
    measure_rows: list[dict] = json.loads(m.group(1))
    active_rows = [r for r in measure_rows if r.get("inActiveScope")]
    if len(active_rows) != 260:
        raise RuntimeError(f"Expected 260 active Policy measures, found {len(active_rows)}")

    crosswalk_rows: list[dict] = []
    by_measure_id: dict[str, dict] = {}

    for idx, r in enumerate(active_rows, start=1):
        pid = f"P-{idx:03d}"
        mid = r["id"]
        syn = synth_by_mid.get(mid)
        if not syn:
            raise KeyError(f"Missing crosswalk synthesis for active Policy measure {mid}")

        allowed = resolve_allowed_jurisdictions(r["canonicalLocation"], r.get("multiCityLocations", ""))
        syn = reconcile_synthesis(syn, r, allowed, law_by_id, base_by_id, relink_log)
        is_ca = ("California" in allowed) or r["canonicalLocation"].endswith(", CA")

        if mid in DIRECT_TIE_RELINK and syn["legal_relationship"] == "Directly Tied":
            new_id, why = DIRECT_TIE_RELINK[mid]
            old_id = syn.get("law_db_id", "")
            new = law_by_id[new_id]
            syn["law_db_id"] = new_id
            if syn.get("context_law_db_id") in ("", old_id):
                syn["context_law_db_id"] = new_id
            syn["secondary_law_db_ids"] = [x for x in [old_id, *(syn.get("secondary_law_db_ids") or [])] if x and x != new_id]
            syn["instrument_name"] = f"{new['citation']} \u2014 {new['title']}"
            syn["matched_statute_or_ordinance"] = new["citation"]
            syn["verification_status"] = f"Direct tie relinked 2026-12-16: {why}"
            relink_log.append(dict(measure_id=mid, link="law_db_id", old_law_id=old_id,
                                   old_citation=law_by_id.get(old_id, {}).get("citation", ""),
                                   action="direct tie relinked", new_law_id=new_id, new_citation=new["citation"],
                                   relationship_before="Directly Tied", relationship_after="Directly Tied", reason=why))
        if mid in DIRECT_TIE_OFF and syn["legal_relationship"] == "Directly Tied":
            syn["legal_relationship"] = "Potentially Associated"
            syn["verification_status"] = f"Direct tie removed 2026-12-16: {DIRECT_TIE_OFF[mid]}"
            relink_log.append(dict(measure_id=mid, link="law_db_id", old_law_id=syn.get("law_db_id", ""),
                                   old_citation=law_by_id.get(syn.get("law_db_id", ""), {}).get("citation", ""),
                                   action="direct tie removed", new_law_id=syn.get("law_db_id", ""),
                                   new_citation=law_by_id.get(syn.get("law_db_id", ""), {}).get("citation", ""),
                                   relationship_before="Directly Tied", relationship_after="Potentially Associated",
                                   reason=DIRECT_TIE_OFF[mid]))
        rel = syn["legal_relationship"]
        if rel not in ("Directly Tied", "Potentially Associated", "Unaddressed Gap"):
            raise ValueError(f"Invalid legal_relationship on {mid}: {rel}")

        law_id = str(syn.get("law_db_id") or "").strip()
        ctx_id = str(syn.get("context_law_db_id") or "").strip()
        sec_ids = [str(s).strip() for s in (syn.get("secondary_law_db_ids") or []) if str(s).strip()]

        # Enrich CA app-routing gaps with CA-0001 (AB 2015) and MA truck/routing gaps with SB-0069 (HD 4949)
        # (both were removed in the 2026-12 law review as not yet effective; clean_sec_ids drops them)
        if is_ca and rel == "Unaddressed Gap" and "CA-0001" not in sec_ids and ctx_id != "CA-0001":
            sec_ids = (sec_ids + ["CA-0001"])[:2]
        if "Massachusetts" in allowed and rel == "Unaddressed Gap" and "SB-0069" not in sec_ids and ctx_id != "SB-0069":
            if any(c in ("A5", "E1", "E2", "E3", "F1") for c in r.get("codes", [])):
                sec_ids = (sec_ids + ["SB-0069"])[:2]

        # Fail-closed geo-fencing and Law DB existence checks
        if rel in ("Directly Tied", "Potentially Associated"):
            if law_id not in law_by_id:
                raise ValueError(f"{pid} ({mid}): law_db_id {law_id!r} not in current_law_database.json")
            law_rec = law_by_id[law_id]
            if law_rec["jurisdiction"] not in allowed:
                raise ValueError(
                    f"Geo-fence violation on {pid} ({mid} @ {r['canonicalLocation']}): "
                    f"{law_id} belongs to {law_rec['jurisdiction']}, allowed={sorted(allowed)}"
                )
            if law_rec["category_code"] == "EXCL":
                raise ValueError(f"{pid} ({mid}): {law_id} is marked EXCL in current_law_database.json")
            gov_layer = TIER_LABELS[int(law_rec["tier"])]
            gap_theme = "N/A (Covered by Statutory/Judicial Instrument)"
            display_inst_id = law_id
            if not ctx_id:
                ctx_id = law_id
        else:
            gov_layer = "Legal Void (Unregulated Phenomenon)"
            gap_theme = syn["legal_gap_theme"]
            if gap_theme not in VALID_THEMES:
                raise ValueError(f"Invalid legal_gap_theme on {pid} ({mid}): {gap_theme!r}")
            display_inst_id = "MOU-WAZE-CC" if law_id == "MOU-WAZE-CC" else "LEGAL-VOID"

        if ctx_id:
            if ctx_id not in law_by_id:
                raise ValueError(f"{pid} ({mid}): context_law_db_id {ctx_id!r} not in current_law_database.json")
            if law_by_id[ctx_id]["jurisdiction"] not in allowed:
                raise ValueError(
                    f"Geo-fence violation on context_law_db_id {ctx_id} for {pid} ({mid} @ {r['canonicalLocation']})"
                )

        clean_sec_ids = []
        for sid in sec_ids:
            if sid in law_by_id and law_by_id[sid]["jurisdiction"] in allowed and sid not in (law_id, ctx_id) and sid not in clean_sec_ids:
                clean_sec_ids.append(sid)

        codes = r.get("codes") or []
        primary_code = codes[0] if codes else "GEN"
        primary_code_name = code_name_map.get(primary_code, primary_code)
        pub_label = r.get("publisher") or "Policy Commons"
        loc_label = r["canonicalLocation"]
        yr_str = r.get("year") if r.get("year") and r.get("year") != "Unknown" else ""

        cw_row = {
            "corpus": "policy",
            "record_id": pid,
            "policy_id": pid,
            "news_id": pid,  # compatibility alias for shared table renderer
            "measure_id": mid,
            "doc_id": str(r["docId"]),
            "source_id": mid,
            "date": yr_str,
            "headline": r["description"],
            "doc_title": r["docTitle"],
            "article_title": r["docTitle"],
            "publisher": pub_label,
            "source_and_jurisdiction": f"{pub_label} ({loc_label})",
            "legal_relationship": rel,
            "instrument_id": display_inst_id,
            "law_db_id": law_id if law_id in law_by_id else "",
            "context_law_db_id": ctx_id,
            "secondary_law_db_ids": clean_sec_ids,
            "instrument_name": syn["instrument_name"],
            "governance_layer": gov_layer,
            "key_takeaway_and_relevance": syn["key_takeaway_and_relevance"],
            "verification_status": syn.get(
                "verification_status",
                "Verified against current_law_database & primary policy document",
            ),
            "url": r.get("originalUrl") or r.get("pdf") or f"policy_measure_review.html#{mid}",
            "pdf": r.get("pdf") or "",
            "publication_year": yr_str,
            "policy_jurisdiction": loc_label,
            "news_jurisdiction": loc_label,
            "sublocal_site": r.get("sublocalSite") or "",
            "lifecycle_status": r.get("lifecycleStatus") or "unknown",
            "codes": codes,
            "category_code": primary_code,
            "category_name": primary_code_name,
            "matched_statute_or_ordinance": syn["matched_statute_or_ordinance"],
            "enabling_authority": syn["enabling_authority"],
            "controlling_case_law": syn["controlling_case_law"],
            "legal_feasibility_assessment": syn["legal_feasibility_assessment"],
            "relevance_to_ca_ab2015": syn["relevance_to_ca_ab2015"],
            "factual_summary": f"[{r['docTitle']}] {r['description']}",
            "is_california": "true" if is_ca else "false",
            "legal_gap_theme": gap_theme,
        }
        crosswalk_rows.append(cw_row)
        by_measure_id[mid] = cw_row

    with RELINK_LOG.open("w", encoding="utf-8", newline="") as f:
        fields = ["measure_id", "link", "old_law_id", "old_citation", "action", "new_law_id", "new_citation",
                  "relationship_before", "relationship_after", "reason"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(relink_log)

    # Export CSV
    csv_path = DOCS_DATA / "policy_to_law_crosswalk.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
        writer.writeheader()
        for row in crosswalk_rows:
            out = {k: row.get(k, "") for k in CSV_FIELDNAMES}
            out["secondary_law_db_ids"] = "; ".join(row["secondary_law_db_ids"])
            out["codes"] = "; ".join(row["codes"])
            writer.writerow(out)

    rel_counts = Counter(r["legal_relationship"] for r in crosswalk_rows)
    tier_counts = Counter(r["governance_layer"] for r in crosswalk_rows)
    theme_counts = Counter(
        r["legal_gap_theme"] for r in crosswalk_rows if r["legal_relationship"] == "Unaddressed Gap"
    )
    ca_rows = [r for r in crosswalk_rows if r["is_california"] == "true"]
    ca_rel_counts = Counter(r["legal_relationship"] for r in ca_rows)
    distinct_law_ids = sorted(
        {
            lid
            for r in crosswalk_rows
            for lid in ([r["law_db_id"], r["context_law_db_id"], *r["secondary_law_db_ids"]])
            if lid and lid in law_by_id
        }
    )

    summary = {
        "as_of": "2026-12-08",
        "total_measures": len(crosswalk_rows),
        "directly_tied": rel_counts["Directly Tied"],
        "potentially_associated": rel_counts["Potentially Associated"],
        "unaddressed_gaps": rel_counts["Unaddressed Gap"],
        "california_total": len(ca_rows),
        "california_by_relationship": dict(ca_rel_counts),
        "by_governance_layer": dict(tier_counts),
        "by_gap_theme": dict(theme_counts),
        "distinct_linked_law_db_instruments": len(distinct_law_ids),
    }

    json_payload = {
        "summary": summary,
        "records": crosswalk_rows,
    }
    (DOCS_DATA / "policy_to_law_crosswalk.json").write_text(
        json.dumps(json_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # Enrich POLICY_MEASURE_ROWS and update docs/data/policy_site_bundle.js
    for r in measure_rows:
        cw = by_measure_id.get(r["id"])
        if cw:
            r["crosswalkId"] = cw["policy_id"]
            r["crosswalkInstrumentId"] = cw["instrument_id"]
            r["crosswalkLawDbId"] = cw["law_db_id"] or cw["context_law_db_id"]
            r["crosswalkInstrumentName"] = cw["instrument_name"]
            r["crosswalkRelationship"] = cw["legal_relationship"]
            r["crosswalkTier"] = cw["governance_layer"]
        else:
            r["crosswalkId"] = ""
            r["crosswalkInstrumentId"] = ""
            r["crosswalkLawDbId"] = ""
            r["crosswalkInstrumentName"] = ""
            r["crosswalkRelationship"] = ""
            r["crosswalkTier"] = ""

    # Replace POLICY_MEASURE_ROWS and inject POLICY_CROSSWALK + POLICY_CROSSWALK_SUMMARY
    prefix = bundle_txt[: m.start()]
    prefix = re.sub(r"window\.POLICY_CROSSWALK_SUMMARY = .*?;\n", "", prefix)
    prefix = re.sub(r"window\.POLICY_CROSSWALK = .*?;\n", "", prefix)
    new_bundle = (
        prefix
        + f"window.POLICY_CROSSWALK_SUMMARY = {json.dumps(summary, ensure_ascii=False)};\n"
        + f"window.POLICY_CROSSWALK = {json.dumps(crosswalk_rows, ensure_ascii=False)};\n"
        + f"window.POLICY_MEASURE_ROWS = {json.dumps(measure_rows, ensure_ascii=False)};\n"
    )
    bundle_path.write_text(new_bundle, encoding="utf-8")

    print(
        f"Built Policy ↔ Law Crosswalk: {len(crosswalk_rows)} active measures "
        f"(Directly Tied={summary['directly_tied']}, Potentially Associated={summary['potentially_associated']}, "
        f"Unaddressed Gaps={summary['unaddressed_gaps']}, CA={summary['california_total']}, "
        f"Distinct Law DB IDs linked={summary['distinct_linked_law_db_instruments']})"
    )
    return crosswalk_rows, summary


if __name__ == "__main__":
    build_policy_law_crosswalk()
