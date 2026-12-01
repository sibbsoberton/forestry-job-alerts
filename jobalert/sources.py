"""Fetch job listings from public job boards.

Each fetcher returns a list of dicts with keys:
  id, title, employer, location, url, source, posted, closing, summary
A fetcher that fails raises; run.py catches it so one broken site never stops the others.
Only boards whose pages are public and readable without logging in are used, and every
request waits a couple of seconds so we stay polite.
"""
import hashlib
import re
import time
from urllib.parse import urljoin, quote_plus

import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (personal job alert; twice daily) python-requests",
    "Accept-Language": "en-CA,en;q=0.9",
}
PAUSE = 2.0


def _get(url, session):
    time.sleep(PAUSE)
    r = session.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.text


def _clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def _job(source, title, url, employer="", location="", posted="", closing="", summary=""):
    url = url.split(";jsessionid")[0]
    key = re.sub(r"[?#].*$", "", url) if "jobbank" not in url else url.split("?")[0]
    return {
        "id": hashlib.sha1(key.encode()).hexdigest()[:16],
        "title": _clean(title),
        "employer": _clean(employer),
        "location": _clean(location),
        "url": url,
        "source": source,
        "posted": _clean(posted),
        "closing": _clean(closing),
        "summary": _clean(summary)[:1500],
    }


# ---------------------------------------------------------------- Conservation Ontario
# One table listing openings at all 36 conservation authorities (TRCA, CVC, Halton, Hamilton...).
CO_URL = "https://conservationontario.ca/careers"


def parse_conservation_ontario(html, base=CO_URL):
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for tr in soup.select("table tr"):
        tds = tr.find_all("td")
        if len(tds) < 6:
            continue
        a = tds[1].find("a")
        if not a or not a.get("href"):
            continue
        cells = [_clean(td.get_text(" ")) for td in tds]
        jobs.append(_job(
            "Conservation Ontario",
            a.get_text(" "),
            urljoin(base, a["href"]),
            employer=cells[3] if len(cells) > 3 else "",
            location=cells[5] if len(cells) > 5 else "",
            posted=cells[0],
            closing=cells[6] if len(cells) > 6 else "",
            summary=" ".join(cells[3:6]),
        ))
    return jobs


def fetch_conservation_ontario(cfg, session):
    return parse_conservation_ontario(_get(CO_URL, session))


# ---------------------------------------------------------------- Job Bank (Government of Canada)
JB_SEARCH = "https://www.jobbank.gc.ca/jobsearch/jobsearch?searchstring={q}&locationstring={loc}&sort=D"


def parse_jobbank(html, base="https://www.jobbank.gc.ca"):
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for a in soup.select('a[href*="/jobsearch/jobposting/"]'):
        title_el = a.select_one(".noctitle")
        if title_el:
            # Drop tags like "On site" / "New" that sit inside the title span
            for extra in title_el.select(".job-source, .telework, .new, .flag"):
                extra.decompose()
            title = title_el.get_text(" ")
        else:
            title = re.split(r"\b(January|February|March|April|May|June|July|August|"
                             r"September|October|November|December)\b", a.get_text(" "))[0]
        date = a.select_one(".date")
        biz = a.select_one(".business")
        loc = a.select_one(".location")
        loc_text = loc.get_text(" ") if loc else ""
        if not loc:
            m = re.search(r"Location\s+(.+?)(?:\s+Salary|\s+Job Bank|$)", _clean(a.get_text(" ")))
            loc_text = m.group(1) if m else ""
        loc_text = re.sub(r"^\s*Location\s*", "", _clean(loc_text))
        jobs.append(_job(
            "Job Bank",
            title,
            urljoin(base, a["href"]),
            employer=biz.get_text(" ") if biz else "",
            location=loc_text,
            posted=date.get_text(" ") if date else "",
            summary=a.get_text(" "),
        ))
    return jobs


def fetch_jobbank(cfg, session):
    jobs = []
    terms = cfg.get("jobbank_terms") or cfg["search_terms"][:5]
    for loc in cfg.get("jobbank_locations", ["Toronto, ON"]):
        for q in terms:
            html = _get(JB_SEARCH.format(q=quote_plus(q), loc=quote_plus(loc)), session)
            jobs += parse_jobbank(html)
    return jobs


# ---------------------------------------------------------------- GoodWork.ca
GW_PAGES = ["https://www.goodwork.ca/jobs", "https://www.goodwork.ca/jobs/2", "https://www.goodwork.ca/jobs/3"]


def parse_goodwork(html, base="https://www.goodwork.ca"):
    soup = BeautifulSoup(html, "html.parser")
    jobs, seen = [], set()
    for a in soup.select('a[href*="/jobs/"]'):
        href = urljoin(base, a["href"])
        if not re.search(r"/jobs/[a-z0-9-]+-\d+/?$", href) or href in seen:
            continue
        title = _clean(a.get_text(" "))
        if not title:
            continue
        seen.add(href)
        # The text right after the link reads ", full-time, Employer, City, Province"
        tail = ""
        for sib in a.next_siblings:
            if getattr(sib, "name", None) in ("a", "br", "p", "div", "li"):
                break
            tail += sib.get_text(" ") if hasattr(sib, "get_text") else str(sib)
        parts = [p.strip() for p in tail.split(",") if p.strip()]
        employer = parts[1] if len(parts) > 1 else ""
        location = ", ".join(parts[2:]) if len(parts) > 2 else ""
        jobs.append(_job("GoodWork", title, href, employer=employer, location=location, summary=tail))
    return jobs


def fetch_goodwork(cfg, session):
    jobs = []
    for url in GW_PAGES:
        jobs += parse_goodwork(_get(url, session))
    return jobs


# ---------------------------------------------------------------- ECOWorks (ECO Canada)
EW_PAGES = [
    "https://ecoworks.eco.ca/jobs/in-toronto-ontario-canada",
    "https://ecoworks.eco.ca/jobs/in-hamilton-ontario-canada",
    "https://ecoworks.eco.ca/jobs/indigenous-opportunities/in-toronto-ontario-canada",
]


def parse_ecoworks(html, base="https://ecoworks.eco.ca"):
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for h in soup.find_all(["h2", "h3"]):
        a = h.find("a", href=re.compile(r"/jobs/\d+"))
        if not a:
            continue
        employer = location = ""
        meta = ""
        # Walk forward until the next job heading to collect company/location links
        for el in h.find_all_next():
            if el.name in ("h2", "h3") and el.find("a", href=re.compile(r"/jobs/\d+")):
                break
            if el.name == "a":
                href = el.get("href", "")
                if "/companies/" in href and not employer:
                    employer = el.get_text(" ")
                elif re.search(r"/jobs/in-[a-z-]+", href) and not location:
                    location = el.get_text(" ")
        parent = h.parent
        if parent is not None:
            meta = parent.get_text(" ")
        jobs.append(_job("ECOWorks", a.get_text(" "), urljoin(base, a["href"]),
                         employer=employer, location=location, summary=meta))
    return jobs


def fetch_ecoworks(cfg, session):
    jobs = []
    for url in EW_PAGES:
        jobs += parse_ecoworks(_get(url, session))
    return jobs


SOURCES = {
    "Conservation Ontario": fetch_conservation_ontario,
    "Job Bank": fetch_jobbank,
    "GoodWork": fetch_goodwork,
    "ECOWorks": fetch_ecoworks,
}


def fetch_all(cfg):
    """Return (jobs, status) where status maps source name -> 'ok (N)' or an error string."""
    session = requests.Session()
    all_jobs, status = [], {}
    for name, fn in SOURCES.items():
        try:
            found = fn(cfg, session)
            all_jobs += found
            status[name] = f"ok ({len(found)} listings)"
        except Exception as e:  # keep going if one site is down or changed
            status[name] = f"failed: {type(e).__name__}: {str(e)[:120]}"
    # De-duplicate by id
    uniq = {}
    for j in all_jobs:
        uniq.setdefault(j["id"], j)
    return list(uniq.values()), status
