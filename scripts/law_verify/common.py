"""Shared helpers for verifying law-database records against official sources.

Each jurisdiction module produces, per record, an official current text fetched from the
publisher of record. `compare()` checks the archived operative evidence against that text,
and `ledger_update()` writes the outcome into verification_ledger.csv. Evidence (URL, fetch
date, SHA-256 of the official text, and the matching excerpt) is stored per jurisdiction in
research_audit/current-law-review/official_evidence/<slug>.json.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import pathlib
import re
import subprocess
import time
import unicodedata

try:  # use the OS trust store (fills in intermediates some state sites omit); TLS stays verified
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

import requests
from bs4 import BeautifulSoup

ROOT = pathlib.Path(__file__).resolve().parents[2]
AUDIT = ROOT / "research_audit" / "current-law-review"
LEDGER = AUDIT / "verification_ledger.csv"
BASE = AUDIT / "law_database_base_2026-11-18.json"
EVIDENCE_DIR = AUDIT / "official_evidence"
CACHE = pathlib.Path("/tmp/law_verify_cache")
TODAY = dt.date.today().isoformat()

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
# LAW_HONEST_UA=1 identifies the verifier plainly instead (some state sites, e.g. rules.sos.ga.gov,
# refuse the browser-like string but serve a plainly identified client).
if __import__("os").environ.get("LAW_HONEST_UA"):
    UA = "eleng-290-law-verifier/1.0 (+https://github.com/isabelleqian/eleng-290-web-crawler)"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA, "Accept-Encoding": "gzip, deflate"})

MATCH_THRESHOLD = 0.8
AMENDED_THRESHOLD = 0.3  # same section, substantially the same text, but amended wording
REPEAL_RE = re.compile(r"\b(repealed|\[reserved\]|reserved\.|removed and reserved|expired|transferred to)\b", re.I)


# ---------------------------------------------------------------- fetching
DEAD_HOSTS: set[str] = set()  # hosts that timed out this run; later requests fail fast


def fetch(url: str, *, binary: bool = False, delay: float = 0.4, retries: int = 3, **kw):
    """GET with an on-disk cache; returns text (or bytes) or raises."""
    CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256((url + json.dumps(kw, sort_keys=True)).encode()).hexdigest()
    path = CACHE / key
    if path.exists():
        data = path.read_bytes()
        return data if binary else data.decode("utf-8", "replace")
    host = re.sub(r"^https?://([^/]+).*$", r"\1", url).lower()
    if host in DEAD_HOSTS:
        raise FetchError(f"{url}: host timed out earlier this run")
    last = None
    for attempt in range(retries):
        try:
            resp = SESSION.get(url, timeout=30, **kw)
            if resp.status_code == 200:
                path.write_bytes(resp.content)
                time.sleep(delay)
                if binary:
                    return resp.content
                resp.encoding = resp.encoding or resp.apparent_encoding
                text = resp.text
                path.write_bytes(text.encode("utf-8"))
                return text
            last = f"HTTP {resp.status_code}"
            if resp.status_code in (403, 404, 410):
                break
        except (requests.ConnectTimeout, requests.ReadTimeout) as exc:
            last = repr(exc)
            DEAD_HOSTS.add(host)
            break
        except requests.RequestException as exc:  # network hiccup
            last = repr(exc)
        time.sleep(2 * (attempt + 1))
    raise FetchError(f"{url}: {last}")


class FetchError(RuntimeError):
    pass


def html_text(html: str | bytes, selector: str | None = None) -> str:
    soup = BeautifulSoup(html, "lxml")  # bytes: bs4 detects BOM/charset (e.g. UTF-16 pages)
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    node = soup.select_one(selector) if selector else None
    return (node or soup).get_text(" ", strip=True)


def rendered(url: str) -> str | None:
    """Text of the page as rendered by render.js (headless Chromium), if available."""
    path = CACHE / ("r_" + hashlib.sha256(url.encode()).hexdigest())
    return html_text(path.read_bytes()) if path.exists() else None


def docx_text(data: bytes) -> str:
    import zipfile
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read("word/document.xml").decode("utf-8", "replace")
    xml = re.sub(r"</w:p>", "\n", xml)
    return re.sub(r"<[^>]+>", "", xml)


def office_text(data: bytes, suffix: str) -> str:
    """Legacy .doc / .rtf via LibreOffice headless."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        src = pathlib.Path(tmp) / f"in{suffix}"
        src.write_bytes(data)
        subprocess.run(["soffice", "--headless", "--convert-to", "txt:Text", "--outdir", tmp, str(src)],
                       capture_output=True, timeout=180)
        out = pathlib.Path(tmp) / "in.txt"
        return out.read_text("utf-8", "replace") if out.exists() else ""


def any_text(data: bytes, url: str = "", selector: str | None = None) -> str:
    """Extract text from PDF, .docx, legacy .doc, RTF or HTML bytes."""
    if data[:5] == b"%PDF-":
        return pdf_text(data)
    if len(data) > 4 and data[1] == 0 and data[3] == 0:  # UTF-16LE without BOM (sdlegislature.gov)
        data = data.decode("utf-16-le", "replace").encode("utf-8")
    if data[:2] == b"PK":
        return docx_text(data)
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return office_text(data, ".doc")
    if data[:5] == b"{\\rtf":
        return office_text(data, ".rtf")
    return html_text(data, selector)


def pdf_text(data: bytes) -> str:
    import shutil
    if shutil.which("pdftotext"):
        out = subprocess.run(["pdftotext", "-layout", "-", "-"], input=data, capture_output=True, timeout=120)
        return out.stdout.decode("utf-8", "replace")
    from pypdf import PdfReader  # fallback when poppler isn't installed
    return "\n".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(data)).pages)


# ---------------------------------------------------------------- comparison
def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").casefold()
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = re.sub(r"[‐-―]", "-", s)
    s = re.sub(r"[^a-z0-9§]+", " ", s)
    return " ".join(s.split())


def shingles(words: list[str], n: int = 6) -> set[tuple[str, ...]]:
    return {tuple(words[i:i + n]) for i in range(max(1, len(words) - n + 1))}


def compare(evidence: str, official: str) -> float:
    """Share of the archived evidence's 6-word shingles found in the official text."""
    ev, off = norm(evidence), norm(official)
    if not ev:
        return 0.0
    if ev in off:
        return 1.0
    ew = ev.split()
    sh = shingles(ew)
    osh = shingles(off.split())
    return len(sh & osh) / len(sh) if sh else 0.0


def excerpt(evidence: str, official: str, width: int = 1200) -> str:
    """Return the slice of the official text that best matches the start of the evidence."""
    flat = " ".join(official.split())
    probe = " ".join(evidence.split()[:8])
    idx = norm(flat).find(norm(probe))
    if idx < 0:
        return flat[:width]
    # map normalised offset approximately back onto flat text
    ratio = len(flat) / max(1, len(norm(flat)))
    start = max(0, int(idx * ratio) - 50)
    return flat[start:start + width]


def assess(rec: dict, official: str, url: str, *, amended: str = "", effective: str = "",
           removed: bool = False) -> dict:
    """Turn one fetched official text into a ledger update + evidence entry."""
    score = compare(rec["operative_evidence"], official)
    head = official[:400]
    flat = " ".join(official.split())
    if removed or (len(flat) < 600 and REPEAL_RE.search(head)):
        status, decision = "repealed_or_reserved", "remove"
        reason = "Official current text shows the section repealed, reserved or removed"
    elif score >= MATCH_THRESHOLD:
        status, decision = "verified_official", "keep"
        reason = f"Archived operative text matches official current text (overlap {score:.2f})"
    elif score >= AMENDED_THRESHOLD and len(rec["operative_evidence"].split()) >= 25:
        status, decision = "verified_amended", "keep"
        reason = (f"Section in force on official site; wording changed since the archived crawl "
                  f"(overlap {score:.2f}); official current text stored as evidence")
    else:
        status, decision = "text_differs", "pending"
        reason = f"Section exists on official site but archived text differs (overlap {score:.2f}); needs manual review"
    upd = dict(decision=decision, verification_status=status, reason=reason, official_url=url,
               verified_on=TODAY, latest_amendment=amended, effective_date=effective)
    ev = dict(official_url=url, fetched_on=TODAY, overlap=round(score, 3),
              sha256=hashlib.sha256(official.encode()).hexdigest(),
              excerpt=excerpt(rec["operative_evidence"], official))
    return upd, ev


def failed(url: str, why: str) -> tuple[dict, None]:
    return dict(decision="pending", verification_status="fetch_failed",
                reason=f"Official source not retrieved: {why}"[:300], official_url=url,
                verified_on=TODAY), None


# ---------------------------------------------------------------- ledger / evidence io
def load_base() -> list[dict]:
    return json.loads(BASE.read_text(encoding="utf-8"))["records"]


def load_ledger() -> tuple[list[str], list[dict]]:
    with LEDGER.open(encoding="utf-8", newline="") as fh:
        rd = csv.DictReader(fh)
        return rd.fieldnames, list(rd)


def save(updates: dict[str, dict], evidence: dict[str, dict], slug: str) -> None:
    fields, rows = load_ledger()
    for row in rows:
        u = updates.get(row["record_id"])
        if u and row["decision"] != "remove":  # never resurrect removed bills
            for k, v in u.items():
                if v is not None:
                    row[k] = v
    with LEDGER.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    path = EVIDENCE_DIR / f"{slug}.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    old.update({k: v for k, v in evidence.items() if v})
    path.write_text(json.dumps(dict(sorted(old.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def summarize(updates: dict[str, dict]) -> str:
    from collections import Counter
    return str(Counter(u["verification_status"] for u in updates.values()))
