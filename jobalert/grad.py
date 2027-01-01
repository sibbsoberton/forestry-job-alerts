"""Funded MSc (and MSc/PhD) positions in forestry anywhere in Canada and the US.

Professors post openings for graduate students on department pages and on a few shared boards.
These are fetched like jobs, but scored with their own rules and shown on a separate tab.
Unlike jobs, there is no commuting limit: schools you could commute to only get a small bonus.
"""
import csv
from datetime import date
import io
import re
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup

from .sources import _get, _job, _clean, parse_page, parse_links

GRAD_WORDS = re.compile(r"\b(m\.?sc\.?f?|master'?s|masters|graduate (student|position|research|opportunit)|"
                        r"grad(uate)? student|ms position|m\.s\.|phd or msc|msc or phd|ms or phd|"
                        r"ms assistantship|ms/phd|ms or ph\.?d|"
                        r"graduate assistantship|graduate study offer|research assistantship|research stream|ma[iî]trise)\b", re.I)

# Schools you could commute to (GO/TTC/HSR) get a small bonus and a "Commutable" tag.
NEAR_SCHOOLS = {
    "university of toronto": 5, "u of t": 5, "uoft": 5, "utoronto": 5, "daniels": 5,
    "utsc": 5, "utm": 5, "toronto metropolitan": 5, "tmu": 5, "ryerson": 5, "york university": 5,
    "yorku": 5, "mcmaster": 5, "hamilton": 5, "guelph": 5, "uoguelph": 5, "waterloo": 3, "laurier": 3,
    "brock": 3, "ontario tech": 3,
}
# Places outside Canada and the US: these are hidden (Silas wants the US and Canada only).
ABROAD = re.compile(r"\b(europe|european|united kingdom|(?<!new )england|scotland|wales|ireland|germany|france|"
                    r"spain|portugal|italy|netherlands|belgium|switzerland|austria|sweden|norway|"
                    r"finland|denmark|poland|czech|australia|new zealand|china|japan|korea|india|"
                    r"brazil|chile|argentina|(?<!new )mexico|costa rica|peru|colombia|africa|kenya|"
                    r"indonesia|malaysia|singapore)\b", re.I)
CANADA = re.compile(r"\b(canada|ontario|qu[eé]bec|british columbia|alberta|manitoba|saskatchewan|"
                    r"nova scotia|new brunswick|newfoundland|yukon|nunavut|northwest territories|"
                    r"prince edward island)\b", re.I)
# A position must be about forests or trees to show on the tab.
FOREST_CORE = re.compile(r"(?<![a-z])(forest|for[eê]t|tree|arbre|silvicult|sylvicult|woodland|timber|"
                         r"canopy|dendro|agroforest|wood)", re.I)
TOPICS = {"forest": 25, "forêt": 25, "foret": 25, "tree": 18, "arbre": 18, "silvicult": 25, "sylvicult": 25,
          "urban forest": 10, "ecolog": 18, "écolog": 18, "regenerat": 12, "régénération": 12,
          "remote sensing": 20, "télédétection": 20, "lidar": 15, "drone": 15, "uav": 15, "uas": 10,
          "gis": 10, "conservation": 12, "restoration": 15, "biodiversity": 10, "carbon": 8,
          "wildfire": 10, "fire": 5, "invasive": 10, "soil": 8, "wetland": 10, "landscape": 8,
          "green space": 10, "greenspace": 10, "pest": 8, "insect": 6, "climate": 6, "indigenous": 6,
          "tribal": 6, "growth model": 12, "growth and yield": 12, "inventory": 8, "seedling": 10}
# Department names mention forestry even when the project doesn't ("Department of Forest and
# Conservation Sciences"), so they are taken out before looking for forest topics.
DEPT_NAMES = re.compile(r"(faculty|school|college|department|dept\.?|centre|center|institute) of [a-z&,' ]{0,40}?"
                        r"forest(ry|s)?( and [a-z]+( [a-z]+)?)?|forest and conservation sciences|"
                        r"forestry and (natural|environmental) [a-z]+|forestry, wildlife and environment|"
                        r"forest resources|nrcan|canadian forest service|forest service", re.I)
FUNDED = re.compile(r"\b(funded|funding|stipend|scholarship|assistantship|salary|bourse|financ|\$\s?\d)", re.I)


def _closed(closing, today=None):
    """Returns the closing date if it is already past, else "". Reads 2026-12-01 and 12/1/26 styles."""
    today = today or date.today()
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", closing or "")
    try:
        if m:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        else:
            m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b", closing or "")
            if not m:
                return ""
            y = int(m.group(3))
            d = date(y + 2000 if y < 100 else y, int(m.group(1)), int(m.group(2)))
    except ValueError:
        return ""
    return d.isoformat() if d < today else ""


def score_grad(item):
    text = " ".join([item["title"], item.get("summary", ""), item.get("employer", ""),
                     item.get("location", "")]).lower()
    topic_text = DEPT_NAMES.sub(" ", text)
    reasons = []
    if not GRAD_WORDS.search(text):
        return {"score": 0, "near": False, "reasons": ["not a graduate position"], "blockers": [], "quals": []}
    topic_hits = {w: v for w, v in TOPICS.items() if re.search(r"(?<![a-zé])" + re.escape(w), topic_text)}
    topic = sum(sorted(topic_hits.values(), reverse=True)[:3])
    if topic_hits:
        reasons.append("topic: " + ", ".join(topic_hits))
    near_hits = [w for w in NEAR_SCHOOLS if re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", text)]
    abroad = ABROAD.search(text)
    place = max((NEAR_SCHOOLS[w] for w in near_hits), default=0)
    if near_hits:
        reasons.append("commutable: " + near_hits[0])
    elif CANADA.search(text):
        reasons.append("Canada")
    funded = 10 if FUNDED.search(text) else 0
    if funded:
        reasons.append("funded")
    ms_words = r"m\.?sc|master|ma[iî]trise|\bm\.?s\b"
    phd_words = r"\bph\.?d\b|doctora"
    title, degree = item["title"].lower(), item.get("degree", "").lower()
    if degree:  # the US assistantships list says which degree each position is for
        phd_only = bool(re.search(phd_words, degree)) and not re.search(ms_words, degree)
    else:
        phd_only = ((bool(re.search(phd_words, title)) and not re.search(ms_words, title))
                    or (bool(re.search(phd_words, text)) and not re.search(ms_words, text)))
    if phd_only:
        reasons.append("PhD only")
    score = 25 + topic + place + funded - (25 if phd_only else 0)
    if not FOREST_CORE.search(topic_text):
        score = min(score, 35)  # hidden: not about forests or trees (grad_show_threshold is 40)
        reasons.append("not forestry")
    if phd_only:
        score = min(score, 35)  # hidden: Silas is looking for a master's
    closed = _closed(item.get("closing", ""))
    if closed:
        score = min(score, 35)  # hidden: the deadline has passed
        reasons.append("closed " + closed)
    if abroad and not near_hits and not CANADA.search(text):
        score = min(score, 35)  # hidden: outside Canada and the US
        reasons.append("outside Canada/US: " + abroad.group(0))
    return {"score": max(0, min(100, score)), "near": bool(near_hits), "reasons": reasons,
            "blockers": ["PhD only"] if phd_only else [], "quals": []}


def _rss(xml_text, source, default_employer=""):
    root = ET.fromstring(xml_text.encode() if isinstance(xml_text, str) else xml_text)
    items = []
    for it in root.iter("item"):
        title = it.findtext("title") or ""
        link = it.findtext("link") or ""
        desc = it.findtext("description") or ""
        enc = it.find("{http://purl.org/rss/1.0/modules/content/}encoded")
        body = BeautifulSoup((enc.text if enc is not None and enc.text else desc), "html.parser").get_text(" ")
        items.append(_job(source, title, link, employer=default_employer,
                          posted=(it.findtext("pubDate") or "")[5:16], summary=body))
    return items


def parse_wp_json(data, source):
    items = []
    for it in data if isinstance(data, list) else []:
        title = BeautifulSoup((it.get("title") or {}).get("rendered", ""), "html.parser").get_text(" ")
        body = BeautifulSoup((it.get("content") or {}).get("rendered", ""), "html.parser").get_text(" ")
        items.append(_job(source, title, it.get("link", ""), posted=(it.get("date") or "")[:10], summary=body))
    return items


CEF_URL = "https://www.cef-cfr.ca/index.php?n=Actualit%C3%A9.Emplois%C3%89tudes"


def parse_cef(html, base=CEF_URL):
    """Centre for Forest Research (Quebec) study offers: one PDF per offer, often in French and English.
    Keeps one entry per offer, the English one when there is one."""
    items = parse_links(html, base, "CEF study offers (Quebec + US)", r"/uploads/Actualit.*/Offre_\d+_(en|fr)\.pdf$")
    by_offer = {}
    for it in items:
        m = re.search(r"Offre_(\d+)_(en|fr)", it["url"])
        if m and (m.group(1) not in by_offer or m.group(2) == "en"):
            by_offer[m.group(1)] = it
    for it in by_offer.values():
        d = re.search(r"Date limite\s*(\d{4}-\d{2}-\d{2})", it["summary"])
        it["closing"] = d.group(1) if d else ""
        it["summary"] = "Graduate study offer. " + it["summary"]  # some titles don't say MSc
    return list(by_offer.values())


AGG_CSV = "https://nareshkhanal.com.np/grad-assistantships-usa/data/listings.csv"
FOREST_FIELD = re.compile(r"forest|tree|silvicult|woodland|timber|wildfire|fire ecol|agroforest|dendro", re.I)


def parse_assistantship_csv(text, source="US grad assistantships list"):
    """A community-kept spreadsheet of US graduate assistantships. Only forest-related rows are kept.
    Columns are found by name so small header changes don't break it."""
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        return []
    cols = {c: c.lower() for c in rows[0].keys() if c}

    def col(*words, avoid=()):
        for c, low in cols.items():
            if any(w in low for w in words) and not any(a in low for a in avoid):
                return c
        return None
    c_title = col("title", "position", "program")
    c_uni = col("university", "institution", "school")
    c_place = col("city", "location", "state")
    c_deadline = col("deadline")
    c_url = col("url", "link", avoid=("check",))
    c_start = col("start")
    c_degree = col("degree", "level")
    items = []
    for r in rows:
        blob = " ".join(v for v in r.values() if isinstance(v, str))
        if not FOREST_FIELD.search(blob):
            continue
        get = lambda c: (r.get(c) or "") if c else ""
        place = get(c_place)
        loc = f"{place}, USA" if place and "usa" not in place.lower() else place or "USA"
        it = _job(source, get(c_title), get(c_url) or AGG_CSV, employer=get(c_uni), location=loc,
                  closing=get(c_deadline), summary=blob)
        if get(c_start):
            it["summary"] = f"Start: {get(c_start)}. " + it["summary"]
        it["degree"] = get(c_degree)
        items.append(it)
    return items


# Department pages: "links" catches each posting; the page's school sets the location.
GRAD_PAGES = [
    {"name": "U of T Forestry (Daniels)", "url": "https://academic.daniels.utoronto.ca/forestry/?p=153",
     "links": r"\.pdf$|academic\.daniels\.utoronto\.ca/forestry/\?p=(?!153)\d+", "headings": True,
     "employer": "University of Toronto, Forestry", "location": "Toronto"},
    {"name": "U of T Forestry (Daniels)", "url": "https://academic.daniels.utoronto.ca/forestry/?p=9608",
     "links": r"\.pdf$", "headings": True,
     "employer": "University of Toronto, Forestry", "location": "Toronto"},
    {"name": "Guelph Environmental Sciences", "url":
     "https://ses.uoguelph.ca/programs/graduate-programs/graduate-student-positions-available",
     "links": r"ses\.uoguelph\.ca/(node|print)/\d+|ses\.uoguelph\.ca/.*position", "headings": True,
     "employer": "University of Guelph, School of Environmental Sciences", "location": "Guelph"},
    {"name": "Guelph Geography", "url": "https://geg.uoguelph.ca/graduate-opportunities",
     "links": r"geg\.uoguelph\.ca/.*(position|opportunit|node/\d+)", "headings": True,
     "employer": "University of Guelph, Geography", "location": "Guelph"},
    {"name": "Natural Resources Job Board (TAMU)", "url":
     "https://jobs.rwfm.tamu.edu/search/?keywords=assistantship&sort-by=KeywordRelevance",
     "links": r"jobs\.rwfm\.tamu\.edu/view-job/\?id=\d+"},
    {"name": "Natural Resources Job Board (TAMU)", "url":
     "https://jobs.rwfm.tamu.edu/search/?keywords=forestry+graduate&sort-by=KeywordRelevance",
     "links": r"jobs\.rwfm\.tamu\.edu/view-job/\?id=\d+"},
    # Forestry schools elsewhere in the US that post assistantships on one page
    {"name": "UVM Rubenstein School", "url": "https://www.uvm.edu/rsenr/graduate-assistantships-and-fellowships",
     "headings": True, "employer": "University of Vermont", "location": "Burlington, Vermont, USA"},
    # UMaine (blocks the app) and Purdue (no readable headings) come through the US assistantships list instead.
    {"name": "Auburn Forestry", "url": "https://cfwe.auburn.edu/research-assistantships-and-positions/",
     "headings": True, "employer": "Auburn University", "location": "Auburn, Alabama, USA"},
]

GRAD_FEEDS = [
    ("CSEE job board", "json", "https://csee-scee.ca/wp-json/wp/v2/job-listings?per_page=50"),
    ("UConn EEB opportunities list", "rss", "https://eeb.uconn.edu/category/opportunities/feed/"),
    ("CEF study offers (Quebec + US)", "cef", CEF_URL),
    ("US grad assistantships list", "csv", AGG_CSV),
]


def fetch_grad(session):
    """Returns (items, status). Each item has kind='grad'."""
    import json
    items, status = [], {}
    for page in GRAD_PAGES:
        found, err = [], None
        try:
            found = parse_page(_get(page["url"], session), page)
        except Exception as e:
            err = f"{type(e).__name__}: {str(e)[:100]}"
        prev = status.get(page["name"])
        n = len(found) + (int(re.search(r"\d+", prev).group()) if prev and prev.startswith("ok") else 0)
        status[page["name"]] = f"ok ({n} listings)" if not err or n else f"failed: {err}"
        items += found
    for name, kind, url in GRAD_FEEDS:
        try:
            text = _get(url, session)
            if kind == "json":
                found = parse_wp_json(json.loads(text), name)
            elif kind == "cef":
                found = parse_cef(text)
            elif kind == "csv":
                found = parse_assistantship_csv(text, name)
            else:
                found = _rss(text, name)
            status[name] = f"ok ({len(found)} listings)"
            items += found
        except Exception as e:
            status[name] = f"failed: {type(e).__name__}: {str(e)[:100]}"
    for it in items:
        it["kind"] = "grad"
        it["title"] = _clean(it["title"])
    return items, status
