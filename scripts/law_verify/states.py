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

from .common import (ROOT, FetchError, any_text, assess, compare, docx_text, failed, fetch, html_text,
                     load_base, load_ledger, pdf_text, rendered, save, summarize)

NON_OFFICIAL = {"www.law.cornell.edu"}
# Official hosts that do not answer over HTTPS.
HTTP_ONLY = {"reports.oah.state.nc.us"}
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


def rewrite(url: str) -> str:
    """Map a human-facing official URL to the official endpoint that actually carries the text."""
    url = url.split("#")[0]
    if host(url) not in HTTP_ONLY:
        url = url.replace("http://", "https://", 1)
    m = re.match(r"https://www\.palegis\.us/statutes/consolidated/view-statute\?txtType=HTM&ttl=(\d+)$", url)
    if m:  # the title page loads its text in an iframe
        return f"https://www.palegis.us/statutes/consolidated/view-statute?25&iFrame=true&txtType=HTM&ttl={m[1]}"
    return url


def official_text(url: str) -> str:
    target = rewrite(url)
    data = fetch(target, binary=True)
    return any_text(data, target, SELECTORS.get(host(url)))


DOC_LINK = re.compile(r'href="([^"]*(?:readFile|readfile|AppendixDocument|/authenticated/|GetObject|'
                      r'DownloadFile|\.pdf|\.docx?)[^"]*)"', re.I)


def linked_documents(url: str, limit: int = 4) -> list[str]:
    """Official text files linked from a landing page on the same site."""
    from urllib.parse import urljoin
    from html import unescape
    target = rewrite(url)
    try:
        html = fetch(target, binary=True).decode("utf-8", "replace")
    except FetchError:
        return []
    out = []
    for href in DOC_LINK.findall(html):
        full = urljoin(target, unescape(href))
        if host(full) == host(target) and full not in out:
            out.append(full)
    return out[:limit]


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
    # Landing pages (FL, WV, OH, AR ...) link to the rule text as a document.
    if compare(rec["operative_evidence"], text) < 0.8:
        for doc in linked_documents(url):
            try:
                cand = any_text(fetch(doc, binary=True), doc)
            except Exception:
                continue
            if compare(rec["operative_evidence"], cand) > compare(rec["operative_evidence"], text):
                text, url = cand, doc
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
