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
    out = [f"{cfg['name']}: {len(rows)} ads ever run (best cost per lead first; totals are all-time)"]
    for cpl, cpv, aid, h, t in rows:
        imp, clicks = t.get("impressions") or 0, t.get("link_clicks") or 0
        bits = [f"${t.get('spend') or 0:.2f} spent", f"{imp:,} impressions",
                f"click rate {clicks / imp:.2%}" if imp else "no impressions",
                f"{t.get('landing_page_views') or 0} page views" + (f" (${cpv:.2f} each)" if cpv != float("inf") else ""),
                f"{t.get('results') or 0} leads" + (f" (${cpl:.2f} each)" if cpl != float("inf") else "")]
        out.append(f"\n- {h.get('title') or h.get('name')} [{h.get('status', '?').lower()}] · {h.get('campaign')} · "
                   f"{(h.get('created') or h.get('first_seen') or '')[:10]} → {h.get('last_seen')} · ad {aid}")
        out.append("  " + " · ".join(bits))
        if h.get("verdict"):
            out.append(f"  autopilot: {h['verdict']} ({h.get('why')})")
        for s in h.get("stopped") or []:
            out.append(f"  {s}")
        if h.get("note"):
            out.append(f"  owner: {h['note']}")
        if h.get("body"):
            out.append("  text: " + " / ".join(x.strip() for x in h["body"].splitlines() if x.strip())[:400])
    return "\n".join(out)


def note(cfg, ad_id, text):
    """The owner's verdict on one ad, kept with it (e.g. 'ugly for ads')."""
    hist = load(cfg)
    if str(ad_id) not in hist:
        return False
    hist[str(ad_id)]["note"] = text
    path(cfg).write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")
    return True
