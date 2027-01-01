import sys
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jobalert import picks  # noqa: E402


def test_expired_hidden_and_sorted():
    items = [
        {"title": "Late", "url": "u1", "closes": "2027-03-01"},
        {"title": "Gone", "url": "u2", "closes": "2026-12-01"},
        {"title": "Soon", "url": "u3", "closes": "2027-01-05"},
        {"title": "Whenever", "url": "u4", "closes": "open"},
    ]
    got = [p["title"] for p in picks.current(items, date(2027, 1, 1))]
    assert got == ["Soon", "Late", "Whenever"]


def test_render_and_escape():
    html, n = picks.render_tab([{"title": "A <b>", "url": "https://x", "closes": "2027-01-03",
                                "group": "stretch", "pay": "$1"}], date(2027, 1, 1))
    assert n == 1 and "A &lt;b&gt;" in html and "Stretch roles" in html and "in 2 days" in html


def test_picks_file_is_valid():
    data = yaml.safe_load((ROOT / "picks.yaml").read_text())
    groups = {g for g, *_ in picks.GROUPS}
    for p in data:
        assert p["title"] and p["url"].startswith("http") and p.get("group", "apply") in groups
        assert str(p["closes"]) == "open" or picks._closes(p)
