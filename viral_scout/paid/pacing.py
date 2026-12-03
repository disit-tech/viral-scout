"""Pacing ("hand on the pulse"): where the month stands against the plan, filled in each morning for yesterday.

Per day, from the 1st of yesterday's month through yesterday (the business's timezone):
  spend      Meta (insights, time_increment=1) + spend recorded by hand (`paid <p> manual spent`, the change log)
  leads      the CRM's leads by the day they came in (every channel); ad_leads = those from a Meta ad
  visitors   unique website visitors (the site's own analytics, page_view events)
  sales      paid jobs (by paidAt) and their value + referral fees received (by feePaidAt)
Derived: cost per lead = spend ÷ leads, conversion = leads ÷ visitors.

The plan comes from the site's monthly revenue goal and paid.economics: sales needed = goal ÷ average job, leads
needed = sales ÷ close rate, spend = the monthly cap. To date = the monthly plan × days gone ÷ days in month.

profiles/<name>.yaml (optional; without it only the Meta numbers show):

  paid:
    crm:                                   # the website's CRM database (libsql / Turso), read-only, totals only
      env_file: D:/repo/site/.env.local    # where the keys live; they never go in the profile
      url_env: DATABASE_URL                # libsql://…
      token_env: DATABASE_AUTH_TOKEN
      goal_env: MONTHLY_GOAL_USD           # the revenue goal for the plan (else paid.plan.revenue_usd)

Only counts, dates and amounts are read: no names, phones or messages.
"""
import calendar
import os
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

from . import core

META_SOURCES = ("facebook", "instagram", "fb", "ig", "meta")


def _tz(cfg):
    try:
        return ZoneInfo(((cfg.get("publish") or {}).get("timezone")) or "America/Chicago")
    except Exception:  # noqa: BLE001 (Windows without the tzdata package: the machine's own zone)
        return datetime.now().astimezone().tzinfo


def _env(path):
    out = {}
    if path and os.path.isfile(path):
        for line in open(path, encoding="utf-8"):
            m = re.match(r"\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*?)\s*$", line)
            if m:
                out[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return out


def _crm_settings(cfg):
    c = ((cfg.get("paid") or {}).get("crm")) or {}
    if not c:
        return None
    env = {**_env(c.get("env_file")), **os.environ}
    url, tok = env.get(c.get("url_env", "DATABASE_URL"), ""), env.get(c.get("token_env", "DATABASE_AUTH_TOKEN"), "")
    goal = env.get(c.get("goal_env", "MONTHLY_GOAL_USD"), "")
    return {"url": url.replace("libsql://", "https://"), "token": tok, "goal": float(goal) if goal else None}


def _query(crm, sql, args=()):
    stmt = {"sql": sql, "args": [{"type": "text", "value": a} for a in args]}
    r = requests.post(crm["url"].rstrip("/") + "/v2/pipeline", timeout=30,
                      headers={"Authorization": f"Bearer {crm['token']}"},
                      json={"requests": [{"type": "execute", "stmt": stmt}, {"type": "close"}]})
    r.raise_for_status()
    res = r.json()["results"][0]
    if res.get("type") != "ok":
        raise RuntimeError(f"CRM query failed: {str(res.get('error'))[:200]}")
    return [[c.get("value") for c in row] for row in res["response"]["result"]["rows"]]


def _day(iso, tz):
    """'2026-12-02T13:29:26.372+00:00' → the business's local date string."""
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(tz).date().isoformat()


def _crm_days(crm, since_utc, tz):
    """{date: {leads, ad_leads, visitors, sales, sales_usd}} from the CRM, totals only."""
    days = {}
    row = lambda d: days.setdefault(d, {"leads": 0, "ad_leads": 0, "visitors": 0, "sales": 0, "sales_usd": 0.0})
    for created, src, medium, click in _query(crm, 'select createdAt, utmSource, utmMedium, adClick from "Lead" where createdAt >= ?', [since_utc]):
        r = row(_day(created, tz))
        r["leads"] += 1
        meta_ad = (src or "").lower() in META_SOURCES and re.search(r"paid|cpc|ad", medium or "", re.I)
        if meta_ad or '"fbclid"' in (click or "") or '"fbc"' in (click or ""):
            r["ad_leads"] += 1
    seen = {}
    for created, who in _query(crm, 'select createdAt, coalesce(visitor, session) from "Event" where type = ? and createdAt >= ?',
                               ["page_view", since_utc]):
        seen.setdefault(_day(created, tz), set()).add(who)
    for d, s in seen.items():
        row(d)["visitors"] = len(s)
    for paid, value in _query(crm, 'select paidAt, jobValue from "Lead" where status = ? and paidAt >= ?', ["PAID", since_utc]):
        r = row(_day(paid, tz))
        r["sales"] += 1
        r["sales_usd"] += float(value or 0)
    for paid, fee in _query(crm, 'select feePaidAt, referralFee from "Lead" where feePaidAt >= ?', [since_utc]):
        r = row(_day(paid, tz))
        r["sales"] += 1
        r["sales_usd"] += float(fee or 0)
    return days


def _meta_days(account, since, until):
    from . import meta
    if not (account and meta.available()):
        return {}
    from ..perf.meta_ads import ACTIONS, action
    rows = meta._all(f"{meta._act(account)}/insights", {
        "level": "account", "time_increment": 1, "time_range": f'{{"since":"{since}","until":"{until}"}}',
        "fields": "spend,impressions,inline_link_clicks,actions"})
    return {r["date_start"]: {"spend": round(float(r.get("spend") or 0), 2), "impressions": int(float(r.get("impressions") or 0)),
                              "clicks": int(float(r.get("inline_link_clicks") or 0)),
                              "page_views": action(r.get("actions"), ACTIONS["landing_page_views"]) or 0,
                              "pixel_leads": action(r.get("actions"), ACTIONS["leads"]) or 0} for r in rows}


def _manual_days(cfg, tz, since):
    out = {}
    for e in core.read_log(cfg, limit=500):
        if e.get("action") == "spend" and e.get("amount_usd") and e.get("at"):
            d = e["at"][:10]                 # the log is written in local time
            if d >= since:
                out[d] = out.get(d, 0.0) + float(e["amount_usd"])
    return out


def compute(cfg, today=None):
    tz = _tz(cfg)
    today = today or datetime.now(tz).date()
    y = today - timedelta(days=1)
    first = y.replace(day=1)
    dim = calendar.monthrange(first.year, first.month)[1]
    s = core.settings(cfg)
    econ = ((cfg.get("paid") or {}).get("economics")) or {}
    notes = []
    try:
        meta_d = _meta_days(s["accounts"].get("meta"), first.isoformat(), y.isoformat())
    except Exception as err:  # noqa: BLE001
        meta_d, _ = {}, notes.append(f"Meta: {str(err)[:150]}")
    manual_d = _manual_days(cfg, tz, first.isoformat())
    crm = _crm_settings(cfg)
    crm_d = {}
    if not crm:
        notes.append("no paid.crm in the profile: leads, visitors and sales not shown")
    elif not (crm["url"] and crm["token"]):
        notes.append("paid.crm: the database url or token isn't in its env file")
    else:
        since_utc = datetime(first.year, first.month, 1, tzinfo=tz).astimezone(timezone.utc).isoformat()
        try:
            crm_d = _crm_days(crm, since_utc, tz)
        except Exception as err:  # noqa: BLE001
            notes.append(f"CRM: {str(err)[:150]}")
    days = []
    for i in range((y - first).days + 1):
        d = (first + timedelta(days=i)).isoformat()
        m, c = meta_d.get(d, {}), crm_d.get(d, {})
        days.append({"date": d, "spend": round(m.get("spend", 0) + manual_d.get(d, 0), 2), "clicks": m.get("clicks", 0),
                     "page_views": m.get("page_views", 0), "pixel_leads": m.get("pixel_leads", 0),
                     "leads": c.get("leads", 0), "ad_leads": c.get("ad_leads", 0), "visitors": c.get("visitors", 0),
                     "sales": c.get("sales", 0), "sales_usd": round(c.get("sales_usd", 0), 2)})

    def total(rows):
        t = {k: sum(r[k] for r in rows) for k in ("spend", "clicks", "page_views", "leads", "ad_leads", "visitors", "sales", "sales_usd")}
        t["spend"], t["sales_usd"] = round(t["spend"], 2), round(t["sales_usd"], 2)
        t["cpl"] = round(t["spend"] / t["leads"], 2) if t["leads"] else None
        t["conversion"] = round(t["leads"] / t["visitors"], 4) if t["visitors"] else None
        return t

    goal = (crm or {}).get("goal") or (((cfg.get("paid") or {}).get("plan")) or {}).get("revenue_usd")
    job = econ.get("job_value_usd")
    plan = {"revenue_usd": goal, "spend": s["cap"] or None}
    if goal and job:
        plan["sales"] = round(goal / job, 1)
        if econ.get("close_rate"):
            plan["leads"] = round(plan["sales"] / econ["close_rate"], 1)
    share = len(days) / dim
    return {"date": y.isoformat(), "month": first.strftime("%Y-%m"), "days_gone": len(days), "days_in_month": dim,
            "days": days, "yesterday": total(days[-1:]), "mtd": total(days), "plan": plan,
            "plan_to_date": {k: (round(v * share, 2) if v else None) for k, v in plan.items()}, "notes": notes}


def text(cfg, p):
    """The morning message."""
    y, m, pl, pt = p["yesterday"], p["mtd"], p["plan"], p["plan_to_date"]
    usd = lambda v: "—" if v is None else f"${v:,.2f}" if v < 100 else f"${v:,.0f}"
    pct = lambda v: "—" if v is None else f"{v * 100:.1f}%"

    def vs(have, want):
        if not want:
            return ""
        return (f" / plan {want:,.1f}" if want < 10 else f" / plan {want:,.0f}") + f" ({have / want * 100:.0f}%)"

    lines = [f"Pacing {p['date']} (yesterday) · {cfg.get('display_name') or cfg['name']}",
             f"Spend {usd(y['spend'])} · leads {y['leads']} · cost per lead {usd(y['cpl'])} · conversion {pct(y['conversion'])}"
             f" · sales {y['sales']} · {usd(y['sales_usd'])}",
             "", f"Month to date ({p['days_gone']} of {p['days_in_month']} days):",
             f"• Spend {usd(m['spend'])}" + (f" / plan {usd(pt['spend'])}" if pt.get("spend") else ""),
             f"• Leads {m['leads']}" + vs(m["leads"], pt.get("leads")) + (f" · from Meta ads {m['ad_leads']}" if m["ad_leads"] else ""),
             f"• Cost per lead {usd(m['cpl'])} · conversion {pct(m['conversion'])} ({m['visitors']} visitors)",
             f"• Sales {m['sales']}" + vs(m["sales"], pt.get("sales")),
             f"• Sales {usd(m['sales_usd'])}" + (f" / plan {usd(pt['revenue_usd'])} ({m['sales_usd'] / pt['revenue_usd'] * 100:.0f}%)"
                                               if pt.get("revenue_usd") else "")]
    if p["notes"]:
        lines += ["", *[f"({n})" for n in p["notes"]]]
    return "\n".join(lines)
