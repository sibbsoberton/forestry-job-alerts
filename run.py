"""Fetch jobs, score them, email new strong matches, and rebuild the site.

Run:  python run.py            (normal run)
      python run.py --no-email (build the site without sending email)
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from jobalert import emailer, site
from jobalert.grad import fetch_grad, score_grad
from jobalert.score import score_job
from jobalert.sources import fetch_all

ROOT = Path(__file__).parent
STATE = ROOT / "data" / "jobs.json"
OUT = ROOT / "public" / "index.html"
KEEP_DAYS = 60


def load_yaml(name):
    return yaml.safe_load((ROOT / name).read_text())


def main(send_email=True, jobs=None, status=None):
    cfg = load_yaml("config.yaml")
    watchlist = load_yaml("watchlist.yaml") or []
    picks = load_yaml("picks.yaml") if (ROOT / "picks.yaml").exists() else []
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if jobs is None:
        jobs, status = fetch_all(cfg)
        if cfg.get("grad_search", True):
            import requests
            grads, gstatus = fetch_grad(requests.Session())
            jobs += grads
            status.update({f"MSc: {k}": v for k, v in gstatus.items()})
    print("Sources:", json.dumps(status, indent=1))

    current, new_matches = [], []
    for j in jobs:
        grad = j.get("kind") == "grad"
        j.update(score_grad(j) if grad else score_job(j, cfg))
        show_at = cfg.get("grad_show_threshold", 35) if grad else cfg["show_threshold"]
        alert_at = cfg.get("grad_alert_threshold", 50) if grad else cfg["alert_threshold"]
        old = state.get(j["id"])
        j["first_seen"] = old["first_seen"] if old else now_iso
        j["emailed"] = old.get("emailed", False) if old else False
        j["new_this_run"] = old is None
        j["last_seen"] = now_iso
        state[j["id"]] = j
        if j["score"] >= show_at:
            current.append(j)
        if j["score"] >= alert_at and not j["emailed"]:
            new_matches.append(j)

    # Forget listings not seen for a long time
    cutoff = (now - timedelta(days=KEEP_DAYS)).isoformat()
    state = {k: v for k, v in state.items() if v.get("last_seen", "") >= cutoff}

    # If every source failed, keep showing the last known roles rather than an empty page
    if not jobs:
        recent = (now - timedelta(days=3)).isoformat()
        current = [v for v in state.values() if v["last_seen"] >= recent and v["score"] >= (
            cfg.get("grad_show_threshold", 35) if v.get("kind") == "grad" else cfg["show_threshold"])]

    if new_matches and send_email:
        new_matches.sort(key=lambda j: -j["score"])
        if emailer.send(new_matches, os.environ.get("SITE_URL", "")):
            for j in new_matches:
                state[j["id"]]["emailed"] = True
    print(f"{len(jobs)} listings fetched, {len(current)} shown, {len(new_matches)} new strong matches.")

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(site.render(current, status, watchlist, cfg["alert_threshold"], picks))
    STATE.parent.mkdir(exist_ok=True)
    for v in state.values():
        v.pop("new_this_run", None)
    STATE.write_text(json.dumps(state, indent=1, sort_keys=True))


if __name__ == "__main__":
    main(send_email="--no-email" not in sys.argv)
