"""Render the public job page (public/index.html)."""
import html
from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Toronto")


def _card(j, now_iso):
    is_new = j.get("first_seen", "")[:10] >= now_iso[:10] or j.get("new_this_run")
    meta = " · ".join(html.escape(x) for x in [j["employer"], j["location"]] if x)
    tags = []
    if is_new:
        tags.append('<span class="tag new">New</span>')
    if j["near"]:
        tags.append('<span class="tag near">' + ("Commutable" if j.get("kind") == "grad" else "Transit reachable") + '</span>')
    for b in j["blockers"]:
        tags.append(f'<span class="tag warn">{html.escape(b)}</span>')
    for q in j.get("quals", []):
        tags.append(f'<span class="tag get">Get: {html.escape(q)}</span>')
    dates = []
    if j.get("closing"):
        dates.append(f"Closes {html.escape(j['closing'])}")
    if j.get("posted"):
        dates.append(f"Posted {html.escape(j['posted'])}")
    dates.append(f"First seen {html.escape(j['first_seen'][:10])}")
    why = html.escape("; ".join(j["reasons"]))
    tier = "high" if j["score"] >= 50 else "mid" if j["score"] >= 40 else "low"
    return f"""
<article class="job {tier}" data-score="{j['score']}" data-near="{int(j['near'])}" data-new="{int(bool(is_new))}">
  <div class="score"><b>{j['score']}</b><span>/100</span><div class="bar"><i style="width:{j['score']}%"></i></div></div>
  <div class="body">
    <h3><a href="{html.escape(j['url'])}" target="_blank" rel="noopener">{html.escape(j['title'])}</a></h3>
    <p class="meta">{meta}</p>
    <p class="tags">{''.join(tags)}</p>
    <p class="small">{' · '.join(dates)} · via {html.escape(j['source'])}</p>
    <p class="why">Why: {why}</p>
  </div>
</article>"""


def render(jobs, status, watchlist, alert_threshold, picks=None):
    now = datetime.now(TZ)
    now_iso = now.isoformat()
    from .picks import render_tab
    picks_html, picks_n = render_tab(picks or [])
    everything = sorted(jobs, key=lambda j: (-j["score"], j["title"]))
    jobs = [j for j in everything if j.get("kind") != "grad"]
    grads = [j for j in everything if j.get("kind") == "grad"]
    cards = "\n".join(_card(j, now_iso) for j in jobs) or "<p>No matching roles open right now. Check back after the next update.</p>"
    grad_cards = "\n".join(_card(j, now_iso) for j in grads) or (
        "<p>No forestry MSc openings found right now. Professors post most funded positions "
        "between October and March for September starts.</p>")
    status_rows = "".join(f"<li><b>{html.escape(k)}</b>: {html.escape(v)}</li>" for k, v in status.items())
    watch = "".join(
        f'<li><b>{html.escape(w["name"])}</b> <span class="when">{html.escape(w["when"])}</span><br>'
        f'{html.escape(w["note"])} <a href="{html.escape(w["url"])}" target="_blank" rel="noopener">Open</a></li>'
        for w in watchlist)
    ok_count = sum(1 for v in status.values() if v.startswith("ok"))
    strong = sum(1 for j in jobs if j["score"] >= alert_threshold)
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Forestry Job Alerts</title>
<meta name="robots" content="noindex">
<style>
:root{{--bg:#f6f7f2;--card:#fff;--ink:#1c2a1f;--muted:#5d6b60;--line:#dfe5dc;--green:#2f6b3a;--light:#e3efe1;--warn:#9a5b00;--warnbg:#fdf0d9;--new:#1d4ed8;--newbg:#e0e9ff}}
@media (prefers-color-scheme:dark){{:root{{--bg:#121813;--card:#1a221c;--ink:#e6ede6;--muted:#9aaa9c;--line:#2c382e;--green:#7cc489;--light:#21352a;--warn:#f0b35a;--warnbg:#3a2c12;--new:#9db8ff;--newbg:#1e2a4a}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}}
main{{max-width:880px;margin:0 auto;padding:24px 16px 60px}}
h1{{font-size:26px;margin:0 0 4px}}.sub{{color:var(--muted);margin:0 0 18px}}
.stats{{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:16px}}.stat{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 14px}}.stat b{{font-size:20px;display:block}}
.filters{{display:flex;gap:14px;flex-wrap:wrap;align-items:center;margin:8px 0 14px;color:var(--muted)}}
.job{{display:flex;gap:14px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin-bottom:10px}}
.job.low{{opacity:.75}}.score{{min-width:64px;text-align:center}}.score b{{font-size:22px;color:var(--green)}}.score span{{color:var(--muted);font-size:12px}}
.bar{{height:5px;background:var(--light);border-radius:3px;margin-top:4px}}.bar i{{display:block;height:100%;background:var(--green);border-radius:3px}}
.body{{flex:1;min-width:0}}h3{{margin:0;font-size:17px}}h3 a{{color:var(--ink)}}.meta{{margin:2px 0;color:var(--muted)}}
.small,.why{{margin:2px 0;font-size:13px;color:var(--muted)}}.tags{{margin:4px 0}}
.tag{{display:inline-block;font-size:12px;padding:1px 8px;border-radius:99px;margin-right:4px;background:var(--light);color:var(--green)}}
.tag.get{{background:transparent;border:1px solid var(--line);color:var(--muted)}}.tag.warn{{background:var(--warnbg);color:var(--warn)}}.tag.new{{background:var(--newbg);color:var(--new);font-weight:700}}
section{{margin-top:30px}}section h2{{font-size:18px}}section li{{margin-bottom:8px}}.when{{color:var(--muted);font-size:13px}}
.pick{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-bottom:10px}}.pick h3{{display:flex;gap:8px;align-items:center;flex-wrap:wrap}}
.due{{margin:4px 0 8px;font-weight:700;color:var(--green)}}.due.hot{{color:var(--warn)}}
.pick dl{{margin:0;display:grid;grid-template-columns:6.5em 1fr;gap:3px 10px;font-size:14px}}.pick dt{{color:var(--muted)}}.pick dd{{margin:0}}
section.picks{{margin-top:18px}}
.tabs{{display:flex;gap:6px;margin:0 0 16px;border-bottom:1px solid var(--line)}}.tabs button{{font:inherit;font-weight:600;background:none;border:0;border-bottom:3px solid transparent;padding:8px 12px;color:var(--muted);cursor:pointer}}.tabs button[aria-selected=true]{{color:var(--ink);border-color:var(--green)}}
a{{color:var(--green)}}footer{{margin-top:30px;color:var(--muted);font-size:13px}}
</style></head><body><main>
<h1>Forestry and ecology job alerts</h1>
<p class="sub">Roles in the GTA and Hamilton area, scored against my skills. Updated {now.strftime('%b %-d, %Y at %-I:%M %p')} Toronto time.</p>
<nav class="tabs" role="tablist">
 <button role="tab" id="tPicks" aria-selected="true">Picks ({picks_n})</button>
 <button role="tab" id="tJobs" aria-selected="false">All jobs ({len(jobs)})</button>
 <button role="tab" id="tGrad" aria-selected="false">MSc positions ({len(grads)})</button>
</nav>
<div id="pPicks">
<p class="sub">Roles checked by hand in the daily web sweep, with what each one asks for. Past deadlines drop off automatically.</p>
{picks_html}
</div>
<div id="pJobs" hidden>
<div class="stats">
 <div class="stat"><b>{len(jobs)}</b>roles shown</div>
 <div class="stat"><b>{strong}</b>strong matches ({alert_threshold}+)</div>
 <div class="stat"><b>{sum(1 for j in jobs if j['near'])}</b>transit reachable</div>
</div>
<div class="filters">
 <label><input type="checkbox" id="fNear"> Transit reachable only</label>
 <label><input type="checkbox" id="fStrong"> Strong matches only</label>
 <label><input type="checkbox" id="fNew"> New today only</label>
</div>
<div id="list">{cards}</div>
<section><h2>Seasonal watch list</h2><p class="sub">Big seasonal hiring rounds that may not show up on the boards above.</p><ul>{watch}</ul></section>
</div>
<div id="pGrad" hidden>
<p class="sub">Funded forestry MSc and MSc/PhD openings anywhere in Canada and the US, ranked by topic fit (forests, silviculture, remote sensing, drones, urban trees). Schools you could commute to are tagged Commutable. Openings outside Canada and the US, and ones not about forests or trees, are left out.</p>
<div id="glist">{grad_cards}</div>
<section><h2>Worth emailing directly</h2><ul>
<li><b>U of T Forestry (Daniels)</b>: research-stream MScF openings are listed on the <a href="https://academic.daniels.utoronto.ca/forestry/?p=153" target="_blank" rel="noopener">openings page</a>; applications for September usually close in early winter.</li>
<li><b>Farther schools with no posted openings</b>: UBC Forestry (Nicholas Coops for remote sensing), Lakehead, UNB and the University of Alberta mostly fill MSc spots by direct email, so they rarely show up here.</li>
<li><b>Professors without a posted opening</b>: many fund students but never post. A short email with your CV and thesis summary (urban tree growth modelling) to a matching supervisor works well.</li>
</ul></section>
</div>
<footer><details><summary><b>Sources this run</b> ({ok_count} of {len(status)} working)</summary><ul>{status_rows}</ul></details>
Scores are a keyword match, not a judgement: always read the posting. The detailed shortlist with cover letter outlines lives in Claude.</footer>
</main>
<script>
const f=()=>{{const n=document.getElementById('fNear').checked,s=document.getElementById('fStrong').checked,w=document.getElementById('fNew').checked;
document.querySelectorAll('#list .job').forEach(el=>{{const ok=(!n||el.dataset.near==='1')&&(!s||+el.dataset.score>={alert_threshold})&&(!w||el.dataset.new==='1');el.style.display=ok?'':'none'}})}};
['fNear','fStrong','fNew'].forEach(id=>document.getElementById(id).addEventListener('change',f));
const T={{picks:['tPicks','pPicks'],jobs:['tJobs','pJobs'],msc:['tGrad','pGrad']}};
const tab=k=>{{for(const [n,[b,p]] of Object.entries(T)){{document.getElementById(p).hidden=n!==k;document.getElementById(b).setAttribute('aria-selected',n===k)}}
try{{history.replaceState(null,'',k==='picks'?location.pathname:'#'+k)}}catch(e){{}}}};
for(const [n,[b]] of Object.entries(T))document.getElementById(b).onclick=()=>tab(n);
const h=location.hash.slice(1);if(T[h])tab(h);
</script></body></html>"""
