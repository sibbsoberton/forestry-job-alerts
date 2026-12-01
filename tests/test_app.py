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
