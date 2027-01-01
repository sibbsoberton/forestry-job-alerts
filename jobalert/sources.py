"""Fetch job listings from public job boards.

Each fetcher returns a list of dicts with keys:
  id, title, employer, location, url, source, posted, closing, summary
A fetcher that fails raises; run.py catches it so one broken site never stops the others.
Only boards whose pages are public and readable without logging in are used, and every
request waits a couple of seconds so we stay polite.
"""
import hashlib
import os
import re
import time
from urllib.parse import urljoin, quote_plus, unquote
import html as _html

import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (personal job alert; twice daily) python-requests",
    "Accept-Language": "en-CA,en;q=0.9",
}
PAUSE = 2.0


def _request(session, method, url, **kw):
    """One polite request, retried once after a pause if the site says "too many requests"."""
    kw.setdefault("timeout", 30)
    kw["headers"] = {**HEADERS, **kw.get("headers", {})}
    for attempt in range(2):
        time.sleep(PAUSE if attempt == 0 else 20)
        r = session.request(method, url, **kw)
        if r.status_code not in (429, 502, 503):
            break
    r.raise_for_status()
    return r


def _get(url, session):
    return _request(session, "GET", url).text


def _clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def _job(source, title, url, employer="", location="", posted="", closing="", summary="", same_page=False):
    url = url.split(";jsessionid")[0]
    key = re.sub(r"[?#].*$", "", url) if "jobbank" not in url else url.split("?")[0]
    if same_page:  # several roles listed on one page share a URL, so tell them apart by title
        key += "|" + _clean(title).lower()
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
    jobs, errors, tries = [], [], 0
    terms = cfg.get("jobbank_terms") or cfg["search_terms"][:5]
    try:
        _get("https://www.jobbank.gc.ca/jobsearch/", session)
    except Exception:
        pass
    for loc in cfg.get("jobbank_locations", ["Toronto"]):
        for q in terms:
            tries += 1
            try:
                time.sleep(4)  # Job Bank asks for 5 seconds between requests
                html = _get(JB_SEARCH.format(q=quote_plus(q), loc=quote_plus(loc)), session)
                jobs += parse_jobbank(html)
            except Exception as e:
                code = getattr(getattr(e, "response", None), "status_code", "")
                errors.append(f"{q}/{loc}: {type(e).__name__} {code}")
    if errors and len(errors) == tries:
        raise RuntimeError("all searches failed, e.g. " + errors[0])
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
        # Usually ", full-time, Employer, City, Province", but the job type is sometimes missing
        if parts and re.match(r"(full|part)[- ]time|contract|seasonal|temporary|casual|intern|volunteer|"
                              r"permanent|term|summer|freelance", parts[0], re.I):
            parts = parts[1:]
        employer = parts[0] if parts else ""
        location = ", ".join(parts[1:])
        jobs.append(_job("GoodWork", title, href, employer=employer, location=location, summary=tail))
    return jobs


def fetch_goodwork(cfg, session):
    jobs = []
    for url in GW_PAGES:
        jobs += parse_goodwork(_get(url, session))
    return jobs


# ---------------------------------------------------------------- Generic pages
# Many small employers just list openings on a web page. These helpers pull roles out of
# any page in three ways: structured JobPosting data, links that look like job postings,
# and (for simple pages) headings.
import json  # noqa: E402

JOB_WORDS = re.compile(
    r"(technician|assistant|coordinator|crew|steward|forest|ecolog|arborist|intern|student|"
    r"seasonal|summer|specialist|planner|analyst|officer|worker|leader|labourer|gardener|"
    r"naturalist|biolog|botan|field|conservation|restoration|environment|tree|nursery|park|"
    r"m\.?sc|master|graduate|ph\.?d|position)", re.I)
SKIP_TEXT = re.compile(r"^(apply|apply now|read more|learn more|view|details|more|share|next|previous|"
                       r"sign in|log in|search|home|careers?|jobs?|employment)$", re.I)


def parse_jsonld(html, source, employer="", location=""):
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except Exception:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for it in items:
            if not isinstance(it, dict) or it.get("@type") != "JobPosting":
                continue
            org = it.get("hiringOrganization") or {}
            loc = it.get("jobLocation") or {}
            if isinstance(loc, list):
                loc = loc[0] if loc else {}
            addr = (loc.get("address") or {}) if isinstance(loc, dict) else {}
            where = ", ".join(x for x in [addr.get("addressLocality", ""), addr.get("addressRegion", "")] if x)
            desc = BeautifulSoup(it.get("description") or "", "html.parser").get_text(" ")
            jobs.append(_job(source, it.get("title", ""), it.get("url") or "",
                             employer=(org.get("name") if isinstance(org, dict) else "") or employer,
                             location=where or location, posted=it.get("datePosted", ""),
                             closing=it.get("validThrough", "")[:10], summary=desc))
    return [j for j in jobs if j["title"] and j["url"]]


def _link_title(a):
    for attr in ("aria-label", "title"):
        if a.get(attr) and not SKIP_TEXT.match(a[attr].strip()):
            return a[attr]
    text = _clean(a.get_text(" "))
    if text and not SKIP_TEXT.match(text):
        h = a.find(["h2", "h3", "h4", "strong"])
        return h.get_text(" ") if h else text
    # A bare "Apply" link: use the nearest heading before it
    h = a.find_previous(["h2", "h3", "h4"])
    return h.get_text(" ") if h else ""


def parse_links(html, base, source, pattern, employer="", location="", context_tags=("li", "tr", "article", "div")):
    soup = BeautifulSoup(html, "html.parser")
    rx = re.compile(pattern)
    jobs, seen = [], set()
    for a in soup.find_all("a", href=True):
        href = urljoin(base, a["href"]).split("#")[0]
        if not rx.search(href) or href in seen:
            continue
        title = _clean(_link_title(a))
        if not title or len(title) > 160:
            continue
        seen.add(href)
        # The surrounding row/card: climb until it holds more than just the link text
        box, link_len = a, len(_clean(a.get_text(" ")))
        for _ in range(4):
            box = box.find_parent(list(context_tags))
            if box is None or len(_clean(box.get_text(" "))) > link_len + 15:
                break
        context = _clean(box.get_text(" "))[:600] if box else title
        emp, loc = employer, location
        if box:  # job boards often link the company and the town next to the title
            c = box.find("a", href=re.compile(r"/compan(y|ies)/"))
            w = box.find("a", href=re.compile(r"/jobs/in-[a-z-]+"))
            emp = _clean(c.get_text(" ")) if c else emp
            loc = _clean(w.get_text(" ")) if w else loc
        jobs.append(_job(source, title, href, employer=emp, location=loc, summary=context))
    return jobs


def parse_headings(html, base, source, employer="", location=""):
    """For one-page job lists: each job-like heading becomes a role on that page."""
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for h in soup.find_all(["h2", "h3", "h4"]):
        title = _clean(h.get_text(" "))
        if not (4 < len(title) < 90) or not JOB_WORDS.search(title) or "?" in title or "!" in title:
            continue
        body = []
        for sib in h.find_next_siblings():
            if sib.name in ("h2", "h3", "h4"):
                break
            body.append(sib.get_text(" "))
        link = h.find("a", href=True)
        url = urljoin(base, link["href"]) if link else base
        jobs.append(_job(source, title, url, employer=employer, location=location,
                         summary=" ".join(body), same_page=not link))
    return jobs


def parse_page(html, page):
    base, src = page["url"], page["name"]
    emp, loc = page.get("employer", ""), page.get("location", "")
    jobs = parse_jsonld(html, src, emp, loc)
    if page.get("links"):
        jobs += parse_links(html, base, src, page["links"], emp, loc)
    if page.get("headings"):
        jobs += parse_headings(html, base, src, emp, loc)
    uniq = {}
    for j in jobs:
        uniq.setdefault(j["id"], j)
    return list(uniq.values())


# Public pages read with the generic helpers above. "links" is a pattern that job-posting
# links match; "headings" means roles are listed as headings on the page itself.
ICIMS = r"/jobs/\d+/[^/]+/job"
PAGES = [
    # Cities and regions (iCIMS job boards; the in_iframe view is plain HTML)
    {"name": "Region of Peel", "url": "https://careers-peelregion.icims.com/jobs/search?ss=1&in_iframe=1",
     "links": ICIMS, "employer": "Region of Peel", "location": "Peel Region (Brampton/Mississauga)"},
    {"name": "City of Brampton", "url": "https://careersff-brampton.icims.com/jobs/search?ss=1&in_iframe=1",
     "links": ICIMS, "employer": "City of Brampton", "location": "Brampton"},
    # Conservation Halton's page answers 403 to GitHub's servers every run, so it's on the watch list instead.
    # Non-profits
    {"name": "LEAF", "url": "https://www.yourleaf.org/employment-opportunities",
     "links": r"yourleaf\.org/(?!employment-opportunities)[a-z0-9-]*(leader|assistant|coordinator|intern|"
              r"technician|manager|crew-member|position|officer|specialist)(-\d+)?/?$",
     "employer": "LEAF", "location": "Toronto"},
    {"name": "Canadian Institute of Forestry", "url": "https://www.cif-ifc.org/job-board/", "headings": True,
     "links": r"cif-ifc\.org/job[s-]?/|cif-ifc\.org/job-board/.+"},
    {"name": "Mississaugas of the Credit FN job board", "url": "https://www.mncfn.ca/job-board", "headings": True,
     "location": "Hamilton area"},
    # Consulting
    {"name": "Dillon Consulting", "url": "https://external-dillon.icims.com/jobs/search?ss=1&in_iframe=1",
     "links": ICIMS, "employer": "Dillon Consulting"},
    {"name": "City of Mississauga", "url": "https://jobs.mississauga.ca/search/?q=&sortColumn=referencedate&sortDirection=desc",
     "links": r"jobs\.mississauga\.ca/job/[^/]+/\d+", "employer": "City of Mississauga", "location": "Mississauga"},
    # Utilities (utility forestry / vegetation management)
    {"name": "Hydro One", "url": "https://jobs.hydroone.com/search/?q=forestry",
     "links": r"jobs\.hydroone\.com/job/[^/]+/\d+", "employer": "Hydro One"},
    {"name": "Hydro One", "url": "https://jobs.hydroone.com/search/?q=vegetation",
     "links": r"jobs\.hydroone\.com/job/[^/]+/\d+", "employer": "Hydro One"},
    # Specialised boards
    {"name": "CharityVillage", "url": "https://charityvillage.com/search/?search=forestry&location=Ontario",
     "links": r"charityvillage\.com/jobs/[a-z0-9-]+", "pause": 10},
    {"name": "CharityVillage", "url": "https://charityvillage.com/search/?search=conservation&location=Ontario",
     "links": r"charityvillage\.com/jobs/[a-z0-9-]+", "pause": 10},
    {"name": "CharityVillage", "url": "https://charityvillage.com/search/?search=ecology&location=Ontario",
     "links": r"charityvillage\.com/jobs/[a-z0-9-]+", "pause": 10},
]
EW_CITIES = ["toronto", "hamilton", "mississauga", "brampton", "vaughan", "markham", "burlington",
             "oakville", "richmond-hill", "north-york", "pickering"]
for city in EW_CITIES:
    PAGES.append({"name": "ECOWorks", "url": f"https://ecoworks.eco.ca/jobs/in-{city}-ontario-canada",
                  "links": r"ecoworks\.eco\.ca/jobs/\d{4,}-", "location": city.replace("-", " ").title()})
PAGES.append({"name": "ECOWorks", "url": "https://ecoworks.eco.ca/jobs/indigenous-opportunities/in-ontario-canada",
              "links": r"ecoworks\.eco\.ca/jobs/\d{4,}-"})


def parse_ecoworks(html, base="https://ecoworks.eco.ca"):
    """Kept for the tests: ECOWorks via the generic link reader."""
    return parse_page(html, {"name": "ECOWorks", "url": base, "links": r"ecoworks\.eco\.ca/jobs/\d{4,}-"})


# ---------------------------------------------------------------- Sitemaps (SAP SuccessFactors sites)
def parse_sf_sitemap(xml, source, employer, keep=None, default_location="", strip_towns=()):
    """SuccessFactors job URLs look like /job/Forestry-Data-Collector-Toronto-ON/123456/."""
    jobs = []
    for loc in re.findall(r"<loc>\s*([^<]+?)\s*</loc>", xml):
        loc = _html.unescape(loc)  # sitemaps escape & as &amp;
        m = re.search(r"/job/([^/]+)/(\d+)/?$", loc)
        if not m:
            continue
        slug = unquote(m.group(1))  # e.g. %2C -> ,  %28 -> (
        if keep and not re.search(keep, slug):
            continue
        words = re.sub(r"\s+[A-Z]\d[A-Z]\s?\d[A-Z]\d$", "", slug.replace("-", " "))  # postal code
        place = default_location
        m2 = re.search(r"\s+ON$", words)
        if m2:
            words = words[:m2.start()]
            place = words.split(" ")[0]  # these sites put the town first
            for town in strip_towns:  # ...so take it off the title too
                if words.lower().startswith(town.lower() + " "):
                    place, words = town, words[len(town) + 1:]
                    break
        jobs.append(_job(source, words, loc, employer=employer,
                         location=place + (", ON" if m2 else ""), summary=slug.replace("-", " ")))
    return jobs


def fetch_toronto(cfg, session):
    xml = _get("https://jobs.toronto.ca/sitemap.xml", session)
    return parse_sf_sitemap(xml, "City of Toronto", "City of Toronto", default_location="Toronto",
                            strip_towns=("Toronto", "North York", "Scarborough", "Etobicoke"))


def fetch_davey(cfg, session):
    xml = _get("https://jobs.davey.com/sitemap.xml", session)
    towns = ("Hamilton", "Pickering", "Vaughan", "Toronto", "Mississauga", "Brampton", "Markham", "Oakville",
             "Burlington", "Richmond Hill", "Oshawa", "Whitby", "Ajax", "Milton", "Newmarket", "Aurora", "Concord")
    return parse_sf_sitemap(xml, "Davey Tree", "Davey Tree", keep=r"-ON(-|$)", strip_towns=towns)


def fetch_halton(cfg, session):
    xml = _get("https://careers.halton.ca/sitemap.xml", session)
    return parse_sf_sitemap(xml, "Halton Region", "Halton Region", default_location="Halton Region (Oakville)")


def fetch_richmondhill(cfg, session):
    xml = _get("https://jobs.richmondhill.ca/sitemap.xml", session)
    return parse_sf_sitemap(xml, "City of Richmond Hill", "City of Richmond Hill", default_location="Richmond Hill",
                            strip_towns=("Richmond Hill",))


# U of T posts hundreds of jobs; keep only titles that could fit (labs, research, field, GIS, grounds).
UOFT_KEEP = (r"(?i)techni|research-assist|lab|ecolog|forest|environment|gis|geospatial|greenhouse|botan|"
             r"biolog|field|conserv|sustainab|grounds|arbor|horticult|garden|herbarium|chemist|analyst-research")


def fetch_uoft(cfg, session):
    xml = _get("https://jobs.utoronto.ca/sitemap.xml", session)
    return parse_sf_sitemap(xml, "University of Toronto", "University of Toronto", keep=UOFT_KEEP,
                            default_location="Toronto", strip_towns=("Toronto", "Mississauga", "Scarborough"))


# ---------------------------------------------------------------- Applicant-tracking APIs
def fetch_workable_btc(cfg, session):
    r = _request(session, "POST", "https://apply.workable.com/api/v3/accounts/bruce-trail-conservancy/jobs",
                     json={"query": "", "location": [], "department": [], "worktype": [], "remote": []},
                     headers={"Accept": "application/json"})
    jobs = []
    for it in r.json().get("results", []):
        loc = it.get("location") or {}
        where = ", ".join(x for x in [loc.get("city"), loc.get("region")] if x)
        jobs.append(_job("Bruce Trail Conservancy", it.get("title", ""),
                         f"https://apply.workable.com/bruce-trail-conservancy/j/{it.get('shortcode')}/",
                         employer="Bruce Trail Conservancy", location=where or "Hamilton / Niagara Escarpment",
                         posted=(it.get("published") or "")[:10], summary=it.get("department") or ""))
    return jobs


def _workday(session, host, tenant, site, search, source, employer, url_base=None, location=""):
    """url_base: job links on *.myworkdaysite.com sites live under /recruiting/{tenant}/{site}."""
    r = _request(session, "POST", f"https://{host}/wday/cxs/{tenant}/{site}/jobs",
                 json={"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": search},
                 headers={"Accept": "application/json"})
    base = url_base or f"https://{host}/{site}"
    jobs = []
    for it in r.json().get("jobPostings", []):
        loc = it.get("locationsText", "")
        jobs.append(_job(source, it.get("title", ""), f"{base}{it.get('externalPath', '')}",
                         employer=employer, location=f"{location} ({loc})" if location and loc else (loc or location),
                         posted=it.get("postedOn", "")))
    return jobs


def fetch_burlington(cfg, session):
    """City of Burlington (Workday). One empty search returns every opening (usually under 20)."""
    host = "wd10.myworkdaysite.com"
    return _workday(session, host, "cityofburlington", "cob", "", "City of Burlington", "City of Burlington",
                    url_base=f"https://{host}/recruiting/cityofburlington/cob", location="Burlington")


# BambooHR boards publish a plain JSON list at /careers/list
def parse_bamboohr(data, source, employer, base, default_location=""):
    jobs = []
    for it in (data or {}).get("result", []):
        title = re.sub(r"^\s*Job ID\s*#?\s*\d+\s*:\s*", "", it.get("jobOpeningName") or "")
        loc = it.get("location") or {}
        where = ", ".join(x for x in [loc.get("city"), loc.get("state")] if x) or default_location
        jobs.append(_job(source, title, f"{base}/careers/{it.get('id')}", employer=employer, location=where,
                         summary=" ".join(x for x in [it.get("departmentLabel"), it.get("employmentStatusLabel")] if x)))
    return [j for j in jobs if j["title"]]


def fetch_hamilton(cfg, session):
    base = "https://cityofhamilton.bamboohr.com"
    r = _request(session, "GET", f"{base}/careers/list", headers={"Accept": "application/json"})
    return parse_bamboohr(r.json(), "City of Hamilton", "City of Hamilton", base, "Hamilton")


# ADP Workforce Now career centres have a public JSON list of openings
ADP_LIST = ("https://workforcenow.adp.com/mascsr/default/careercenter/public/events/staffing/v1/job-requisitions"
            "?cid={cid}&timeStamp={ts}&lang=en_CA&ccId=19000101_000001&locale=en_CA&$top=200")
ADP_JOB = ("https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html"
           "?cid={cid}&ccId=19000101_000001&jobId={jid}&lang=en_CA")


def parse_adp(data, source, employer, cid, default_location=""):
    jobs = []
    for it in (data or {}).get("jobRequisitions", []):
        cities = [((l.get("address") or {}).get("cityName") or "") for l in it.get("requisitionLocations") or []]
        jobs.append(_job(source, it.get("requisitionTitle", ""), ADP_JOB.format(cid=cid, jid=it.get("itemID", "")),
                         employer=employer, location=", ".join(c for c in cities if c) or default_location,
                         posted=(it.get("postDate") or "")[:10]))
    return [j for j in jobs if j["title"]]


def _adp(session, cid, source, employer, default_location):
    r = _request(session, "GET", ADP_LIST.format(cid=cid, ts=int(time.time() * 1000)),
                 headers={"Accept": "application/json"})
    return parse_adp(r.json(), source, employer, cid, default_location)


def fetch_markham(cfg, session):
    return _adp(session, "04bf51f8-d2dd-4641-ba92-183522f6e8b3", "City of Markham", "City of Markham", "Markham")


def fetch_torontozoo(cfg, session):
    return _adp(session, "6bc020f1-8e3a-4ed0-afc7-34ff5157fca2", "Toronto Zoo", "Toronto Zoo", "Scarborough (Toronto)")


def fetch_rbg(cfg, session):
    return _adp(session, "76eeb72b-7d47-43bd-905c-9bd7ab75fdb2", "Royal Botanical Gardens",
                "Royal Botanical Gardens", "Burlington / Hamilton")


def fetch_onterris(cfg, session):
    jobs = []
    for term in ("Ontario",):
        jobs += _workday(session, "onterris.wd1.myworkdayjobs.com", "onterris", "ONT", term,
                         "Onterris (Matrix Solutions)", "Onterris / Matrix Solutions")
    return jobs


def parse_dayforce_feed(data, source, employer, base):
    """Dayforce's public job feed. The field names vary a little between versions."""
    items = data.get("Data", data) if isinstance(data, dict) else data
    if isinstance(items, dict):
        items = items.get("JobPostings") or items.get("Jobs") or []
    jobs = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        title = it.get("JobTitle") or it.get("Title") or it.get("PostingTitle") or ""
        pid = it.get("JobReqId") or it.get("JobPostingId") or it.get("Id") or ""
        url = it.get("JobPostingUrl") or it.get("Url") or (f"{base}/jobs/{pid}" if pid else base)
        loc = it.get("City") or it.get("Location") or it.get("JobLocation") or ""
        if isinstance(loc, dict):
            loc = loc.get("City") or ""
        desc = BeautifulSoup(it.get("JobDescription") or it.get("Description") or "", "html.parser").get_text(" ")
        jobs.append(_job(source, title, url, employer=employer, location=str(loc),
                         posted=str(it.get("PostingStartDate") or "")[:10],
                         closing=str(it.get("PostingExpiryDate") or "")[:10], summary=desc))
    return [j for j in jobs if j["title"]]


def _dayforce(session, company, source, employer):
    time.sleep(PAUSE)
    r = session.get(f"https://www.dayforcehcm.com/api/{company}/V1/JobFeeds",
                    params={"internalJobBoardCode": "CANDIDATEPORTAL", "includeActivePostingOnly": "true"},
                    headers={**HEADERS, "Accept": "application/json"}, timeout=30)
    r.raise_for_status()
    return parse_dayforce_feed(r.json(), source, employer,
                               f"https://jobs.dayforcehcm.com/en-US/{company}/CANDIDATEPORTAL")


def fetch_trca(cfg, session):
    return _dayforce(session, "trca", "TRCA", "Toronto and Region Conservation Authority")


def fetch_evergreen(cfg, session):
    return _dayforce(session, "evergreen", "Evergreen", "Evergreen")


def fetch_adzuna(cfg, session):
    """Optional: Adzuna's free job-search API (adds roles from many boards, including Indeed-style
    listings). Only runs if ADZUNA_APP_ID and ADZUNA_APP_KEY are set as GitHub secrets."""
    app_id, key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    if not app_id or not key or os.environ.get("SKIP_ADZUNA") == "true":
        return None
    # Kept deliberately small: one call per area per run (2 per run, 4 a day), because
    # Adzuna's free plan has a tight request limit. Change the areas in config.yaml.
    jobs = []
    for area in cfg.get("adzuna_searches", [])[:3]:
        time.sleep(PAUSE)  # no automatic retry here: every request counts against the limit
        r = session.get("https://api.adzuna.com/v1/api/jobs/ca/search/1", timeout=30, params={
            "app_id": app_id, "app_key": key, "what_or": area["what_or"], "where": area["where"],
            "distance": area.get("km", 40), "max_days_old": 14, "results_per_page": 50,
            "sort_by": "date", "content-type": "application/json"})
        r.raise_for_status()
        for it in r.json().get("results", []):
            jobs.append(_job("Adzuna", it.get("title", ""), it.get("redirect_url", ""),
                             employer=(it.get("company") or {}).get("display_name", ""),
                             location=(it.get("location") or {}).get("display_name", ""),
                             posted=(it.get("created") or "")[:10],
                             summary=BeautifulSoup(it.get("description", ""), "html.parser").get_text(" ")))
    return jobs


def fetch_pages(cfg, session):
    """Returns {source name: (jobs, error)} for every generic page."""
    results = {}
    for page in PAGES:
        jobs, err = results.get(page["name"], ([], None))
        try:
            time.sleep(page.get("pause", 0))
            jobs = jobs + parse_page(_get(page["url"], session), page)
        except Exception as e:
            err = err or f"{type(e).__name__}: {str(e)[:100]}"
        results[page["name"]] = (jobs, err)
    return results


SOURCES = {
    "Conservation Ontario": fetch_conservation_ontario,
    "Job Bank": fetch_jobbank,
    "GoodWork": fetch_goodwork,
    "City of Toronto": fetch_toronto,
    "TRCA": fetch_trca,
    "Evergreen": fetch_evergreen,
    "Bruce Trail Conservancy": fetch_workable_btc,
    "Onterris (Matrix Solutions)": fetch_onterris,
    "Davey Tree": fetch_davey,
    "City of Hamilton": fetch_hamilton,
    "City of Burlington": fetch_burlington,
    "City of Markham": fetch_markham,
    "Royal Botanical Gardens": fetch_rbg,
    "Toronto Zoo": fetch_torontozoo,
    "Halton Region": fetch_halton,
    "City of Richmond Hill": fetch_richmondhill,
    "University of Toronto": fetch_uoft,
    "Adzuna": fetch_adzuna,
}


def fetch_all(cfg):
    """Return (jobs, status) where status maps source name -> 'ok (N)' or an error string."""
    session = requests.Session()
    all_jobs, status = [], {}
    for name, fn in SOURCES.items():
        try:
            found = fn(cfg, session)
            if found is None:
                status[name] = "skipped this run" if os.environ.get("SKIP_ADZUNA") == "true" else "off (no API key set)"
                continue
            all_jobs += found
            status[name] = f"ok ({len(found)} listings)"
        except Exception as e:  # keep going if one site is down or changed
            status[name] = f"failed: {type(e).__name__}: {str(e)[:120]}"
    for name, (found, err) in fetch_pages(cfg, session).items():
        all_jobs += found
        if found:
            status[name] = f"ok ({len(found)} listings)" + (f", one page failed: {err}" if err else "")
        else:
            status[name] = f"failed: {err}" if err else "ok (0 listings)"
    uniq, seen = {}, set()
    for j in all_jobs:
        same = (re.sub(r"\W+", "", j["title"].lower()), re.sub(r"\W+|inc$|ltd$", "", j["employer"].lower())[:12])
        if j["id"] in uniq or (j["employer"] and same in seen):
            continue
        seen.add(same)
        uniq[j["id"]] = j
    return list(uniq.values()), status
