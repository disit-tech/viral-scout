"""Ad history: every ad a business has run, kept after it stops (data/paid/<profile>-ad-history.json).

Not a dashboard page (Ads Manager already browses old ads by date). It is what Claude reads before writing new ads:
which pictures, headlines and offers brought leads and at what cost, and which ones the owner stopped and why
(Meta keeps no record of "ugly for ads"). Updated on every `paid <p> pull`; read with `paid <p> history`.

One entry per ad id: platform, campaign, title, body, image, links, first/last seen, status, all-time totals
(Meta's date_preset=maximum), the autopilot's last verdict, and `stopped`: the change-log lines that paused or
resumed it (by whom, when, why). `note` is free text for the owner's own verdict ("useless", "ugly for ads").
"""
import json
from datetime import date

from . import core


# Automatic tags from the ad's text and campaign (lowercase regexes). The owner adds or removes any with
# `paid <p> tag <ad_id> +tag -tag`; those are kept in `tags_manual` / `tags_off` and win over these.
AUTO_TAGS = {
    "service:lights": r"holiday light|christmas light|lights? (up|down)|roofline|takedown|strand",
    "service:grout": r"grout|caulk|regrout|tile",
    "service:handyman": r"handyman|tv (wall )?mount|drywall|door|smart lock|make a list",
    "offer:price-shown": r"\$\s?\d",
    "offer:free-quote": r"free (written )?(quote|estimate)|written price",
    "offer:free-takedown": r"takedown (is )?free|free takedown|take(n)? down for free|takedown: free",
    "offer:guarantee": r"guarantee|fix it free|come back and fix",
    "angle:ladder": r"ladder",
    "angle:tangle-storage": r"tangle|coil|label",
    "angle:no-damage": r"no nails|no holes|clips",
    "angle:vs-permanent": r"permanent",
    "angle:local": r"\ba local\b|locally owned|neighbor|small local business",
    "voice:owner": r"\bi'?m \w+|\bi run\b|text me",
    "format:video": r"film|video|reel",
}
MIN_ADS_FOR_TAGS = 10          # the by-tag comparison waits for this many ads with 1,000+ impressions
MIN_IMPRESSIONS = 1000


def tags_of(h):
    """Automatic + the owner's tags, minus the ones the owner removed."""
    import re
    text = " ".join(str(h.get(k) or "") for k in ("title", "body", "name")).lower()
    auto = {t for t, rx in AUTO_TAGS.items() if re.search(rx, text)}
    if not any(t.startswith("service:") for t in auto):    # the campaign name only when the ad itself names no service
        camp = str(h.get("campaign") or "").lower()
        auto |= {t for t, rx in AUTO_TAGS.items() if t.startswith("service:") and re.search(rx, camp)}
    return sorted((auto | set(h.get("tags_manual") or [])) - set(h.get("tags_off") or []))


def path(cfg):
    return core.folder() / f"{cfg['name']}-ad-history.json"


def load(cfg):
    p = path(cfg)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def update(cfg, snap, today=None):
    """Upsert every ad of a pull. Ads that vanished from the account keep their last state."""
    today = (today or date.today()).isoformat()
    hist = load(cfg)
    log = core.read_log(cfg, limit=2000)
    for plat, acc in (snap.get("platforms") or {}).items():
        if not isinstance(acc, dict) or not acc.get("ok"):
            continue
        gone = [({"id": g.get("campaign_id"), "name": g.get("campaign")}, g) for g in acc.get("gone_ads") or []]
        for c, ad in [(c, ad) for c in acc.get("campaigns") or [] for ad in c.get("ads") or []] + gone:
            h = hist.setdefault(str(ad["id"]), {"first_seen": today, "note": ""})
            links = {k: v for k, v in {"facebook": ad.get("facebook_url"), "instagram": ad.get("instagram_url"),
                                       "manage": ad.get("manage_url")}.items() if v}
            h.update({
                "platform": plat, "campaign_id": str(c["id"]), "campaign": c.get("name") or h.get("campaign"),
                "objective": c.get("objective") or h.get("objective"),
                "name": ad.get("name"), "title": ad.get("title"), "body": ad.get("body"), "image": ad.get("image") or h.get("image"),
                "created": ad.get("created") or h.get("created"), "status": ad.get("status"), "last_seen": today,
                "links": links or h.get("links") or {}, "totals": ad.get("lifetime") or h.get("totals") or {},
                "verdict": ad.get("verdict") or h.get("verdict"), "why": ad.get("why") or h.get("why"),
            })
            h["tags"] = tags_of(h)
            h["stopped"] = [f"{r['at'][:10]} {r['action']} by {r['by']}: {r['text']}" for r in reversed(log)
                            if str(r.get("campaign")) == str(ad["id"]) and r.get("action") in ("pause", "resume")]
    core.folder().mkdir(parents=True, exist_ok=True)
    path(cfg).write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")
    return hist


def _rate(a, b):
    return a / b if a and b else None


def summary(cfg):
    """The history as text, best cost per lead first, then cost per page view: what Claude reads before new ads."""
    hist = load(cfg)
    if not hist:
        return f"{cfg['name']}: no ad history yet (it fills on every `paid {cfg['name']} pull`)"
    rows = []
    for aid, h in hist.items():
        t = h.get("totals") or {}
        spend, res, lpv = t.get("spend") or 0, t.get("results") or 0, t.get("landing_page_views") or 0
        rows.append((_rate(spend, res) or float("inf"), _rate(spend, lpv) or float("inf"), aid, h, t))
    rows.sort(key=lambda r: (r[0], r[1]))
    out = [f"{cfg['name']}: {len(rows)} ads ever run (best cost per lead first; totals are all-time)", by_tag(hist)]
    for cpl, cpv, aid, h, t in rows:
        imp, clicks = t.get("impressions") or 0, t.get("link_clicks") or 0
        bits = [f"${t.get('spend') or 0:.2f} spent", f"{imp:,} impressions",
                f"click rate {clicks / imp:.2%}" if imp else "no impressions",
                f"{t.get('landing_page_views') or 0} page views" + (f" (${cpv:.2f} each)" if cpv != float("inf") else ""),
                f"{t.get('results') or 0} leads" + (f" (${cpl:.2f} each)" if cpl != float("inf") else "")]
        out.append(f"\n- {h.get('title') or h.get('name')} [{h.get('status', '?').lower()}] · {h.get('campaign')} · "
                   f"{(h.get('created') or h.get('first_seen') or '')[:10]} → {h.get('last_seen')} · ad {aid}")
        out.append("  " + " · ".join(bits))
        if h.get("tags") or tags_of(h):
            out.append("  tags: " + ", ".join(h.get("tags") or tags_of(h)))
        if h.get("verdict"):
            out.append(f"  autopilot: {h['verdict']} ({h.get('why')})")
        for s in h.get("stopped") or []:
            out.append(f"  {s}")
        if h.get("note"):
            out.append(f"  owner: {h['note']}")
        if h.get("body"):
            out.append("  text: " + " / ".join(x.strip() for x in h["body"].splitlines() if x.strip())[:400])
    return "\n".join(out)


def by_tag(hist):
    """Results per tag across every ad with enough impressions: which offers and angles work for this business.
    Waits for MIN_ADS_FOR_TAGS such ads; before that a single ad's luck would decide the ranking."""
    judged = [h for h in hist.values() if ((h.get("totals") or {}).get("impressions") or 0) >= MIN_IMPRESSIONS]
    if len(judged) < MIN_ADS_FOR_TAGS:
        return (f"By tag: waits for {MIN_ADS_FOR_TAGS} ads with {MIN_IMPRESSIONS:,}+ impressions (now {len(judged)}); "
                "until then compare single ads below.")
    agg = {}
    for h in judged:
        t = h.get("totals") or {}
        for tag in h.get("tags") or tags_of(h):
            a = agg.setdefault(tag, {"ads": 0, "spend": 0.0, "impressions": 0, "clicks": 0, "lpv": 0, "leads": 0})
            a["ads"] += 1
            a["spend"] += t.get("spend") or 0
            a["impressions"] += t.get("impressions") or 0
            a["clicks"] += t.get("link_clicks") or 0
            a["lpv"] += t.get("landing_page_views") or 0
            a["leads"] += t.get("results") or 0
    rows = sorted(agg.items(), key=lambda kv: (kv[1]["spend"] / kv[1]["leads"] if kv[1]["leads"] else float("inf"),
                                               kv[1]["spend"] / kv[1]["lpv"] if kv[1]["lpv"] else float("inf")))
    out = [f"By tag ({len(judged)} ads with {MIN_IMPRESSIONS:,}+ impressions; a tag on fewer than 2 ads is luck, not a pattern):"]
    for tag, a in rows:
        out.append(f"  {tag:<22} {a['ads']} ads · ${a['spend']:.0f} · click rate {a['clicks'] / a['impressions']:.2%} · "
                   + (f"${a['spend'] / a['lpv']:.2f}/page view" if a["lpv"] else "no page views") + " · "
                   + (f"{a['leads']} leads, ${a['spend'] / a['leads']:.2f} each" if a["leads"] else "0 leads"))
    return "\n".join(out)


def tag(cfg, ad_id, changes):
    """+tag adds, -tag removes (also an automatic one). Returns the ad's tags, or None if it isn't in the history."""
    hist = load(cfg)
    h = hist.get(str(ad_id))
    if h is None:
        return None
    on, off = set(h.get("tags_manual") or []), set(h.get("tags_off") or [])
    for c in changes:
        name = c.lstrip("+-").strip().lower()
        if not name:
            continue
        if c.startswith("-"):
            on.discard(name)
            off.add(name)
        else:
            off.discard(name)
            on.add(name)
    h["tags_manual"], h["tags_off"] = sorted(on), sorted(off)
    h["tags"] = tags_of(h)
    path(cfg).write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")
    return h["tags"]


def note(cfg, ad_id, text):
    """The owner's verdict on one ad, kept with it (e.g. 'ugly for ads')."""
    hist = load(cfg)
    if str(ad_id) not in hist:
        return False
    hist[str(ad_id)]["note"] = text
    path(cfg).write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")
    return True
