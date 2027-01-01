"""The "Picks" tab: hand-picked roles from the daily web sweep, read from picks.yaml."""
import html
from datetime import date

GROUPS = [
    ("apply", "Apply to these", "Realistic fits, soonest deadline first."),
    ("stretch", "Stretch roles", "They ask for more experience than you'd have, or are hard to reach. Apply only if you have time."),
    ("student", "Only if you start an MSc", "These require being a full-time student again next fall."),
    ("watch", "Watch for", "Not open yet, or posted without a date."),
]


def _closes(p):
    c = str(p.get("closes") or "open").strip()
    try:
        return date.fromisoformat(c)
    except ValueError:
        return None


def current(picks, today=None):
    """Drop picks whose closing date has passed; sort by closing date (open-ended last)."""
    today = today or date.today()
    keep = [p for p in picks or [] if p.get("title") and p.get("url") and (_closes(p) is None or _closes(p) >= today)]
    return sorted(keep, key=lambda p: (_closes(p) or date(9999, 1, 1), p["title"]))


def _card(p, today):
    c = _closes(p)
    if c:
        days = (c - today).days
        due = f"Closes {c.strftime('%b %-d, %Y')}" + (" (today)" if days == 0 else f" (in {days} days)" if days <= 14 else "")
        hot = days <= 7
    else:
        due, hot = "No closing date", False
    rows = ""
    for key, label in (("pay", "Pay"), ("dates", "Dates"), ("where", "Where"), ("work", "The work"),
                       ("needs", "Asks for"), ("note", "Note")):
        if p.get(key):
            rows += f"<dt>{label}</dt><dd>{html.escape(str(p[key]))}</dd>"
    added = str(p.get("added") or "")
    new = added and (today - date.fromisoformat(added)).days <= 2 if added[:4].isdigit() else False
    return f"""<article class="pick">
  <h3><a href="{html.escape(p['url'])}" target="_blank" rel="noopener">{html.escape(p['title'])}</a>{' <span class="tag new">New</span>' if new else ''}</h3>
  <p class="meta">{html.escape(p.get('employer', ''))}</p>
  <p class="due{' hot' if hot else ''}">{due}</p>
  <dl>{rows}</dl>
</article>"""


def render_tab(picks, today=None):
    today = today or date.today()
    items = current(picks, today)
    if not items:
        return "<p>No hand-picked roles right now.</p>", 0
    out = []
    for key, heading, blurb in GROUPS:
        group = [p for p in items if (p.get("group") or "apply") == key]
        if group:
            out.append(f'<section class="picks"><h2>{heading}</h2><p class="sub">{blurb}</p>'
                       + "".join(_card(p, today) for p in group) + "</section>")
    return "\n".join(out), len(items)
