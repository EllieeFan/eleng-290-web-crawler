"""Verify DCMR records (dcregs.dc.gov) section by section.

The archived DCMR records hold only a citation placeholder, not operative text, so each
section is checked against the official chapter list (section number and heading) and its
official "View text" file; the official text becomes the record's evidence.

Run:  python -m scripts.law_verify.dc
"""
from __future__ import annotations

import hashlib
import re
from html import unescape

from .common import (TODAY, FetchError, docx_text, failed, fetch, load_base, load_ledger,
                     norm, pdf_text, save, summarize)

ROW = re.compile(
    r'SectionNumber=(\d+-\d+[A-Z]?)".*?lblRegCat_\d+">([^<]*)</span>.*?DownloadFile=(\{?[0-9A-Fa-f\-]+\}?)".*?Label2_\d+">([^<]*)</span>',
    re.S)


def chapter_rows(url: str) -> dict[str, tuple[str, str, str]]:
    html = fetch(url)
    return {sec: (unescape(head).strip(), f"https://dcregs.dc.gov/Common/DCMR/RuleList.aspx?DownloadFile={fid}",
                  "" if date.strip() == "1/1/1900" else date.strip())
            for sec, head, fid, date in ROW.findall(html)}


def file_text(url: str) -> str:
    data = fetch(url, binary=True)
    if data[:5] == b"%PDF-":
        return pdf_text(data)
    if data[:2] == b"PK":
        return docx_text(data)
    return data.decode("utf-8", "replace")


def main() -> None:
    _, rows = load_ledger()
    ledger = {r["record_id"]: r for r in rows}
    recs = [r for r in load_base() if r["official_url"].startswith("https://dcregs.dc.gov")
            and ledger[r["id"]]["decision"] != "remove"]
    updates, evidence, chapters = {}, {}, {}
    for rec in recs:
        m = re.match(r"(\d+) DCMR § (\d+[A-Z]?)", rec["citation"])
        sec = f"{m[1]}-{m[2]}"
        url = rec["official_url"]
        try:
            if url not in chapters:
                chapters[url] = chapter_rows(url)
            row = chapters[url].get(sec)
            if not row:
                updates[rec["id"]], evidence[rec["id"]] = failed(url, f"section {sec} not in official chapter list")
                continue
            head, file_url, date = row
            text = " ".join(file_text(file_url).split())
        except FetchError as exc:
            updates[rec["id"]], evidence[rec["id"]] = failed(url, str(exc))
            continue
        want = norm(rec["title"].split("—", 1)[-1])
        heading_ok = norm(head) == want or norm(head) in norm(rec["title"])
        if re.search(r"\b(repealed|reserved)\b", head, re.I):
            status, decision, reason = "repealed_or_reserved", "remove", f"Official DCMR lists {sec} as '{head}'"
        elif heading_ok and len(text) > 200:
            status, decision = "verified_official", "keep"
            reason = (f"Section {sec} and heading '{head}' confirmed in official DCMR chapter list; "
                      "archived record had no operative text, official section text stored as evidence")
        else:
            status, decision = "text_differs", "pending"
            reason = f"Official DCMR heading '{head}' does not match record title, or section text missing"
        updates[rec["id"]] = dict(decision=decision, verification_status=status, reason=reason,
                                  official_url=url, verified_on=TODAY, latest_amendment=date)
        evidence[rec["id"]] = dict(official_url=file_url, fetched_on=TODAY, overlap=None,
                                   sha256=hashlib.sha256(text.encode()).hexdigest(),
                                   excerpt=text[:1500], replaces_placeholder_evidence=True)
    save(updates, evidence, "dc")
    print("done", summarize(updates))


if __name__ == "__main__":
    main()
