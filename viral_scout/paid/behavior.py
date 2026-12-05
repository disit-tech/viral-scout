"""How visitors behave on the business's site, from the site's own event log (the CRM database `paid.crm` points at).

GA4 (paid/site.py) sees what Google's tag sees; the site's own log also sees visitors whose browser blocks Google, and
records more per visit: every section that scrolled into view, form steps, phone/text taps, device, town. This module
reads it read-only and keeps aggregates only (no IPs, no user agents, no per-person rows leave the function):

- **sources compared**: visits, phone share, pages per visit, reached the form section, started, sent, taps, per source
  (facebook, google, chatgpt.com, direct…): which channel brings people who act;
- **how far down the page** ad visitors get on each landing page (% of visits that saw each section);
- **devices, browsers and towns** of ad visitors (towns checked against the brief's area text);
- **hours** when ad visitors come (the business's time zone), **returning** visitors;
- **leads per ad** (Lead.utmContent = the ad id) and per landing page: the CRM, not a pixel;
- **Clarity** site-wide (rage / dead clicks, quick backs, scroll depth, in-app browser share) when the site syncs it.

Findings turn it into fixes, like site.py. Without paid.crm → {"ok": False, ...}; never fails a pull.
"""
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from . import pacing

DAYS = 28
AD_SOURCES = ("facebook", "instagram", "meta", "fb", "ig")
FORM_SECTIONS = re.compile(r"quote|contact|form|estimate|book", re.I)
# Meta's data-center towns: link-preview and ad-review crawlers fetch every ad's page from there with ordinary browser
# user agents (2026-12-04: 68 of 92 "Facebook visits" for one business). Override with paid.site.crawler_towns.
CRAWLER_TOWNS = ("prineville", "forest city", "luleå", "lulea", "altoona", "clonee", "fort worth", "los lunas", "odense",
                 "papillion", "new albany", "henrico", "eagle mountain", "stanton springs", "gallatin", "boardman")


def _rows(crm, sql, args=()):
    return pacing._query(crm, sql, args)


def pull(cfg, today=None, days=DAYS):
    crm = pacing._crm_settings(cfg)
    if not crm or not crm.get("url") or not crm.get("token"):
        return {"ok": False, "missing": "crm", "error": "no paid.crm connection to the site's database"}
    until = today or date.today()
    since = (until - timedelta(days=days - 1)).isoformat()
    sessions = _rows(crm, """
        with s as (select session, min(id) first_id, max(source) source, max(device) device, max(city) city,
                          max(visitor) visitor, min(createdAt) at, max(country) country,
                          sum(type = 'page_view') pv, sum(type = 'form_start') fs, sum(type = 'form_submit') sub,
                          sum(type in ('call_click', 'text_click')) tap, sum(type = 'engaged') eng
                   from Event where createdAt >= ? and session is not null group by session)
        select s.session, s.source, s.device, s.city, s.visitor, s.at, s.pv, s.fs, s.sub, s.tap, s.eng, e.path, s.country
        from s join Event e on e.id = s.first_id""", (since,))
    sections = _rows(crm, "select session, path, detail from Event where type = 'section_view' and createdAt >= ?", (since,))
    first_seen = _rows(crm, "select visitor, min(createdAt) from Event where visitor is not null group by visitor")
    leads = _rows(crm, """select utmSource, utmMedium, adClick, utmContent, landingPage, count(*) from Lead
                          where createdAt >= ? group by 1, 2, 3, 4, 5""", (since,))
    try:
        clarity = [json.loads(r[0]) for r in _rows(crm, "select data from AnalyticsDay where source = 'clarity' and date >= ?", (since,))]
    except Exception:  # noqa: BLE001 (older sites have no AnalyticsDay table)
        clarity = []
    site = ((cfg.get("paid") or {}).get("site")) or {}
    return analyze(sessions, sections, first_seen, leads, clarity, site.get("towns") or [], pacing._tz(cfg), since,
                   until.isoformat(), country=site.get("country") or "US", crawler_towns=site.get("crawler_towns"))


def _n(v):
    try:
        return int(float(v or 0))
    except (TypeError, ValueError):
        return 0


def _src(v):
    v = (v or "direct").lower()
    return "facebook" if v in AD_SOURCES or "facebook" in v else v


def _local_hour(iso, tz):
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(tz).hour
    except (ValueError, AttributeError):
        return None


def is_crawler(city, country, home="US", towns=None):
    """A visit from a Meta data center or from outside the business's country: not a customer."""
    c = (city or "").strip().lower()
    return bool(c and c in (towns or CRAWLER_TOWNS)) or bool(country and home and country.upper() != home.upper())


def analyze(sessions, sections, first_seen, leads, clarity, area, tz, since, until, country="US", crawler_towns=None):
    """Pure: the queries' rows → the snapshot block (tested without the network). `area`: the service-area towns."""
    towns_l = [t.lower() for t in (crawler_towns or CRAWLER_TOWNS)]
    crawled = Counter()
    kept = []
    for row in sessions:
        if is_crawler(row[3], row[12] if len(row) > 12 else None, country, towns_l):
            crawled[_src(row[1])] += 1
        else:
            kept.append(row)
    sessions = kept
    area_l = {t.strip().lower() for t in area}
    seen_first = {v: at for v, at in first_seen if v}
    by_src = defaultdict(lambda: Counter())
    ad = {}                                          # session → landing page, for ad visits (facebook/instagram)
    devices, towns, hours = Counter(), Counter(), Counter()
    returning = 0
    for sid, source, device, city, visitor, at, pv, fs, sub, tap, eng, path, *_ in sessions:
        src = _src(source)
        c = by_src[src]
        c["visits"] += 1; c["pages"] += _n(pv); c["mobile"] += device == "mobile"
        c["started"] += _n(fs) > 0; c["sent"] += _n(sub) > 0; c["tapped"] += _n(tap) > 0; c["engaged"] += _n(eng) > 0
        if src == "facebook":
            ad[sid] = path or "(unknown)"
            devices[device or "unknown"] += 1
            towns[city or "unknown"] += 1
            h = _local_hour(at, tz)
            if h is not None:
                hours[h] += 1
            if visitor and seen_first.get(visitor) and seen_first[visitor] < (at or ""):
                returning += 1
    reached = defaultdict(set)                       # session → sections it saw
    for sid, path, detail in sections:
        if detail:
            reached[sid].add(detail)
    form_reach = Counter()                           # visits that saw the quote/contact section, per source
    for sid, source, *_ in sessions:
        if any(FORM_SECTIONS.search(s) for s in reached.get(sid, ())):
            form_reach[_src(source)] += 1
    srcs = []
    for src, c in sorted(by_src.items(), key=lambda x: -x[1]["visits"]):
        v = c["visits"]
        srcs.append({"source": src, "visits": v, "mobile": round(c["mobile"] / v, 3), "pages": round(c["pages"] / v, 2),
                     "engaged": round(c["engaged"] / v, 3), "reached_form": round(form_reach[src] / v, 3),
                     "started": c["started"], "sent": c["sent"], "tapped": c["tapped"]})
    # How far down: per landing page of ad visits, % of those visits that saw each section (most-seen first ≈ page order).
    pages = []
    by_page = defaultdict(list)
    for sid, page in ad.items():
        by_page[page].append(sid)
    for page, sids in sorted(by_page.items(), key=lambda x: -len(x[1])):
        cnt = Counter(s for sid in sids for s in reached.get(sid, ()))
        n = len(sids)
        secs = [{"section": s, "share": round(k / n, 3)} for s, k in cnt.most_common()]
        form = max((x["share"] for x in secs if FORM_SECTIONS.search(x["section"])), default=0.0)
        pages.append({"page": page, "visits": n, "sections": secs[:12], "reached_form": form,
                      "saw_nothing": round(sum(1 for sid in sids if not reached.get(sid)) / n, 3)})
    n_ad = len(ad)
    inside = [t for t in towns if t.lower() in area_l]
    known = sum(k for t, k in towns.items() if t != "unknown")
    geo = {"towns": [{"town": t, "visits": k, "in_area": (t in inside) if area_l else None} for t, k in towns.most_common(12)],
           "in_area_share": round(sum(towns[t] for t in inside) / known, 3) if area_l and known else None}
    lead_rows = {"by_ad": Counter(), "by_page": Counter(), "meta": 0, "all": 0}
    for src, med, click, content, landing, k in leads:
        k = _n(k)
        lead_rows["all"] += k
        if pacing._is_meta_ad(src, med, click):
            lead_rows["meta"] += k
            if content:
                lead_rows["by_ad"][content] += k
        lead_rows["by_page"][(landing or "(unknown)").split("?")[0]] += k
    out = {"ok": True, "since": since, "until": until, "sources": srcs, "crawlers": dict(crawled.most_common()),
           "ads": {"visits": n_ad, "returning": round(returning / n_ad, 3) if n_ad else None,
                   "devices": dict(devices.most_common()), "hours": {str(h): k for h, k in sorted(hours.items())},
                   "pages": pages, "geo": geo},
           "leads": {"all": lead_rows["all"], "meta": lead_rows["meta"], "by_ad": dict(lead_rows["by_ad"]),
                     "by_page": dict(lead_rows["by_page"].most_common())},
           "clarity": clarity_sum(clarity)}
    out["findings"] = findings(out)
    return out


def clarity_sum(days):
    """Clarity's daily site-wide export → sessions-weighted totals for the period."""
    if not days:
        return None
    sess = 0
    hits = Counter()
    scroll_w = 0.0
    browsers = Counter()
    for d in days:
        t = d.get("totals") or {}
        n = _n(t.get("Traffic.totalSessionCount") or t.get("DeadClickCount.sessionsCount"))
        sess += n
        for m in ("RageClickCount", "DeadClickCount", "QuickbackClick", "ExcessiveScroll", "ErrorClickCount", "ScriptErrorCount"):
            hits[m] += round(n * float(t.get(f"{m}.sessionsWithMetricPercentage") or 0) / 100)
        depth = t.get("ScrollDepth.averageScrollDepth")
        if depth is not None:
            scroll_w += n * float(depth)
        for b in (d.get("lists") or {}).get("Browser") or []:
            browsers[b.get("key")] += _n(b.get("sessionsCount"))
    if not sess:
        return None
    total_b = sum(browsers.values()) or 1
    return {"sessions": sess, "rage": hits["RageClickCount"], "dead": hits["DeadClickCount"],
            "quickback": hits["QuickbackClick"], "errors": hits["ErrorClickCount"] + hits["ScriptErrorCount"],
            "scroll_depth": round(scroll_w / sess, 1) if scroll_w else None,
            "in_app": round(sum(k for b, k in browsers.items() if b and "App" in b) / total_b, 3)}


def findings(d):
    f = []
    fb = next((s for s in d["sources"] if s["source"] == "facebook"), None)
    for p in d["ads"]["pages"]:
        if p["visits"] >= 8 and p["reached_form"] < 0.3:
            f.append({"level": "fix", "title": f"Ad visitors don't get to the form on {p['page']}",
                      "evidence": f"{p['reached_form']:.0%} of {p['visits']} ad visits saw the quote/contact section; "
                                  f"most seen: {', '.join(s['section'] for s in p['sections'][:3]) or 'nothing'}",
                      "fix": "Move the quote form (or a 'Text us a photo' button) up to right after the first section people "
                             "actually see, or make the first screen's button jump to it."})
        if p["visits"] >= 8 and p["saw_nothing"] >= 0.5:
            f.append({"level": "fix", "title": f"Half the ad visits to {p['page']} leave before scrolling",
                      "evidence": f"{p['saw_nothing']:.0%} of {p['visits']} saw no section at all",
                      "fix": "The first screen must repeat the ad's promise in its headline and show the next step without "
                             "scrolling; check it on a phone inside the Facebook app."})
    dev = d["ads"]["devices"]
    n = d["ads"]["visits"]
    if n >= 10 and dev.get("mobile", 0) / n >= 0.7:
        f.append({"level": "watch", "title": "Ad visitors are on phones",
                  "evidence": f"{dev.get('mobile', 0)} of {n} ad visits on mobile"
                              + (f"; {d['clarity']['in_app']:.0%} of all Clarity sessions in an in-app browser" if d.get("clarity") and d["clarity"]["in_app"] else ""),
                  "fix": "Judge every landing page on a phone: tap-to-call and tap-to-text visible without scrolling, a form of "
                         "3 fields or fewer (in-app browsers autofill poorly)."})
    g = d["ads"]["geo"]
    if g["in_area_share"] is not None and n >= 10 and g["in_area_share"] < 0.6:
        outside = ", ".join(t["town"] for t in g["towns"] if t["in_area"] is False)[:120]
        f.append({"level": "watch", "title": "Many ad visitors are outside the service area",
                  "evidence": f"{g['in_area_share']:.0%} of ad visits with a known town are in the brief's area (outside: {outside}); "
                              "IP towns are approximate (phone carriers often place suburban visitors in a big city nearby)",
                  "fix": "Check the ad set's locations: target the towns or ZIPs themselves, and 'People living in' rather "
                         "than 'living in or recently in'."})
    best = max((s for s in d["sources"] if s["visits"] >= 5), default=None, key=lambda s: (s["sent"] + s["tapped"]) / s["visits"])
    if best and (best["sent"] or best["tapped"]):
        f.append({"level": "good", "title": f"Visitors from {best['source']} act most",
                  "evidence": f"{best['sent']} sent the form and {best['tapped']} tapped call/text out of {best['visits']} visits",
                  "fix": "Put more of the effort where people act: the content or listing that brings them is working."})
    if fb and fb["visits"] >= 20 and not fb["sent"] and d["leads"]["meta"] == 0:
        f.append({"level": "fix", "title": "No Facebook visitor has sent the form",
                  "evidence": f"0 form sends from {fb['visits']} Facebook/Instagram visits ({fb['started']} started, {fb['tapped']} tapped call/text)",
                  "fix": "Until the page converts, more ad budget buys more of the same: fix the page first (findings above)."})
    fbc = (d.get("crawlers") or {}).get("facebook", 0)
    if fbc >= 5:
        f.append({"level": "watch", "title": "Meta's crawlers inflate Facebook visits",
                  "evidence": f"{fbc} Facebook visits came from Meta data centers or abroad (link previews, ad review); left out here",
                  "fix": "Judge ads by the numbers on this page, not by Meta's link clicks alone; landing page views and leads "
                         "are closer to real people."})
    c = d.get("clarity")
    if c and (c["rage"] or c["dead"]):
        f.append({"level": "watch", "title": "People click things that don't respond",
                  "evidence": f"Clarity: {c['rage']} sessions with rage clicks, {c['dead']} with dead clicks of {c['sessions']}",
                  "fix": "Open Clarity → Recordings, filter 'Dead clicks' / 'Rage clicks' and make those elements links or buttons."})
    order = {"fix": 0, "watch": 1, "good": 2}
    return sorted(f, key=lambda x: order[x["level"]])


def lines(d):
    if not d or not d.get("ok"):
        return [f"Behaviour (site's own log): {(d or {}).get('error', 'not pulled yet')}"]
    cr = sum((d.get("crawlers") or {}).values())
    out = [f"Behaviour on the site (own log, {d['since']} to {d['until']}; {cr} crawler/foreign visits left out: {d.get('crawlers')}):",
           "  source            visits  phone  pages  engaged  saw form  started  sent  taps"]
    for s in d["sources"][:10]:
        out.append(f"  {s['source'][:16]:<16} {s['visits']:>7}  {s['mobile']:>5.0%}  {s['pages']:>5.1f}  {s['engaged']:>7.0%}"
                   f"  {s['reached_form']:>8.0%}  {s['started']:>7}  {s['sent']:>4}  {s['tapped']:>4}")
    a = d["ads"]
    out.append(f"  Facebook/Instagram visits: {a['visits']}, devices {a['devices']}, returning {a['returning'] or 0:.0%}")
    for p in a["pages"][:6]:
        secs = ", ".join(f"{s['section']} {s['share']:.0%}" for s in p["sections"][:8])
        out.append(f"    {p['page']} ({p['visits']}): saw form {p['reached_form']:.0%}, saw nothing {p['saw_nothing']:.0%} · {secs}")
    if a["geo"]["towns"]:
        out.append("  towns: " + ", ".join(f"{t['town']} {t['visits']}" + ("" if t["in_area"] is None else " ✓" if t["in_area"] else " ✗")
                                           for t in a["geo"]["towns"]))
    if a["hours"]:
        top = sorted(a["hours"].items(), key=lambda x: -x[1])[:4]
        out.append("  busiest hours: " + ", ".join(f"{h}:00 ({k})" for h, k in top))
    L = d["leads"]
    out.append(f"  leads in the CRM: {L['all']} ({L['meta']} from Meta ads)" + (f"; by ad: {L['by_ad']}" if L["by_ad"] else ""))
    c = d.get("clarity")
    if c:
        out.append(f"  Clarity: {c['sessions']} sessions, rage {c['rage']}, dead {c['dead']}, quick backs {c['quickback']}, "
                   f"scroll depth {c['scroll_depth'] or '—'}%, in-app browsers {c['in_app']:.0%}")
    for x in d["findings"]:
        out.append(f"  {'✗' if x['level'] == 'fix' else '!' if x['level'] == 'watch' else '✓'} {x['title']}: {x['evidence']}. {x['fix']}")
    return out
