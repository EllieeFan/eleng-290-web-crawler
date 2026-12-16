"""Rebuild the published law database from the frozen base snapshot and the review ledger.

Reads:
  - research_audit/current-law-review/law_database_base_2026-11-18.json
    (frozen copy of the 3,832-record collection before the official-source review)
  - research_audit/current-law-review/official_evidence/*.json (official text excerpts)
  - research_audit/current-law-review/verification_ledger.csv
    (one row per base record: decision keep/remove/pending, verification status,
    official URL, verified date, amendment/effective date, reasons)

Writes:
  - docs/data/current_law_database.json  (records not removed, with ledger fields merged
    and every count recomputed from the records)

Run:  python -m scripts.apply_law_review
"""
from __future__ import annotations

import csv
import json
import pathlib
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
AUDIT = ROOT / "research_audit" / "current-law-review"
BASE = AUDIT / "law_database_base_2026-11-18.json"
LEDGER = AUDIT / "verification_ledger.csv"
OUT = ROOT / "docs" / "data" / "current_law_database.json"
TIER_REVIEW = AUDIT / "tier_review.csv"      # content-based tier/subclass corrections
ADDED = AUDIT / "added_records.json"         # in-force provisions found during review
SUBCLASS_REVIEW = AUDIT / "subclass_review.csv"  # record-by-record subclass re-review

TIER_META = {
    1: ("Tier 1 (Direct Mandates)", "Direct Mandates"),
    2: ("Tier 2 (Indirect Traffic Controls)", "Indirect Traffic Controls"),
    3: ("Tier 3 (Connected Legal Frameworks)", "Connected Legal Frameworks"),
}
EXTRA_CODES = {"NONE": "No exact intervention subclass (connected legal framework)"}


def load_tier_review() -> dict[str, dict]:
    if not TIER_REVIEW.exists():
        return {}
    with TIER_REVIEW.open(encoding="utf-8", newline="") as fh:
        return {r["record_id"]: r for r in csv.DictReader(fh)}


def load_subclass_review() -> dict[str, dict]:
    """Per-record subclass re-review, expressed as tier_review-style rows.

    decision=remove drops an out-of-scope record; otherwise new_code replaces the
    subclass and the tier follows the content rule (A-F -> 2, GEN/NONE -> 3).
    """
    if not SUBCLASS_REVIEW.exists():
        return {}
    out = {}
    with SUBCLASS_REVIEW.open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["decision"] == "remove":
                tier = "remove"
            else:
                tier = "2" if r["new_code"][0] in "ABCDEF" else "3"
            out[r["record_id"]] = {"record_id": r["record_id"], "tier": tier,
                                   "category_code": r["new_code"], "reason": r["reason"]}
    return out


def retier(rec: dict, codebook: dict, review: dict | None) -> dict | None:
    """Apply the content-based tier rule; returns None when the review removes the record.

    Tier 1: the provision expressly gives a right, duty, exemption or liability to
            navigation/routing-app operators (set per record in tier_review.csv).
    Tier 2: other actors' rules that indirectly shape routes: any A-F codebook subclass.
    Tier 3: connected frameworks with no exact intervention subclass (GEN / NONE).
    """
    if review:
        if review["tier"] == "remove":
            return None
        rec["tier"] = int(review["tier"])
        rec["category_code"] = review["category_code"]
        rec["tier_review_reason"] = review["reason"]
    elif rec["tier"] != 1:
        rec["tier"] = 2 if rec["category_code"][0] in "ABCDEF" else 3
    rec["category_name"] = codebook.get(rec["category_code"]) or EXTRA_CODES[rec["category_code"]]
    label, name = TIER_META[rec["tier"]]
    rec.update(tier_group=str(rec["tier"]), tier_label=label, tier_name=name, relevance_badge=f"Tier {rec['tier']}")
    return rec

DECISIONS = {"keep", "remove", "pending"}


def load_ledger() -> dict[str, dict]:
    with LEDGER.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    ledger = {}
    for row in rows:
        if row["decision"] not in DECISIONS:
            raise ValueError(f"{row['record_id']}: unknown decision {row['decision']!r}")
        if row["record_id"] in ledger:
            raise ValueError(f"duplicate ledger row {row['record_id']}")
        ledger[row["record_id"]] = row
    return ledger


def load_evidence() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for path in sorted((AUDIT / "official_evidence").glob("*.json")):
        out.update(json.loads(path.read_text(encoding="utf-8")))
    return out


def build() -> dict:
    base = json.loads(BASE.read_text(encoding="utf-8"))
    ledger = load_ledger()
    evidence = load_evidence()
    base_ids = {r["id"] for r in base["records"]}
    missing = base_ids - ledger.keys()
    extra = ledger.keys() - base_ids
    if missing or extra:
        raise ValueError(f"ledger/base mismatch: missing={sorted(missing)[:5]} extra={sorted(extra)[:5]}")

    tier_review = load_tier_review()
    # The record-by-record subclass review supersedes earlier tier_review rows,
    # except Tier 1 assignments, which are decided only in tier_review.csv.
    for rid, row in load_subclass_review().items():
        if tier_review.get(rid, {}).get("tier") != "1":
            tier_review[rid] = row
    codebook = {k: v for k, v in base["codebook"].items() if k != "EXCL"}
    records = []
    for rec in base["records"]:
        row = ledger[rec["id"]]
        if row["decision"] == "remove":
            continue
        rec = dict(rec)
        rec["verification_status"] = row["verification_status"]
        if row["official_url"]:
            rec["official_url"] = row["official_url"]
        if row["verified_on"]:
            rec["status_checked_on"] = row["verified_on"]
        if row["latest_amendment"]:
            rec["latest_amendment"] = row["latest_amendment"]
        if row["effective_date"]:
            rec["effective_date"] = row["effective_date"]
        ev = evidence.get(rec["id"])
        if ev and ev.get("current_citation"):
            # Section renumbered in the official source; keep the old number in the citation text.
            rec["citation"] = ev["current_citation"]
        if ev and ev.get("current_title"):
            rec["title"] = ev["current_title"]
        if ev and (ev.get("replaces_placeholder_evidence") or row["verification_status"] == "verified_amended"):
            # The archive held only a citation placeholder; use the official text instead.
            rec["operative_evidence"] = ev["excerpt"]
        if row["verification_status"] in ("verified_official", "verified_amended"):
            rec["current_status"] = "In force in the official current text reviewed"
            rec["source_currency"] = "Official legislative/regulatory text"
        elif row["verification_status"] == "verified_mirror":
            rec["current_status"] = "In force per a mirror of the official text (Cornell LII); official site not machine-readable"
            rec["source_currency"] = "Cornell LII mirror of official CCR (Westlaw)"
        if rec["instrument_type"] == "Bill / Proposal":
            # Only enacted bills survive the ledger; label them as session laws.
            rec["instrument_type"] = "Enacted session law"
        rec = retier(rec, codebook, tier_review.get(rec["id"]))
        if rec is not None:
            rec["general_category"] = rec["category_code"] == "GEN"
            records.append(rec)
    if ADDED.exists():
        for rec in json.loads(ADDED.read_text(encoding="utf-8")):
            rec["category_name"] = codebook[rec["category_code"]]
            records.append(rec)

    out = dict(base)
    out["codebook"] = {**codebook, **EXTRA_CODES}
    out["as_of"] = max([r["status_checked_on"] for r in records] + [base["as_of"]])
    out["review_scope"] = (
        "Codified statutes and regulations in force (federal, 50 states, DC); "
        "pending and failed bills and not-yet-effective laws removed per verification_ledger.csv"
    )
    out["counts"] = {
        "total": len(records),
        "by_tier": dict(Counter(str(r["tier"]) for r in records)),
        "by_jurisdiction": dict(sorted(Counter(r["jurisdiction"] for r in records).items())),
        "by_category": dict(Counter(r["category_code"] for r in records)),
        "by_instrument_type": dict(sorted(Counter(r["instrument_type"] for r in records).items())),
        "by_verification_status": dict(Counter(r["verification_status"] for r in records)),
        "removed": sum(row["decision"] == "remove" for row in ledger.values())
        + sum(r["tier"] == "remove" for r in tier_review.values()),
        "added": len(json.loads(ADDED.read_text(encoding="utf-8"))) if ADDED.exists() else 0,
        "general_category_records": sum(r["category_code"] == "GEN" for r in records),
    }
    out["records"] = records
    return out


def main() -> None:
    out = build()
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Downloadable CSV with the same records (the site links it next to the JSON).
    csv_cols = ["id", "source_ids", "jurisdiction", "level", "tier", "category_code", "category_name", "title",
                "citation", "instrument_type", "current_status", "status_checked_on", "official_url",
                "source_currency", "latest_amendment", "effective_date", "summary", "scope",
                "classification_rationale", "operative_evidence", "penalties_and_liability", "exceptions",
                "notes", "verification_status"]
    with OUT.with_suffix(".csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=csv_cols, extrasaction="ignore")
        w.writeheader()
        for rec in out["records"]:
            w.writerow({k: ("; ".join(map(str, v)) if isinstance(v, list) else v) for k, v in rec.items()})
    c = out["counts"]
    print(f"wrote {OUT.relative_to(ROOT)}: {c['total']} records, removed {c['removed']}, "
          f"tiers {c['by_tier']}, verification {c['by_verification_status']}")


if __name__ == "__main__":
    main()
