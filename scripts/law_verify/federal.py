"""Verify federal records: CFR sections via the eCFR API, U.S.C. sections via uscode.house.gov
(OLRC, current through the latest public law), enacted session laws via govinfo PLAW.

Run:  python -m scripts.law_verify.federal
"""
from __future__ import annotations

import re
import json
import datetime as dt
from html import unescape

from bs4 import BeautifulSoup

from .common import (FetchError, assess, failed, fetch, html_text, load_base, load_ledger,
                     save, summarize)

ECFR = "https://www.ecfr.gov/api/versioner/v1"


def ecfr_date() -> str:
    meta = json.loads(fetch(f"{ECFR}/titles.json", delay=0))
    return meta["meta"]["date"]


def cfr(rec: dict, date: str):
    m = re.match(r"(\d+) CFR § ([\d.a-zA-Z\-]+)", rec["citation"])
    title, sec = m[1], m[2]
    url = f"https://www.ecfr.gov/current/title-{title}/section-{sec}"
    try:
        ver = json.loads(fetch(f"{ECFR}/versions/title-{title}.json?section={sec}", delay=0.2))
        vers = [v for v in ver["content_versions"] if v["identifier"] == sec]
        if not vers:
            return failed(url, "section not listed in eCFR versions")
        last = max(vers, key=lambda v: v["date"])
        xml = fetch(f"{ECFR}/full/{date}/title-{title}.xml?section={sec}", delay=0.2)
    except FetchError as exc:
        return failed(url, str(exc))
    text = unescape(re.sub(r"<[^>]+>", " ", xml))
    removed = last["removed"] or "[Reserved]" in last["name"]
    return assess(rec, text, url, amended=last["amendment_date"], removed=removed)


AMEND_YEAR = re.compile(r"\b(19|20)\d{2}\s*[—-]\s*", re.U)


def usc(rec: dict):
    m = re.match(r"(\d+) U\.S\.C\. § ([\w–\-]+)", rec["citation"])
    title, sec = m[1], m[2].replace("–", "-")
    url = f"https://uscode.house.gov/us/usc/119-142/t{title}/s{sec}/"
    try:
        html = fetch(url)
    except FetchError as exc:
        return failed(url, str(exc))
    soup = BeautifulSoup(html, "lxml")
    full = soup.get_text(" ", strip=True)
    start = full.find("Jump To:")
    body = full[start:] if start >= 0 else full
    # The section heading "§2821." follows the jump links; the statute runs to the notes.
    head = body.find("§" + sec.split("-")[0])
    statute = body[head:] if head > 0 else body
    amended = ""
    am = body.find("Amendments")
    if am > 0:
        years = re.findall(r"\b((?:19|20)\d{2})—", body[am:am + 4000])
        amended = max(years) if years else ""
    repealed = bool(re.search(r"§\s*[\w\-]+\.\s*(Repealed|Transferred|Omitted|Renumbered)", statute[:600]))
    return assess(rec, statute, url, amended=amended, removed=repealed)


def plaw(rec: dict, row: dict):
    m = re.search(r"Public Law (\d+)-(\d+)", row["reason"])
    if not m:
        return failed("", "public law number not known")
    url = f"https://www.govinfo.gov/content/pkg/PLAW-{m[1]}publ{m[2]}/html/PLAW-{m[1]}publ{m[2]}.htm"
    try:
        text = html_text(fetch(url))
    except FetchError as exc:
        return failed(url, str(exc))
    upd, ev = assess(rec, text, url)
    if upd["verification_status"] == "verified_official":
        upd["reason"] = (f"Enacted as Public Law {m[1]}-{m[2]}; archived text matches the official "
                         f"slip law (overlap {ev['overlap']}). Operative provisions are codified/amended in U.S.C.")
    return upd, ev


def main() -> None:
    date = ecfr_date()
    _, rows = load_ledger()
    ledger = {r["record_id"]: r for r in rows}
    recs = [r for r in load_base() if r["jurisdiction"] == "Federal" and ledger[r["id"]]["decision"] != "remove"]
    updates, evidence = {}, {}
    for i, rec in enumerate(recs, 1):
        cit = rec["citation"]
        if " CFR " in cit:
            upd, ev = cfr(rec, date)
        elif "U.S.C." in cit:
            upd, ev = usc(rec)
        else:
            upd, ev = plaw(rec, ledger[rec["id"]])
        updates[rec["id"]], evidence[rec["id"]] = upd, ev
        if i % 25 == 0:
            print(i, len(recs), summarize(updates), flush=True)
    save(updates, evidence, "federal")
    print("done", summarize(updates))


if __name__ == "__main__":
    main()
