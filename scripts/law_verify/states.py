"""Verify state and DC records against the official URL recorded for each provision.

For SP-* records the URL comes from docs/routing-law-state-provision-candidates.csv
(source_url_for_verification); for CA-/DC-/TN- records from the record's official_url.
Records whose only source is a non-official site (e.g. Cornell LII) are left for the
source-replacement step. Hosts are processed in parallel, one request at a time per host.

Run:  python -m scripts.law_verify.states [STATE_CODE ...]
"""
from __future__ import annotations

import csv
import re
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

from .common import (ROOT, FetchError, assess, compare, docx_text, failed, fetch, html_text,
                     load_base, load_ledger, pdf_text, rendered, save, summarize)

NON_OFFICIAL = {"www.law.cornell.edu"}
# Hosts known to be unreachable from the verifier this run (comma-separated env var).
SKIP_HOSTS = set(filter(None, __import__("os").environ.get("LAW_SKIP_HOSTS", "").split(",")))
# Some publishers wrap the section in a known container; narrowing avoids nav noise.
SELECTORS = {
    "apps.leg.wa.gov": "#contentWrapper",
    "app.leg.wa.gov": "#contentWrapper",
}


def candidate_urls() -> dict[str, tuple[str, str]]:
    rows = csv.DictReader(open(ROOT / "docs/routing-law-state-provision-candidates.csv", encoding="utf-8-sig"))
    out = {}
    for y in rows:
        out.setdefault((y["state_code"], y["citation"]), (y["source_url_for_verification"], y["snapshot_official_status"]))
    return out


def host(url: str) -> str:
    m = re.match(r"https?://([^/]+)", url or "")
    return m[1].lower() if m else ""


def official_text(url: str) -> str:
    target = url.split("#")[0].replace("http://", "https://", 1)
    data = fetch(target, binary=True)
    if data[:5] == b"%PDF-" or target.lower().endswith(".pdf"):
        return pdf_text(data)
    if data[:2] == b"PK":
        return docx_text(data)
    return html_text(data, SELECTORS.get(host(url)))


def verify(rec: dict, url: str):
    try:
        text = official_text(url)
    except FetchError as exc:
        return failed(url, str(exc))
    except Exception as exc:  # parsing problems
        return failed(url, f"parse error {exc!r}")
    # Static HTML of script-driven sites often lacks the section text; fall back to the
    # Chromium-rendered copy when one exists and matches better.
    alt = rendered(url.split("#")[0].replace("http://", "https://", 1))
    if alt and compare(rec["operative_evidence"], alt) > compare(rec["operative_evidence"], text):
        text = alt
    if len(text.strip()) < 200:
        return failed(url, "official page returned almost no text (likely needs a browser)")
    return assess(rec, text, url)


def main(states: list[str]) -> None:
    _, rows = load_ledger()
    ledger = {r["record_id"]: r for r in rows}
    cand = candidate_urls()
    base = load_base()
    by_cit = {cit: (code, u) for (code, cit), (u, _) in cand.items()}
    jobs = []
    for rec in base:
        if rec["jurisdiction"] == "Federal" or ledger[rec["id"]]["decision"] == "remove":
            continue
        if ledger[rec["id"]]["verification_status"] == "verified_official":
            continue
        url = ""
        if rec["id"].startswith("SP-"):
            rec_code, url = by_cit.get(rec["citation"], ("", ""))
            if states and rec_code not in states:
                continue
        else:
            url = rec["official_url"] if rec["official_url"].startswith("http") else ""
            if states and rec["id"][:2] not in states:
                continue
        if not url or host(url) in NON_OFFICIAL or host(url) in SKIP_HOSTS:
            continue
        jobs.append((rec, url))

    by_host = defaultdict(list)
    for rec, url in jobs:
        by_host[host(url)].append((rec, url))
    print(f"{len(jobs)} records across {len(by_host)} hosts", flush=True)

    updates, evidence = {}, {}

    def run_host(items):
        out = []
        for rec, url in items:
            out.append((rec["id"], *verify(rec, url)))
        return out

    done = 0
    with ThreadPoolExecutor(max_workers=16) as pool:
        futs = {pool.submit(run_host, items): h for h, items in by_host.items()}
        for fut in as_completed(futs):
            h = futs[fut]
            for rid, upd, ev in fut.result():
                updates[rid], evidence[rid] = upd, ev
            done += len(by_host[h])
            print(f"{h}: {len(by_host[h])} done ({done}/{len(jobs)}) {summarize(updates)}", flush=True)
            save({k: updates[k] for k in updates}, {k: evidence[k] for k in evidence}, "states")
    print("done", summarize(updates))


if __name__ == "__main__":
    main(sys.argv[1:])
