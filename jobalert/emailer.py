"""Send the new-matches report through Resend (https://resend.com)."""
import html
import os

import requests


def build_email(new_jobs, site_url=""):
    n = len(new_jobs)
    subject = f"{n} new job match{'es' if n != 1 else ''} for you"
    rows = []
    for j in new_jobs:
        warn = ""
        if j["blockers"]:
            warn = f'<div style="color:#b45309;font-size:13px">Check: {html.escape(", ".join(j["blockers"]))}</div>'
        if j.get("quals"):
            warn += f'<div style="color:#6b7280;font-size:13px">To get: {html.escape(", ".join(j["quals"]))}</div>'
        meta = " · ".join(x for x in [j["employer"], j["location"], j["source"]] if x)
        closing = f' · closes {html.escape(j["closing"])}' if j.get("closing") else ""
        rows.append(f"""
<tr><td style="padding:12px 0;border-bottom:1px solid #e5e7eb">
  <div style="font-size:12px;font-weight:700;color:#166534">{'MSc POSITION' if j.get('kind') == 'grad' else 'MATCH'} {j['score']}/100{(' · commutable' if j.get('kind') == 'grad' else ' · reachable by transit') if j['near'] else ''}</div>
  <a href="{html.escape(j['url'])}" style="font-size:16px;font-weight:600;color:#14532d">{html.escape(j['title'])}</a>
  <div style="color:#4b5563;font-size:14px">{html.escape(meta)}{closing}</div>
  {warn}
</td></tr>""")
    site = f'<p><a href="{html.escape(site_url)}">See every open role on your job site</a></p>' if site_url else ""
    body = f"""<div style="font-family:Arial,sans-serif;max-width:640px">
<h2 style="color:#14532d">{html.escape(subject)}</h2>
<p>These roles appeared since the last check and score well against your skills.</p>
<table style="width:100%;border-collapse:collapse">{''.join(rows)}</table>
{site}
<p style="color:#6b7280;font-size:12px">Sent automatically twice a day. Scores are a rough keyword match, so always read the posting.</p>
</div>"""
    text = "\n\n".join(f"{j['score']}/100  {j['title']} — {j['employer']}, {j['location']}\n{j['url']}" for j in new_jobs)
    if site_url:
        text += f"\n\nAll roles: {site_url}"
    return subject, body, text


def send(new_jobs, site_url=""):
    key = os.environ.get("RESEND_API_KEY")
    to = os.environ.get("ALERT_EMAIL_TO")
    sender = os.environ.get("ALERT_EMAIL_FROM", "Job Alerts <onboarding@resend.dev>")
    if not key or not to:
        print("Email skipped: RESEND_API_KEY or ALERT_EMAIL_TO not set.")
        return False
    subject, body, text = build_email(new_jobs, site_url)
    r = requests.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {key}"},
        json={"from": sender, "to": [a.strip() for a in to.split(",")],
              "subject": subject, "html": body, "text": text},
        timeout=30,
    )
    if r.status_code >= 300:
        print(f"Email failed: {r.status_code} {r.text[:300]}")
        return False
    print(f"Email sent: {subject}")
    return True
