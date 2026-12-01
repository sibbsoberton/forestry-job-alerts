"""Funded MSc (and MSc/PhD) positions in forestry and related fields near the GTA and Hamilton.

Professors post openings for graduate students on department pages and on a few shared boards.
These are fetched like jobs, but scored with their own rules and shown on a separate tab.
"""
import re
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup

from .sources import _get, _job, _clean, parse_page

GRAD_WORDS = re.compile(r"\b(m\.?sc\.?f?|master'?s|masters|graduate (student|position|research|opportunit)|"
                        r"grad(uate)? student|ms position|m\.s\.|phd or msc|msc or phd|ms or phd|"
                        r"graduate assistantship|research stream)\b", re.I)

# Universities and towns you could commute to (GO/TTC/HSR), and a few worth knowing about.
NEAR_SCHOOLS = {
    "university of toronto": 25, "u of t": 25, "uoft": 25, "utoronto": 25, "daniels": 20,
    "utsc": 25, "utm": 25, "scarborough": 20, "mississauga": 20, "toronto metropolitan": 25,
    "tmu": 20, "ryerson": 20, "york university": 25, "yorku": 25, "mcmaster": 25, "hamilton": 20,
    "guelph": 22, "uoguelph": 22, "waterloo": 15, "laurier": 15, "brock": 12, "ontario tech": 15,
    "oshawa": 12, "toronto": 20,
}
FAR_SCHOOLS = {"trent": "Trent (Peterborough, ~2 h by bus)", "lakehead": "Lakehead (Thunder Bay)",
               "laurentian": "Laurentian (Sudbury)", "queen's": "Queen's (Kingston)",
               "carleton": "Carleton (Ottawa)", "ottawa": "Ottawa", "unb": "UNB (New Brunswick)",
               "ubc": "UBC (Vancouver)", "alberta": "Alberta", "laval": "Laval (Quebec)",
               "sault ste": "Sault Ste. Marie"}
TOPICS = {"forest": 25, "tree": 18, "silvicult": 25, "urban forest": 10, "ecolog": 18,
          "remote sensing": 20, "lidar": 15, "drone": 15, "uav": 15, "gis": 10, "conservation": 12,
          "restoration": 15, "biodiversity": 10, "carbon": 8, "wildfire": 10, "fire": 5,
          "invasive": 10, "soil": 8, "wetland": 10, "landscape": 8, "green space": 10,
          "greenspace": 10, "pest": 8, "insect": 6, "climate": 6, "indigenous": 6, "growth model": 12}
FUNDED = re.compile(r"\b(funded|funding|stipend|scholarship|assistantship|salary|\$\s?\d)", re.I)


def score_grad(item):
    text = " ".join([item["title"], item.get("summary", ""), item.get("employer", ""),
                     item.get("location", "")]).lower()
    reasons = []
    if not GRAD_WORDS.search(text):
        return {"score": 0, "near": False, "reasons": ["not a graduate position"], "blockers": [], "quals": []}
    topic_hits = {w: v for w, v in TOPICS.items() if re.search(r"(?<![a-z])" + re.escape(w), text)}
    topic = sum(sorted(topic_hits.values(), reverse=True)[:3])
    if topic_hits:
        reasons.append("topic: " + ", ".join(topic_hits))
    near_hits = [w for w in NEAR_SCHOOLS if re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", text)]
    far_hits = [label for w, label in FAR_SCHOOLS.items() if re.search(r"(?<![a-z])" + re.escape(w), text)]
    place = max((NEAR_SCHOOLS[w] for w in near_hits), default=0)
    if near_hits:
        reasons.append("commutable: " + near_hits[0])
    elif far_hits:
        place = -15
        reasons.append("farther: " + far_hits[0])
    else:
        place = -10
        reasons.append("location unclear")
    funded = 10 if FUNDED.search(text) else 0
    if funded:
        reasons.append("funded")
    phd_only = bool(re.search(r"\bph\.?d\b", text)) and not re.search(r"m\.?sc|master", text)
    if phd_only:
        reasons.append("PhD only")
    score = 20 + topic + place + funded - (25 if phd_only else 0)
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
    {"name": "UTM Urban Forest lab (Conway)", "url": "https://sites.utm.utoronto.ca/conway/node/71",
     "headings": True, "employer": "University of Toronto Mississauga", "location": "Mississauga"},
    {"name": "Natural Resources Job Board (TAMU)", "url": "https://jobs.rwfm.tamu.edu/search/?q=canada",
     "links": r"jobs\.rwfm\.tamu\.edu/view-job/\?id=\d+"},
]

GRAD_FEEDS = [
    ("CSEE job board", "json", "https://csee-scee.ca/wp-json/wp/v2/job-listings?per_page=50"),
    ("CanSEE job listings", "rss", "https://cansee.ca/category/job-listings/feed/"),
    ("UConn EEB opportunities list", "rss", "https://eeb.uconn.edu/category/opportunities/feed/"),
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
            found = parse_wp_json(json.loads(text), name) if kind == "json" else _rss(text, name)
            status[name] = f"ok ({len(found)} listings)"
            items += found
        except Exception as e:
            status[name] = f"failed: {type(e).__name__}: {str(e)[:100]}"
    for it in items:
        it["kind"] = "grad"
        it["title"] = _clean(it["title"])
    return items, status
