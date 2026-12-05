"""After the click: what people from the ads do on the business's site (Google Analytics 4, read-only).

`paid <profile> pull` adds it to the paid snapshot as `site`; `paid <profile> site` prints it. Per landing page and per ad
(utm_content = the ad id, docs/paid-ads.md "UTM convention"): visits, engaged visits, time on page, phone/text taps,
form starts, leads. Then checks that turn into fixes: lead events GA4 doesn't count as key events, ads whose visitors
never reach the form, weak landing pages, mixed utm_medium, ad clicks that arrive without UTMs.

Official APIs only (GA4 Data API + Admin API) with the Google sign-in gcloud already keeps for the analytics MCP
(application default credentials, analytics.readonly). No sign-in or no property in the profile → {"ok": False, ...};
it never fails a pull.

Profile:  paid.site.ga4_property: "123456789"     (the numeric property id; GA4 → Admin → Property details)
          paid.site.lead_events / contact_events  (optional overrides of the event names below)
"""
import json
import os
from datetime import date, timedelta
from pathlib import Path

import requests

DATA = "https://analyticsdata.googleapis.com/v1beta"
ADMIN = "https://analyticsadmin.googleapis.com/v1beta"
# GA4's recommended event names (what a site using gtag usually sends), lead events first.
LEAD_EVENTS = ("generate_lead", "book_appointment", "form_submit")
CONTACT_EVENTS = ("click_to_call", "click_to_text", "contact")
START_EVENTS = ("form_start",)
SOCIAL = ("facebook", "instagram", "fb", "ig", "meta", "tiktok", "messenger", "threads")
DAYS = 28


def settings(cfg):
    s = ((cfg.get("paid") or {}).get("site")) or {}
    prop = str(s.get("ga4_property") or "").strip().removeprefix("properties/")
    return {
        "property": prop,
        "lead": tuple(s.get("lead_events") or LEAD_EVENTS),
        "contact": tuple(s.get("contact_events") or CONTACT_EVENTS),
    }


def _creds_path():
    p = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if p:
        return Path(p)
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "gcloud" / "application_default_credentials.json"


def available():
    p = _creds_path()
    if not p.exists():
        return False
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("type") == "authorized_user"
    except (OSError, ValueError):
        return False


def _headers():
    c = json.loads(_creds_path().read_text(encoding="utf-8"))
    r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "grant_type": "refresh_token", "client_id": c["client_id"], "client_secret": c["client_secret"],
        "refresh_token": c["refresh_token"]})
    r.raise_for_status()
    h = {"Authorization": "Bearer " + r.json()["access_token"]}
    if c.get("quota_project_id"):
        h["x-goog-user-project"] = c["quota_project_id"]
    return h


def _report(h, prop, since, until, dims, mets):
    body = {"dateRanges": [{"startDate": since, "endDate": until}], "limit": 10000,
            "dimensions": [{"name": d} for d in dims], "metrics": [{"name": m} for m in mets]}
    r = requests.post(f"{DATA}/properties/{prop}:runReport", headers=h, json=body, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"GA4 {r.status_code}: {r.text[:200]}")
    out = []
    for row in r.json().get("rows") or []:
        d = {k: v["value"] for k, v in zip(dims, row["dimensionValues"])}
        d.update({k: float(v["value"]) for k, v in zip(mets, row["metricValues"])})
        out.append(d)
    return out


def _key_events(h, prop):
    r = requests.get(f"{ADMIN}/properties/{prop}/keyEvents", headers=h, timeout=30)
    if r.status_code >= 400:
        return None                                  # unknown, not "none"
    return sorted(k["eventName"] for k in r.json().get("keyEvents") or [])


def kind(source_medium):
    """paid | social_untagged (a social referral: often an ad click whose UTMs were lost) | other."""
    src, _, med = (source_medium or "").partition(" / ")
    med = med.lower()
    if "paid" in med or med in ("cpc", "ppc", "cpm", "display"):
        return "paid"
    if med in ("referral", "(not set)", "") and any(s in src.lower() for s in SOCIAL):
        return "social_untagged"
    return "other"


def pull(cfg, today=None, days=DAYS):
    s = settings(cfg)
    if not s["property"]:
        return {"ok": False, "missing": "property", "error": "no paid.site.ga4_property in the profile"}
    if not available():
        return {"ok": False, "missing": "login", "error": "no Google sign-in for Analytics (docs/paid-ads.md \"Connect Google Analytics\")"}
    until = today or date.today()
    since = (until - timedelta(days=days - 1)).isoformat()
    until = until.isoformat()
    h = _headers()
    prop = s["property"]
    sessions = _report(h, prop, since, until, ["landingPage", "sessionSourceMedium", "sessionManualAdContent", "sessionCampaignName"],
                       ["sessions", "engagedSessions", "averageSessionDuration"])
    events = _report(h, prop, since, until, ["eventName", "landingPage", "sessionSourceMedium", "sessionManualAdContent"],
                     ["eventCount"])
    keys = _key_events(h, prop)
    return analyze(sessions, events, keys, s, since, until, prop)


def _blank():
    return {"sessions": 0, "engaged": 0, "seconds": 0.0, "starts": 0, "contacts": 0, "leads": 0}


def _finish(v):
    n = v["sessions"] or 0
    v["engaged_rate"] = round(v["engaged"] / n, 3) if n else None
    v["avg_seconds"] = round(v["seconds"] / n, 1) if n else None
    v["seconds"] = round(v["seconds"], 1)
    return v


def analyze(sessions, events, keys, s, since, until, prop=""):
    """Pure: GA4 rows → the snapshot block (tested without the network)."""
    lead, contact = set(s["lead"]), set(s["contact"])
    tot = {"paid": _blank(), "social_untagged": _blank(), "other": _blank()}
    pages, ads, mediums = {}, {}, {}
    for r in sessions:
        k = kind(r["sessionSourceMedium"])
        page = r["landingPage"] or "(not set)"
        for bucket in [tot[k]] + ([pages.setdefault(page, _blank())] if k == "paid" else []):
            bucket["sessions"] += r["sessions"]; bucket["engaged"] += r["engagedSessions"]
            bucket["seconds"] += r["averageSessionDuration"] * r["sessions"]
        if k == "paid":
            src, _, med = r["sessionSourceMedium"].partition(" / ")
            mediums.setdefault(src, set()).add(med)
            ad = r["sessionManualAdContent"]
            if ad and ad != "(not set)":
                a = ads.setdefault(ad, {**_blank(), "campaign": r["sessionCampaignName"], "pages": {}})
                a["sessions"] += r["sessions"]; a["engaged"] += r["engagedSessions"]; a["seconds"] += r["averageSessionDuration"] * r["sessions"]
                a["pages"][page] = a["pages"].get(page, 0) + int(r["sessions"])
    seen = {}
    for r in events:
        name, n = r["eventName"], r["eventCount"]
        seen[name] = seen.get(name, 0) + int(n)
        field = "leads" if name in lead else "contacts" if name in contact else "starts" if name in START_EVENTS else None
        if not field:
            continue
        k = kind(r["sessionSourceMedium"])
        tot[k][field] += n
        if k == "paid":
            pages.setdefault(r["landingPage"] or "(not set)", _blank())[field] += n
            ad = r["sessionManualAdContent"]
            if ad in ads:
                ads[ad][field] += n
    for v in list(tot.values()) + list(pages.values()) + list(ads.values()):
        _finish(v)
    page_rows = sorted(({"page": p, **v} for p, v in pages.items()), key=lambda x: -x["sessions"])
    out = {"ok": True, "property": prop, "since": since, "until": until, "totals": tot, "pages": page_rows,
           "ads": {k: {**v, "pages": dict(sorted(v["pages"].items(), key=lambda x: -x[1]))} for k, v in ads.items()},
           "events": dict(sorted(seen.items(), key=lambda x: -x[1])), "key_events": keys}
    out["findings"] = findings(out, s, mediums)
    return out


def findings(d, s, mediums):
    """Fixes, most important first: {level: fix | watch | good, title, evidence, fix}."""
    f = []
    paid, untagged = d["totals"]["paid"], d["totals"]["social_untagged"]
    keys, seen = d["key_events"], d["events"]
    wanted = [e for e in list(s["lead"]) + list(s["contact"]) if seen.get(e)] or [s["lead"][0]]
    if keys is not None:
        missing = [e for e in wanted if e not in keys]
        if not any(e in keys for e in s["lead"]):
            f.append({"level": "fix", "title": "Google Analytics doesn't count leads",
                      "evidence": f"key events: {', '.join(keys) or 'none'}; none of {', '.join(s['lead'])} is one",
                      "fix": f"GA4 → Admin → Events: mark {', '.join(missing)} as key events (one switch each). "
                             "Until then every report shows 0 leads, whatever the site gets."})
        elif missing:
            f.append({"level": "fix", "title": "Phone and text taps aren't counted",
                      "evidence": f"{', '.join(missing)} fire on the site but aren't key events",
                      "fix": f"GA4 → Admin → Events: mark {', '.join(missing)} as key events."})
    if paid["sessions"] >= 20 and not paid["starts"] and not paid["leads"]:
        f.append({"level": "fix", "title": "Nobody from the ads reaches the form",
                  "evidence": f"{int(paid['sessions'])} ad visits, 0 form starts, {int(paid['contacts'])} phone/text taps",
                  "fix": "Put a short form (name, phone, what you need) right under the first screen of the landing page, "
                         "and a tap-to-text button next to it; test it once and check the lead shows up here."})
    if not any(seen.get(e) for e in s["lead"]):
        f.append({"level": "watch", "title": "No lead event in the whole period",
                  "evidence": f"0 × {', '.join(s['lead'])} from any source",
                  "fix": "Send one test enquiry through the form and check it appears in GA4 → Realtime within a minute."})
    # Landing pages: 5+ ad visits; weak = little time and few engaged visits; best = the one to send ads to.
    rated = [p for p in d["pages"] if p["sessions"] >= 5]
    for p in rated:
        if (p["avg_seconds"] or 0) < 15 and (p["engaged_rate"] or 0) < 0.4:
            f.append({"level": "fix", "title": f"{p['page']} loses people",
                      "evidence": f"{int(p['sessions'])} ad visits, {p['avg_seconds']:.0f} s on average, "
                                  f"{p['engaged_rate']:.0%} engaged",
                      "fix": "Send the ad to the page that matches its promise (the specific service page), "
                             "and make the first screen repeat the ad's headline and offer."})
    if len(rated) >= 2:
        best = max(rated, key=lambda p: (p["avg_seconds"] or 0))
        f.append({"level": "good", "title": f"{best['page']} holds attention best",
                  "evidence": f"{best['avg_seconds']:.0f} s on average, {best['engaged_rate']:.0%} engaged "
                              f"({int(best['sessions'])} ad visits)",
                  "fix": "Use it as the model for the other landing pages, and as the landing page for matching ads."})
    for src, meds in mediums.items():
        if len(meds) > 1:
            f.append({"level": "watch", "title": f"Mixed utm_medium on {src}",
                      "evidence": f"{', '.join(sorted(meds))}: the same ads land in different rows of every report",
                      "fix": "Use utm_medium=paid_social on every Meta ad (docs/paid-ads.md \"UTM convention\")."})
    social = paid["sessions"] + untagged["sessions"]
    if untagged["sessions"] >= 5 and social and untagged["sessions"] / social >= 0.2:
        f.append({"level": "watch", "title": "Social visits without UTMs",
                  "evidence": f"{int(untagged['sessions'])} of {int(social)} social visits arrive as plain referrals "
                              "(in-app browsers drop parameters, or posts without UTMs)",
                  "fix": "Put the UTM in the ad's website URL field (not only URL parameters) and on links in organic posts."})
    order = {"fix": 0, "watch": 1, "good": 2}
    return sorted(f, key=lambda x: order[x["level"]])


def lines(d):
    """Plain text for `paid <profile> site` and for Claude before new ads."""
    if not d or not d.get("ok"):
        return [f"After the click (Google Analytics): {(d or {}).get('error', 'not pulled yet')}"]
    t = d["totals"]["paid"]
    u = d["totals"]["social_untagged"]
    out = [f"After the click (Google Analytics {d['since']} to {d['until']}): {int(t['sessions'])} ad visits, "
           f"{t['engaged_rate'] or 0:.0%} engaged, {int(t['starts'])} form starts, {int(t['contacts'])} phone/text taps, "
           f"{int(t['leads'])} leads; +{int(u['sessions'])} social visits without UTMs"]
    if d["pages"]:
        out.append("  landing page                      visits  engaged  avg s  starts  taps  leads")
        for p in d["pages"][:10]:
            out.append(f"  {p['page'][:32]:<32} {int(p['sessions']):>7}  {p['engaged_rate'] or 0:>6.0%}  {p['avg_seconds'] or 0:>5.0f}"
                       f"  {int(p['starts']):>6}  {int(p['contacts']):>4}  {int(p['leads']):>5}")
    if d["ads"]:
        out.append("  by ad (utm_content):")
        for k, a in sorted(d["ads"].items(), key=lambda x: -x[1]["sessions"])[:10]:
            out.append(f"    {k}: {int(a['sessions'])} visits, {a['avg_seconds'] or 0:.0f} s, {int(a['starts'])} starts, "
                       f"{int(a['contacts'])} taps, {int(a['leads'])} leads → {', '.join(a['pages'])}")
    if d["key_events"] is not None:
        out.append(f"  key events: {', '.join(d['key_events']) or 'none'}")
    for x in d["findings"]:
        mark = {"fix": "✗", "watch": "!", "good": "✓"}[x["level"]]
        out.append(f"  {mark} {x['title']}: {x['evidence']}. {x['fix']}")
    return out
