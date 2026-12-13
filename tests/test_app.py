import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jobalert import sources  # noqa: E402
from jobalert.score import score_job  # noqa: E402

FX = Path(__file__).parent / "fixtures"
CFG = yaml.safe_load((ROOT / "config.yaml").read_text())


def by_title(jobs):
    return {j["title"]: j for j in jobs}


def test_conservation_ontario():
    jobs = by_title(sources.parse_conservation_ontario((FX / "co.html").read_text()))
    assert len(jobs) == 4
    j = jobs["Seasonal Forestry Technician"]
    assert j["employer"] == "Hamilton Conservation Authority"
    assert j["location"] == "Ancaster" and j["closing"] == "2027-01-15"
    assert j["url"].startswith("https://conservationontario.ca/wp-content")


def test_jobbank():
    jobs = by_title(sources.parse_jobbank((FX / "jobbank.html").read_text()))
    j = jobs["forestry technician"]
    assert j["location"] == "Mississauga (ON)" and j["employer"] == "City Tree Care Inc."
    assert "jsessionid" not in j["url"]
    assert jobs["logging and forestry labourer"]["location"] == "Westville (NS)"


def test_goodwork():
    jobs = by_title(sources.parse_goodwork((FX / "goodwork.html").read_text()))
    assert len(jobs) == 2
    j = jobs["Urban Forest Stewardship Coordinator"]
    assert j["employer"] == "LEAF" and "Toronto" in j["location"]


def test_ecoworks():
    jobs = by_title(sources.parse_ecoworks((FX / "ecoworks.html").read_text()))
    j = jobs["GIS and Remote Sensing Technician (Drone)"]
    assert j["employer"] == "Acme Eco" and j["location"] == "Hamilton, ON, CA"
    assert jobs["Environmental Specialist"]["employer"] == "Enbridge"


def s(title, location="Toronto", summary=""):
    return score_job({"title": title, "location": location, "summary": summary}, CFG)["score"]


def test_scoring_order():
    good = s("Seasonal Forestry Technician", "Ancaster", "QGIS plot surveys")
    far = s("Ecological Restoration Field Crew", "Utopia")
    off = s("Senior Manager, Finance", "Burlington")
    assert good >= CFG["alert_threshold"]
    assert far < good
    assert off < CFG["show_threshold"]
    assert s("GIS and Remote Sensing Technician (Drone)", "Hamilton") >= CFG["alert_threshold"]
    assert s("Urban Forest Stewardship Coordinator") >= CFG["alert_threshold"]


def test_toronto_sitemap():
    jobs = sources.parse_sf_sitemap((FX / "toronto_sitemap.xml").read_text(), "City of Toronto",
                                    "City of Toronto", default_location="Toronto")
    titles = [j["title"] for j in jobs]
    assert len(jobs) == 2 and any("Forestry Data Collector" in t for t in titles)
    assert all("Toronto" in j["location"] for j in jobs)


def test_icims():
    page = {"name": "Region of Peel", "url": "https://careers-peelregion.icims.com/jobs/search?ss=1&in_iframe=1",
            "links": sources.ICIMS, "employer": "Region of Peel", "location": "Peel Region"}
    jobs = by_title(sources.parse_page((FX / "icims.html").read_text(), page))
    assert set(jobs) == {"Student - Natural Heritage Technician", "Accountant"}
    j = jobs["Student - Natural Heritage Technician"]
    assert j["employer"] == "Region of Peel" and "Brampton" in j["summary"]


def test_headings_and_jsonld():
    page = {"name": "Conservation Halton", "url": "https://www.conservationhalton.ca/about-us/employment/",
            "headings": True, "employer": "Conservation Halton", "location": "Burlington / Milton"}
    jobs = by_title(sources.parse_page((FX / "headings.html").read_text(), page))
    assert "Seasonal Forestry Technician" in jobs and "Benefits of working here" not in jobs
    assert "Current Opportunities" not in jobs
    lead = jobs["Restoration Crew Lead"]
    assert lead["employer"] == "Green Org" and lead["location"] == "Hamilton, ON" and lead["closing"] == "2027-02-01"
    # Two roles on the same page must get different ids
    assert len({j["id"] for j in jobs.values()}) == len(jobs)


def test_dayforce_feed():
    data = {"Data": [{"JobTitle": "Seasonal Restoration Technician", "JobReqId": 101, "City": "Vaughan",
                      "JobDescription": "<p>Planting crews</p>", "PostingExpiryDate": "2027-01-10T00:00:00"}]}
    jobs = sources.parse_dayforce_feed(data, "TRCA", "TRCA", "https://jobs.dayforcehcm.com/en-US/trca/CANDIDATEPORTAL")
    assert jobs[0]["title"] == "Seasonal Restoration Technician" and jobs[0]["location"] == "Vaughan"
    assert jobs[0]["url"].endswith("/jobs/101") and jobs[0]["closing"] == "2027-01-10"


def test_far_markers():
    assert s("Farm team worker", "", "Centre Burlington, Nova Scotia") < CFG["show_threshold"]
    assert s("Land Stewardship Assistant", "Dundas / Niagara Escarpment") >= CFG["alert_threshold"]


from jobalert import grad  # noqa: E402


def g(title, summary=""):
    return grad.score_grad({"title": title, "summary": summary, "employer": "", "location": ""})["score"]


def test_grad_scoring():
    good = g("Funded MSc position: urban forest growth modelling", "University of Toronto, stipend provided")
    far = g("MSc position in boreal forest ecology", "Lakehead University, Thunder Bay, funded")
    us = g("MS assistantship in silviculture", "University of Minnesota, Minnesota, USA. $30,000 stipend")
    phd = g("PhD position in forest genomics", "University of Toronto")
    notgrad = g("Forestry Technician", "Toronto")
    assert good >= 50 and far >= 50 and us >= 50 and phd < 35 and notgrad == 0
    assert good > far  # commutable schools still rank a little higher
    assert g("Research fellowship for graduate students: Costa Rica", "forest ecology funded") < 40
    assert g("MSc in European Forestry", "University of Eastern Finland, scholarship") < 40
    assert g("MSc position in freshwater fish ecology", "UBC, funded") < 40  # not about forests
    assert g("MSc in freshwater science", "UBC Department of Forest and Conservation Sciences, funded") < 40
    assert g("MS position on Gulf of Maine kelp", "Northeastern University, New England, funded") == 35
    assert g("Maîtrise en sylviculture", "Université Laval, Québec, bourse") >= 50
    assert g("MS position in forest ecology", "New Mexico State University, funded") >= 50


def test_grad_cef_and_csv():
    html = """<div><p>Date limite2026-12-22</p><p><a href="/uploads/Actualit%c3%a9/Offre_569306_en.pdf">MS assistantship
    in silviculture</a></p><p>Parue mardi le 8 décembre 2026</p><p>University of Minnesota, Minnesota, USA</p></div>
    <div><p>Date limite2027-01-15</p><p><a href="/uploads/Actualit%c3%a9/Offre_755755_fr.pdf">Maîtrise semis plantés</a>
    <a href="/uploads/Actualit%c3%a9/Offre_755755_en.pdf">MSc on planted seedling survival</a></p>
    <p>Université Laval, Québec, Canada</p></div>"""
    items = grad.parse_cef(html, "https://www.cef-cfr.ca/index.php?n=x")
    assert len(items) == 2
    titles = {i["title"] for i in items}
    assert "MSc on planted seedling survival" in titles  # English version kept
    mn = [i for i in items if "569306" in i["url"]][0]
    assert mn["closing"] == "2026-12-22" and grad.score_grad(mn)["score"] >= 50
    text = ("title,university,city_state,degree,field,deadline,source_url\n"
            "MS Assistantship in Lowland Conifer Regeneration,University of Minnesota,\"St. Paul, MN\",MS,"
            "Forestry,2026-12-22,https://example.edu/a\n"
            "MS in Water Chemistry,Utah State University,\"Logan, UT\",MS,Hydrology,2027-01-01,https://example.edu/b\n")
    rows = grad.parse_assistantship_csv(text)
    assert len(rows) == 1 and rows[0]["location"] == "St. Paul, MN, USA" and rows[0]["closing"] == "2026-12-22"
    assert grad.score_grad(rows[0])["score"] >= 40


def test_grad_feeds():
    wp = [{"title": {"rendered": "Funded MSc position &#8211; urban green spaces"}, "link": "https://csee-scee.ca/job/x/",
           "content": {"rendered": "<p>McMaster University, Hamilton</p>"}, "date": "2026-11-20T10:00:00"}]
    items = grad.parse_wp_json(wp, "CSEE job board")
    assert items[0]["title"] == "Funded MSc position – urban green spaces" and "McMaster" in items[0]["summary"]
    rss = """<?xml version="1.0"?><rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>
    <item><title>MS or PhD in forest remote sensing, University of Guelph</title><link>https://eeb.uconn.edu/2026/11/30/x/</link>
    <pubDate>Mon, 30 Nov 2026 12:00:00 +0000</pubDate><content:encoded><![CDATA[<p>Funded. LiDAR and drones.</p>]]></content:encoded></item>
    </channel></rss>"""
    items = grad._rss(rss, "UConn EEB opportunities list")
    assert items[0]["url"].startswith("https://eeb.uconn.edu") and "LiDAR" in items[0]["summary"]
    assert grad.score_grad(items[0])["score"] >= 50


def test_quals_do_not_lower_score():
    base = score_job({"title": "Seasonal Forestry Technician", "location": "Hamilton", "summary": ""}, CFG)
    withq = score_job({"title": "Seasonal Forestry Technician", "location": "Hamilton",
                       "summary": "Chainsaw certificate, First Aid and a valid G licence required"}, CFG)
    assert withq["score"] == base["score"]
    assert {"Chainsaw certificate", "First Aid/CPR", "G licence"} <= set(withq["quals"])


def test_bamboohr_adp_and_workday_links():
    from jobalert.sources import parse_bamboohr, parse_adp, parse_sf_sitemap, UOFT_KEEP
    bh = {"result": [{"id": "2488", "jobOpeningName": "Job ID #32369: Urban Forest Health Technician ",
                      "departmentLabel": "Public Works", "employmentStatusLabel": "Temporary, Full-Time",
                      "location": {"city": "Hamilton", "state": "Ontario"}}]}
    j = parse_bamboohr(bh, "City of Hamilton", "City of Hamilton", "https://cityofhamilton.bamboohr.com")[0]
    assert j["title"] == "Urban Forest Health Technician"
    assert j["url"] == "https://cityofhamilton.bamboohr.com/careers/2488"
    assert j["location"] == "Hamilton, Ontario"

    adp = {"jobRequisitions": [{"itemID": "9201221128249_50", "requisitionTitle": "Seasonal Forestry Worker",
                                "postDate": "2026-12-05T01:45:00",
                                "requisitionLocations": [{"address": {"cityName": "Markham"}}]}]}
    a = parse_adp(adp, "City of Markham", "City of Markham", "abc")[0]
    assert a["title"] == "Seasonal Forestry Worker" and a["location"] == "Markham"
    assert "jobId=9201221128249_50" in a["url"] and a["posted"] == "2026-12-05"

    xml = ("<urlset><url><loc>https://jobs.utoronto.ca/job/Toronto-Lab-Technician-ON/608716017/</loc></url>"
           "<url><loc>https://jobs.utoronto.ca/job/Toronto-Senior-Finance-Officer-ON/608541817/</loc></url></urlset>")
    u = parse_sf_sitemap(xml, "University of Toronto", "University of Toronto", keep=UOFT_KEEP, strip_towns=("Toronto",))
    assert [x["title"] for x in u] == ["Lab Technician"]


def test_grad_hides_phd_only_and_closed():
    from datetime import date
    item = {"title": "Fully Funded PhD Position in Remote Sensing and Boreal Forest Restoration",
            "summary": "University of Calgary, Alberta. Funded. MS students also welcome to ask", "employer": "",
            "location": "Calgary, Alberta, USA"}
    assert grad.score_grad(item)["score"] < 40  # PhD in the title, no MS in the title
    row = {"title": "Graduate assistantship in forest ecology", "summary": "University of Maine, funded",
           "employer": "", "location": "Orono, Maine, USA", "degree": "PhD"}
    assert grad.score_grad(row)["score"] < 40
    row["degree"] = "MS or PhD"
    assert grad.score_grad(row)["score"] >= 50
    assert grad._closed("2026-12-01", date(2026, 12, 13)) == "2026-12-01"
    assert grad._closed("Closes 1/15/27", date(2026, 12, 13)) == ""
    assert grad._closed("Open until filled", date(2026, 12, 13)) == ""
    past = dict(row, closing="2020-01-01")
    assert grad.score_grad(past)["score"] < 40


def test_cef_offer_without_msc_in_title():
    html = """<div><p>Deadline 2027-01-15</p><p><a href="/uploads/Actualit%c3%a9/Offre_755755_en.pdf">Forest
    Sciences - Project: Early survival and growth of planted seedlings</a></p><p>Université Laval, Québec</p></div>"""
    items = grad.parse_cef(html, "https://www.cef-cfr.ca/index.php?n=x")
    assert grad.score_grad(items[0])["score"] >= 50
