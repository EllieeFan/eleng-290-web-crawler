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
        if ev and (ev.get("replaces_placeholder_evidence") or row["verification_status"] == "verified_amended"):
            # The archive held only a citation placeholder; use the official text instead.
            rec["operative_evidence"] = ev["excerpt"]
        if row["verification_status"] in ("verified_official", "verified_amended"):
            rec["current_status"] = "In force in the official current text reviewed"
            rec["source_currency"] = "Official legislative/regulatory text"
        rec["general_category"] = rec["category_code"] == "GEN"
        if rec["instrument_type"] == "Bill / Proposal":
            # Only enacted bills survive the ledger; label them as session laws.
            rec["instrument_type"] = "Enacted session law"
        records.append(rec)

    out = dict(base)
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
        "removed": sum(row["decision"] == "remove" for row in ledger.values()),
        "general_category_records": sum(r["category_code"] == "GEN" for r in records),
    }
    out["records"] = records
    return out


def main() -> None:
    out = build()
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    c = out["counts"]
    print(f"wrote {OUT.relative_to(ROOT)}: {c['total']} records, removed {c['removed']}, "
          f"tiers {c['by_tier']}, verification {c['by_verification_status']}")


if __name__ == "__main__":
    main()
