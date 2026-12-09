"""OpenAI Ads (ads in ChatGPT) for the Paid ads page: campaigns with budgets, this month's spend, clicks and
conversions, the ads inside each campaign, and pause / resume / daily budget. Docs: https://developers.openai.com/ads

Key: OPENAI_ADS_API_KEY (Advertiser API key, ads.openai.com → Settings). Each key belongs to ONE ad account, so pull()
checks the key's account against the profile's paid.accounts.openai and refuses another business's key.
Budgets are in micros (1,000,000 = $1); insights need whole days in the account's time zone and no future end, so the
range is the 1st of the month 00:00 → tomorrow 00:00 on this PC's clock (the owner's PC is on Chicago time, like the account).

  GET  /v1/ad_account                         name, currency, status, review
  GET  /v1/campaigns, /v1/ad_groups, /v1/ads  (cursor pages: after=<last_id>)
  GET  /v1/ad_account/insights               aggregation_level=campaign | ad, fields[]=…spend/impressions/clicks/conversions
  POST /v1/campaigns/{id}/activate | /pause
  POST /v1/campaigns/{id}                    {"budget": {"daily_spend_limit_micros": …}}
  GET  /v1/ad_account/agent_insights?window_days=7|30   the published Sponsored Business Agent's report (read only)

Sponsored Business Agent: a ChatGPT agent that answers for the business when someone opens the ad. It is built and
published only in Ads Manager (Tools → Business agent); the API reads its report: conversations, user turns, return
visits (partial, captured traffic only; no transcripts, not ad-attributed). 404 = no published agent, 503 = no report yet.
Ads that open the agent carry creative.business_agent_id; campaigns agent_destination_id.
"""
import json
import os
from datetime import date, datetime, timedelta

import requests

API = "https://api.ads.openai.com/v1/"
MICRO = 1_000_000


def available():
    return bool(os.environ.get("OPENAI_ADS_API_KEY"))


def _call(method, path, params=None, body=None):
    h = {"Authorization": f"Bearer {os.environ['OPENAI_ADS_API_KEY']}"}
    r = requests.request(method, API + path, params=params, json=body, headers=h, timeout=60)
    try:
        d = r.json()
    except ValueError:
        raise RuntimeError(f"OpenAI Ads {path}: HTTP {r.status_code}") from None
    if r.status_code >= 400 or (isinstance(d, dict) and d.get("error")):
        raise RuntimeError(f"OpenAI Ads {path}: {(d.get('error') or {}).get('message', f'HTTP {r.status_code}')}")
    return d


def _all(path, params=None):
    out, after = [], None
    for _ in range(20):
        q = dict(params or {}, limit=100, **({"after": after} if after else {}))
        d = _call("GET", path, q)
        out += d.get("data") or []
        if not d.get("has_more") or not d.get("last_id"):
            break
        after = d["last_id"]
    return out


def _midnight(d):
    return int(datetime(d.year, d.month, d.day).timestamp())


def _insights(level, start, end):
    """Rows of spend / impressions / clicks / conversions per campaign or ad, start..end (unix, whole days)."""
    fields = [f"{level}.id", "campaign.id", f"{level}.impressions", f"{level}.clicks", f"{level}.spend", f"{level}.conversions"]
    params = [("time_granularity", "none"), ("aggregation_level", level), ("includes[]", "zero_impression_items"),
              ("time_ranges[]", json.dumps({"type": "unix_range", "start": start, "end": end})), ("limit", "100")]
    params += [("fields[]", f) for f in dict.fromkeys(fields)]
    d = _call("GET", "ad_account/insights", params)
    return {str(r.get(f"{level}_id")): r for r in d.get("data") or []}


def _agent(acc):
    """The published Business Agent's 7- and 30-day reports, or why there are none. Never raises."""
    out = {"build_url": f"https://ads.openai.com/tools/business-agent?act={acc}"}
    for days in (7, 30):
        h = {"Authorization": f"Bearer {os.environ['OPENAI_ADS_API_KEY']}"}
        try:
            r = requests.get(API + "ad_account/agent_insights", params={"window_days": days}, headers=h, timeout=60)
        except requests.RequestException as e:
            out["status"], out["error"] = "error", str(e)[:200]
            break
        if r.status_code == 404:
            out["status"] = "none"
            break
        if r.status_code == 503:
            out["status"] = "no_report"
            break
        if not r.ok:
            out["status"], out["error"] = "error", f"HTTP {r.status_code}: {r.text[:200]}"
            break
        d = r.json()
        rv = d.get("return_visits") or {}
        out["status"] = "published"
        out[f"d{days}"] = {"conversations": d.get("conversations"), "user_turns": d.get("total_user_turns"),
                           "turns_per_conversation": d.get("average_turns_per_conversation"),
                           "return_events": rv.get("events"), "revisited_conversations": rv.get("revisited_conversations"),
                           "window": f"{d.get('window_start')} – {d.get('window_end')}", "report_date": d.get("report_date"),
                           "coverage": d.get("coverage_status")}
    return out


def _num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _when(ts):
    return datetime.fromtimestamp(ts).isoformat(timespec="seconds") if ts else None


def pull(account, goal="leads"):
    info = _call("GET", "ad_account")
    if account and info.get("id") != account:
        raise RuntimeError(f"OPENAI_ADS_API_KEY belongs to {info.get('id')}, not {account}: each key reads one ad account")
    acc = info.get("id") or account
    camps = _all("campaigns")
    groups = _all("ad_groups")
    ads = _all("ads")
    group_camp = {g["id"]: g.get("campaign_id") for g in groups}

    today = date.today()
    start, end = _midnight(today.replace(day=1)), _midnight(today + timedelta(days=1))
    by_c = _insights("campaign", start, end)
    by_ad = _insights("ad", start, end)
    # Lifetime budgets: what's left = limit − everything spent since the campaign started (at most 365 days back).
    first = min((c.get("created_at") or end for c in camps), default=end)
    life_start = max(_midnight(date.fromtimestamp(first)), end - 365 * 86400)
    life = _insights("campaign", life_start, end) if any((c.get("budget") or {}).get("lifetime_spend_limit_micros") for c in camps) else {}

    manage = f"https://ads.openai.com/?act={acc}"
    per_c = {}
    for a in ads:
        m = by_ad.get(a["id"], {})
        cid = m.get("campaign_id") or group_camp.get(a.get("ad_group_id")) or a.get("campaign_id")
        cr = a.get("creative") or {}
        spend, imps, clicks = _num(m.get("spend")), int(_num(m.get("impressions"))), int(_num(m.get("clicks")))
        res = _num(m.get("conversions")) or None
        per_c.setdefault(str(cid), []).append({
            "id": a["id"], "name": a.get("name") or cr.get("title") or a["id"], "status": a.get("status"),
            "running": a.get("status") == "active", "image": None, "title": cr.get("title"), "body": cr.get("body"),
            "link": cr.get("target_url"), "review": a.get("review_status"), "agent": bool(cr.get("business_agent_id")),
            "spend": round(spend, 2), "impressions": imps, "reach": 0, "frequency": 0, "link_clicks": clicks,
            "ctr": round(clicks / imps * 100, 2) if imps else 0, "cpc": round(spend / clicks, 2) if clicks else None,
            "cpm": round(spend / imps * 1000, 2) if imps else None, "landing_page_views": None,
            "results": res, "cost_per_result": round(spend / res, 2) if res else None, "manage_url": manage})

    rows = []
    for c in camps:
        m = by_c.get(c["id"], {})
        b = c.get("budget") or {}
        daily = (b.get("daily_spend_limit_micros") or 0) / MICRO or None
        lifetime = (b.get("lifetime_spend_limit_micros") or 0) / MICRO or None
        spend, imps, clicks = _num(m.get("spend")), int(_num(m.get("impressions"))), int(_num(m.get("clicks")))
        res = _num(m.get("conversions")) or None
        loc = ", ".join(x.get("name", "") for x in ((c.get("targeting") or {}).get("locations") or {}).get("include") or [])
        rows.append({
            "id": c["id"], "name": c.get("name", ""), "status": c.get("status"), "running": c.get("status") == "active",
            "objective": c.get("objective") or c.get("bidding_type"), "created": _when(c.get("created_at")),
            "start": _when(c.get("start_time")), "stop": _when(c.get("end_time")),
            "daily_budget": daily, "lifetime_budget": lifetime,
            "budget_remaining": round(max(0.0, lifetime - _num(life.get(c["id"], {}).get("spend"))), 2) if lifetime and not daily else None,
            "budget_level": "campaign", "targeting": loc or None,
            "conversion_events": len(c.get("conversion_event_setting_ids") or []),
            "agent": bool(c.get("agent_destination_id") or c.get("business_agent_id")),
            "month_spend": round(spend, 2), "impressions": imps, "clicks": clicks, "results": res,
            "cost_per_result": round(spend / res, 2) if res else None, "ads": per_c.get(c["id"], []),
        })
    rows.sort(key=lambda r: (not r["running"], -(r["month_spend"] or 0)))
    no_conv = [r["name"] for r in rows if r["running"] and not r["conversion_events"]]
    review = (info.get("review") or {}).get("status")
    return {"ok": True, "account": acc, "name": info.get("name"), "currency": info.get("currency_code"),
            "account_status": info.get("status") + (f", review {review}" if review and review != "approved" else ""),
            "month_spend": round(sum(r["month_spend"] for r in rows), 2), "result_label": "conversions",
            "campaigns": rows, "manage_url": manage, "agent": _agent(acc),
            "note": f"no conversion events attached to {', '.join(no_conv)}: conversions stay 0" if no_conv else None}


def daily(account, since, until):
    """{date: {spend, clicks, impressions, conversions}} for the ad account, since..until (account-local days, at most 365)."""
    fields = ["metadata.readable_time", "ad_account.spend", "ad_account.clicks", "ad_account.impressions"]
    params = [("time_granularity", "daily"), ("aggregation_level", "ad_account"), ("limit", "2000"),
              ("time_ranges[]", json.dumps({"type": "date_range", "since": since, "until": until}))]
    params += [("fields[]", f) for f in fields]
    out = {}
    for r in _call("GET", "ad_account/insights", params).get("data") or []:
        d = r.get("readable_time") or (r.get("metadata") or {}).get("readable_time") or (date.fromtimestamp(r["start_time"]).isoformat() if r.get("start_time") else None)
        if d:
            out[d[:10]] = {"spend": round(_num(r.get("spend")), 2), "clicks": int(_num(r.get("clicks"))),
                           "impressions": int(_num(r.get("impressions")))}
    return out


def set_status(account, campaign_id, active):
    """A campaign (cmpn_…), ad group (adgrp_…) or a single ad (ad_…): the autopilot pauses single ads too."""
    kind = "ads" if campaign_id.startswith("ad_") else "ad_groups" if campaign_id.startswith("adgrp_") else "campaigns"
    return _call("POST", f"{kind}/{campaign_id}/{'activate' if active else 'pause'}")


def set_daily_budget(account, campaign_id, usd):
    return _call("POST", f"campaigns/{campaign_id}", body={"budget": {"daily_spend_limit_micros": int(round(float(usd) * MICRO))}})
