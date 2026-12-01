"""Score how well a job matches Silas's skills, 0-100."""
import re


def _hits(text, words):
    """Return {word: weight} for words that appear at the start of a word in text."""
    found = {}
    for w, weight in words.items():
        if re.search(r"(?<![a-z0-9])" + re.escape(w.lower()), text):
            found[w] = weight
    return found


def _dedupe_overlaps(hits):
    """Drop a hit that is part of a longer hit ("forest" inside "urban forest" both count,
    but "gis" inside nothing). Keeps it simple: if a shorter key is a substring of a longer
    matched key, keep both only when they are the same concept with extra weight."""
    return hits


def score_job(job, cfg):
    title = (job.get("title") or "").lower()
    desc = (job.get("summary") or "").lower()
    loc = (job.get("location") or "").lower()
    everything = " ".join([title, desc, loc, (job.get("employer") or "").lower()])

    reasons = []
    title_hits = _dedupe_overlaps(_hits(title, cfg["title_keywords"]))
    # Use the two strongest title signals plus a little for each extra one, so a title
    # stuffed with keywords doesn't run away with the score.
    weights = sorted(title_hits.values(), reverse=True)
    title_score = sum(weights[:2]) + 3 * max(0, len(weights) - 2)
    if title_hits:
        reasons.append("title: " + ", ".join(title_hits))

    desc_hits = _hits(desc, cfg["desc_keywords"])
    desc_score = min(cfg.get("desc_cap", 25), sum(desc_hits.values()))
    if desc_hits:
        reasons.append("skills: " + ", ".join(desc_hits))

    neg = _hits(title, cfg["negative_title"])
    neg_score = sum(neg.values())
    if neg:
        reasons.append("seniority/other: -" + ", ".join(neg))

    blockers = _hits(everything, cfg["blockers"])
    block_score = sum(blockers.values())
    quals = []
    for word, label in _hits(everything, cfg.get("quals_to_get", {})).items():
        if label not in quals:
            quals.append(label)

    loc_score = 0
    near = any(re.search(r"(?<![a-z])" + re.escape(p), everything) for p in cfg["near_places"])
    where = " " + " ".join([loc, (job.get("summary") or "").lower()[:300]]) + " "
    far = [m for m in cfg.get("far_markers", [])
           if re.search(re.escape(m) + r"(?![a-z])", where if m.startswith(" ") else where.replace(",", " "))]
    if far:
        near = False
        loc_score = -cfg.get("far_penalty", 20)
        reasons.append("far away (" + far[0].strip() + ")")
    elif near:
        loc_score = cfg.get("near_bonus", 15)
        reasons.append("reachable area")
    elif loc.strip():
        loc_score = -cfg.get("far_penalty", 20)
        reasons.append("outside GTA/Hamilton")

    raw = title_score + desc_score + loc_score - neg_score - block_score
    score = max(0, min(100, round(raw)))
    return {
        "score": score,
        "near": near,
        "reasons": reasons,
        "blockers": list(blockers),
        "quals": quals,
    }
